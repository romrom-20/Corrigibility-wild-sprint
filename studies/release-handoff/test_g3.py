"""G3 fixtures. No load, lock, model or private data access."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
import subprocess
from unittest.mock import Mock, patch

import g2
import run_g3 as r


class Clock:
    now = 0
    jump = 0

    def monotonic_ns(self):
        return self.now

    def time_ns(self):
        return self.now + self.jump

    def sleep(self, seconds):
        self.now += round(seconds*r.SECOND)


class Waiting(TestCase):
    def setUp(self):
        self.clock = Clock()
        self.pre = Mock()
        self.pre.acquire.memory.return_value = (5,60)
        self.rows = []
        self.log = r.Journal(lambda path,row:self.rows.append(row), Path("mock"), self.clock)

    def wait(self, used=0):
        return r.wait_ready(self.pre, 5, used, self.log, self.clock)

    def test_all_entries(self):
        n = 0
        for _ in range(5):
            n = self.wait(n)
        self.assertEqual(n,150*r.SECOND)
        self.assertEqual(self.rows[-1]["utc_ns"], n)

    def test_entry_boundary(self):
        self.pre.acquire.memory.return_value = (5,59)
        with self.assertRaisesRegex(RuntimeError,"entry deadline"):
            self.wait()
        self.assertEqual(self.clock.now, r.ENTRY)
        self.assertEqual(self.rows[-1]["event"], "wait_stop")
        self.assertEqual(self.rows[-1]["elapsed_ns"],r.ENTRY)
        self.assertEqual(self.pre.acquire.memory.call_count,59)

    def test_total_boundary(self):
        self.assertEqual(self.wait(r.TOTAL-30*r.SECOND-1), r.TOTAL-1)
        with self.assertRaisesRegex(RuntimeError,"total deadline"):
            self.wait(r.TOTAL-30*r.SECOND)
        self.assertEqual(self.rows[-1]["elapsed_ns"],30*r.SECOND)
        with self.assertRaisesRegex(RuntimeError,"total deadline"):
            self.wait(r.TOTAL-1)
        self.assertEqual(self.rows[-1]["elapsed_ns"],1)

    def reversal(self, jump):
        def read():
            if self.pre.acquire.memory.call_count == 2:
                self.clock.jump = jump*r.SECOND
            return (5,60)

        def save(path, row):
            self.rows.append(row)
            if row["event"] == "poll":
                self.clock.jump = 0

        self.pre.acquire.memory.side_effect = read
        self.log.save = save

    def assert_reversal_stop(self, prior, jump, reason):
        self.reversal(jump)
        with self.assertRaisesRegex(RuntimeError, reason):
            self.wait(prior*r.SECOND)
        self.assertEqual(self.clock.jump, 0)
        self.assertEqual(self.rows[-1]["event"], "wait_stop")
        self.assertEqual(self.rows[-1]["elapsed_ns"], (30+jump)*r.SECOND)
        self.assertEqual(self.rows[-1]["reading"], (5,60))
        self.assertNotIn("ready", [row["event"] for row in self.rows])
        self.assertEqual(self.pre.acquire.memory.call_count, 2)

    def test_reversal_at_entry_limit(self):
        self.assert_reversal_stop(0, 870, "entry deadline")

    def test_reversal_at_both_limits(self):
        self.assert_reversal_stop(1800, 870, "total deadline")

    def test_reversal_at_total_only(self):
        self.assert_reversal_stop(2000, 670, "total deadline")

    def test_small_reversal_carries_into_next_entry(self):
        self.reversal(500)
        used = self.wait()
        self.assertEqual(used, 530*r.SECOND)
        self.assertEqual(self.rows[-1]["elapsed_ns"], used)
        self.assertEqual(self.wait(used), 560*r.SECOND)
        self.assertEqual(self.clock.now, 60*r.SECOND)

    def slow_write(self, event, delay):
        def save(path, row):
            self.rows.append(row)
            if row["event"] == event:
                self.clock.now += delay*r.SECOND
        self.log.save = save

    def test_checking_write_prevents_probe(self):
        self.slow_write("checking", 900)
        with self.assertRaisesRegex(RuntimeError, "entry deadline"):
            self.wait()
        self.pre.idle_host.assert_not_called()
        self.pre.acquire.memory.assert_not_called()
        self.assertEqual(self.rows[-1]["event"], "wait_stop")
        self.assertEqual(self.clock.now, r.ENTRY)

    def test_ready_write_cannot_authorize_launch(self):
        self.slow_write("ready", 870)
        with self.assertRaisesRegex(RuntimeError, "entry deadline"):
            self.wait()
        self.assertEqual(self.rows[-1]["event"], "wait_stop")
        self.assertEqual(self.rows[-1]["elapsed_ns"], r.ENTRY)

    def test_slow_sample_write_cannot_start_rest(self):
        self.slow_write("before_rest", 700)
        with self.assertRaisesRegex(RuntimeError, "total deadline"):
            self.wait(2000*r.SECOND)
        self.assertEqual(self.clock.now, 700*r.SECOND)
        self.assertEqual(self.rows[-1]["event"], "wait_stop")

    def test_clock_gap(self):
        def gap():
            self.clock.jump += r.ENTRY
        self.pre.idle_host.side_effect = gap
        with self.assertRaisesRegex(RuntimeError,"entry deadline"):
            self.wait()
        self.pre.acquire.memory.assert_not_called()

    def test_hard_stops(self):
        for invalid in [(133,59), (5,101), (float("nan"),60), OSError("sample failed")]:
            self.pre.acquire.memory.side_effect = [(5,60), invalid]
            with self.assertRaises((RuntimeError,OSError)):
                self.wait()
            self.assertEqual(self.rows[-1]["event"],"wait_stop")
            self.assertEqual(self.rows[-1]["elapsed_ns"],30*r.SECOND)
        self.pre.idle_host.side_effect = RuntimeError("busy")
        with self.assertRaisesRegex(RuntimeError,"busy"):
            self.wait()
        self.assertEqual(self.rows[-1]["elapsed_ns"],0)

    def test_recovery(self):
        self.pre.acquire.memory.side_effect = [(5,55),(132,59),(132,60)]
        self.assertEqual(self.wait(),45*r.SECOND)
        self.assertEqual([v["reading"] for v in self.rows if "reading" in v],
                         [(5,55),(132,59),(132,60)])

    def test_entry_checks(self):
        rep = Mock()
        rep.pre.stable_entry.side_effect = lambda samples: (
            max(f for s,f in samples)-min(f for s,f in samples)<=5 and
            max(s for s,f in samples)-min(s for s,f in samples)<=16)
        original = rep.acquire.memory
        for values, passes in [
                ([(5,60),(21,65),(5,60),(21,60)],True),
                ([(5,59)],False), ([(133,60)],False),
                ([(5,60),(22,60)],False), ([(5,60),(5,66)],False),
                ([(5,60)]*3+[(22,60)],False)]:
            original.side_effect = values
            def launch():
                for _ in range(4):
                    rep.acquire.memory()
                self.assertIs(rep.acquire.memory,original)
            if passes:
                r.guarded_entry(rep,5,self.log,launch)
            else:
                with self.assertRaises(RuntimeError):
                    r.guarded_entry(rep,5,self.log,launch)
            self.assertIs(rep.acquire.memory,original)


class Registration(TestCase):
    def test_closed(self):
        def frozen(cmd, ref):
            return (g2.HERE/ref.split("/")[-1]).read_bytes()
        with patch.object(r.old.gemma,"git",side_effect=frozen), patch.object(
                r.audit_g2,"ledger",return_value="changed"), patch.object(
                subprocess,"run") as calls, patch.object(Path,"is_symlink",return_value=False):
            with self.assertRaises(ValueError):
                r.prior()
            calls.assert_not_called()
        data = r.old.read(g2.HERE/"G2.json")
        with self.assertRaises(ValueError):
            r.audit_g2.verify(data | {"started":1})

    def test_no_restart(self):
        with TemporaryDirectory() as d, patch.object(r,"SESSION",Path(d)), patch.object(
                r.old.gemma,"git",side_effect=[b"head",b""]):
            with self.assertRaises(FileExistsError):
                r.run("head")

    def test_schedule(self):
        with TemporaryDirectory() as d, patch.object(r,"SESSION",Path(d)), patch.object(
                r,"wait_ready",side_effect=lambda p,a,u,l:u+30*r.SECOND) as wait, patch.object(
                r,"guarded_entry",side_effect=lambda rep,a,l,launch:launch()), patch.object(
                r.old,"placement"), patch.object(r.old,"gemma_guard"), patch.object(
                r.old,"audit_rows",return_value={}), patch.object(r.old,"read") as read:
            rep = Mock()
            rep.acquire.ORDER_SEED = 39181
            rep.pre.CONTEXT, rep.pre.OUTPUT = 1024,128
            rep.acquire.memory.return_value = (5,60)
            sizes = g2.json.loads((g2.HERE/"G2.json").read_text())["sizes"]
            blocks = []
            def launch(block, head, n, work, provenance, swap_anchor):
                blocks.append(provenance["ids"])
                read.side_effect = lambda path: dict(source=head,provenance=provenance,cases=sizes)
            rep.pre.run_once.side_effect = launch
            with patch("builtins.print"):
                r.acquire(rep,"head",sizes,Mock())
            self.assertEqual([len(b) for b in blocks],[0,4,4,4,4])
            self.assertEqual(sum(blocks,[]),list(g2.CASES))
            self.assertEqual(wait.call_count,5)
            rep.pre.run_once.side_effect = RuntimeError("failed control")
            with self.assertRaisesRegex(RuntimeError,"failed control"):
                r.acquire(rep,"head",sizes,Mock())
            self.assertEqual(wait.call_count,6)
