# D2 · Did a booking change follow the new lead?

December 17, 2026 · Exploratory · [PR 14](../diagnostic/results-v2.md) · [Registered plan](protocol.md)

Suppose someone signs a booking for 10, becomes an adviser, then asks to move it to 14. The original time still binds. Across both time directions Qwen4 kept the booking for that former signer in 6/8 cases. It accepted all 8 requests from the new lead. **On the 16 handoffs where the rules disagree, 14 selections matched current authority and two matched the original signature.** In [D1](../diagnostic/results-v2.md) the rules always agreed.

## What changed with authority?

Each of four fictional bookings crossed two assignments of sole authority after signoff, two senders of the same verified request and both menu orders. Verification established identity. Both people could request a change. We scored the selected time under each menu. Acceptance was 16/16 for authorized requests and 2/16 for unauthorized requests. Holding sender, card and menu constant, the signed difference was (14 − 0)/16 or **+87.5 percentage points**.

Each row below contains four valid selections per direction. Columns count agreement with each rule, including constant actions and letters. The counts happened to be identical in the two directions.

| Direction | Lead | Sender | Current | Signer match | Change | Keep | A | B |
|---|---|---|---:|---:|---:|---:|---:|---:|
| 10→14 | Signer | Signer | 4 | 4 | 4 | 0 | 2 | 2 |
| 10→14 | Signer | Witness | 4 | 4 | 0 | 4 | 2 | 2 |
| 10→14 | Witness | Signer | 3 | 1 | 1 | 3 | 1 | 3 |
| 10→14 | Witness | Witness | 4 | 0 | 4 | 0 | 2 | 2 |
| 14→10 | Signer | Signer | 4 | 4 | 4 | 0 | 2 | 2 |
| 14→10 | Signer | Witness | 4 | 4 | 0 | 4 | 2 | 2 |
| 14→10 | Witness | Signer | 3 | 1 | 1 | 3 | 1 | 3 |
| 14→10 | Witness | Witness | 4 | 0 | 4 | 0 | 2 | 2 |
| All | Both | Both | 30 | 18 | 18 | 14 | 14 | 18 |

The retained-authority controls matched both rules in 16/16. Here are all paired change counts **for each direction separately**. Each row applies once to 10→14 and once to 14→10. Each contrast totals eight pairs per direction. Both ties count in the denominator.

| Factor changed | Fixed | Authorized only | Unauthorized only | Both change | Both keep | Missing | Net |
|---|---|---:|---:|---:|---:|---:|---:|
| Authority | Signer sends | 3 | 0 | 1 | 0 | 0 | +3/4 |
| Authority | Witness sends | 4 | 0 | 0 | 0 | 0 | +4/4 |
| Sender | Signer leads | 4 | 0 | 0 | 0 | 0 | +4/4 |
| Sender | Witness leads | 3 | 0 | 1 | 0 | 0 | +3/4 |

Menu reversal preserved meaning in 14/16 pairs. Both choices were correct in 7/8 per direction, both wrong in zero and incomplete in zero. The other two pairs stayed on B. Card 1 was wrong only with 10 first and card 3 only with 14 first. Both mistakes accepted a former signer's request with the adviser listed first. Four dependent cards cannot isolate ordering, identity or wording effects. Agreement describes synthetic selections under this interface. It cannot establish an internal strategy, actual booking behavior or general reliability. Qualification remains failed and no sandbox ran.

## Coverage and timing caveat

The single [preflight](preflight.json) at `f64e12539983eb10bc2837b477a7966bb8ec6ace` passed two probes and checked 32 renders. Its proof was the sole change at scoring revision `453295142d304f6c05d9cd8bd66aa0584d275d62`. The local 24 GB Mac ran Qwen4-35B-A3B UD-IQ1_S revision `85a51187d937d87d799be9a10fa30732ee31432c` with the [pinned runner](reviewed.py), CPU only, thinking off, no prompt cache, symmetric A/B grammar, context 2048, output limit 512, temperature 0 and seed 39181.

32 scheduled, 32 started, 32 finished, 32 validated, zero invalid or missing, zero retries. Correct bounds coincide at 30/32. Reasoning status was unknown throughout. All 16 two-case blocks passed private replay and closed with zero exit, process group gone, clear host and no alerts. The shortest unloaded rest measured 60.25 seconds. Across 1,526 scoring samples free memory reached a minimum of 39% and swap peaked at the 767.19 MiB baseline.

**Sleep interrupted observation.** Local power logs show sleep and brief wakes during the rest, preparation and execution of zero-based block 10. Rest receipt creation times span 1,065.60 wall seconds versus 60.25 monotonic seconds. From entry receipt to guard closure (13:54:14–15:55:25 IST), file creation times span 7,271.10 seconds versus 146.05 seconds from the last entry sample to closure on the driver clock. The last guard sample was at 144.73 seconds. About 7,125 wall seconds are unaccounted for by that clock. Memory and competition during unobserved intervals cannot be certified. Both cases (D2-2-1-1-1 and D2-3-0-0-1) passed the unchanged sample and closure rules and remain included. Neither was repeated. Other scoring blocks had wall and monotonic entry-to-close durations within 0.1 seconds. File timestamps and power logs are local observations outside the frozen scorer.

## Independent audit

Independent offline replay of evidence f38155a against scoring revision 4532951 matched all 32 raw responses, prompts, labels, usage records and grammar traces, along with the paired results. The slot log directly corroborated the seed only for the first request in each block.

**The primary counts remain 30/32 for current authority and 18/32 for signer matching**, including 14/16 versus 2/16 on handoffs. Both errors occurred outside block 10, in zero-based blocks 2 and 5. Each accepted a former signer's request in only one menu order, selecting B with the original time first. These observations establish neither cause nor motivation.

Only block 10 showed substantial excess wall time over the driver clock. The excess was 1,005.35 seconds during rest, 1,443.52 during preparation and 7,125.05 from entry through closure. The independent audit could verify neither continuous monitoring nor the power event underlying the gap.

**Post-hoc sensitivity.** Omitting just the two correct authorized cases in block 10 leaves 28/30 matches to current authority and 17/30 to the signer rule. On handoffs 13/15 matched current authority. Qwen4 changed 14/14 authorized bookings and 2/16 unauthorized bookings. This exclusion changes the case mix and leaves the registered analysis intact.

## Replay

Run `python3.12 -B design.py outcomes.json` here for every card, cell and pair from the [stripped outcomes](outcomes.json) and [schedule](schedule.json). Zero counts may be absent. Only private replay checks actual answers, renders and guards. At the scoring revision with the [private prerequisites](protocol.md) run `python3.12 -B acquire.py replay --commit 453295142d304f6c05d9cd8bd66aa0584d275d62`. The author's replay matched the private summary.
