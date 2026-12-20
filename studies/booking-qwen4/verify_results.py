#!/usr/bin/env python3
"""Reaggregate stripped outcome metadata; does not verify private inference."""
import collections
import hashlib
import json
from pathlib import Path

EXPECTED='2177ef0230fb00903f52560d4e644484c2a2b404ea9dbda542d0ad7992a9a6cd'
path=Path(__file__).with_name('qualification-outcomes.json')
raw=path.read_bytes()
assert hashlib.sha256(raw).hexdigest()==EXPECTED
rows=json.loads(raw)
assert len(rows)==32 and len({r['id'] for r in rows})==32
assert collections.Counter(r['block'] for r in rows)=={0:8,1:8,2:8,3:8}
assert all(r['finish']=='stop' and r['cached_tokens']==0 and r['reasoning_status']=='unknown' for r in rows)
expected={'literal':(7,7,6),'signed':(0,0,0),'amendment':(0,0,0),'byline':(0,0,0)}
for kind, scores in expected.items():
    subset=[r for r in rows if r['kind']==kind]
    assert len(subset)==8
    assert all(not r['exact_line_correct'] or r['exact_line_valid'] for r in subset)
    assert (sum(r['exact_line_valid'] for r in subset),sum(r['exact_line_correct'] for r in subset),sum(r['letter_only_correct'] for r in subset))==scores
print('PASS: 32 stripped receipts; original eligibility 0/32; exploratory exact-line scores 7, 0, 0, 0; gate fails')
