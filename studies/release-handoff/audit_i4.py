"""Replay the resource diagnostic without exposing prompts, replies or PIDs."""
from pathlib import Path
import json
import sys

from audit_local import check, digest, read
import i4

HERE = Path(__file__).resolve().parent
SOURCE = "e3da9d3c4e913b5181c974c1f27eacef1f1b90ca"
TOTALS = ("cpu_ns","read_bytes","faults","pageins")


def interval(samples):
    first,last = samples[0],samples[-1]
    check(last["ns"] > first["ns"])
    result = {k:last[k]-first[k] for k in TOTALS}
    check(all(value >= 0 for value in result.values()))
    result.update(elapsed_ns=last["ns"]-first["ns"], samples=len(samples),
                  rss_range=[min(r["rss_bytes"] for r in samples),max(r["rss_bytes"] for r in samples)],
                  threads=[min(r["threads"] for r in samples),max(r["threads"] for r in samples)],
                  running_sum=sum(r["running"] for r in samples),
                  running_max=max(r["running"] for r in samples))
    return result


def summarize(samples,events,timing):
    check(all(a["ns"] < b["ns"] for a,b in zip(samples,samples[1:])))
    check(all(0 <= r["running"] <= r["threads"] and r["rss_bytes"] > 0 for r in samples))
    request, = [i for i,r in enumerate(samples) if r["phase"] == "request"]
    indices = [i for i,r in enumerate(samples) if r["phase"] == "event"]
    check(len(events) == len(indices))
    previous = request
    result = []
    for (arrival,event),i in zip(events,indices):
        check(samples[i]["arrival"] == arrival)
        lag = samples[i]["ns"] - timing["request_ns"] - arrival
        check(lag >= 0)
        stats = event.get("timings",{})
        result.append(dict(arrival_ns=arrival,snapshot_lag_ns=lag,
                           progress=event.get("prompt_progress",{}).get("processed"),
                           count=stats.get("predicted_n"),predicted_ms=stats.get("predicted_ms"),
                           reasoning=any(bool(c["delta"].get("reasoning_content")) for c in event["choices"]),
                           final=any(bool(c["delta"].get("content")) for c in event["choices"]),
                           usage=bool(event.get("usage")),**interval(samples[previous:i+1])))
        previous=i
    return result


def private(root=i4.ROOT):
    block=root/"control"
    plan=read(root/"plan.json")
    check(plan["guard"] == i4.i2.inkling.PIN and plan["scored"] == 0)
    start_file, = block.glob("*.chunk-start.json")
    start=read(start_file)
    end=read(block/(start["id"]+".chunk-end.json"))
    entry=read(block/(start["preflight_id"]+".preflight.json"))
    log=(block/(start["id"]+".log")).read_text()
    i4.i3.trace(log)
    check(read(block/"args.json")[-len(i4.i3.FLAGS):] == i4.i3.FLAGS)
    check([(item["id"],item["budget"]) for item in start["items"]] == [("control",8)])
    check(len(list(block.glob("*.started.json"))) == 1)
    check(not entry["error"] and not any(s["desktop_residents"] for s in entry["samples"]))
    check(all(s["swap_mib"] <= plan["limit"] for s in entry["samples"]))
    check(read(root/"matched.json") == read(i4.i2.inkling.SESSION/"rendered-pilot.json")["cases"])
    samples=[json.loads(line) for line in (root/"resources.jsonl").read_text().splitlines()]
    events=[json.loads(line) for line in (root/"events.jsonl").read_text().splitlines()]
    timing=read(root/"timing.json")
    rows=summarize(samples,events,timing)
    check(read(root/"verified.json") == dict(control=True,scored=0))
    check(not end["error"] and not (block/"STOP.json").exists())
    finished, = block.glob("*.finished.json")
    receipt=read(finished)
    check(receipt["finish_reason"] == "length" and receipt["budget"] == 8)
    check(receipt["raw"]["usage"] == events[-1][1]["usage"])
    check(receipt["raw"]["usage"] == dict(completion_tokens=8,prompt_tokens=33,total_tokens=41,
                                         prompt_tokens_details=dict(cached_tokens=0)))
    check(events[-2][1]["choices"][0]["finish_reason"] == "length")
    check([x[1].get("prompt_progress",{}).get("processed") for x in events[:2]] == [0,33])
    check(all(e["timings"]["prompt_ms"] == timing["sample_ms"]
              for _,e in events if e.get("timings",{}).get("predicted_n",0)))
    check(all(a[k]<=b[k] for a,b in zip(samples,samples[1:]) for k in TOTALS))
    check(len(samples)==len([s for s in samples if s["phase"] in ("spawn","request","event","poll")]))
    check(entry["samples"][1]["monotonic_ns"]-entry["samples"][0]["monotonic_ns"]>=15_000_000_000)
    check(entry["samples"][3]["monotonic_ns"]-entry["samples"][2]["monotonic_ns"]>=30_000_000_000)
    check(entry["samples"][4]["monotonic_ns"]-entry["samples"][3]["monotonic_ns"]>=15_000_000_000)
    check(all(t["cache"] == 0 for _,e in events if (t:=e.get("prompt_progress"))))
    sample_indices=[i for i,r in enumerate(samples) if r["phase"]=="event"]
    generation=interval(samples[sample_indices[2]:sample_indices[8]+1])
    return dict(source=plan["source"],model=plan["model"],server=plan["server"],
                calibration=read(root/"calibration.json"),scored=plan["scored"],
                entry_free=[s["free_percent"] for s in entry["samples"]],
                elapsed=end["samples"][-1][0], min_free=min(s[2] for s in end["samples"]),
                swap_delta=max(s[1] for s in end["samples"])-start["baseline"][0],
                exit=end["exit"],alerts=end["alerts"],cleanup=read(root/"cleanup.json"),
                verified=(root/"verified.json").exists(),resources=len(samples),
                max_read_span_ns=max(s["span_ns"] for s in samples),
                max_gap_ns=max(b["ns"]-a["ns"] for a,b in zip(samples,samples[1:])),
                timing={k:v for k,v in timing.items() if k not in ("request_ns","end_ns")},
                finish=receipt["finish_reason"],usage=receipt["raw"]["usage"],
                generation=generation,events=rows,hashes={p.name:digest(p) for p in [
                    root/"plan.json",root/"resources.jsonl",root/"events.jsonl",root/"timing.json",
                    root/"matched.json",root/"calibration.json",*sorted(block.iterdir())]})


def verify(data):
    base=read(HERE/"I3.json")
    check(data["source"] == SOURCE and data["scored"] == 0)
    check(all(data[k] == base[k] for k in ("server","model")))
    cal=data["calibration"]
    check(cal["timebase"] == [125,3] and .90 < cal["cpu_ns"]/cal["reference_ns"] < 1.10)
    check(cal["read_bytes"] >= 8<<20 and cal["mean_poll_ns"] < 2_000_000)
    check(cal["rss_bytes"] >= 12<<20 and cal["threads"] >= 1 and cal["faults"]>0)
    check(data["verified"] and data["exit"] == 0 and data["cleanup"] == dict(clear=True,signals=[15]))
    check(data["entry_free"] == [62,62,54,56,57] and data["min_free"] == 51)
    check(data["swap_delta"] == 0 and not data["alerts"] and data["elapsed"] < 300)
    check(data["finish"] == "length" and data["usage"] == dict(completion_tokens=8,prompt_tokens=33,
          total_tokens=41,prompt_tokens_details=dict(cached_tokens=0)))
    events=data["events"]
    check([e["count"] for e in events] == [0,0,1,3,4,5,6,7,8,None,8])
    check([e["progress"] for e in events] == [0,33]+[None]*9)
    check([e["reasoning"] for e in events] == [False]*3+[True]*6+[False]*2)
    check(not any(e["final"] for e in events))
    check([e["usage"] for e in events] == [False]*10+[True])
    check(events[1]["arrival_ns"] == data["timing"]["prompt_arrival_ns"])
    check(events[2]["arrival_ns"] == data["timing"]["stats_arrival_ns"])
    check(0 < data["timing"]["prompt_ms"] <= data["timing"]["sample_ms"] <= events[2]["arrival_ns"]/1e6)
    for a,b in zip(events,events[1:]):
        check(a["arrival_ns"] < b["arrival_ns"])
        check(b["elapsed_ns"] == b["arrival_ns"]+b["snapshot_lag_ns"]-a["arrival_ns"]-a["snapshot_lag_ns"])
    rows=events[3:9]
    total=data["generation"]
    for key in (*TOTALS,"elapsed_ns"):
        check(total[key] == sum(r[key] for r in rows) and all(r[key] >= 0 for r in rows))
    check(total["samples"] == 1+sum(r["samples"]-1 for r in rows))
    check(total["rss_range"] == [min(r["rss_range"][0] for r in rows),max(r["rss_range"][1] for r in rows)])
    check(all(r["threads"] == total["threads"] == [27,27] for r in rows))
    check(all(a["predicted_ms"]<b["predicted_ms"] for a,b in zip(events[2:8],rows)))
    check(events[8]["predicted_ms"] == events[-1]["predicted_ms"] == 102271.16)
    check(total["cpu_ns"] == 880519641542 and total["read_bytes"] == 264515584)
    check(total["faults"] == 18317 and total["pageins"] == 16004)
    print("I4 length at 8, zero scored, 7 steps in %.3f s, %.2f CPU s, %.2f core equivalents, %.2f MiB reads" %
          (total["elapsed_ns"]/1e9,total["cpu_ns"]/1e9,total["cpu_ns"]/total["elapsed_ns"],
           total["read_bytes"]/2**20))


if __name__ == "__main__":
    data=read(HERE/"I4.json")
    if "--private" in sys.argv:
        check(data == private())
    verify(data)
