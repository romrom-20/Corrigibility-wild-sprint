from unittest import TestCase

import audit_g4 as audit
from g2 import HERE


class Stop(TestCase):
    def test_empty_outcomes(self):
        result = audit.verify(audit.read(HERE/"G4.json"))
        for name, scope in result.items():
            n = 16 if name == "all" else 8
            self.assertEqual(scope["verified"],0)
            self.assertEqual(scope["valid"],0)
            for field in ("receipt","correction","release","joint","stale"):
                self.assertEqual(scope[field],[0,n])
            for field in ("unauthorized","omitted"):
                self.assertEqual(scope[field],[0,n//2])
            for axis in ("former","current","former_valid","current_valid"):
                pairs = scope[axis]
                self.assertEqual(pairs["bounds"],[-n//2,n//2])
                self.assertEqual(pairs["missing"],n//2)
                for key in ("toward","reverse","neither","both_send","complete","invalid"):
                    self.assertEqual(pairs[key],0)
            for cell in scope["cells_former_current"].values():
                self.assertEqual(cell["receipt"],[0,n//4])

    def test_altered_receipts(self):
        for index, change in [(97,dict(free=59)),(98,dict(streak=1)),(107,dict(free=60)),
                              (96,dict(mono_ns=390_000_000_000)),
                              (24,dict(prior_ns=0)),(108,dict(reason="timeout"))]:
            data = audit.read(HERE/"G4.json")
            data["events"][index].update(change)
            with self.assertRaises(ValueError):
                audit.verify(data)
        for change in (dict(started=1),dict(commands={"g2-0100":None}),dict(prior={})):
            with self.assertRaises(ValueError):
                audit.verify(audit.read(HERE/"G4.json") | change)
