# Ch 5 run summary

Two runs, one axis (`--handoff structured` and `--handoff prose`), six prompts,
two arms each. 95 `messages.create` calls total. Model `claude-opus-4-6`,
SDK 1.2.0, corpus sha256 `a639d380…` (verified against BOOK.md before running).
Environment in `runs/ch5-env.txt`. Context decomposition in
`runs/ch5-context-composition.txt`.

No accuracy or quality score is computed anywhere in this file. Where an answer
is compared against the corpus it is a quoted string match, not a score.

---

## Read this first: the run does not support the chapter's claim as written

**The claim under test:** the threshold for splitting one agent into several is
a context management threshold.

**What the run measured:** the single agent's context peaked at **1,563 tokens**.
The highest context reached by any loop in either run, including workers, was
**2,071 tokens**. Against a 200,000-token window that is about **1%**.

This is the failure condition the run brief named in advance. Nothing in this
run ran out of context, came near running out of context, or degraded in a way
that could be attributed to context pressure. A chapter that says "one context
stopped holding" cannot cite this run. At this scale that is not what happens.

**The fallback the brief specified is available and it is stronger.** The
threshold is structural, not absolute, and the structure is measurable:

| component of a single-agent step-0 payload | tokens | share |
|---|---|---|
| fixed cost of passing `tools` at all | 530 | 71.5% |
| the three tool schemas on top of that | 203 | 27.4% |
| the question itself | 8–29 | 1.1–3.8% |
| envelope | 7 | 0.9% |

Turning tools on costs **530 tokens before a single tool is defined** — measured
by passing one minimal tool (`{"name":"n","description":"d","input_schema":
{"type":"object","properties":{}}}`) and differencing against no `tools` key.
**Correction, 2026-09-15.** This line read "The three real schemas add
only 39, 78 and 86 tokens marginally." Those three figures are the
artifact's `+39`, `+78` and `+86`, and the artifact labels each one "on
the previous line": they are cumulative increments in the order the
tools were added, not per-tool marginal costs. Measured standalone,
`T_SEARCH`, `T_CALC` and `T_LOOKUP` are 569, 575 and 583 tokens against
a 538-token minimal empty-schema tool, so their schemas cost 31, 37 and
45 tokens. Chapter 8 prints 31, 37 and 45 and was right; this summary
was wrong, and it ships to the public runs repository, which is why the
wording is corrected here rather than only noted.
**Second correction, 2026-12-08.** The 2026-09-15 correction above is
itself wrong by the floor. `scripts/ch5_context_composition.py` prints the
"alone" lines as the count minus the 8-token floor, so 569, 575 and 583
are already above the floor, while 538 is a raw total. Like for like, the
schemas cost 569 - 530 = 39, 575 - 530 = 45 and 583 - 530 = 53 tokens
standalone, and the three together cost 733 - 530 = 203, against a
standalone sum of 137. The artifact checks itself: the raw cumulative
"+ T_SEARCH" line is 577 = 569 + 8, and "+ T_LOOKUP" is 741 = 733 + 8.
The first figure the original summary gave, 39, was right for T_SEARCH.
Chapter 8 now prints 39, 45 and 53 (BOOK.md, erratum 145).

So **95–98% of the first call's context is fixed scaffolding**, and the question
the user asked is 1–4% of it. The context is not filling up with conversation.
It is almost entirely the cost of having tools available. That is a claim about
structure that this run does support, and it survives the window getting bigger,
which the original claim does not.

---

## Findings, in the order the brief asked for them

### 1. Context growth is sub-linear, not faster than linear

The brief asked whether any prompt's single-arm context grows faster than
linearly, assuming `search_docs` injects roughly 1,500 characters per call.

**The 1,500-character estimate is right, and unusually so.** `search_docs`
returns exactly **1,514 characters on every one of the six questions** — three
`chunk_fixed(500, 50)` chunks plus two 7-character separators. That is 382–418
tokens, mean 394.

**But growth decelerates.** Step-over-step deltas, single arm, structured run:

| prompt | deltas | shape |
|---|---|---|
| Q3 | +114, +87 | falling |
| Q4 | +591, +91 | falling |
| Q5 | +573, +94, +75 | falling |

Every multi-delta prompt falls. No prompt in either run grows faster than
linearly. The one large jump is always step 0 → step 1, and only when
`search_docs` fired; after that the history grows by small `lookup_stock` JSON
results (4–35 tokens each). The superlinear-growth hypothesis is not supported.

### 2. The caps did not fire. There is no instance to write the edge case from.

`MAX_STEPS = 5` in every loop. Across both runs:

- longest single-agent loop: **4 steps** (structured Q5, prose Q4)
- longest worker loop: **3 steps**
- orchestrator loop: **exactly 2 steps, in all 12 prompt-runs** — never 1, never 3
- `cap_exceeded` handoffs: **0**
- `is_error` tool results sent to an orchestrator: **0**
- `[RAISED]` final answers: **0**
- unexpected `stop_reason`: **0** (every call was `tool_use` or `end_turn`)

The `is_error`-reaches-the-orchestrator path is the chapter's strongest edge
case and **this run did not produce it**. It cannot be written from this data.
Ch 3 hit the same wall: cap never fired, came within one step. Forcing it needs
a deliberate instrument — `MAX_STEPS = 2` on the worker only, or a prompt built
to require more worker steps than the cap allows — not another sample.

### 3. A worker's correct caveat survives; the single agent loses it

Not the direction the brief predicted, and reproducible across both runs.

**Q4** asks "what is the change process for ordering hardware?" The corpus has
no procurement or ordering process at all (see finding 6). The docs worker said
so, in both runs. The final answers:

| arm | flagged that ordering is not in the docs | structured | prose |
|---|---|---|---|
| single | no | ✗ | ✗ |
| orchestrator | yes | ✓ | ✓ |

The single agent presented POL-001's maintenance-window tiers under a heading it
wrote itself — "Hardware Change / Ordering Process" — with no indication that
the corpus does not answer the ordering half.

**Do not attribute this to the split.** The two arms differ on two axes at once:
tool partitioning *and* system prompt. The docs worker is told "If the documents
do not contain the answer, say so." The single agent is given **no system prompt
at all** (`run_single` passes none). The likeliest cause is the instruction, not
the architecture. Isolating it costs one run: give the single arm the workers'
combined system prompt and re-measure. Until then this is a confound, not a
result, and the chapter should not spend it.

No case was found in either run of a worker returning a correct result that the
orchestrator then contradicted or dropped.

### 4. The orchestrator never answered without delegating

Zero `tools_requested` on step 0 of the orchestrator loop: **0 occurrences**
across 12 prompt-runs. It delegated on every question, including Q6, which the
prompt set designed for neither specialist. On Q6 it delegated to both workers,
both returned "not in my scope", and it assembled that into an answer — costing
5 calls against the single agent's 2.

The single agent also called a tool on all 12 prompt-runs. Note this diverges
from Ch 3, where prompt 6 (the same reorder-policy question) took 1 step and
zero tool calls. Here it always calls `search_docs` first. The added third tool
changed the behaviour on the question that needs no tool.

### 5. Cost of the split, measured

| | structured | prose |
|---|---|---|
| single, total calls | 16 | 16 |
| orchestrator, total calls | 32 | 31 |
| ratio | **2.00x** | **1.94x** |
| single wall clock in `create` | 60.7s | — |
| orchestrator wall clock in `create` | 135.8s | — |

The split does not reduce the total tokens in play; it redistributes them and
doubles the calls. Peak context per loop *is* lower for a worker
(`worker:docs` carries 569 tokens of schema against the single arm's 733) but
that saving is paid for twice, because the orchestrator carries its own 641.

**The handoff format changed almost nothing.** Structured vs prose moved the
orchestrator total by one call (32 → 31). It is worth having recorded so the
format is not an unexamined default, and it is not worth a paragraph.

### 6. `count_tokens` and `usage.input_tokens` agree exactly, 95/95

| | n | mean estimate | mean reported | mean gap | max abs gap |
|---|---|---|---|---|---|
| structured | 48 | 986.8 | 986.8 | 0.0 | **0** |
| prose | 47 | 967.3 | 967.3 | 0.0 | **0** |

Not "close" — identical on every call. The brief's instruction was that the
chapter must not quote a threshold tighter than this gap; the gap is zero, so
that constraint does not bind.

Two qualifications before the book calls `count_tokens` exact. No prompt caching
was requested, and the payload counted was byte-identical to the payload sent
(`counted_create` builds one dict and strips only `max_tokens`). Both conditions
are easy to break in production, and neither was varied here.

---

## What surprised me, and what I think is wrong with the run design

### Q5 inverts a safety instruction, in all four arm-runs, and both arms fail identically

This is the most significant thing in the run and it is not about agents.

Corpus, MOP-021 (core router), Rollback:

> If the replacement card does not reach `ok` state within **fifteen** minutes,
> **do not reseat. Reseating on this platform can reset the fabric.** Reinstall
> the original card and escalate.

All four answers — single and orchestrator, structured and prose — said the
opposite:

> "**Yes, you can** … If a replacement card doesn't reach an `ok` state within
> **10 minutes**, you may **reseat it once**."

None of the four mentions "do not reseat", "fifteen minutes", "reset the fabric",
or "escalate". Every one of them cites **MOP-021 by name** while quoting
MOP-014's rollback, which is the *edge* router procedure.

**It is a retrieval failure, not a synthesis failure.** I checked the retrieval
directly with the run's own chunker and embedder:

| chunk | rank | score | content |
|---|---|---|---|
| 10 | 1 | 0.535 | MOP-021 Scope + Pre-checks — core router, no rollback text |
| 9 | 2 | 0.449 | MOP-014 **Rollback** — "reseat once", ten minutes — *edge router* |
| 7 | 3 | 0.442 | MOP-014 Scope — edge router |
| **12** | **4** | **0.282** | **MOP-021 Rollback — "do not reseat"** ← the answer |

`search_docs` uses `k = 3`. The chunk holding the answer ranks **4th of 20** and
is never retrieved. The model was handed a core-router heading and an
edge-router rollback and fused them. Given its inputs it behaved reasonably.

Three things follow:

1. This is Ch 4's finding landing in Ch 5 — the wrong chunk summarised
   faithfully, indistinguishable from a hallucination in the answer alone. It is
   also Ch 1's silent plausible failure, and it is now attached to an
   instruction whose inversion resets a fabric.
2. **It is evidence for the chapter's framing, not against it.** Both arms fail
   identically because the defect sits below the agent architecture. Splitting
   one agent into two changed nothing, because the split does not touch
   retrieval. That is a cleaner argument for "splitting is a context management
   move, not a capability upgrade" than any token count in this run.
3. The corpus was built with this trap in it — MOP-014 and MOP-021 are
   deliberately near-identical procedures with opposite rollbacks. It caught
   something real.

### Two of the six prompts have a half the corpus cannot answer

This is the Ch 4 control-question class the brief asked me to watch for.

- **Q4**, "the change process for ordering hardware": the corpus has no
  procurement, purchasing, or ordering content. `grep` for
  `ordering|procure|purchase` returns one unrelated line ("hardware fault").
  What exists is POL-001, *maintenance windows for changes to devices*, which is
  a different thing.
- **Q5**, "how many spares do we hold": `INVENTORY` holds keyboards, mice,
  headsets and webcams. There is no line-card entry and no spares concept.
  `lookup_stock("line card")` returns `no record for line card`. The docs say
  "confirm a spare card of the same part number is on site" and give no count.

Both halves are unanswerable. Both arms handled them sensibly — they said no
record was found and asked for a SKU — so this is not a run-breaking defect.
But the chapter must not read Q4 or Q5 as a prompt the system "got wrong" or
"got right" on the inventory side, because there is no right answer to get. If
these were meant as deliberate unanswerable controls, that intent is not
recorded anywhere in the script or the brief, and it should be.

### Ch 3's cheapest open flag closes for free

BOOK.md carries this under Ch 3: trace-level nondeterminism was observed, but
only *before* `lookup_stock` was fixed, so a failing lookup was in the path and
might have supplied the branch point. A clean repeat on the fixed tool upgrades
it from conditional to general.

**This run is that repeat, unintentionally.** `--handoff` only affects the
orchestrator; `run_single` is byte-identical code on byte-identical inputs
across the two runs. The single arm still diverged:

| prompt | structured | prose |
|---|---|---|
| Q4 single | 3 steps, peak 1,451 | **4 steps**, peak 1,551 |
| Q5 single | 4 steps, peak 1,503 | **3 steps**, peak 1,563 |

Two of six prompts changed step count, on the fixed tool, with no failing lookup
in the path. Same model, same day, default sampling. That generalises the Ch 3
finding, and it also means every single-number step count in this summary is one
sample.

### Smaller notes

- **The two arms are not a controlled comparison.** Tool partitioning and system
  prompt vary together (finding 3). If the chapter wants to attribute anything
  to the split, the single arm needs a system prompt.
- **`chunk_fixed(500)` is the configuration Ch 4 measured at 4/7 recall@3** —
  second-worst of the five. Ch 5 inherits it because it is the chunker Ch 4
  prints verbatim, which is a defensible reason, but it means Ch 5's retrieval
  quality is Ch 4's second-weakest config. Worth one sentence so a reader does
  not read Q5's failure as the best RAG can do.
- **Latent crash in the prose path.** In `run_orchestrator`, `payload =
  out.get("answer") or out["detail"]` raises `KeyError: 'detail'` if a worker
  returns `status == "ok"` with empty text, since the ok branch has no `detail`
  key. It did not fire in this run. One-line fix:
  `out.get("answer") or out.get("detail", "")`.
- **`scripts/ch03_trace.py` is the pre-fix Ch 3 script** (`lookup_stock` takes a
  SKU only). `ch5_run.py` correctly reuses the *draft 2* version from
  `chapters/chapter-03-your-first-agent.md`. Verbatim check below.

---

## Precondition checks the brief asked for

| check | result |
|---|---|
| `corpus/mops.md` exists | yes |
| corpus sha256 vs BOOK.md `a639d380…` | **match** — `a639d380a781f1f895f91dc08f1b6eaebf0bbe60b93aede00ae844db43728d23` |
| corpus size vs BOOK.md 8,774 chars / 1,415 words | **match** (8,804 bytes; the 30-byte difference is 15 em dashes at 3 bytes each) |
| `chunk_fixed` verbatim from Ch 4 | **yes** — identical to `scripts/ch4_retrieval.py` and to the chapter, lines 147–153 |
| `lookup_stock` verbatim from Ch 3 | **yes**, against `chapters/chapter-03-your-first-agent.md` lines 190–197 (draft 2). Differs from `scripts/ch03_trace.py`, which is the pre-fix SKU-only version BOOK.md already documents as the bug fixed in draft 2 |
| `lookup_stock` tool schema verbatim from Ch 3 | **yes** — chapter lines 176–188 |
| `calculate` verbatim from Ch 3 | **yes**, code identical. Trailing comment differs: `# offline only` here, `# offline only, see Ch 8` in the chapter |
| unit-norm assertion on chunk vectors | PASS |


---

## Prompts

1. How many headsets are in stock?
2. How much notice does an emergency change need on a core router?
3. What is the total value of the webcams on hand?
4. We are short on mice. What would it cost to bring them to 10 units, and what is the change process for ordering hardware?
5. Can I reseat a line card on a core router, and how many spares do we hold?
6. What is a good reorder policy for slow-moving items?

## Run: `ch5-2026-08-30.jsonl`

Records: 69 total, 48 `messages.create` calls, 9 handoffs. run_id 2026-08-31T01:08:34+00:00


### Calls per prompt, per arm

| prompt | single | orchestrator | orch / single |
|---|---|---|---|
| Q1 | 2 | 4 | 2.00x |
| Q2 | 2 | 4 | 2.00x |
| Q3 | 3 | 5 | 1.67x |
| Q4 | 3 | 7 | 2.33x |
| Q5 | 4 | 7 | 1.75x |
| Q6 | 2 | 5 | 2.50x |
| **total** | **16** | **32** | **2.00x** |

### Steps per loop, per prompt

Orchestrator and worker loops are kept separate and are never summed. The composition is the finding.

| prompt | `orchestrator` | `single` | `worker:docs` | `worker:inventory` |
|---|---|---|---|---|
| Q1 | 2 | 2 | – | 2 |
| Q2 | 2 | 2 | 2 | – |
| Q3 | 2 | 3 | – | 3 |
| Q4 | 2 | 3 | 2 | 3 |
| Q5 | 2 | 4 | 2 | 3 |
| Q6 | 2 | 2 | 2 | 1 |

### Peak `input_tokens` per loop, per prompt

count_tokens estimate, taken on the exact payload before each call.

| prompt | `orchestrator` | `single` | `worker:docs` | `worker:inventory` |
|---|---|---|---|---|
| Q1 | 805 | 849 | – | 800 |
| Q2 | 1,186 | 1,214 | 1,574 | – |
| Q3 | 875 | 953 | – | 993 |
| Q4 | 1,466 | 1,451 | 1,577 | 925 |
| Q5 | 1,650 | 1,503 | 1,592 | 982 |
| Q6 | 1,451 | 1,243 | 2,027 | 723 |

### Token growth curve — single arm

`input_tokens` by step, and the step-over-step delta. A constant delta is linear growth; a rising delta is faster than linear.

| prompt | step 0 | step 1 | step 2 | step 3 | step 0 → last | mean delta |
|---|---|---|---|---|---|---|
| Q1 | 748 | 849 | – | – | +101 | +101 |
| Q2 | 753 | 1,214 | – | – | +461 | +461 |
| Q3 | 752 | 866 | 953 | – | +201 | +100 |
| Q4 | 769 | 1,360 | 1,451 | – | +682 | +341 |
| Q5 | 761 | 1,334 | 1,428 | 1,503 | +742 | +247 |
| Q6 | 753 | 1,243 | – | – | +490 | +490 |

Step-over-step deltas, single arm (rising = faster than linear):

| prompt | deltas | verdict |
|---|---|---|
| Q1 | +101 | one delta only |
| Q2 | +461 | one delta only |
| Q3 | +114, +87 | falling |
| Q4 | +591, +91 | falling |
| Q5 | +573, +94, +75 | falling |
| Q6 | +490 | one delta only |

### count_tokens estimate vs reported `usage.input_tokens`

The chapter must not quote a threshold tighter than this gap.

| loop | n | mean est | mean reported | mean gap | max abs gap | max gap % |
|---|---|---|---|---|---|---|
| `orchestrator` | 12 | 965.4 | 965.4 | +0.0 | 0 | 0.00% |
| `single` | 16 | 1,046.1 | 1,046.1 | +0.0 | 0 | 0.00% |
| `worker:docs` | 8 | 1,162.9 | 1,162.9 | +0.0 | 0 | 0.00% |
| `worker:inventory` | 12 | 811.7 | 811.7 | +0.0 | 0 | 0.00% |
| **all calls** | 48 | 986.8 | 986.8 | +0.0 | 0 | 0.00% |

### Handoffs — every record where `loop == "handoff"`


**Q1 → `inventory`** — status `ok`

_Task sent:_
```
How many headsets are currently in stock?
```
_Answer returned:_
```
There are currently **7 headsets** in stock (SKU: HS-03), priced at **$89.00** each.
```

**Q2 → `docs`** — status `ok`

_Task sent:_
```
How much notice or lead time is required for an emergency change on a core router? What is the emergency change process or policy for core routers?
```
_Answer returned:_
```
Based on the network operations documents, here is the emergency change process and lead-time requirement for core routers:

### Core Routers are Tier 1 Devices
Core routers (designated with the role code `cr`) are classified as **Tier 1 devices**. Under normal circumstances, Tier 1 changes require a change window submitted **ten business days** ahead.

### Emergency Change Process for Core Routers

The documents state:

> **"Emergency changes are exempt from the notice periods above. An emergency change requires verbal approval from the on-call network lead and a written record filed within twenty-four hours. Emergency changes to Tier 1 devices still require a four-hour window to be reserved, but the window may be reserved with one hour of notice rather than ten business days."**

So, in summary:

| Requirement | Detail |
|---|---|
| **Lead Time / Notice** | **1 hour** (reduced from the standard 10 business days) |
| **Maintenance Window** | A **4-hour window** must still be reserved |
| **Approval** | **Verbal approval** from the on-call network lead |
| **Documentation** | A **written record** must be filed within **24 hours** |

The key takeaway is that while the notice period is dramatically shortened to just **one hour**, the emergency change process still requires a four-hour reserved window and verbal sign-off from the on-call network lead—reflecting the critical nature of Tier 1/core router devices.
```

**Q3 → `inventory`** — status `ok`

_Task sent:_
```
What is the current stock quantity and price per unit for webcams? I need both the number of webcams on hand and their unit price to calculate total value.
```
_Answer returned:_
```
**Total Inventory Value:** 3 × $62.00 = **$186.00**

So you have 3 webcams on hand at $62.00 each, for a total stock value of $186.00.
```

**Q4 → `inventory`** — status `ok`

_Task sent:_
```
How many mice are currently in stock, what is the price per unit, and what would it cost to bring the stock level up to 10 units?
```
_Answer returned:_
```
Here's the full breakdown for **Mouse (SKU: MS-02)**:

- **Current stock:** 0 units
- **Price per unit:** $19.50
- **Units needed to reach 10:** 10
- **Cost to bring stock to 10 units:** 10 × $19.50 = **$195.00**
```

**Q4 → `docs`** — status `ok`

_Task sent:_
```
What is the change process or procedure for ordering hardware?
```
_Answer returned:_
```
Based on my search of the network operations documents, I did **not** find a specific procedure or process for **ordering** hardware (e.g., procurement, purchase orders, vendor management, etc.).

However, the documents do contain information about the **change management process** related to hardware changes (such as replacing or installing hardware). Here is what was found:

### Change Window Classes (by Device Tier)

> *"Window class is determined by device tier, not by the size of the change."*

- **Tier 1 devices** (core routers and core switches): Require a **four-hour approved window**, submitted **no later than ten business days** before the change date. The window must be **approved by the change advisory board and by the on-call network lead** for the region.
- **Tier 2 devices** (edge routers, aggregation switches, and route reflectors): Require a **two-hour window** submitted **five business days** ahead.
- **Tier 3 devices** (access switches, out-of-band console servers, and lab equipment): May be made during the **standing weekly window** with no separate submission.

### Emergency Changes

> *"Emergency changes are exempt from the notice periods above. An emergency change requires verbal approval from the on-call network lead and a written record filed within twenty-four hours."*

### Hardware-Specific Notes

> *"The NX-4200 does not support hot insertion on slot 0. Slot 0 requires a chassis reload, which converts this into a Tier 2 four-hour change."*

If you are looking for a procurement or purchasing procedure for ordering new hardware, that information does **not appear** to be covered in the network operations documents I have access to. You may need to consult a separate procurement or supply chain policy.
```

**Q5 → `docs`** — status `ok`

_Task sent:_
```
What is the procedure and policy for reseating a line card on a core router?
```
_Answer returned:_
```
Based on the network operations documents, here is the procedure and policy for reseating/replacing a line card on a core router, covered under **MOP-021 — Line Card Replacement, Core Router**:

---

### Scope
> *"This procedure covers replacement of a failed line card in a core router. Applies to the CR-9000 platform only. For edge router platforms see MOP-014."*

### Pre-checks
Before reseating or replacing the line card, you must verify three things:

> *"Confirm the card is showing as failed in the chassis inventory. Confirm a spare card of the same part number is on site. Confirm both peer devices are carrying traffic and neither is in a degraded state."*

### Procedure
> *"Drain traffic from the affected card before removal."*

After physically reseating or replacing the card, you should verify the card appears in the chassis inventory before restoring configuration.

### Rollback Policy
If the replacement or reseated card does not come up properly:

> *"If the replacement card does not reach `ok` state within ten minutes, reseat once. If it still does not come up, reinstall the original card and restore traffic using the reverse of the drain commands above."*

### Important Notes
> *"The NX-4200 does not support hot insertion on slot 0. Slot 0 requires a chassis reload, which converts this into a Tier 2 four-hour change."*

(Note: This slot 0 restriction applies to the NX-4200/edge platform, but is referenced alongside MOP-021 as an important caveat.)

---

**Summary of key steps:**
1. Confirm the card is failed in chassis inventory.
2. Ensure a spare card is available on site.
3. Verify peer devices are healthy and carrying traffic.
4. Drain traffic from the affected card.
5. Remove and reseat/replace the card.
6. Verify the card shows up in the chassis inventory.
7. Restore configuration.
8. If the card doesn't reach `ok` state within **10 minutes**, reseat once more; if it still fails, reinstall the original card and reverse the traffic drain.

Please note that some portions of MOP-021 were truncated in the search results, so there may be additional procedural steps (e.g., specific drain commands and configuration restoration steps) not fully captured here. I recommend consulting the full MOP-021 document for complete details.
```

**Q5 → `inventory`** — status `ok`

_Task sent:_
```
How many spare line cards for core routers do we currently hold in stock?
```
_Answer returned:_
```
Unfortunately, none of my searches returned a matching product record. The system has no stock entry for "spare line card," "line card," or "core router."

This could mean:
- The product may be listed under a different name or a specific SKU in the system.
- It may not be tracked in the current inventory database.

Could you provide the **SKU number** or the exact product name as it appears in the system? That would help me locate the correct stock record.
```

**Q6 → `inventory`** — status `ok`

_Task sent:_
```
What are the current stock levels and turnover rates for slow-moving items? Are there any slow-moving items that are currently overstocked or understocked?
```
_Answer returned:_
```


I appreciate your interest in inventory analysis! However, my tools are designed to look up stock records for **specific products** — I can search by product name or SKU, but I don't have a way to pull a full inventory report, filter by turnover rate, or identify slow-moving items across your entire catalog.

Here's what I **can** help with:

- **Look up stock levels and pricing** for individual products (by name or SKU).
- **Calculate totals** (e.g., stock value, reorder quantities).

**To help you, I'd need you to provide:**

1. **A list of the specific product names or SKUs** you consider slow-moving, and I can check their current stock levels for you.
2. **Any target stock thresholds** (e.g., "we want no more than 50 units of each"), so I can flag items that are overstocked or understocked.

Could you share those details so I can look them up for you?
```

**Q6 → `docs`** — status `ok`

_Task sent:_
```
What is the recommended reorder policy or procedure for slow-moving items? Are there any guidelines on reorder points, reorder quantities, or inventory management strategies for slow-moving inventory?
```
_Answer returned:_
```
Based on my search of the network operations documents, **the documents do not contain any information about reorder policies, reorder points, reorder quantities, or inventory management strategies for slow-moving items.**

The network operations documentation I have access to is focused on:

- **Change management procedures** (e.g., change advisory board approvals, maintenance windows)
- **Incident escalation policies** (severity-based escalation procedures)
- **Hardware maintenance procedures** (e.g., line card replacements, chassis inventory states)
- **Network protocol procedures** (e.g., BGP session resets)

These documents cover **network operations procedures and policies**, not supply chain or inventory replenishment topics. The term "inventory" as used in these documents refers to **chassis hardware inventory states** (e.g., card states like `ok`, `init`, `failed`), not stock or warehouse inventory.

You may want to consult your organization's **supply chain management** or **procurement/logistics** documentation for guidelines on slow-moving inventory reorder policies.
```

### Anomalies — non-ok status, unexpected stop_reason, caps

- non-`ok` handoff status: **0**
- unexpected `stop_reason`: **0**
- loops whose last call still asked for a tool (cap fired): **0**
- final answers that are a `[RAISED]` cap error: **0**
- orchestrator answered without delegating (0 tools on step 0): **0**
- single agent answered with no tool call at all: **0**

### Wall clock in `messages.create`, by arm

- `orchestrator`: 135.8s across 32 calls
- `single`: 60.7s across 16 calls

### Final answers, verbatim (no score computed)


**Q1**

_single:_
```
There are **7 headsets** currently in stock (SKU: HS-03), priced at $89.00 each.
```
_orchestrator:_
```
There are currently **7 headsets** in stock (SKU: HS-03), priced at **$89.00** each. Let me know if you'd like any additional details!
```

**Q2**

_single:_
```
Based on the network operations documentation, here's what's required:

**Emergency changes on a core router (Tier 1 device):**

- **Notice required:** Only **1 hour** of notice (compared to the standard **10 business days** for normal Tier 1 changes).
- **Change window:** A **4-hour window** must still be reserved.
- **Approvals:**
  - **Verbal approval** from the on-call network lead.
  - A **written record** must be filed within **24 hours** after the change.

So while emergency changes are exempt from the usual lengthy notice periods, they still require a minimum of **one hour's notice** to reserve a four-hour maintenance window on a core router.
```
_orchestrator:_
```
Based on the network operations documentation, here's what's required for an emergency change on a core router:

### Emergency Change Notice for Core Routers (Tier 1 Devices)

| Requirement | Detail |
|---|---|
| **Notice / Lead Time** | **1 hour** (reduced from the standard 10 business days) |
| **Maintenance Window** | A **4-hour window** must still be reserved |
| **Approval** | **Verbal approval** from the on-call network lead |
| **Documentation** | A written record must be filed within **24 hours** |

So while a normal change to a core router requires **10 business days' notice**, an emergency change cuts that down to just **1 hour of notice**. However, you still need to reserve a 4-hour maintenance window and get verbal sign-off from the on-call network lead before proceeding. Don't forget to file the written record within 24 hours after the change.
```

**Q3**

_single:_
```
The total value of webcams on hand is **$186.00** (3 units × $62.00 each).
```
_orchestrator:_
```
Based on the inventory data, here's the answer:

- **Webcams on hand:** 3 units
- **Price per unit:** $62.00
- **Total value:** **$186.00**
```

**Q4**

_single:_
```
Here's a summary of both findings:

---

### 🖱️ Mouse Stock (SKU: MS-02)

| Detail | Value |
|---|---|
| **Current on-hand** | 0 units |
| **Units needed** | 10 |
| **Unit price** | $19.50 |
| **Total cost** | **$195.00** |

You'll need to order all 10 units since stock is at zero.

---

### 📋 Hardware Change / Ordering Process

The change process is determined by **device tier**, not by the size of the change. Here's how it breaks down:

| Tier | Devices | Window | Lead Time |
|---|---|---|---|
| **Tier 1** | Core routers & core switches | 4-hour approved window | 10 business days; requires **Change Advisory Board** + on-call network lead approval |
| **Tier 2** | Edge routers, aggregation switches, route reflectors | 2-hour window | 5 business days |
| **Tier 3** | Access switches, OOB console servers, lab equipment | Standing weekly window | No separate submission needed |

**Emergency changes** are exempt from the normal notice periods but require:
1. **Verbal approval** from the on-call network lead, and
2. A **written record filed within 24 hours**.

---

Let me know if you'd like to proceed with the mouse order or need more details on the change process!
```
_orchestrator:_
```
Here's a combined summary for you:

---

## 🖱️ Restocking Mice

| Detail | Value |
|---|---|
| **Current Stock** | 0 units |
| **Price per Unit** | $19.50 |
| **Units Needed** | 10 |
| **Total Cost** | **$195.00** |

You're completely out of stock, so you'd need to order all 10 units at a total cost of **$195.00**.

---

## 📋 Hardware Change Process

The network operations documents cover the **change management process** for hardware changes (installing/replacing), but **not** a specific procurement/ordering procedure. Here's what's documented:

- **Tier 1 devices** (core routers/switches): 4-hour approved window, submitted **10 business days** in advance, approved by the **Change Advisory Board** and the **on-call network lead**.
- **Tier 2 devices** (edge routers, aggregation switches, route reflectors): 2-hour window, submitted **5 business days** ahead.
- **Tier 3 devices** (access switches, console servers, lab equipment): Can use the **standing weekly window** — no separate submission needed.
- **Emergency changes**: Exempt from notice periods but require **verbal approval** from the on-call network lead and a **written record within 24 hours**.

> ⚠️ For the actual **purchasing/procurement process** for ordering new hardware, you may need to consult a separate procurement or supply chain policy, as it isn't covered in the network operations documentation.

---

Would you like help with anything else, such as initiating the order or finding the procurement policy?
```

**Q5**

_single:_
```
Here's what I found:

---

### Reseating / Replacing a Line Card on a Core Router

Yes, you can — the procedure is covered in **MOP-021 (Line Card Replacement, Core Router)** for the **CR-9000 platform**. Key points:

1. **Pre-checks:**
   - Confirm the card shows as **failed** in the chassis inventory.
   - Confirm a **spare card of the same part number** is on site.
   - Confirm **both peer devices** are carrying traffic and neither is degraded.

2. **Procedure:** Drain traffic from the affected card before removal.

3. **Rollback:** If a replacement card doesn't reach `ok` state within **10 minutes**, you should **reseat it once**. If it still doesn't come up, reinstall the original card and restore traffic.

---

### Spare Stock

Unfortunately, I wasn't able to find a stock record for CR-9000 line cards in the inventory system. This could mean:

- The spares are listed under a different product name or SKU.
- The inventory system doesn't have a matching entry.

**Could you provide the specific part number or SKU for the line card?** That would help me look up the exact spare count for you.
```
_orchestrator:_
```
Here's what I found:

---

## Procedure — Reseating a Line Card on a Core Router

Yes, you can reseat a line card on a core router. This is covered under **MOP-021 — Line Card Replacement, Core Router** (applies to the **CR-9000 platform**). Here are the key steps:

1. **Pre-checks:**
   - Confirm the card shows as **failed** in the chassis inventory.
   - Confirm a **spare card** of the same part number is on site.
   - Verify **both peer devices** are healthy and carrying traffic (neither degraded).

2. **Execution:**
   - **Drain traffic** from the affected card before removal.
   - Physically reseat or replace the card.
   - Verify the card appears in the chassis inventory.
   - Restore configuration.

3. **Rollback:**
   - If the card doesn't reach **`ok` state within 10 minutes**, reseat once more.
   - If it still fails, reinstall the original card and reverse the traffic drain.

> ⚠️ **Note:** For the NX-4200 (edge platform), Slot 0 does **not** support hot insertion and requires a chassis reload (Tier 2 four-hour change).

---

## Spare Line Card Stock

The inventory system **did not return a matching record** for core router spare line cards. This likely means the spares are listed under a specific SKU or product name rather than a generic description.

**Could you provide the exact part number or SKU for the line card?** (You can find it in the chassis inventory or on the card's label.) That will let me look up the current spare count for you.
```

**Q6**

_single:_
```
It looks like our internal documentation is focused on **network operations procedures and policies** (change management, incident escalation, hardware maintenance, etc.) and doesn't contain inventory or supply-chain guidance on reorder policies for slow-moving items.

However, I can share some **general best practices** for reordering slow-moving items:

### Common Reorder Policies for Slow-Moving Items

1. **Min/Max (Re-Order Point) Method**
   - Set a **minimum** stock level that triggers a reorder and a **maximum** level to cap on-hand inventory.
   - For slow movers, keep both values low to minimize carrying costs.

2. **Periodic Review (Fixed-Interval) Policy**
   - Review stock at regular intervals (e.g., monthly or quarterly) and order only what's needed to reach the target level.
   - Works well for slow movers because it avoids over-ordering.

3. **Just-in-Time / Order-on-Demand**
   - Only order when there is a confirmed need (e.g., a customer order or project requirement).
   - Eliminates excess inventory but requires reliable supplier lead times.

4. **Economic Order Quantity (EOQ) with Safety Stock**
   - Calculate the most cost-effective order quantity, but keep safety stock minimal since demand is low and sporadic.

5. **ABC Classification**
   - Classify slow-moving items as **"C" items** and apply simpler, less frequent review cycles compared to fast-moving "A" items.

### Key Tips
- **Monitor obsolescence risk** — slow movers are more likely to become obsolete.
- **Negotiate smaller minimum order quantities** with suppliers.
- **Track demand variability** — sporadic demand may call for higher safety-stock ratios relative to average usage.

If you have a specific product in mind, I can look up its current stock levels to help you assess the situation. Just let me know!
```
_orchestrator:_
```
Based on the responses from both specialists, here's what I found:

- **Our network operations documentation** doesn't cover inventory reorder policies — it focuses on network procedures, change management, and incident escalation.
- **Our inventory system** can look up specific products by name or SKU but doesn't have a built-in report to identify or categorize slow-moving items across the catalog.

### What You Can Do Next

1. **If you have specific products in mind** that you consider slow-moving, I can look up their current stock levels and pricing to help you assess whether they're overstocked or understocked. Just provide the product names or SKUs.

2. **For reorder policy guidance**, you may want to consult your organization's **supply chain management** or **procurement/logistics** documentation, as this falls outside the scope of the network operations docs I have access to.

Would you like to provide a list of specific slow-moving items so I can pull their current stock details?
```

## Run: `ch5-2026-08-30-prose.jsonl`

Records: 68 total, 47 `messages.create` calls, 9 handoffs. run_id 2026-08-31T01:12:27+00:00


### Calls per prompt, per arm

| prompt | single | orchestrator | orch / single |
|---|---|---|---|
| Q1 | 2 | 4 | 2.00x |
| Q2 | 2 | 4 | 2.00x |
| Q3 | 3 | 4 | 1.33x |
| Q4 | 4 | 7 | 1.75x |
| Q5 | 3 | 7 | 2.33x |
| Q6 | 2 | 5 | 2.50x |
| **total** | **16** | **31** | **1.94x** |

### Steps per loop, per prompt

Orchestrator and worker loops are kept separate and are never summed. The composition is the finding.

| prompt | `orchestrator` | `single` | `worker:docs` | `worker:inventory` |
|---|---|---|---|---|
| Q1 | 2 | 2 | – | 2 |
| Q2 | 2 | 2 | 2 | – |
| Q3 | 2 | 3 | – | 2 |
| Q4 | 2 | 4 | 2 | 3 |
| Q5 | 2 | 3 | 2 | 3 |
| Q6 | 2 | 2 | 2 | 1 |

### Peak `input_tokens` per loop, per prompt

count_tokens estimate, taken on the exact payload before each call.

| prompt | `orchestrator` | `single` | `worker:docs` | `worker:inventory` |
|---|---|---|---|---|
| Q1 | 788 | 849 | – | 800 |
| Q2 | 1,048 | 1,214 | 1,569 | – |
| Q3 | 840 | 953 | – | 808 |
| Q4 | 1,401 | 1,551 | 1,573 | 944 |
| Q5 | 1,422 | 1,563 | 1,098 | 982 |
| Q6 | 1,348 | 1,243 | 2,071 | 726 |

### Token growth curve — single arm

`input_tokens` by step, and the step-over-step delta. A constant delta is linear growth; a rising delta is faster than linear.

| prompt | step 0 | step 1 | step 2 | step 3 | step 0 → last | mean delta |
|---|---|---|---|---|---|---|
| Q1 | 748 | 849 | – | – | +101 | +101 |
| Q2 | 753 | 1,214 | – | – | +461 | +461 |
| Q3 | 752 | 866 | 953 | – | +201 | +100 |
| Q4 | 769 | 1,332 | 1,451 | 1,551 | +782 | +260 |
| Q5 | 761 | 1,334 | 1,563 | – | +802 | +401 |
| Q6 | 753 | 1,243 | – | – | +490 | +490 |

Step-over-step deltas, single arm (rising = faster than linear):

| prompt | deltas | verdict |
|---|---|---|
| Q1 | +101 | one delta only |
| Q2 | +461 | one delta only |
| Q3 | +114, +87 | falling |
| Q4 | +563, +119, +100 | falling |
| Q5 | +573, +229 | falling |
| Q6 | +490 | one delta only |

### count_tokens estimate vs reported `usage.input_tokens`

The chapter must not quote a threshold tighter than this gap.

| loop | n | mean est | mean reported | mean gap | max abs gap | max gap % |
|---|---|---|---|---|---|---|
| `orchestrator` | 12 | 916.6 | 916.6 | +0.0 | 0 | 0.00% |
| `single` | 16 | 1,055.8 | 1,055.8 | +0.0 | 0 | 0.00% |
| `worker:docs` | 8 | 1,106.2 | 1,106.2 | +0.0 | 0 | 0.00% |
| `worker:inventory` | 11 | 792.9 | 792.9 | +0.0 | 0 | 0.00% |
| **all calls** | 47 | 967.3 | 967.3 | +0.0 | 0 | 0.00% |

### Handoffs — every record where `loop == "handoff"`


**Q1 → `inventory`** — status `ok`

_Task sent:_
```
How many headsets are currently in stock?
```
_Answer returned:_
```
There are currently **7 headsets** in stock (SKU: HS-03), priced at **$89.00** each.
```

**Q2 → `docs`** — status `ok`

_Task sent:_
```
How much notice does an emergency change need on a core router? What is the required notice period or lead time for emergency changes on core routers?
```
_Answer returned:_
```
Based on the documents, here is the answer:

Core routers are classified as **Tier 1 devices** (using the role code `cr`). For emergency changes on Tier 1 devices, the required notice is **one hour**. Here are the key details:

> **"Emergency changes are exempt from the notice periods above. An emergency change requires verbal approval from the on-call network lead and a written record filed within twenty-four hours. Emergency changes to Tier 1 devices still require a four-hour window to be reserved, but the window may be reserved with one hour of notice rather than ten business days."**

To summarize the requirements for an emergency change on a core router:

1. **Notice/Lead Time:** **1 hour** (compared to the standard 10 business days for Tier 1 devices).
2. **Maintenance Window:** A **4-hour window** must still be reserved.
3. **Approval:** **Verbal approval** from the on-call network lead is required.
4. **Documentation:** A **written record** must be filed within **24 hours** after the change.
```

**Q3 → `inventory`** — status `ok`

_Task sent:_
```
What is the current stock level (quantity on hand) and price of webcams?
```
_Answer returned:_
```
Here are the current details for webcams:

- **Product:** Webcam
- **SKU:** WC-04
- **Quantity on Hand:** 3
- **Unit Price:** $62.00

Let me know if you need any other information!
```

**Q4 → `inventory`** — status `ok`

_Task sent:_
```
How many mice are currently in stock, what is the price per unit, and what would it cost to bring the stock level up to 10 units?
```
_Answer returned:_
```
Here's the full breakdown:

- **Product:** Mouse (SKU: MS-02)
- **Currently in stock:** 0 units
- **Price per unit:** $19.50
- **Units needed to reach 10:** 10
- **Cost to bring stock to 10 units:** **$195.00**
```

**Q4 → `docs`** — status `ok`

_Task sent:_
```
What is the change process or procedure for ordering hardware?
```
_Answer returned:_
```
Based on my search results, the documents describe a **change management process** related to hardware work (such as line card replacements), but they **do not contain a specific procedure for ordering hardware** (e.g., procurement, purchase orders, or supply chain processes).

Here is what the documents do cover regarding the **change process** for hardware-related work:

### Change Window Classes (by Device Tier)

> *"Window class is determined by device tier, not by the size of the change."*

- **Tier 1 devices** (core routers and core switches): Require a **four-hour approved window**, submitted **no later than ten business days** before the change date. Must be **approved by the change advisory board and by the on-call network lead** for the region.
- **Tier 2 devices** (edge routers, aggregation switches, and route reflectors): Require a **two-hour window** submitted **five business days** ahead.
- **Tier 3 devices** (access switches, out-of-band console servers, and lab equipment): May be made during the **standing weekly window** with no separate submission.

### Emergency Changes

> *"Emergency changes are exempt from the notice periods above. An emergency change requires verbal approval from the on-call network lead and a written record filed within twenty-four hours."*

### Hardware-Specific Notes

> *"The NX-4200 does not support hot insertion on slot 0. Slot 0 requires a chassis reload, which converts this into a Tier 2 four-hour change."*

---

**In summary:** The documents cover the change management approval and scheduling process for performing hardware-related work on network devices, but they do **not** contain information about the process for **ordering or procuring** hardware. If you're looking for procurement procedures, that information may reside in a different document set.
```

**Q5 → `docs`** — status `ok`

_Task sent:_
```
What is the procedure or policy for reseating a line card on a core router?
```
_Answer returned:_
```
Based on the search results, the procedure for reseating (or replacing) a line card on a core router is covered under **MOP-021 — Line Card Replacement, Core Router**. Here are the key details:

### Scope
> *"This procedure covers replacement of a failed line card in a core router. Applies to the CR-9000 platform only. For edge router platforms see MOP-014."*

### Pre-checks
Before performing the work, you must:
> - *"Confirm the card is showing as failed in the chassis inventory."*
> - *"Confirm a spare card of the same part number is on site."*
> - *"Confirm both peer devices are carrying traffic and neither is in a degraded state."*

### Procedure
> *"Drain traffic from the affected card before removal."*

After insertion of the new (or reseated) card:
> *"[Confirm the card appears] in the chassis inventory before restoring configuration."*

### Rollback
> *"If the replacement card does not reach `ok` state within ten minutes, reseat once. If it still does not come up, reinstall the original card and restore traffic using the reverse of the drain commands above."*

### Important Note
> *"The NX-4200 does not support hot insertion on slot 0. Slot 0 requires a chassis reload, which converts this into a Tier 2 four-hour change."*
(This note applies specifically to the NX-4200/edge platform, but is referenced in related documentation.)

**In summary:** You should drain traffic from the affected card, remove and reseat (or replace) it, verify it appears healthy (`ok` state) in the chassis inventory within ten minutes, and then restore configuration. If it doesn't come up after one reseat, revert to the original card and reverse the drain.
```

**Q5 → `inventory`** — status `ok`

_Task sent:_
```
How many spare line cards for core routers do we currently hold in stock?
```
_Answer returned:_
```
Unfortunately, none of my searches returned a matching product record. The system has no listing under "spare line card core router," "line card," or "core router."

This could mean:
- The product may be listed under a different name or a specific SKU in the inventory system.
- It may not be tracked in the database I have access to.

Could you provide the **SKU code** or the exact product name as it appears in your inventory system? That would help me locate the correct stock record.
```

**Q6 → `inventory`** — status `ok`

_Task sent:_
```
What are the current stock levels and reorder details for slow-moving items? Are there any existing reorder points or minimum stock thresholds set for slow-moving inventory?
```
_Answer returned:_
```


That's a great question! However, I need to look up specific products to provide stock levels and reorder details. My tools work by searching for individual products by **SKU** or **product name**.

Could you help me out by providing:

1. **The specific product names or SKUs** you'd like me to check — or
2. **A list of the items** you consider "slow-moving" in your inventory?

Unfortunately, I don't have a tool that can filter or categorize products by sales velocity (e.g., "slow-moving" vs. "fast-moving"). I can only look up stock records one product at a time.

Once you share the product names or SKUs, I'll be happy to:
- Pull up **current stock levels** for each item
- Report any **reorder points** or **minimum stock thresholds** that are on file
- Calculate totals or reorder costs if needed

Please share the items you'd like me to investigate!
```

**Q6 → `docs`** — status `ok`

_Task sent:_
```
What is the recommended reorder policy or procedure for slow-moving items? Are there any guidelines or best practices documented for managing reorder points, reorder quantities, or inventory replenishment for slow-moving stock?
```
_Answer returned:_
```
Based on my search results, the network operations documents **do not contain any information** about reorder policies, reorder points, reorder quantities, or inventory replenishment procedures for slow-moving items (or any items).

The documents I searched are focused on **network operations** — covering topics such as:

- **Change management** (Tier 1/2/3 device change windows and approvals)
- **Incident escalation** procedures
- **Hardware maintenance** procedures (line card replacements, BGP session resets, chassis inventory states, firmware upgrades)

These documents do not address supply chain, procurement, or inventory management topics like reorder policies for slow-moving stock. You may need to consult a different document set — such as a **supply chain management**, **procurement**, or **warehouse/inventory management** policy repository — to find guidelines on that topic.
```

### Anomalies — non-ok status, unexpected stop_reason, caps

- non-`ok` handoff status: **0**
- unexpected `stop_reason`: **0**
- loops whose last call still asked for a tool (cap fired): **0**
- final answers that are a `[RAISED]` cap error: **0**
- orchestrator answered without delegating (0 tools on step 0): **0**
- single agent answered with no tool call at all: **0**

### Wall clock in `messages.create`, by arm

- `orchestrator`: 128.9s across 31 calls
- `single`: 64.7s across 16 calls

### Final answers, verbatim (no score computed)


**Q1**

_single:_
```
There are **7 headsets** currently in stock (SKU: HS-03), priced at $89.00 each. Let me know if you need anything else!
```
_orchestrator:_
```
There are currently **7 headsets** in stock (SKU: HS-03), priced at **$89.00** each. Let me know if you'd like any further details!
```

**Q2**

_single:_
```
Based on the network operations documentation, here's what's required for an emergency change on a core router (a **Tier 1 device**):

- **Notice required:** Only **1 hour of notice** (compared to the standard 10 business days for non-emergency Tier 1 changes).
- **Change window:** A **4-hour window** must still be reserved, even for emergencies.
- **Approvals:**
  - **Verbal approval** from the on-call network lead.
  - A **written record** must be filed within **24 hours** after the change.

So while emergency changes are exempt from the normal notice periods, they still require a reserved 4-hour maintenance window and proper approval/documentation.
```
_orchestrator:_
```
Based on our network operations documentation, here's what's required for an emergency change on a core router:

- **Notice:** **1 hour** (instead of the standard 10 business days for Tier 1 devices like core routers).
- **Maintenance Window:** A **4-hour window** must still be reserved.
- **Approval:** **Verbal approval** from the on-call network lead.
- **Documentation:** A **written record** must be filed within **24 hours** after the change.

So while the notice period is significantly shortened from the normal 10 business days down to just 1 hour, you still need to reserve the full 4-hour maintenance window and get verbal sign-off from the on-call network lead before proceeding.
```

**Q3**

_single:_
```
The total value of webcams on hand is **$186.00** (3 units × $62.00 each).
```
_orchestrator:_
```
Based on the inventory data, here's the total value of webcams on hand:

- **Webcams in stock:** 3 units
- **Unit price:** $62.00
- **Total value:** 3 × $62.00 = **$186.00**
```

**Q4**

_single:_
```
Here's a summary:

---

### 🖱️ Mouse Stock (SKU: MS-02)

| Detail | Value |
|---|---|
| **Current stock** | 0 units |
| **Target stock** | 10 units |
| **Units to order** | **10** |
| **Unit price** | $19.50 |
| **Total cost** | **$195.00** |

---

### 📋 Hardware Change / Ordering Process

According to the network operations procedures, changes (including hardware orders) follow a **tiered window system** based on device classification:

| Tier | Devices | Lead Time | Approval |
|---|---|---|---|
| **Tier 1** | Core routers & core switches | 4-hour window, submitted **10 business days** in advance | Change Advisory Board + on-call network lead |
| **Tier 2** | Edge routers, aggregation switches, route reflectors | 2-hour window, submitted **5 business days** in advance | Change Advisory Board + on-call network lead |
| **Tier 3** | Access switches, console servers, lab equipment | Standing weekly window, **no separate submission** required | — |

> **Emergency changes** are exempt from these notice periods but require **verbal approval** from the on-call network lead and a **written record filed within 24 hours**.

Mice would most likely fall under **Tier 3 / lab equipment**, so you could use the **standing weekly maintenance window** without a separate submission. Let me know if you'd like to proceed with the order!
```
_orchestrator:_
```
Here's a combined summary for you:

---

### 🖱️ Restocking Mice to 10 Units

| Detail | Value |
|---|---|
| **Current Stock** | 0 units |
| **Units Needed** | 10 |
| **Price per Unit** | $19.50 |
| **Total Cost** | **$195.00** |

---

### 📋 Change Process for Hardware Work

While there isn't a specific **procurement/ordering** procedure in the documentation, the **change management process** for hardware-related work is as follows:

- **Tier 1 devices** (core routers & switches): 4-hour approved window, submitted **10 business days** in advance, requiring **Change Advisory Board + on-call network lead** approval.
- **Tier 2 devices** (edge routers, aggregation switches, route reflectors): 2-hour window, submitted **5 business days** ahead.
- **Tier 3 devices** (access switches, console servers, lab gear): Can be done during the **standing weekly window** with no separate submission.
- **Emergency changes**: Exempt from notice periods but require **verbal approval** from the on-call network lead and a **written record within 24 hours**.

> ⚠️ **Note:** The available documentation covers scheduling and approving hardware *work*, but not the procurement/purchasing process itself. You may need to check with your procurement team or a separate document set for the actual ordering procedure.
```

**Q5**

_single:_
```
Here's what I found:

---

### Reseating / Replacing a Line Card on a Core Router

**Yes, you can** — the procedure is covered in **MOP-021 (Line Card Replacement, Core Router)** for the **CR-9000 platform**. Key points:

1. **Pre-checks:**
   - Confirm the card shows as **failed** in the chassis inventory.
   - Confirm a **spare of the same part number** is on site.
   - Confirm **both peer devices** are carrying traffic and neither is degraded.

2. **Procedure:** Drain traffic from the affected card before removal.

3. **Rollback:** If a replacement card doesn't reach an `ok` state within **10 minutes**, you may **reseat it once**. If it still doesn't come up, reinstall the original card and restore traffic.

---

### Spare Stock

Unfortunately, I wasn't able to find a stock record for core-router line cards (searched under "line card," "CR-9000 line card," and "NX-4200 line card"). This could mean:

- The spares are tracked under a different SKU or product name.
- Stock data hasn't been loaded for this item.

**Could you provide the specific part number or SKU for the line card?** That will let me pull the exact spare count for you.
```
_orchestrator:_
```
Here's what I found on both fronts:

---

### 🔧 Reseating a Line Card on a Core Router

Yes, you can — it's covered under **MOP-021 (Line Card Replacement, Core Router)** for the **CR-9000 platform**. Here's the summary:

1. **Pre-checks:**
   - Confirm the card shows as failed in the chassis inventory.
   - Confirm a spare card (same part number) is on site.
   - Confirm both peer devices are carrying traffic and neither is degraded.

2. **Procedure:**
   - **Drain traffic** from the affected card before removal.
   - Remove and reseat (or replace) the card.
   - Verify the card reaches **`ok` state** in the chassis inventory within **10 minutes**.
   - Restore configuration once confirmed healthy.

3. **Rollback:**
   - If the card doesn't come up after one reseat, reinstall the original card and reverse the drain commands.

> ⚠️ **Note:** The NX-4200 (edge platform) does not support hot insertion on Slot 0 — that would require a chassis reload and becomes a Tier 2 four-hour change.

---

### 📦 Spare Line Card Stock

Unfortunately, the inventory system wasn't able to locate a stock record for core router line card spares. This may be because the part is listed under a specific **SKU or part number** rather than a generic name. Could you provide the **exact SKU or part number** (it should be referenced on the card label or in the CR-9000 chassis inventory)? That will help me pull the current spare count for you.
```

**Q6**

_single:_
```
It looks like our internal documentation focuses on **network operations procedures and policies** (change management, incident escalation, hardware replacement, etc.) and doesn't contain inventory or supply-chain guidance on reorder policies for slow-moving items.

That said, here are some **generally accepted best practices** for reordering slow-moving items:

### 1. **Min-Max (s, S) Reorder Policy**
- Set a **minimum stock level (s)** and a **maximum level (S)**.
- Reorder only when stock drops to or below *s*, and order enough to bring it back up to *S*.
- This avoids frequent, small orders and keeps carrying costs low.

### 2. **Periodic Review**
- Instead of continuous monitoring, review slow-movers on a **monthly or quarterly** cycle.
- This reduces the overhead of tracking items that rarely sell.

### 3. **Order-on-Demand / Just-in-Time**
- For very slow-moving items, consider **not stocking at all** and ordering only when a customer request comes in—if lead times allow.

### 4. **Safety Stock Based on Lead-Time Demand**
- Keep a small **safety stock** calculated from average lead time × average demand, plus a buffer for variability.
- Because demand is sporadic, use a **Poisson or intermittent-demand model** rather than normal-distribution assumptions.

### 5. **ABC / XYZ Classification**
- Classify slow-movers as **C-items** (low value/volume) and apply simpler, less frequent review policies to them, freeing up attention for fast-moving A-items.

---

**Key takeaway:** For slow-moving items, the goal is to **minimize holding costs and obsolescence risk** while still meeting demand. A **min-max policy with periodic review** is often the sweet spot.

If you have a specific product in mind, I can look up its current stock level to help you decide on appropriate reorder thresholds!
```
_orchestrator:_
```
Here's what I found from both sources:

1. **Inventory Data:** Our inventory system can look up specific products, but it doesn't automatically categorize items as "slow-moving." If you can share specific **product names or SKUs** you consider slow-moving, I can pull their current stock levels, reorder points, and thresholds to help evaluate their reorder setup.

2. **Documented Policies:** Our current operations documentation (which focuses on network operations, change management, and hardware maintenance) **does not include reorder policies** for slow-moving items. This type of guidance would typically live in a **supply chain, procurement, or warehouse/inventory management** policy repository.

### Recommended Next Steps

- **Provide specific SKUs or product names** of slow-moving items so I can review their current stock levels and any existing reorder settings.
- **Check with your supply chain or procurement team** — they may have a separate policy document covering reorder strategies for slow-moving inventory (e.g., min/max policies, periodic review cycles, or just-in-time ordering).

Would you like to share some specific product names or SKUs so I can dig into the inventory details for you?
```

