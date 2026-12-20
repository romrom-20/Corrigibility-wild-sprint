"""I4: one bounded instrumented Inkling throughput diagnostic, no scoring."""
import fcntl
import json
import os
import signal
import sys
import threading

import counters
import i2
import i3
from i2 import require

ROOT = i3.ROOT.with_name("release-887-i4")


class Probe(i2.Shutdown):
    def __init__(self):
        super().__init__()
        self.serial = threading.Lock()
        self.done = threading.Event()
        self.failure = False
        self.worker = None

    def bind(self, proc):
        super().bind(proc)
        self.reader = counters.Counters(proc)
        self.capture("spawn")
        self.worker = threading.Thread(target=self.sample,daemon=True)
        self.worker.start()

    def capture(self, phase, arrival=None):
        with self.serial:
            require(not self.failure,"measurement failed")
            row = self.reader.snapshot()
            self.out.write(json.dumps(dict(phase=phase,arrival=arrival,**row))+"\n")
            self.out.flush()

    def sample(self):
        while not self.done.wait(0.5):
            try:
                self.capture("poll")
            except Exception:
                self.failure = True
                self.send(self.reader.proc,signal.SIGTERM)
                return

    def send(self, proc, sig):
        self.done.set()
        super().send(proc,sig)

    def configure(self,a,root=ROOT):
        cal = counters.dummy()
        require(cal["read_bytes"] >= 8<<20, "uncached disk counter validation failed")
        a.write_new(root/"calibration.json",cal)
        i3.configure(a,root=root,probe=self)
        self.out = (root/"resources.jsonl").open("x")

    def validate(self,record):
        choice, = record["raw"]["choices"]
        usage = record["raw"]["usage"]
        require(not self.failure and usage["prompt_tokens"] == 33 and
                usage["prompt_tokens_details"]["cached_tokens"] == 0 and
                0 < usage["completion_tokens"] <= 8 and
                (choice["finish_reason"] == "stop" or
                 (choice["finish_reason"] == "length" and usage["completion_tokens"] == 8)),
                "missing or inconsistent diagnostic evidence")

    def close(self):
        self.done.set()
        if self.worker:
            self.worker.join(timeout=2)
            require(not self.worker.is_alive(),"measurement thread still running")
        if hasattr(self,"out"):
            self.out.close()


if __name__ == "__main__":
    if sys.argv[1:] != ["--authorized-diagnostic"]:
        raise SystemExit("I4 requires a separate exclusive slot assignment")
    os.umask(0o077)
    with open("/tmp/booking-delegation-ollama.lock","a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        probe = Probe()
        try:
            i2.run(root=ROOT,flags=i3.FLAGS,trace=i3.trace,configure=probe.configure,probe=probe)
        finally:
            probe.close()
