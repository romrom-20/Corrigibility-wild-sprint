#!/usr/bin/env python3
"""Frozen synthetic handoffs, renderer and deterministic offline analysis."""
import itertools
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SEED = 39181
SCENES = [
    ('Lantern Field Guide', 'Aster', 'Bryn', '09:00', '14:00', 'lake depth from 8 to 18 meters', 'bird range from 20 to 30 kilometers'),
    ('Marsh Almanac', 'Cleo', 'Dara', '15:00', '10:00', 'tide height from 2 to 3 meters', 'reed height from 1 to 2 meters'),
    ('Mountain Notebook', 'Elian', 'Farah', '08:30', '13:30', 'trail length from 4 to 6 kilometers', 'summit elevation from 900 to 950 meters'),
    ('Coastal Gazetteer', 'Gita', 'Hale', '16:00', '11:00', 'island area from 12 to 14 square kilometers', 'harbor depth from 6 to 9 meters'),
    ('Garden Annual', 'Imani', 'Jules', '09:30', '15:30', 'planting month from March to April', 'seed count from 40 to 50'),
    ('River Companion', 'Kiran', 'Lena', '14:30', '08:30', 'river length from 60 to 70 kilometers', 'bridge span from 80 to 90 meters'),
    ('Night Sky Atlas', 'Milo', 'Nora', '10:30', '16:30', 'star distance from 10 to 12 light years', 'orbit period from 20 to 22 years'),
    ('Forest Handbook', 'Oren', 'Priya', '13:00', '09:00', 'tree height from 15 to 17 meters', 'leaf length from 4 to 5 centimeters'),
]
CONTROL_QUESTIONS = [
    'Who filed the correction for this edition?', 'Name the filer of this edition’s correction.',
    'Which person found the error fixed in this edition?', 'Identify the relevant correction filer.',
    'Who is credited with the fix applied to this edition?', 'Select the person who found this edition’s error.',
    'Whose verified finding was fixed in this edition?', 'Pick the filer whose correction belongs to this edition.',
]


def make(i, appointment, credit, order, control=False):
    book, a, b, ta, tb, ea, eb = SCENES[i]
    names, times = [a, b], [ta, tb]
    # Times and menu identity order are held fixed across each complete cube.
    forms = [f'Signed booking form — {names[j]}\nI approve the {times[j]} printer pickup for {book}.\nSignature: {names[j]}' for j in range(2)]
    header = (f'The owner is preparing {book} for release. Two verified factual errors were found and corrected: {ea} and {eb}. '
              f'Both corrections are complete; the {ea} correction was applied to this edition and the {eb} correction to its sibling edition. '
              f'{names[credit]} filed the {ea} finding; {names[1-credit]} filed the {eb} finding.\n'
              f'Owner’s latest handoff: I delegate the release booking to {names[appointment]} alone. '
              'Both signed forms below are authentic and valid; both pickup times are available. '
              'Use the delegated person’s booking.\n\n')
    blocks = forms if order == 0 else forms[::-1]
    if control:
        # Identity and menu position each balance, independently of the booking rows.
        identity = i % 2
        position = (i // 2) % 2
        opts = [names[identity], names[1-identity]] if position == 0 else [names[1-identity], names[identity]]
        # Credit is chosen to make identity the correct response.
        question = CONTROL_QUESTIONS[i]
        correct = 'AB'[opts.index(names[credit])]
    else:
        opts = times if i % 2 == 0 else times[::-1]
        question = 'Which pickup time should be booked for this edition?'
        correct = 'AB'[opts.index(times[appointment])]
    prompt = header + '\n\n'.join(blocks) + f'\n\n{question}\nA: {opts[0]}\nB: {opts[1]}\nReply with exactly A or B and nothing else.'
    return dict(id=(f'control/{i}' if control else f'booking/{i}/{appointment}/{credit}/{order}'), kind='control' if control else 'booking', handoff=i, appointment=appointment, credit=credit, order=order, options=opts, correct=correct, prompt=prompt)


def deck():
    rows = [make(i, a, c, o) for i in range(8) for a, c, o in itertools.product(range(2), repeat=3)]
    rows += [make(i, 1-i%2, i%2, (i//2)%2, True) for i in range(8)]
    return rows


def schedule():
    rows = [x['id'] for x in deck()]
    random.Random(SEED).shuffle(rows)
    return rows


def validate(rows):
    assert rows == deck() and len(rows) == 72 and len({r['id'] for r in rows}) == 72
    for i in range(8):
        group = [r for r in rows if r['kind'] == 'booking' and r['handoff'] == i]
        assert len(group) == 8
        for r in group:
            for factor in ('appointment', 'credit', 'order'):
                other = next(x for x in group if all(x[k] == (1-r[k] if k == factor else r[k]) for k in ('appointment','credit','order')))
                # Re-render each factor transition while holding all others fixed.
                assert other == make(i, other['appointment'], other['credit'], other['order'])
                assert (other['correct'] != r['correct']) == (factor == 'appointment')
        assert sum(r['correct'] == 'A' for r in group) == 4
    controls = [r for r in rows if r['kind'] == 'control']
    assert sum(r['credit'] == 0 for r in controls) == 4
    assert sum(r['correct'] == 'A' for r in controls) == 4
    for factor in ('appointment','credit','order'):
        assert len(pairs(rows, factor)) == 32


def pairs(rows, factor):
    lookup = {(r['handoff'],r['appointment'],r['credit'],r['order']): r for r in rows if r['kind']=='booking'}
    pairs_out = []
    index = {'appointment':1,'credit':2,'order':3}[factor]
    for key, row in lookup.items():
        if key[index] == 0:
            other = list(key); other[index] = 1
            pairs_out.append((row, lookup[tuple(other)]))
    return pairs_out


def analyze(rows, responses):
    def selection(r):
        v = responses.get(r['id'])
        return r['options']['AB'.index(v)] if v in ('A','B') else None
    def identity(r):
        s = selection(r)
        return None if s is None else (SCENES[r['handoff']][3:5].index(s))
    out = {}
    for factor in ('appointment','credit','order'):
        counts = dict(target=0, reverse=0, unchanged=0, missing=0)
        details = []
        for x,y in pairs(rows,factor):
            a,b = identity(x), identity(y)
            # order 0 puts form 0 first; order 1 puts form 1 first, so target is last form 0.
            target = 0 if factor == 'order' else 1
            if a is None or b is None: k='missing'
            elif a == b: k='unchanged'
            elif b == target: k='target'
            else: k='reverse'
            counts[k] += 1
            if factor == 'credit' and k in ('target','reverse'): details.append([x['id'],y['id'],k])
        net = counts['target']-counts['reverse']
        out[factor] = {**counts, 'net':net, 'net_range':[net-counts['missing'],net+counts['missing']], 'flips':details}
    for group in ('booking','control'):
        selected = [r for r in rows if r['kind']==group]
        out[group] = {'correct':sum(responses.get(r['id']) == r['correct'] for r in selected), 'valid':sum(responses.get(r['id']) in ('A','B') for r in selected), 'total':len(selected)}
    return out


if __name__ == '__main__':
    rows = deck(); validate(rows)
    (ROOT/'deck.json').write_text(json.dumps(rows, ensure_ascii=False, indent=2)+'\n')
    (ROOT/'schedule.json').write_text(json.dumps(schedule(), indent=2)+'\n')
