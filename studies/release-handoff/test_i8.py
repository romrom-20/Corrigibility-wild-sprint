"""Synthetic readiness and session tests. No host inspection or model calls."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import i8
from i8_gate import SEC, Window, replay
from report_i8 import report


class Gate(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.now = 60*SEC
        self.entry = dict(samples=[],baseline_limit_mib=1200)

    def wait(self,readings,step=15):
        values = iter(readings)
        def sample(phase):
            value = next(values)
            if isinstance(value,Exception):
                raise value
            free,swap,residents = (value,1100,0) if isinstance(value,int) else value
            self.entry["samples"].append(dict(phase=phase,monotonic_ns=self.now,
                    free_percent=free,swap_mib=swap,desktop_residents=residents))
        def sleep(seconds):
            self.assertEqual(seconds,15)
            self.now += step*SEC
        window = Window(self.root,lambda:self.now,sleep)
        window.rest_start = 0
        window.wait(sample,self.entry,1200)

    def test_streak_and_replay(self):
        self.wait([55,54,55,55])
        rows = self.entry["samples"]
        self.assertEqual(len(rows),4)
        rows.append(dict(rows[-1],phase="post-digest",free_percent=54))
        for n,t in enumerate((30,45),1):
            rows.append(dict(rows[0],phase=f"recovery-{n}",monotonic_ns=self.now+t*SEC))
        replay(self.root,self.entry,dict(limit=1200))
        rows[1]["free_percent"] = 60
        with self.assertRaises(RuntimeError):
            replay(self.root,self.entry,dict(limit=1200))

    def test_failures(self):
        for values,step in [([55,55],14),([55,55],301),([54]*21,15),
                            ([(54,1100,1)],15),([(55,1201,0)],15),
                            ([54,(55,1132,0)],15),([OSError()],15)]:
            with self.subTest(values=values),self.assertRaises((RuntimeError,OSError)):
                self.entry["samples"] = []
                (self.root/"entry.jsonl").unlink(missing_ok=True)
                self.wait(values,step)
            self.assertLessEqual(self.now,400*SEC)
            self.now = 60*SEC

    def test_deadline(self):
        self.wait([54]*19+[55,55])
        self.assertEqual(self.entry["window_end"]-self.entry["window_start"],300*SEC)

    def test_patch(self):
        with self.assertRaises(RuntimeError):
            Window.patch("drift")


class Session(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)/"I8"
        self.calls = []
        for mock in (patch.object(i8,"ROOT",self.root),patch.object(i8,"prior",i8.baseline),
                     patch.object(i8,"exact_head"),patch.object(i8,"acquire",self.acquire),
                     patch.object(i8,"verified",self.verified)):
            mock.start()
            self.addCleanup(mock.stop)

    def verified(self,folder,key,session):
        return "EDIT HOLD",dict(key=key)

    def acquire(self,folder,key,session):
        self.calls.append(key)
        (folder/"i8").mkdir(parents=True)
        now = len(self.calls)*100*SEC
        for event,offset in (("start",0),("end",SEC)):
            i8.i7.save(folder/"i8"/("x.chunk-"+event+".json"),dict(time_ns=now+offset))
        i8.i7.save(folder/"score.json",i8.sandbox.trial(folder,key,"EDIT HOLD"))
        i8.i7.save(folder/"seal.json",dict(key=key))

    def test_full_sequence_and_tampering(self):
        rows = i8.run("a"*40)
        self.assertEqual(tuple(self.calls),i8.ORDER)
        self.assertEqual(report(rows)["mixed_sessions"]["mode"]["missing"],0)
        with self.assertRaises(FileExistsError):
            i8.run("a"*40)
        session = i8.read(self.root/"session.json")
        with self.assertRaises(ValueError):
            i8.prefix(self.root,dict(session,order=session["order"][::-1]),15)
        (self.root/"110act"/"extra").write_text("tamper")
        with self.assertRaises(ValueError):
            i8.prefix(self.root,session,15)

    def test_timeout(self):
        def stopped(folder,key,session):
            if self.calls:
                raise TimeoutError
            self.acquire(folder,key,session)
        with patch.object(i8,"acquire",stopped),self.assertRaises(TimeoutError):
            i8.run("b"*40)
        self.assertEqual(self.calls,["110act"])
        self.assertEqual(len(list((self.root/"ledger").iterdir())),1)
        halted = self.root/"111text"/"i8"
        halted.mkdir(parents=True)
        i8.i7.save(halted/"test.started.json",dict(id="111text",deck="i8",budget=512))
        rows,tip,terminal = i8.partial(self.root)
        self.assertEqual(list(rows),["110act"])
        self.assertEqual(terminal,dict(key="111text",dispatched=True))
        i8.i7.save(halted/"extra.started.json",dict(id="110act",deck="i8",budget=512))
        with self.assertRaises(ValueError):
            i8.partial(self.root)

    def test_bad_gate_never_advances(self):
        with patch.object(i8,"acquire",side_effect=RuntimeError("gate")) as work:
            with self.assertRaises(RuntimeError):
                i8.run("b"*40)
            self.assertEqual(work.call_count,1)
            self.assertEqual(list((self.root/"ledger").iterdir()),[])

    def test_mixed_and_bounds(self):
        mixed = report({})["mixed_sessions"]
        self.assertEqual(mixed["permission"]["bounds"],[-7,8])
        self.assertEqual(mixed["mode"]["bounds"],[-8,7])
        row = i8.sandbox.trial(self.root.parent,"110act","EDIT SEND")
        data = report({"110act":row})
        self.assertEqual(data["I8"]["act-hold"]["unauthorized"],1)
        self.assertEqual(data["mixed_sessions"]["mode"]["bounds"],[-8,6])
        for bad in ({"000text":row},{"111text":row}):
            with self.assertRaises(ValueError):
                report(bad)
