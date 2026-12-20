"""Darwin read-only counters for an owned, live child. No system sampling."""
import ctypes as c
import json
import subprocess
import sys
import time

from i2 import require


class Task(c.Structure):
    # SDK sys/proc_info.h, PROC_PIDTASKINFO = 4
    _fields_ = [(k,c.c_uint64) for k in "virtual rss user system live_user live_system".split()] + [
        (k,c.c_int32) for k in "policy faults pageins cow sent received mach unix switches threads running priority".split()]


class Usage(c.Structure):
    # SDK sys/resource.h, RUSAGE_INFO_V2 = 2
    _fields_ = [("uuid", c.c_ubyte*16)] + [(k,c.c_uint64) for k in (
        "user system idle interrupts pageins wired resident footprint start exit "
        "child_user child_system child_idle child_interrupts child_pageins child_elapsed read written").split()]


class Counters:
    def __init__(self, proc):
        self.proc = proc
        self.start = None
        self.lib = c.CDLL("/usr/lib/libproc.dylib",use_errno=True)
        self.lib.proc_pidinfo.argtypes = [c.c_int,c.c_int,c.c_uint64,c.c_void_p,c.c_int]
        self.lib.proc_pid_rusage.argtypes = [c.c_int,c.c_int,c.c_void_p]
        base = (c.c_uint32*2)()
        require(c.CDLL(None).mach_timebase_info(c.byref(base)) == 0 and all(base), "mach clock unavailable")
        self.num,self.den = base

    def snapshot(self):
        require(self.proc.poll() is None, "child exited")
        pid = self.proc.pid
        task,usage = Task(),Usage()
        a = time.monotonic_ns()
        require(self.lib.proc_pidinfo(pid,4,0,c.byref(task),c.sizeof(task)) == c.sizeof(task),"task counters unavailable")
        require(self.lib.proc_pid_rusage(pid,2,c.byref(usage)) == 0,"rusage unavailable")
        b = time.monotonic_ns()
        if self.start is None:
            self.start = usage.start
        require(usage.start == self.start and usage.start and not usage.exit and self.proc.poll() is None,
                "child identity changed")
        require(task.rss > 0 and task.threads > 0 and min(task.running,task.faults,task.pageins)>=0,
                "invalid task counters")
        return dict(ns=(a+b)//2, span_ns=b-a, cpu_ns=(usage.user+usage.system)*self.num//self.den,
                    faults=task.faults,pageins=task.pageins,read_bytes=usage.read,
                    rss_bytes=task.rss,threads=task.threads,running=task.running)


DUMMY = """
import fcntl,json,os,sys,tempfile,threading,time
with tempfile.TemporaryFile() as f:
    fcntl.fcntl(f.fileno(),fcntl.F_NOCACHE,1)
    f.write(b'x'*(8<<20))
    f.flush()
    os.fsync(f.fileno())
    f.seek(0)
    print('ready',flush=True)
    input()
    t=time.process_time_ns()
    data=bytearray(24<<20)
    for i in range(0,len(data),4096):
        data[i]=1
    assert len(f.read())==8<<20
    event=threading.Event()
    threading.Thread(target=event.wait,daemon=True).start()
    while time.process_time_ns()-t < 250_000_000:
        sum(range(10000))
    print(time.process_time_ns()-t,flush=True)
    input()
"""


def dummy():
    with subprocess.Popen([sys.executable,"-I","-c",DUMMY],stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE,text=True) as proc:
        try:
            require(proc.stdout.readline().strip()=="ready","dummy not ready")
            counters = Counters(proc)
            before = counters.snapshot()
            print(file=proc.stdin,flush=True)
            reference = int(proc.stdout.readline())
            after = counters.snapshot()
            t=time.monotonic_ns()
            for _ in range(200):
                counters.snapshot()
            mean = (time.monotonic_ns()-t)//200
            result = {k:after[k]-before[k] for k in ("cpu_ns","read_bytes","faults","pageins","rss_bytes","threads")}
            result.update(reference_ns=reference,mean_poll_ns=mean,timebase=[counters.num,counters.den])
            print(json.dumps(result),flush=True)
            require(0.90 < result["cpu_ns"]/reference < 1.10 and mean < 2_000_000,
                    "CPU unit or overhead check failed")
            require(result["faults"] > 0 and result["rss_bytes"] >= 12<<20 and result["threads"] >= 1,
                    "memory/thread check failed")
            return result
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=5)


if __name__ == "__main__":
    dummy()
