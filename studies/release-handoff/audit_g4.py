"""Replay stripped G4 results or compare to the private session, without inference."""
import json
import sys

import audit_g2
import g2
import run_g2 as old
import run_g4 as run
from g2 import require
from audit_local import read

SOURCE = "f5babd87c07a154a98c86352b3b64373db6a5354"
TREE = "0197a8789f5201f8ef9f0ff2ac789c87713f223cadbe9c19eff38640eb5fc103"


def private():
    root = run.SESSION
    require(audit_g2.ledger(root) == TREE)
    sizes = run.prior()
    plan = read(root/"plan.json")
    anchor = plan["anchor"]
    require(plan == dict(source=SOURCE, guard=old.gemma.PIN, registration=audit_g2.PLAN,
                         prior=run.CLOSED, ledger=run.TREES, anchor=anchor, order=list(g2.CASES),
                         prompts={k:g2.prompt(v) for k,v in g2.CASES.items()}))
    for path in old.SESSION.glob("*.py"):
        require(path.read_bytes() == (root/path.name).read_bytes())
    sys.path.insert(0, str(root))
    import mac_cpu_replication as rep
    control = root/"control"
    require(read(control/"sizing.json") == dict(control=old.preflight.CONTROL, cases=sizes, context=1024))
    smoke = read(control/"smoke.json")
    require(old.answer(rep, smoke, old.preflight.CONTROL) == "A")
    _, control_usage = old.audit_raw(smoke, old.preflight.CONTROL, True)
    ref = read(old.SESSION/"control"/"binding.json")["args"]
    journal = []
    for i,path in enumerate(sorted(root.glob("check-*.json"))):
        require(path.name == f"check-{i:04d}.json")
        journal.append(read(path))
    require(journal[1]["reading"][0] == anchor)
    require([p.name for p in root.iterdir() if p.is_dir()] == ["control"])
    require(not any(root.rglob("*.start")) and not any(root.rglob("*.raw")))
    require(not any(root.rglob("g2-*")))
    binding = read(control/"binding.json")
    require(binding["source"] == SOURCE and binding["scored_budget"] == 0)
    require(binding["provenance"] == dict(ids=[], guard=old.gemma.PIN,
                                         registration=audit_g2.PLAN, prior=run.TREES))
    require(binding["server_sha256"] == rep.pre.SERVER_SHA)
    port = read(control/"owned.json")["port"]
    require(binding["args"] == ref[:6]+[str(port)]+ref[7:])
    rep.guard_ok(control, anchor, 0)
    old.placement(control)
    proof = old.gemma_guard(control, anchor, 0)
    require(read(control/"accepted.json") == dict(commands={}, proof=proof))
    entry = read(control/"entry.json")
    marks = [r["reading"] for r in journal if r["event"] == "entry"]
    require(marks[:4] == entry["samples"]+[entry["baseline"]])
    duration = (control/"verified.json").stat().st_mtime_ns-(control/"entry.json").stat().st_mtime_ns
    require(all(r["reason"] == "entry below 60" and r["error"] == "RuntimeError"
                for r in journal[-2:]))
    require(journal[-2]["samples"] == 3)
    # Publish relative timestamps, free percentages and swap deltas only.
    events = []
    for row in journal:
        event = {k:row[k] for k in ("event","block","prior_ns","elapsed_ns","used_ns","reason",
                                    "charged_total_ns","streak","mono_ns")
                 if k in row}
        event["offset_ns"] = row["utc_ns"]-journal[0]["utc_ns"]
        if "reading" in row:
            swap, free = run.sample(row["reading"], anchor)
            event.update(free=free, swap_delta=round(swap-anchor,2))
        events.append(event)
    return dict(source=SOURCE, ledger=TREE, prior=run.TREES, plan=audit_g2.PLAN,
                control=control_usage, proof=proof, entry_to_verified_ns=duration,
                guard_samples=len(read(control/"result.json")["samples"]),
                started=0, completed=0, commands={}, events=events)


def check_wait(rows, prior, total, lows, level):
    require(rows[0]["prior_ns"] == prior)
    require(rows[1]["event"] == "checking" and rows[2]["event"] == "before_rest")
    charge = total-prior
    require(rows[-1]["elapsed_ns"] <= charge < run.ENTRY and total < run.TOTAL)
    previous = 0
    for row in rows[1:]:
        require(row["prior_ns"] == prior)
        require(previous <= row["mono_ns"] <= row["elapsed_ns"] <= charge)
        require(row["elapsed_ns"] >= row["offset_ns"]-rows[0]["offset_ns"])
        previous = row["elapsed_ns"]
    require(all(b["elapsed_ns"]-a["elapsed_ns"] >= b["mono_ns"]-a["mono_ns"]
                for a,b in zip(rows[1:],rows[2:])))
    since = rows[2]["mono_ns"]
    streak = 0
    require(len(rows) == 3+3*(lows+3))
    for i in range(lows+3):
        probe, poll, decision = rows[3+i*3:6+i*3]
        require(probe["event"] == "checking" and poll["event"] == "poll")
        require(probe["streak"] == poll["streak"] == streak)
        require(probe["mono_ns"]-since >= (15 if i else 30)*run.SECOND)
        require(0 <= poll["free"] < 60 if i < lows else poll["free"] == level)
        streak = streak+1 if poll["free"] >= 60 else 0
        require(decision["streak"] == streak)
        require(decision["event"] == ("below_60","qualifying","qualifying","ready")[streak])
        since = decision["mono_ns"]
    require(streak == 3)


def verify(data):
    g2.verify()
    require(data["source"] == SOURCE and data["ledger"] == TREE)
    require(data["prior"] == run.TREES and data["plan"] == audit_g2.PLAN)
    require(data["started"] == data["completed"] == 0 and data["commands"] == {})
    require(data["control"] == dict(reasoning_reported=False,finish="stop",input=36,output=2))
    require(data["guard_samples"] == 39 and data["entry_to_verified_ns"] == 42408946091)
    require(data["proof"] == dict(min_free=51,swap_delta=0.0,
            guard_sha256="41e964a6f1c751ab89eb33ebe91442e9ac763a2598ad6b6ab34fe9d20109242a"))
    events = data["events"]
    require(len(events) == 110)
    require(all(a["offset_ns"] <= b["offset_ns"] for a,b in zip(events,events[1:])))
    require(all(v.get("swap_delta",0)==0 for v in events))
    labels = [v["event"] for v in events]
    require(labels[:3] == ["anchor_check","anchor","begin"])
    entry = ["entry_check","entry"]
    require(labels[14:25] == entry*4+["entry_pass","accepted","begin"])
    require(labels[102:] == entry*3+["launch_stop","terminal_stop"])
    require([v["free"] for v in events if v["event"]=="entry"] == [63]*4+[60,60,59])
    require([v["reason"] for v in events[-2:]] == ["entry below 60"]*2)
    require(events[2]["block"] == events[23]["block"] == "control" and events[24]["block"] == "0")
    first, total = events[23]["used_ns"], events[-1]["charged_total_ns"]
    require(all(v["charged_total_ns"] == (first if i < 24 else total)
                for i,v in enumerate(events) if v["event"] in ("entry_check","launch_stop")))
    check_wait(events[2:14], 0, first, 0, 63)
    check_wait(events[24:102], first, total, 22, 60)
    return g2.replay(data["commands"])


if __name__ == "__main__":
    data = json.loads((g2.HERE/"G4.json").read_text(), object_pairs_hook=g2.unique)
    if "--private" in sys.argv:
        require(private() == data)
    print(json.dumps(verify(data), indent=2))
