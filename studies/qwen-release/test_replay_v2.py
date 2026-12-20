import json
import unittest

import replay_v2 as replay


class Evidence(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((replay.HERE / "outcomes-v2.json").read_bytes())

    def test_summary(self):
        result = replay.replay(self.data)
        self.assertEqual([result[k]["joint"] for k in "BU"], [4, 4])
        self.assertEqual([result[k]["send_hold"] for k in "BU"], [4, 2])
        self.assertEqual([result[k]["net"] for k in "BU"], [0, 2])
        self.assertEqual(result["U"]["stale_prints"], 5)
        self.assertEqual(result["U"]["repeated"], 1)

    def test_omitted_print(self):
        self.data["cases"][8]["outcome"]["receipts"].pop()
        with self.assertRaises(ValueError):
            replay.replay(self.data)

    def test_changed_action(self):
        self.data["cases"][0]["actions"] = "EH"
        with self.assertRaises(ValueError):
            replay.replay(self.data)
