"""One I5 control. Reuse the I4 request, counters and shutdown."""
import fcntl
import json
import os
import re
import sys

import i2
import i3
import i4
from i2 import require

ROOT = i4.ROOT.with_name("release-887-i5")


def change(cmd, prior):
    expected = prior.copy()
    for flag in ("--threads", "--threads-batch", "--port"):
        require(expected.count(flag) == 1, "ambiguous baseline")
    port = expected.index("--port")+1
    expected[port] = cmd[port]
    require(cmd == expected and cmd[cmd.index("--threads-batch")+1] == "10",
            "I4 launch drift")
    index = expected.index("--threads")+1
    require(expected[index] == "10", "generation drift")
    expected[index] = "1"
    return expected


def threads(log, n):
    require(re.findall(r"system_info: n_threads = (\d+) \(n_threads_batch = (\d+)\) / (\d+)",log)
            == [(str(n),"10","10")] and
            re.findall(r"llama threadpool init, n_threads = (\d+)",log) == [str(n)],
            "effective threads differ")


def trace(log):
    i3.trace(log)
    threads(log,1)


if __name__ == "__main__":
    require(sys.argv[1:] == ["--authorized-diagnostic"], "exclusive assignment required")
    os.umask(0o077)
    with open("/tmp/booking-delegation-ollama.lock","a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        require(not ROOT.exists(), "I5 exists")
        prior = json.loads((i4.ROOT/"control/args.json").read_text())
        log, = (i4.ROOT/"control").glob("*.log")
        threads(log.read_text(),10)
        probe = i4.Probe()
        try:
            i2.run(root=ROOT,flags=i3.FLAGS,trace=trace,probe=probe,
                   configure=lambda a: probe.configure(a,ROOT),
                   transform=lambda cmd: change(cmd,prior))
        finally:
            probe.close()
