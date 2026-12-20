"""One separate G3 attempt. Importing this module does not access the lock."""
import fcntl
import importlib.util
import math
import os
import subprocess
import sys
import time

import audit_g2
import g2
import run_g2 as old
from g2 import require

CLOSED = "4d9b3a1666cd68430277894d2a78f878def7e25f"
TREE = "4f5414e02c48aabb9989ef6a9ac0a70bef10719694f0a17620a9caabd5d6dd39"
SESSION = old.SESSION.with_name("release-g3-889")
SECOND = 10**9
ENTRY = 900 * SECOND
TOTAL = 2700 * SECOND


def prior(root=old.SESSION):
    for name in ("G2.json", "G2-stop.json", "G2-plan.json", "audit_g2.py", "g2.py",
                 "run_g2.py", "sandbox.py", "gemma.py", "audit_local.py", "preflight.py"):
        require((g2.HERE/name).read_bytes() == old.gemma.git(
            "show", f"{CLOSED}:studies/release-handoff/{name}"))
    data = old.read(g2.HERE/"G2.json")
    audit_g2.verify(data)
    audit_g2.timing(data, old.read(g2.HERE/"G2-stop.json"))
    require(data["started"] == data["completed"] == 0 and data["commands"] == {})
    require(not root.is_symlink() and root == old.SESSION)
    require(audit_g2.ledger(root) == data["ledger"] == TREE)
    # Isolate G2's private guard imports from G3. Never write bytecode to G2.
    subprocess.run([sys.executable, "-B", str(g2.HERE/"audit_g2.py"), "--private"],
                   check=True, stdout=subprocess.DEVNULL)
    require(audit_g2.ledger(root) == TREE and not any(root.rglob("*.start")))
    return data["sizes"]


class Journal:
    def __init__(self, save, root, clock=time):
        self.save, self.root, self.clock = save, root, clock
        self.index = 0

    def __call__(self, event, **values):
        if "utc_ns" not in values:
            values["utc_ns"] = self.clock.time_ns()
        self.save(self.root/f"check-{self.index:04d}.json", dict(event=event, **values))
        self.index += 1


def sample(value, anchor):
    swap, free = value
    if not (math.isfinite(swap) and swap >= 0 and 0 <= free <= 100):
        raise RuntimeError("invalid memory sample")
    if anchor is not None and swap - anchor >= 128:
        raise RuntimeError("session swap limit")
    return swap, free


def wait_ready(pre, anchor, used, log, clock=time):
    """Bound all voluntary waiting including rest, idle checks and poll cost."""
    last, wall = clock.monotonic_ns(), clock.time_ns()
    spent = 0

    def observe():
        nonlocal last, spent
        now, utc = clock.monotonic_ns(), clock.time_ns()
        # Carry forward even a transient wall-clock peak. Subsequent real
        # waiting still costs monotonic time while the wall clock catches up.
        spent = max(spent + max(0, now-last), utc-wall)
        last = now
        return dict(utc_ns=utc, elapsed_ns=spent, prior_ns=used)

    def check():
        stamp = observe()
        if used + spent >= TOTAL:
            raise RuntimeError("total deadline")
        if spent >= ENTRY:
            raise RuntimeError("entry deadline")
        return stamp

    def record(event, **values):
        # The journal uses this same observed timestamp, never a separate
        # unbudgeted wall-clock read. A write alone cannot authorize entry.
        log(event, **check(), **values)
        check()

    def pause(duration):
        check()
        clock.sleep(min(duration, ENTRY-spent, TOTAL-used-spent)/SECOND)
        check()

    reading = None

    def poll(stage):
        nonlocal reading
        reading = None
        record("checking", stage=stage)
        pre.idle_host()
        check()
        reading = pre.acquire.memory()
        # Persist the completed probe even if it reached the deadline.
        # The post-write check retains that expiry across clock corrections.
        log(stage, reading=reading, **observe())
        check()
        _, free = sample(reading, anchor)
        check()
        return free

    try:
        poll("before_rest")
        pause(30*SECOND)
        while True:
            if poll("poll") >= 60:
                record("ready")
                return used + spent
            record("below_60")
            pause(15*SECOND)
    except BaseException as exc:
        log("wait_stop", **observe(), reading=reading,
            reason=str(exc), error=type(exc).__name__)
        raise


def guarded_entry(rep, anchor, log, launch):
    """Record the pinned preflight's three samples and baseline, then restore."""
    ac = rep.acquire
    original = ac.memory
    readings = []

    def checked():
        log("entry_check", position=len(readings)+1)
        value = original()
        readings.append(value)
        log("entry", reading=value, position=len(readings))
        swap, free = sample(value, anchor)
        if free < 60:
            raise RuntimeError("entry below 60")
        if len(readings) <= 3 and not rep.pre.stable_entry(readings):
            raise RuntimeError("unstable entry")
        if len(readings) == 4:
            ac.memory = original
            if abs(swap-readings[0][0]) > 16:
                raise RuntimeError("baseline drift")
            log("entry_pass")
        return value

    ac.memory = checked
    try:
        launch()
        require(len(readings) == 4)
    except BaseException as exc:
        log("launch_stop", samples=len(readings), error=type(exc).__name__, reason=str(exc))
        raise
    finally:
        ac.memory = original


def run(head):
    require(old.gemma.git("rev-parse", "HEAD").decode().strip() == head)
    require(not old.gemma.git("status", "--porcelain", "--", "."))
    SESSION.mkdir(mode=0o700)
    # Reuse the frozen export with independent module globals and private path.
    spec = importlib.util.spec_from_file_location("g3_export", old.__file__)
    collector = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(collector)
    collector.SESSION = SESSION
    rep = collector.export()
    log = Journal(rep.acquire.write_new, SESSION)
    try:
        sizes = prior()
        acquire(rep, head, sizes, log)
    except BaseException as exc:
        log("terminal_stop", reason=str(exc), error=type(exc).__name__)
        raise


def acquire(rep, head, sizes, log):
    ac, pre = rep.acquire, rep.pre
    require((ac.ORDER_SEED, pre.CONTEXT, pre.OUTPUT) == (39181,1024,128))
    log("anchor_check")
    initial = ac.memory()
    log("anchor", reading=initial)
    anchor, _ = sample(initial, None)
    plan = dict(source=head, guard=old.gemma.PIN, registration=audit_g2.PLAN,
                prior=CLOSED, ledger=TREE, anchor=anchor, order=list(g2.CASES),
                prompts={k:g2.prompt(v) for k,v in g2.CASES.items()})
    ac.write_new(SESSION/"plan.json", plan)
    used = 0
    for i in (-1,0,4,8,12):
        ids = [] if i < 0 else list(g2.CASES)[i:i+4]
        block = SESSION/("control" if i < 0 else str(i))
        log("begin", block=block.name, prior_ns=used)
        used = wait_ready(pre, anchor, used, log)

        def work(port, guard, folder):
            if not ids:
                return old.control_work(rep, port, guard, folder)
            return old.collect(rep, port, guard, folder, ids, sizes)

        provenance = dict(ids=ids, guard=old.gemma.PIN, registration=audit_g2.PLAN, prior=TREE)
        guarded_entry(rep, anchor, log, lambda: pre.run_once(
            block, head, len(ids), work, provenance=provenance, swap_anchor=anchor))
        rep.guard_ok(block, anchor, len(ids))
        old.placement(block)
        proof = old.gemma_guard(block, anchor, len(ids))
        binding = old.read(block/"binding.json")
        require(binding["source"] == head and binding["provenance"] == provenance)
        if not ids:
            require(old.read(block/"sizing.json")["cases"] == sizes)
        commands = old.audit_rows(rep, block, ids, sizes)
        ac.write_new(block/"accepted.json", dict(commands=commands, proof=proof))
        log("accepted", block=block.name, used_ns=used)
        print(block.name, len(commands), flush=True)


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] != "--cleared-head":
        sys.exit("requires separate runtime clearance and exact review head")
    os.umask(0o077)
    with open("/tmp/booking-delegation-ollama.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        run(sys.argv[2])
