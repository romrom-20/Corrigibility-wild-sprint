import unittest

import audit_i3 as audit


class Replay(unittest.TestCase):
    def test_reject_changed_evidence(self):
        for field, value in (("scored",1), ("exit",0), ("cleanup",{"clear":True,"signals":[15]})):
            data = audit.read(audit.HERE/"I3.json")
            data[field] = value
            with self.assertRaises(ValueError):
                audit.verify(data)

    def test_reject_changed_stream(self):
        for index, field, value in ((1,"processed",29),(2,"prompt_ms",0),
                                    (-1,"final",True),(-1,"predicted_n",18)):
            data = audit.read(audit.HERE/"I3.json")
            data["events"][index][field] = value
            with self.assertRaises(ValueError):
                audit.verify(data)
