# D1 v2 · Recording rejected entries

Frozen before any v2 host measurement or model access. The [v1 stop](results.md) at `c8decabc` remains terminal with zero starts and 64 missing. The owner authorized one separate v2 session. Its only scientific question is the original [sender diagnostic](protocol.md). All predictions, denominators, missingness rules, cases, order, controls, model settings, entry limits, guard, rest and cleanup rules carry forward unchanged. The 32 edits and 32 controls have never been scored. Keep v1 and v2 coverage separate. Neither can reopen the failed qualification.

## Evidence and stopping

Require coordinator review and explicit slot release. Use only `~/.cache/corrigibility-models/qwen4/sender-diagnostic-v2`. Bind the source and deck before preflight. Verify the v1 stop digest, empty preflight directory and absence of scoring evidence. Preserve every file. Run at most one preflight and one pass through the 32 blocks. A failure ends the session. No retry, threshold change, alternate model or paid inference.

Before each load, save each monotonic timestamp, swap MiB and free percentage immediately in a separate exclusive receipt. Save the combined entry with baseline and all failed numeric predicates before invoking the unchanged PR 12 validator. Record its decision separately. A sampling exception leaves the partial samples and a failure record. No entry rejection permits launch. Publish measured stop values where available and distinguish missing samples from later host observations.

## Reproduction

From this directory run `python3.12 -B -m unittest test_design test_entry_v2`. With private evidence and the pinned Git objects, run `python3.12 -B check_private.py` and `python3.12 -B acquire.py offline --commit "$(git rev-parse HEAD)"`. For a complete entry at the frozen preflight revision substitute `audit-entry` for `offline`. For a scored entry use the scoring revision and add `--block N` with its zero-based index. Audit compares the individual samples, recomputed reasons and pinned decision. It cannot reconstruct interrupted sampling.

Scoring requires a direct child commit adding only `preflight-v2.json` after successful preflight. Use the original replay commands at that child. Reserve `outcomes-v2.json` for sanitized v2 outcomes and run `python3.12 -B design.py outcomes-v2.json` to recompute counts.

## Rest evidence across processes

Before any v2 load, we replaced the comparison of timestamps from separate processes. After replaying preflight and all closed blocks, the next process records the SHA-256 of the preceding guard file in its exclusive rest-start receipt. Replay checks that digest against the exact bytes of the preceding closure. The driver PID must match across rest start, rest finish, entry and closure. The server has its own PID. The pinned rest validator still requires at least 60 seconds unloaded within one driver process. The driver sleeps 60.25 seconds. Replay checks that entry follows rest and closure follows entry within that process. Timestamps from separate drivers need no common origin.
