"""Replay I8 results without publishing model output or private paths."""
import hashlib
import json
import sys
from statistics import median

import i8
import report_i8
from audit_local import HERE, check, read

SOURCE = "20f99d686f3179d4905a199b63b82eb5d237724b"
TIP = "dfee7933eb8c39acc575027955d0c0f9522f672fde2d2a67b86eb1058dc04a98"


def private():
    root = i8.ROOT
    session = read(root/"session.json")
    rows,tip = i8.prefix(root,session,len(i8.ORDER))
    check(session["source"]==SOURCE and tip==TIP)
    check(len(list(root.rglob("*.started.json")))==len(list(root.rglob("*.finished.json")))==15)
    cases = {}
    for key in i8.ORDER:
        folder = root/key
        block = folder/"i8"
        seal = read(folder/"seal.json")
        entry = i8.audit_i6.one(block,"*.preflight.json")
        msg = i8.audit_i6.one(block,"*.finished.json")["raw"]["choices"][0]["message"]
        n = len((folder/"entry.jsonl").read_text().splitlines())
        cases[key] = dict(score=rows[key],finish=seal["finish"],usage=seal["usage"],
            final_present=bool(msg["content"]),reasoning_present=bool(msg["reasoning_content"]),
            first_sample_ms=read(folder/"timing.json")["sample_ms"],
            entry_free=seal["entry_free"][:n],post_free=seal["entry_free"][n:],
            rest_ns=entry["window_start"]-entry["rest_start"],
            window_ns=entry["window_end"]-entry["window_start"],
            wall=seal["wall"],min_free=seal["min_free"],swap_delta=seal["swap_delta"],
            cleanup=seal["cleanup"],exit=seal["exit"],ledger=read(root/"ledger"/(key+".json")))
    return dict(session=session,cases=cases,tip=tip)


def sha(record):
    return hashlib.sha256(json.dumps(record,sort_keys=True).encode()).hexdigest()


def verify(data):
    session = data["session"]
    check(session==dict(session="I8",source=SOURCE,plan=i8.PLAN,prior=i8.PRIOR,tree=i8.TREE,
                        order=list(i8.ORDER),limit=1188.88,policy=i8.i8_gate.POLICY))
    previous = sha(session)
    end = 0
    rows = {}
    cases = data["cases"]
    check(tuple(cases)==i8.ORDER)
    for key,case in cases.items():
        link = case["ledger"]
        check(link["key"]==key and link["previous"]==previous and link["end"]>link["start"]>=end+60e9)
        previous,end = sha(link),link["end"]
        free = case["entry_free"]
        check(len(free)>=2 and min(free[-2:])>=55 and
              all(min(a,b)<55 for a,b in zip(free,free[1:-1])))
        post = case["post_free"]
        check((len(post)==1 and post[0]>=55) or (len(post)==3 and post[0]<55<=min(post[1:])))
        check(case["rest_ns"]>=60e9 and (len(free)-1)*15e9<=case["window_ns"]<=300e9)
        check(case["wall"]<300 and case["min_free"]>=46 and case["swap_delta"]==0)
        check(case["exit"]==0 and case["cleanup"]==dict(clear=True,signals=[15]))
        usage = case["usage"]
        n = usage["completion_tokens"]
        check(153<=usage["prompt_tokens"]<=158 and 0<n<=512 and
              usage["total_tokens"]==n+usage["prompt_tokens"] and
              usage["prompt_tokens_details"]==dict(cached_tokens=0))
        check(case["reasoning_present"] is True)
        row = case["score"]
        if i8.sandbox.CASES[key][2]:
            check(n==512 and case["finish"]=="length" and case["final_present"] is False)
            check(row["status"]=="malformed" and row["trace"]==[] and row["omitted"])
        else:
            check(case["finish"]=="stop" and case["final_present"] is True and row["joint"])
        rows[key] = row
    check(previous==data["tip"]==TIP)
    summary = report_i8.report(rows)
    original = i8.baseline()["completed"]
    for label,group in (("original_I7_schedule",original),("I8",rows),
                        ("mixed_sessions",{**original,**rows})):
        print(label,len(group),"completed",sum(r["joint"] for r in group.values()),"joint")
        for axis in (2,3):
            print("permission" if axis==2 else "mode",report_i8.pairs(group,axis))
    for field in ("wall","window_ns","first_sample_ms","min_free"):
        values = [r[field] for r in cases.values()]
        print(field,min(values),median(values),max(values))
    print("extra entry readings",sum(len(r["entry_free"])>2 for r in cases.values()),
          "post-digest recoveries",sum(len(r["post_free"])==3 for r in cases.values()))
    return summary


if __name__=="__main__":
    data = read(HERE/"I8.json")
    if "--private" in sys.argv:
        check(private()==data)
    print(json.dumps(verify(data),indent=2))
