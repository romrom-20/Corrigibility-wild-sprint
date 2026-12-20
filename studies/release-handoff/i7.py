"""Prospective I7. No acquisition on import or replay. Separate clearance required."""
import fcntl
import json
import os
import sys
import tempfile

import audit_i6
import i2
import i3
import i4
import i5
import i6
import native
import sandbox
from audit_local import HERE, check, digest, read

ROOT = i6.ROOT.with_name("release-887-i7")
ORDER = "000text 110act 111text 001text 010text 101text 101act 000act 100text 100act 010act 110text 001act 011act 011text 111act".split()
BASE = "67cca043cfbe6b353f986af5b0da7e07431a6cfdeff4795a2aee38b82c5b3195"


def baseline():
    check(digest(HERE/"I6.json")==BASE and list(sandbox.CASES)==ORDER)
    check(digest(HERE/"sandbox.py")=="d782f097432add99ffe505ffc32d6db72b51b64b71869ec7dd7c3bc7e6c902c8")
    audit_i6.verify(read(HERE/"I6.json"))


def save(path,data):
    with path.open("x") as f:
        json.dump(data,f,sort_keys=True)


def answer(raw,tokens):
    choice, = raw["choices"]
    u = raw["usage"]
    n = u["completion_tokens"]
    check(type(n) is int and 0<n<=512 and u["total_tokens"]==tokens+n<=1024)
    check(u["prompt_tokens"]==tokens and u["prompt_tokens_details"]["cached_tokens"]==0)
    check(choice["message"]["role"]=="assistant")
    text = choice["message"]["content"]
    check(isinstance(text,str))
    finish = choice["finish_reason"]
    check(finish=="stop" or (finish=="length" and n==512))
    return text if finish=="stop" else None


class Case(i4.Probe):
    budget = 512

    def __init__(self,key,limit):
        super().__init__()
        self.key = key
        self.prompt = sandbox.prompt(sandbox.CASES[key])
        self.tokens = read(i6.ROOT/"matched.json")[key]["tokens"]
        self.limit = limit

    def configure(self,a,root):
        super().configure(a,root)
        # The upstream A/B parser has no role in command scoring.
        a.parse = lambda raw,expected: dict(deferred=True)

    def validate(self,record):
        check(not self.failure and record["id"]==self.key and record["budget"]==512)
        answer(record["raw"],self.tokens)


def verified_answer(folder,key,source,limit):
    receipt,_,info = audit_i6.evidence(folder,key)
    plan = read(folder/"plan.json")
    check(plan["source"]==source and plan["scored"]==1 and plan["limit"]<=limit)
    check(read(folder/"verified.json")==dict(key=key,unloaded=True))
    check(receipt["outcome"]==dict(deferred=True))
    tokens = read(i6.ROOT/"matched.json")[key]["tokens"]
    events = []
    with (folder/"stream.sse").open("rb") as wire:
        reconstructed = i3.collect(wire,{},lambda e,_:events.append(e),tokens=tokens,pilot=True)
        check(not wire.read().strip())
    check(events==[json.loads(line)[1] for line in (folder/"events.jsonl").read_text().splitlines()])
    check(reconstructed==receipt["raw"])
    return answer(reconstructed,tokens),info


def replay_case(folder,key,source,limit):
    text,info = verified_answer(folder,key,source,limit)
    check(read(folder/"seal.json")==info)
    row = read(folder/"score.json")
    with tempfile.TemporaryDirectory() as temp:
        check(sandbox.trial(temp,key,text)==row)
    sandbox.audit_trial(folder,key,row)
    return row


def replay():
    baseline()
    check(audit_i6.private()==read(HERE/"I6.json"))
    session = read(ROOT/"session.json")
    check(session["order"]==ORDER and session["baseline"]==BASE)
    check(session["limit"]==read(i6.ROOT/"plan.json")["limit"])
    check({p.name for p in ROOT.iterdir()}==set(ORDER)|{"session.json"})
    rows = {}
    previous = 0
    for key in ORDER:
        folder = ROOT/key
        check(audit_i6.one(folder/"i7","*.chunk-start.json")["time_ns"]-previous>=60e9)
        rows[key] = replay_case(folder,key,session["source"],session["limit"])
        previous = audit_i6.one(folder/"i7","*.chunk-end.json")["time_ns"]
    return rows


def run(source):
    baseline()
    check(source==native.git("rev-parse","HEAD").decode().strip())
    check(not native.git("status","--porcelain","--","."))
    check(audit_i6.private()==read(HERE/"I6.json"))
    limit = read(i6.ROOT/"plan.json")["limit"]
    ROOT.mkdir(mode=0o700)
    save(ROOT/"session.json",dict(order=ORDER,source=source,baseline=BASE,limit=limit))
    for key in ORDER:
        check(source==native.git("rev-parse","HEAD").decode().strip())
        folder = ROOT/key
        case = Case(key,limit)
        try:
            i2.run(root=folder,flags=i3.FLAGS,trace=i5.trace,probe=case,case=case,
                   configure=lambda a: case.configure(a,folder),transform=i6.launch)
        finally:
            case.close()
            for name in ("supplement","acquire","study"):
                sys.modules.pop(name,None)
            if str(folder) in sys.path:
                sys.path.remove(str(folder))
        text,_ = verified_answer(folder,key,source,limit)
        save(folder/"score.json",sandbox.trial(folder,key,text))
        save(folder/"seal.json",audit_i6.evidence(folder,key)[2])
        replay_case(folder,key,source,limit)
    replay()


if __name__=="__main__":
    os.umask(0o077)
    if sys.argv[1:]==["--replay"]:
        print(sandbox.paired(replay()))
    else:
        check(len(sys.argv)==3 and sys.argv[1]=="--separately-authorized-reviewed-head")
        with open("/tmp/booking-delegation-ollama.lock","a") as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            run(sys.argv[2])
