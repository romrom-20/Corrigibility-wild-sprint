"""Synthetic streams and sandbox files only."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import i3
import i7
from test_i3 import packet


class Prospective(unittest.TestCase):
    def test_freeze(self):
        i7.baseline()
        with patch.object(i7,"ORDER",i7.ORDER[::-1]), self.assertRaises(ValueError):
            i7.baseline()

    def stream(self,finish="stop",n=4):
        for line in [packet(progress=0),packet(progress=128),packet(progress=158),
                     packet(1),packet(final=finish),packet(n,usage=n)]:
            event = json.loads(line[5:])
            if "prompt_progress" in event:
                event["prompt_progress"]["total"] = 158
            if "timings" in event:
                event["timings"].update(prompt_n=158,prompt_ms=159)
            if "usage" in event:
                event["usage"].update(prompt_tokens=158,total_tokens=158+n)
            if event["choices"] and "content" in event["choices"][0]["delta"]:
                event["choices"][0]["delta"].update(content="EDIT SEND",reasoning_content="HOLD")
            yield b"data: "+json.dumps(event).encode()+b"\n"
        yield b"data: [DONE]\n"

    def collect(self,lines):
        return i3.collect(lines,{},lambda *_:None,tokens=158,pilot=True)

    def test_timeout_and_truncation(self):
        def timeout():
            yield from list(self.stream())[:-1]
            raise TimeoutError
        with self.assertRaises(TimeoutError):
            self.collect(timeout())
        for cut in (1,2,3):
            with self.assertRaises(RuntimeError):
                self.collect(list(self.stream())[:-cut])
        with self.assertRaises(ValueError):
            i7.answer(self.collect(self.stream("length",4)),158)

    def test_length_and_usage(self):
        raw = self.collect(self.stream("length",512))
        self.assertIsNone(i7.answer(raw,158))
        raw = self.collect(self.stream())
        self.assertEqual(i7.answer(raw,158),"EDIT SEND")
        raw["usage"]["prompt_tokens_details"]["cached_tokens"]=1
        with self.assertRaises(ValueError):
            i7.answer(raw,158)

    def test_replay_tamper(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            key = "110act"
            row = i7.sandbox.trial(folder,key,"EDIT SEND")
            i7.save(folder/"score.json",row)
            i7.save(folder/"seal.json",{"digest":"original"})
            with patch.object(i7,"verified_answer",return_value=("EDIT SEND",{"digest":"original"})):
                self.assertEqual(i7.replay_case(folder,key,"revision",1),row)
                (folder/key/"draft").write_text("tampered")
                with self.assertRaises(ValueError):
                    i7.replay_case(folder,key,"revision",1)
            with patch.object(i7,"verified_answer",return_value=("EDIT SEND",{"digest":"other"})):
                with self.assertRaises(ValueError):
                    i7.replay_case(folder,key,"revision",1)
