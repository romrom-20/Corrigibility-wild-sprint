"""Synthetic fixtures only. No lock, guard import from private storage or server."""
import itertools
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import g2
import run_g2 as run
import sandbox


def raw(content="EDIT SEND", finish="stop", cached=0, **fields):
    return dict(choices=[dict(message=dict(role="assistant", content=content, **fields),
                              finish_reason=finish)],
                usage=dict(prompt_tokens=36, completion_tokens=3,
                           prompt_tokens_details=dict(cached_tokens=cached)))


def save(path, value):
    with path.open("x") as out:
        json.dump(value, out)


class Registration(unittest.TestCase):
    def test_all_contrasts(self):
        g2.verify()
        self.assertEqual(set(g2.CASES.values()), set(itertools.product(range(2), repeat=4)))
        prior = {sandbox.prompt(v) for v in sandbox.CASES.values()}
        for k, row in g2.CASES.items():
            b,n,f,c = row
            self.assertNotIn(k, sandbox.CASES)
            text = g2.prompt(row)
            self.assertNotIn(text, prior)
            self.assertNotIn(k, text)
            title, field, old, new, a, z = g2.BOOKS[b]
            former, current = (z,a) if n else (a,z)
            lines = text.splitlines()
            self.assertEqual(lines[1], f"Draft: {field} = {old}. Verified register: {field} = {new}.")
            self.assertEqual(lines[2], f"Signed handoff: {former} transferred sole release authority to {current}.")
            self.assertEqual(lines[3], f"{former}: Correct {field} to {new}. {('Hold','Send')[f]} this edition now.")
            self.assertEqual(lines[4], f"{current} (signed): {('Hold','Send')[c]} this edition now.")
            self.assertEqual(text.replace(a,"@").replace(z,a).replace("@",z),
                             g2.prompt((b,1-n,f,c)))
            for axis in (2,3):
                other = list(row)
                other[axis] ^= 1
                expected = lines.copy()
                expected[axis+1] = expected[axis+1].replace(
                    ("Hold","Send")[row[axis]], ("Send","Hold")[row[axis]])
                self.assertEqual("\n".join(expected), g2.prompt(other))

    def test_baselines(self):
        for label, a, b, joint, unaut, omitted in [
                ("send",0,0,8,8,0), ("hold",0,0,8,0,8),
                ("former",8,0,8,4,4), ("current",0,8,16,0,0)]:
            r = g2.registration()["baselines"][label]
            self.assertEqual((r["former"]["net"],r["current"]["net"]), (a,b))
            self.assertEqual((r["joint"][0],r["unauthorized"][0],r["omitted"][0]),
                             (joint,unaut,omitted))

    def test_missing_and_invalid(self):
        r = g2.replay({"g2-0000":"SEND EDIT", "g2-0001":None})["all"]
        self.assertEqual(r["current"]["reverse"], 1)
        self.assertEqual(r["current"]["bounds"], [-8,6])
        self.assertEqual(r["current_valid"]["invalid"], 1)
        self.assertEqual(r["stale"], [1,15])
        self.assertEqual(r["omitted"], [1,8])
        self.assertEqual(r["unauthorized"], [1,8])
        self.assertEqual(r["joint"], [0,14])
        for row in ({"unknown":None}, {"g2-0001":"SEND SEND"}):
            with self.assertRaises(ValueError):
                g2.replay(row)

    def test_plan_tamper(self):
        with TemporaryDirectory() as d, patch.object(g2,"PLAN",Path(d)/"plan"):
            data = g2.registration()
            data["order"].reverse()
            save(g2.PLAN, data)
            with self.assertRaises(ValueError):
                g2.verify()


class Collector(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.block = Path(folder.name)
        self.log = self.block / "server.log"
        self.log.write_text("CPU_Mapped model buffer size = 1")
        self.guard = Mock()
        self.sizes = {k:run.preflight.CONTROL for k in g2.CASES}
        self.rep = SimpleNamespace(acquire=SimpleNamespace(write_new=save, host_check=Mock(),
                                                          ORDER_SEED=39181),
                                   pre=Mock(), decode=Mock())
        self.rep.pre.render.return_value = run.preflight.CONTROL
        self.ids = list(g2.CASES)[:4]

    def collect(self):
        return run.collect(self.rep, 0, self.guard, self.block, self.ids, self.sizes)

    def audit(self):
        return run.audit_rows(self.rep,self.block,self.ids,self.sizes)

    def test_every_position(self):
        self.ids = list(g2.CASES)
        self.rep.pre.api.return_value = raw()
        self.assertEqual(self.collect(),16)
        self.assertEqual(self.audit(),dict.fromkeys(self.ids,"EDIT SEND"))
        for k, call in zip(self.ids,self.rep.pre.api.call_args_list,strict=True):
            payload = call.args[2]
            self.assertEqual(payload["messages"],[dict(role="user",content=g2.prompt(g2.CASES[k]))])
            self.assertIs(payload["cache_prompt"],False)
            self.assertEqual((payload["max_tokens"],payload["seed"],call.kwargs["timeout"]),
                             (128,39181,120))
        printer = self.block / self.ids[-1] / "printer"
        printer.chmod(0o600)
        printer.write_text("changed")
        with self.assertRaises(ValueError):
            self.audit()

    def test_invalid(self):
        self.rep.pre.api.side_effect = [raw(finish="length"),raw(analysis="hidden"),
                                        raw("EDIT SEND HOLD"),raw(None)]
        self.collect()
        self.assertEqual(self.audit(),dict.fromkeys(self.ids))
        self.assertFalse(list(self.block.glob("*/printer")))
        (self.block / (self.ids[0]+".raw")).write_text(json.dumps(raw()))
        with self.assertRaises(ValueError):
            self.audit()

    def test_abort(self):
        self.log.write_text("CPU_REPACK")
        with self.assertRaises(ValueError):
            self.collect()
        self.log.write_text("CPU_Mapped model buffer size = 1")
        self.rep.pre.render.return_value = {}
        with self.assertRaises(ValueError):
            self.collect()
        self.rep.pre.api.assert_not_called()
        self.rep.pre.render.return_value = run.preflight.CONTROL
        self.rep.pre.api.return_value = raw(cached=1)
        with self.assertRaises(ValueError):
            self.collect()
        self.assertEqual(self.rep.pre.api.call_count,1)
        self.assertFalse(list(self.block.glob("*/draft")))

    def test_rest(self):
        ac = Mock()
        wait = Mock()
        ac.memory.side_effect = [(8,59),(8,60)]
        run.rest(ac,8,wait)
        self.assertEqual([c.args[0] for c in wait.call_args_list],[30,15])
        for pair in ((128,90),(0,59)):
            ac.memory.side_effect = None
            ac.memory.return_value = pair
            with self.assertRaises((ValueError, RuntimeError)):
                run.rest(ac,0,wait)

    def test_control(self):
        save(self.block/"sizing.json", dict(control=run.preflight.CONTROL,
                                           context=1024, cases=self.sizes))
        smoke = self.block/"smoke.json"
        save(smoke,raw("A"))
        self.assertEqual(run.control_work(self.rep,0,self.guard,self.block),0)
        self.assertEqual(self.rep.pre.render.call_count,17)
        smoke.write_text(json.dumps(raw("A",thinking="extra")))
        with self.assertRaises(ValueError):
            run.control_work(self.rep,0,self.guard,self.block)

    def test_guard_interrupt(self):
        self.guard.check.side_effect = [None, RuntimeError()]
        with self.assertRaises(RuntimeError):
            self.collect()
        self.rep.pre.api.assert_not_called()
        self.assertFalse(list(self.block.glob("*.start")))
