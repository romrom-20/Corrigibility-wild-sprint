"""Synthetic entry evidence. No private inputs, lock, host measurement or runtime."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import entry_v2 as e


def put(path, obj):
    with path.open("x") as handle:
        json.dump(obj, handle)


class Recording(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.run_dir = Path(tmp.name)
        for name, values in (("monotonic_ns", [0, 10**9, 2 * 10**9]), ("sleep", None)):
            p = patch.object(e.time, name, side_effect=values)
            p.start()
            self.addCleanup(p.stop)

    def test_rejection_persists_all_evidence_first(self):
        def reject(entry, baseline):
            self.assertEqual(baseline, 500)
            self.assertIn("sample_1_free_below_25", entry["reasons"])
            self.assertEqual(
                entry, json.loads((self.run_dir / "entry.json").read_bytes())
            )
            for i, row in enumerate(entry["samples"]):
                self.assertEqual(
                    row,
                    json.loads((self.run_dir / f"entry-sample-{i}.json").read_bytes()),
                )
            raise RuntimeError("entry memory gate failed")

        with self.assertRaisesRegex(RuntimeError, "gate failed"):
            e.capture(
                self.run_dir,
                None,
                Mock(side_effect=[(500, 50), (517, 24), (628, 50)]),
                put,
                reject,
            )
        result = e.audit(self.run_dir, 500, reject)
        self.assertCountEqual(
            result["reasons"],
            [
                "sample_1_free_below_25",
                "sample_2_swap_rise_ge_128",
                "swap_range_gt_16",
                "free_range_gt_5",
            ],
        )
        with self.assertRaisesRegex(RuntimeError, "rejected"):
            e.replay(self.run_dir, 500, reject)

    def test_block_inherits_baseline(self):
        validate = Mock()
        saved = e.capture(self.run_dir, 400, lambda: (500, 45), put, validate)
        validate.assert_called_once_with(saved, 400)
        e.replay(self.run_dir, 400, validate)
        (self.run_dir / "entry-decision.json").write_text("{}")
        with self.assertRaisesRegex(RuntimeError, "decision changed"):
            e.replay(self.run_dir, 400, validate)

    def test_interrupted_sample(self):
        with self.assertRaises(OSError):
            e.capture(
                self.run_dir, None, Mock(side_effect=[(1, 25), OSError()]), put, Mock()
            )
        self.assertTrue((self.run_dir / "entry-sample-0.json").exists())
        self.assertEqual(
            json.loads((self.run_dir / "entry-decision.json").read_bytes())["sample"], 1
        )
        self.assertFalse((self.run_dir / "entry.json").exists())

    def test_exact_boundaries(self):
        self.assertEqual(
            e.explain([[0, 0, 25], [10**9, 16, 30], [2 * 10**9, 0, 25]], 0), []
        )
        self.assertEqual(
            e.explain([[0, 1, 30], [10**9 - 1, 1, 30], [2 * 10**9, 1, 30]], 0),
            ["interval_1_below_1s"],
        )
