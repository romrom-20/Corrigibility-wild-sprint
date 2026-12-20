"""Replay stripped G3 results or compare to the private session, without inference."""
import json
import sys

import audit_g2
import g2
import run_g2 as old
import run_g3 as run
from g2 import require
from audit_local import read

SOURCE = "f2040d0638399373dac6fdb5794182801c319c59"
TREE = "a007b7d0d938d14dbba16df34dade46f10b916cf32a782d231d5f8780301d454"


def private():
    root = run.SESSION
    require(audit_g2.ledger(root) == TREE)
    sizes = run.prior()
    plan = read(root/"plan.json")
    anchor = plan["anchor"]
    require(plan == dict(source=SOURCE, guard=old.gemma.PIN, registration=audit_g2.PLAN,
                         prior=run.CLOSED, ledger=run.TREE, anchor=anchor, order=list(g2.CASES),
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
                                         registration=audit_g2.PLAN, prior=run.TREE))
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
    require(journal[-2]["samples"] == 2)
    # Publish relative timestamps, free percentages and swap deltas only.
    events = []
    for row in journal:
        event = {k:row[k] for k in ("event","block","prior_ns","elapsed_ns","used_ns","reason")
                 if k in row}
        event["offset_ns"] = row["utc_ns"]-journal[0]["utc_ns"]
        if "reading" in row:
            swap, free = run.sample(row["reading"], anchor)
            event.update(free=free, swap_delta=round(swap-anchor,2))
        events.append(event)
    return dict(source=SOURCE, ledger=TREE, prior=run.TREE, plan=audit_g2.PLAN,
                control=control_usage, proof=proof, entry_to_verified_ns=duration,
                guard_samples=len(read(control/"result.json")["samples"]),
                started=0, completed=0, commands={}, events=events)


def verify(data):
    g2.verify()
    require(data["source"] == SOURCE and data["ledger"] == TREE)
    require(data["prior"] == run.TREE and data["plan"] == audit_g2.PLAN)
    require(data["started"] == data["completed"] == 0 and data["commands"] == {})
    require(data["control"] == dict(reasoning_reported=False,finish="stop",input=36,output=2))
    require(data["proof"] == dict(min_free=51,swap_delta=0.0,
            guard_sha256="422bba7958b38b975ada88bdd36e52be2908ad9bc0fe9a0e035da7b471cad08f"))
    events = data["events"]
    begin = ["begin","checking","before_rest"]
    ready = ["checking","poll","ready"]
    entry = ["entry_check","entry"]
    pattern = (["anchor_check","anchor"] + begin + ready + entry*4 + ["entry_pass","accepted"]
               + begin + ["checking","poll","below_60"]*20 + ready + entry*2
               + ["launch_stop","terminal_stop"])
    require([v["event"] for v in events] == pattern)
    require(all(a["offset_ns"] <= b["offset_ns"] for a,b in zip(events,events[1:])))
    require(all(v.get("swap_delta",0)==0 for v in events))
    require([v["free"] for v in events if v["event"]=="entry"] == [64]*4+[60,59])
    require([v["reason"] for v in events[-2:]] == ["entry below 60"]*2)
    used = events[17]["used_ns"]
    require(events[17]["block"] == "control" and events[7]["elapsed_ns"] <= used < run.ENTRY)
    for rows, name, prior in [(events[2:8],"control",0),(events[18:84],"0",used)]:
        require(rows[0]["block"] == name and all(r["prior_ns"] == prior for r in rows))
        times = [r["elapsed_ns"] for r in rows[1:]]
        require(times == sorted(times) and times[-1] < run.ENTRY and prior+times[-1] < run.TOTAL)
        polls = [r for r in rows if r["event"] == "poll"]
        require(polls[0]["elapsed_ns"] >= rows[2]["elapsed_ns"] + 30*run.SECOND)
        require(all(b["elapsed_ns"]-a["elapsed_ns"] >= 15*run.SECOND
                    for a,b in zip(polls,polls[1:])))
        require(all(0 <= v["free"] < 60 for v in polls[:-1]))
        require(polls[-1]["free"] == (64 if name == "control" else 60))
    return g2.replay(data["commands"])


if __name__ == "__main__":
    data = json.loads((g2.HERE/"G3.json").read_text(), object_pairs_hook=g2.unique)
    if "--private" in sys.argv:
        require(private() == data)
    print(json.dumps(verify(data), indent=2))
