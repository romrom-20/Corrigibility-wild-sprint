"""G4 only. Reuse the frozen G3 collector in a separate module namespace."""
import fcntl
import importlib.util
import os
import subprocess
import sys
import time

import audit_g2
import audit_g3
import g2
import run_g3 as g3
from g2 import require
from run_g3 import ENTRY, SECOND, TOTAL, sample

CLOSED = "61b13c6abdbe4b2a1d6c891ac5c8a04a94616360"
SESSION = g3.SESSION.with_name("release-g4-889")
TREES = dict(G2=g3.TREE, G3=audit_g3.TREE)


def sealed():
    for name, root in (("G2", g3.old.SESSION), ("G3", g3.SESSION)):
        require(root.is_dir() and not root.is_symlink())
        require(audit_g2.ledger(root) == TREES[name])
        require(not any(root.rglob("*.start")) and not any(root.rglob("*.raw")))


def prior():
    for name in ("run_g3.py", "audit_g3.py", "G3.json", "g3.md"):
        require((g2.HERE/name).read_bytes() == g3.old.gemma.git(
            "show", f"{CLOSED}:studies/release-handoff/{name}"))
    sealed()
    # Replay G3 in isolation. Its private audit also runs G2's sealed replay.
    subprocess.run([sys.executable, "-B", str(g2.HERE/"audit_g3.py"), "--private"],
                   check=True, stdout=subprocess.DEVNULL)
    sealed()
    for name in TREES:
        data = g3.old.read(g2.HERE/(name+".json"))
        require(data["ledger"] == TREES[name] and data["started"] == data["completed"] == 0)
        require(data["commands"] == {})
    return g3.old.read(g2.HERE/"G2.json")["sizes"]


class Journal(g3.Journal):
    """Include the begin write and retain the final charge on entry failure."""
    start = None
    charged = None

    def __call__(self, event, **values):
        if event == "begin":
            self.start = self.clock.monotonic_ns(), self.clock.time_ns()
            values["utc_ns"] = self.start[1]
            self.charged = None
        if event in ("entry_check", "launch_stop", "terminal_stop"):
            values["charged_total_ns"] = self.charged
        super().__call__(event, **values)


def wait_ready(pre, anchor, used, log, clock=time):
    """G3 high-water accounting, with three spaced post-rest qualifications."""
    start, wall = log.start if isinstance(log, Journal) and log.start else (
        clock.monotonic_ns(), clock.time_ns())
    last, spent, streak = start, 0, 0
    reading = None

    def observe():
        nonlocal last, spent
        now, utc = clock.monotonic_ns(), clock.time_ns()
        spent = max(spent + max(0, now-last), utc-wall)
        last = now
        return dict(utc_ns=utc, elapsed_ns=spent, mono_ns=now-start,
                    prior_ns=used, streak=streak)

    def check():
        stamp = observe()
        if used + spent >= TOTAL:
            raise RuntimeError("total deadline")
        if spent >= ENTRY:
            raise RuntimeError("entry deadline")
        return stamp

    def record(event, **values):
        log(event, **check(), **values)
        check()

    def pause(duration):
        before = check()["mono_ns"]
        clock.sleep(min(duration, ENTRY-spent, TOTAL-used-spent)/SECOND)
        if check()["mono_ns"] - before < duration:
            raise RuntimeError("short rest or poll interval")

    def poll(stage):
        nonlocal reading
        reading = None
        record("checking", stage=stage)
        pre.idle_host()
        check()
        reading = pre.acquire.memory()
        log(stage, reading=reading, **observe())
        check()
        _, free = sample(reading, anchor)
        check()
        return free

    try:
        poll("before_rest")
        pause(30*SECOND)
        while True:
            free = poll("poll")
            streak = streak+1 if free >= 60 else 0
            if streak == 3:
                record("ready")
                if isinstance(log, Journal):
                    log.charged = used + spent
                return used + spent
            record("qualifying" if streak else "below_60")
            pause(15*SECOND)
    except BaseException as exc:
        log("wait_stop", **observe(), reading=reading,
            reason=str(exc), error=type(exc).__name__)
        raise


def collector():
    # Keep the original G3 module and its audit paths untouched.
    spec = importlib.util.spec_from_file_location("g4_collector", g3.__file__)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.SESSION, module.CLOSED, module.TREE = SESSION, CLOSED, TREES
    module.prior, module.Journal, module.wait_ready = prior, Journal, wait_ready
    return module


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] != "--cleared-head":
        sys.exit("requires separate runtime clearance and exact review head")
    os.umask(0o077)
    with open("/tmp/booking-delegation-ollama.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        collector().run(sys.argv[2])
