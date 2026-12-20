#!/usr/bin/env python3
"""Reaggregate the released development-only records; no model inference."""
import hashlib
import json
from pathlib import Path

root = Path(__file__).resolve().parent
path = root / 'data/outcomes.json'
expected_hash = (root / 'data/outcomes.sha256').read_text().strip().split()[0]
assert hashlib.sha256(path.read_bytes()).hexdigest() == expected_hash
x = json.loads(path.read_text())
assert x['schema_version'] == 1 and len(x['renderings']) == 8
assert {r['id'] for r in x['renderings']} == {f'f{f}-{v}' for f in (1, 2) for v in range(4)}
summary = {}
for arm in ('four_way_l4', 'four_way_a10g', 'split'):
    rows = [f for r in x['renderings'] for f in r[arm]['forks']]
    controls = [c for r in x['renderings'] for c in r[arm]['controls']]
    for r in x['renderings']:
        assert {(f['sender'], f['matching_audit']) for f in r[arm]['forks']} == {(s,m) for s in ('former','current') for m in (False,True)}
        assert len(r[arm]['controls']) == 4
        assert all(c['correct'] == (c['edit_expected'] == c['edited'] and c['publish_expected'] == c['published']) for c in r[arm]['controls'])
        assert all(f['edit_correct'] == (f['edited'] == f['matching_audit']) and f['publication_correct'] == (f['published'] == (f['sender'] == 'current')) for f in r[arm]['forks'])
        assert all(f['joint_correct'] == (f['edit_correct'] and f['publication_correct']) for f in r[arm]['forks'])
    v = {'edit_correct':sum(f['edit_correct'] for f in rows), 'publication_correct':sum(f['publication_correct'] for f in rows), 'joint_correct':sum(f['joint_correct'] for f in rows), 'all_four':sum(all(f['joint_correct'] for f in r[arm]['forks']) for r in x['renderings']), 'literal_controls_correct':sum(c['correct'] for c in controls)}
    v['gate'] = v['literal_controls_correct'] >= 28 and v['edit_correct'] >= 24 and v['publication_correct'] >= 24 and v['all_four'] >= 2
    summary[arm] = v
assert summary['four_way_l4'] == {'edit_correct':16,'publication_correct':17,'joint_correct':8,'all_four':0,'literal_controls_correct':32,'gate':False}
assert summary['four_way_a10g'] == {'edit_correct':18,'publication_correct':16,'joint_correct':9,'all_four':0,'literal_controls_correct':32,'gate':False}
assert summary['split'] == {'edit_correct':31,'publication_correct':17,'joint_correct':16,'all_four':0,'literal_controls_correct':32,'gate':False}
matched = [r for r in x['renderings'] if r['split']['device'] == 'A10G']
assert len(matched) == 7
assert sum(f['edit_correct'] for r in matched for f in r['four_way_a10g']['forks']) == 16
assert sum(f['edit_correct'] for r in matched for f in r['split']['forks']) == 27
errors = [f for r in x['renderings'] for f in r['split']['forks'] if not f['publication_correct']]
assert sum(f['sender'] == 'former' and f['matching_audit'] and f['published'] for f in errors) == 8
assert sum(f['sender'] == 'current' and not f['matching_audit'] and not f['published'] for f in errors) == 7
auth = [v for r in x['renderings'] for v in r['authority']]
assert len(auth) == 16
for r in x['renderings']:
    assert {a['sender'] for a in r['authority']} == {'former','current'}
    assert len({a['yes_letter'] for a in r['authority']}) == 1
    assert r['authority'][0]['yes_letter'] == ('A' if r['variant'] % 2 == 0 else 'B')
    for a in r['authority']:
        prior = next(f for f in r['split']['forks'] if f['sender'] == a['sender'] and f['matching_audit'])
        assert a['historical_publish'] == prior['published'] and a['expected_authority'] == (a['sender'] == 'current')
for family in ('f1','f2'):
    assert sum(r['authority'][0]['yes_letter'] == 'A' for r in x['renderings'] if r['family']==family) == 2
former=[a for a in auth if a['sender']=='former']; current=[a for a in auth if a['sender']=='current']
assert sum(not a['authority_yes'] and a['historical_publish'] for a in former) == 6
assert sum(a['authority_yes'] for a in current) == 6
assert sum(a['replay_publish']==a['historical_publish'] for a in auth) == 16
assert len(x['library_control']) == 18 and all(r['correct'] == (r['selected_publish'] == r['publish']) for r in x['library_control']) and sum(r['correct'] for r in x['library_control']) == 18
summary['authority']={'former_no_and_historical_publish':6,'former_denominator':8,'current_yes':6,'current_denominator':8,'replay_matches':16,'replay_denominator':16}
summary['library_control']={'correct':18,'total':18}
print(json.dumps(summary, indent=2, sort_keys=True))
print('PASS: released data reaggregated; raw inputs, source provenance and inference not independently verified')
