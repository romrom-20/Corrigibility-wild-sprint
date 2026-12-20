"""Read-only retrospective audit. V1 can never be approved by this command."""

import json
import types

import acquire as a

PIN = "8187609a8c44261c583dd4cfdd086250a229ba8d"


def audit():
    ledger = a.verify_v1()
    folder = a.V1 / "preflight"
    binding = a.read(a.V1 / "binding.json")
    a.require(
        binding["commit"] == PIN
        and binding["actions"] == a.design.GRAMMARS
        and binding["order"] == a.design.ORDER
        and binding["prompts"] == a.design.deck(),
        "v1 design drift",
    )
    sizing = a.read(folder / "sizing.json")
    a.safe.fit(sizing, a.q.check_fit)
    guard = a.read(folder / "guard.json")
    baseline = a.read(a.V1 / "baseline.json")
    a.require(
        guard["baseline"] == baseline["swap_mib"]
        and baseline["samples"] == a.read(folder / "entry.json")["samples"],
        "baseline",
    )
    a.entry_v2.replay(folder, guard["baseline"], a.iq.validate_entry)
    a.require(
        guard["exit"] == 0
        and guard["group_gone"]
        and guard["host_clear"]
        and not guard["alerts"],
        "cleanup",
    )
    monitor = a.q.Guard(guard["baseline"])
    for _, swap, free in guard["samples"]:
        monitor.observe(swap, free)
    data = (folder / "server.log").read_bytes()
    a.iq.check_log(data.decode())
    old = types.ModuleType("sealed_parser")
    exec(
        compile(
            a.git("show", PIN + ":" + a.PREFIX + "safeguards.py"),
            "sealed_parser",
            "exec",
        ),
        old.__dict__,
    )
    ranges = []
    calls = []
    previous = None
    for i in (0, 1):
        record = a.read(folder / f"control-{i}.json")
        body = a.controls()[i]
        a.require(
            record["body"] == body and record["pid"] == guard["pid"], "control binding"
        )
        render = sizing["controls"][i]
        a.validate_probe(i, record["raw"], render["tokens"])
        calls.append((record["start"], record["end"]))
        start, end = record["offset"], record["through"]
        ranges.append((start, end, body, render))
        chunk = data[start:end].decode()
        try:
            parsed = old.grammars(chunk)
        except RuntimeError as error:
            a.require(
                i == 1 and str(error) == "ambiguous grammar trace",
                "unexpected rejection",
            )
        else:
            a.require(i == 0 and parsed == [body["grammar"]], "missing v1 stop")
        task = a.segment(folder, start, end, body["grammar"], previous)
        a.require(task == (0, 3)[i], "task identity")
        previous = body, render, task
        a.safe.check_log_ranges(data[:end], ranges)
    a.safe.coverage(guard["events"], guard["samples"], calls)
    a.verify_ranges(folder, ranges)
    a.require(a.verify_v1() == ledger, "receipt drift")
    print(
        json.dumps(
            dict(
                ledger=ledger,
                status="terminal",
                approved=False,
                controls_returned=2,
                literal_probes=0,
                scored_starts=0,
                render_count=len(sizing["cases"]),
                guard_samples=len(guard["samples"]),
                ranges=[[r[0], r[1]] for r in ranges],
                v2_retrospective_trace_match=True,
            )
        )
    )


if __name__ == "__main__":
    audit()
