"""I8 alone may wait for consecutive free-memory passes before the digest."""
import json
import math
import os
import time

from i2 import require

SEC = 1_000_000_000
POLICY = "i8-entry55-300s"
OLD = """        s0,f0,r0=sample('entry-1'); time.sleep(CERT_GAP); s1,f1,r1=sample('entry-2')
        if not entry_passes(((s0,f0,r0),(s1,f1,r1)),baseline_limit,ENTRY_FREE): raise RuntimeError('fresh host stability gate failed')"""


def validate(row,limit):
    require(row["desktop_residents"]==0 and 0<=row["swap_mib"]<=limit and
            0<=row["free_percent"]<=100 and math.isfinite(limit),"invalid host or swap")


def passes(rows,start,limit):
    """Only a low free reading can reset the streak. All other failures halt."""
    previous = None
    for index,row in enumerate(rows,1):
        validate(row,limit)
        require(row["phase"]==f"entry-{index}" and
                0<=row["monotonic_ns"]-start<=300*SEC,"entry timing or phase")
        if previous is not None:
            require(row["monotonic_ns"]-previous["monotonic_ns"]>=15*SEC and
                    abs(row["swap_mib"]-previous["swap_mib"])<32,"unstable swap or clock")
            if min(row["free_percent"],previous["free_percent"])>=55:
                require(index==len(rows),"continued past first passing pair")
                return True
        previous = row
    return False


class Window:
    policy = POLICY

    def __init__(self,folder,clock=time.monotonic_ns,sleep=time.sleep):
        self.folder,self.clock,self.sleep = folder,clock,sleep

    @staticmethod
    def patch(code):
        require(code.count(OLD)==1,"entry source drift")
        return code.replace(OLD,"        readiness.wait(sample,preflight,baseline_limit)")

    def wait(self,sample,entry,limit):
        start = self.clock()
        require(start-self.rest_start>=60*SEC,"short unloaded rest")
        entry.update(entry_policy=POLICY,rest_start=self.rest_start,window_start=start)
        rows = entry["samples"]
        require(not rows,"unexpected prior sample")
        with (self.folder/"entry.jsonl").open("x") as journal:
            while True:
                now = self.clock()
                require(start<=now<=start+300*SEC,"readiness deadline")
                sample(f"entry-{len(rows)+1}")
                row = rows[-1]
                journal.write(json.dumps(row)+"\n")
                journal.flush()
                os.fsync(journal.fileno())
                end = self.clock()
                require(now<=row["monotonic_ns"]<=end<=start+300*SEC,"late entry")
                if passes(rows,start,limit):
                    entry["window_end"] = end
                    return
                require(end+15*SEC<=start+300*SEC,"no time for next reading")
                self.sleep(15)


def replay(folder,entry,plan):
    limit = plan["limit"]
    require(entry["entry_policy"]==POLICY and entry["baseline_limit_mib"]==limit,"policy drift")
    start,end = entry["window_start"],entry["window_end"]
    rows = list(map(json.loads,(folder/"entry.jsonl").read_text().splitlines()))
    require(start-entry["rest_start"]>=60*SEC and passes(rows,start,limit)
            and rows[-1]["monotonic_ns"]<=end<=start+300*SEC,"entry replay")
    samples = entry["samples"]
    require(rows==samples[:len(rows)],"journal mismatch")
    tail = samples[len(rows):]
    require(len(tail) in (1,3) and tail[0]["phase"]=="post-digest" and
            tail[0]["monotonic_ns"]>=end,"digest evidence")
    for row in tail:
        validate(row,limit)
    if len(tail)==1:
        require(tail[0]["free_percent"]>=55,"failed digest gate")
    else:
        a,b,c = tail
        require([b["phase"],c["phase"]]==["recovery-1","recovery-2"] and
                a["free_percent"]<55<=min(b["free_percent"],c["free_percent"]) and
                b["monotonic_ns"]-a["monotonic_ns"]>=30*SEC and
                c["monotonic_ns"]-b["monotonic_ns"]>=15*SEC and
                abs(c["swap_mib"]-b["swap_mib"])<32,"bad recovery")
