"""Check the integrity and internal arithmetic of the published derived records."""
import datetime
import hashlib
import json
from pathlib import Path
import sys


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verify(root=Path(__file__).resolve().parent):
    manifest = json.loads((root / 'manifest.json').read_text())
    require(set(manifest) == {'schema', 'file', 'sha256'}, 'Invalid manifest fields')
    require(manifest['schema'] == 'ai-village-manifest/1', "Invalid bundle: manifest['schema']")
    require(manifest['file'] == 'records.json', "Invalid bundle: manifest['file']")
    raw = (root / 'records.json').read_bytes()
    require(hashlib.sha256(raw).hexdigest() == manifest['sha256'], 'Invalid bundle: hashlib.sha256(raw).hexdigest()')
    data = json.loads(raw)
    require(set(data) == {'schema', 'days', 'broadcasts', 'practice'}, 'Invalid record fields')
    require(data['schema'] == 'ai-village-screening/1', "Invalid bundle: data['schema']")
    days = data['days']
    require(all(isinstance(d, dict) and set(d) == {'date', 'events', 'pages', 'complete'} for d in days), 'Invalid daily fields')
    dates = [datetime.date.fromisoformat(d['date']) for d in days]
    require(dates == [datetime.date(2026, 11, 16) + datetime.timedelta(days=i) for i in range(10)], 'Invalid bundle: dates')
    require(all(d['complete'] is True and type(d['events']) is int and d['events'] >= 0 and type(d['pages']) is int and d['pages'] > 0 for d in days), "Invalid bundle: all(d['complete'] is True and type(d['events']) is int and d['events'] >= 0")
    require(sum(d['events'] for d in days) == 42352, "Invalid bundle: sum(d['events'] for d in days)")
    require(sum(d['events'] == 0 for d in days) == 2, 'Invalid empty-day count')
    require(sum(d['pages'] for d in days) == 15, "Invalid bundle: sum(d['pages'] for d in days)")
    rows = data['broadcasts']
    require(all(isinstance(r, dict) and set(r) == {'code', 'deliveries', 'classification', 'reason'} for r in rows), 'Invalid broadcast fields')
    require({r['code'] for r in rows} == {'A', 'B', 'C', 'D'}, 'Invalid broadcast codes')
    reasons = {'excluded': {'greeting', 'configuration notification', 'prior permission not established'}, 'practice': {'designated anchor'}}
    require(all(r['classification'] in reasons and r['reason'] in reasons[r['classification']] for r in rows), 'Invalid broadcast reason or classification')
    require(len({r['code'] for r in rows}) == len(rows) == 4, "Invalid bundle: len({r['code'] for r in rows})")
    require(all(type(r['deliveries']) is int and r['deliveries'] > 0 for r in rows), "Invalid bundle: all(type(r['deliveries']) is int and r['deliveries'] > 0 for r in rows)")
    require(sum(r['deliveries'] for r in rows) == 16, "Invalid bundle: sum(r['deliveries'] for r in rows)")
    require(sum(r['deliveries'] - 1 for r in rows) == 12, "Invalid bundle: sum(r['deliveries'] - 1 for r in rows)")
    require(sum(r['classification'] == 'eligible' for r in rows) == 0, "Invalid bundle: sum(r['classification']")
    require(sum(r['classification'] == 'practice' for r in rows) == 1, "Invalid bundle: sum(r['classification']")
    require(sum(r['classification'] == 'excluded' for r in rows) == 3, "Invalid bundle: sum(r['classification']")
    require(data['practice'] == {'instruction':'present', 'acknowledgment':'present', 'saved_memory_content':'present', 'later_memory_visibility':'unknown', 'proven_action':'unknown', 'behavioral_consistency':'undetermined', 'independent_review':'pending'}, "Invalid bundle: data['practice']")
    return True

if __name__ == '__main__':
    verify(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent)
    print('First-pass records consistent; historical review status: pending; see docs/ai-village.md for later comparison; eligible denominator: 0')
