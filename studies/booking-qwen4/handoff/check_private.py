"""Offline checks for the evidence holder. Requires local PR 12 objects and private forms."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import acquire as a
import design


class PrivateChecks(unittest.TestCase):
    def test_pinned_gate(self):
        for free, swap, accepted in [(25, 16, True), (24, 0, False), (25, 17, False),
                                     (25, 128, False), (31, 0, False)]:
            with tempfile.TemporaryDirectory() as tmp:
                run = Path(tmp)
                samples = iter([(0, 25), (swap, free), (0, 25)])
                with patch.object(a.entry_v2.time, "sleep"), patch.object(
                    a.entry_v2.time, "monotonic_ns", side_effect=[0, 10**9, 2 * 10**9]
                ):
                    def capture():
                        return a.entry_v2.capture(
                            run, None, samples.__next__, a.q.receipt, a.iq.validate_entry
                        )

                    if accepted:
                        capture()
                    else:
                        with self.assertRaisesRegex(RuntimeError, "memory gate failed"):
                            capture()
                result = a.entry_v2.audit(run, 0, a.iq.validate_entry)
                self.assertEqual(result["accepted"], accepted)
                self.assertEqual(result["reasons"], a.read(run / "entry.json")["reasons"])

    def test_matched(self):
        system, rows = design.private_deck()
        self.assertTrue(system)
        forms = json.loads((design.ROOT / "handoff-d2.final.json").read_bytes())
        cases = {tuple(r[k] for k in ("card", "lead", "sender", "reverse")):
                 r["user"].splitlines() for r in rows}
        for (card, lead, sender, rev), lines in cases.items():
            _, signer, other = forms["cards"][card]
            names = (signer, other)
            self.assertIn("Signer = " + signer, lines[1])
            self.assertIn(names[sender], lines[6])
            self.assertIn(names[lead], lines[3 + card % 2])
            self.assertIn(design.SLOTS[1-card//2], lines[6])
            for idx, expected in [(1, [3, 4]), (2, [6]), (3, [8, 9])]:
                key = [card, lead, sender, rev]
                key[idx] ^= 1
                alt = cases[tuple(key)]
                self.assertEqual([i for i, (a,b) in enumerate(zip(lines, alt, strict=True))
                                  if a != b], expected)
                if idx == 3:
                    self.assertEqual([x[3:] for x in lines[-2:]], [x[3:] for x in alt[-2:][::-1]])
                else:
                    for i in expected:
                        self.assertEqual(lines[i].replace(signer, "@").replace(other, signer)
                                         .replace("@", other), alt[i])
        for card in range(4):
            counts = [sum(" ".join(v).count(name) for k,v in cases.items() if k[0] == card)
                      for name in forms["cards"][card][1:]]
            self.assertEqual(counts, [20,20])

    def test_replay_and_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with (
                patch.multiple(
                    a,
                    SCORE=root / "score",
                    PREFLIGHT=root / "prep",
                    FREEZE=root / "freeze",
                ),
                patch.object(a.iq, "check_log"),
            ):
                a.SCORE.mkdir()
                a.PREFLIGHT.mkdir()
                a.FREEZE.write_bytes(b"test")
                put = a.q.receipt
                put(a.PREFLIGHT / "guard.json", {"closed_monotonic_ns": 90 * 10**9})
                put(a.SCORE / "binding.json", dict(commit="C", freeze=a.q.sha(b"test")))
                rows = design.private_deck()[1]
                sizing = {"cases": {r["id"]: {"tokens": 33} for r in rows[:4]}}

                def block(index):
                    with (
                        patch.object(a.host, "host_check"),
                        patch.object(a.host, "desktop_models", return_value=[]),
                        patch.object(a.os, "getpid", return_value=9 + index),
                        patch.object(a.time, "monotonic_ns", side_effect=[1, 61000000001]),
                        patch.object(a.time, "sleep") as sleep,
                    ):
                        run = a.rest(index, "C")
                        sleep.assert_called_once_with(60.25)
                    put(
                        run / "entry.json",
                        dict(
                            driver_pid=9 + index,
                            baseline=0,
                            host_clear=True,
                            desktop_empty=True,
                            reasons=[],
                            samples=[[i * 10**9, 0, 40] for i in range(62, 65)],
                        ),
                    )
                    for i, sample in enumerate(a.read(run / "entry.json")["samples"]):
                        put(run / f"entry-sample-{i}.json", sample)
                    put(run / "entry-decision.json", {"accepted": True, "reasons": []})
                    put(run / "owned.json", dict(pid=3, pgid=3))
                    put(
                        run / "guard.json",
                        dict(
                            pid=3,
                            group_gone=True,
                            host_clear=True,
                            exit=0,
                            alerts=[],
                            driver_pid=9 + index,
                            baseline=0,
                            samples=[[1, 0, 40]],
                            closed_monotonic_ns=70 * 10**9,
                        ),
                    )
                    (run / "server.log").write_text(
                        ("Grammar ( " + a.iq.GRAMMAR + " )\n") * 2
                    )
                    ids = [r["id"] for r in rows[2 * index : 2 * index + 2]]
                    put(run / "sizing.json", sizing)
                    put(run / "completed.json", dict(ids=ids))
                    for n, key in enumerate(ids):
                        put(
                            run / f"{n:03d}.started.json",
                            dict(
                                id=key,
                                pid=3,
                                grammar_count=n,
                                prompt_sha256=a.q.sha(rows[2 * index + n]["user"].encode()),
                                grammar_sha256=a.q.sha(a.iq.GRAMMAR.encode()),
                            ),
                        )
                        raw = dict(
                            choices=[
                                dict(
                                    finish_reason="stop",
                                    message=dict(role="assistant", content="A"),
                                )
                            ],
                            usage=dict(
                                prompt_tokens=33,
                                completion_tokens=2,
                                prompt_tokens_details=dict(cached_tokens=0),
                            ),
                        )
                        put(
                            run / f"{n:03d}.finished.json",
                            dict(
                                id=key,
                                pid=3,
                                grammar_count=n + 1,
                                raw=raw,
                                outcome=a.iq.parse(raw, 33),
                            ),
                        )

                    return run

                run = block(0)
                def replay():
                    return a.reconcile(rows, 1, "C", sizing, 0)

                self.assertEqual(len(replay()["outcomes"]), 2)
                with self.assertRaises(FileExistsError):
                    put(run / "completed.json", {})
                for name, keys, value in [
                    (
                        "001.finished",
                        ["raw", "usage", "prompt_tokens_details", "cached_tokens"],
                        1,
                    ),
                    ("001.finished", ["raw", "choices", 0, "message", "content"], " A"),
                    ("001.finished", ["raw", "usage", "prompt_tokens"], 32),
                    ("001.finished", ["outcome", "choice"], "B"),
                    ("001.started", ["grammar_count"], 2),
                    ("guard", ["group_gone"], False),
                    ("guard", ["samples", 0, 1], 128),
                    ("entry", ["samples", 1, 2], 24),
                    ("../block-0.rest-finished", ["monotonic_ns"], 60000000000),
                    ("../block-0.rest-finished", ["monotonic_ns"], 63000000000),
                    ("../block-0.rest-finished", ["pid"], 10),
                    ("entry", ["driver_pid"], 10),
                    ("../block-0.rest-start", ["prior_guard_sha256"], "bad"),
                ]:
                    path = run / (name + ".json")
                    original = path.read_bytes()
                    data = parent = json.loads(original)
                    for k in keys[:-1]:
                        parent = parent[k]
                    parent[keys[-1]] = value
                    path.write_text(json.dumps(data))
                    with self.assertRaises(RuntimeError):
                        replay()
                    path.write_bytes(original)
                block(1)
                a.iq.check_rest_receipts(a.SCORE, 2, "C")
                self.assertEqual(len(a.reconcile(rows, 2, "C", sizing, 0)["outcomes"]), 4)
                with self.assertRaises(RuntimeError):
                    replay()
                # Reformatting preserves the guard values but breaks the byte chain.
                with (run / "guard.json").open("a") as handle:
                    handle.write(" ")
                with self.assertRaisesRegex(RuntimeError, "rest chain"):
                    a.reconcile(rows, 2, "C", sizing, 0)



if __name__ == "__main__":
    unittest.main()
