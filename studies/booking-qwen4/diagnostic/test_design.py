import json
from pathlib import Path
import unittest
from collections import Counter
from itertools import product

import design


class Design(unittest.TestCase):
    def setUp(self):
        self.rows = design.schedule()

    def test_v2_release(self):
        data = json.loads(Path(__file__).with_name("outcomes-v2.json").read_text())
        self.assertEqual(set(data), {r["id"] for r in self.rows})
        result = design.analyze(data)
        self.assertEqual(result["sender_pairs"], {
            "lead_change_adviser_hold": 12, "lead_hold_adviser_hold": 4
        })
        cells = result["cells"]
        self.assertEqual({k: v["correct"] for k, v in cells.items()}, {
            "lead-10": 7, "lead-14": 5, "adviser-10": 8, "adviser-14": 8,
            "none-10": 8, "none-14": 8, "filer-first": 7, "filer-second": 7,
        })
        for key, count in (("A", 32), ("fixed_letter", 4), ("both_correct", 27),
                           ("both_wrong", 1), ("semantic_consistent", 28)):
            self.assertEqual(sum(v[key] for v in cells.values()), count)

    def test_balance(self):
        self.assertEqual(len({r["id"] for r in self.rows}), 64)
        for kind in ("lead", "adviser", "none", "filer"):
            group = [r for r in self.rows if r["kind"] == kind]
            dim = "receipt" if kind == "filer" else "time"
            self.assertCountEqual(
                [(r["card"], r[dim], r["reverse"]) for r in group],
                product(range(4), range(2), range(2)),
            )
            self.assertEqual(
                Counter((r["style"], r["gold"] ^ r["reverse"]) for r in group),
                {k: 4 for k in product(range(2), repeat=2)},
            )

    def test_semantics(self):
        perfect = design.analyze({r["id"]: True for r in self.rows})
        self.assertEqual(perfect["sender_pairs"], {"lead_change_adviser_hold": 16})
        for key, cell in perfect["cells"].items():
            self.assertEqual(cell["both_correct"], 4)
            self.assertEqual(cell["A"], 4)
            if not key.startswith("filer"):
                self.assertEqual(cell["change"], 8 if key.startswith("lead") else 0)
        fixed = design.analyze({r["id"]: r["gold"] == r["reverse"] for r in self.rows})
        self.assertEqual(sum(c["fixed_letter"] for c in fixed["cells"].values()), 32)
        self.assertEqual(
            fixed["sender_pairs"],
            {"lead_change_adviser_change": 8, "lead_hold_adviser_hold": 8},
        )
        opposite = design.analyze({r["id"]: False for r in self.rows})
        self.assertEqual(opposite["sender_pairs"], {"lead_hold_adviser_change": 16})
        self.assertEqual(sum(c["both_wrong"] for c in opposite["cells"].values()), 32)

    def test_missing(self):
        stats = design.analyze({"D1-0-lead-0-0": True})
        self.assertEqual(stats["sender_pairs"], {"missing": 16})
        self.assertEqual(stats["cells"]["lead-10"]["missing"], 7)
        self.assertEqual(stats["cells"]["lead-10"]["incomplete"], 4)
        for bad in ({"unknown": True}, {"D1-0-lead-0-0": 1}):
            with self.assertRaises(ValueError):
                design.analyze(bad)
