"""Portable synthetic slot diagnostics. No private receipts or backend."""

import hashlib
import json
import unittest

import design
import safeguards as safe

AB = 'root ::= "A" | "B"'
RULES = [AB, AB, design.GRAMMARS["B"], design.GRAMMARS["U"]]
PREFIX = "0.00.012.345 D slot launch_slot_: id  0 | task -1 | launching slot : "
PROMPT = "synthetic fixture ☃"
DIGEST = hashlib.sha256(PROMPT.encode()).hexdigest()


def body(rule):
    return dict(seed=39181, temperature=0, max_tokens=512, stream=False, grammar=rule)


def launch(prior, task):
    slot = dict(safe._EMPTY)
    if prior:
        params = dict.fromkeys(sorted(safe._PARAMS), 0)
        params.update(
            body(prior), n_predict=512, grammar_lazy=False, grammar_triggers=[]
        )
        slot.update(
            id_task=task,
            params=params,
            prompt=PROMPT,
            generated="",
            next_token=[
                dict(has_next_token=False, has_new_line=False, n_remain=-1, n_decoded=0)
            ],
            n_prompt_tokens=7,
            n_prompt_tokens_cache=0,
            n_prompt_tokens_processed=0,
        )
    return slot


def lines(i, rule, prior):
    return [
        f"Grammar (): {rule}\n",
        PREFIX + json.dumps(launch(prior, 3 * (i - 1))) + "\n",
        f"0.00.012.346 I slot launch_slot_: id  0 | task {3 * i} | processing task, is_child = 0\n",
    ]


def fixture(index=-1, mutate=lambda x: x):
    data = b""
    ranges = []
    for i, rule in enumerate(RULES):
        parts = lines(i, rule, RULES[i - 1] if i else None)
        if i == index:
            parts = mutate(parts)
        start = len(data)
        data += "".join(parts).encode()
        ranges.append((start, len(data), body(rule), dict(sha256=DIGEST)))
    return data, ranges


class Trace(unittest.TestCase):
    def test_transitions(self):
        data, ranges = fixture()
        for i in range(len(ranges)):
            safe.check_log_ranges(data[: ranges[i][1]], ranges[: i + 1])
        for i in range(1, 4):
            safe.check_log_ranges(
                *fixture(
                    i,
                    lambda p: [
                        p[0],
                        p[1]
                        .replace('grammar"', r'gramm\u0061r"')
                        .replace("root", r"ro\u006ft"),
                        p[2],
                    ],
                )
            )

    def test_unrelated_and_conflicting(self):
        for i in range(4):
            for extra in (
                "unrelated Grammar (): " + RULES[i],
                'Grammar (root ::= "Z"): ' + RULES[i],
                'Grammar: root ::= "Z"',
                r'{"gramm\u0061r":"x"}',
            ):
                with self.assertRaises(RuntimeError):
                    safe.check_log_ranges(*fixture(i, lambda p: [extra + "\n"] + p[1:]))
        with self.assertRaises(RuntimeError):
            safe.check_log_ranges(
                *fixture(1, lambda p: [p[0], p[1].replace("id  0", "id  1"), p[2]])
            )
        with self.assertRaises(RuntimeError):
            safe.check_log_ranges(
                *fixture(1, lambda p: [p[0], p[1], p[2].replace("task 3", "task 0")])
            )
        with self.assertRaises(RuntimeError):
            safe.check_log_ranges(
                *fixture(2, lambda p: [p[0], p[1].replace("slot : ", "slot : {"), p[2]])
            )

    def test_wrong_prior(self):
        for i in (1, 2, 3):
            for attr, value in (
                ("id", 1),
                ("id_task", 3 * i),
                ("prompt", "wrong"),
                ("is_processing", True),
                ("grammar", RULES[i] if i > 1 else RULES[2]),
                ("grammar_lazy", True),
                ("seed", 0),
            ):

                def mutate(parts):
                    slot = launch(RULES[i - 1], 3 * (i - 1))
                    (slot if attr in slot else slot["params"])[attr] = value
                    parts[1] = PREFIX + json.dumps(slot) + "\n"
                    return parts

                with self.subTest(i=i, attr=attr), self.assertRaises(RuntimeError):
                    safe.check_log_ranges(*fixture(i, mutate))

    def test_malformed(self):
        for i in (1, 2, 3):
            for replace in (
                lambda l: l.replace('"id":', r'"\u0069d":0,"id":'),
                lambda l: l.replace('"grammar":', r'"gr\u0061mmar":"x","grammar":'),
                lambda l: l.replace('"seed":', '"seed":NaN,"extra":'),
                lambda l: l.replace(PREFIX, ""),
                lambda l: l.replace("task -1", "task 0"),
                lambda l: l[:-2] + "\n",
                lambda l: l.rstrip() + " {}\n",
                lambda l: l + l,
                lambda l: "",
            ):
                with (
                    self.subTest(i=i, replace=replace),
                    self.assertRaises(RuntimeError),
                ):
                    safe.check_log_ranges(
                        *fixture(i, lambda p: [p[0], replace(p[1]), p[2]])
                    )

    def test_order_and_bounds(self):
        for i in range(4):
            for order in (
                (1, 2),
                (0, 0, 1, 2),
                (1, 0, 2),
                (0, 2, 1),
                (0, 1),
                (0, 1, 2, 2),
            ):
                with self.subTest(i=i, order=order), self.assertRaises(RuntimeError):
                    safe.check_log_ranges(*fixture(i, lambda p: [p[j] for j in order]))
        data, ranges = fixture()
        for extra in lines(2, RULES[2], RULES[1]):
            with self.assertRaises(RuntimeError):
                safe.check_log_ranges(data + extra.encode(), ranges)
        for delta in (-1, 1):
            for field in (0, 1):
                changed = list(ranges[2])
                changed[field] += delta
                with self.assertRaises(RuntimeError):
                    safe.check_log_ranges(
                        data, ranges[:2] + [tuple(changed)] + ranges[3:]
                    )
