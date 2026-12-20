# Release verification in CI

From a fresh checkout with Python 3.12, run:

```sh
python -I tools/verify_sprint.py
python -m unittest discover -s tests -p 'test*.py' -v
python tools/check_links.py
```

The workflow runs these commands on pushes and pull requests to main without model calls or third-party Python packages. The verifier checks the packaged evidence digests, runs the legacy map and library verifier, and recomputes the selected sprint results. The tests cover bundle tampering and a changed result with a matching digest. The link check covers relative Markdown paths in root, docs, studies, and .github Markdown files. The workflow also runs the [file trial tests and offline replays](reproduction.md#file-studies), including the three stopped Gemma follow-ups. The [Qwen4 booking checks](reproduction.md#qwen4-booking-diagnostics) exercise both diagnostics and replay the recorded outcomes. For the limits of each check, see the [verification guide](reproduction.md).
