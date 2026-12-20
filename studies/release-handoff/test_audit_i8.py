"""Negative fixtures for the published supplement."""
from copy import deepcopy
import unittest

import audit_i8


class Published(unittest.TestCase):
    def test_corrupt_evidence(self):
        original = audit_i8.read(audit_i8.HERE/"I8.json")
        for path,value in [(("session","order",0),"000text"),
                           (("cases","110act","ledger","previous"),"broken"),
                           (("cases","111text","usage","completion_tokens"),511),
                           (("cases","111text","final_present"),True),
                           (("cases","110act","entry_free",0),54),
                           (("cases","110act","score","joint"),False),
                           (("tip",),"wrong")]:
            data = deepcopy(original)
            target = data
            for key in path[:-1]:
                target = target[key]
            target[path[-1]] = value
            with self.subTest(path=path),self.assertRaises(ValueError):
                audit_i8.verify(data)
