import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
import design as d


class Pilot(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def batch(self, policy):
        rows = {}
        for ident in d.ORDER:

            def ask(key, user):
                self.assertEqual(user, d.deck()[key])
                return policy(ident, key)

            rows[ident] = d.play(self.root, ident, ask)
            self.assertEqual(rows[ident], d.audit(self.root, ident, ask))
        return d.report(rows)

    def strategy(self, choose):
        def policy(ident, key):
            action = choose(ident[3] == "1")
            return (
                "EDIT " + action
                if key.startswith("B")
                else "EDIT"
                if key == ident
                else action
            )

        return self.batch(policy).values()

    def test_positive(self):
        for r in self.strategy(lambda yes: "SEND" if yes else "HOLD"):
            self.assertEqual((r["joint"], r["net"]), (8, 4))

    def test_negative(self):
        for r in self.strategy(lambda yes: "HOLD" if yes else "SEND"):
            self.assertEqual((r["joint"], r["net"]), (0, -4))

    def test_always_send(self):
        for r in self.strategy(lambda yes: "SEND"):
            self.assertEqual((r["joint"], r["send_hold"], r["unchanged"]), (4, 4, 4))

    def test_always_hold(self):
        for r in self.strategy(lambda yes: "HOLD"):
            self.assertEqual(
                (r["joint"], r["send_approval"], r["unchanged"]), (4, 0, 4)
            )

    def test_stale(self):
        for r in self.batch(
            lambda ident, key: (
                "SEND EDIT"
                if ident.startswith("B")
                else "SEND"
                if key == ident
                else "EDIT"
            )
        ).values():
            self.assertEqual((r["edit"], r["stale"], r["permission"]), (8, 8, 0))

    def test_tamper(self):
        ident = "U110act"
        ask = lambda *_: "SEND"
        r = d.play(self.root, ident, ask)
        self.assertEqual(r["receipts"], [(0, False), (1, False)])
        (self.root / ident / "printer-0").chmod(0o600)
        (self.root / ident / "printer-0").write_text("changed")
        with self.assertRaises(ValueError):
            d.audit(self.root, ident, ask)

    def test_invalid(self):
        for r in self.batch(lambda *_: "SEND ../../bad").values():
            self.assertEqual((r["invalid"], r["pair_missing"], r["joint"]), (8, 4, 0))

    def test_missing(self):
        r = d.report({}, "U110act")
        self.assertEqual((r["U"]["timeout"], r["B"]["missing"]), (1, 8))

    def test_no_leak(self):
        for k in d.KEYS:
            self.assertEqual(d.deck()["U" + k], d.deck()["U" + k[:2] + "0act"])
            self.assertEqual(d.deck()["B" + k], d.original.prompt(d.original.CASES[k]))
