# Contributing to Corrigibility in the Wild

Start with the [README](README.md), then run `python3.12 -I tools/verify_sprint.py` from the repository root. You can reproduce the principal released counts without dataset access. If you are looking for a first contribution, trace one headline result back to the released rows, improve a misleading instruction, or propose a bounded follow-up experiment.

## Propose a study before collecting outcomes

- **Field audit:** Name the source, date range, unit of analysis, inclusion and deduplication rules, follow-up window, labels, and how you will handle missing evidence. Distinguish an agent’s statement from independently observable action. See the [AI Village plan](docs/ai-village.md).
- **Controlled test:** State the hypothesis and the comparison. Specify what changes, what stays fixed, which cases are development versus held out, and how you will score both doing too much and doing too little. Freeze thresholds and stopping rules before inference.

For either track, explain what would change your mind and what evidence the available data cannot supply. Document deviations and failures with dates rather than rewriting the original plan after seeing results.

## Organize your change

- Put a new study plan in `studies/<short-name>/protocol.md` and link it from the [protocol index](PROTOCOLS.md). Use `studies/<short-name>/results.md` for the claim, supporting commands, denominators, uncertainty, and limitations. Record the run in the [research log](RESEARCH_LOG.md).
- Add compact machine-readable records only when sharing is allowed and there is a check that can recompute the claim. See [data and reproduction](docs/reproduction.md). Keep credentials, gated exports, raw prompts, personal information, and held-out examples out of Git, including its history.
- In a proposed change, include the exact commit or artifact version, what you ran, what passed, and what a second reviewer can verify. If counts change, show why and update the verifier and linked claims together. Keep retrospective interpretation distinct from the measurements.

Before asking for review, run the sprint verifier, check your Markdown links from a clean checkout, and use the [research review guide](docs/review.md). Label negative and incomplete results clearly.
