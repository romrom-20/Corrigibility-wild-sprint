# How to review a research change

A reviewer should be someone other than the author of the study or report. Work from the exact proposed commit and write down what you could reproduce. A working verifier is one check; it is not a scientific verdict.

## Review the evidence

1. **Trace the claim.** Pick a headline result and follow it from the summary to the protocol and source records. Recompute its numerator and denominator. Flag duplicate interventions, dependence between case variants, missing cases, and any alternative denominator that changes the interpretation.
2. **Check the comparison.** Confirm that selection, controls, scoring and stop rules were fixed before outcomes. Record any confounds, such as a different model, device, prompt, menu or number of calls, and check that the claim stays within what the comparison supports.
3. **Check what was observed.** For field work, independently label a small sample before seeing the first-pass labels. Separate the human instruction, acknowledgment, stored memory, evidence of memory visibility, and later action. Cite underlying evidence for each label, retain unknowns, then record disagreements and how they were handled. Agent self-report alone is not independent confirmation.
4. **Reproduce at the right level.** From a clean checkout, run `python3.12 -I tools/verify_sprint.py` and follow the relevant evidence links. State whether you verified released counts, inspected raw receipts, or actually reran inference.
5. **Check what is shared.** Verify data rights and audience; inspect all commits proposed for sharing. Withhold gated data, credentials, private identifiers and raw messages, and keep the held-out material separate. Report missing evidence without publishing it.

## Record a verdict

For the reviewed commit, record the claim, command and exit code, the records checked, and any unresolved issue. Use **pass**, **revise**, or **not verifiable with available evidence**. Wrong counts, unsupported causal claims, and sharing violations block the affected claim or release. Mark a completed check as passed only when the reviewer actually performed it. See [contribution instructions](../CONTRIBUTING.md).
