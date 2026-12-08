# Gold set — Chapter 4 retrieval

Verified against `corpus/mops.md` by Hassan. Character offsets in the
verification notes were measured against the corpus file, not estimated.

Format: question number, the section that should be retrieved, and what the
question is testing.

Scored questions: 7. Q7 is excluded from the recall denominator and reported
separately.

---

| # | Should retrieve | Testing |
|---|-----------------|---------|
| 1 | MOP-021 → Procedure | **Near-miss distractor.** MOP-014's Procedure is textually near-identical. The words "core router" appear only in MOP-021's Scope, not near the commands. Two near-identical procedures told apart only by scope: the pattern behind Chapter 8's chunk-size finding. |
| 2 | POL-001 → paragraphs 2 and 4 | **Multi-hop within one document.** Relabelled 2026-08-29, run spec rev 3 §6b. Needs three facts: Tier 1 devices are core routers (¶2), emergency changes are exempt from the notice periods (¶4), and the four-hour window is still required but reservable with one hour of notice (¶4). Measured span 551–1504, 953 chars. Held whole by **no** fixed chunk at 250, 500, 1000 or 1500, and by section chunk 1 (POL-001, 352–1542) under both section configs. This is the run's cleanest demonstration that structure beats size, and it is Ch 4's own result rather than a pointer to Ch 12. |
| 3 | MOP-014 → Procedure | **Vocabulary mismatch.** The question says "take a card out of service." The corpus says "drain traffic." No lexical overlap on the key term. |
| 4 | POL-003 (CURRENT) | **Superseded distractor.** POL-003-OLD is near-identical in vocabulary and will score well. The only signal is the word CURRENT/DEPRECATED and the date. |
| 5 | MOP-021 → Scope | **Control, and the premise was wrong. Corrected 2026-08-29 after the run.** It was designated the control because the section contains "CR-9000" and "core router", so any working pipeline should find it. It missed in 4 of 5 configs. The pipeline was verified sound: longhand cosine agrees with the dot product to 3e-8, vectors are unit-norm, and `CR-9000` is present where expected. The correct chunk genuinely ranks 4th of 30 at `section`. "Contains a rare identifying token, so it is easy to find" is an assumption about keyword search, and this is a dense embedding model. The section also does not literally contain "core router"; it is line-wrapped as "core\nrouter". Kept as written, with the error visible, per Ch 4. Second target reported below. |
| 6 | REF-050 → `mismatch` paragraph | **Vocabulary mismatch, harder, and the straddle carrier.** Named the carrier 2026-08-29, run spec rev 3 §6c: it is the truest straddle available, since the question gives symptoms and the answer requires the state name. The question describes symptoms; the corpus names the state. Nothing lexical connects "LEDs are green" to "mismatch" except the closing sentence of REF-050, which sits 285 characters from the state definition. |
| 7 | **Nothing. Not in the corpus.** | **The unanswerable.** There is no load balancer document. Top-k returns three chunks anyway, probably MOP-041's Rollback. This is the direct payment of "tell when it is retrieving garbage." |
| 8 | MOP-021 → Rollback | **Near-miss again, opposite answer.** MOP-014's Rollback says reseat once. MOP-021's says do not reseat. Retrieving the wrong one gives a confidently wrong answer that would reset the fabric. |

---

## Required strings

Reported as present or absent across the **union of the top 3**, naming the
chunk each landed in. Coverage instrument, not part of the recall score.

| # | Required strings |
|---|---|
| 2 | `Tier 1 devices are core routers` · `exempt from the notice periods` · `one hour of notice` (three, per rev 3 §6b) |
| 3 | `drain traffic` · `shutdown` |
| 6 | `` `mismatch` — the card `` · `LEDs are green` |

---

## Q5 — second target, reported not scored

Q5 asks how long convergence takes. The answer sentence lives in
`MOP-021 → Procedure`; the platform name lives in `MOP-021 → Scope`.

- **Scored gold:** MOP-021 → Scope
- **Reported second target:** MOP-021 → Procedure
- **Also reported:** whether both appear in the top 3

This is the near-miss mechanism appearing on a question that was not designed
to test it. If it fires, it may be a better chapter illustration than Q1,
because an accidental instance is more convincing than a planted one. Decide
after the numbers.

---

## Q7 — scored separately

Recall@3 for Q7 is undefined, not zero. Excluded from the denominator.
Reported as: top-5 scores, max score, and whether that max is separable by a
fixed threshold from the max scores on the seven answerable questions.

---

## Verification notes

Measured against `corpus/mops.md` (8,774 chars, **1,415** words, 10 documents;
sha256 `a639d380…`). The 1,400 figure carried in earlier revisions was wrong.

**Q2 — superseded framing, kept for the record.** As a 305-char straddle
(span 1199–1504) it straddles at `fixed_250` and `fixed_500` and is held whole
by `fixed_1000` (chunk 950–1950) and by section chunk 1. Rev 3 repointed Q2 to
the 953-char multi-hop span 551–1504, which **no** fixed chunk holds at 250,
500, 1000 or 1500, and which section chunk 1 (352–1542, 1,190 chars) holds
whole along with all three required strings. The scored span is 551–1504.

**Q6, span 7978–8263, 285 chars.** Same pattern. Straddles at 250 and 500,
held by `fixed_1000` (chunk 7600–8600) and by section chunk 28.

**Q1, span 4923–5376, 453 chars.** Splits at `fixed_500`.

**Q3, span 3657–3846, 189 chars.** Intact at `fixed_500`, chunk 8.

**Q8, span 5504–5683, 179 chars.** Intact at `fixed_500`, chunk 12.

**Q4, span 2067–2465, 398 chars.** Splits at `fixed_500`, which separates
the CURRENT/DEPRECATED signal from the procedure text it labels.

**Section-chunker decapitation.** Splitting on `##` and `###` leaves
`MOP-021 → Procedure` with no occurrence of "CR-9000", "core router", or
"MOP-021". `CR-9000` survives in section chunks 12 and 16 only. Questions 1,
3 and 8 target Procedure or Rollback sections and are affected. This is why
the run includes `section_path`, which prepends the heading breadcrumb.

**Degenerate chunks. Corrected 2026-08-29 after the run.** Six section chunks
are under 100 chars, but they are not all the same thing. Four are bare `##`
title lines whose bodies start with an immediate `###` (c5 49c, c11 49c, c17
32c, c22 45c). Two are genuinely short `### Notes` sections with real bodies
(c16 83c, c27 84c). The earlier "six are 32–49 chars, bare title lines"
description was wrong on the last two. Reported, not filtered. In the run they
took 7 of 24 top-three slots in each section config, 14 of 48 across both.

---

## Decided after the run, 2026-08-29

- **Q5 does not displace Q1 as the near-miss illustration, and it earned a
  bigger job.** It became the chapter's worked example of a wrong premise: the
  control failed, the pipeline was verified sound, and the assumption behind
  the control was the error. Q1 and Q8 keep the near-miss role.
- **The `section_path` breadcrumb does compress the range, and it is not the
  only thing that does.** Mean rank1−rank2 margins, n=8: fixed_250 0.037,
  section 0.039, section_path 0.045, fixed_500 0.078, fixed_1000 0.107. The
  breadcrumb config has the second-best recall@3 and the **worst** hit@1 in the
  run. But fixed_250 is tighter than either section config, so small chunks
  compress margins at least as much as repeated text does. Measured, unused in
  the chapter, candidate for Ch 12.
- **Q2's third hop is in.** Rev 3 made it a required string, so all three facts
  are now scored as coverage. It stays out of the recall score by design.

## Open, still

- The gold rule (overlap by any amount) rewards width and handed `fixed_1000` a
  7/7 it did not earn. A rerun with a containment rule is 9.5 seconds. Decide
  before Ch 4 draft 2, because the summary table is what goes in the chapter.
