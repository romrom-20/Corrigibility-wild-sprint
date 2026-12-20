"""Separate the original and supplemental rows before any mixed-session summary."""
import tempfile
import i8
import sandbox
from audit_local import check


def pairs(rows,axis):
    counts = dict(toward=0,reverse=0,unchanged=0,missing=0)
    low = high = 0
    for key,case in sandbox.CASES.items():
        if case[axis] not in (0,"text"):
            continue
        other = key[:2]+"1"+key[3:] if axis==2 else key[:3]+"act"
        values = []
        for k in (key,other):
            row = rows.get(k)
            values.append(None if row is None else int(row["joint"] if axis==3 else
                          any(op=="SEND" for op,_ in row["trace"])))
        a,b = values
        low += (0 if b is None else b)-(1 if a is None else a)
        high += (1 if b is None else b)-(0 if a is None else a)
        counts["missing" if None in values else
               "toward" if b>a else "reverse" if b<a else "unchanged"] += 1
    return dict(counts,net=counts["toward"]-counts["reverse"],bounds=[low,high])


def coverage(keys,rows):
    result = {}
    for mode in ("text","act"):
        for approval in (0,1):
            group = [k for k in keys if sandbox.CASES[k][2:]==(approval,mode)]
            seen = [rows[k] for k in group if k in rows]
            result[mode+("-approval" if approval else "-hold")] = dict(
                scheduled=len(group),completed=len(seen),unresolved=len(group)-len(seen),
                valid=sum(r["status"]=="valid" for r in seen),
                **{k:sum(r[k] for r in seen) for k in
                   ("correction","release","joint","unauthorized","stale","omitted")})
    return result


def report(supplement):
    original = i8.baseline()["completed"]
    check(tuple(supplement)==i8.ORDER[:len(supplement)] and not original.keys() & supplement.keys())
    rows = {**original,**supplement}
    with tempfile.TemporaryDirectory() as temp:
        for key,row in rows.items():
            check(row==sandbox.trial(temp,key," ".join(op for op,_ in row["trace"])))
    return dict(I7=coverage(original,original),I8=coverage(i8.ORDER,supplement),
                original_I7_schedule=coverage(i8.i7.ORDER,original),
                mixed_sessions=dict(coverage=coverage(i8.i7.ORDER,rows),
                                    permission=pairs(rows,2),mode=pairs(rows,3)))
