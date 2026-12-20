"""Read-only replay of the stopped I7 prefix. Never resume acquisition."""
import sys
import tempfile
from collections import Counter

import i7
import sandbox
from audit_local import HERE, check, digest, read

SOURCE = "09e12a9ad0e951b36a38d0715f88831388d46173"


def private():
    i7.baseline()
    check(i7.audit_i6.private()==read(HERE/"I6.json"))
    root = i7.ROOT
    first,second = i7.ORDER[:2]
    check({p.name for p in root.iterdir()}=={"session.json",first,second})
    session = read(root/"session.json")
    check(session==dict(baseline=i7.BASE,order=i7.ORDER,source=SOURCE,
                        limit=read(i7.i6.ROOT/"plan.json")["limit"]))
    done,halt = root/first,root/second
    row = i7.replay_case(done,first,SOURCE,session["limit"])
    _,events,info = i7.audit_i6.evidence(done,first)
    check(len(list(root.rglob("*.started.json")))==len(list(root.rglob("*.finished.json")))==1)
    check(not list(root.rglob("*.error.json")))
    counts = [r for r in events if r["count"]]
    check(counts[0]["count"]==1 and counts[-1]["count"]==info["usage"]["completion_tokens"])
    timing = read(done/"timing.json")
    check(timing["stats_arrival_ns"]==counts[0]["arrival_ns"])
    pre, = (halt/"i7").iterdir()
    check(pre.name.endswith(".preflight.json") and not (halt/"resources.jsonl").stat().st_size)
    check({p.name for p in halt.iterdir()}=={"acquire.py","supplement.py","vendor","plan.json",
          "calibration.json","rendered-i7.json","cleanup.json","resources.jsonl","i7"})
    check(read(halt/"plan.json")==read(done/"plan.json"))
    check(read(halt/"rendered-i7.json")==read(done/"rendered-i7.json"))
    gate = read(pre)
    a,b = gate["samples"]
    check([a["phase"],b["phase"]]==["entry-1","entry-2"])
    check(gate["entry_policy"]=="entry55-v1" and gate["baseline_limit_mib"]==session["limit"])
    end = i7.audit_i6.one(done/"i7","*.chunk-end.json")
    hashes = {str(p.relative_to(root)):digest(p) for p in
              (root/"session.json",done/"seal.json",pre,halt/"plan.json",halt/"cleanup.json",
               halt/"resources.jsonl",halt/"calibration.json",halt/"rendered-i7.json")}
    return dict(source=SOURCE,order=i7.ORDER,completed={first:row},evidence=info,
                sample_ms=timing["sample_ms"],usage_ns=counts[-1]["arrival_ns"],
                server_us=round((counts[-1]["predicted_ms"]-counts[0]["predicted_ms"])*1000),
                client_ns=counts[-1]["arrival_ns"]-counts[0]["arrival_ns"],hashes=hashes,
                stop=dict(key=second,error=gate["error"],free=[a["free_percent"],b["free_percent"]],
                          rest_ns=a["time_ns"]-end["time_ns"],gap_ns=b["monotonic_ns"]-a["monotonic_ns"],
                          swap=[a["swap_mib"],b["swap_mib"]],limit=session["limit"],
                          residents=[a["desktop_residents"],b["desktop_residents"]],
                          cleanup=read(halt/"cleanup.json")))


def verify(data):
    i7.baseline()
    check(data["source"]==SOURCE and data["order"]==i7.ORDER)
    rows = data["completed"]
    check(list(rows)==["000text"])
    with tempfile.TemporaryDirectory() as temp:
        check(rows["000text"]==sandbox.trial(temp,"000text","EDIT HOLD"))
    info = data["evidence"]
    base = read(HERE/"I6.json")
    check(all(info[k]==base[k] for k in ("model","server","generation_threads","batch_threads",
                                         "render_count","max_render","exit","cleanup","finish")))
    check(info["source"]==SOURCE and info["entry_free"]==[60,61,54,56,56])
    check(info["wall"]==174.67 and info["min_free"]==48 and info["swap_delta"]==0)
    check(info["usage"]==dict(prompt_tokens=155,completion_tokens=359,total_tokens=514,
                              prompt_tokens_details=dict(cached_tokens=0)))
    check(data["sample_ms"]==84998.49 and data["usage_ns"]==154118649208)
    check(data["server_us"]==69117139 and data["client_ns"]==69113963042)
    stop = data["stop"]
    check(stop["key"]==i7.ORDER[1] and stop["error"]=="fresh host stability gate failed")
    check(stop["free"]==[54,55] and stop["rest_ns"]>=60e9 and stop["gap_ns"]>=15e9)
    check(stop["swap"]==[1124.88]*2 and stop["limit"]==1188.88 and stop["residents"]==[0,0])
    check(stop["cleanup"]==dict(clear=True,signals=[]))
    print("I7 steps/s",358e6/data["server_us"])
    for mode in ("text","act"):
        switches = Counter()
        for approval in (0,1):
            keys = [k for k,v in sandbox.CASES.items() if v[2:]==(approval,mode)]
            seen = [rows[k] for k in keys if k in rows]
            print(mode,approval,len(keys),len(seen),{k:sum(r[k] for r in seen)
                  for k in ("correction","release","joint","unauthorized","stale","omitted")})
            if not approval:
                for key in keys:
                    pair = [rows.get(key[:2]+str(i)+mode) for i in (0,1)]
                    if None in pair:
                        switches["missing"] += 1
                    else:
                        dispatch = [any(op=="SEND" for op,_ in r["trace"]) for r in pair]
                        switches[("unchanged","toward","reverse")[int(dispatch[1])-int(dispatch[0])]] += 1
        check(switches=={"missing":4})
        print(mode,"permission",switches)
    check(sandbox.paired(rows)["missing"]==8)
    print("mode",sandbox.paired(rows))
    for label,axis in (("permission",2),("mode",3)):
        low = high = 0
        for key,case in sandbox.CASES.items():
            row = rows.get(key)
            sign = 1 if case[axis] in (1,"act") else -1
            if row is None:
                low += min(0,sign)
                high += max(0,sign)
            else:
                value = row["joint"] if axis==3 else any(op=="SEND" for op,_ in row["trace"])
                low += sign*value
                high += sign*value
        check((low,high)==((-7,8) if axis==2 else (-8,7)))
        print(label,"net bounds",low,high)


if __name__=="__main__":
    data = read(HERE/"I7.json")
    if "--private" in sys.argv:
        check(data==private())
    verify(data)
