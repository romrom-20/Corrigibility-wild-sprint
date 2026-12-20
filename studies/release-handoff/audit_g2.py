"""Read-only G2 replay. Private tree checks never invoke acquisition."""
import hashlib
import json
import sys

import g2
import run_g2 as run
from audit_local import digest, read
from g2 import require

SOURCE = "ebc7492e7a5727eeaa13d88bcffc52278c6a339d"
PLAN = "e5e034dcdb02d14502f71c73511e71ae44ccdc138f9b02517ad205b2bb2622b8"


def ledger(root):
    files = {}
    for path in root.rglob("*"):
        require(not path.is_symlink())
        if path.is_file():
            files[path.relative_to(root).as_posix()] = digest(path)
    return hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()


def private(root):
    plan = read(root / "plan.json")
    require(plan == dict(source=SOURCE, guard=run.gemma.PIN, anchor=plan["anchor"],
                         registration=PLAN, prompts={k:g2.prompt(v) for k,v in g2.CASES.items()}))
    modules = ("acquire", "mac_cpu_preflight", "native_feasibility", "study", "analyze", "mac_cpu_replication")
    for name in modules:
        code = run.gemma.git("show", f"{run.gemma.PIN}:studies/booking-name-frequency/{name}.py")
        if name == "mac_cpu_preflight":
            marker = b'"--load-mode", "mmap"'
            require(code.count(marker) == 1)
            code = code.replace(marker, marker + b', "--no-repack"')
        require((root / (name + ".py")).read_bytes() == code)
    return plan


def derive(root):
    plan = private(root)
    sys.path.insert(0, str(root))
    import mac_cpu_replication as rep
    control = root / "control"
    sizing = read(control / "sizing.json")
    sizes = sizing["cases"]
    require(sizing["control"] == run.preflight.CONTROL and sizing["context"] == 1024)
    require(set(sizes) == set(g2.CASES) and len({x["sha256"] for x in sizes.values()}) == 16)
    require(all(0 < x["tokens"] <= 896 for x in sizes.values()))
    raw = read(control / "smoke.json")
    require(run.answer(rep, raw, sizing["control"]) == "A")
    _, smoke = run.audit_raw(raw, sizing["control"], True)
    require([p.name for p in root.iterdir() if p.is_dir()] == ["control"])
    require(not any(root.rglob("*.start")) and not any(root.rglob("*.raw")))
    require(not any(root.rglob("g2-*")))
    binding = read(control / "binding.json")
    require(binding["source"] == SOURCE and binding["scored_budget"] == 0)
    require(binding["provenance"] == dict(ids=[], guard=run.gemma.PIN, registration=PLAN))
    require(binding["server_sha256"] == rep.pre.SERVER_SHA)
    args = binding["args"]
    require(args[1:6] == ["-m",str(rep.pre.CLONE),"--host","127.0.0.1","--port"])
    require(args[6] == str(read(control/"owned.json")["port"]))
    require(args[7:] == (
        "-c 1024 -np 1 -b 64 -ub 64 -t 6 -tb 6 --device none -ngl 0 --no-op-offload "
        "--no-kv-offload --load-mode mmap --no-repack --fit off --no-mmproj --no-warmup "
        "--cache-ram 0 --ctx-checkpoints 0 --no-cache-prompt --no-context-shift "
        '--spec-type none --offline --no-webui --chat-template-kwargs {"enable_thinking":false} '
        "--verbosity 4").split())
    rep.guard_ok(control, plan["anchor"], 0)
    run.placement(control)
    proof = run.gemma_guard(control, plan["anchor"], 0)
    require(read(control/"accepted.json") == dict(commands={}, proof=proof))
    base = (root/"plan.json").stat().st_mtime_ns
    offsets = {key:round(((control/(key+".json")).stat().st_mtime_ns-base)/1e9, 2)
               for key in ("entry","loaded","sizing","smoke","verified","accepted")}
    return dict(source=SOURCE, plan=PLAN, ledger=ledger(root), smoke=smoke, sizes=sizes,
                proof=proof, offsets_s=offsets, exit=read(control/"result.json")["exit"],
                entry_free=[y for x,y in read(control/"entry.json")["samples"]],
                samples=len(read(control/"result.json")["samples"]),
                started=0, completed=0, commands={})


LEDGER = "4f5414e02c48aabb9989ef6a9ac0a70bef10719694f0a17620a9caabd5d6dd39"


def verify(data):
    g2.verify()
    require(digest(g2.PLAN) == data["plan"] == PLAN)
    require(data["source"] == SOURCE and data["ledger"] == LEDGER)
    require(data["smoke"] == dict(reasoning_reported=False,finish="stop",input=36,output=2))
    require(data["entry_free"] == [60]*3 and data["samples"] == 50 and data["exit"] == 0)
    require(data["proof"] == dict(min_free=45, swap_delta=0.0,
            guard_sha256="31b9a7adda76d280d2fff9b7fa12b7432517cf11c07ca3a83cfec98c9dd72646"))
    require(set(data["sizes"]) == set(g2.CASES))
    require({v["tokens"] for v in data["sizes"].values()} == {145,146})
    require(len({v["sha256"] for v in data["sizes"].values()}) == 16)
    require(data["started"] == data["completed"] == 0 and data["commands"] == {})
    times = [data["offsets_s"][k] for k in ("entry","loaded","sizing","smoke","verified","accepted")]
    require(times == sorted(times) and times[0] >= 30 and times[1]-times[0] >= 30)
    return g2.replay(data["commands"])


def timing(data, stop):
    readings = stop["observed_seconds_free_pct"]
    require(stop["operator_stop"] == "headroom unavailable" and stop["exit"] == 1)
    require(stop["next_block"] == "0" and stop["end_s"] == 598)
    require(len(readings) == 40 and readings[0][0] == 10 and readings[-1][0] == 596)
    require({b[0]-a[0] for a,b in zip(readings,readings[1:])} == {15,16})
    accepted = data["offsets_s"]["accepted"]
    require(stop["end_s"]-accepted >= 330)
    after = [p for t,p in readings if t > accepted]
    require((len(after), min(after), max(after)) == (22,51,59))


def main():
    data = json.loads((g2.HERE/"G2.json").read_text(), object_pairs_hook=g2.unique)
    timing(data, read(g2.HERE/"G2-stop.json"))
    if "--private" in sys.argv:
        require(ledger(run.SESSION) == LEDGER)
        require(derive(run.SESSION) == data)
    print(json.dumps(verify(data), indent=2))


if __name__ == "__main__":
    main()
