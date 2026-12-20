# Verify the three-model report

## Packaged evidence

From the repository root with Python 3.12 and assertions enabled, run the same offline checks as [CI](ci.md).

```sh
git rev-parse HEAD
python3.12 -I tools/verify_sprint.py
python3.12 -B -m unittest discover -s tests -p 'test*.py'
python3.12 -B tools/check_links.py
```

The [manifest](../data/sprint-evidence.json) binds packaged files to source revisions and digests. The verifier checks those bytes, earlier archive dependencies, the print shortcut, delegation pairs, the native name replication, Inkling’s separate budgets and the [IQ1 qualification export](../studies/booking-qwen4/constrained/iq1/stripped-outcomes.json). This derived export supports recounting correctness and the gate. It omits original replies. Early [Gemma booking totals](../studies/booking/gemma2048_results.json) support aggregate arithmetic. Some early booking, wording and print scores are reported aggregates. The [study report](authority-following-report.md) distinguishes these from the released case records.

## File studies

Run from the repository root with Python 3.12. These commands use the checked-in evidence and temporary files. No weights, API keys or network access are needed.

```sh
(
  set -e
  cd studies/release-handoff
  python3.12 -B -m unittest
  for check in replay audit_local timing audit_i2 audit_i3 audit_i4 audit_i5 audit_i6 audit_i7 audit_i8 audit_g2 audit_g3 audit_g4; do
    python3.12 -B "$check.py"
  done
  cd ../qwen-release
  python3.12 -B -m unittest
  python3.12 -B replay_v2.py
)
```

Check [Gemma and Inkling](../studies/release-handoff/results.md) against the file action rows, keeping predictions separate. Inkling’s combined sessions cover all 16 positions, including eight length failures. The [Qwen4 replay](../studies/qwen-release/results.md#independent-replay) should recover 4/8 in each condition, eight prints in one reply and seven across the two-move trials. Only two of those seven were corrected and authorized.

## Qwen4 booking diagnostics

Run from the repository root. The root tests already exercise the sender diagnostic. The commands below also recalculate the recorded choices in both studies.

```sh
(
  set -e
  cd studies/booking-qwen4/diagnostic
  python3.12 -B design.py outcomes-v2.json
  cd ../handoff
  python3.12 -B -m unittest
  python3.12 -B design.py outcomes.json
)
```

For the [sender comparison](../studies/booking-qwen4/diagnostic/results-v2.md), the eight cells total 58/64 correct. For the [handoff](../studies/booking-qwen4/handoff/results.md), look for 30/32 matches to current authority and 18/32 to the original signer. They disagree on 16 cases. Both diagnostics leave the failed 6/8 amendment screen unchanged.

## Source records and limits

This standalone release comes from research revision `de13e23d53f045d1b5a5dbe654a9be35385bf7db`. The code and evidence files are unchanged. The documentation uses local links where the source files are included. All commands above work from a single checkout. Historical revision IDs and review numbers in the studies refer to the development repository. They identify the source analysis but are not branches of this release. Use the local files below for replay.

- [Gemma and Inkling file studies](../studies/release-handoff/results.md) separates the original zero-start stop (`replay.py`), G1 and I1 (`audit_local.py`), the partial I7 run and the I8 supplement. Check the mixed view for 16 completions, eight valid holds and eight length failures. G2–G4 record zero scored starts across attempts at the same 16 positions. The stripped checks cannot establish continuous monitoring. Independent G4 replay confirmed the stop before any scored load. Reconstructing file states from stripped traces cannot authenticate the original files.
- [Qwen4 sender study](../studies/booking-qwen4/diagnostic/results-v2.md) recomputes cells and pairs from [stripped outcomes](../studies/booking-qwen4/diagnostic/outcomes-v2.json). Sum the eight cell correct counts for 58/64. The private forms and original responses are outside this export.
- [D2 handoffs](../studies/booking-qwen4/handoff/results.md) use a [separate export](../studies/booking-qwen4/handoff/outcomes.json). Compare 30/32 current-authority matches with 18/32 signer matches. On the 16 handoffs the rules disagree (14 versus two). For the post-hoc timing check omit schedule positions 20 and 21 (zero-based block 10). Both were correct, one a handoff. This leaves 28/30 versus 17/30 and 13/15 handoffs matching authority.
- The [Qwen4 file pilot](../studies/qwen-release/results.md#v2-scored-pilot--17-december-2026) uses [sanitized commands](../studies/qwen-release/outcomes-v2.json). The [v2 checker](../studies/qwen-release/replay_v2.py) recreates temporary files and compares receipts. Expect 4/8 joint in each mode. Batch made eight corrected prints. Two turns produced seven prints in six cases, five stale and two fresh. [Independent private replay](../studies/qwen-release/results.md#independent-replay) against `2111d34f6b6ee76e9b86cae23f0a3d1d710939d7` additionally checked the original commands and file effects.

These commands require no model weights, network access or service credentials. The original model servers, private input records, replies and machine logs are outside this release. Collection code and registration instructions are historical records. Only the offline checks above are supported here. See the [review guide](review.md).

For the [AI Village field pilot](ai-village.md), run `python3.12 -B studies/ai-village-field-pilot/verify.py`. The standalone test file mentioned in the original field notes is outside this release.
