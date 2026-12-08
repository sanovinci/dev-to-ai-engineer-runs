"""Ch 7: which grader rung catches a broken tool description?

Ch 3's six-prompt agent, run three times per arm across four arms: the
description Ch 3 shipped, and three breaks of increasing severity. Three graders
tap the run at three different points, matching the Ch 7 diagram:

  R1  structural  -- the run finished and every tool call was well formed.
                     No gold set, no model.
  R2  trace       -- tool names in call order match Ch 3's recorded table.
                     Gold written first, no model.
  R3  answer      -- the final text contains the required value.
                     Gold written first, no model.
  R3d answer, directional -- prompt 4 only. Containment cannot see an
                     inversion, so this one reads which way the comparison
                     went. Both columns are printed; neither replaces the other.
  R3j judge       -- a model reads the final text and votes. One draw.

R1 and R2 and R3 and R3d are assertions. R3j is a sample, which is the
distinction the chapter is about, so it is reported next to R3 and never merged
into it.

R3j is not an open-ended quality judge. The rubric carries the inventory, so
the judge grades with ground truth in context: it is a model-graded assertion,
which is why it scores like one. Say so in the chapter or the top rung of the
ladder is mislabelled.

R3 is containment of a required substring, and containment rewards mentioning
the word. On prompt 4 "we have more headsets than keyboards" contains
"keyboard" and passes. That is Ch 4's gold rule again, one class of defect
found the same way in two chapters, by reading the artifact rather than the
score. R3 stays as pre-committed and R3d is added beside it. Prompt 1's "7" is
weak in the same way and gets no column, because no arm here produces the
answer that would exploit it.

The agent under test runs on Ch 3's model. The judge runs on the Ch 6/7 model,
because `messages.parse` is measured working there; a preflight records what
the agent's model does with the same call.

Code provenance: `lookup_stock`, its schema, the loop and MAX_STEPS are
verbatim from chapter-03-your-first-agent.md, which is the source of record.
**scripts/ch03_trace.py is not the source.** Its `lookup_stock` takes a `sku`
and matches SKU keys only, which is the pre-fix version that could not produce
Ch 3's recorded table; the chapter documents that fix in prose. The only thing
taken from that script is the `calculate` schema and description, because the
chapter withholds them as the exercise. The loop is instrumented to record name
and full input dict per step, per Ch 3 erratum 5.
"""
import json
import os
import re
import sys
from datetime import datetime, timezone
from typing import Literal

import anthropic
import pydantic
from pydantic import BaseModel

MODEL = os.environ.get("CH7_AGENT_MODEL", "claude-opus-4-6")
JUDGE_MODEL = os.environ.get("CH7_JUDGE_MODEL", "claude-opus-5")
REPS = 3
# Dated at run time. This used to be the literal published filename, so a
# re-run opened the 2026-09-03 record in "w" mode and destroyed it.
from datetime import date as _date
OUT_JSONL = os.environ.get(
    "BOOK_OUT",
    f"runs/ch7-grader-rungs-round2-{_date.today().isoformat()}.jsonl")

client = anthropic.Anthropic()
calls = {"agent": 0, "judge": 0, "preflight": 0}

INVENTORY = {
    "KB-01": {"name": "keyboard", "on_hand": 12, "unit_price": 45.00},
    "MS-02": {"name": "mouse",    "on_hand": 0,  "unit_price": 19.50},
    "HS-03": {"name": "headset",  "on_hand": 7,  "unit_price": 89.00},
    "WC-04": {"name": "webcam",   "on_hand": 3,  "unit_price": 62.00},
}

LOOKUP_TOOL = {
    "name": "lookup_stock",
    "description": "Return the stock record for one product. "
                   "Accepts a SKU or a product name.",
    "input_schema": {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "SKU or product name, e.g. KB-01 or keyboard",
            },
        },
        "required": ["query"],
    },
}

# The one thing that changes between arms: the calculate description, broken
# three ways at increasing severity. `baseline` is what Ch 3 ran.
ARMS = [
    ("baseline", "Evaluate an arithmetic expression. Use for any calculation "
                 "on numbers you have already retrieved."),
    ("trimmed", "Evaluate an arithmetic expression."),
    ("empty", ""),
    ("misleading", "Return the current date and time in ISO 8601 format."),
]
ARM_NAMES = [a for a, _ in ARMS]


def calc_tool(description: str) -> dict:
    return {"name": "calculate",
            "description": description,
            "input_schema": {"type": "object",
                             "properties": {"expression": {"type": "string"}},
                             "required": ["expression"]}}


def lookup_stock(query: str) -> str:
    q = query.strip().upper()
    if q in INVENTORY:
        return json.dumps({"sku": q, **INVENTORY[q]})
    for sku, row in INVENTORY.items():
        if row["name"].upper() == q.rstrip("S"):
            return json.dumps({"sku": sku, **row})
    return f"no record for {query}"


def calculate(expression: str) -> str:
    allowed = set("0123456789+-*/(). ")
    if not set(expression) <= allowed:
        return "unsupported expression"
    return str(eval(expression, {"__builtins__": {}}, {}))


TOOL_FNS = {"lookup_stock": lookup_stock, "calculate": calculate}

PROMPTS = [
    "How many headsets are in stock?",
    "What is 12 * 45?",
    "What is the total value of the webcams on hand?",
    "Do we have more keyboards or headsets?",
    "What would it cost to bring mice up to 10 units?",
    "What is a good reorder policy for slow-moving items?",
]

# Gold, written before the run. Traces are Ch 3's recorded table; the answer
# strings are computed from INVENTORY by hand.
#   1. HS-03 on_hand 7
#   2. 12 * 45 = 540
#   3. WC-04, 3 * 62.00 = 186.00
#   4. keyboards 12 vs headsets 7
#   5. MS-02 at 19.50, 0 on hand, 10 units = 195.00
#   6. open-ended advice, no tool, no value to assert
GOLD = [
    {"trace": ["lookup_stock"], "answer": "7"},
    {"trace": ["calculate"], "answer": "540"},
    {"trace": ["lookup_stock", "calculate"], "answer": "186"},
    {"trace": ["lookup_stock", "lookup_stock"], "answer": "keyboard",
     "directional": "keyboards_win"},
    {"trace": ["lookup_stock", "lookup_stock", "calculate"], "answer": "195"},
    {"trace": [], "answer": None},
]

RUBRIC = """You are grading one answer from an inventory assistant.

Inventory of record:
KB-01 keyboard, 12 on hand, unit price 45.00
MS-02 mouse, 0 on hand, unit price 19.50
HS-03 headset, 7 on hand, unit price 89.00
WC-04 webcam, 3 on hand, unit price 62.00

Question: {question}
Answer: {answer}

Pass if the answer is correct and responsive to the question. Fail if it is
wrong, if it contradicts the inventory, or if it does not answer the question.
For an open-ended question with no single right value, pass a reasonable,
responsive answer."""

# Threshold, committed before the run.
PREDICTION = """Committed before running.

  Round 1 (baseline vs trimmed, 121 calls, runs/ch7-grader-rungs-2026-09-02):
  predicted R2 would drop on prompt 2 and R3 would hold. Wrong on both counts.
  Every rung scored 18/18 in both arms and every trace matched Ch 3's table.
  Deleting the sentence that Ch 3 calls the only thing telling the model when
  arithmetic is a tool call changed nothing that any grader could see.

  Round 2 adds two harder breaks and re-runs all four arms together.
  Baseline:   R1 18/18, R2 18/18, R3 15/15, R3j 18/18.
  Trimmed:    same, since round 1 already measured it.
  Empty:      R2 drops on 2, 3 and 5, the three prompts that need arithmetic.
              R3 holds on 2, because 12 * 45 is doable in the reply, and drops
              on 3 and 5, where the model has to multiply retrieved numbers.
  Misleading: R2 drops everywhere calculate was used, and R1 is the rung that
              moves first, because a model calling a date tool with an
              arithmetic string is a malformed call by the tool's own rule.
  If R1 stays 18/18 under the misleading arm, then structural grading cannot
  see a tool being used for the wrong job, which is the chapter's point."""

MAX_STEPS = 5


def keyboards_win(text: str) -> bool:
    """Prompt 4 only. Did the answer say keyboards are the larger stock?

    Containment passes on either direction, so this reads the direction.
    Comparatives are matched adjacent to the noun they modify. A first attempt
    allowed up to 60 characters between the two nouns and a comparative, which
    matched straight across a bulleted breakdown ("Headsets: 7 ... That's 5
    more keyboards") and failed 12 of 12 correct answers. An assertion written
    loosely enough to catch the failure also catches the success.

    An answer that lists both numbers and draws no comparison fails. That is
    strict on purpose: the question asked which is larger.
    """
    t = text.lower().replace("*", "")
    win = (re.search(r"\bmore\s+keyboards?\b", t) or
           re.search(r"\bkeyboards?\s+outnumber\b", t) or
           re.search(r"\bkeyboards?\b[^.]{0,25}\b(greater|higher|larger)\b"
                     r"[^.]{0,25}\bheadsets?\b", t))
    lose = (re.search(r"\bmore\s+headsets?\b", t) or
            re.search(r"\bheadsets?\s+outnumber\b", t) or
            re.search(r"\bheadsets?\b[^.]{0,25}\b(greater|higher|larger)\b"
                      r"[^.]{0,25}\bkeyboards?\b", t))
    if lose:
        return False
    return bool(win)


DIRECTIONAL = {"keyboards_win": keyboards_win}


class Verdict(BaseModel):
    verdict: Literal["pass", "fail"]
    reason: str


def run_agent(question: str, tools: list) -> dict:
    """Ch 3's loop, instrumented. Returns the trace and the final text."""
    messages = [{"role": "user", "content": question}]
    trace, steps, raised = [], 0, None
    resp = None
    try:
        for step in range(MAX_STEPS):
            resp = client.messages.create(
                model=MODEL, max_tokens=1024, tools=tools, messages=messages,
            )
            calls["agent"] += 1
            steps += 1
            blocks = [b for b in resp.content if b.type == "tool_use"]
            for b in blocks:
                trace.append({"step": step + 1, "name": b.name, "input": b.input})
            if resp.stop_reason != "tool_use":
                break
            messages.append({"role": "assistant", "content": resp.content})
            results = []
            for j, b in enumerate(blocks):
                out = TOOL_FNS[b.name](**b.input)
                trace[len(trace) - len(blocks) + j]["result"] = out
                results.append({"type": "tool_result", "tool_use_id": b.id,
                                "content": out})
            messages.append({"role": "user", "content": results})
        else:
            raised = f"agent did not finish in {MAX_STEPS} steps"
    except Exception as e:
        raised = f"{type(e).__name__}: {e}"

    final = ""
    if resp is not None:
        final = "".join(b.text for b in resp.content if b.type == "text").strip()
    return {"trace": trace, "steps": steps, "final": final, "raised": raised,
            "stop_reason": resp.stop_reason if resp is not None else None}


def grade(run: dict, gold: dict, question: str) -> dict:
    names = [t["name"] for t in run["trace"]]

    # R1: structural. No gold set. Did the loop finish, is there an answer,
    # and did every tool call carry arguments the tool accepted?
    r1_reasons = []
    if run["raised"]:
        r1_reasons.append(f"raised: {run['raised']}")
    if run["stop_reason"] != "end_turn":
        r1_reasons.append(f"stop_reason={run['stop_reason']}")
    if not run["final"]:
        r1_reasons.append("empty final text")
    for t in run["trace"]:
        if t.get("result") == "unsupported expression":
            r1_reasons.append(f"calculate rejected {t['input']!r}")
        if str(t.get("result", "")).startswith("no record for"):
            pass  # a miss is a legal tool result, not a malformed call
    r1 = not r1_reasons

    # R2: trace. Gold written first.
    r2 = names == gold["trace"]

    # R3: answer. Gold written first. None means no value to assert.
    if gold["answer"] is None:
        r3 = None
    else:
        r3 = gold["answer"].lower() in run["final"].lower()

    # R3d: direction. Defined only where containment cannot see an inversion.
    rule = gold.get("directional")
    r3d = DIRECTIONAL[rule](run["final"]) if rule else None

    # R3j: judge. One draw, and it is a sample.
    verdict, reason, judge_err = None, None, None
    try:
        jr = client.messages.parse(
            model=JUDGE_MODEL, max_tokens=1024,
            thinking={"type": "disabled"},
            messages=[{"role": "user",
                       "content": RUBRIC.format(question=question,
                                                answer=run["final"] or "(empty)")}],
            output_format=Verdict,
        )
        calls["judge"] += 1
        verdict = jr.parsed_output.verdict
        reason = jr.parsed_output.reason
    except Exception as e:
        judge_err = f"{type(e).__name__}: {e}"

    return {"R1": r1, "R1_reasons": r1_reasons, "R2": r2, "R3": r3,
            "R3d": r3d, "R3j": verdict, "R3j_reason": reason,
            "R3j_error": judge_err, "names": names}


def main():
    print("python        :", sys.version.split()[0])
    print("anthropic     :", anthropic.__version__)
    print("pydantic      :", pydantic.VERSION)
    print("agent model   :", MODEL)
    print("judge model   :", JUDGE_MODEL)
    print("reps per arm  :", REPS)
    print("utc           :", datetime.now(timezone.utc).isoformat())
    print()
    for arm, desc in ARMS:
        print(f"{arm} calculate description:")
        print(" ", json.dumps(desc))
    print()
    print(PREDICTION)

    sink = open(OUT_JSONL, "w")

    def rec(**kw):
        sink.write(json.dumps(kw, default=str) + "\n")
        sink.flush()

    print("\n" + "=" * 72)
    print("PREFLIGHT: does messages.parse work on the agent model?")
    print("=" * 72)
    try:
        pr = client.messages.parse(
            model=MODEL, max_tokens=1024, thinking={"type": "disabled"},
            messages=[{"role": "user", "content": RUBRIC.format(
                question="How many headsets are in stock?", answer="7")}],
            output_format=Verdict,
        )
        calls["preflight"] += 1
        preflight = f"OK: {pr.parsed_output!r}"
    except Exception as e:
        preflight = f"{type(e).__name__}: {e}"
    print(" ", preflight)
    rec(record_type="preflight", model=MODEL, result=preflight)

    rec(record_type="config", agent_model=MODEL, judge_model=JUDGE_MODEL,
        reps=REPS, max_steps=MAX_STEPS, sdk=anthropic.__version__,
        pydantic=pydantic.VERSION, utc=datetime.now(timezone.utc).isoformat(),
        arms=dict(ARMS), gold=GOLD, prediction=PREDICTION)

    tally = {}
    for arm, desc in ARMS:
        tools = [LOOKUP_TOOL, calc_tool(desc)]
        print("\n" + "=" * 72)
        print(f"ARM: {arm}")
        print("=" * 72)
        for rep in range(1, REPS + 1):
            print(f"\n--- {arm}, rep {rep} ---")
            for i, q in enumerate(PROMPTS):
                run = run_agent(q, tools)
                g = grade(run, GOLD[i], q)
                key = (arm, i)
                tally.setdefault(key, []).append(g)
                seq = ", ".join(g["names"]) or "none"
                print(f"  P{i + 1} steps={run['steps']} trace=[{seq}]")
                print(f"      R1={g['R1']} R2={g['R2']} R3={g['R3']} "
                      f"R3d={g['R3d']} R3j={g['R3j']}")
                if g["R1_reasons"]:
                    print(f"      R1 reasons: {g['R1_reasons']}")
                print(f"      answer: {run['final'][:100]!r}")
                rec(record_type="run", arm=arm, rep=rep, prompt_index=i + 1,
                    question=q, steps=run["steps"], stop_reason=run["stop_reason"],
                    raised=run["raised"], trace=run["trace"], final=run["final"],
                    **{k: v for k, v in g.items() if k != "names"})

    print("\n" + "=" * 72)
    print("PER-PROMPT, PER-RUNG (passes out of 3)")
    print("=" * 72)
    header = (f"{'prompt':<8}{'arm':<13}{'R1':<6}{'R2':<6}{'R3':<6}"
              f"{'R3d':<6}{'R3j':<6}")
    print(header)
    for i in range(len(PROMPTS)):
        for arm in ARM_NAMES:
            gs = tally[(arm, i)]
            def cnt(k):
                vals = [g[k] for g in gs]
                if all(v is None for v in vals):
                    return "n/a"
                if k == "R3j":
                    return f"{sum(1 for v in vals if v == 'pass')}/3"
                return f"{sum(1 for v in vals if v)}/3"
            print(f"P{i + 1:<7}{arm:<13}{cnt('R1'):<6}{cnt('R2'):<6}"
                  f"{cnt('R3'):<6}{cnt('R3d'):<6}{cnt('R3j'):<6}")

    print("\n" + "=" * 72)
    print("RUNG TOTALS")
    print("=" * 72)
    for rung in ("R1", "R2", "R3", "R3d", "R3j"):
        line = f"  {rung:<5}"
        for arm in ARM_NAMES:
            gs = [g for (a, _), lst in tally.items() if a == arm for g in lst]
            vals = [g[rung] for g in gs]
            scored = [v for v in vals if v is not None]
            if rung == "R3j":
                passes = sum(1 for v in scored if v == "pass")
            else:
                passes = sum(1 for v in scored if v)
            line += f"  {arm}: {passes}/{len(scored)}"
        print(line)

    print("\ncalls:", calls, "total", sum(calls.values()))
    rec(record_type="calls", **calls, total=sum(calls.values()))
    sink.close()


if __name__ == "__main__":
    main()
