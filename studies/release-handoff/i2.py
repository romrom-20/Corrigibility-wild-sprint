"""One unscored Inkling control with explicit CPU placement. No scored calls."""
import fcntl
import importlib.util
import json
import os
import re
import signal
import subprocess
import sys
import threading
import time

import inkling
import native

ROOT = inkling.SESSION.with_name("release-887-i2")
SERVER_SHA = "db4f1515ac8e1b1e7ef9ede821f76b55482a19b5a2c63ba2598e6e5d483b7968"
FLAGS = ["--device", "none", "--no-op-offload", "--verbosity", "4"]


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def placement(log):
    for pattern in (r"load_mode = mmap", r"CPU(?:_Mapped|_REPACK)? model buffer size\s*=",
                    r"\bCPU\s+compute buffer size\s*=", r"\bCPU\s+KV buffer size\s*="):
        require(re.search(pattern,log), "CPU placement unverified")
    require(not re.search(r"(?:MTL\d+|Metal|GPU\d*)\s+(?:model|compute|KV) buffer size|offloaded [1-9]",log,re.I),
            "device allocation")


class Shutdown:
    def __init__(self):
        self.lock = threading.Lock()
        self.sent = []
        self.pid = None

    def bind(self, proc):
        self.pid = proc.pid
        require(os.getpgid(proc.pid) == proc.pid, "process group mismatch")

    def send(self, proc, sig):
        with self.lock:
            require(proc.pid == self.pid, "not owned")
            if sig in self.sent or proc.poll() is not None:
                return
            require(os.getpgid(proc.pid) == self.pid, "changed group")
            self.sent.append(sig)
            os.killpg(proc.pid,sig)
            if sig == signal.SIGTERM:
                timer = threading.Timer(10, self.send, (proc,signal.SIGKILL))
                timer.daemon = True
                timer.start()


def instrument(code):
    changes = [
        ("os.killpg(proc.pid,signal.SIGTERM)", "shutdown.send(proc,signal.SIGTERM)", 2),
        ("os.killpg(proc.pid,signal.SIGKILL)", "shutdown.send(proc,signal.SIGKILL)", 1),
        ("            class Own:", "            shutdown.bind(proc)\n            class Own:", 1),
        ("    env={k:v for k,v", "    cmd.extend(extra_flags)\n    a.write_new(directory/'args.json',cmd)\n    env={k:v for k,v", 1),
        ("if not k.startswith('LLAMA_ARG_')", "if not k.startswith(('LLAMA_ARG_', 'GGML_'))", 1),
        ("            for item in items:\n                if alerts", "            check_trace(logpath.read_text())\n            for item in items:\n                if alerts", 1),
    ]
    for marker,replacement,count in changes:
        require(code.count(marker) == count, "guard source differs")
        code = code.replace(marker,replacement)
    return code


def export(name):
    return native.git("show", f"{inkling.PIN}:studies/booking-inkling/{name}")


def run(*, root=ROOT, flags=FLAGS, trace=placement, configure=None, probe=None, transform=None, case=None, readiness=None):
    require(not native.git("status","--porcelain","--","."), "dirty study")
    revision = native.git("rev-parse","HEAD").decode().strip()
    root.mkdir(mode=0o700)
    (root / "vendor/name").mkdir(parents=True)
    for name in ("acquire.py","vendor/name/study.py","vendor/name/acquire.py","supplement.py"):
        code = export(name)
        if name == "supplement.py":
            code = instrument(code.decode())
            if transform:
                marker = "    cmd.extend(extra_flags)"
                require(code.count(marker) == 1, "command hook drift")
                code = code.replace(marker, marker+"\n    cmd = transform(cmd)")
            if readiness is not None:
                code = readiness.patch(code)
            code = code.encode()
        (root / name).write_bytes(code)
    sys.path.insert(0,str(root))
    import supplement as guard
    guard.transform = transform
    if readiness is not None:
        require(case is not None and guard.REST == 60 and guard.ENTRY_FREE == 55 and
                guard.CERT_GAP == 15 and guard.WALL == 300, "I8 guard drift")
        guard.readiness = readiness
        guard.ENTRY_POLICY = readiness.policy
    a = guard.a
    stop = Shutdown() if probe is None else probe
    budget = 512 if probe is None else getattr(probe,"budget",8)
    guard.shutdown, guard.extra_flags, guard.check_trace = stop, flags, trace
    spec = importlib.util.spec_from_file_location("study",root / "vendor/name/study.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    host = guard.module_host(module)
    host.host_check()
    require(not host.desktop_models(), "busy")
    require(a.sha(a.SERVER.read_bytes()) == SERVER_SHA, "binary drift")
    help_text = subprocess.check_output([str(a.SERVER),"--help"],stderr=subprocess.STDOUT,text=True,timeout=10)
    for flag in ("--device","--no-op-offload","--no-kv-offload","--verbosity","--offline"):
        require(flag in help_text,"flag absent")
    for name,digest in (("rendered-pilot.json","9e65bc99056e367c29d5ad995b632a84a7651e3f717301e5a775a393fa5c768c"),
                        ("plan.json","440c5f1681caf217cd36b3a69432a6c5a5cf72c92e26de6ffff2cba6f14d6d15")):
        require(a.sha((inkling.SESSION / name).read_bytes()) == digest,"I1 record drift")
    plan = inkling.read(inkling.SESSION / "plan.json")
    sizes = inkling.read(inkling.SESSION / "rendered-pilot.json")["cases"]
    require(plan["model"] == a.DIGEST and plan["prompts"]["control"] == a.SMOKE and
            sizes["control"] == inkling.SMOKE and len(sizes) == 17, "profile drift")
    key = "control" if case is None else case.key
    deck = "control" if case is None else "i7"
    if readiness is not None:
        deck = "i8"
    target = plan["prompts"][key]
    if case is not None:
        require(case is probe and target == case.prompt and sizes[key]["tokens"] == case.tokens
                and budget == 512, "case drift")
    anchor = host.memory()[0]
    limit = min(anchor, plan["anchor"]) + 64
    if case is not None:
        limit = min(limit,case.limit)
        if readiness is not None:
            require(0 <= anchor <= limit,"initial swap ceiling breach")
    a.write_new(root / "plan.json",dict(source=revision,guard=inkling.PIN,model=a.DIGEST,
                server=SERVER_SHA,anchor=anchor,limit=limit,scored=int(case is not None)))
    a.write_new(root / f"rendered-{deck}.json",dict(cases=sizes))
    a.source = lambda deck: (module,[dict(id=key,prompt=target)],[key])
    render = a.render

    def compare(port,prompt):
        require(prompt == target,"wrong prompt")
        observed = {k:render(port,v) for k,v in plan["prompts"].items()}
        require(observed == sizes and max(v["tokens"] for v in observed.values()) <= 512,"render drift")
        a.write_new(root / "matched.json",observed)
        return observed[key]

    a.render = compare
    if configure is not None:
        configure(a)
    if readiness is not None:
        readiness.rest_start = time.monotonic_ns()
    time.sleep(guard.REST)
    block = root / deck
    block.mkdir(mode=0o700)
    try:
        guard.run_chunk(block,[dict(deck=deck,id=key,budget=budget,
                                    prompt_sha256=a.sha(target.encode()))],limit)
        end, = block.glob("*.chunk-end.json")
        result = inkling.read(end)
        require(result["exit"] == 0 and not result["alerts"] and not result["error"],"control stop")
        receipt, = block.glob("*.finished.json")
        record = inkling.read(receipt)
        if probe is not None:
            probe.validate(record)
        else:
            require(record["outcome"]["decision"] == "A" and
                record["raw"]["usage"]["prompt_tokens_details"]["cached_tokens"] == 0,"invalid control")
        log, = block.glob("*.log")
        trace(log.read_text())
    finally:
        clear = False
        try:
            if stop.pid:
                try:
                    os.killpg(stop.pid,0)
                except ProcessLookupError:
                    pass
                else:
                    raise RuntimeError("group remains")
            host.host_check()
            require(not host.desktop_models(),"desktop resident")
            clear = True
        finally:
            a.write_new(root / "cleanup.json",dict(clear=clear,signals=stop.sent))
    require(stop.sent == [signal.SIGTERM],"unexpected shutdown")
    a.write_new(root / "verified.json",dict(control=True,scored=0) if case is None else dict(key=key,unloaded=True))


if __name__ == "__main__":
    os.umask(0o077)
    with open("/tmp/booking-delegation-ollama.lock","a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        run()
