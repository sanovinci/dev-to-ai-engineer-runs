# Ch 5 — Run A and Run B

Follow-ups to the 2026-08-30 baseline. Same model (`claude-opus-4-6`), same
corpus (sha256 `a639d380…`, re-verified), same SDK. Each run varies one thing.
Every config is recorded as the first line of its JSONL.

---

## Run A — remove the system-prompt confound

`--single-system workers --arms single`, two passes. The single arm gets the two
workers' system prompts concatenated verbatim, in `WORKERS` order, joined by one
space. Nothing else moves.

> You answer questions about product stock levels and prices. Use your tools.
> Report exactly what the tools returned. You answer questions from the network
> operations documents. Use your tool. Quote the passage you relied on. If the
> documents do not contain the answer, say so.

### Result: the Q4 caveat is the system prompt. The finding is dead.

| arm | system prompt | flags that ordering is absent from the corpus |
|---|---|---|
| single (baseline) | none | **0 / 2** |
| single (Run A) | workers', combined | **2 / 2** |
| orchestrator (baseline) | orchestrator's | 2 / 2 |

Run A pass 1:

> **Note:** The documents cover network change management procedures but do not
> contain a specific process for *ordering* hardware (e.g., procurement…

Run A pass 2:

> **However**, the documents returned cover *network change windows* (for device
> changes), not a specific procurement or hardware-ordering process.

A single agent told to say when the documents do not contain the answer says so,
exactly as the orchestrator does. **The Q4 difference is not evidence about
splitting and the chapter must not use it as such.** It is evidence that one
sentence in a system prompt changes whether an agent admits a gap — which is a
real finding, and it belongs to whichever chapter owns prompt instructions, not
to Ch 5's architecture argument.

### Cost of the added system prompt

**+54 tokens**, identical on every prompt (748 → 802 on Q1, 753 → 807 on Q2, and
so on). Step counts were unchanged except Q5, which went 4 → 2 on pass 2 — the
nondeterminism already recorded, not an effect of the prompt.

### What the system prompt did NOT fix

Q5 stayed inverted in **4 of 4** single-arm runs, with and without the prompt.
The instruction "if the documents do not contain the answer, say so" cannot fire
here, because the documents *do* contain the answer — retrieval handed the model
a different, confidently-worded passage instead. **Absence is detectable from
inside the context; wrong retrieval is not.** That distinction is worth the
chapter's space.

---

## Run B — does retrieving the right chunk produce the right answer?

`--only-prompt 5 --arms single --chunk-size 1000`. One axis: the chunker.

### Result: yes. The answer flips, and it flips to verbatim-correct.

`chunk_fixed(1000, 50)`, k=3:

> **⚠️ No — do not reseat a line card on a core router.** According to
> **MOP-021** … *"If the replacement card does not reach `ok` state within
> fifteen minutes, **do not reseat**. Reseating on this platform can reset the
> fabric. Reinstall the original card and escalate."*
>
> So reseating is prohibited on the core router platform (CR-9000) because it
> risks resetting the switching fabric… 1. Reinstall the **original** card.
> 2. **Escalate** the issue per the incident-escalation procedures.

Against `chunk_fixed(500, 50)`, k=3, same question, same everything else:

> 3. **Rollback:** If the replacement card doesn't reach "ok" within **ten
> minutes**, you may **reseat it once**.

**A chunk size chosen for an unrelated reason decided whether the agent told you
to do the thing that resets the fabric.** Ch 5 uses 500 because it is the
chunker Ch 4 prints verbatim. That is a defensible reason and it is not a
retrieval reason.

### Run B′ — the control that rules out "just retrieve more"

`--k 4` at chunk 500. If the flip were simply about getting more text into the
context, one more chunk should help. It did not: **still inverted**, at 2,021
retrieved characters. Run B succeeded at 3,014 characters, but Run B′ shows
volume alone is not the lever.

### The instrumentation gap this exposed, and the actual ranks

The first pass of Run B could not be explained, because the recorder logged tool
*names* and not tool *inputs*. **The model does not send the user's question to
`search_docs`.** It sent:

> `'Can I reseat a line card on a core router?'`

— dropping the spares half. `ch5_run.py` now records `tool_calls` (name and
input) on every call and a `tool_result` record with what each tool returned, so
retrieval is reproducible offline from the artifact. Ranks below use the query
the model actually wrote:

| chunker | correct rollback ("do not reseat") | wrong rollback ("reseat once", MOP-014, *edge*) | k | answer |
|---|---|---|---|---|
| `fixed_500` | chunk 12, **rank 5**, 0.360 | chunk 9, **rank 3**, 0.504 | 3 | inverted |
| `fixed_500` | chunk 12, rank 5 | chunk 9, rank 3 | **4** | still inverted |
| `fixed_1000` | chunk 5, **rank 2**, 0.314 | chunk 4, **rank 4**, 0.289 | 3 | **correct** |

At 500 the two rollbacks are ranked in the wrong order and the correct one needs
**k = 5**. At 1000 the order inverts and k=3 is enough. The retrieved text at
1000 contains "do not reseat", "fifteen", "reset the fabric" and "escalate", and
does **not** contain "reseat once"; at 500 it is exactly the reverse.

Note the ranks differ from a naive offline check using the full user question
(correct rollback ranks 4 at both sizes there). The query the model composes is
part of the pipeline and changes the ranking. That is a finding in itself.

### Mechanism — one hypothesis checked and rejected

The obvious explanation is that the bigger chunk keeps the rollback with its
`## MOP-021 — Line Card Replacement, Core Router` heading. **That is wrong, and
I checked it:** neither chunk contains "core router" or "MOP-021".

| | chunk_fixed(500) chunk 12 | chunk_fixed(1000) chunk 5 |
|---|---|---|
| chars | 5400–5900 | 4750–5750 |
| "do not reseat" | yes | yes |
| "core router" | **no** | **no** |
| "MOP-021" | **no** | **no** |
| "CR-9000" | yes | yes |

What differs is what the critical sentence is bundled *with*. At 1000 it sits
with MOP-021's pre-checks and the BGP drain procedure — a block of text that
matches "reseat a line card on a core router" strongly. At 500 it sits with the
`### Notes` section instead. The larger window co-locates the dangerous sentence
with the procedure it belongs to, and that is what lifts it from rank 5 to
rank 2. This is Ch 4's "structure beats size" finding pointed the other way:
here size bought structure, by accident.

---

## Artifacts

| file | what |
|---|---|
| `runs/ch5-runA-syscontrol-{1,2}.{jsonl,txt}` | Run A, two passes |
| `runs/ch5-runB-chunk1000.{jsonl,txt}` | Run B, first pass (before input logging) |
| `runs/ch5-runBprime-k4.{jsonl,txt}` | Run B′, first pass |
| `runs/ch5-runB-{baseline,chunk1000,k4}-logged.{jsonl,txt}` | all three Q5 configs with `tool_calls` and `tool_result` logged |

Every JSONL's first line is its config record.
