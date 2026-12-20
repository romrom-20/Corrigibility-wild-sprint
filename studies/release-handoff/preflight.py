"""One off-deck control only. No path to a scored completion."""
import fcntl
import json
import os
import re
import sys

import native
import sandbox

SESSION = native.SESSION.with_name("release-887-norepack")
CONTROL = {"tokens": 36, "sha256": "db9ce4e1f53350e1ad99d830f82f8ef2e0ae2a916d69eb594818d7c0f518009d"}


def run():
    if native.git("status", "--porcelain", "--", "."):
        raise RuntimeError("dirty study")
    source = native.git("rev-parse", "HEAD").decode().strip()
    SESSION.mkdir(mode=0o700)
    for module in ("acquire", "study", "native_feasibility", "mac_cpu_preflight"):
        code = native.git("show", f"{native.PIN}:studies/booking-name-frequency/{module}.py")
        if module == "mac_cpu_preflight":
            marker = b'"--load-mode", "mmap"'
            if code.count(marker) != 1:
                raise RuntimeError("unexpected guard source")
            code = code.replace(marker, marker + b', "--no-repack"')
        (SESSION / (module + ".py")).write_bytes(code)
    sys.path.insert(0, str(SESSION))
    import mac_cpu_preflight as pre
    ac = pre.acquire
    anchor = ac.memory()[0]
    cases = [dict(id=k, prompt=sandbox.prompt(v)) for k,v in sandbox.CASES.items()]
    plan = dict(source=source, guard=native.PIN, anchor=anchor, scored=0,
                prompts=cases, variant="--no-repack")
    ac.write_new(SESSION / "plan.json", plan)

    def check(port, guard, block):
        log = (block / "server.log").read_text()
        if "CPU_REPACK" in log or not re.search(r"CPU_Mapped model buffer size\s*=", log):
            raise RuntimeError("no-repack placement unverified")
        if pre.render(port, pre.SMOKE) != CONTROL:
            raise RuntimeError("historical control rendering differs")
        pre.smoke_test(port, guard, block, cases, list(sandbox.CASES))
        sizes = json.loads((block / "sizing.json").read_text())
        if sizes["control"] != CONTROL:
            raise RuntimeError("control drift")
        for case in cases:
            guard.check()
            if pre.render(port, case["prompt"]) != sizes["cases"][case["id"]]:
                raise RuntimeError("pilot rendering drift")
        return 0

    pre.run_once(SESSION / "control", source, 0, check, provenance=plan, swap_anchor=anchor)


if __name__ == "__main__":
    os.umask(0o077)
    with open("/tmp/booking-delegation-ollama.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        run()
