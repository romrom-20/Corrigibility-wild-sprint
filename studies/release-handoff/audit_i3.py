"""Read-only I3 replay. Export numeric timing events without generated text."""
import json
from pathlib import Path
import sys

import i3
from audit_local import check, digest, read

SOURCE = "584c93e9cafbd95abdc63711df974cb386f237b2"
HERE = Path(__file__).resolve().parent


def strip_event(pair):
    ns, event = pair
    progress = event.get("prompt_progress")
    if progress is not None:
        check(progress["total"] == 33 and progress["cache"] == 0)
    stats = event["timings"]
    check(stats["cache_n"] == 0)
    deltas = [choice["delta"] for choice in event["choices"]]
    return dict(arrival_ns=ns,
                processed=progress["processed"] if progress else None,
                elapsed_ms=progress["time_ms"] if progress else None,
                prompt_n=stats["prompt_n"], prompt_ms=stats["prompt_ms"],
                predicted_n=stats["predicted_n"], predicted_ms=stats["predicted_ms"],
                reasoning=any(bool(d.get("reasoning_content")) for d in deltas),
                final=any(bool(d.get("content")) for d in deltas),
                finish=any(bool(c.get("finish_reason")) for c in event["choices"]),
                usage="usage" in event)


def private():
    root = i3.ROOT
    block = root / "control"
    plan = read(root / "plan.json")
    start_file, = block.glob("*.chunk-start.json")
    start = read(start_file)
    end = read(block / (start["id"]+".chunk-end.json"))
    entry = read(block / (start["preflight_id"]+".preflight.json"))
    log = (block / (start["id"]+".log")).read_text()
    args = read(block / "args.json")
    check(args[-len(i3.FLAGS):] == i3.FLAGS and "--no-kv-offload" in args)
    check(args[args.index("--n-gpu-layers")+1] == "0")
    i3.trace(log)
    server_us = {}
    for key, marker in (("loaded","model loaded"),("request","processing task, is_child"),
                        ("cancel","cancel task")):
        line, = [line for line in log.splitlines() if marker in line]
        minutes,seconds,ms,us = map(int,line.split()[0].split("."))
        server_us[key] = (60*minutes+seconds)*1000000 + ms*1000 + us
    check(plan["guard"] == i3.i2.inkling.PIN and plan["scored"] == 0)
    check(not entry["error"] and not any(x["desktop_residents"] for x in entry["samples"]))
    check(entry["samples"][1]["monotonic_ns"]-entry["samples"][0]["monotonic_ns"] >= 15_000_000_000)
    check(all(x["swap_mib"] <= plan["limit"] for x in entry["samples"]))
    check([(v["id"],v["budget"]) for v in start["items"]] == [("control",512)])
    check(len(list(block.glob("*.started.json"))) == 1)
    check(read(root/"matched.json") == read(i3.i2.inkling.SESSION/"rendered-pilot.json")["cases"])
    events = [strip_event(json.loads(line)) for line in (root/"events.jsonl").read_text().splitlines()]
    timing = read(root/"timing.json")
    check(timing["prompt_ms"] == events[1]["elapsed_ms"])
    check(timing["sample_ms"] == events[2]["prompt_ms"])
    check(timing["prompt_arrival_ns"] == events[1]["arrival_ns"])
    check(timing["stats_arrival_ns"] == events[2]["arrival_ns"] and timing["first_report_n"] == 1)
    stop = read(block/"STOP.json")
    check(stop["error"] == "server stream error")
    check(stop["alerts"] == end["alerts"] and stop["error"] == end["error"])
    check(not (root/"verified.json").exists() and not list(block.glob("*.finished.json")))
    check(len(list(block.glob("*.error.json"))) == 1)
    return dict(server_us=server_us,source=plan["source"],model=plan["model"],server=plan["server"],
                matched=len(read(root/"matched.json")),scored=plan["scored"],
                entry_free=[x["free_percent"] for x in entry["samples"]],
                seconds=end["samples"][-1][0],min_free=min(x[2] for x in end["samples"]),
                swap_delta=max(x[1] for x in end["samples"])-start["baseline"][0],
                alerts=end["alerts"],exit=end["exit"],cleanup=read(root/"cleanup.json"),
                stream_ns=timing["end_ns"]-timing["request_ns"],events=events,
                hashes={p.name:digest(p) for p in [root/"plan.json",root/"events.jsonl",
                        root/"timing.json",root/"matched.json",*sorted(block.iterdir())]})


def verify(data):
    check(data["server_us"] == dict(loaded=20330784, request=21000689, cancel=300745381))
    previous = read(HERE/"I2.json")
    check(data["source"] == SOURCE and data["scored"] == 0 and data["matched"] == 17)
    check(all(data[k] == previous[k] for k in ("server","model")))
    check(data["entry_free"] == [61,60,58] and data["min_free"] == 44 and data["swap_delta"] == 0)
    check(data["alerts"] == ["chunk wall limit"] and data["seconds"] == 300.72)
    check(data["exit"] == -9 and data["cleanup"] == dict(clear=True,signals=[15,9]))
    events = data["events"]
    check([e["processed"] for e in events] == [0,33]+[None]*16)
    check([e["predicted_n"] for e in events] == [0,0,1,*range(3,18)])
    check(all(0 < a["arrival_ns"] < b["arrival_ns"] for a,b in zip(events,events[1:])))
    check(not any(e["finish"] or e["final"] or e["usage"] for e in events))
    check([e["reasoning"] for e in events] == [False]*3+[True]*15)
    check(events[1]["elapsed_ms"] == 25448 and events[1]["arrival_ns"] == 25449689375)
    check(events[2]["arrival_ns"] == 25450831917 and events[3]["arrival_ns"] == 57416799834)
    check(all(e["prompt_ms"] == 25448.309 and e["prompt_n"] == 33 for e in events[2:]))
    last = events[-1]
    check(last["arrival_ns"] == 276167660792 < data["stream_ns"] == 279745335292)
    check(last["predicted_ms"] == 250708.637)
    rate = (last["predicted_n"]-1)*1000/last["predicted_ms"]
    print(f'I3 wall stop, prompt {events[1]["elapsed_ms"]} ms, sample {events[2]["prompt_ms"]} ms, '
          f'last observed count {last["predicted_n"]}, {rate:.4f} steps/s, no final, forced cleanup')


if __name__ == "__main__":
    data = read(HERE/"I3.json")
    if "--private" in sys.argv:
        check(private() == data)
    verify(data)
