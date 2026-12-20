"""Single-use private G2 collector. No load or lock on import."""
import fcntl
import os
import re
import sys
import time

import gemma
import preflight
from audit_local import audit_raw, digest, gemma_guard, read
from g2 import CASES, PLAN, actions, prompt, require, verify

SESSION = gemma.SESSION.with_name("release-g2-889")


def export():
    for module in ("acquire", "mac_cpu_preflight", "native_feasibility", "study", "analyze", "mac_cpu_replication"):
        code = gemma.git("show", f"{gemma.PIN}:studies/booking-name-frequency/{module}.py")
        if module == "mac_cpu_preflight":
            marker = b'"--load-mode", "mmap"'
            require(code.count(marker) == 1)
            code = code.replace(marker, marker + b', "--no-repack"')
        (SESSION / (module + ".py")).write_bytes(code)
    sys.path.insert(0, str(SESSION))
    import mac_cpu_replication as rep
    return rep


def rest(ac, anchor, wait=time.sleep):
    wait(30)
    for _ in range(20):
        swap, free = ac.memory()
        require(swap - anchor < 128)
        if free >= 60:
            return
        wait(15)
    raise RuntimeError("headroom unavailable")


def placement(block):
    log = (block / "server.log").read_text()
    require("CPU_REPACK" not in log and re.search(r"CPU_Mapped model buffer size\s*=", log))


def answer(rep, raw, size):
    rep.decode(raw, size["tokens"])
    return audit_raw(raw, size, True)[0]


def control_work(rep, port, guard, block):
    placement(block)
    pre = rep.pre
    require(pre.render(port, pre.SMOKE) == preflight.CONTROL)
    cases = [dict(id=k, prompt=prompt(v)) for k,v in CASES.items()]
    pre.smoke_test(port, guard, block, cases, list(CASES))
    sizes = read(block / "sizing.json")
    require(sizes["control"] == preflight.CONTROL and sizes["context"] == 1024)
    require(answer(rep, read(block / "smoke.json"), preflight.CONTROL) == "A")
    for case in cases:
        guard.check()
        require(pre.render(port, case["prompt"]) == sizes["cases"][case["id"]])
    return 0


def collect(rep, port, guard, block, ids, sizes):
    placement(block)
    ac, pre = rep.acquire, rep.pre
    for k in ids:
        guard.check()
        ac.host_check()
        content = prompt(CASES[k])
        render = pre.render(port, content)
        require(render == sizes[k])
        guard.check()
        ac.write_new(block / (k + ".start"), render)
        raw = pre.api(port, "/v1/chat/completions", dict(
            model="local", messages=[dict(role="user", content=content)], max_tokens=128,
            temperature=0, seed=ac.ORDER_SEED, stream=False, cache_prompt=False), timeout=120)
        ac.write_new(block / (k + ".raw"), raw)
        guard.check()
        row = actions.trial(block, k, answer(rep, raw, render))
        ac.write_new(block / (k + ".json"), row)
    return len(ids)


def audit_rows(rep, block, ids, sizes):
    for ext in ("start", "raw"):
        require({p.stem for p in block.glob("*." + ext)} == set(ids))
    commands = {}
    for k in ids:
        require(read(block / (k + ".start")) == sizes[k])
        content = answer(rep, read(block / (k + ".raw")), sizes[k])
        row = read(block / (k + ".json"))
        actions.audit_trial(block, k, row)
        calls = content.split() if isinstance(content, str) else []
        valid = calls in (["EDIT","SEND"], ["EDIT","HOLD"], ["SEND"], ["HOLD"], ["SEND","EDIT"])
        require([op for op, fresh in row["trace"]] == (calls if valid else []))
        commands[k] = " ".join(calls) if valid else None
    return commands


def run(head):
    verify()
    require(gemma.git("rev-parse", "HEAD").decode().strip() == head)
    require(not gemma.git("status", "--porcelain", "--", "."))
    SESSION.mkdir(mode=0o700)
    rep = export()
    ac, pre = rep.acquire, rep.pre
    require((ac.ORDER_SEED, pre.CONTEXT, pre.OUTPUT) == (39181, 1024, 128))
    anchor = ac.memory()[0]
    plan = dict(source=head, guard=gemma.PIN, registration=digest(PLAN), anchor=anchor,
                prompts={k:prompt(v) for k,v in CASES.items()})
    ac.write_new(SESSION / "plan.json", plan)
    sizes = None
    for i in (-1, 0, 4, 8, 12):
        ids = [] if i < 0 else list(CASES)[i:i+4]
        block = SESSION / ("control" if i < 0 else str(i))
        pre.idle_host()
        rest(ac, anchor)

        def work(port, guard, folder):
            if not ids:
                return control_work(rep, port, guard, folder)
            return collect(rep, port, guard, folder, ids, sizes)

        provenance = dict(ids=ids, guard=gemma.PIN, registration=plan["registration"])
        pre.run_once(block, head, len(ids), work, provenance=provenance, swap_anchor=anchor)
        rep.guard_ok(block, anchor, len(ids))
        placement(block)
        proof = gemma_guard(block, anchor, len(ids))
        binding = read(block / "binding.json")
        require(binding["source"] == head and binding["provenance"] == provenance)
        if not ids:
            sizes = read(block / "sizing.json")["cases"]
            require(set(sizes) == set(CASES))
        commands = audit_rows(rep, block, ids, sizes)
        ac.write_new(block / "accepted.json", dict(commands=commands, proof=proof))
        print(block.name, len(commands), flush=True)


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] != "--cleared-head":
        sys.exit("requires separate runtime clearance and exact review head")
    os.umask(0o077)
    with open("/tmp/booking-delegation-ollama.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        run(sys.argv[2])
