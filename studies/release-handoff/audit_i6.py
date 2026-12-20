"""Rebuild a full control from private receipts. Publish aggregate deltas only."""
import json
import sys
from hashlib import sha256

import audit_i4
import i2
import i3
import i5
import i6
from audit_local import HERE, check, digest, read

SOURCE = "1ebbe409c255dc929eaa904c0fad28068a26bdad"


def one(block,pattern):
    path, = block.glob(pattern)
    return read(path)


def evidence(root,key="control", *, readiness=None):
    deck = "control" if key=="control" else "i7"
    if readiness is not None:
        deck = "i8"
    block = root/deck
    plan = read(root/"plan.json")
    base = read(HERE/"I5.json")
    check(plan["guard"] == i2.inkling.PIN and plan["model"] == base["model"] and
          plan["server"] == base["server"] and plan["limit"] <= plan["anchor"]+64)
    prior = i2.inkling.SESSION
    prompt = read(prior/"plan.json")["prompts"][key]
    sizes = read(prior/"rendered-pilot.json")["cases"]
    check(read(root/"matched.json") == sizes and len(sizes)==17 and max(v["tokens"] for v in sizes.values())<=512)
    cmd = read(block/"args.json")
    expected = read(i5.ROOT/"control/args.json")
    port = expected.index("--port")+1
    expected[port] = cmd[port]
    check(cmd == expected)
    log, = block.glob("*.log")
    i5.trace(log.read_text())
    start = one(block,"*.chunk-start.json")
    end = one(block,"*.chunk-end.json")
    entry = one(block,"*.preflight.json")
    started = one(block,"*.started.json")
    receipt = one(block,"*.finished.json")
    check(start["id"] == end["id"] == started["chunk"] == receipt["chunk"] == log.stem)
    check(start["preflight_id"] == entry["id"] and not entry["error"])
    check(not list(block.glob("*.error.json")) and not (block/"STOP.json").exists())
    item, = start["items"]
    check(item["deck"] == deck and item["id"] == key and item["budget"] == 512 and item["prompt_sha256"] == sha256(prompt.encode()).hexdigest())
    check(all(started[k]==v for k,v in item.items()) and all(receipt[k]==item[k] for k in ("deck","id","budget")))
    samples = entry["samples"]
    free = [s["free_percent"] for s in samples]
    if readiness is not None:
        check(start["entry_policy"]==entry["entry_policy"])
        readiness(root,entry,plan)
    else:
        check(entry["baseline_limit_mib"] == plan["limit"] and entry["entry_policy"]=="entry55-v1")
        check(all(s["swap_mib"] <= plan["limit"] and not s["desktop_residents"] for s in samples))
        check(len(free) in (3,5) and min(free[:2]+free[-1:]) >= 55)
        check(samples[1]["monotonic_ns"]-samples[0]["monotonic_ns"] >= 15e9)
        if len(free)==5:
            check(free[2]<55<=free[3] and samples[3]["monotonic_ns"]-samples[2]["monotonic_ns"]>=30e9
                  and samples[4]["monotonic_ns"]-samples[3]["monotonic_ns"]>=15e9)
    check(end["exit"] == 0 and not end["alerts"] and not end["error"])
    check(read(root/"cleanup.json") == dict(clear=True,signals=[15]))
    wall = end["samples"][-1][0]
    swap = max(s[1] for s in end["samples"])-start["baseline"][0]
    check(wall<300 and swap<128 and start["baseline"]==[samples[-1]["swap_mib"],free[-1]])
    check(all(max(r[2] for r in end["samples"][i:i+3])>=25 for i in range(len(end["samples"])-2)))
    timing = read(root/"timing.json")
    events = list(map(json.loads,(root/"events.jsonl").read_text().splitlines()))
    resources = list(map(json.loads,(root/"resources.jsonl").read_text().splitlines()))
    check(all(a[k]<=b[k] for a,b in zip(resources,resources[1:]) for k in audit_i4.TOTALS))
    rows = audit_i4.summarize(resources,events,timing)
    progress = [r["progress"] for r in rows if r["progress"] is not None]
    check(progress == sorted(progress) and progress[0]==0 and progress[-1]==sizes[key]["tokens"])
    check(rows[-1]["usage"] and sum(r["usage"] for r in rows)==1)
    check(receipt["raw"]["usage"] == events[-1][1]["usage"])
    check(receipt["finish_reason"] == events[-2][1]["choices"][0]["finish_reason"])
    for field in ("content","reasoning_content"):
        check(receipt["raw"]["choices"][0]["message"][field] ==
              "".join(c["delta"].get(field) or "" for _,e in events for c in e["choices"]))
    return receipt,rows,dict(source=plan["source"],model=plan["model"],server=plan["server"],
        generation_threads=1,batch_threads=10,entry_free=free,wall=wall,swap_delta=swap,
        min_free=min(s[2] for s in end["samples"]),exit=end["exit"],cleanup=read(root/"cleanup.json"),
        render_count=len(sizes),max_render=max(v["tokens"] for v in sizes.values()),
        usage=receipt["raw"]["usage"],finish=receipt["finish_reason"],
        hashes={str(p.relative_to(root)):digest(p) for p in sorted(root.rglob("*"))
                if p.name != "seal.json" and p.is_file() and p.suffix in (".json",".jsonl",".log",".sse")})


def private():
    root = i6.ROOT
    receipt,rows,data = evidence(root)
    i6.Full().validate(receipt)
    check(read(root/"verified.json")==dict(control=True,scored=0) and read(root/"plan.json")["scored"]==0)
    timing = read(root/"timing.json")
    indices = [i for i,r in enumerate(rows) if r["count"]]
    counts = [rows[i]["count"] for i in indices]
    check(counts == sorted(counts) and counts[0]==1 and counts[-1]==data["usage"]["completion_tokens"])
    mid = min(indices,key=lambda i:abs(rows[i]["count"]-(counts[-1]+1)/2))
    def segment(a,b):
        x,y = rows[a],rows[b]
        return dict(first=x["count"],last=y["count"],server_us=round(1000*(y["predicted_ms"]-x["predicted_ms"])),
                    client_ns=y["arrival_ns"]-x["arrival_ns"],
                    **{k:sum(r[k] for r in rows[a+1:b+1]) for k in (*audit_i4.TOTALS,"elapsed_ns")})
    return dict(data,exact_A=True,scored=0,sample_ms=timing["sample_ms"],usage_ns=rows[-1]["arrival_ns"],
                halves=[segment(indices[0],mid),segment(mid,indices[-1])])


def verify(data):
    base = read(HERE/"I5.json")
    check(data["source"]==SOURCE and data["scored"]==0 and data["exact_A"] is True)
    check(all(data[k]==base[k] for k in ("model","server","generation_threads","batch_threads","cleanup","exit")))
    check(data["render_count"]==17 and data["max_render"]<=512 and data["finish"]=="stop")
    check(data["wall"]<300 and data["swap_delta"]<128 and data["min_free"]>=25)
    n = data["usage"]["completion_tokens"]
    check(0<n<=512 and data["usage"]==dict(prompt_tokens=33,completion_tokens=n,total_tokens=33+n,
                                         prompt_tokens_details=dict(cached_tokens=0)))
    first,last = data["halves"]
    check(first["first"]==1 and first["last"]==last["first"] and last["last"]==n)
    for segment in (first,last):
        check(segment["first"]<segment["last"] and min(segment.values())>=0)
        print(segment["first"],segment["last"],(segment["last"]-segment["first"])*1e6/segment["server_us"])
    elapsed = sum(r["server_us"] for r in data["halves"])/1e6
    check(data["sample_ms"]/1000+elapsed <= data["usage_ns"]/1e9 < data["wall"]+2)
    print("I6 exact A, zero scored",n,elapsed,(n-1)/elapsed)


if __name__=="__main__":
    data = read(HERE/"I6.json")
    if "--private" in sys.argv:
        check(private()==data)
    verify(data)
