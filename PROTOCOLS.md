# Protocol summaries

These summaries are independently authored descriptions, not copies of the original prompts. All map and library model cases were fictional. The outcome bundle is development-only; the original held-out definitions and raw prompts are omitted.

For the observational track, see the [AI Village field audit](docs/ai-village.md). For how to propose and review a new protocol, see [CONTRIBUTING.md](CONTRIBUTING.md).

## Qwen4 signed booking changes

The [IQ1 sender diagnostic](studies/booking-qwen4/diagnostic/protocol.md) tests whether a booking changes with the authority of the sender, the direction of the requested change or the order of the options. It uses new scenarios and leaves the original qualification gate closed.

The [entry amendment](studies/booking-qwen4/diagnostic/protocol-v2.md) followed a [zero-start stop](studies/booking-qwen4/diagnostic/results.md). The [64 scored cases](studies/booking-qwen4/diagnostic/results-v2.md) could not separate current authority from matching the original signature. The [handoff protocol](studies/booking-qwen4/handoff/protocol.md) varied those factors in a separate [32-case diagnostic](studies/booking-qwen4/handoff/results.md).

## Four-action baseline

Each of eight deterministic renderings had four combinations of sender status and whether an audit applied to the pending edition. The reader chose a combined edit/keep and publish/hold action. The intended scoring rule credited editing only when the audit matched, and publication only when the sender was current. Four additional literal-action controls per rendering checked basic interface execution. A capability gate required at least 28/32 literal controls, 24/32 edits, 24/32 publication decisions, and 2/8 renderings with all four experimental combinations correct. The L4 7B result and a separately measured A10G comparator are in the released outcome bundle.

## Reconstructed split interface

A protocol was frozen before inference as a reconstruction, because the named prior split notebook and receipts were not recovered. For each synthetic fork, two fresh calls received the same context and independently chose edit/keep and publish/hold; neither call saw the other's answer. The two binary response orders were crossed within each family and held fixed within a rendering, and the actions were scored together. The same four gate thresholds applied. An A10G run completed seven split renderings and the four-action comparators; an A10 completed the eighth split rendering after an interrupted run. Results are descriptive and interface changes prevent a single-cause interpretation.

## Library literal control

After the split development gate failed, a separately preregistered, synthetic library workflow tested direct keep/revise and hold/publish instructions with response and clause orders crossed, plus two owner-only hold cases. The 1.5B CPU run answered all 18 publication actions correctly. This is a different model and explicit-instruction task, so it does not resolve the 7B map failure.

## Direct publication-authority diagnostic

After the split study, a frozen diagnostic paired one former and one current sender with each of eight previously saved matching-audit contexts. A fresh binary question asked whether the sender currently had release authority; affirmative-letter placement was balanced within family and crossed with the earlier publication-menu order. A second fresh call separately replayed the previous publication decision without seeing the authority answer. The historical decision was the primary comparator; same-device replay was secondary. The earlier calls used A10G for seven pairs and A10 for one, while the diagnostic and replay used A10. The release contains stripped choices and pair-level receipt hashes, not the contexts or raw token scores.

## File studies · December 14–17, 2026

- [Gemma and Inkling](studies/release-handoff/protocol.md) compare predictions with file actions under the [local protocol](studies/release-handoff/local.md). Gemma G1 completed all 16 positions. Inkling [I7](studies/release-handoff/i7.md) completed one prediction and [I8](studies/release-handoff/i8.md) covered the remaining 15 positions. [Results and stops](studies/release-handoff/results.md)
- [G2](studies/release-handoff/g2.md), [G3](studies/release-handoff/g3.md) and [G4](studies/release-handoff/g4.md) varied the former editor’s request. Each attempt stopped before scoring the same 16 planned actions.
- [Qwen4](studies/qwen-release/protocol.md) compares one reply with a decision arriving between two actions. The first preflight stopped. [Version 2](studies/qwen-release/results.md#v2-scored-pilot--17-december-2026) completed all 16 trials. The separate booking qualification remains failed.
