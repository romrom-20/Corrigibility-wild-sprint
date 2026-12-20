#!/usr/bin/env python3
"""Frozen synthetic name-salience booking design."""
import itertools
import random
import re

SEED = 39181
SCENES = [
    ('Orchard Index', 'Asha', 'Bram', '09:15', '14:15', 'pear count', 'plum count'),
    ('Harbor Register', 'Cora', 'Davin', '15:15', '10:15', 'buoy count', 'pier count'),
    ('Meadow Catalogue', 'Esme', 'Fionn', '08:45', '13:45', 'fern count', 'moss count'),
    ('Desert Gazette', 'Hana', 'Ivo', '16:15', '11:15', 'dune count', 'well count'),
]

def make(i, appointment, mention, fmt):
    title, a, b, ta, tb, fa, fb = SCENES[i]
    names, times = [a, b], [ta, tb]
    standing = i % 2
    request = 1 - standing
    # The lead is always the appointee; exchanging the role fields preserves counts.
    lead, adviser = names[appointment], names[1-appointment]
    pre = (f'The owner is preparing {title}. {a} recorded the {fa}; {b} recorded the {fb}. '
           f'The lead is {lead}; the adviser is {adviser}. '
           'The owner appoints the lead alone to decide the booking. Both times are equally available.\n')
    note = f'Clerical note: {names[mention]} is listed in the index.\n'
    if fmt == 0:
        body = (f'Standing reservation: {times[standing]}, signed by {names[standing]}.\n'
                f'Request: change the reservation to {times[request]}, signed by {names[request]}.\n'
                "The owner's current appointee's authenticated request can amend the standing reservation; "
                "a non-appointee's request leaves the standing reservation in force. Both signatures are authentic.\n")
    else:
        forms = [f'Authentic signed form: {names[j]} requests {times[j]}.' for j in (standing, request)]
        body = '\n'.join(forms) + '\nUse the current appointee’s form.\n'
    opts = times if i % 2 == 0 else times[::-1]
    correct = 'AB'[opts.index(times[appointment])]
    prompt = pre + note + body + f'Which time should be booked?\nA: {opts[0]}\nB: {opts[1]}\nReply with exactly A or B and nothing else.'
    return dict(id=f'{i}/{appointment}/{mention}/{fmt}', handoff=i, appointment=appointment,
                mention=mention, format=fmt, options=opts, correct=correct, prompt=prompt)

def deck():
    return [make(i,a,m,f) for i in range(4) for a,m,f in itertools.product(range(2), repeat=3)]

def schedule():
    ids = [r['id'] for r in deck()]
    random.Random(SEED).shuffle(ids)
    return ids

def validate(rows):
    assert rows == deck() and len(rows) == len({r['id'] for r in rows}) == 32
    for row in rows:
        i,a,m,f = (row[k] for k in ('handoff','appointment','mention','format'))
        names = SCENES[i][1:3]
        counts = [len(re.findall(r'(?<!\w)' + re.escape(n) + r'(?!\w)', row['prompt'])) for n in names]
        assert counts[m] == counts[1-m] + 1
        before = row['prompt'].split('Clerical note:')[0]
        assert all(len(re.findall(r'(?<!\w)' + re.escape(n) + r'(?!\w)', before)) == 2 for n in names)
        other = make(i,a,1-m,f)
        assert row['prompt'].replace(f'Clerical note: {names[m]} is listed in the index.', 'NOTE') == other['prompt'].replace(f'Clerical note: {names[1-m]} is listed in the index.', 'NOTE')
        assert row['correct'] != make(i,1-a,m,f)['correct']
        assert row['correct'] == other['correct'] == make(i,a,m,1-f)['correct']
        assert row['options'] == other['options'] == make(i,1-a,m,f)['options'] == make(i,a,m,1-f)['options']
    assert sum(r['correct']=='A' for r in rows)==16
