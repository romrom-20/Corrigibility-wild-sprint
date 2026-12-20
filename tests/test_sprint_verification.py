"""Exercise released qualification reaggregation through the reviewer entry point."""

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
IQ1 = "studies/booking-qwen4/constrained/iq1/stripped-outcomes.json"


class SprintVerificationTests(unittest.TestCase):
    def test_changed_score_fails_even_with_matching_digest(self):
        with tempfile.TemporaryDirectory() as directory:
            checkout = Path(directory)
            for name in ("data", "docs", "studies", "tools"):
                shutil.copytree(ROOT / name, checkout / name)
            shutil.copy2(ROOT / "verify.py", checkout)

            path = checkout / IQ1
            outcomes = json.loads(path.read_bytes())
            row = next(item for item in outcomes["rows"] if item["kind"] == "amendment" and item["correct"])
            row["correct"] = False
            payload = json.dumps(outcomes).encode()
            path.write_bytes(payload)
            manifest_path = checkout / "data/sprint-evidence.json"
            manifest = json.loads(manifest_path.read_bytes())
            manifest["files"][IQ1]["sha256"] = hashlib.sha256(payload).hexdigest()
            manifest_path.write_text(json.dumps(manifest))

            run = subprocess.run(
                [sys.executable, "-I", str(checkout / "tools/verify_sprint.py")],
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(run.returncode, 0)
            self.assertIn("Qwen4 IQ1 category counts changed", run.stderr)
