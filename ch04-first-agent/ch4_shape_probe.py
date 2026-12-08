"""Ch 4 shape probe: repeat the SDK-shape findings Chapter 4's edge cases rest on.

Chapter 4's edge cases 1 to 3 cite three behaviours measured on 2026-08-28 in a
run that was not kept (the runs repository lists ch04's probe as absent):

  multi    "12 plus 8, and separately 7 times 6" returned two tool_use blocks
  partial  returning one tool_result for two tool_use blocks is a 400:
           messages.2: `tool_use` ids were found without `tool_result`
  reversed two tool_results in one user turn, in reverse order, are accepted
  is_error a tool_result with is_error=True comes back end_turn, the model
           acknowledging the failure and answering another way

This harness repeats each three times on the book's model, with the tool
schemas Chapter 4 prints, and writes one JSONL record per API call. A repeat
goes into a Measured findings row, never into the chapter.

PAID: about 20 calls. `estimate` prints the ceiling before anything is sent.
Hard stops: --max-calls (default 30) and max_tokens 1024 per call.

Usage:
    python scripts/ch4_shape_probe.py estimate
    python scripts/ch4_shape_probe.py selftest            # no key, no SDK call
    export ANTHROPIC_API_KEY=...
    python scripts/ch4_shape_probe.py run --model claude-opus-4-6 \\
        --out runs/ch4-shape-probe-<date>.jsonl > runs/ch4-shape-probe-<date>.txt
"""
import argparse
import json
import sys
import time
from datetime import datetime, timezone

REPS = 3
MAX_TOKENS = 1024

# Chapter 4's printed tools (chapter-04-your-first-agent.md, After and exercise)
LOOKUP = {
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
CALC = {"name": "calculate",
        "description": "Evaluate an arithmetic expression. Use for any calculation "
                       "on numbers you have already retrieved.",
        "input_schema": {"type": "object",
                         "properties": {"expression": {"type": "string"}},
                         "required": ["expression"]}}
TOOLS = [LOOKUP, CALC]

MULTI_PROMPT = "What is 12 plus 8, and separately 7 times 6?"
ERROR_PROMPT = "What is 12 * 45?"
ERROR_RESULT = "ZeroDivisionError: division by zero"

# Opus-tier rates in COST.md, USD per million tokens
RATE_IN, RATE_OUT = 5.00, 25.00
EST_CALLS, EST_IN, EST_OUT = 21, 900, 250


def calculate(expression: str) -> str:
    allowed = set("0123456789+-*/(). ")
    if not set(expression) <= allowed:
        return "unsupported expression"
    return str(eval(expression, {"__builtins__": {}}, {}))


class Budget(Exception):
    pass


class Probe:
    def __init__(self, client, model, out, max_calls):
        self.client, self.model, self.out = client, model, out
        self.max_calls, self.calls = max_calls, 0
        self.tin = self.tout = 0

    def create(self, probe, rep, step, messages):
        if self.calls >= self.max_calls:
            raise Budget(f"call limit {self.max_calls} reached")
        self.calls += 1
        rec = {"ts": datetime.now(timezone.utc).isoformat(), "probe": probe,
               "rep": rep, "step": step, "model": self.model,
               "n_messages": len(messages)}
        t0 = time.time()
        try:
            r = self.client.messages.create(model=self.model, max_tokens=MAX_TOKENS,
                                            tools=TOOLS, messages=messages)
        except Exception as e:      # the partial probe expects a 400
            rec.update(seconds=round(time.time() - t0, 3), error_type=type(e).__name__,
                       status_code=getattr(e, "status_code", None), error=str(e))
            self.out.write(json.dumps(rec) + "\n"); self.out.flush()
            return None, rec
        blocks = [b for b in r.content if b.type == "tool_use"]
        text = "".join(b.text for b in r.content if b.type == "text")
        self.tin += r.usage.input_tokens; self.tout += r.usage.output_tokens
        rec.update(seconds=round(time.time() - t0, 3), stop_reason=r.stop_reason,
                   model_returned=getattr(r, "model", None),
                   usage_input_tokens=r.usage.input_tokens,
                   usage_output_tokens=r.usage.output_tokens,
                   tool_calls=[{"name": b.name, "input": b.input} for b in blocks],
                   content_types=[b.type for b in r.content], text=text)
        self.out.write(json.dumps(rec) + "\n"); self.out.flush()
        return r, rec


def run_multi(p, rep):
    """multi, then partial and reversed off the same first response."""
    msgs = [{"role": "user", "content": MULTI_PROMPT}]
    r, rec = p.create("multi", rep, 0, msgs)
    blocks = [b for b in r.content if b.type == "tool_use"] if r else []
    print(f"multi    rep {rep}: {len(blocks)} tool_use blocks, stop={rec.get('stop_reason')}")
    if len(blocks) < 2:
        print(f"partial  rep {rep}: skipped, fewer than two blocks to return one of")
        print(f"reversed rep {rep}: skipped")
        return
    results = [{"type": "tool_result", "tool_use_id": b.id,
                "content": calculate(**b.input) if b.name == "calculate"
                else "no record"} for b in blocks]
    base = msgs + [{"role": "assistant", "content": r.content}]
    _, rec = p.create("partial", rep, 1, base + [{"role": "user", "content": results[:1]}])
    print(f"partial  rep {rep}: status={rec.get('status_code')} "
          f"{rec.get('error_type', 'accepted, stop=' + str(rec.get('stop_reason')))}")
    if "error" in rec:
        print(f"         error: {rec['error']}")
    _, rec = p.create("reversed", rep, 1,
                      base + [{"role": "user", "content": list(reversed(results))}])
    print(f"reversed rep {rep}: stop={rec.get('stop_reason')} "
          f"{'error ' + rec['error'] if 'error' in rec else 'text=' + repr(rec.get('text', ''))[:120]}")


def run_is_error(p, rep):
    msgs = [{"role": "user", "content": ERROR_PROMPT}]
    for step in range(5):
        r, rec = p.create("is_error", rep, step, msgs)
        if r is None or r.stop_reason != "tool_use":
            break
        msgs.append({"role": "assistant", "content": r.content})
        msgs.append({"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": b.id, "content": ERROR_RESULT,
             "is_error": True} for b in r.content if b.type == "tool_use"]})
    print(f"is_error rep {rep}: steps={step + 1} stop={rec.get('stop_reason')} "
          f"text={rec.get('text', '')[:160]!r}")


def estimate():
    cost = EST_CALLS * (EST_IN * RATE_IN + EST_OUT * RATE_OUT) / 1e6
    ceiling = 30 * (1500 * RATE_IN + MAX_TOKENS * RATE_OUT) / 1e6
    print(f"expected : ~{EST_CALLS} calls x ~{EST_IN} in / ~{EST_OUT} out = ${cost:.2f}")
    print(f"ceiling  : 30 calls x 1,500 in / {MAX_TOKENS} out (every call at max_tokens) = ${ceiling:.2f}")
    print(f"rates    : ${RATE_IN:.2f} / ${RATE_OUT:.2f} per million, Opus tier, COST.md")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["run", "estimate", "selftest"])
    ap.add_argument("--model")
    ap.add_argument("--out")
    ap.add_argument("--max-calls", type=int, default=30)
    a = ap.parse_args(argv)
    if a.cmd == "estimate":
        return estimate()
    if a.cmd == "selftest":
        return selftest()
    if not (a.model and a.out):
        ap.error("run needs --model and --out")
    from anthropic import Anthropic, __version__
    print(f"model {a.model}  sdk {__version__}  python {sys.version.split()[0]}  "
          f"{datetime.now(timezone.utc).isoformat()}")
    with open(a.out, "w") as out:
        p = Probe(Anthropic(), a.model, out, a.max_calls)
        try:
            for rep in range(1, REPS + 1):
                run_multi(p, rep)
            for rep in range(1, REPS + 1):
                run_is_error(p, rep)
        except Budget as e:
            print(f"STOPPED: {e}")
    cost = (p.tin * RATE_IN + p.tout * RATE_OUT) / 1e6
    print(f"calls {p.calls}  input {p.tin}  output {p.tout}  cost ${cost:.4f}")


# ---------------------------------------------------------------- self-test

def selftest():
    """Drive the harness with a scripted client. No key, no SDK, no call."""
    import io
    from types import SimpleNamespace as NS

    class Err(Exception):
        status_code = 400

    def tu(i, name, inp):
        return NS(type="tool_use", id=f"t{i}", name=name, input=inp)

    class Msgs:
        def create(self, model, max_tokens, tools, messages):
            last = messages[-1]["content"]
            use = NS(input_tokens=700, output_tokens=60)
            if messages[0]["content"] == MULTI_PROMPT:
                if len(messages) == 1:
                    return NS(stop_reason="tool_use", usage=use, content=[
                        tu(1, "calculate", {"expression": "12 + 8"}),
                        tu(2, "calculate", {"expression": "7 * 6"})])
                if len(last) == 1:
                    raise Err("messages.2: `tool_use` ids were found without `tool_result`")
                return NS(stop_reason="end_turn", usage=use,
                          content=[NS(type="text", text="20 and 42")])
            if len(messages) == 1:
                return NS(stop_reason="tool_use", usage=use,
                          content=[tu(3, "calculate", {"expression": "12 * 45"})])
            return NS(stop_reason="end_turn", usage=use,
                      content=[NS(type="text", text="The tool failed; 12 * 45 = 540.")])

    buf, log = io.StringIO(), io.StringIO()
    p = Probe(NS(messages=Msgs()), "stub", buf, 30)
    old, sys.stdout = sys.stdout, log
    try:
        for rep in range(1, REPS + 1):
            run_multi(p, rep)
        for rep in range(1, REPS + 1):
            run_is_error(p, rep)
    finally:
        sys.stdout = old
    recs = [json.loads(x) for x in buf.getvalue().splitlines()]
    checks = [
        ("one record per call", len(recs) == p.calls == 15),
        ("partial recorded as 400", all(r.get("status_code") == 400
                                        for r in recs if r["probe"] == "partial")),
        ("reversed recorded end_turn", all(r.get("stop_reason") == "end_turn"
                                           for r in recs if r["probe"] == "reversed")),
        ("is_error ends end_turn in 2 steps", [r["step"] for r in recs
                                               if r["probe"] == "is_error"] == [0, 1] * 3),
        ("multi saw two blocks", all(len(r["tool_calls"]) == 2
                                     for r in recs if r["probe"] == "multi")),
    ]
    p2 = Probe(NS(messages=Msgs()), "stub", io.StringIO(), 2)
    try:
        sys.stdout = io.StringIO(); run_multi(p2, 1); stopped = False
    except Budget:
        stopped = True
    finally:
        sys.stdout = old
    checks.append(("call limit stops the run", stopped and p2.calls == 2))
    for name, ok in checks:
        print(("PASS " if ok else "FAIL ") + name)
    if not all(ok for _, ok in checks):
        sys.exit(1)


if __name__ == "__main__":
    main()
