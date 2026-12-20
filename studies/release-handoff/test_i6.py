import unittest
from copy import deepcopy
import i3
import i6
from test_i3 import packet


class Control(unittest.TestCase):
    def test_full(self):
        lines = [packet(progress=0),packet(progress=33),packet(1),
                 packet(final="stop"),packet(512,usage=512),b"data: [DONE]\n"]
        raw = i3.collect(lines,{},lambda *_: None)
        raw["usage"]["total_tokens"] = 545
        record = dict(raw=raw,budget=512,finish_reason="stop",outcome=dict(valid=True,decision="A"))
        probe = i6.Full()
        probe.validate(record)
        for path,value in [(("choices",0,"message","content"),""),
                           (("choices",0,"message","content"),"B"),
                           (("usage","prompt_tokens"),34),
                           (("choices",0,"message","content"),"A "),
                           (("choices",0,"finish_reason"),"length"),
                           (("usage","prompt_tokens_details","cached_tokens"),1),
                           (("usage","completion_tokens"),513)]:
            bad = deepcopy(record)
            target = bad["raw"]
            for key in path[:-1]:
                target = target[key]
            target[path[-1]] = value
            with self.assertRaises(RuntimeError):
                probe.validate(bad)
        with self.assertRaises(RuntimeError):
            i3.collect(lines[:-1],{},lambda *_: None)
