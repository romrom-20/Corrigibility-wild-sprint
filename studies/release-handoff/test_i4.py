import json
import unittest
from unittest.mock import Mock

import i3
import i4
from test_i3 import packet


class Diagnostic(unittest.TestCase):
    def stream(self, count):
        return [packet(progress=0),packet(progress=33),packet(1),packet(4),
                packet(final="length"),packet(count,usage=count),b"data: [DONE]\n"]

    def test_cap_and_buffering(self):
        seen = []
        raw = i3.collect(self.stream(8),{},lambda e,t:seen.append(t),diagnostic=True)
        i4.Probe().validate(dict(raw=raw))
        self.assertEqual(len(seen),6)
        self.assertEqual(sorted(seen),seen)
        for cap in (7,9):
            with self.assertRaises(RuntimeError):
                raw = i3.collect(self.stream(cap),{},lambda *_:None,diagnostic=True)
                i4.Probe().validate(dict(raw=raw))
        with self.assertRaises(RuntimeError):
            i3.collect(self.stream(8),{},lambda *_:None)

    def test_incomplete(self):
        for lines in (self.stream(8)[:-1],self.stream(8)[2:]):
            with self.assertRaises(RuntimeError):
                i3.collect(lines,{},lambda *_:None,diagnostic=True)

    def test_synchronized_read(self):
        probe = i4.Probe()
        probe.reader = Mock()
        probe.reader.snapshot.return_value = {"ns":102,"cpu_ns":40}
        probe.out = Mock()
        probe.capture("event",100)
        self.assertEqual(json.loads(probe.out.write.call_args.args[0]),
                         dict(phase="event",arrival=100,ns=102,cpu_ns=40))
        probe.failure = True
        with self.assertRaises(RuntimeError):
            probe.capture("poll")

    def test_resource_replay_rejects_tampering(self):
        import audit_i4 as audit
        for key in ("cpu_ns","read_bytes","faults","pageins","elapsed_ns","arrival_ns","count"):
            data = audit.read(audit.HERE/"I4.json")
            data["events"][3][key] += 1
            with self.assertRaises(ValueError):
                audit.verify(data)
