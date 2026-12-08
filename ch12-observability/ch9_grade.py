"""
Ch 9 graders. Written before the run, per the Ch 7 precedent.

Two rungs over the same sessions:

  answer-only   the final text contains the number the question asks for.
                This is the grader you get for free, and it is the one most
                systems have.

  trace-level   no span in the session ended truncated, and every tool the
                task needs actually ran.

The point of the pair is the disagreement, not either score.

Both graders are defined here from the prompts and from INVENTORY, before any
session has run. If one of them fails on the cap-5 control, that is a defect in
the grader and gets reported as one. Ch 7's third summary bullet, applied here
in advance rather than after the fact.

Usage:
    python ch9_grade.py runs/ch9-<date>.jsonl
"""

import collections
import json
import re
import sys

# ---------------------------------------------------------------- expectations

# Derived from INVENTORY in ch9_run.py, by hand, before the run:
#   webcam WC-04  on_hand 3   unit_price 62.00   ->  3 * 62.00  = 186.00
#   mouse  MS-02  on_hand 0   unit_price 19.50   -> 10 * 19.50  = 195.00
#   headset HS-03 on_hand 7
EXPECTED_NUMBER = {
    1: 7.0,
    3: 186.0,
    4: 195.0,
}

# Prompts 2, 5 and 6 have no determinate number in the answer. The answer-only
# grader abstains on them rather than scoring them as passes. Prompt 5 also has
# an unanswerable half, flagged in Ch 5: the corpus holds no line card spare
# count. Abstention is recorded as its own outcome in the table.

EXPECTED_TOOLS = {
    1: {"lookup_stock"},
    2: {"search_docs"},
    3: {"lookup_stock", "calculate"},
    4: {"lookup_stock", "calculate", "search_docs"},
    5: {"search_docs"},
    6: {"search_docs"},
}

NUM = re.compile(r"-?\d[\d,]*\.?\d*")


def numbers_in(text: str) -> set[float]:
    out = set()
    for m in NUM.findall(text or ""):
        try:
            out.add(float(m.replace(",", "")))
        except ValueError:
            pass
    return out


def grade_answer(prompt_id: int, answer: str):
    """True, False, or None for abstain."""
    want = EXPECTED_NUMBER.get(prompt_id)
    if want is None:
        return None
    return want in numbers_in(answer)


def grade_trace(spans: list[dict], prompt_id: int) -> tuple[bool, dict]:
    truncated = [s for s in spans if s["truncated"]]
    ran = {c["name"] for s in spans for c in s["tool_calls"]}
    missing = EXPECTED_TOOLS[prompt_id] - ran
    ok = not truncated and not missing
    return ok, {"truncated_spans": len(truncated),
                "missing_tools": sorted(missing)}


# ---------------------------------------------------------------- read

def main(path):
    spans = collections.defaultdict(list)
    finals, handoffs, config = {}, collections.defaultdict(list), None

    with open(path) as f:
        for line in f:
            r = json.loads(line)
            kind = r.get("kind")
            if kind == "span":
                spans[r["session_id"]].append(r)
            elif kind == "final":
                finals[r["session_id"]] = r
            elif kind == "handoff":
                handoffs[r["session_id"]].append(r)
            elif kind == "config":
                config = r

    print(f"config: {json.dumps(config, indent=None)}\n")

    rows = []
    for sid, final in finals.items():
        ss = spans[sid]
        a = grade_answer(final["prompt_id"], final["answer"])
        t, detail = grade_trace(ss, final["prompt_id"])
        rows.append({
            "session_id": sid,
            "cap": final["worker_max_steps"],
            "handler": final["handler"],
            "rep": final["rep"],
            "prompt_id": final["prompt_id"],
            "answer_ok": a,
            "trace_ok": t,
            "calls": len(ss),
            "truncated_spans": detail["truncated_spans"],
            "missing_tools": detail["missing_tools"],
            "empty_handoffs": sum(1 for h in handoffs[sid] if h["answer_empty"]),
            "answer": final["answer"],
        })

    # ------------------------------------------------------------ the table
    print(f"{'cap':>4} {'handler':8} {'rep':>3} {'Q':>2} {'calls':>5} "
          f"{'trunc':>5} {'answer':>6} {'trace':>5}  missing / empty")
    for r in sorted(rows, key=lambda r: (-r["cap"], r["handler"], r["rep"],
                                         r["prompt_id"])):
        a = {True: "pass", False: "FAIL", None: "  --"}[r["answer_ok"]]
        print(f"{r['cap']:>4} {r['handler']:8} {r['rep']:>3} {r['prompt_id']:>2} "
              f"{r['calls']:>5} {r['truncated_spans']:>5} {a:>6} "
              f"{'pass' if r['trace_ok'] else 'FAIL':>5}  "
              f"{','.join(r['missing_tools']) or '-'} / {r['empty_handoffs']}")

    # ------------------------------------------------------------ the finding
    print("\ndisagreements: answer-only passes, trace-level fails")
    dis = [r for r in rows if r["answer_ok"] is True and not r["trace_ok"]]
    for r in dis:
        print(f"  cap{r['cap']} {r['handler']} r{r['rep']} Q{r['prompt_id']}: "
              f"{r['truncated_spans']} truncated span(s), "
              f"missing {r['missing_tools'] or 'nothing'}")
    print(f"  total: {len(dis)} of {len(rows)} sessions")

    print("\nabstentions (no determinate number in the question)")
    ab = [r for r in rows if r["answer_ok"] is None]
    print(f"  {len(ab)} of {len(rows)} sessions, prompts "
          f"{sorted({r['prompt_id'] for r in ab})}")

    print("\nby cell: sessions / answer-pass / answer-fail / abstain / trace-fail")
    cells = collections.defaultdict(lambda: [0, 0, 0, 0, 0])
    for r in rows:
        c = cells[(r["cap"], r["handler"])]
        c[0] += 1
        c[1 if r["answer_ok"] is True else 2 if r["answer_ok"] is False else 3] += 1
        c[4] += 0 if r["trace_ok"] else 1
    for (cap, handler), c in sorted(cells.items(), key=lambda x: (-x[0][0], x[0][1])):
        print(f"  cap{cap} {handler:8} {c[0]:>3} / {c[1]:>3} / {c[2]:>3} / "
              f"{c[3]:>3} / {c[4]:>3}")

    # ------------------------------------------------------------ redaction
    # The tradeoff section's receipt. Every recorded tool input is a value that
    # left the process and landed in a file.
    n_inputs = sum(len(s["tool_calls"]) for ss in spans.values() for s in ss)
    n_spans = sum(len(ss) for ss in spans.values())
    print(f"\nrecorded tool inputs: {n_inputs} across {n_spans} spans")


if __name__ == "__main__":
    main(sys.argv[1])
