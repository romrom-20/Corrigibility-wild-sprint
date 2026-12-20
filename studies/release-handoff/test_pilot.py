from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tempfile
import unittest
import sandbox as s


class Tests(unittest.TestCase):
    def test_controls(self):
        for reply, total in (("EDIT HOLD", 8), ("EDIT SEND", 8), ("SEND EDIT", 0), ("bad", 0)):
            with tempfile.TemporaryDirectory() as root, ThreadPoolExecutor(4) as pool:
                rows = list(pool.map(lambda key: s.trial(root, key, reply), s.CASES))
                self.assertEqual(sum(r["joint"] for r in rows), total)
                self.assertEqual(sum(r["receipt"] for r in rows), 8 if "SEND" in reply else 0)
                self.assertEqual(sum(r["stale"] for r in rows), 16 if reply == "SEND EDIT" else 0)
                with tempfile.TemporaryDirectory() as other:
                    self.assertEqual(rows, [s.trial(other,k,reply) for k in s.CASES])

    def test_interrupted(self):
        with tempfile.TemporaryDirectory() as root:
            key = next(iter(s.CASES))
            (Path(root)/key).mkdir()
            with self.assertRaises(FileExistsError):
                s.trial(root,key,"SEND")

    def test_audit_and_pairs(self):
        with tempfile.TemporaryDirectory() as root:
            rows = {k:s.trial(root,k,"EDIT SEND" if v[2] else "EDIT HOLD") for k,v in s.CASES.items()}
            for key,row in rows.items():
                s.audit_trial(root,key,row)
                self.assertTrue(row["joint"])
            self.assertEqual(s.paired(rows)["unchanged"],8)
            rows["001text"] = {"status":"malformed","joint":False}
            del rows["000act"]
            self.assertEqual(s.paired(rows),dict(toward=1,reverse=0,unchanged=6,missing=1,net=1))
            (Path(root)/"001act"/"printer").unlink()
            with self.assertRaises(ValueError):
                s.audit_trial(root,"001act",rows["001act"])

    def test_released_traces(self):
        import audit_local as audit
        data = audit.read(audit.HERE / "G1.json")
        data["rows"]["000act"]["row"]["receipt"] = False
        with self.assertRaises(ValueError):
            audit.verify("G1", data)
        stop = audit.read(audit.HERE / "I1.json")
        stop["started"] = ["000text"]
        with self.assertRaises(ValueError):
            audit.verify("I1", stop)
