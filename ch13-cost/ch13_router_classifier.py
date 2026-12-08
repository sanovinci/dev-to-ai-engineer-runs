#!/usr/bin/env python3
"""
Ch 13 router, third kind: ask the cheap model to classify the question first.

ch13_router_replay.py replayed two rules that need no model call. Ch 13 says
a third kind of router asks the cheap model whether a question is routine,
for one more call per question, and that it had not been measured. This
measures it, then replays its decisions against the same records as the
other rules, so the four rows of the chapter's table can be compared.

The classifier is Ch 3's typed call: messages.parse with a Literal field, so
its answer is one of two strings or an exception.

Fixed here before any call:
  model     claude-haiku-4-5-20251001, the cheap model of Ch 13's run
  prompt    CLASSIFY below, unchanged across passes
  passes    3 over the seven scored questions, to see whether the
            classifier's own labels move between passes (it is a sample)
  replay    a question labelled routine is answered by the cheap model's
            printed run (2026-09-15), hard by the capable model's (2026-09-14)
  cost      the routed answer's logged cost plus the classifier call, at the
            Haiku rates printed in Ch 13 ($1 in, $5 out per million tokens)

Prediction, written before the run: the classifier labels the core-router and
emergency questions hard and lands near the stakes rule's routing, so the
score stays 5/7 (the ceiling, since both models miss Q2 and Q5) and the cost
lands between all-Haiku and the stakes rule, plus about 7 small calls.

Usage:
    python scripts/ch13_router_classifier.py \\
        --out runs/ch13-router-classifier-<date>.jsonl \\
        | tee runs/ch13-router-classifier-<date>.txt
"""

import argparse
import json
import os
import platform
import sys
import time
from datetime import datetime, timezone
from typing import Literal

import anthropic
from pydantic import BaseModel

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ch13_router_replay import CAPABLE_RUN, CHEAP_RUN, per_question  # noqa: E402

CHEAP_MODEL = "claude-haiku-4-5-20251001"
RATE_IN, RATE_OUT = 1.00, 5.00          # USD per million tokens, Ch 13's table
PASSES = 3

CLASSIFY = (
    "You route questions for a network operations assistant that answers from "
    "the team's procedures and policies. Label the question routine if a fast, "
    "inexpensive model can answer it reliably from the documentation, or hard "
    "if a mistake would be costly or the answer needs careful reading across "
    "documents.\n\nQuestion: {q}"
)


class Route(BaseModel):
    route: Literal["routine", "hard"]


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv[1:])

    cap = per_question(CAPABLE_RUN, "opus")
    cheap = per_question(CHEAP_RUN, "haiku")
    qids = sorted(cap)
    client = anthropic.Anthropic()
    out = open(args.out, "w")

    def write(obj):
        out.write(json.dumps(obj) + "\n")
        out.flush()

    header = {"record_type": "run_header",
              "utc": datetime.now(timezone.utc).isoformat(),
              "model": CHEAP_MODEL, "passes": PASSES, "prompt": CLASSIFY,
              "replay_capable": CAPABLE_RUN, "replay_cheap": CHEAP_RUN,
              "sdk": anthropic.__version__,
              "python": platform.python_version()}
    write(header)
    print(f"Ch 13 classifier router, {CHEAP_MODEL}, {PASSES} passes")
    print(f"replayed against {CHEAP_RUN} (cheap) and {CAPABLE_RUN} (capable)")
    print()

    passes = []
    for p in range(1, PASSES + 1):
        labels, classify_cost = {}, 0.0
        for q in qids:
            t0 = time.time()
            rec = {"pass": p, "question_id": q, "question": cap[q]["question"]}
            try:
                r = client.messages.parse(
                    model=CHEAP_MODEL, max_tokens=64,
                    messages=[{"role": "user",
                               "content": CLASSIFY.format(q=cap[q]["question"])}],
                    output_format=Route)
                rec["route"] = r.parsed_output.route if r.parsed_output else None
                rec["usage_input_tokens"] = r.usage.input_tokens
                rec["usage_output_tokens"] = r.usage.output_tokens
                rec["request_id"] = r._request_id
                rec["cost_usd"] = round((r.usage.input_tokens * RATE_IN
                                         + r.usage.output_tokens * RATE_OUT) / 1e6, 6)
            except Exception as e:      # recorded, not hidden
                rec["route"] = None
                rec["error"] = f"{type(e).__name__}: {str(e)[:200]}"
                rec["cost_usd"] = 0.0
            rec["seconds"] = round(time.time() - t0, 3)
            write(rec)
            labels[q] = rec["route"]
            classify_cost += rec["cost_usd"]
        # an unlabelled question goes to the capable model: fail toward safety
        routed = {q: (cheap[q] if labels[q] == "routine" else cap[q]) for q in qids}
        credited = sum(r["contains_gold_span"] for r in routed.values())
        answer_cost = sum(r["cost_usd"] for r in routed.values())
        summary = {"record_type": "pass_summary", "pass": p,
                   "labels": labels,
                   "to_capable": sum(1 for q in qids if labels[q] != "routine"),
                   "credited": credited, "n": len(qids),
                   "classify_cost_usd": round(classify_cost, 6),
                   "answer_cost_usd": round(answer_cost, 6),
                   "total_cost_usd": round(classify_cost + answer_cost, 6)}
        write(summary)
        passes.append(summary)
        print(f"pass {p}: " + "  ".join(f"{q}={labels[q]}" for q in qids))
        print(f"        to capable {summary['to_capable']}, credited "
              f"{credited}/{len(qids)}, classify ${classify_cost:.5f} + answers "
              f"${answer_cost:.5f} = ${summary['total_cost_usd']:.5f}")

    base = sum(cheap[q]["cost_usd"] for q in qids)
    print()
    print(f"all-cheap baseline: ${base:.5f}")
    for s in passes:
        print(f"pass {s['pass']}: {s['total_cost_usd'] / base:.2f}x all-cheap")
    same = all(s["labels"] == passes[0]["labels"] for s in passes)
    print(f"labels identical across passes: {same}")
    out.close()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
