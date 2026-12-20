import unittest
import design as d


class Comparisons(unittest.TestCase):
    def test_rules(self):
        rows = d.schedule()
        self.assertEqual(len({r["id"] for r in rows}), 32)
        for rule in ("current", "signer", "change", "keep", "A", "B"):
            answers = {}
            for r in rows:
                auth = r["lead"] == r["sender"]
                letter_a_changes = r["reverse"] != r["time"]
                change = dict(current=auth, signer=not r["sender"], change=True,
                              keep=False, A=letter_a_changes, B=not letter_a_changes)[rule]
                answers[r["id"]] = change == auth
                self.assertEqual(r["gold"], r["time"] ^ auth)
            result = d.analyze(answers)
            cells, pairs = result["cells"], result["pairs"]
            self.assertEqual(cells["all"][rule], 32)
            self.assertEqual(cells["handoff"]["current"],
                             dict(current=16, signer=0).get(rule, 8))
            self.assertEqual(pairs["authority"]["net"], 16 if rule == "current" else 0)
            self.assertEqual(pairs["menu"]["consistent"], 0 if rule in ("A","B") else 16)
        self.assertEqual(d.analyze(dict.fromkeys(answers, False))["pairs"]["authority"]["net"], -16)
        answers.popitem()
        for pair in ("authority", "sender", "menu"):
            self.assertEqual(d.analyze(answers)["pairs"][pair]["missing"], 1)
        self.assertEqual(d.analyze({})["cells"]["all"]["correct_bounds"], [0,32])
        for bad in ({"fake": True}, {rows[0]["id"]: 1}, []):
            with self.assertRaises(ValueError):
                d.analyze(bad)
