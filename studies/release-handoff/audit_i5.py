"""Replay stripped I5 deltas and optionally compare the two private streams."""
import json
import statistics
import sys

import audit_i4
import i4
import i5
from audit_local import check, read

HERE = audit_i4.HERE
SOURCE = "207c3bd8a612cfb4d404ed46e201aac5c46431d9"


def prefix(root):
    parts = {"reasoning_content": [], "content": []}
    for line in (root/"events.jsonl").read_text().splitlines():
        for choice in json.loads(line)[1]["choices"]:
            for key in parts:
                parts[key].append(choice["delta"].get(key) or "")
    result = tuple("".join(values) for values in parts.values())
    check(any(result))
    return result


def private():
    check(audit_i4.private() == read(HERE/"I4.json"))
    prior = read(i4.ROOT/"control/args.json")
    cmd = read(i5.ROOT/"control/args.json")
    baseline = prior.copy()
    baseline[baseline.index("--port")+1] = cmd[cmd.index("--port")+1]
    check(i5.change(baseline,prior) == cmd)
    for root,n in ((i4.ROOT,10),(i5.ROOT,1)):
        log, = (root/"control").glob("*.log")
        i5.threads(log.read_text(),n)
    return dict(audit_i4.private(i5.ROOT),generation_threads=1,batch_threads=10,
                prefix_equal=prefix(i4.ROOT) == prefix(i5.ROOT))


def compare(data):
    events = data["events"]
    stop = next(i for i,row in enumerate(events) if row["count"] == 8)
    rows = events[2:stop+1]
    check([r["count"] for r in rows] in ([1,3,4,5,6,7,8],list(range(1,9))))
    total = data["generation"]
    for key in (*audit_i4.TOTALS,"elapsed_ns"):
        check(total[key] == sum(r[key] for r in rows[1:]) and all(r[key]>=0 for r in rows))
    for a,b in zip(rows,rows[1:]):
        check(b["elapsed_ns"] == b["arrival_ns"]+b["snapshot_lag_ns"]-a["arrival_ns"]-a["snapshot_lag_ns"])
        check(b["predicted_ms"] > a["predicted_ms"])
    last = 0
    intervals = []
    for i,b in enumerate(rows):
        if b["count"] < 3:
            continue
        a = rows[last]
        step = (b["predicted_ms"]-a["predicted_ms"])/1000
        intervals.append(step)
        cpu,reads,faults,pages = [sum(r[k] for r in rows[last+1:i+1]) for k in audit_i4.TOTALS]
        print(a["count"],b["count"],round(step,6),round((b["arrival_ns"]-a["arrival_ns"])/1e9,6),
              round(cpu/1e9,3),round(reads/2**20,3),faults,pages)
        last = i
    print("total, median individual, capacity",sum(intervals),statistics.median(intervals[1:]),
          8+int((300-data["elapsed"])*7/sum(intervals)))


if __name__ == "__main__":
    base = read(HERE/"I4.json")
    data = read(HERE/"I5.json")
    if "--private" in sys.argv:
        check(data == private())
    audit_i4.verify(base)
    check(data["source"] == SOURCE and data["scored"] == 0)
    check(all(data[k] == base[k] for k in ("model","server","usage","finish","exit","cleanup","alerts","verified")))
    check(data["generation_threads"] == 1 and data["batch_threads"] == 10)
    check(data["elapsed"] < 300 and data["swap_delta"] <= 128)
    check(min(data["entry_free"][:2]+data["entry_free"][-1:]) >= 55)
    check(data["prefix_equal"] is True and data["swap_delta"] == 0 and data["min_free"] == 51)
    check(data["entry_free"] == [67,67,52,56,56] and data["elapsed"] == 47.95)
    check(data["timing"]["sample_ms"] == 23739.983)
    check(data["generation"]["cpu_ns"] == 1277581250 and data["generation"]["pageins"] == 12544)
    check(data["generation"]["faults"] == 21943 and data["generation"]["read_bytes"] == 207454208)
    check(data["generation"]["threads"] == [27,27] and data["generation"]["running_max"] == 1)
    check([e["predicted_ms"] for e in data["events"]][2:9] ==
          [0.001,464.419,668.949,918.438,1251.124,1469.946,1686.169])
    for key in ("count","progress","final","usage","reasoning"):
        check([e[key] for e in data["events"]] == [e[key] for e in base["events"]])
    compare(base)
    compare(data)
