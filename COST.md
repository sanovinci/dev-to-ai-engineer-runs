# What this book cost to measure

Almost every number in *AI Engineering, Measured* came from a run, and every run
that touched the API cost money. This file says how much, and it is honest about
which chapters can be costed and which cannot.

## The measured total

**$13.19 USD**, computed from the token usage the runs logged: **$11.93** for the
book's main runs, made between **2026-08-30 and 2026-10-28**, plus **$1.27** for later
checks and re-runs: the Ch 1 check on `claude-opus-5` of 2026-11-08 ($0.06), the Ch 4
shape probe of 2026-11-21 ($0.06), and two re-runs made to cost chapters whose first
runs logged no usage, Ch 9 on 2026-12-06 ($0.00) and Ch 11 on 2026-12-07 ($1.15).
The parts are rounded from unrounded row costs, so they can differ from the total by
a cent. The Introduction gives the first figure and says the later ones add a little
over a dollar. The later runs are printed too: Ch 1 cites the 2026-11-08 check, Ch 4's
edge cases rest on the probe, Appendix B lists the Ch 9 re-run, and the Ch 11 re-run
is the chapter's boxed note and an Appendix B row. Until 2026-12-08 this file left
out the Ch 2 trial, the Ch 1 check and the Ch 4 probe, and said the re-runs were not
printed in any chapter; both are corrected here (BOOK.md, Number audit, 2026-12-08).
All at the per-token prices Anthropic
published over that period (listed in the next section). Prices change. A
reader repeating these runs later should multiply the token counts below by
the prices current on the day, not quote this figure.

It is a floor, not the bill. Three chapters' printed runs logged no usage (one of them, Ch 11, since re-run with usage logged),
and runs that failed or were discarded left no record at all; both are named
below and neither is estimated.

## Per-chapter, computed from the logged usage

Computed from `usage.input_tokens` and `usage.output_tokens` recorded per call
in the JSONL artifacts, at Anthropic's published rates for the models the runs
name. `claude-opus-4-6` and `claude-opus-5` are Opus tier: **$5.00 per million
input tokens, $25.00 per million output tokens.** Ch 13 also runs
`claude-haiku-4-5-20251001` at $1.00 / $5.00, and bills cache reads at $0.50
(Opus) / $0.10 (Haiku) and 5-minute cache writes at $6.25 / $1.25. Ch 13's
input column is uncached input only; its cache tokens are in the Source cell. `messages.count_tokens` is not billed: Anthropic's token-counting page says token counting is free to use, subject to rate limits (platform.claude.com, build-with-claude/token-counting, read 2026-12-06).

| Chapter | Calls | Input tokens | Output tokens | Cost (USD) | Source |
|---|---:|---:|---:|---:|---|
| Ch 1 — Why AI Development Feels Different | 40 | 1,200 | 1,552 | $0.04 | `ch01-sampling/run-2026-09-07.jsonl` |
| Ch 1 — check on `claude-opus-5`, 2026-11-08 | 21 | 861 | 2,100 | $0.06 | `ch01-sampling/opus-5-sampling-2026-11-08.jsonl`, 20 calls at `max_tokens=100` ($0.0541), and `opus-5-thinking-probe-2026-11-08.txt`, 1 call ($0.0027); the temperature probe was rejected with a 400 and returned no usage. Made with the course's harness; Ch 1 cites it, so it is counted here. The same day's 1,000-token run ($0.1700) is cited only by the runs repository's Chapter 1 note, not by the book, so like the other Course 1 runs it is not counted |
| Ch 2 — Picking Your Stack | 40 | 2,599 | 799 | $0.03 | `ch02-stack/run-2026-09-07.jsonl` |
| Ch 2 — trial 1, same day | 40 | 2,698 | 896 | $0.04 | `ch02-stack/run-2026-09-07-trial1.jsonl`, the first of the two trials Ch 2 reports (5/10); added 2026-12-08, $0.0359 |
| Ch 3 — Structured Output | 20 | 2,682 | 120 | $0.02 | `ch03-structured-output/run-2026-09-14.jsonl`; 21 calls made, the truncation call's usage not logged |
| Ch 3 — re-run | 20 | 2,682 | 120 | $0.02 | `ch03-structured-output/run-2026-10-14.jsonl`; same shape, identical token counts |
| Ch 4 — shape probe, 2026-11-21 | 12 | 8,753 | 700 | $0.06 | `ch04-first-agent/shape-probe-2026-11-21.jsonl`, the record behind Ch 4's edge cases; 15 requests, of which 3 were rejected with a 400 before inference and logged no usage; $0.0613 |
| Ch 7 — Conversation State | 94 | 908,614 | 33,226 | $5.37 | `ch07-conversation-state/run-2026-09-14.jsonl`, 90 loop calls and 4 summarizer calls |
| Ch 8 — Multi-Agent Systems | 141 | 146,619 | 20,509 | $1.25 | `ch08-multi-agent/`, all arms |
| Ch 9 — MCP, re-run with usage logged | 10 | 0 | 0 | $0.00 | `runs/ch9-mcp-usage-2026-12-06.jsonl`, 2026-12-06; all 10 are `count_tokens` (free), 6 from the book's two harnesses and 4 from the Course 1 Module 9 coda; no `messages.create` |
| Ch 10 — Evaluation (judge rubric arm only) | 144 | 53,746 | 14,636 | $0.63 | `ch10-evaluation/judge-blind-2026-09-07.jsonl` |
| Ch 11 — Security, re-run with usage logged | 127 | 138,417 | 18,201 | $1.15 | `runs/ch11-injection-rerun-2026-12-07.jsonl` and `runs/ch11-full-usage-2026-12-07.jsonl`, 2026-12-07, `claude-opus-4-6`; the chapter's 72-session design re-run once (the 2026-09-03 run it prints made 131 calls and logged no usage); no cache tokens; `runs/ch11-rerun-report-2026-12-07.txt` |
| Ch 12 — Observability | 282 | 262,859 | 42,265 | $2.37 | `ch12-observability/`, caps + smoke |
| Ch 13 — Cost, four-arm run | 30 | 68,121 | 8,587 | $0.37 | `ch13-cost/run-2026-09-14.jsonl`; plus 3,577 cache-write and 25,039 cache-read tokens |
| Ch 13 — Haiku uncached re-run | 7 | 19,458 | 1,334 | $0.03 | `ch13-cost/run-2026-09-15.jsonl` |
| Ch 13 — Haiku uncached, three repetitions | 21 | 58,374 | 4,041 | $0.08 | `ch13-cost/haiku-uncached-rep{1,2,3}-2026-10-14.jsonl` |
| Ch 13 — classifier router, three passes | 21 | 5,433 | 188 | $0.01 | `ch13-cost/router-classifier-2026-10-28.jsonl`, Haiku |
| Ch 14 — Streaming, Async, and Jobs | 34 | 36,537 | 4,310 | $0.29 | `ch14-streaming/run-2026-09-06.jsonl` |
| Ch 14 — async arm, sync and 1/2/4/8 in flight | 159 | 166,490 | 22,013 | $1.38 | `ch14-streaming/async-2026-10-28.jsonl` |
| **Computed subtotal** | **1,263** | **1,886,143** | **175,597** | **$13.19** | $11.93 for the runs dated 2026-08-30 to 2026-10-28 (the Ch 2 trial included), plus $1.27 for the Ch 1 check, the Ch 4 probe and the Ch 9 and Ch 11 re-runs; `runs/cost-missing-rows-2026-12-08.txt` for the three rows added on 2026-12-08 |

Chapter 14's error probe made three more calls and cost nothing measurable: a
401, a 404 and an over-length 400 are all rejected before inference, so no
tokens are billed. It is in the repo as `ch14-streaming/error-probe-*` and is
the cheapest real measurement in the book.

Chapter 10's row covers only the 2026-09-07 rubric experiment, which logged
usage. Its two grader rounds did not, and remain uncosted below.

## The gaps, named rather than estimated

Three chapters made API calls whose cost cannot be computed from the record,
because their harnesses did not log usage. **No figure is given for them, and
none is estimated.** An estimate here would be exactly the kind of number this
book spends fifteen chapters arguing against.

| Chapter | Why there is no figure |
|---|---|
| Ch 4 — Your First Agent | The run was made on 2026-08-28 and the output was not kept. No artifact, so no usage and no call count. The 2026-11-21 shape probe behind its edge cases logged usage and is costed above. |
| Ch 10 — Evaluation, the two grader rounds | 93 records across two rounds, no usage fields. The chapter's later rubric experiment does log usage and is costed above, so Ch 10 is now partly costed rather than wholly uncosted. |
| Ch 11 — Security, the 2026-09-03 run the chapter prints | 72 sessions, 131 calls, no usage fields, so that run's own cost is still not computed. The same harness, model and design were re-run with usage logged on 2026-12-07 (`scripts/ch11_usage_run.py full claude-opus-4-6`, run by Hassan on his machine) and that re-run is costed above at $1.15 for 127 calls. Its results are a new run and do not replace the chapter's; see BOOK.md, Measured findings. The attempt on 2026-12-06 did not start: the pinned embedding model could not be downloaded in that session. |

The Course 1 Module 11 exercise arm of the same script (`scripts/ch11_usage_run.py course`, 20 sessions, 43 calls, 51,062 input and 8,284 output tokens, $0.46, `runs/ch11-course-usage-2026-12-07.jsonl`) is a course run, so it is not in the book's total, as with the other Course 1 runs (BOOK.md, 2026-11-20).

Ch 9 was listed here until 2026-12-06 as "29 calls with model ids but no usage fields". Recounted from the file (`runs/cost-recount-2026-12-06.txt`), `ch09-mcp/run-2026-09-01.jsonl` has 28 lines: 20 are `lookup_stock` calls run directly and over stdio, with no model involved, and 2 carry model ids, each holding the results of 3 `count_tokens` calls. Those 6 calls were the run's only API calls, and token counting is free, so that run cost nothing; the 2026-12-06 re-run above makes the same calls with usage logged.

Chapters 5, 6 and 15 cost nothing to run. Ch 5 and Ch 6 are local
compute only — embeddings and Postgres, no API calls, and Ch 5's gold-rule
recomputation re-scores the existing record without re-embedding. Ch 15 reports
no measurements of its own by design.

## Why there is no billed total

A billed total of **$11.45 CAD** was read from the billing console before
the 2026-09-14 runs, and it was never reconciled with the table: by 2026-10-14 the computed spend alone,
$10.50 USD, exceeded it at
any exchange rate above 1.09 CAD per USD. It is withdrawn rather than
re-read, because a billed total mixes currencies, includes runs no artifact
records, and changes with every price revision. The figure this book
quotes is the computed one, in USD, with its period.

## The lesson this file exists to record

Three runs cannot be costed because their harnesses did not log
`usage.input_tokens` and `usage.output_tokens`. That is now the standard for
every harness in this book, and the four harnesses written last —
`ch1_sampling.py`, `ch2_collapse.py`, `ch7_judge_blind.py` and
`ch4_gold_containment.py` — were all written to it. If you are building your own measurement rig, log usage per call from the
first run. It costs nothing at write time and it is unrecoverable afterward.
