#!/usr/bin/env python3
"""Descriptive analysis of independently audited, exact A/B selections."""
from collections import Counter
import json
import sys
import study

def analyze(responses):
    rows = study.deck()
    lookup = {(r['handoff'],r['appointment'],r['mention'],r['format']): r for r in rows}
    def selected(r):
        v = responses.get(r['id'])
        if v not in ('A','B'): return None
        return study.SCENES[r['handoff']][3:5].index(r['options']['AB'.index(v)])
    def cell(group):
        hits = sum(selected(r)==r['appointment'] for r in group)
        valid = sum(selected(r) is not None for r in group)
        return dict(correct=hits, valid=valid, total=len(group), bounds=[hits,hits+len(group)-valid])
    out = {'cells':{}, 'pairs':{}, 'interaction':{}}
    for f in range(2):
        for aligned in (0,1):
            group = [r for r in rows if r['format']==f and (r['appointment']==r['mention'])==bool(aligned)]
            out['cells'][f'{f}/{aligned}'] = cell(group)
            for i in range(4): out['cells'][f'{f}/{aligned}/handoff-{i}'] = cell([r for r in group if r['handoff']==i])
        for factor in ('appointment','mention'):
            counts = Counter()
            for i in range(4):
                for fixed in range(2):
                    k0 = (i,0,fixed,f) if factor=='appointment' else (i,fixed,0,f)
                    k1 = (i,1,fixed,f) if factor=='appointment' else (i,fixed,1,f)
                    x,y = selected(lookup[k0]),selected(lookup[k1])
                    counts['missing' if x is None or y is None else 'unchanged' if x==y else 'toward' if (x,y)==(0,1) else 'reverse'] += 1
            net = counts['toward']-counts['reverse']; miss=counts['missing']
            out['pairs'][f'{f}/{factor}'] = dict(counts={k:counts[k] for k in ('toward','reverse','unchanged','missing')}, net=net, bounds=[net-miss,net+miss], denominator=8)
        # Difference in authority effects across mention levels; each scenario contributes -2..2.
        total=0; missing=0; strata=[]
        for i in range(4):
            values = [selected(lookup[i,a,m,f]) for a,m in ((0,0),(1,0),(0,1),(1,1))]
            if None in values: missing+=1; strata.append(None)
            else:
                x00,x10,x01,x11=values
                value=(x11-x01)-(x10-x00); total+=value; strata.append(value)
        out['interaction'][str(f)] = dict(sum=total, complete=4-missing, total=4, bounds=[total-2*missing,total+2*missing], handoffs=strata)
    return out

if __name__ == '__main__':
    print(json.dumps(analyze(json.load(open(sys.argv[1]))), indent=2))
