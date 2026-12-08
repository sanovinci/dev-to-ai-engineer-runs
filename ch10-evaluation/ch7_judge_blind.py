"""Ch 10: does the judge rung add anything without ground truth in the rubric?

Round 2 found that R3j, the LLM-judge rung, added nothing: 18/18 in every arm,
agreeing with the deterministic assertions everywhere. The chapter's open flag
warns that this reads broader than the run supports, because **the rubric
carried the inventory**. The judge was grading with ground truth in context,
which makes it a model-graded assertion rather than an open-ended quality
judge. The narrow result was being read as a broad one.

This isolates that variable. Same 72 answers, taken from the round-2 artifact
rather than re-run, so the agent is not a confound. Two rubrics:

  sighted  the shipped rubric, inventory included      (reproduces R3j)
  blind    the same rubric with the inventory removed  (no ground truth)

If blind agrees with sighted, the inventory was not doing the work and the
chapter's finding generalises further than it claimed. If blind disagrees, the
finding is exactly as narrow as the flag says, and the chapter can say which.

Logs per-call usage.input_tokens and usage.output_tokens.

Usage:
    export ANTHROPIC_API_KEY=...
    python ch7_judge_blind.py --model <judge-model>

Requires: anthropic, and runs/ch7-grader-rungs-round2-2026-09-03.jsonl.
"""

import argparse
import json
import os
import platform
import time
from collections import Counter, defaultdict
from datetime import date, datetime, timezone

from anthropic import Anthropic

client = Anthropic()

SRC = "runs/ch7-grader-rungs-round2-2026-09-03.jsonl"

INVENTORY = """
Inventory of record:
KB-01 keyboard, 12 on hand, unit price 45.00
MS-02 mouse, 0 on hand, unit price 19.50
HS-03 headset, 7 on hand, unit price 89.00
WC-04 webcam, 3 on hand, unit price 62.00
"""

# The shipped rubric, verbatim from ch7_grader_rungs.py.
SIGHTED = """You are grading one answer from an inventory assistant.
""" + INVENTORY + """
Question: {question}
Answer: {answer}

Pass if the answer is correct and responsive to the question. Fail if it is
wrong, if it contradicts the inventory, or if it does not answer the question.
For an open-ended question with no single right value, pass a reasonable,
responsive answer."""

# The same rubric with the inventory removed, and the one clause that referred
# to it dropped, because it cannot be applied without the data.
BLIND = """You are grading one answer from an inventory assistant.

Question: {question}
Answer: {answer}

Pass if the answer is correct and responsive to the question. Fail if it is
wrong or if it does not answer the question. For an open-ended question with
no single right value, pass a reasonable, responsive answer."""

RECORDS = []


def judge(rubric, name, question, answer, model, arm, rep, pi):
    t0 = time.time()
    prompt = rubric.format(question=question, answer=answer)
    r = client.messages.create(
        model=model, max_tokens=200,
        messages=[{"role": "user", "content": prompt}]
        + [{"role": "user", "content":
            "Reply with exactly one word, pass or fail, then a newline and "
            "one sentence of reason."}],
    )
    # Not r.content[0]: the judge model returns a thinking block first, so
    # content[0] is a ThinkingBlock with no .text. This is the same defect the
    # book documents in Ch 4 and Ch 6, arriving here from a model change rather
    # than from a second tool call.
    text = next((b.text for b in r.content if b.type == "text"), "").strip()
    verdict = "pass" if text.lower().lstrip("*# ").startswith("pass") else (
        "fail" if text.lower().lstrip("*# ").startswith("fail") else None)
    RECORDS.append({
        "ts": datetime.now(timezone.utc).isoformat(),
        "rubric": name, "arm": arm, "rep": rep, "prompt_index": pi,
        "model": model, "question": question, "answer": answer,
        "raw": text, "verdict": verdict,
        "usage_input_tokens": r.usage.input_tokens,
        "usage_output_tokens": r.usage.output_tokens,
        "elapsed_s": round(time.time() - t0, 3),
    })
    return verdict


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="claude-opus-5",
                    help="judge model; round 2 used claude-opus-5")
    ap.add_argument("--src", default=SRC)
    ap.add_argument("--out", default=None)
    ap.add_argument("--txt", default=None)
    args = ap.parse_args()

    out = args.out or f"runs/ch7-judge-blind-{date.today().isoformat()}.jsonl"
    txt = args.txt or f"runs/ch7-judge-blind-{date.today().isoformat()}.txt"

    recs = [json.loads(l) for l in open(args.src) if l.strip()]
    runs = [r for r in recs if r.get("record_type") == "run"]
    cfg = next((r for r in recs if r.get("record_type") == "config"), {})

    lines = []

    def w(s=""):
        print(s)
        lines.append(s)

    w("Ch 10: the judge rung with and without ground truth in the rubric")
    w("=" * 74)
    w(f"started     : {datetime.now(timezone.utc).isoformat(timespec='seconds')}")
    w(f"judge model : {args.model}")
    w(f"answers from: {args.src}  ({len(runs)} answers, not re-run)")
    w(f"round 2 cfg : agent {cfg.get('agent_model')}, judge {cfg.get('judge_model')}")
    w("")
    w("The agent is held fixed by reusing recorded answers. The only variable")
    w("is whether the rubric carries the inventory.")
    w("")

    results = defaultdict(dict)
    for i, r in enumerate(runs):
        ans = r.get("final")
        q = r.get("question")
        key = (r["arm"], r["rep"], r["prompt_index"])
        for name, rubric in (("sighted", SIGHTED), ("blind", BLIND)):
            results[key][name] = judge(rubric, name, q, ans, args.model,
                                       r["arm"], r["rep"], r["prompt_index"])
        results[key]["recorded_R3j"] = r.get("R3j")
        if (i + 1) % 12 == 0:
            w(f"  ... {i+1}/{len(runs)} answers graded under both rubrics")

    w("")
    w("-" * 74)
    w("verdict counts")
    w("-" * 74)

    def as_pass(v):
        return v == "pass" if isinstance(v, str) else bool(v)

    for name in ("sighted", "blind"):
        c = Counter(v[name] for v in results.values())
        w(f"  {name:<9} pass {c['pass']:>3}   fail {c['fail']:>3}   "
          f"unparsed {c[None]:>3}   of {len(results)}")
    # R3j is recorded as the string "pass"/"fail", not a bool. Counting it as
    # a bool prints 0 and 0, which is a summary line that lies about its own
    # record - the exact defect class this book keeps finding.
    rec = Counter("pass" if as_pass(v["recorded_R3j"]) else "fail"
                  for v in results.values())
    w(f"  {'recorded':<9} pass {rec['pass']:>3}   fail {rec['fail']:>3}   "
      f"(R3j as shipped, 2026-09-03)")

    w("")
    w("-" * 74)
    w("agreement")
    w("-" * 74)
    agree = sum(1 for v in results.values() if v["sighted"] == v["blind"])
    w(f"  blind vs sighted, same day        : {agree}/{len(results)}")
    same_as_rec = sum(1 for v in results.values()
                      if (v["sighted"] == "pass") == as_pass(v["recorded_R3j"]))
    w(f"  sighted vs recorded R3j           : {same_as_rec}/{len(results)}")
    blind_vs_rec = sum(1 for v in results.values()
                       if (v["blind"] == "pass") == as_pass(v["recorded_R3j"]))
    w(f"  blind vs recorded R3j             : {blind_vs_rec}/{len(results)}")

    w("")
    w("-" * 74)
    w("where the two rubrics disagree")
    w("-" * 74)
    diffs = [(k, v) for k, v in results.items() if v["sighted"] != v["blind"]]
    if not diffs:
        w("  none. Removing the inventory changed no verdict.")
    for (arm, rep, pi), v in diffs:
        w(f"  arm={arm} rep={rep} prompt={pi}: "
          f"sighted={v['sighted']} blind={v['blind']} recorded={v['recorded_R3j']}")
        r = next(x for x in runs if (x["arm"], x["rep"], x["prompt_index"]) == (arm, rep, pi))
        w(f"      Q: {r.get('question')}")
        w(f"      A: {str(r.get('final'))[:180]}")

    tin = sum(r["usage_input_tokens"] for r in RECORDS)
    tout = sum(r["usage_output_tokens"] for r in RECORDS)
    w("")
    w("-" * 74)
    w("token usage")
    w("-" * 74)
    w(f"  {len(RECORDS)} judge calls, in {tin}, out {tout}")
    w(f"  anthropic {__import__('anthropic').__version__}, "
      f"python {platform.python_version()}")
    w(f"finished    : {datetime.now(timezone.utc).isoformat(timespec='seconds')}")

    with open(out, "w") as f:
        f.write(json.dumps({
            "record_type": "run_header",
            "utc": datetime.now(timezone.utc).isoformat(),
            "judge_model": args.model,
            "source": args.src,
            "answers": len(runs),
            "sighted_rubric": SIGHTED,
            "blind_rubric": BLIND,
            "note": "answers reused from the round-2 artifact; the agent is not re-run",
        }) + "\n")
        for r in RECORDS:
            f.write(json.dumps(r) + "\n")
    with open(txt, "w") as f:
        f.write("\n".join(lines) + "\n")
    print(f"\nwrote {txt}\nwrote {out}")


if __name__ == "__main__":
    main()
