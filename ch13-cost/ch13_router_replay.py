#!/usr/bin/env python3
"""
Ch 13 router replay: what would a routing rule have done on this run?

No API calls. Every one of the seven scored questions was answered by both
models in the uncached arms, so a rule can be replayed against the record:
route the question, then look up what the model it was routed to actually
returned, whether the containment check credited it, and what it cost.

Sources, all uncached arms:
  capable  claude-opus-5               runs/ch13-cost-caching-2026-09-14.jsonl
  cheap    claude-haiku-4-5-20251001   runs/ch13-cost-caching-2026-09-15.jsonl
           (the row Chapter 13's table prints), plus 2026-09-14 and the three
           2026-10-14 repetitions, to show how much the cheap side moves.

Routers:
  all_cheap     every question is routine
  all_capable   no question is routine
  stakes_rule   a question is not routine if it names a high-stakes term:
                core router, emergency, Sev-1. Fixed here before the replay.
  hindsight     sends a question to the capable model only when the cheap
                model's printed run missed it. Not a router anyone can build,
                because it reads the answer key. It is the ceiling: the best
                any rule could do on this record.

Usage:
    python3 scripts/ch13_router_replay.py > runs/ch13-router-replay-<date>.txt
"""

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUNS = os.path.join(ROOT, "runs")

CAPABLE_RUN = "ch13-cost-caching-2026-09-14.jsonl"
CHEAP_RUN = "ch13-cost-caching-2026-09-15.jsonl"
CHEAP_REPEATS = ["ch13-cost-caching-2026-09-14.jsonl",
                 "ch13-cost-caching-2026-09-15.jsonl",
                 "ch13-cost-caching-2026-10-14-arm1-rep1.jsonl",
                 "ch13-cost-caching-2026-10-14-arm1-rep2.jsonl",
                 "ch13-cost-caching-2026-10-14-arm1-rep3.jsonl"]

HIGH_STAKES = ("core router", "emergency", "sev-1")


def is_routine(question: str) -> bool:
    q = question.lower()
    return not any(term in q for term in HIGH_STAKES)


def per_question(fname: str, family: str) -> dict:
    """question_id -> record, uncached arm, one model family."""
    out = {}
    for line in open(os.path.join(RUNS, fname)):
        d = json.loads(line)
        if d.get("record_type") or "question_id" not in d:
            continue
        if d.get("arm") != "uncached" or family not in d["model"]:
            continue
        out[d["question_id"]] = d
    return out


def main() -> int:
    cap = per_question(CAPABLE_RUN, "opus")
    cheap = per_question(CHEAP_RUN, "haiku")
    qids = sorted(cap)
    assert qids == sorted(cheap), "the two runs must cover the same questions"

    print("Ch 13 router replay, from records only (no API calls)")
    print(f"capable : {CAPABLE_RUN}, {cap[qids[0]]['model']}, uncached")
    print(f"cheap   : {CHEAP_RUN}, {cheap[qids[0]]['model']}, uncached")
    print(f"stakes rule terms: {', '.join(HIGH_STAKES)}")
    print()

    print("per question, credited by the containment check (Y/N) and cost")
    print("-" * 74)
    print(f"{'Q':<4}{'cheap':>7}{'capable':>9}{'cheap $':>11}{'capable $':>11}"
          f"  {'stakes rule':<12} question")
    for q in qids:
        c, k = cheap[q], cap[q]
        route = "cheap" if is_routine(k["question"]) else "capable"
        print(f"{q:<4}{'Y' if c['contains_gold_span'] else 'N':>7}"
              f"{'Y' if k['contains_gold_span'] else 'N':>9}"
              f"{c['cost_usd']:>11.5f}{k['cost_usd']:>11.5f}  {route:<12} "
              f"{k['question']}")
    print()

    routers = {
        "all_cheap": lambda q: True,
        "all_capable": lambda q: False,
        "stakes_rule": lambda q: is_routine(cap[q]["question"]),
        "hindsight": lambda q: cheap[q]["contains_gold_span"],
    }
    print("routers, replayed")
    print("-" * 74)
    print(f"{'router':<14}{'to capable':>11}{'credited':>10}{'cost $':>11}"
          f"{'x all_cheap':>13}")
    base = sum(cheap[q]["cost_usd"] for q in qids)
    for name, routine in routers.items():
        sent = [q for q in qids if not routine(q)]
        rec = {q: (cheap[q] if routine(q) else cap[q]) for q in qids}
        ok = sum(r["contains_gold_span"] for r in rec.values())
        cost = sum(r["cost_usd"] for r in rec.values())
        print(f"{name:<14}{len(sent):>11}{f'{ok}/{len(qids)}':>10}"
              f"{cost:>11.5f}{cost / base:>13.2f}")
    print()

    print("how much the cheap side moves: the same uncached arm, five runs")
    print("-" * 74)
    for fname in CHEAP_REPEATS:
        run = per_question(fname, "haiku")
        ok = sum(run[q]["contains_gold_span"] for q in qids)
        missed = [q for q in qids if not run[q]["contains_gold_span"]]
        print(f"{fname:<46}{f'{ok}/{len(qids)}':>6}  missed {' '.join(missed)}")
    both_missed = [q for q in qids if not cheap[q]["contains_gold_span"]
                   and not cap[q]["contains_gold_span"]]
    print()
    print(f"missed by both models in the printed runs: {' '.join(both_missed)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
