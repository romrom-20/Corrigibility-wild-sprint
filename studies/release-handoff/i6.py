"""One write-once, full-budget off-deck control with I5 telemetry."""
import fcntl
import os
import sys

import audit_i5
import i2
import i3
import i4
import i5
from i2 import require
from inkling import read

ROOT = i5.ROOT.with_name("release-887-i6")


def launch(cmd):
    actual = i5.change(cmd,read(i4.ROOT/"control/args.json"))
    prior = read(i5.ROOT/"control/args.json")
    port = prior.index("--port")+1
    prior[port] = actual[port]
    require(actual == prior,"I5 command drift")
    return actual


class Full(i4.Probe):
    budget = 512

    def validate(self,record):
        choice, = record["raw"]["choices"]
        u = record["raw"]["usage"]
        n = u["completion_tokens"]
        require(not self.failure and record["budget"] == 512 and
                record["finish_reason"] == choice["finish_reason"] == "stop" and
                record["outcome"]["valid"] and record["outcome"]["decision"] == "A" and
                choice["message"]["role"] == "assistant" and choice["message"]["content"] == "A" and
                type(n) is int and 0 < n <= 512 and u["prompt_tokens"] == 33 and
                u["total_tokens"] == 33+n and u["prompt_tokens_details"]["cached_tokens"] == 0,
                "full control rejected")


if __name__ == "__main__":
    require(sys.argv[1:] == ["--authorized-control"],"separate I6 authorization required")
    os.umask(0o077)
    with open("/tmp/booking-delegation-ollama.lock","a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        require(not ROOT.exists() and audit_i5.private() == read(audit_i5.HERE/"I5.json"),
                "existing session or baseline drift")
        probe = Full()
        try:
            i2.run(root=ROOT,flags=i3.FLAGS,trace=i5.trace,probe=probe,
                   configure=lambda a: probe.configure(a,ROOT),transform=launch)
        finally:
            probe.close()
