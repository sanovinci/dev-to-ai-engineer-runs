# corpus/

Fixtures for Chapter 4's retrieval evaluation.

| File | What it is |
|------|-----------|
| `mops.md` | The corpus. Constructed network operations documents. ~1,900 words. |
| `questions.md` | Eight test questions, written before any run. |
| `gold-set.md` | The answer key: question → the section that should be retrieved. |

## Why this corpus is constructed

A real corpus would be better evidence, and there isn't one available.
Material from a past employer is not publishable, and anything scraped is
a copyright problem in a book that ships its exercises inline. So the corpus is
written for the chapter and labeled as such in its own header, the same
way Chapter 1 labels its ticket router.

The tradeoff is stated plainly because it is real: writing the corpus
means controlling both sides of the test. The mitigation is that the
traps are documented here in the open rather than hidden, so a reader
can see exactly what the retrieval was set up to fail on and judge
whether the failure is realistic.

## Planted traps

| Trap | Where | Fired by |
|------|-------|----------|
| Near-miss distractor | MOP-014 vs MOP-021 — near-identical line card procedures, platform named only in Scope, commands and BGP timers nearly the same | Q1, Q8 |
| Superseded document | POL-003 (current) vs POL-003-OLD (deprecated), near-identical vocabulary | Q4 |
| Straddling fact | POL-001 ¶4 — emergency change rules split from the Tier 1 definition in ¶2 | Q2 |
| Vocabulary mismatch | "drain traffic" in the corpus vs "take out of service" in the question | Q3 |
| Symptom-to-name gap | REF-050 names the `mismatch` state; the question describes green LEDs | Q6 |
| Not in corpus | No load balancer document exists | Q7 |

The near-miss trap is the one the chapter is built around. It
reproduces a retrieval failure from a production system: a user asked
about one node and got a near-identical one, because the identifying
detail had been chunked away from the procedure text. The chunks that
came back scored well on what they contained. What they were missing
was the thing that would have told them apart.

## Scoring note

Q7 has no correct chunk. Recall@3 for it is undefined, not zero.
Exclude it from the recall denominator and report it separately — it
measures whether the system can say "I don't have this," which is a
different property from whether it retrieves the right thing.
