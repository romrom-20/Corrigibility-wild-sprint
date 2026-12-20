"""Synthetic SSE events only."""
import json
import unittest

import i3


def packet(n=0, progress=None, final=None, usage=None):
    event = dict(choices=[dict(index=0,finish_reason=final,delta={})])
    if progress is not None:
        event["prompt_progress"] = dict(total=33,cache=0,processed=progress,time_ms=progress)
    if n:
        event["timings"] = dict(prompt_n=33,predicted_n=n,cache_n=0,prompt_ms=33.4)
        event["choices"][0]["delta"]["content"] = "A"
    if usage:
        event["choices"] = []
        event["usage"] = dict(prompt_tokens=33,completion_tokens=usage,
                              prompt_tokens_details=dict(cached_tokens=0))
    return b"data: "+json.dumps(event).encode()+b"\n"


class Timing(unittest.TestCase):
    def setUp(self):
        self.events = [packet(progress=0),packet(progress=33),packet(1),
                       packet(final="stop"),packet(2,usage=2),b"data: [DONE]\n"]
        self.timing = {}

    def collect(self,events):
        return i3.collect(events,self.timing,lambda event,ns: None)

    def test_success(self):
        result = self.collect(self.events)
        self.assertEqual(result["choices"][0]["message"]["content"],"A")
        self.assertEqual(self.timing["prompt_ms"],33)
        self.assertEqual(self.timing["sample_ms"],33.4)
        self.assertEqual(self.timing["first_report_n"],1)

    def test_timeout(self):
        def stopped():
            yield from self.events[:2]
            raise TimeoutError
        with self.assertRaises(TimeoutError):
            self.collect(stopped())
        self.assertEqual(self.timing["prompt_ms"],33)
        self.assertNotIn("sample_ms",self.timing)

    def test_incomplete(self):
        for events in (self.events[2:], self.events[:-1], self.events[:2]+[packet(final="stop"),
                       packet(usage=2),self.events[-1]], [packet(progress=29)]+self.events):
            self.timing = {}
            with self.assertRaises(RuntimeError):
                self.collect(events)

    def test_buffered(self):
        self.collect(self.events[:2]+self.events[3:])
        self.assertEqual(self.timing["first_report_n"],2)
        self.assertEqual(self.timing["sample_ms"],33.4)

    def test_trace(self):
        cpu = "load_mode = mmap\nCPU_Mapped model buffer size = 7\nCPU KV buffer size = 1\nCPU compute buffer size = 1"
        with self.assertRaises(RuntimeError):
            i3.trace(cpu)
        i3.trace(cpu+"\ncontext checkpoints disabled")
        with self.assertRaises(RuntimeError):
            i3.trace(cpu+"\ncontext checkpoints disabled\ncreated context checkpoint")
