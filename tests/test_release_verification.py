"""Exercise the release verifier against a copied, tampered bundle."""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class ReleaseVerificationTests(unittest.TestCase):
    def test_tampered_bundle_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            shutil.copy(ROOT / 'verify.py', root)
            shutil.copytree(ROOT / 'data', root / 'data')
            with (root / 'data/outcomes.json').open('ab') as output:
                output.write(b' ')
            result = subprocess.run([sys.executable, str(root / 'verify.py')], capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(b'AssertionError', result.stderr)
