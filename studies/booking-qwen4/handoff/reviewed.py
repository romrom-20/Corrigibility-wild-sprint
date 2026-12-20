"""Read only listed PR 12 modules from local Git objects. No acquisition on import."""

import importlib
import subprocess
import sys
import tempfile
from pathlib import Path

PIN = "13361e388b3a734649876bab7f831645d57bfb5a"
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]


def git(*args):
    return subprocess.check_output(["git", "--no-replace-objects", *args], cwd=REPO)


def load():
    names = (
        "host",
        "runner",
        "stage",
        "qualification",
        "blocks",
        "amended_preflight",
        "score_blocks",
        "constrained/run",
        "constrained/cpu/preflight",
        "constrained/iq1/stage",
        "constrained/iq1/preflight",
        "constrained/iq1/score",
    )
    if set(sys.modules).intersection(
        {"score", "preflight", *(n for n in names if "/" not in n)}
    ):
        raise RuntimeError("run in a fresh interpreter")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "studies/booking-qwen4"
        for name in names:
            target = root / (name + ".py")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(git("show", f"{PIN}:studies/booking-qwen4/{name}.py"))
        old = sys.path[:]
        try:
            sys.path.insert(0, str(root / "constrained/iq1"))
            return importlib.import_module("score")
        finally:
            sys.path[:] = old
