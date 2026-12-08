# AI Engineering, Measured: the runs

The scripts, raw run records and corpus behind *AI Engineering, Measured: From Developer to AI Engineer, Backed by Reproducible Runs*, by Hassan Mansour.

Every number in the book came out of a run. This repository holds the record
of each run, the script that produced it and the data it ran on, so any table
in the book can be checked against its source.

## How it is organised

One directory per chapter, in book order, and one for each appendix that has
runs of its own. Each directory has an `INDEX.md` that lists every file in it
with its size, the first 12 characters of its sha256, and its working name:
the name the book uses when it cites the file.

| Directory | Chapter |
|---|---|
| `ch01-sampling/` | Chapter 1 — Why AI Development Feels Different |
| `ch02-stack/` | Chapter 2 — Picking Your Stack Without Getting Paralyzed |
| `ch03-structured-output/` | Chapter 3 — Structured Output: Getting Data Back, Not Text |
| `ch04-first-agent/` | Chapter 4 — Your First Agent: A Loop, a Tool, and a Stop Condition |
| `ch05-retrieval/` | Chapter 5 — RAG: When to Retrieve, and How to Tell It Failed |
| `ch06-vector-storage/` | Chapter 6 — Vector Storage: An Index That Outlives the Process |
| `ch07-conversation-state/` | Chapter 7 — Conversation State: What to Keep and What to Drop |
| `ch08-multi-agent/` | Chapter 8 — Multi-Agent Systems: When to Split, and When Not To |
| `ch09-mcp/` | Chapter 9 — MCP: Using Tools You Did Not Write |
| `ch10-evaluation/` | Chapter 10 — Evaluation: Catching Regressions in a System That Won't Repeat |
| `ch11-security/` | Chapter 11 — Security: Bounding What the Model Can Do |
| `ch12-observability/` | Chapter 12 — Observability: Tracing What Actually Happened |
| `ch13-cost/` | Chapter 13 — Cost: What It Spends, and How to Spend Less |
| `ch14-streaming/` | Chapter 14 — Streaming, Async, and Jobs: Handling the Wait |
| `ch15-your-own-system/` | Chapter 15 — Your Own System: The First Three Moves |
| `appendix-b-environment/` | Appendix B — Environment Setup |
| `appendix-c-extraction/` | Appendix C — Document Extraction: Getting Your Documents Into Shape |

At the top level:

| File | What it is |
|---|---|
| `PATHS.md` | Every working name the book cites (`runs/...`, `scripts/...`, `corpus/...`) and where that file is here |
| `setup_workspace.py` | Copies the files back to their working names, so the book's commands run as printed |
| `requirements.txt` | Package versions read from the environment the runs were made in |
| `COST.md` | What the runs cost, per chapter, from the token usage they logged |
| `ERRATA.md` | Corrections, and how to report one |
| `CONTRIBUTING.md` | How corrections are handled |
| `LICENSE`, `LICENSE-CORPUS`, `NOTICE` | Licences and attribution |
| `CITATION.cff` | How to cite this repository and the book |

## How to check a number

A number in the book names its chapter, and often the run record it came from.
The chapter has a directory here, and the directory's `INDEX.md` names the
file. If the book gives a working name such as
`runs/ch13-cost-caching-2026-09-14.jsonl`, `PATHS.md` gives its place here.

**Worked example: Chapter 1's "10 unique outputs out of 20".** Chapter 1 says
twenty calls on the default path gave 10 distinct answers, and twenty at
temperature 0 gave 4. The record is `ch01-sampling/run-2026-09-07.jsonl`: one
JSON record per call, with the condition, the text the model returned and an
8-character hash of that text. From the root of this repository, with nothing
installed beyond Python:

    import json
    from collections import Counter

    recs = [json.loads(line) for line in open("ch01-sampling/run-2026-09-07.jsonl")]
    for cond in ("default sampling", "temperature 0"):
        hashes = [r["hash"] for r in recs if r["condition"] == cond]
        top = Counter(hashes).most_common(1)[0][1]
        print(f"{cond}: {len(set(hashes))} unique / {len(hashes)}, most common seen {top}x")

prints

    default sampling: 10 unique / 20, most common seen 8x
    temperature 0: 4 unique / 20, most common seen 12x

Compare that with the chapter. If they agree, the number has a record behind
it. If they do not, the record wins, and the disagreement belongs in
`ERRATA.md`.

## How to rerun a script

The runs were made on Python 3.12. Create an environment and install the
pinned versions:

    python3.12 -m venv .venv
    .venv/bin/pip install -r requirements.txt

The scripts read and write paths relative to where they are run (`corpus/`,
`runs/`, `scripts/`), so lay the files out under their working names first:

    python3 setup_workspace.py
    cd workspace

Chapter 5's retrieval run needs no API key; it embeds the corpus locally and
downloads the pinned embedding model, about 90 MB, on first use:

    ../.venv/bin/python scripts/ch4_retrieval.py

Scripts that call the model read the key from the environment. Do not put it
in a file in this repository.

    export ANTHROPIC_API_KEY=...
    ../.venv/bin/python scripts/ch1_sampling.py --model claude-opus-4-6 \
        --out runs/ch1-sampling-mine.jsonl --txt runs/ch1-sampling-mine.txt \
        --env runs/ch1-env-mine.txt

New output lands in `workspace/runs/`, beside the original records. Each
script's docstring gives its usage. Two of Chapter 9's scripts expect a
particular layout: run `ch6_connect_repeat.py` from inside `workspace/scripts/`,
because it starts `ch6_server.py` by a relative path, and point
`ch6_spawn_split.py` at your interpreter with `BOOK_PY`.

**Cost.** Scripts that call the model are billed by your API account.
`COST.md` gives the token counts each chapter's runs logged and what they cost
at the prices of the time; multiply the token counts by today's prices rather
than quoting those figures. Chapter 6 also needs PostgreSQL with pgvector,
and Appendix B covers setting it up.

**Model strings.** The book's code writes `MODEL = "..."` instead of a pinned
model identifier, because identifiers change; every run record names the model
it ran on, and that is the identifier to use to repeat it.

## Things that look like mistakes and are not

**Paths inside records point at the machines the runs were made on**: the
author's laptop, a cloud workspace or a CI runner. They are left as recorded,
because correcting a path in a saved traceback would make the record
inaccurate.

**The Postgres password in here is not a secret.**
`postgresql://postgres:ch11@localhost:5433/postgres` is the throwaway local
database Chapter 6 tells you to start. Override it with `BOOK_PG_DSN`.

**`sk-ant-not-a-real-key-probe-only` is not a key.** Chapter 14's probes use it
on purpose to provoke an authentication error.

**Some scripts and records mention `BOOK.md`.** That is the author's working
document for the manuscript, which is not published. The references are left
as they were when the code ran.

**Filenames keep the chapter numbers they were written under.** `ch5_run.py`
is Chapter 8's harness. Chapters moved; files did not, because records cite
them by name.

## Directories with no record of the book's own run

| Directory | Why |
|---|---|
| `ch04-first-agent/` | No artifact of the book's run was kept |
| `ch15-your-own-system/` | No artifact, by design. |

Each directory's `INDEX.md` has the full explanation.

## Corrections

`ERRATA.md` lists confirmed corrections. To report an error, email
hassan.mansour@sanovinci.com or open an issue. The run records are not edited; see
`CONTRIBUTING.md`.

## Licence

- **Scripts and run records:** MIT, see `LICENSE`.
- **Corpus and gold set** in `ch05-retrieval/corpus/`: CC BY 4.0, see
  `LICENSE-CORPUS`, and `NOTICE` for the attribution string.
- **The book's text** is copyright, all rights reserved, and is not in this
  repository.

To cite this repository or the book, see `CITATION.cff`.
