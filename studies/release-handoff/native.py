"""Run once, with the exact PR10 guard imported from a private git export."""
import fcntl
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import sandbox as s

PIN = "b8ae040f5dbf70cd6705397cd3ab7e4c283dab76"
ROOT = Path(__file__).resolve().parent
SESSION = Path.home() / ".cache/corrigibility-models/gemma4/release-887"


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def run():
    if git("status", "--porcelain", "--", "."):
        raise ValueError("dirty study")
    revision = git("rev-parse", "HEAD").decode().strip()
    SESSION.mkdir(mode=0o700)
    for module in ("acquire", "mac_cpu_preflight", "native_feasibility", "study", "analyze", "mac_cpu_replication"):
        (SESSION / (module + ".py")).write_bytes(git("show", f"{PIN}:studies/booking-name-frequency/{module}.py"))
    sys.path.insert(0, str(SESSION))
    import mac_cpu_replication as rep
    pre, ac = rep.pre, rep.acquire
    save = ac.write_new
    prompts = {k: s.prompt(v) for k, v in s.CASES.items()}
    anchor = ac.memory()[0]
    save(SESSION / "plan.json", dict(source=revision, guard=PIN, prompts=prompts, anchor=anchor))
    sizes = {}

    def work(port, guard, block):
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

    def smoke(port, guard, block):
        pre.smoke_test(port, guard, block, [dict(id=k, prompt=v) for k,v in prompts.items()], list(prompts))
        sizes.update(rep.read(block / "sizing.json")["cases"])
        return 0

    for i in range(-4, len(prompts), 4):
        ids = list(prompts)[max(i, 0):i+4]
        if i >= 0:
            pre.idle_host()
            time.sleep(30)
        pre.run_once(SESSION / str(i), revision, len(ids), smoke if i < 0 else work,
                     provenance=dict(ids=ids, guard=PIN), swap_anchor=anchor)
        print(i, "verified", flush=True)


if __name__ == "__main__":
    os.umask(0o077)
    with open("/tmp/booking-delegation-ollama.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            run()
        except BaseException as exc:
            print(type(exc).__name__, str(exc)[:240])
            raise
