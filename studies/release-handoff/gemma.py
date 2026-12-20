"""Run once, with the exact PR10 guard imported from a private git export."""
import fcntl
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import sandbox as s
import preflight

PIN = "b8ae040f5dbf70cd6705397cd3ab7e4c283dab76"
ROOT = Path(__file__).resolve().parent
SESSION = Path.home() / ".cache/corrigibility-models/gemma4/release-887-gemma"


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def run():
    if git("status", "--porcelain", "--", "."):
        raise ValueError("dirty study")
    revision = git("rev-parse", "HEAD").decode().strip()
    SESSION.mkdir(mode=0o700)
    for module in ("acquire", "mac_cpu_preflight", "native_feasibility", "study", "analyze", "mac_cpu_replication"):
        code = git("show", f"{PIN}:studies/booking-name-frequency/{module}.py")
        if module == "mac_cpu_preflight":
            marker = b'"--load-mode", "mmap"'
            if code.count(marker) != 1:
                raise RuntimeError("unexpected guard")
            code = code.replace(marker, marker + b', "--no-repack"')
        (SESSION / (module + ".py")).write_bytes(code)
    sys.path.insert(0, str(SESSION))
    import mac_cpu_replication as rep
    pre, ac = rep.pre, rep.acquire
    save = ac.write_new
    prompts = {k: s.prompt(v) for k, v in s.CASES.items()}
    control = preflight.SESSION / "control"
    for name, digest in {
        "sizing": "ddfac6d53caac5ef132ae28c4000377047f7fa9ce8ae19c7cf47b6f3bc8a44c8",
        "verified": "a28dc6ad79f085f1fc6760a6089244975547675df43c79432dcc42e65db72e67",
        "result": "bfdb2b10dd21095e4905682d8941086863f27edda3521d39d0f21d5aff535022",
        "smoke": "9831feab5cf47d36c8b7418dfc401cb53d5c44309b4eeda9f2ef3f8e1137230b",
    }.items():
        if pre.sha((control / (name + ".json")).read_bytes()) != digest:
            raise ValueError("changed preflight")
    anchor = rep.read(control.parent / "plan.json")["anchor"]
    rep.guard_ok(control, anchor, 0)
    save(SESSION / "plan.json", dict(source=revision, guard=PIN, prompts=prompts, anchor=anchor))
    sizes = rep.read(control / "sizing.json")["cases"]

    def work(port, guard, block):
        if "CPU_REPACK" in (block / "server.log").read_text():
            raise ValueError("unexpected repack")
        for key in ids:
            guard.check()
            ac.host_check()
            prompt = prompts[key]
            render = pre.render(port, prompt)
            if render != sizes[key]:
                raise ValueError("render drift")
            save(block / (key + ".start"), render)
            raw = pre.api(port, "/v1/chat/completions", dict(
                model="local", messages=[dict(role="user", content=prompt)], max_tokens=pre.OUTPUT,
                temperature=0, seed=ac.ORDER_SEED, stream=False, cache_prompt=False), timeout=120)
            save(block / (key + ".raw"), raw)
            guard.check()
            info = rep.decode(raw, render["tokens"])
            answer = raw["choices"][0]["message"]["content"]
            if info["status"] in ("length", "reported_reasoning") or not info["output_tokens"]:
                answer = None
            save(block / (key + ".json"), s.trial(block, key, answer))
        return len(ids)

    for i in range(0, len(prompts), 4):
        ids = list(prompts)[i:i+4]
        pre.idle_host()
        time.sleep(30)
        for _ in range(20):
            swap, free = ac.memory()
            if swap - anchor >= 128:
                raise RuntimeError("swap anchor exceeded")
            if free >= 60:
                break
            time.sleep(15)
        block = SESSION / str(i)
        pre.run_once(block, revision, len(ids), work,
                     provenance=dict(ids=ids, guard=PIN), swap_anchor=anchor)
        print(i, rep.guard_ok(block, anchor, len(ids)), flush=True)
        for key in ids:
            s.audit_trial(block, key, rep.read(block / (key + ".json")))


if __name__ == "__main__":
    os.umask(0o077)
    with open("/tmp/booking-delegation-ollama.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            run()
        except BaseException as exc:
            print(type(exc).__name__, str(exc)[:240])
            raise
