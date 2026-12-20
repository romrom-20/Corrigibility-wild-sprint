"""Isolated Inkling I1 acquisition using the pinned two-request CPU guard."""
import fcntl
import json
import os
from pathlib import Path
import sys
import time

import native
import sandbox as s

PIN = "3c691a4d419b47e907b1604c62c3f0ed02cc689e"
SESSION = Path.home() / ".cache/corrigibility-models/inkling-2-mini/release-887-i1"
SMOKE = {"tokens":33, "sha256":"f3d2f88c9257469f82fcb5bd413c6c21dad8290e813a9e5f111cbbccf864a742"}


def read(path):
    return json.loads(path.read_bytes())


def run():
    if native.git("status", "--porcelain", "--", "."):
        raise RuntimeError("dirty study")
    revision = native.git("rev-parse", "HEAD").decode().strip()
    SESSION.mkdir(mode=0o700)
    (SESSION / "vendor/name").mkdir(parents=True)
    for name in ("acquire.py", "supplement.py", "vendor/name/acquire.py", "vendor/name/study.py"):
        code = native.git("show", f"{PIN}:studies/booking-inkling/{name}")
        (SESSION / name).write_bytes(code)
    sys.path.insert(0, str(SESSION))
    import supplement as guard
    a = guard.a
    if a.sha(a.SERVER.read_bytes()) != "db4f1515ac8e1b1e7ef9ede821f76b55482a19b5a2c63ba2598e6e5d483b7968":
        raise RuntimeError("server changed")
    study = guard.importlib.util.spec_from_file_location("study", SESSION / "vendor/name/study.py")
    module = guard.importlib.util.module_from_spec(study)
    study.loader.exec_module(module)
    host = guard.module_host(module)
    host.host_check()
    if host.desktop_models():
        raise RuntimeError("busy host")
    anchor = host.memory()[0]
    prompts = {"control":a.SMOKE, **{k:s.prompt(v) for k,v in s.CASES.items()}}
    rows = [dict(id=k,prompt=v) for k,v in prompts.items()]
    a.source = lambda deck: (module, rows, list(prompts))
    a.write_new(SESSION / "plan.json", dict(source=revision, guard=PIN, anchor=anchor,
                                          model=a.DIGEST, prompts=prompts))
    # The upstream guard reads the sizing manifest before calling render.
    # Bootstrap only the previously verified off-deck control in a separate deck.
    a.write_new(SESSION / "rendered-control.json", dict(cases={"control":SMOKE}))
    render = a.render

    def size(port, prompt):
        if prompt == a.SMOKE:
            sizes = {k:render(port,v) for k,v in prompts.items()}
            if sizes["control"] != SMOKE or max(v["tokens"] for v in sizes.values()) > 512:
                raise RuntimeError("control or context mismatch")
            a.write_new(SESSION / "rendered-pilot.json", dict(cases=sizes))
        return render(port,prompt)

    a.render = size
    keys = list(s.CASES)
    for index in range(-2,16,2):
        ids = ["control"] if index < 0 else keys[index:index+2]
        deck = "control" if index < 0 else "pilot"
        items = [dict(deck=deck,id=k,budget=512,prompt_sha256=a.sha(prompts[k].encode())) for k in ids]
        time.sleep(guard.REST)
        host.host_check()
        if host.desktop_models():
            raise RuntimeError("resident model")
        block = SESSION / str(index)
        block.mkdir(mode=0o700)
        guard.run_chunk(block, items, anchor+64)
        host.host_check()
        if host.desktop_models():
            raise RuntimeError("cleanup failed")
        end, = block.glob("*.chunk-end.json")
        stats = read(end)
        if stats["error"] or stats["alerts"] or stats["exit"] not in (0,-15):
            raise RuntimeError("unverified block")
        for k in ids:
            record = read(block / (guard.receipt_key(deck,k,512)+".finished.json"))
            raw = record["raw"]
            usage = raw["usage"]
            choice, = raw["choices"]
            message = choice["message"]
            if (message["role"] != "assistant" or choice["finish_reason"] not in ("stop","length")
                    or not 0 < usage["completion_tokens"] <= 512
                    or usage.get("prompt_tokens_details",{}).get("cached_tokens") != 0):
                raise RuntimeError("invalid usage")
            if k == "control":
                if record["outcome"]["decision"] != "A":
                    raise RuntimeError("off-deck control failed")
            else:
                answer = message.get("content") if choice["finish_reason"] == "stop" else None
                row = s.trial(block,k,answer)
                s.audit_trial(block,k,row)
                a.write_new(block / (k+".json"),row)
        a.write_new(block / "verified.json",dict(ids=ids))
        print(index, "verified", flush=True)


if __name__ == "__main__":
    os.umask(0o077)
    with open("/tmp/booking-delegation-ollama.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        run()
