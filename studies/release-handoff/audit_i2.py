"""Replay I2 independently of the scored profiles."""
from pathlib import Path
import re
import sys

import i2
from audit_local import check, digest, read

SOURCE = "a0b82438b07c0aa11ed033832abed75880ff0ea9"


def private():
    root = i2.ROOT
    block = root / "control"
    plan = read(root / "plan.json")
    stop = read(block / "STOP.json")
    start = read(block / (stop["chunk"]+".chunk-start.json"))
    end = read(block / (stop["chunk"]+".chunk-end.json"))
    entry = read(block / (start["preflight_id"]+".preflight.json"))
    log = (block / (stop["chunk"]+".log")).read_text()
    args = read(block / "args.json")
    check(args[-len(i2.FLAGS):] == i2.FLAGS and "--no-kv-offload" in args)
    check(args[args.index("--n-gpu-layers")+1] == "0")
    i2.placement(log)
    check(not entry["error"] and not any(x["desktop_residents"] for x in entry["samples"]))
    check(plan["scored"] == 0 and [v["id"] for v in start["items"]] == ["control"])
    check(stop["error"] == end["error"] and stop["alerts"] == end["alerts"])
    check(not list(block.glob("*.finished.json")) and not (root/"verified.json").exists())
    check(len(list(block.glob("*.started.json"))) == len(list(block.glob("*.error.json"))) == 1)
    check(read(root/"matched.json") == read(i2.inkling.SESSION/"rendered-pilot.json")["cases"])
    check("n_gen =" not in log and "prompt eval time" not in log)
    check("init sampler" in log and "tokens: text = 33, total = 33" in log)
    checkpoints = re.findall(r"created context checkpoint .*?n_tokens = (\d+)",log)
    return dict(source=plan["source"],model=plan["model"],server=plan["server"],
                matched=len(read(root/"matched.json")),checkpoints=list(map(int,checkpoints)),
                entry=[s["free_percent"] for s in entry["samples"]],
                seconds=end["samples"][-1][0],min_free=min(s[2] for s in end["samples"]),
                swap_delta=max(s[1] for s in end["samples"])-start["baseline"][0],
                alerts=end["alerts"],error=end["error"],exit=end["exit"],
                cleanup=read(root/"cleanup.json"),scored=0,
                hashes={p.name:digest(p) for p in sorted(block.iterdir())})


def verify(data):
    check(data["source"] == SOURCE and data["server"] == i2.SERVER_SHA)
    check(data["model"] == read(Path(__file__).with_name("I1.json"))["model"])
    check(data["matched"] == 17 and data["checkpoints"] == [10,29])
    check(data["entry"] == [63,63,57] and data["min_free"] == 50 and data["swap_delta"] == 0)
    check(data["alerts"] == ["chunk wall limit"] and data["seconds"] >= 300)
    check(data["error"] == "HTTP Error 503: Service Unavailable" and data["scored"] == 0)
    check(data["exit"] == 0 and data["cleanup"] == dict(clear=True,signals=[15]))
    print("I2 control timed out, zero scored, one termination signal and clean exit")


if __name__ == "__main__":
    data = read(Path(__file__).with_name("I2.json"))
    if "--private" in sys.argv:
        check(data == private())
    verify(data)
