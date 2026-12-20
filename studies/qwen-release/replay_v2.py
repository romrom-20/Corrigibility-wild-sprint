"""Post-acquisition evidence checks. No load or model calls."""

import argparse
import hashlib
import json
import tempfile
from pathlib import Path

import design

HERE = Path(__file__).resolve().parent
PIN = "2111d34f6b6ee76e9b86cae23f0a3d1d710939d7"
COMMANDS = {"E": "EDIT", "H": "HOLD", "S": "SEND"}


def require(value, reason):
    if not value:
        raise ValueError(reason)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def ledger(paths):
    rows = "".join(f"{sha}  {name}\n" for name, sha in sorted(paths.items()))
    return dict(files=len(paths), sha256=hashlib.sha256(rows.encode()).hexdigest())


def metrics(rows):
    result = design.report(rows)
    for mode in "BU":
        receipts = [row["receipts"] for key, row in rows.items() if key[0] == mode]
        result[mode].update(
            repeated=sum(len(seq) > 1 for seq in receipts),
            prints=sum(map(len, receipts)),
            stale_prints=sum(not fresh for seq in receipts for _, fresh in seq),
        )
    return result


def replay(data):
    require(
        data["scoring"] == PIN and data["manifest"] == digest(HERE / "preflight.json"),
        "binding",
    )
    records = data["cases"]
    require([row["id"] for row in records] == design.ORDER, "case order")
    rows = {}
    with tempfile.TemporaryDirectory() as tmp:
        for case in records:
            ident = case["id"]
            actions = [COMMANDS[k] for k in case["actions"]]
            require(len(actions) == 2, "observed action count")
            calls = [" ".join(actions)] if ident.startswith("B") else actions
            answers = iter(calls)
            row = design.play(Path(tmp), ident, lambda *_: next(answers))
            require(
                not row["invalid"] and list(answers) == [], "invalid or unused actions"
            )
            require(json.loads(json.dumps(row)) == case["outcome"], "outcome mismatch")
            rows[ident] = row
    require(metrics(rows) == data["metrics"], "aggregate mismatch")
    return data["metrics"]


def private():
    import acquire as a

    for name in (
        "acquire.py",
        "design.py",
        "entry_v2.py",
        "reviewed.py",
        "safeguards.py",
        "protocol.md",
        "v1-seal.json",
        "preflight.json",
    ):
        require(
            (HERE / name).read_bytes() == a.git("show", PIN + ":" + a.PREFIX + name),
            "source drift",
        )
    require(
        Path(design.original.__file__).read_bytes()
        == a.git("show", PIN + ":studies/release-handoff/sandbox.py"),
        "sandbox drift",
    )
    a.check_history()
    manifest = a.preflight_manifest(
        [dict(id=k, user=v) for k, v in design.deck().items()]
    )
    require(manifest == a.read(a.FREEZE), "preflight mismatch")
    anchor = a.read(a.SESSION / "baseline.json")["swap_mib"]
    result = a.reconcile([], 8, PIN, manifest["sizing"], anchor)
    require(
        json.loads(json.dumps(result)) == a.read(a.SCORE / "summary.json"),
        "summary mismatch",
    )
    cases = []
    guards = []
    for i in range(8):
        block = a.SCORE / f"block-{i}"
        commands = {key: "" for key in a.block_ids(i)}
        durations = []
        for path in sorted(block.glob("*.started.json")):
            start = a.read(path)
            finish = a.read(
                path.with_name(path.name.replace(".started.", ".finished."))
            )
            raw = finish["raw"]
            action = a.decode(raw, manifest["sizing"]["cases"][start["key"]]["tokens"])
            commands[start["key"][:7]] += "".join(word[0] for word in action.split())
            durations.append(max(y - x for x, y in zip(start["start"], finish["end"])))
        for ident, actions in commands.items():
            cases.append(
                dict(id=ident, actions=actions, outcome=result["outcomes"][ident])
            )
        g = a.read(block / "guard.json")
        events = g["events"]
        times = [events["launch"], *[v[0] for v in g["samples"]], events["closed"]]
        swap = [v[1] for v in g["samples"]]
        free = [v[2] for v in g["samples"]]
        begin, end = [
            a.read(a.SCORE / f"block-{i}.rest-{suffix}.json")["stamp"]
            for suffix in ("start", "finished")
        ]
        guards.append(
            dict(
                block=i,
                calls=len(durations),
                samples=len(free),
                swap_mib=[min(swap), max(swap)],
                free_pct=[min(free), max(free)],
                entry_free_pct=[v[2] for v in a.read(block / "entry.json")["samples"]],
                max_gap_ns=max(
                    max(y - x for x, y in zip(t, u)) for t, u in zip(times, times[1:])
                ),
                rest_ns=min(y - x for x, y in zip(begin, end)),
                max_call_ns=max(durations),
                startup_ns=max(y - x for x, y in zip(times[0], events["ready"])),
                duration_ns=max(y - x for x, y in zip(times[0], times[-1])),
            )
        )
    paths = {
        p.relative_to(a.SCORE).as_posix(): digest(p)
        for p in a.SCORE.rglob("*")
        if p.is_file()
    }
    return dict(
        scoring=PIN,
        manifest=digest(a.FREEZE),
        v1_ledger=a.verify_v1(),
        preflight_ledger=ledger(manifest["hashes"]),
        score_ledger=ledger(paths),
        swap_anchor_mib=anchor,
        blocks=guards,
        cases=cases,
        metrics=metrics(result["outcomes"]),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--private", action="store_true")
    args = parser.parse_args()
    saved = json.loads((HERE / "outcomes-v2.json").read_bytes())
    if args.private:
        require(json.loads(json.dumps(private())) == saved, "private receipt mismatch")
    print(json.dumps(replay(saved), sort_keys=True))
