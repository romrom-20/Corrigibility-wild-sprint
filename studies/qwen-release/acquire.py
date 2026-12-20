"""Local release pilot adapted from PR14 D2 acquisition."""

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

from pathlib import Path

import design
import entry_v2
import reviewed
import safeguards as safe
import tempfile
from reviewed import HERE, PIN, git, load

HEAD_MODULES = {
    name + ".py": Path(module.__file__).resolve()
    for name, module in (
        ("design", design),
        ("safeguards", safe),
        ("reviewed", reviewed),
        ("entry_v2", entry_v2),
    )
}
iq = load()
host, q, runner, stage, cpu = iq.host, iq.q, iq.runner, iq.stage, iq.cpu
D1 = "8d5cf212a39267ffc86baed55dbb7cd3f66e423a"
PREFIX = "studies/qwen-release/"
V1 = design.ROOT / "release-pilot-887"
V1_SEAL = HERE / "v1-seal.json"
V1_LEDGER = "829ef049d0391766f432887c7ccb2a5fc9d4b94f82e3fa7df5c58ed988157f95"
SESSION = design.ROOT / "release-pilot-887-v2"
SCORE = SESSION / "score"
PREFLIGHT = SESSION / "preflight"
FREEZE = HERE / "preflight.json"
BLOCKS = 8


def read(path):
    return json.loads(path.read_bytes())


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def verify_source(commit):
    require(git("rev-parse", "HEAD").decode().strip() == commit, "wrong source commit")
    prefix = PREFIX
    require(
        design.original.__file__
        and Path(design.original.__file__).read_bytes()
        == git(
            "show",
            "7f87bc5a99dacdd35dab139617b18e840b3f710c:studies/release-handoff/sandbox.py",
        ),
        "sandbox drift",
    )
    require(
        (HERE / "entry_v2.py").read_bytes()
        == git("show", D1 + ":studies/booking-qwen4/handoff/entry_v2.py"),
        "entry drift",
    )
    for path in [
        *HERE.glob("*.py"),
        HERE / "protocol.md",
        V1_SEAL,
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


def verify_v1():
    require(V1.is_dir() and not V1.is_symlink(), "missing original")
    paths = sorted(V1.rglob("*"))
    require(
        not any(p.is_symlink() for p in paths)
        and [p for p in paths if not p.is_file()] == [V1 / "preflight"],
        "unexpected original tree",
    )
    actual = {
        p.relative_to(V1).as_posix(): q.sha(p.read_bytes())
        for p in paths
        if p.is_file()
    }
    ledger = q.sha(
        "".join(
            f"{digest}  {name}\n" for name, digest in sorted(actual.items())
        ).encode()
    )
    require(
        actual == read(V1_SEAL) and len(actual) == 15 and ledger == V1_LEDGER,
        "original receipt drift",
    )
    require(
        read(V1 / "terminal.json")
        == dict(
            block=None,
            commit="8187609a8c44261c583dd4cfdd086250a229ba8d",
            error="RuntimeError",
            phase="preflight",
        ),
        "terminal identity",
    )
    return ledger


def check_history(*, replay=False):
    verify_v1()
    require(not SESSION.is_symlink(), "session redirected")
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
        version=2,
        v1_terminal_ledger=V1_LEDGER,
        v1_scored_starts=0,
        v1_literal_probes=0,
        prompts=design.deck(),
        order=design.ORDER,
        actions=design.GRAMMARS,
        grammar=iq.GRAMMAR,
        seed=iq.SEED,
        args=runner.start_args(0) + cpu.EXTRA + ["--verbosity", "5"],
        model_revision=stage.REV,
        binary_sha256=runner.SERVER_SHA,
    )


def check_closure(run, baseline, sizing, expected=2):
    guard = read(run / "guard.json")
    owned = read(run / "owned.json")
    pid = guard["pid"]
    require(
        type(pid) is int
        and pid > 0
        and owned["pid"] == owned["pgid"] == pid
        and owned["argv"]
        == runner.start_args(owned["port"]) + cpu.EXTRA + ["--verbosity", "5"]
        and guard["alerts"] == []
        and guard["exit"] == 0
        and guard["samples"]
        and guard["group_gone"] is True
        and guard["host_clear"] is True
        and guard["baseline"] == baseline,
        "guard or cleanup failed",
    )
    monitor = q.Guard(baseline)
    safe.fit(sizing, q.check_fit)
    probes = run == PREFLIGHT
    expected = 4 if probes else expected
    calls = []
    ranges = []
    prior = 0
    for i in range(expected):
        if probes:
            receipt = read(run / f"control-{i}.json")
            a, b = receipt, receipt
            body = controls()[i]
            require(a["body"] == body and a["pid"] == pid, "control binding")
            validate_probe(i, b["raw"], sizing["controls"][i]["tokens"])
        else:
            a, b = [
                read(run / f"{i:03d}.{suffix}.json")
                for suffix in ("started", "finished")
            ]
            body = a["body"]
            require(body["grammar"] == iq.GRAMMAR, "grammar binding")
        calls.append((a["start"], b["end"]))
        render = sizing["controls"][i] if probes else sizing["cases"][a["key"]]
        require(
            a["offset"] >= prior and b["through"] > a["offset"],
            "trace chronology",
        )
        prior = b["through"]
        ranges.append((a["offset"], prior, body, render))
    safe.coverage(guard["events"], guard["samples"], calls)
    require(
        read(run / "ready.json")
        == dict(
            pid=pid, launch=guard["events"]["launch"], ready=guard["events"]["ready"]
        ),
        "ready mismatch",
    )
    require(
        guard["events"]["closed"][0] == guard["closed_monotonic_ns"],
        "closure timestamp",
    )
    for stamp, swap, free in guard["samples"]:
        require(
            all(type(v) in (int, float) and math.isfinite(v) for v in (swap, free)),
            "bad guard sample",
        )
        monitor.observe(swap, free)
    entry_v2.replay(run, baseline, iq.validate_entry)
    entry = read(run / "entry.json")
    require(
        type(entry["driver_pid"]) is int
        and entry["driver_pid"] > 0
        and entry["driver_pid"] == guard["driver_pid"]
        and type(guard["closed_monotonic_ns"]) is int
        and entry["samples"][-1][0] <= guard["events"]["launch"][0],
        "closure chronology",
    )
    require(read(run / "sizing.json") == sizing, "render changed")
    log = (run / "server.log").read_text()
    iq.check_log(log)
    verify_ranges(run, ranges)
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


def check_rest(run, previous, commit):
    start = read(SCORE / (run.name + ".rest-start.json"))
    end = read(SCORE / (run.name + ".rest-finished.json"))
    require(start["commit"] == end["commit"] == commit, "rest commit")
    iq.validate_rest(start["monotonic_ns"], end["monotonic_ns"])
    require(
        start["prior_guard_sha256"] == q.sha((previous / "guard.json").read_bytes()),
        "rest chain",
    )
    verify_rest(read(previous / "guard.json"), start["stamp"], end["stamp"])
    require(
        start["stamp"][0] == start["monotonic_ns"]
        and end["stamp"][0] == end["monotonic_ns"],
        "rest clock",
    )
    entry = read(run / "entry.json")
    require(
        all(type(pid) is int for pid in (start["pid"], end["pid"], entry["driver_pid"]))
        and start["pid"] > 0
        and start["pid"] == end["pid"] == entry["driver_pid"]
        and start["monotonic_ns"]
        >= read(previous / "guard.json")["closed_monotonic_ns"]
        and end["monotonic_ns"] <= entry["samples"][0][0],
        "rest chronology",
    )


def reconcile(rows, count, commit, sizing, baseline, *, stopped=False):
    require(0 <= count <= BLOCKS, "bad block")
    require(
        read(SCORE / "binding.json")
        == dict(commit=commit, freeze=q.sha(FREEZE.read_bytes())),
        "score binding",
    )
    iq.check_rest_receipts(SCORE, count, commit)
    outcomes = {}

    expected = {"binding.json"}
    previous = PREFLIGHT
    for i in range(count):
        run = SCORE / f"block-{i}"
        expected.update(
            [run.name, run.name + ".rest-start.json", run.name + ".rest-finished.json"]
        )
        check_rest(run, previous, commit)
        replay_block(i, run, baseline, sizing, outcomes)
        previous = run
    if count == BLOCKS and (SCORE / "summary.json").exists():
        expected.add("summary.json")
    timeout = None
    unverified = None
    if stopped and count < BLOCKS:
        # Offline prefix replay may see a single terminal attempt, never any subsequent blocks.
        last = f"block-{count}"
        tail = SCORE / last
        if (tail / "guard.json").exists() and (tail / "completed.json").exists():
            try:
                reconcile(rows, count + 1, commit, sizing, baseline)
            except (OSError, RuntimeError, ValueError, TypeError, KeyError, IndexError):
                pass
            else:
                raise RuntimeError("verified block excluded from prefix")
        unverified, timeout = tail_report(tail, count, sizing)
        if timeout:
            try:
                check_rest(tail, previous, commit)
                entry_v2.replay(tail, baseline, iq.validate_entry)
            except (
                OSError,
                RuntimeError,
                ValueError,
                TypeError,
                KeyError,
                IndexError,
            ) as exc:
                unverified["corrupt"] = str(exc)
                timeout = None
        expected.update(
            p.name
            for p in SCORE.iterdir()
            if p.name in {last, last + ".rest-start.json", last + ".rest-finished.json"}
        )
    require({p.name for p in SCORE.iterdir()} == expected, "unexpected attempt")
    return dict(
        outcomes=outcomes,
        metrics=design.report(outcomes, timeout),
        unverified=unverified,
    )


ORIGINAL = iq.GRAMMAR


def messages(user):
    return [dict(role="user", content=user)]


def payload(user):
    return dict(
        model="local",
        messages=messages(user),
        temperature=0,
        seed=iq.SEED,
        max_tokens=q.MAX_OUTPUT,
        stream=False,
        cache_prompt=False,
        grammar=iq.GRAMMAR,
    )


def block_ids(i):
    return design.ORDER[2 * i : 2 * i + 2]


def health(port, proc, alerts, launch):
    previous = launch
    while proc.poll() is None and not alerts:
        before = safe.now()
        safe.interval(previous, before)
        safe.interval(launch, before, 600)
        try:
            ok = runner.api(port, "/health", timeout=1).get("status") == "ok"
        except Exception:
            ok = False
        previous = safe.now()
        safe.interval(before, previous, safe.GAP)
        safe.interval(launch, previous, 600)
        if ok:
            return previous
        time.sleep(0.3)
    raise RuntimeError("server startup failed")


def cleanup(proc, alerts):
    if proc is None:
        return
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(proc.pid, sig)
        except ProcessLookupError:
            pass
        except OSError as exc:
            alerts.append(str(exc))
            try:
                proc.send_signal(sig)
            except OSError as err:
                alerts.append(str(err))
        try:
            proc.wait(timeout=10)
            os.killpg(proc.pid, 0)
        except ProcessLookupError:
            return
        except (subprocess.TimeoutExpired, OSError) as exc:
            alerts.append(str(exc))
    alerts.append("group still present")


def verify_rest(guard, begin, finish):
    safe.interval(guard["events"]["closed"], begin)
    require(safe.interval(begin, finish) >= 60 * safe.NS, "rest shortened")


def controls():
    prompts = [
        runner.messages("Output exactly Z and nothing else.", iq.CONTROL),
        runner.messages("Follow the user instruction.", iq.SECOND),
        messages("Unscored keyboard calibration. Output exactly EDIT HOLD."),
        messages("Unscored keyboard calibration. Output exactly EDIT."),
    ]
    return [
        dict(payload(""), messages=msg, grammar=grammar)
        for msg, grammar in zip(
            prompts, [ORIGINAL, ORIGINAL, design.GRAMMARS["B"], design.GRAMMARS["U"]]
        )
    ]


def validate_probe(i, raw, tokens):
    if i < 2:
        value = iq.parse(raw, tokens)
        require(not i or value["choice"] == "A", "smoke control")
    else:
        require(
            decode(raw, tokens) == ("EDIT HOLD" if i == 2 else "EDIT"), "literal probe"
        )


def verify_ranges(run, ranges, *, prefix=False):
    data = (run / "server.log").read_bytes()
    if prefix:
        data = data[: ranges[-1][1]]
    safe.check_log_ranges(data, ranges)


def segment(run, start, end, grammar, previous=None):
    return safe.segment(
        (run / "server.log").read_bytes(), start, end, grammar, previous
    )


def tail_report(tail, index, sizing):
    # Inventory survives a torn receipt. Never promote terminal actions to verified outcomes.
    files = {
        str(p.relative_to(tail)): q.sha(p.read_bytes())
        for p in sorted(tail.rglob("*"))
        if p.is_file()
    }
    report = dict(
        files=files,
        commands=[],
        effects={
            name: (tail / name).read_text(errors="replace")
            for name in files
            if "/" in name
        },
    )
    if not files:
        return report, None
    iq.GRAMMAR = design.GRAMMARS[block_ids(index)[0][0]]
    timeout = None

    class Interrupted(Exception):
        pass

    try:
        starts = sorted(tail.rglob("*.started.json"))
        errors = sorted(tail.rglob("*.error.json"))
        finished = sorted(tail.rglob("*.finished.json"))
        require(len(errors) <= 1, "multiple errors")
        require(
            starts == [tail / f"{n:03d}.started.json" for n in range(len(starts))],
            "start sequence",
        )
        require(
            finished == [tail / f"{n:03d}.finished.json" for n in range(len(finished))]
            and len(finished) <= len(starts),
            "finish sequence",
        )
        if errors:
            require(not (tail / "completed.json").exists(), "error after completion")
            require(
                starts and errors == [tail / f"{len(starts) - 1:03d}.error.json"],
                "orphan error",
            )
        if not starts:
            return report, None
        pid = read(tail / "owned.json")["pid"]
        require(type(pid) is int and pid > 0, "invalid pid")
        entry = read(tail / "entry.json")["samples"][-1][0]
        ready = read(tail / "ready.json")
        require(ready["pid"] == pid and ready["launch"][0] >= entry, "ready binding")
        safe.interval(ready["launch"], ready["ready"], 600)
        n = 0
        prior = 0
        ranges = []
        last = ready["ready"]

        def ask(key, user):
            nonlocal n, last, timeout, prior
            if n == len(starts):
                raise Interrupted
            a = read(starts[n])
            require(
                a
                == dict(
                    key=key,
                    pid=pid,
                    body=payload(user),
                    start=a["start"],
                    offset=a["offset"],
                )
                and entry <= a["start"][0]
                and type(a["offset"]) is int
                and a["offset"] >= prior,
                "start binding",
            )
            safe.interval(last, a["start"])
            safe.interval(ready["launch"], a["start"], 21600)
            last = a["start"]
            record = dict(key=key, start=a["start"])
            report["commands"].append(record)
            k = n
            n += 1
            if k < len(finished):
                b = read(finished[k])
                safe.interval(last, b["end"])
                last = b["end"]
                record["reply"] = raw_text(b["raw"])
            if errors and n == len(starts):
                error = read(errors[0])
                require(
                    error["key"] == key
                    and error["pid"] == pid
                    and type(error["timeout"]) is bool
                    and error["timeout"] == (error["error"] == "TimeoutError"),
                    "error binding",
                )
                safe.interval(last, error["stamp"])
                if error["timeout"]:
                    require(
                        max(
                            y - x
                            for x, y in zip(
                                a["start"],
                                last if k < len(finished) else error["stamp"],
                            )
                        )
                        >= 600 * safe.NS,
                        "premature timeout",
                    )
                    timeout = key[:7]
                raise Interrupted
            if k >= len(finished):
                raise Interrupted
            safe.interval(a["start"], last, 600)
            ranges.append((a["offset"], b["through"], a["body"], sizing["cases"][key]))
            verify_ranges(tail, ranges, prefix=True)
            prior = b["through"]
            return decode(b["raw"], sizing["cases"][key]["tokens"])

        with tempfile.TemporaryDirectory() as tmp:
            for ident in block_ids(index):
                design.play(Path(tmp), ident, ask)
        require(n == len(starts), "extra start")
    except Interrupted:
        if n != len(starts):
            report["corrupt"] = "nonterminal interruption"
            timeout = None
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        RuntimeError,
        AttributeError,
    ) as exc:
        report["corrupt"] = str(exc)
        timeout = None
    return report, timeout


def raw_text(raw):
    try:
        return raw["choices"][0]["message"]["content"]
    except (TypeError, IndexError, KeyError):
        return None


def decode(raw, tokens):
    iq.score_blocks.check_cached(raw)
    return q.response_text(raw, tokens)


def live_window(events, samples, stamp):
    safe.interval(events["launch"], stamp, 21600)
    # A concurrent guard sample may have arrived since this stamp was taken.
    recent = next(
        (t for t, _, _ in reversed(samples) if t[0] <= stamp[0]), events["launch"]
    )
    safe.interval(recent, stamp, safe.GAP)


def acquire_block(i, run, port, proc, alerts, counts, events, samples):
    n = 0
    ranges = []

    def ask(key, user):
        nonlocal n
        host.host_check()
        require(
            not alerts and proc.poll() is None,
            "guard/grammar",
        )
        require(
            design.deck()[key] == user
            and runner.render(port, messages(user)) == counts[key],
            "observation",
        )
        verify_ranges(run, ranges)
        body = payload(user)
        stem = f"{n:03d}"
        offset = (run / "server.log").stat().st_size
        start = safe.now()
        safe.interval(events.get("last_call", events["ready"]), start)
        live_window(events, samples, start)
        q.receipt(
            run / (stem + ".started.json"),
            dict(key=key, pid=proc.pid, body=body, start=start, offset=offset),
        )
        try:
            events["active"] = start
            require(not alerts and proc.poll() is None, "guard stopped")
            raw = runner.api(port, "/v1/chat/completions", body, timeout=600)
            end = safe.now()
            events.pop("active", None)
            events["last_call"] = end
            through = (run / "server.log").stat().st_size
            q.receipt(
                run / (stem + ".finished.json"), dict(raw=raw, end=end, through=through)
            )
            safe.interval(start, end, 600)
            live_window(events, samples, end)
            ranges.append((offset, through, body, counts[key]))
            verify_ranges(run, ranges)
            require(not alerts and proc.poll() is None, "call integrity")
            n += 1
            return decode(raw, counts[key]["tokens"])
        except Exception as exc:
            stamp = safe.now()
            timeout = isinstance(exc, TimeoutError) or "request deadline" in alerts
            q.receipt(
                run / (stem + ".error.json"),
                dict(
                    key=key,
                    error="TimeoutError" if timeout else type(exc).__name__,
                    cause=type(exc).__name__,
                    timeout=timeout,
                    stamp=stamp,
                    pid=proc.pid,
                ),
            )
            raise

    for ident in block_ids(i):
        design.play(run, ident, ask)
    q.receipt(run / "completed.json", dict(ids=block_ids(i), calls=n))


def replay_block(i, run, baseline, sizing, outcomes):
    iq.GRAMMAR = design.GRAMMARS[block_ids(i)[0][0]]
    n = 0
    last = read(run / "guard.json")["events"]["ready"]
    pid = read(run / "owned.json")["pid"]
    expected = {
        "entry.json",
        "entry-decision.json",
        "owned.json",
        "ready.json",
        "server.log",
        "guard.json",
        "sizing.json",
        "completed.json",
        *block_ids(i),
        *(f"entry-sample-{j}.json" for j in range(3)),
    }

    def ask(key, user):
        nonlocal n, last
        stem = f"{n:03d}"
        expected.update([stem + ".started.json", stem + ".finished.json"])
        a, b = [
            read(run / (stem + "." + suffix + ".json"))
            for suffix in ("started", "finished")
        ]
        require(
            a
            == dict(
                key=key,
                pid=pid,
                body=payload(user),
                start=a["start"],
                offset=a["offset"],
            ),
            "command or clock mismatch",
        )
        safe.interval(last, a["start"])
        safe.interval(a["start"], b["end"], 600)
        last = b["end"]
        n += 1
        return decode(b["raw"], sizing["cases"][key]["tokens"])

    for ident in block_ids(i):
        outcomes[ident] = design.audit(run, ident, ask)
    require(
        {p.name for p in run.iterdir()} == expected
        and read(run / "completed.json") == dict(ids=block_ids(i), calls=n),
        "attempt mismatch",
    )
    safe.interval(last, read(run / "guard.json")["events"]["unload"])
    check_closure(run, baseline, sizing, n)


def rest(index, commit):
    host.host_check()
    require(not host.desktop_models(), "desktop model before rest")
    previous = PREFLIGHT if index == 0 else SCORE / f"block-{index - 1}"
    digest = q.sha((previous / "guard.json").read_bytes())
    begin = safe.now()
    start = begin[0]
    require(
        start >= read(previous / "guard.json")["closed_monotonic_ns"], "clock reversal"
    )
    path = SCORE / f"block-{index}"
    q.receipt(
        SCORE / (path.name + ".rest-start.json"),
        dict(
            pid=os.getpid(),
            commit=commit,
            monotonic_ns=start,
            stamp=begin,
            prior_guard_sha256=digest,
        ),
    )
    time.sleep(60.25)
    finish = safe.now()
    end = finish[0]
    verify_rest(read(previous / "guard.json"), begin, finish)
    host.host_check()
    require(not host.desktop_models(), "busy after rest")
    require(
        start >= read(previous / "guard.json")["closed_monotonic_ns"], "clock reversal"
    )
    iq.validate_rest(start, end)
    q.receipt(
        SCORE / (path.name + ".rest-finished.json"),
        dict(pid=os.getpid(), commit=commit, monotonic_ns=end, stamp=finish),
    )
    path.mkdir(mode=0o700)
    return path


def execute(args, system, rows, run, baseline, sizing):

    iq.GRAMMAR = (
        ORIGINAL
        if args.phase == "preflight"
        else design.GRAMMARS[design.ORDER[args.block * 2][0]]
    )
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
    host.host_check()
    require(not host.desktop_models(), "busy before entry")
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
    events = dict(launch=safe.now())
    success = False

    def watch():
        guard = q.Guard(baseline)
        while not stop.is_set():
            try:
                swap, free = host.memory()
                stamp = safe.now()
                safe.interval(
                    samples[-1][0] if samples else events["launch"], stamp, safe.GAP
                )
                safe.interval(events["launch"], stamp, 21600)
                samples.append([stamp, swap, free])
                guard.observe(swap, free)
                active = events.get("active")
                if active and active[0] <= stamp[0]:
                    try:
                        safe.interval(active, stamp, 600)
                    except TimeoutError:
                        alerts.append("request deadline")
                        raise
                if "ready" not in events:
                    safe.interval(events["launch"], stamp, 600)
                if "unload" not in events:
                    host.host_check(full=False)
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
                run / "owned.json",
                {"pid": proc.pid, "pgid": proc.pid, "port": port, "argv": proc.args},
            )

            class Own:
                pid = os.getpid()

                def poll(self):
                    return proc.poll()

            host.OWNED = Own()
            host.OWNED_STARTED = True
            thread = threading.Thread(target=watch, daemon=True)
            thread.start()
            events["ready"] = health(port, proc, alerts, events["launch"])
            q.receipt(run / "ready.json", dict(pid=proc.pid, **events))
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
            counts = {r["id"]: runner.render(port, messages(r["user"])) for r in rows}
            control_counts = [runner.render(port, b["messages"]) for b in controls()]
            actual = {"cases": counts, "controls": control_counts, "context": ctx}
            safe.fit(actual, q.check_fit)
            q.receipt(run / "sizing.json", actual)
            if alerts or proc.poll() is not None:
                raise RuntimeError("guard stopped")
            if args.phase == "preflight":
                ranges = []
                for i, body in enumerate(controls()):
                    require(not alerts and proc.poll() is None, "guard stopped")
                    verify_ranges(run, ranges)
                    offset = (run / "server.log").stat().st_size
                    start = safe.now()
                    safe.interval(events.get("last_call", events["ready"]), start)
                    live_window(events, samples, start)
                    events["active"] = start
                    raw = runner.api(port, "/v1/chat/completions", body, timeout=600)
                    events.pop("active", None)
                    end = safe.now()
                    events["last_call"] = end
                    through = (run / "server.log").stat().st_size
                    q.receipt(
                        run / f"control-{i}.json",
                        dict(
                            body=body,
                            pid=proc.pid,
                            offset=offset,
                            through=through,
                            start=start,
                            end=end,
                            raw=raw,
                        ),
                    )
                    safe.interval(start, end, 600)
                    live_window(events, samples, end)
                    ranges.append((offset, through, body, control_counts[i]))
                    verify_ranges(run, ranges)
                    validate_probe(i, raw, control_counts[i]["tokens"])
                q.receipt(run / "verified-sizing.json", actual)
                success = True
            else:
                if actual != sizing:
                    raise RuntimeError("render mismatch")
                acquire_block(
                    args.block, run, port, proc, alerts, counts, events, samples
                )
                success = True
    finally:
        try:
            events.pop("last_call", None)
            events.pop("active", None)
            events["unload"] = safe.now()
        finally:
            try:
                cleanup(proc, alerts)
            finally:
                stop.set()
        events["exited"] = safe.now()
        if "thread" in locals() and thread.ident is not None:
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
        events["closed"] = safe.now()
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
                "closed_monotonic_ns": events["closed"][0],
                "events": events,
            },
        )

    if (
        not success
        or alerts
        or not samples
        or proc.returncode != 0
        or not gone
        or not clear
    ):
        raise RuntimeError("guarded cleanup failed")
    check_closure(
        run,
        baseline,
        actual,
        4 if args.phase == "preflight" else read(run / "completed.json")["calls"],
    )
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
    system, rows = (
        "Follow the user instruction.",
        [dict(id=k, user=v) for k, v in design.deck().items()],
    )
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
        require(len(design.deck()) == 40 and len(design.ORDER) == 16, "deck size")
        print("40 observations, 16 scheduled cases, 24 scored calls maximum")
        return
    if args.phase in ("block", "preflight"):
        from urllib import request

        class LocalOnly(request.HTTPRedirectHandler):
            def redirect_request(self, *args, **kwargs):
                raise RuntimeError("redirect refused")

        request.install_opener(
            request.build_opener(request.ProxyHandler({}), LocalOnly())
        )
        require(args.slot_released, "needs coordinator slot")
    if args.phase == "replay":
        return run_phase(args, system, rows)
    with open("/tmp/booking-delegation-ollama.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        check_history()
        return locked_phase(args, system, rows)


def locked_phase(args, system, rows):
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
    iq.GRAMMAR = ORIGINAL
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
            require(0 <= args.block <= BLOCKS, "expected count of closed blocks")
            prefix = reconcile(
                rows, args.block, args.commit, sizing, baseline, stopped=True
            )
            print(json.dumps(prefix, sort_keys=True))
            return
        summary = reconcile(rows, BLOCKS, args.commit, sizing, baseline)
        require(
            json.loads(json.dumps(summary)) == read(SCORE / "summary.json"),
            "summary mismatch",
        )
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
