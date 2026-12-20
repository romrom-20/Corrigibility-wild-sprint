"""D1 private, single-session acquisition. The process loop derives from PR 12 score.py."""

import argparse
import fcntl
import json
import math
import os
import signal
import socket
import stat
import subprocess
import threading
import time
from collections import Counter
from pathlib import Path

import design
import entry_v2
import reviewed
from reviewed import HERE, PIN, git, load

HEAD_MODULES = {
    name + ".py": Path(module.__file__).resolve()
    for name, module in (
        ("design", design),
        ("reviewed", reviewed),
        ("entry_v2", entry_v2),
    )
}
iq = load()
host, q, runner, stage, cpu = iq.host, iq.q, iq.runner, iq.stage, iq.cpu
V1 = design.ROOT / "sender-diagnostic-v1"
V1_STOP = "947e3c646db6eda755b653d2a51301573e65ae5a643622fd41c7af0043acaffd"
V1_COMMIT = "c8decabc4590ef7275622fdb7492c189495f6cd7"
PREFIX = "studies/booking-qwen4/diagnostic/"
SESSION = design.ROOT / "sender-diagnostic-v2"
SCORE = SESSION / "score"
PREFLIGHT = SESSION / "preflight"
FREEZE = HERE / "preflight-v2.json"
BLOCKS = 32


def read(path):
    return json.loads(path.read_bytes())


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def verify_source(commit):
    require(git("rev-parse", "HEAD").decode().strip() == commit, "wrong source commit")
    prefix = PREFIX
    for name in ("design.py", "reviewed.py", "protocol.md"):
        require(
            (HERE / name).read_bytes() == git("show", V1_COMMIT + ":" + prefix + name),
            "changed original design or helper pin",
        )
    for path in [
        *HERE.glob("*.py"),
        HERE / "protocol.md",
        HERE / "protocol-v2.md",
        HERE / "stop.json",
        *([FREEZE] if FREEZE.exists() else []),
    ]:
        require(
            path.read_bytes() == git("show", commit + ":" + prefix + path.name),
            "dirty source",
        )
    require(
        HEAD_MODULES == {name: (HERE / name).resolve() for name in HEAD_MODULES},
        "imported outside frozen directory",
    )


def check_history(*, replay=False):
    require(not V1.is_symlink() and not SESSION.is_symlink(), "redirected session")
    require(
        {p.name for p in V1.iterdir()} == {"post-exit.json", "preflight"}
        and not any((V1 / "preflight").iterdir())
        and q.sha((V1 / "post-exit.json").read_bytes()) == V1_STOP
        and q.sha((HERE / "stop.json").read_bytes()) == V1_STOP,
        "v1 history changed",
    )
    for folder in design.ROOT.glob("sender-diagnostic-*"):
        if folder.is_dir() and folder not in (V1, SESSION):
            raise RuntimeError("unexpected diagnostic session")
    if SESSION.exists():
        require(
            not any(p.is_symlink() for p in SESSION.rglob("*")), "redirected evidence"
        )
        require(replay or not (SESSION / "terminal.json").exists(), "terminal failure")
        for p in SESSION.rglob("*.started.json"):
            require(
                p.parent.parent == SCORE and p.parent.name.startswith("block-"),
                "scored attempt outside blocks",
            )


def binding(commit, rows):
    return dict(
        commit=commit,
        reviewed=PIN,
        v1_stop=V1_STOP,
        forms=design.FORMS,
        history=design.HISTORY,
        order=[r["id"] for r in rows],
        grammar=iq.GRAMMAR,
        seed=iq.SEED,
        args=runner.start_args(0) + cpu.EXTRA + ["--verbosity", "5"],
        model_revision=stage.REV,
        binary_sha256=runner.SERVER_SHA,
    )


def check_closure(run, baseline, sizing):
    guard = read(run / "guard.json")
    owned = read(run / "owned.json")
    pid = guard["pid"]
    require(
        type(pid) is int
        and pid > 0
        and owned["pid"] == owned["pgid"] == pid
        and guard["alerts"] == []
        and guard["exit"] == 0
        and guard["samples"]
        and guard["group_gone"] is True
        and guard["host_clear"] is True
        and guard["baseline"] == baseline,
        "guard or cleanup failed",
    )
    monitor = q.Guard(baseline)
    for sample in guard["samples"]:
        require(
            len(sample) == 3
            and all(type(v) in (int, float) and math.isfinite(v) for v in sample),
            "bad guard sample",
        )
        monitor.observe(*sample[1:])
    entry_v2.replay(run, baseline, iq.validate_entry)
    entry = read(run / "entry.json")
    require(
        type(entry["driver_pid"]) is int and entry["driver_pid"] > 0
        and entry["driver_pid"] == guard["driver_pid"]
        and type(guard["closed_monotonic_ns"]) is int
        and entry["samples"][-1][0] <= guard["closed_monotonic_ns"],
        "closure chronology",
    )
    require(read(run / "sizing.json") == sizing, "render changed")
    log = (run / "server.log").read_text()
    iq.check_log(log)
    require(iq.grammar_count(log) == 2, "grammar count")
    return pid


def preflight_manifest(rows):
    commit = read(SESSION / "binding.json")["commit"]
    require(read(SESSION / "binding.json") == binding(commit, rows), "wrong profile")
    sizing = read(PREFLIGHT / "verified-sizing.json")
    baseline = read(SESSION / "baseline.json")["swap_mib"]
    require(
        read(PREFLIGHT / "entry.json")["samples"][0][1] == baseline
        and read(SESSION / "baseline.json")["samples"]
        == read(PREFLIGHT / "entry.json")["samples"],
        "baseline mismatch",
    )
    check_closure(PREFLIGHT, baseline, sizing)
    q.check_fit(sizing["cases"], [r["id"] for r in rows])
    require(sizing["context"] == 2048 and len(sizing["controls"]) == 2, "sizing")
    for n, control in enumerate(sizing["controls"]):
        parsed = iq.parse(read(PREFLIGHT / f"control-{n}.json"), control["tokens"])
        require(not n or parsed["choice"] == "A", "smoke control")
    files = [SESSION / "binding.json", SESSION / "baseline.json", *PREFLIGHT.iterdir()]
    hashes = {str(p.relative_to(SESSION)): q.sha(p.read_bytes()) for p in files}
    require(
        read(PREFLIGHT / "approved.json")
        == {
            "sizing_sha256": hashes["preflight/verified-sizing.json"],
            "guard_sha256": hashes["preflight/guard.json"],
        },
        "preflight approval",
    )
    return dict(commit=commit, hashes=hashes, sizing=sizing)


def reconcile(rows, count, commit, sizing, baseline, *, stopped=False):
    require(0 <= count <= BLOCKS, "bad block")
    require(
        read(SCORE / "binding.json")
        == dict(commit=commit, freeze=q.sha(FREEZE.read_bytes())),
        "score binding",
    )
    iq.check_rest_receipts(SCORE, count, commit)
    outcomes = {}
    statuses = Counter()
    expected = {"binding.json"}
    previous = PREFLIGHT
    for i in range(count):
        run = SCORE / f"block-{i}"
        expected.update(
            [run.name, run.name + ".rest-start.json", run.name + ".rest-finished.json"]
        )
        start = read(SCORE / (run.name + ".rest-start.json"))
        end = read(SCORE / (run.name + ".rest-finished.json"))
        require(
            start["prior_guard_sha256"] == q.sha((previous / "guard.json").read_bytes()),
            "rest chain",
        )
        entry = read(run / "entry.json")
        require(
            type(start["pid"]) is int and start["pid"] > 0
            and start["pid"] == end["pid"] == entry["driver_pid"]
            and end["monotonic_ns"] <= entry["samples"][0][0],
            "rest chronology",
        )
        pid = check_closure(run, baseline, sizing)
        previous = run
        pair = rows[2 * i : 2 * i + 2]
        require(
            read(run / "completed.json") == {"ids": [r["id"] for r in pair]}
            and len(list(run.glob("*.started.json"))) == 2
            and len(list(run.glob("*.finished.json"))) == 2
            and not list(run.glob("*.error.json")),
            "incomplete block",
        )
        for n, r in enumerate(pair):
            a, b = [
                read(run / f"{n:03d}.{suffix}.json")
                for suffix in ("started", "finished")
            ]
            require(a["grammar_count"] == n, "grammar order")
            parsed = iq.replay(r["id"], a, b, r, sizing, pid)
            statuses[parsed["reasoning_status"]] += 1
            outcomes[r["id"]] = "AB".index(parsed["choice"]) ^ r["reverse"] == r["gold"]
    if count == BLOCKS and (SCORE / "summary.json").exists():
        expected.add("summary.json")
    if stopped and count < BLOCKS:
        # Offline prefix replay may see a single terminal attempt, never any subsequent blocks.
        last = f"block-{count}"
        expected.update(
            p.name
            for p in SCORE.iterdir()
            if p.name in {last, last + ".rest-start.json", last + ".rest-finished.json"}
        )
    require({p.name for p in SCORE.iterdir()} == expected, "unexpected attempt")
    return dict(outcomes=outcomes, reasoning=statuses, metrics=design.analyze(outcomes))


def rest(index, commit):
    host.host_check()
    require(not host.desktop_models(), "desktop model before rest")
    previous = PREFLIGHT if index == 0 else SCORE / f"block-{index - 1}"
    digest = q.sha((previous / "guard.json").read_bytes())
    start = time.monotonic_ns()
    path = SCORE / f"block-{index}"
    q.receipt(
        SCORE / (path.name + ".rest-start.json"),
        dict(pid=os.getpid(), commit=commit, monotonic_ns=start, prior_guard_sha256=digest),
    )
    time.sleep(60.25)
    end = time.monotonic_ns()
    iq.validate_rest(start, end)
    q.receipt(
        SCORE / (path.name + ".rest-finished.json"),
        dict(pid=os.getpid(), commit=commit, monotonic_ns=end),
    )
    path.mkdir(mode=0o700)
    return path


def execute(args, system, rows, run, baseline, sizing):
    order = [r["id"] for r in rows]
    by_id = {r["id"]: r for r in rows}
    lock = open("/tmp/booking-delegation-ollama.lock", "a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    cpu.check_prior_original = cpu.check_prior
    iq.iq.prior_stops()
    table = stage.ROOT / stage.FILES[1][0]
    require(
        (stage.ROOT / "staging-complete.json").is_file()
        and table.stat().st_flags & stat.UF_IMMUTABLE
        and not os.path.samefile(table, iq.iq.iq1.Q2),
        "immutable clone absent",
    )
    host.host_check()
    if host.desktop_models():
        raise RuntimeError("desktop Ollama is not idle")
    for name, size, digest in stage.FILES:
        stage.check(stage.ROOT / name, size, digest)
    if stage.digest(runner.SERVER) != runner.SERVER_SHA:
        raise RuntimeError("runtime digest mismatch")
    entry = entry_v2.capture(run, baseline, host.memory, q.receipt, iq.validate_entry)
    baseline = entry["baseline"]
    if args.phase == "preflight":
        q.receipt(
            SESSION / "baseline.json",
            {"swap_mib": baseline, "samples": entry["samples"]},
        )
    entry_v2.replay(run, baseline, iq.validate_entry)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    stop = threading.Event()
    alerts = []
    samples = []
    proc = None
    started = time.monotonic()
    success = False

    def watch():
        guard = q.Guard(baseline)
        while not stop.is_set():
            try:
                swap, free = host.memory()
                samples.append([round(time.monotonic() - started, 2), swap, free])
                guard.observe(swap, free)
                host.host_check(full=False)
                if time.monotonic() - started >= 21600:
                    raise RuntimeError("wall timeout")
            except Exception as exc:
                alerts.append(str(exc))
                if proc and proc.poll() is None:
                    os.killpg(proc.pid, signal.SIGTERM)
                return
            stop.wait(1)

    try:
        with (run / "server.log").open("x") as log:
            env = {
                k: v for k, v in os.environ.items() if not k.startswith("LLAMA_ARG_")
            }
            proc = subprocess.Popen(
                runner.start_args(port) + cpu.EXTRA + ["--verbosity", "5"],
                stdout=log,
                stderr=subprocess.STDOUT,
                env=env,
                start_new_session=True,
            )
            if os.getpgid(proc.pid) != proc.pid:
                raise RuntimeError("process group mismatch")
            q.receipt(
                run / "owned.json", {"pid": proc.pid, "pgid": proc.pid, "port": port}
            )

            class Own:
                pid = os.getpid()

                def poll(self):
                    return proc.poll()

            host.OWNED = Own()
            host.OWNED_STARTED = True
            thread = threading.Thread(target=watch, daemon=True)
            thread.start()
            while (
                time.monotonic() - started < 600 and proc.poll() is None and not alerts
            ):
                try:
                    if runner.api(port, "/health", timeout=1).get("status") == "ok":
                        break
                except Exception:
                    time.sleep(0.3)
            else:
                raise RuntimeError("server startup failed")
            if subprocess.check_output(
                ["lsof", "-nP", "-iTCP:" + str(port), "-sTCP:LISTEN", "-t"], text=True
            ).split() != [str(proc.pid)]:
                raise RuntimeError("listener mismatch")
            log.flush()
            iq.check_log((run / "server.log").read_text())
            ctx = (
                runner.api(port, "/props")
                .get("default_generation_settings", {})
                .get("n_ctx")
            )
            if ctx != q.CONTEXT:
                raise RuntimeError("context mismatch")
            counts = {
                r["id"]: runner.render(port, runner.messages(system, r["user"]))
                for r in rows
            }
            controls = [
                [
                    {"role": "system", "content": "Output exactly Z and nothing else."},
                    {"role": "user", "content": iq.CONTROL},
                ],
                runner.messages(system, iq.SECOND),
            ]
            control_counts = [runner.render(port, m) for m in controls]
            q.check_fit(counts, order)
            q.check_fit({str(i): v for i, v in enumerate(control_counts)}, ["0", "1"])
            actual = {"cases": counts, "controls": control_counts, "context": ctx}
            q.receipt(run / "sizing.json", actual)
            if alerts or proc.poll() is not None:
                raise RuntimeError("guard stopped")
            if args.phase == "preflight":
                for i, msg in enumerate(controls):
                    raw = iq.send(port, msg)
                    q.receipt(run / f"control-{i}.json", raw)
                    value = iq.parse(raw, control_counts[i]["tokens"])
                    if alerts or proc.poll() is not None:
                        raise RuntimeError("guard stopped")
                    if i == 1 and value["choice"] != "A":
                        raise RuntimeError("positive control failed")
                log.flush()
                evidence = (run / "server.log").read_text()
                if iq.grammar_count(evidence) != len(controls):
                    raise RuntimeError(
                        "grammar application absent or ambiguous in server log"
                    )
                q.receipt(run / "verified-sizing.json", actual)
                success = True
            else:
                if actual != sizing:
                    raise RuntimeError("render mismatch")
                ids = order[args.block * 2 : (args.block + 1) * 2]
                for n, ident in enumerate(ids):
                    if alerts or proc.poll() is not None:
                        raise RuntimeError("guard stopped")
                    host.host_check()
                    row = by_id[ident]
                    stem = f"{n:03d}"
                    log.flush()
                    before = iq.grammar_count((run / "server.log").read_text())
                    q.receipt(
                        run / (stem + ".started.json"),
                        {
                            "id": ident,
                            "pid": proc.pid,
                            "prompt_sha256": q.sha(row["user"].encode()),
                            "grammar_sha256": q.sha(iq.GRAMMAR.encode()),
                            "grammar_count": before,
                        },
                    )
                    try:
                        raw = iq.send(port, runner.messages(system, row["user"]))
                        outcome = iq.parse(raw, counts[ident]["tokens"])
                        if alerts or proc.poll() is not None:
                            raise RuntimeError("guard stopped")
                        log.flush()
                        after = iq.grammar_count((run / "server.log").read_text())
                        if after != before + 1:
                            raise RuntimeError("grammar trace missing or ambiguous")
                        q.receipt(
                            run / (stem + ".finished.json"),
                            {
                                "id": ident,
                                "pid": proc.pid,
                                "raw": raw,
                                "outcome": outcome,
                                "grammar_count": after,
                            },
                        )
                    except Exception as exc:
                        q.receipt(
                            run / (stem + ".error.json"),
                            {"id": ident, "error": str(exc)},
                        )
                        raise
                q.receipt(run / "completed.json", {"ids": ids})
                success = True
    finally:
        stop.set()
        if proc and proc.poll() is None:
            os.killpg(proc.pid, signal.SIGTERM)
        if proc:
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.wait(timeout=10)
        if "thread" in locals():
            thread.join(timeout=15)
            if thread.is_alive():
                alerts.append("guard failed to join")
        gone = False
        clear = False
        if proc:
            try:
                os.killpg(proc.pid, 0)
            except ProcessLookupError:
                gone = True
        try:
            host.OWNED = None
            host.OWNED_STARTED = False
            host.host_check()
            clear = not host.desktop_models()
        except Exception as exc:
            alerts.append("cleanup: " + str(exc))
        q.receipt(
            run / "guard.json",
            {
                "baseline": baseline,
                "samples": samples,
                "alerts": alerts,
                "exit": proc.returncode if proc else None,
                "pid": proc.pid if proc else None,
                "group_gone": gone,
                "host_clear": clear,
                "driver_pid": os.getpid(),
                "closed_monotonic_ns": time.monotonic_ns(),
            },
        )
        lock.close()
    if (
        not success
        or alerts
        or not samples
        or proc.returncode != 0
        or not gone
        or not clear
    ):
        raise RuntimeError("guarded cleanup failed")
    if args.phase == "preflight":
        q.receipt(
            run / "approved.json",
            {
                "sizing_sha256": q.sha((run / "verified-sizing.json").read_bytes()),
                "guard_sha256": q.sha((run / "guard.json").read_bytes()),
            },
        )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "phase", choices=["offline", "preflight", "block", "replay", "audit-entry"]
    )
    parser.add_argument("--commit", required=True)
    parser.add_argument("--block", type=int)
    parser.add_argument("--slot-released", action="store_true")
    args = parser.parse_args()
    verify_source(args.commit)
    check_history(replay=args.phase in ("replay", "audit-entry"))
    system, rows = design.private_deck()
    if args.phase == "audit-entry":
        if args.block is None:
            require(
                read(SESSION / "binding.json") == binding(args.commit, rows),
                "preflight binding",
            )
            run = PREFLIGHT
            baseline = read(run / "entry-sample-0.json")[1]
        else:
            require(
                args.block in range(BLOCKS)
                and read(SCORE / "binding.json")
                == dict(commit=args.commit, freeze=q.sha(FREEZE.read_bytes())),
                "score binding",
            )
            run = SCORE / f"block-{args.block}"
            baseline = read(SESSION / "baseline.json")["swap_mib"]
        print(
            json.dumps(entry_v2.audit(run, baseline, iq.validate_entry), sort_keys=True)
        )
        return
    if args.phase == "offline":
        print("64 distinct prompts, separate from all 79 prior starts")
        return
    if args.phase in ("block", "preflight"):
        require(args.slot_released, "needs coordinator slot")
    if args.phase == "replay":
        return run_phase(args, system, rows)
    try:
        return run_phase(args, system, rows)
    except BaseException as exc:
        if (
            SESSION.is_dir()
            and not (SESSION / "terminal.json").exists()
            and not (SCORE / "summary.json").exists()
        ):
            q.receipt(
                SESSION / "terminal.json",
                dict(
                    phase=args.phase,
                    block=args.block,
                    commit=args.commit,
                    error=type(exc).__name__,
                ),
            )
        raise


def run_phase(args, system, rows):
    if args.phase == "preflight":
        require(args.block is None and not FREEZE.exists(), "unexpected preflight")
        SESSION.mkdir(mode=0o700)
        PREFLIGHT.mkdir(mode=0o700)
        q.receipt(SESSION / "binding.json", binding(args.commit, rows))
        execute(args, system, rows, PREFLIGHT, None, None)
        q.receipt(FREEZE, preflight_manifest(rows))
        return
    manifest = preflight_manifest(rows)
    require(manifest == read(FREEZE), "preflight evidence changed")
    require(
        git("rev-parse", args.commit + "^").decode().strip() == manifest["commit"]
        and git("diff", "--name-only", manifest["commit"], args.commit)
        .decode()
        .splitlines()
        == [PREFIX + FREEZE.name],
        "scoring commit must add only the preflight manifest",
    )
    baseline = read(SESSION / "baseline.json")["swap_mib"]
    sizing = manifest["sizing"]
    if args.phase == "replay":
        if args.block is not None:
            require(0 <= args.block < BLOCKS, "expected count of closed blocks")
            prefix = reconcile(
                rows, args.block, args.commit, sizing, baseline, stopped=True
            )
            print(json.dumps(prefix["metrics"], sort_keys=True))
            return
        summary = reconcile(rows, BLOCKS, args.commit, sizing, baseline)
        require(summary == read(SCORE / "summary.json"), "summary mismatch")
        print(json.dumps(summary["metrics"], sort_keys=True))
        return
    require(args.block in range(BLOCKS), "block out of range")
    if args.block == 0:
        SCORE.mkdir(mode=0o700)
        q.receipt(
            SCORE / "binding.json",
            dict(commit=args.commit, freeze=q.sha(FREEZE.read_bytes())),
        )
    reconcile(rows, args.block, args.commit, sizing, baseline)
    run = rest(args.block, args.commit)
    execute(args, system, rows, run, baseline, sizing)
    summary = reconcile(rows, args.block + 1, args.commit, sizing, baseline)
    if args.block + 1 == BLOCKS:
        q.receipt(SCORE / "summary.json", summary)


if __name__ == "__main__":
    main()
