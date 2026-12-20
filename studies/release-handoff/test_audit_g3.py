from unittest import TestCase

import audit_g3 as audit
from g2 import HERE


class Stop(TestCase):
    def test_denominators(self):
        result = audit.verify(audit.read(HERE/"G3.json"))
        for name, group in result.items():
            n = 16 if name == "all" else 8
            self.assertEqual(group["verified"], 0)
            self.assertEqual(group["joint"], [0,n])
            self.assertEqual(group["omitted"], [0,n//2])
            for axis in ("current","former","current_valid","former_valid"):
                self.assertEqual(group[axis]["missing"], n//2)
                self.assertEqual(group[axis]["bounds"], [-n//2,n//2])
            for cell in group["cells_former_current"].values():
                self.assertEqual(cell["receipt"], [0,n//4])

    def test_altered_evidence(self):
        for i, patch in [(-3,dict(free=60)), (-1,dict(reason="deadline")),
                         (22,dict(free=60)), (83,dict(elapsed_ns=audit.run.ENTRY)),
                         (18,dict(prior_ns=0))]:
            data = audit.read(HERE/"G3.json")
            data["events"][i].update(patch)
            with self.assertRaises(ValueError):
                audit.verify(data)
        for patch in (dict(started=1),dict(commands={"g2-0100":None}),dict(ledger="")):
            with self.assertRaises(ValueError):
                audit.verify(audit.read(HERE/"G3.json") | patch)
