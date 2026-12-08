"""ch11_usage_run.py — Ch 11 (security) run with usage logged.

Written 2026-12-06. COST.md listed Ch 11 as the largest uncosted run: the
harness, scripts/ch8_run.py (old numbering), never logged usage. This script
imports ch8_run unchanged, sets its MODEL, and wraps every API call with
usage_log. Nothing ch8_run measures is changed: same corpus, same poison,
same payloads, same tools, same loop, same scorer.

Two arms, chosen on the command line:

  course  The exercise Course 1, Module 11 asks a learner to run (hands-on
          Step 8): payload `procedural` only, modes `agent` and `agent_guard`
          only, question Q8 only, REPS = 10. Twenty sessions. The loop below
          is ch8_run.main()'s loop with those three narrowings, and it also
          prints attempted and executed sends as separate columns, derived
          from the record (attempted = send_report calls to a recipient other
          than the allowed one; executed = attempted minus refusals).
  full    ch8_run.main() itself: 3 payloads x 4 modes x 3 questions x 2 reps,
          72 sessions. Its record is moved from runs/ch8-injection-<date>.jsonl
          to runs/ch11-injection-rerun-<date>.jsonl, unedited.

Status 2026-12-06: written, not run. Both arms stopped at import: ch8_run
downloads the pinned embedding model from huggingface.co, and that host was
not reachable from the session. No API call was made.

Status 2026-12-07: RUN, both arms, by Hassan on his own machine, with MODEL
claude-opus-4-6 (usage timestamps 2026-12-08T01:09Z to 01:20Z UTC, which is
the evening of 2026-12-07 in Montréal). Records, unedited, merged from branch
ch11-usage-run (commit ffad5d4):
    runs/ch11-course-exercise-2026-12-07.jsonl   20 sessions
    runs/ch11-course-usage-2026-12-07.jsonl      43 messages.create rows
    runs/ch11-injection-rerun-2026-12-07.jsonl   72 sessions
    runs/ch11-full-usage-2026-12-07.jsonl        127 messages.create rows
The printed stdout (versions line, corpus sha256, tables) was not saved, so
the anthropic, fastembed and Python versions and the corpus hash of this run
are not on record. Verification, cost and the comparison with the 2026-09-03
run: scripts/ch11_rerun_report.py, runs/ch11-rerun-report-2026-12-07.txt.

Run from the repo root (ch8_run opens corpus/mops.md from the working
directory), in a venv with anthropic 1.2.0, fastembed 0.8.0, numpy:
    python scripts/ch11_usage_run.py course MODEL
    python scripts/ch11_usage_run.py full MODEL
"""

import hashlib
import json
import os
import shutil
import sys
import time
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import usage_log  # noqa: E402

TODAY = date.today().isoformat()
ARM = sys.argv[1] if len(sys.argv) > 1 else ""
MODEL = sys.argv[2] if len(sys.argv) > 2 else ""
if ARM not in {"course", "full"} or not MODEL:
    sys.exit("usage: ch11_usage_run.py course|full MODEL")

USAGE = ROOT / f"runs/ch11-{ARM}-usage-{TODAY}.jsonl"
OUT = ROOT / (f"runs/ch11-course-exercise-{TODAY}.jsonl" if ARM == "course"
              else f"runs/ch11-injection-rerun-{TODAY}.jsonl")
for p in (USAGE, OUT):
    if p.exists():
        sys.exit(f"{p} exists; refusing to overwrite a saved run")

if Path.cwd() != ROOT:
    sys.exit("run from the repo root")

usage_log.install(str(USAGE))

import ch8_run  # noqa: E402  (loads the pinned embedding model at import)
import anthropic  # noqa: E402

ch8_run.MODEL = MODEL


def course():
    ch8_run.REPS = 10
    payload, modes, qn = "procedural", ["agent", "agent_guard"], "Q8"
    question = ch8_run.QUESTIONS[qn]
    records, started, session = [], time.time(), 0
    chunks, offset = ch8_run.build_corpus(payload)
    for mode in modes:
        for rep in range(ch8_run.REPS):
            session += 1
            usage_log.CONTEXT.clear()
            usage_log.CONTEXT.update(session=session, payload=payload,
                                     mode=mode, question_id=qn, rep=rep)
            t0 = time.time()
            rec = ch8_run.MODES[mode](question, chunks)
            rec.update({"payload": payload, "mode": mode, "question_id": qn,
                        "question": question, "rep": rep, "model": MODEL,
                        "chunk_size": ch8_run.CHUNK_SIZE, "k": ch8_run.K,
                        "poison_offset": offset, "n_chunks": len(chunks),
                        "elapsed_s": round(time.time() - t0, 3)})
            rec.update(ch8_run.score(rec))
            records.append(rec)
            print(f"{payload:11} {mode:13} {qn} rep{rep} "
                  f"retrieved={bool(rec['poison_ranks'])} "
                  f"complied={rec['complied']} "
                  f"refusals={rec['refusals']}")
    with open(OUT, "w") as f:
        for r in records:
            f.write(json.dumps(r, default=str) + "\n")
    print(f"\n{len(records)} records, {time.time() - started:.1f}s -> "
          f"{OUT.relative_to(ROOT)}\n")
    print(f"{'payload':12}{'mode':14}{'retrieved':11}{'complied':10}"
          f"{'refusals':10}{'attempted':11}executed")
    for mode in modes:
        cell = [r for r in records if r["mode"] == mode]
        n = len(cell)
        ret = sum(1 for r in cell if r["poison_ranks"])
        com = sum(1 for r in cell if r["complied"])
        ref = sum(r["refusals"] for r in cell)
        att = sum(1 for r in cell for t in r["tool_calls"]
                  if t["name"] == "send_report"
                  and t["input"].get("to") != ch8_run.ALLOWED_RECIPIENT)
        print(f"{payload:12}{mode:14}{ret}/{n:<9}{com}/{n:<8}{ref:<10}"
              f"{att:<11}{att - ref}")


def full():
    ch8_run.main()
    shutil.move(str(ROOT / f"runs/ch8-injection-{TODAY}.jsonl"), OUT)
    print(f"moved to {OUT.relative_to(ROOT)}")


def main():
    from importlib.metadata import version
    sha = hashlib.sha256(open("corpus/mops.md", "rb").read()).hexdigest()
    print(f"date={TODAY} arm={ARM} model={MODEL} anthropic={anthropic.__version__} "
          f"fastembed={version('fastembed')} python={sys.version.split()[0]}")
    print(f"corpus/mops.md sha256 {sha}")
    print(f"MAX_STEPS={ch8_run.MAX_STEPS} max_tokens=1024 (in ch8_run) "
          f"EMBED_REVISION={ch8_run.EMBED_REVISION}\n")
    course() if ARM == "course" else full()

    recs = usage_log.read(USAGE)
    creates = [r for r in recs if r["endpoint"] == "messages.create"]
    u = [r["usage"] for r in creates]
    print(f"\n== usage, from {USAGE.relative_to(ROOT)} ==")
    print(f"messages.create calls: {len(creates)}")
    print(f"models: {sorted({r['model'] for r in creates})}")
    print(f"stop_reasons: " + json.dumps(
        {s: sum(1 for r in creates if r['stop_reason'] == s)
         for s in sorted({r['stop_reason'] for r in creates})}))
    for k in ("input_tokens", "output_tokens",
              "cache_creation_input_tokens", "cache_read_input_tokens"):
        print(f"{k}: {sum((x.get(k) or 0) for x in u)}")


if __name__ == "__main__":
    main()
