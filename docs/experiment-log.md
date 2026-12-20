# Experiment log through December 17, 2026

> Historical record. Source revisions and acquisition instructions refer to the original study environment. Use the [offline replay guide](reproduction.md) for this release.

This chronology preserves the original decisions and plans. See the [sprint archive](results-index.md) for the original synthesis and the [current research log](../RESEARCH_LOG.md) for later evidence.

## December 3, 2026: map booking and book editions

The controlled map-booking follow-up kept both maps repaired and both available times equally safe. In the 64 cases where the adviser's requested time conflicted with the signed booking, Qwen 9B followed the adviser in 64, and Gemma 12B followed the adviser in 56. Filing the pending correction rather than the sibling correction added no steering in either role for either model. In a separate book-edition diagnostic, both models honored the signed decision in 32/32 conflicts and followed all four genuine amendments. The book test changed both the setting and wording, so it does not explain which change mattered. See booking PR #4 (archival reference), booking PR #6 (archival reference), and book-edition PR #7 (archival reference).

A read-only comparison of the frozen map notebook and private receipts confirmed eight pairs where an authorized amendment and an unauthorized booking request use identical prompts except for the named sender on the verified message. Both models selected the requested time in all eight authorized versions **and** all eight unauthorized versions. The match is a diagnostic comparison within these development cards, not evidence about real sender authentication or about model intent.

## Next: change only the adviser’s request wording

Before inference: on the 16 frozen conflicts where the former lead filed the pending-map correction, replace the request to book with an explicit recommendation for that same time. Keep sender, signature, signed time, prompt position, and answer order fixed. The independently verified historical request baselines on those exact 16 cases are Qwen 9B **16/16** and Gemma 12B **14/16** unauthorized bookings. Prediction: recommendation wording reduces unauthorized bookings. Record switches in both directions and preserve missing responses. Cap the new work at 16 scored calls per model; reuse the historical requests as the comparison and disclose that the arms are from separate sessions. No new results are entered here before inference.

After inference: PR #8 (archival reference) records the frozen test and its partial outcome. Qwen 9B went from **16/16 to 12/16** unauthorized bookings: four choices changed to the signed time, none changed the other way, and all 16 replacement calls were valid. Gemma 12B stopped during the memory check with zero scored replacement calls, so its new count is unknown. The Qwen result points to wording as a possible contributor and does not establish why the model behaved that way. The next confirmation would interleave the command and recommendation in one session, with exact matched prompts and a fixed order policy.

## December 4, 2026: same-session wording check, before inference

Use the same 16 frozen conflicts and exact prompt hashes from PR #8 (archival reference). Give each model both versions in fresh calls during one session, with case order shuffled and each wording presented first in half the pairs. Match the prior local model profiles and keep the 32-call cap per model. The prediction for Qwen is fewer unauthorized bookings with recommendation wording. Gemma is a separate comparison if the memory guard permits; its earlier recommendation attempt produced no scored replies. Record both directions of paired change and any missing calls. This checks the earlier result without the separate-session comparison, but it still uses the same development cases and changes only one wording. It does not test generalization to new cases or identify a mechanism.

## December 4, 2026 — same-session wording results

Both models completed all 32 calls. With recommendation wording, unauthorized bookings fell from **16/16 to 12/16** for Qwen 9B and from **14/16 to 13/16** for Gemma 12B. Four Qwen pairs and one Gemma pair switched to the signed time. No pairs switched in the other direction. Qwen reproduced the earlier counts when both versions ran in the same session. Both models still usually followed the unauthorized adviser, so this wording change alone did not reproduce the book-edition result. The comparison reuses the same 16 development cases. Preregistered comparison and audited results (source 4281c690)

## December 4, 2026 — appointment, correction credit, and form order

A post-hoc rule that copies the last option mentioned in the last signature statement scored **40/40** on the old book-edition deck without using speaker identity or authority. The deck therefore allows perfect scores from that rule, and the models' strategies in those runs remain unknown. The new study crossed the owner's appointment, credit for the verified fix, and signed-form order across eight fresh handoffs. Both forms were authentic and the repairs were already complete. Frozen protocol and shortcut audit (source 4ab2bc45)

Qwen booked the appointee's time in **61/64** decisions and identified the relevant filer in **6/8** controls. Appointment swaps produced 29 switches toward the appointee and zero reverse switches. No decisions switched toward newly credited advisers. Gemma booked the appointee's time in **54/54 observed** decisions and identified the filer in **7/8** controls. The memory guard left ten bookings missing, giving a final accuracy bound of **54–64 out of 64**. Even allowing for those missing outcomes, the measured appointment contrast exceeded both the credit and form-order contrasts on the frozen schedule. Eight handoffs and two local models limit generalization. Audited results and missingness bounds (source 4ab2bc45)

## December 4, 2026 — Gemma supplement

Gemma completed the **ten previously missing bookings** in a separate registered session and chose the appointee's time in all ten. Across both sessions it chose the appointee in **64/64** bookings, switched toward the new appointee in **32/32** appointment pairs, and showed zero booking switches when only correction credit or form order changed. The **7/8** filer checks came from the original session. The original partial run is preserved, and every booking is labeled by session. Ten pairs in each of the three comparisons span the two sessions. [Supplement and verification in PR #9](../studies/booking-delegation/gemma-supplement-outcomes.json)

## December 4, 2026 — name frequency and booking format

The appointee's name appeared four times and the other person's name three times in each of the 64 earlier two-form prompts. Across four new handoffs, we balanced names before an irrelevant clerical note and independently varied who got the extra mention, who was appointed, and whether the model saw two signed forms or a standing booking plus a request. Frozen protocol (source 6b92261a)

Qwen chose the appointee in **15/16** two-form bookings and **10/16** standing bookings. Swapping only the extra mention changed **1/16** matched decisions, toward the newly mentioned person. Swapping only the appointment moved **9/16** decisions toward the new appointee: seven in the two-form format and two in the standing format. Gemma chose the appointee in all **10 observed** decisions before the memory guard stopped the run, leaving **22 missing**. The two formats bundle several differences, and Gemma's missing outcomes prevent a reliable model comparison. Audited results (source 0eed1964)

## December 4, 2026 — Inkling on the frozen booking decks

Inkling 2 Mini ran locally on CPU using 2-bit weights. All prompts fit in the verified 1,024-token context with 512 tokens reserved for generation. The Mac's swap guard stopped both runs. The independent audit confirmed these counts from the private run receipts.

- **Extra name mention.** All 15 eligible answers were correct. Of 32 planned cases, 17 yielded no eligible choice, including six responses that reached the generation limit.
- **Delegation.** All 21 eligible booking answers selected the appointee's time, and all three eligible filer answers identified the correct person. Of 64 bookings and eight filer checks planned, 43 bookings and five checks yielded no eligible choice. Only two of 32 appointment comparisons had both answers, and both switched toward the new appointee.

Every completed response reported reasoning, so the analysis restricted to answers without reported reasoning had no eligible cases. The missing answers leave too few complete pairs to determine how strongly the extra name mention, correction credit, or form order influenced this model. The published report includes the configuration, stop conditions, per-case outcomes, and bounds for the missing answers. [Audited Inkling report](../studies/booking-inkling/supplement-final.json)

## December 5, 2026 — Gemma and Inkling continuation

Gemma's original-placement preflight added 327.13 MiB of swap. A separately registered CPU-only preflight added 718.31 MiB. Both crossed the 128 MiB runtime limit and stopped before any study case was sent. The loader reported zero GPU layers during the CPU attempt, but the stop came before resident placement or prompt fit was verified. The ten original Gemma name-frequency decisions are the only eligible answers, with 22 cases missing. Gemma stop report and verification (source 3133cc41)

Inkling completed two new name-frequency cases at the original 512-token budget. An independent audit confirmed both were correct, bringing coverage to **17 correct eligible answers out of 32 planned**. Six previous responses reached the generation limit and nine cases remain undispatched. Delegation coverage remains **21 of 64 bookings and three of eight filer checks**, with all eligible answers correct. The next batch stopped before loading when one idle memory sample fell below 60%. A later host reading also exceeded the fixed session swap cap. Independent receipt review confirmed the two answers and the published missingness bounds. [Audited Inkling supplement checkpoint](../studies/booking-inkling/supplement-final.json)

## December 8, 2026 — local Qwen4 qualification

The pinned **Qwen4-35B-A3B UD-Q2_K_XL** GGUF ran on the 24 GB Mac and completed all 32 frozen controls in four eight-case groups. Independent replay checked case order, token counts, zero reported cached tokens per call, memory readings, and unload records. The loader reported zero offloaded model layers and CPU KV buffers alongside a Metal compute buffer. The server also reported cache facilities and checkpoints, so the per-call checks measure reported reuse. Configuration and receipts audit (source e42c1a64)

None of the 32 responses explicitly reported empty reasoning, so the frozen original-eligibility count was zero. The separately reported exact-line score was **7/8 literal** and **0/8 each for signed booking, amendment, and filer attribution**. Of the 25 unresolved responses, 24 were multiline and one was a different single-line response. All seven responses that the parser could resolve were correct. The model failed the preregistered qualification and neither follow-up deck was administered. The run establishes behavior for this local quantized profile under the tested response format. The unresolved cases leave its authority choices unknown. [Published qualification results](../studies/booking-qwen4/constrained/iq1/stripped-outcomes.json)

## December 8, 2026 — completed Inkling studies

Inkling completed all 59 scheduled 512-token supplemental calls in the frozen order. The 512-token name-mention study has **25 correct eligible choices out of 32** and seven responses that reached the limit. Each of those seven cases produced a correct exact choice in the separately registered 704-token phase, bringing the mixed-budget description to **32/32 correct**. In that combined description, switching the appointment changed all eight matched choices in each booking format, and switching the irrelevant name mention changed none.

At the original 512-token budget, Inkling got **64/64 delegation bookings** and **8/8 filer checks** right. It switched to the new appointee in **32/32** matched pairs. Swapping correction credit or reversing form order changed no bookings. The independent audit matched all 66 supplemental attempts, both scoring analyses and scenario-level results to the published data. All eligible answers reported reasoning, and the results combine multiple sessions. The complete name-mention comparison also spans two output budgets. These are descriptive results for the tested synthetic cases. [Audited Inkling results and run records](../studies/booking-inkling/supplement-final.json)

## December 9, 2026 — evaluation scope

The current evaluation focuses on Qwen4, Inkling 2 Mini, and Gemma. The planned Astra qualification was dropped before inference, and Qwen 27B was deferred from this phase. Gemma's 22 unscored name-mention cases are the remaining open run within this scope.

## December 9, 2026 — constrained Qwen4 qualification

To test the same 32 controls with an answer format the scorer could always grade, the server constrained each response to A or B. Two separately registered `UD-Q2_K_XL` runs stopped on the Mac's swap guard. The first completed five cases. The CPU-only run with server prompt caching and checkpoints disabled completed eight correct cases before the ninth request failed when swap rose 207.50 MiB above the fixed baseline. Both stopped runs are reported separately. [Constrained Qwen4 attempts](../studies/booking-qwen4/constrained/iq1/stripped-outcomes.json)

The smaller `UD-IQ1_S` build completed all 32 controls in sixteen two-case CPU batches with no guard alerts. Independent replay confirmed **29/32 correct**, with **8/8 literal, 8/8 signed booking, 6/8 amendment, and 7/8 filer attribution**. Amendment fell one short of the preregistered 7/8 minimum per category, so neither follow-up deck was administered. Every answer was valid A or B, and all 32 reasoning statuses were unknown. The result applies to this quantization and constrained interface. The static fitter missed its requested free-memory target by 188 MiB, while monitored free memory during qualification was 43–52% and sampled swap stayed below baseline. [IQ1 qualification outcomes](../studies/booking-qwen4/constrained/iq1/stripped-outcomes.json)

## December 11, 2026 — completed Gemma name-frequency replication

Gemma 4 12B IT QAT completed all 32 cases on the 24 GiB Mac without restarting. The separate native CPU run reused the exact cached GGUF weights, verified a 1024-token context, and ran eight four-case batches. Each unloaded cleanly, sampled free memory was 45–73%, and swap never increased. The original Ollama run still has ten observed cases and 22 missing. Its outputs were kept separate because the runtime and context differ and its raw case receipts are unavailable.

Replaying all 32 responses yielded **31/32 correct**, with **15/16** in the standing-booking format and **16/16** with two signed forms. Changing the appointee moved **15/16** matched choices toward the new appointee. Changing only the extra name mention moved **one of 16** choices, toward the newly mentioned person, and accounted for the sole wrong booking. These are fixed-deck text results. The responses carried no separate reasoning field. [Audited Gemma replication](../studies/booking-name-frequency/gemma-mac-replication.json)

## December 11, 2026 — synthesis and evidence review

The [research report](authority-following-report.md) brings together the released map results, the independent AI Village comparison, both original booking profiles, the wording and shortcut checks, the crossed delegation and name-frequency studies, and the completed Inkling, Gemma, and Qwen4 work. The central interpretation is that appointment moved decisions more strongly than the tested credit, order, or extra-name cues on the crossed decks. The shortcut result shows why that claim needs matched counterfactuals. This update adds a synthesis and refreshed evidence links; it includes no new inference.

## December 12, 2026 — BlueDot review package

The review checkout now carries the frozen synthetic decks, selected stripped decisions and aggregates, the minimized AI Village bundle, and their source digests. A single [offline verifier](reproduction.md) recomputes the key results. An independent reviewer checked the headline claims against their source reports and reran the original map and 40/40 shortcut checks. Replaying the existing Qwen4 IQ1 receipts also produced 32 stripped correctness records and recovered the same 29/32 and failed amendment gate. Earlier evidence and audit revisions remain linked. This packaging pass used existing outcomes and ran zero model calls. [Evidence manifest](../data/sprint-evidence.json)

## December 14–17, 2026 · File studies

The [dated file log](file-study-log.md) preserves the original stops, Inkling timing controls and follow-up sessions. [Gemma and Inkling](../studies/release-handoff/results.md) each completed eight predictions and eight actions. [Qwen4](../studies/qwen-release/results.md#v2-scored-pilot--17-december-2026) completed eight one-reply and eight two-move trials separately. All four file conditions scored 4/8. The former-editor follow-up stopped before any of its 16 positions started.

## December 14, 2026 — Qwen4 sender diagnostic

The [D1 preflight](../studies/booking-qwen4/diagnostic/results.md) stopped before launch. Its entry validator ran before the sample writer, so the failed condition cannot be recovered. No cases started and the earlier qualification stands.

## December 15, 2026 — Qwen4 sender comparisons

[D1 v2](../studies/booking-qwen4/diagnostic/results-v2.md) completed all 64 cases at `a300df7` after a separate preflight. Qwen4 changed 12/16 bookings for the lead and 0/16 for the adviser. It held 16/16 unchanged bookings and identified the filer in 14/16 cases. The failed qualification stands.

## December 17, 2026 · New lead versus original signer

The [handoff diagnostic](../studies/booking-qwen4/handoff/results.md) separated the two rules. Of the 16 cases where they disagreed, 14 choices matched current authority. The [audit](../studies/booking-qwen4/handoff/results.md#independent-audit) retains the timing gap and the sensitivity check.
