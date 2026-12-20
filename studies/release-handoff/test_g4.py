"""Synthetic clocks, probes and directories only."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

import run_g4 as r
from test_g3 import Clock


class Filter(TestCase):
    def setUp(self):
        self.clock = Clock()
        self.pre = Mock()
        self.pre.acquire.memory.return_value = (5,60)
        self.rows = []
        self.log = r.Journal(lambda _,row:self.rows.append(row),Path("mock"),self.clock)

    def wait(self, prior=0):
        self.log("begin",block="mock",prior_ns=prior)
        return r.wait_ready(self.pre,5,prior,self.log,self.clock)

    def sequence(self, values):
        self.pre.acquire.memory.side_effect = [(5,64)]+[(5,f) for f in values]
        charge = self.wait()
        polls = [v["mono_ns"] for v in self.rows if v["event"]=="poll"]
        self.assertEqual(polls,[(30+15*i)*r.SECOND for i in range(len(values))])
        self.assertEqual(charge,polls[-1])
        return [v["streak"] for v in self.rows if v["event"] in
                ("qualifying","below_60","ready")]

    def test_transient(self):
        self.assertEqual(self.sequence([60,59,60,61,60]),[1,0,1,2,3])

    def test_interrupted(self):
        self.assertEqual(self.sequence([65,60,59,59,60,60,60]),[1,2,0,0,1,2,3])

    def test_five_entries(self):
        prior = 0
        for n in range(1,6):
            prior = self.wait(prior)
            self.assertEqual(prior,n*60*r.SECOND)
            self.log("entry_check")
            self.assertEqual(self.rows[-1]["charged_total_ns"],prior)
        self.assertEqual(self.pre.acquire.memory.call_count,20)

    def test_total_equality(self):
        self.assertEqual(self.wait(r.TOTAL-60*r.SECOND-1),r.TOTAL-1)
        with self.assertRaisesRegex(RuntimeError,"total deadline"):
            self.wait(r.TOTAL-60*r.SECOND)
        self.assertEqual(self.rows[-1]["event"],"wait_stop")
        self.assertEqual(self.rows[-1]["streak"],2)

    def test_entry_equality(self):
        self.pre.acquire.memory.return_value = (5,59)
        with self.assertRaisesRegex(RuntimeError,"entry deadline"):
            self.wait()
        self.assertEqual(self.clock.now,r.ENTRY)
        self.assertEqual(self.rows[-1]["elapsed_ns"],r.ENTRY)

    def test_slow_writes(self):
        for event,delay,calls in (("begin",900,0),("checking",900,0),
                                  ("qualifying",870,2),("ready",840,4)):
            def save(_,row):
                self.rows.append(row)
                if row["event"] == event:
                    self.clock.now += delay*r.SECOND
            self.log.save = save
            self.pre.reset_mock()
            with self.assertRaisesRegex(RuntimeError,"entry deadline"):
                self.wait()
            self.assertEqual(self.pre.idle_host.call_count,calls)
            self.assertEqual(self.rows[-1]["event"],"wait_stop")
            self.assertIsNone(self.log.charged)

    def test_reversal_during_final_read(self):
        def read():
            if self.pre.acquire.memory.call_count == 4:
                self.clock.jump = 640*r.SECOND
            return (5,60)
        def save(_,row):
            self.rows.append(row)
            self.clock.jump = 0
        self.pre.acquire.memory.side_effect = read
        self.log.save = save
        with self.assertRaisesRegex(RuntimeError,"total deadline"):
            self.wait(2000*r.SECOND)
        self.assertEqual(self.rows[-1]["elapsed_ns"],700*r.SECOND)

    def test_sleep_gap(self):
        self.clock.sleep = lambda _:setattr(self.clock,"now",r.ENTRY+1)
        with self.assertRaisesRegex(RuntimeError,"entry deadline"):
            self.wait()
        self.assertEqual(self.pre.acquire.memory.call_count,1)

    def test_short_sleep(self):
        self.clock.sleep = lambda _:None
        with self.assertRaisesRegex(RuntimeError,"short rest"):
            self.wait()

    def test_hard_failures(self):
        for failure in [(133,59),(5,-1),OSError("probe")]:
            self.pre.acquire.memory.side_effect = [(5,60),(5,60),failure]
            with self.assertRaises((RuntimeError,OSError)):
                self.wait()
            self.assertEqual(self.rows[-1]["event"],"wait_stop")
            self.assertEqual(self.rows[-1]["streak"],1)
        self.pre.idle_host.side_effect = RuntimeError("busy")
        with self.assertRaisesRegex(RuntimeError,"busy"):
            self.wait()


class Isolation(TestCase):
    def test_seals(self):
        with TemporaryDirectory() as d:
            a,b = Path(d)/"a",Path(d)/"b"
            a.mkdir()
            b.mkdir()
            with patch.object(r.g3.old,"SESSION",a), patch.object(r.g3,"SESSION",b), patch.dict(
                    r.TREES,G2=r.audit_g2.ledger(a),G3=r.audit_g2.ledger(b)):
                r.sealed()
                for folder in (a,b):
                    path = folder/"changed"
                    path.touch()
                    with self.assertRaises(ValueError):
                        r.sealed()
                    path.unlink()
                (b/"case.start").touch()
                with patch.dict(r.TREES,G3=r.audit_g2.ledger(b)), self.assertRaises(ValueError):
                    r.sealed()

    def test_frozen_collector(self):
        c = r.collector()
        self.assertIs(c.wait_ready,r.wait_ready)
        self.assertIs(c.prior,r.prior)
        self.assertNotEqual(c.SESSION,r.g3.SESSION)
        self.assertNotEqual(c.SESSION,r.g3.old.SESSION)
        self.assertIsNot(c.wait_ready,r.g3.wait_ready)
        self.assertEqual(c.guarded_entry.__code__.co_code,r.g3.guarded_entry.__code__.co_code)
        with TemporaryDirectory() as d, patch.object(c,"SESSION",Path(d)), patch.object(
                c.old.gemma,"git",side_effect=[b"head",b""]):
            with self.assertRaises(FileExistsError):
                c.run("head")

    def test_preflight_once_and_fatal_later_entry(self):
        c = r.collector()
        clock = Clock()
        rows = []
        log = r.Journal(lambda _,row:rows.append(row), Path("mock"), clock)
        rep = Mock()
        rep.pre.acquire = rep.acquire
        rep.acquire.ORDER_SEED = 39181
        rep.pre.CONTEXT,rep.pre.OUTPUT = 1024,128
        # Anchor, control readiness and strict entry, block readiness,
        # then G3's 60/59 during the strict preflight itself.
        rep.acquire.memory.side_effect = [(5,60)]*14+[(5,59)]
        sizes = {"fixture":1}
        launches = []
        with patch.object(c,"wait_ready",side_effect=lambda *args:r.wait_ready(*args,clock)), \
                patch.object(c.old,"placement"), patch.object(c.old,"gemma_guard"), \
                patch.object(c.old,"audit_rows",return_value={}), patch.object(c.old,"read") as read, \
                patch("builtins.print"):
            def launch(block, head, n, work, provenance, swap_anchor):
                launches.append((block.name,clock.now))
                read.side_effect = lambda _:dict(source=head,provenance=provenance,cases=sizes)
                for _ in range(4):
                    rep.acquire.memory()
            rep.pre.run_once.side_effect = launch
            with self.assertRaisesRegex(RuntimeError,"entry below 60"):
                c.acquire(rep,"head",sizes,log)
        self.assertEqual(launches,[("control",60*r.SECOND),("0",120*r.SECOND)])
        self.assertEqual(rows[-1]["event"],"launch_stop")
        self.assertEqual(rows[-1]["charged_total_ns"],120*r.SECOND)
