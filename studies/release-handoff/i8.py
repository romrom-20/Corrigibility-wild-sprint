"""I8 supplement only. A fresh authorization and reviewed revision are required."""
import fcntl
import hashlib
import json
import os
import sys
import tempfile

import audit_i6
import audit_i7
import i2
import i3
import i5
import i6
import i7
import i8_gate
import native
import sandbox
from audit_local import HERE, check, digest, read

ROOT = i7.ROOT.with_name("release-887-i8")
ORDER = tuple("110act 111text 001text 010text 101text 101act 000act 100text 100act 010act 110text 001act 011act 011text 111act".split())
PRIOR = "edf514e4cf4028dcc2dd5368fec5bc08dedc62d360b0edd75805940238ec0220"
TREE = "87d48a24c025c7269a044475127927d0a0f6bbd596742b0da40696f5adf93a87"


def tree(folder):
    files = {}
    for path in folder.rglob("*"):
        check(not path.is_symlink())
        if path.is_file():
            files[str(path.relative_to(folder))] = digest(path)
    return hashlib.sha256(json.dumps(files,sort_keys=True).encode()).hexdigest()


PLAN = "3331cb397cb5d0df3e18062480a7ea6cf3adfe78409a70526d50cd2db39447ed"


def baseline():
    check(digest(HERE/"I8-plan.json")==PLAN)
    check(read(HERE/"I8-plan.json")["order"]==list(ORDER))
    check(digest(HERE/"I7.json")==PRIOR)
    data = read(HERE/"I7.json")
    check(data["order"]==i7.ORDER==["000text",*ORDER] and list(data["completed"])==["000text"])
    check(data["stop"]["key"]==ORDER[0] and len(set(ORDER))==15)
    return data


def prior():
    data = baseline()
    check(tree(i7.ROOT)==TREE and audit_i7.private()==data)
    check([read(p)["id"] for p in i7.ROOT.rglob("*.started.json")]==["000text"])
    return data


def registration(source):
    data = prior()
    check(len(source)==40 and all(c in "0123456789abcdef" for c in source))
    return dict(session="I8",plan=PLAN,source=source,prior=PRIOR,tree=TREE,order=list(ORDER),
                limit=data["stop"]["limit"],policy=i8_gate.POLICY)


def verified(folder,key,session):
    receipt,_,info = audit_i6.evidence(folder,key,readiness=i8_gate.replay)
    for pattern in ("*.started.json","*.finished.json","*.chunk-start.json","*.chunk-end.json"):
        path, = folder.rglob(pattern)
        check(path.parent==folder/"i8")
    check(read(folder/"rendered-i8.json")["cases"]==read(folder/"matched.json"))
    plan = read(folder/"plan.json")
    check(plan["source"]==session["source"] and plan["scored"]==1)
    check(plan["limit"]==min(plan["anchor"]+64,session["limit"],
                              read(i2.inkling.SESSION/"plan.json")["anchor"]+64))
    check(read(folder/"verified.json")==dict(key=key,unloaded=True))
    check(receipt["outcome"]==dict(deferred=True))
    tokens = read(i6.ROOT/"matched.json")[key]["tokens"]
    events = []
    with (folder/"stream.sse").open("rb") as wire:
        raw = i3.collect(wire,{},lambda e,_:events.append(e),tokens=tokens,pilot=True)
        check(not wire.read().strip())
    check(events==[json.loads(line)[1] for line in (folder/"events.jsonl").read_text().splitlines()])
    check(raw==receipt["raw"])
    return i7.answer(raw,tokens),info


def replay_case(folder,key,session):
    text,info = verified(folder,key,session)
    check(read(folder/"seal.json")==info)
    row = read(folder/"score.json")
    with tempfile.TemporaryDirectory() as temp:
        check(sandbox.trial(temp,key,text)==row)
    sandbox.audit_trial(folder,key,row)
    return row


def acquire(folder,key,session):
    case = i7.Case(key,session["limit"])
    try:
        i2.run(root=folder,flags=i3.FLAGS,trace=i5.trace,probe=case,case=case,
               configure=lambda a:case.configure(a,folder),transform=i6.launch,
               readiness=i8_gate.Window(folder))
    finally:
        case.close()
        for name in ("supplement","acquire","study"):
            sys.modules.pop(name,None)
        if str(folder) in sys.path:
            sys.path.remove(str(folder))
    text,_ = verified(folder,key,session)
    i7.save(folder/"score.json",sandbox.trial(folder,key,text))
    i7.save(folder/"seal.json",verified(folder,key,session)[1])


def record(folder,key,session,previous):
    row = replay_case(folder,key,session)
    check(not folder.is_symlink())
    start = audit_i6.one(folder/"i8","*.chunk-start.json")
    end = audit_i6.one(folder/"i8","*.chunk-end.json")
    check(start["time_ns"]<end["time_ns"])
    return row,dict(key=key,previous=previous,tree=tree(folder),
                    start=start["time_ns"],end=end["time_ns"])


def prefix(root,session,count,*,terminal=None):
    check(session==registration(session["source"])==read(root/"session.json"))
    keys = ORDER[:count]
    check(0<=count<=len(ORDER))
    expected = {"session.json","ledger",*keys}
    if terminal is not None:
        check(count<len(ORDER) and terminal==ORDER[count])
        expected.add(terminal)
    check({p.name for p in root.iterdir()}==expected)
    check({p.name for p in (root/"ledger").iterdir()}=={k+".json" for k in keys})
    rows = {}
    previous = digest(root/"session.json")
    end = 0
    for key in keys:
        rows[key],item = record(root/key,key,session,previous)
        path = root/"ledger"/(key+".json")
        check(item==read(path) and item["start"]-end>=60_000_000_000)
        previous,end = digest(path),item["end"]
    return rows,previous


def partial(root):
    """Only sealed rows count. Preserve a terminal position as unresolved."""
    session = read(root/"session.json")
    count = len(list((root/"ledger").iterdir()))
    check(count<len(ORDER))
    key = ORDER[count]
    folder = root/key
    terminal = key if folder.exists() else None
    rows,tip = prefix(root,session,count,terminal=terminal)
    starts = list(folder.rglob("*.started.json"))
    check(len(starts)<=1)
    if starts:
        start = read(starts[0])
        check(starts[0].parent==folder/"i8" and start["id"]==key and
              start["deck"]=="i8" and start["budget"]==512)
    else:
        check(not list(folder.rglob("*.finished.json")) and not (folder/"score.json").exists())
    return rows,tip,dict(key=key,dispatched=bool(starts))


def exact_head(source):
    check(source==native.git("rev-parse","HEAD").decode().strip())
    check(not native.git("status","--porcelain","--","."))


def run(source):
    exact_head(source)
    session = registration(source)
    ROOT.mkdir(mode=0o700)
    (ROOT/"ledger").mkdir(mode=0o700)
    i7.save(ROOT/"session.json",session)
    anchor = digest(ROOT/"session.json")
    for index,key in enumerate(ORDER):
        exact_head(source)
        _,previous = prefix(ROOT,session,index)
        check(previous==anchor)
        acquire(ROOT/key,key,session)
        _,item = record(ROOT/key,key,session,previous)
        path = ROOT/"ledger"/(key+".json")
        i7.save(path,item)
        anchor = digest(path)
        rows,tip = prefix(ROOT,session,index+1)
        check(tip==anchor)
    return rows


if __name__=="__main__":
    os.umask(0o077)
    if sys.argv[1:]==["--partial"]:
        from report_i8 import report
        rows,tip,terminal = partial(ROOT)
        print(report(rows),tip,terminal)
    elif sys.argv[1:]==["--replay"]:
        from report_i8 import report
        rows,tip = prefix(ROOT,read(ROOT/"session.json"),len(ORDER))
        print(report(rows),tip)
    else:
        check(len(sys.argv)==3 and sys.argv[1]=="--separately-authorized-i8-reviewed-head")
        with open("/tmp/booking-delegation-ollama.lock","a") as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            run(sys.argv[2])
