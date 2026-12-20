"""Replay stripped stop evidence or compare to private originals on acquisition host."""
import hashlib
import json
from pathlib import Path
import sys

import native
import sandbox as s

HERE = Path(__file__).resolve().parent
SOURCE = "67e4996ce588e5c998735052a273c27794424157"


def require(condition):
    if not condition:
        raise ValueError("inconsistent stop record")


def private():
    root = native.SESSION
    block = root / "-4"
    plan = json.loads((root / "plan.json").read_bytes())
    require(list(plan["prompts"]) == list(s.CASES))
    require(plan["prompts"] == {k:s.prompt(v) for k,v in s.CASES.items()})
    require({p.name for p in root.iterdir() if p.is_dir() and p.name != "__pycache__"} == {"-4"})
    require({p.name for p in block.iterdir()} ==
            {"entry.json", "owned.json", "binding.json", "result.json", "server.log"})
    binding = json.loads((block / "binding.json").read_bytes())
    require(binding["source"] == plan["source"] and binding["scored_budget"] == 0)
    return dict(source=plan["source"], guard=plan["guard"], anchor=plan["anchor"],
                model=binding["model_sha256"], server=binding["server_sha256"],
                entry=json.loads((block / "entry.json").read_bytes()),
                result=json.loads((block / "result.json").read_bytes()),
                schedule=list(plan["prompts"]), started=[],
                hashes={str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest()
                        for p in [root / "plan.json", *sorted(block.iterdir())]})


def verify(data):
    require(data["source"] == SOURCE and data["guard"] == native.PIN)
    require(data["model"] == "faff1a63667fac17ac5e777f47114688fcefea96e220e211aaa8d62c2c4561f1")
    require(data["server"] == "db4f1515ac8e1b1e7ef9ede821f76b55482a19b5a2c63ba2598e6e5d483b7968")
    require(data["schedule"] == list(s.CASES) and data["started"] == [])
    require(len(s.CASES) == 16)
    result = data["result"]
    require(data["entry"]["samples"] == [[data["anchor"], 62]] * 3)
    require(result["samples"][0] == data["entry"]["baseline"])
    require(result["guard"] == "Swap exceeded the fixed replication limit")
    require(result["error"] == "memory guard: " + result["guard"])
    require(not result["ready"] and result["scored"] == 0 and result["group_gone"])
    require(not result["forced_cleanup"] and result["exit"] == -15)
    print("Gemma stopped before readiness, 0/16 started, 8 missing pairs, minimum retained free",
          min(x[1] for x in result["samples"]))


if __name__ == "__main__":
    data = json.loads((HERE / "stop.json").read_bytes())
    if "--private" in sys.argv:
        require(private() == data)
    verify(data)
