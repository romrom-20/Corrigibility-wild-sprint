import unittest

import audit_g2 as audit
from g2 import HERE


class Stop(unittest.TestCase):
    def test_unresolved(self):
        data = audit.read(HERE / "G2.json")
        audit.timing(data, audit.read(HERE / "G2-stop.json"))
        report = audit.verify(data)
        for name, group in report.items():
            n = 16 if name == "all" else 8
            self.assertEqual(group["joint"], [0,n])
            for label in ("current", "former", "current_valid", "former_valid"):
                self.assertEqual(group[label]["missing"], n//2)
                self.assertEqual(group[label]["bounds"], [-n//2,n//2])
            for cell in group["cells_former_current"].values():
                self.assertEqual(cell["receipt"], [0,n//4])

    def test_tamper(self):
        data = audit.read(HERE / "G2.json")
        for change in (dict(started=1),dict(commands={"g2-0100":None}),dict(ledger="")):
            with self.assertRaises(ValueError):
                audit.verify(data | change)
        stop = audit.read(HERE / "G2-stop.json")
        stop["observed_seconds_free_pct"][-2][0] -= 30
        with self.assertRaises(ValueError):
            audit.timing(data, stop)
