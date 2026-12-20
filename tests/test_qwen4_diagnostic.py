"""Exercise the public diagnostic without the private inputs or the runtime."""
import subprocess
import sys
import unittest
from pathlib import Path


class Diagnostic(unittest.TestCase):
    def test_public_design(self):
        subprocess.run(
            [sys.executable, "-B", "-m", "unittest", "test_design", "test_entry_v2"],
            cwd=Path(__file__).resolve().parents[1] / "studies/booking-qwen4/diagnostic",
            check=True,
        )
