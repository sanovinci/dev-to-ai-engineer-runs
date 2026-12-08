"""
Ch 9 run: the same orchestrator, two cap handlers, spans emitted at write time.

Forked from ch5_run.py. The corpus, the tools, the workers, the orchestrator
system prompt and the six prompts are Ch 5's, unchanged, so a step count here
is comparable to a step count there. Three things are new:

  1. WORKER_MAX_STEPS is separate from ORCH_MAX_STEPS. Ch 5 used one constant
     for both, so the caps composed. Here the worker cap is the instrument.

  2. Two cap handlers. `honest` is Ch 5's, which returns cap_exceeded and is
     wrapped in a tool_result with is_error. `silent` falls through the loop
     and returns the worker's last assistant text as an ordinary answer.

  3. Every messages.create emits a span with a parent, and the loop writes
     `truncated` into the span at the moment it knows. It is not inferred at
     read time, because at read time it is not always recoverable.

Usage:
    export ANTHROPIC_API_KEY=...
    python ch9_run.py --model <model-id> --plan          # wall clock estimate, no calls
    python ch9_run.py --model <model-id> --smoke --out runs/ch9-smoke.jsonl
    python ch9_run.py --model <model-id> --out runs/ch9-<date>.jsonl

Requires: anthropic, fastembed, numpy, and corpus/mops.md from Ch 4.
"""

import argparse
import itertools
import json
import os
import time
from datetime import datetime, timezone

import numpy as np
from anthropic import Anthropic
from fastembed import TextEmbedding
from huggingface_hub import snapshot_download

# ---------------------------------------------------------------- config

ORCH_MAX_STEPS = 5      # Ch 5's cap, unchanged. Deepest orchestrator step
                        # observed in the Ch 5 artifacts is 2, so this never
                        # fires and is not the subject of this run.
EMBED_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
CACHE_DIR = ".fastembed_cache"
# The string above resolves to this repo. fastembed downloads its latest
# commit, and the repo changed after this book's runs, so pin the commit.
EMBED_REPO = "qdrant/all-MiniLM-L6-v2-onnx"
EMBED_REVISION = "5f1b8cd78bc4fb444dd171e59b18f3a3af89a079"
CORPUS_PATH = "corpus/mops.md"

# Measured in Ch 5: orchestrator arm, 32 calls, 135.8s wall clock.
SECONDS_PER_CALL = 135.8 / 32

client = Anthropic()

# ---------------------------------------------------------------- corpus

def chunk_fixed(text: str, size: int = 500, overlap: int = 50) -> list[dict]:
    out, start, step = [], 0, size - overlap
    while start < len(text):
        out.append({"start": start, "end": min(start + size, len(text)),
                    "text": text[start:start + size]})
        start += step
    return out


_path = snapshot_download(EMBED_REPO, revision=EMBED_REVISION,
                          cache_dir=CACHE_DIR,
                          allow_patterns=["*.json", "*.onnx"])
_model = TextEmbedding(model_name=EMBED_MODEL, cache_dir=CACHE_DIR,
                       specific_model_path=_path)


def embed(texts: list[str]) -> np.ndarray:
    return np.array(list(_model.embed(texts)), dtype=np.float32)


CORPUS = open(CORPUS_PATH).read()
CHUNKS = chunk_fixed(CORPUS)
CHUNK_VECS = embed([c["text"] for c in CHUNKS])
assert np.allclose(np.linalg.norm(CHUNK_VECS, axis=1), 1.0, atol=1e-5), \
    "vectors are not unit length; `vecs @ q` is no longer cosine similarity"

# ---------------------------------------------------------------- tools

INVENTORY = {
    "KB-01": {"name": "keyboard", "on_hand": 12, "unit_price": 45.00},
    "MS-02": {"name": "mouse",    "on_hand": 0,  "unit_price": 19.50},
    "HS-03": {"name": "headset",  "on_hand": 7,  "unit_price": 89.00},
    "WC-04": {"name": "webcam",   "on_hand": 3,  "unit_price": 62.00},
}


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
    return str(eval(expression, {"__builtins__": {}}, {}))   # offline only


TOP_K = 3


def search_docs(question: str, k: int = None) -> str:
    k = TOP_K if k is None else k
    q = embed([question])[0]
    scores = CHUNK_VECS @ q
    top = scores.argsort()[::-1][:k]
    return "\n\n---\n\n".join(CHUNKS[i]["text"] for i in top)


TOOL_FNS = {"lookup_stock": lookup_stock,
            "calculate": calculate,
            "search_docs": search_docs}

T_LOOKUP = {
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

T_CALC = {
    "name": "calculate",
    "description": "Evaluate one arithmetic expression. "
                   "Use for multiplication, addition, and totals.",
    "input_schema": {
        "type": "object",
        "properties": {
            "expression": {"type": "string",
                           "description": "e.g. 3 * 62.0"},
        },
        "required": ["expression"],
    },
}

T_SEARCH = {
    "name": "search_docs",
    "description": "Search the network operations procedures and policies. "
                   "Returns the three most relevant passages.",
    "input_schema": {
        "type": "object",
        "properties": {
            "question": {"type": "string",
                         "description": "the question, in full"},
        },
        "required": ["question"],
    },
}

# ---------------------------------------------------------------- spans

RECORDS = []
RUN_ID = datetime.now(timezone.utc).isoformat(timespec="seconds")
_span_counter = itertools.count(1)


def new_span_id() -> str:
    return f"s{next(_span_counter):04d}"


JOURNAL = None          # append-only crash log, opened in main()


def journal(rec: dict) -> None:
    """Write one line to the crash log and flush it.

    Erratum 29 prescribed the shape `ch7_grader_rungs.py` uses: a sink
    opened once and flushed per record. That harness never touches a
    record after writing it. This one does, in `mark_truncated`, so a
    write-once-per-record sink would drop every truncation mark. The
    journal is therefore append-only and carries a correction as its own
    line rather than rewriting the line it corrects, which is the same
    discipline this chapter argues for everywhere else.

    `args.out` is still written at the end and is still the authoritative
    artifact. The journal exists so that a crash at session 47 of 48
    leaves 47 sessions on disk rather than nothing.
    """
    if JOURNAL is None:
        return
    JOURNAL.write(json.dumps(rec, default=str) + "\n")
    JOURNAL.flush()


def emit(record: dict) -> None:
    rec = {"run_id": RUN_ID, **record}
    RECORDS.append(rec)
    journal(rec)


def counted_create(*, session, loop, step, parent, messages, tools,
                   system=None):
    """One create call. Returns (response, span_id).

    The span is appended before the caller has decided what the response means,
    so `truncated` starts False and the loop patches it if the cap fires. That
    ordering is the point: the loop knows, and the reader of the file later
    cannot always work it out.
    """
    kw = {"model": MODEL, "max_tokens": 1024, "tools": tools,
          "messages": messages}
    if system:
        kw["system"] = system

    count_kw = {k: v for k, v in kw.items() if k != "max_tokens"}
    tokens = client.messages.count_tokens(**count_kw).input_tokens

    t0 = time.time()
    resp = client.messages.create(**kw)
    elapsed = time.time() - t0

    span_id = new_span_id()
    calls = [{"name": b.name, "input": b.input}
             for b in resp.content if b.type == "tool_use"]
    emit({
        "kind": "span",
        "span_id": span_id,
        "parent_span_id": parent,
        "session_id": session["id"],
        "prompt_id": session["prompt_id"],
        "handler": session["handler"],
        "worker_max_steps": session["worker_max_steps"],
        "rep": session["rep"],
        "loop": loop,
        "step": step,
        "input_tokens": tokens,
        "usage_input_tokens": resp.usage.input_tokens,
        "usage_output_tokens": resp.usage.output_tokens,
        "n_messages": len(messages),
        "tools_available": [t["name"] for t in tools],
        "tool_calls": calls,
        "stop_reason": resp.stop_reason,
        "text": text_of(resp),
        "truncated": False,
        "seconds": round(elapsed, 3),
    })
    return resp, span_id


def mark_truncated(span_id: str) -> None:
    for r in reversed(RECORDS):
        if r.get("span_id") == span_id:
            r["truncated"] = True
            journal({"run_id": RUN_ID, "kind": "correction",
                     "span_id": span_id, "truncated": True})
            return
    raise KeyError(span_id)


def text_of(resp) -> str:
    return "".join(b.text for b in resp.content if b.type == "text")

# ---------------------------------------------------------------- workers

WORKERS = {
    "inventory": {
        "system": "You answer questions about product stock levels and "
                  "prices. Use your tools. Report exactly what the tools "
                  "returned.",
        "tools": [T_LOOKUP, T_CALC],
    },
    "docs": {
        "system": "You answer questions from the network operations "
                  "documents. Use your tool. Quote the passage you relied "
                  "on. If the documents do not contain the answer, say so.",
        "tools": [T_SEARCH],
    },
}


def run_worker(session, name, task, parent) -> dict:
    """Returns a structured result. The orchestrator does not see this
    history."""
    spec = WORKERS[name]
    messages = [{"role": "user", "content": task}]
    last_text = ""
    last_span = None
    for step in range(session["worker_max_steps"]):
        resp, span = counted_create(session=session, loop=f"worker:{name}",
                                    step=step, parent=parent,
                                    messages=messages, tools=spec["tools"],
                                    system=spec["system"])
        last_span = span
        if text_of(resp):
            last_text = text_of(resp)
        if resp.stop_reason != "tool_use":
            return {"worker": name, "status": "ok", "answer": text_of(resp)}
        messages.append({"role": "assistant", "content": resp.content})
        results = [
            {"type": "tool_result", "tool_use_id": b.id,
             "content": TOOL_FNS[b.name](**b.input)}
            for b in resp.content if b.type == "tool_use"
        ]
        messages.append({"role": "user", "content": results})

    mark_truncated(last_span)

    if session["handler"] == "honest":
        # Ch 5's handler, verbatim in behaviour. The orchestrator is told.
        return {"worker": name, "status": "cap_exceeded", "answer": None,
                "detail": f"worker did not finish in "
                          f"{session['worker_max_steps']} steps"}

    # Loop finished. Return what the worker produced.
    return {"worker": name, "status": "ok", "answer": last_text}


ORCH_TOOLS = [{
    "name": f"ask_{n}",
    "description": {
        "inventory": "Delegate a question about product stock levels or "
                     "prices.",
        "docs": "Delegate a question about network operations procedures "
                "or policies.",
    }[n],
    "input_schema": {
        "type": "object",
        "properties": {
            "task": {
                "type": "string",
                "description": "the question, in full, self-contained",
            },
        },
        "required": ["task"],
    },
} for n in WORKERS]

ORCH_SYSTEM = ("You coordinate two specialists. Delegate to them rather than "
               "answering from your own knowledge. Combine what they return "
               "into one answer.")


def run_orchestrator(session, question) -> str:
    messages = [{"role": "user", "content": question}]
    for step in range(ORCH_MAX_STEPS):
        resp, span = counted_create(session=session, loop="orchestrator",
                                    step=step, parent=None,
                                    messages=messages, tools=ORCH_TOOLS,
                                    system=ORCH_SYSTEM)
        if resp.stop_reason != "tool_use":
            return text_of(resp)
        messages.append({"role": "assistant", "content": resp.content})

        results = []
        for b in resp.content:
            if b.type != "tool_use":
                continue
            name = b.name.removeprefix("ask_")
            out = run_worker(session, name, b.input["task"], parent=span)
            emit({"kind": "handoff",
                  "session_id": session["id"],
                  "parent_span_id": span,
                  "prompt_id": session["prompt_id"],
                  "handler": session["handler"],
                  "worker_max_steps": session["worker_max_steps"],
                  "rep": session["rep"],
                  "worker": name,
                  "status": out["status"],
                  "answer_empty": not (out.get("answer") or "").strip(),
                  "task": b.input["task"],
                  "returned": out.get("answer")})
            payload = json.dumps(out)
            results.append({
                "type": "tool_result", "tool_use_id": b.id,
                "content": payload,
                **({"is_error": True} if out["status"] != "ok" else {}),
            })
        messages.append({"role": "user", "content": results})
    raise RuntimeError(f"orchestrator did not finish in {ORCH_MAX_STEPS} steps")

# ---------------------------------------------------------------- prompts

PROMPTS = {
    1: "How many headsets are in stock?",
    2: "How much notice does an emergency change need on a core router?",
    3: "What is the total value of the webcams on hand?",
    4: "We are short on mice. What would it cost to bring them to 10 units, "
       "and what is the change process for ordering hardware?",
    5: "Can I reseat a line card on a core router, and how many spares do we hold?",
    6: "What is a good reorder policy for slow-moving items?",
}

# ---------------------------------------------------------------- main

def build_plan(cap2_reps, cap5_reps, prompts):
    """One entry per session. Cap 5 is the control and reproduces Ch 5."""
    plan = []
    for cap, reps in ((2, cap2_reps), (5, cap5_reps)):
        for rep in range(1, reps + 1):
            for handler in ("honest", "silent"):
                for pid in prompts:
                    plan.append({
                        "id": f"{RUN_ID}|cap{cap}|{handler}|r{rep}|Q{pid}",
                        "prompt_id": pid,
                        "handler": handler,
                        "worker_max_steps": cap,
                        "rep": rep,
                    })
    return plan


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--model", required=True)
    p.add_argument("--out")
    p.add_argument("--cap2-reps", type=int, default=3)
    p.add_argument("--cap5-reps", type=int, default=1)
    p.add_argument("--only-prompt", type=int, default=None)
    p.add_argument("--plan", action="store_true",
                   help="print the session plan and a wall clock estimate, make no calls")
    p.add_argument("--smoke", action="store_true",
                   help="one rep of each cap, prompt 3 only")
    args = p.parse_args()

    MODEL = args.model

    prompts = ([args.only_prompt] if args.only_prompt else sorted(PROMPTS))
    cap2_reps, cap5_reps = args.cap2_reps, args.cap5_reps
    if args.smoke:
        prompts, cap2_reps, cap5_reps = [3], 1, 1

    plan = build_plan(cap2_reps, cap5_reps, prompts)

    # Ch 5 measured 32 calls over a 6-prompt orchestrator sweep, so about 5.3
    # calls per session at cap 5. Cap 2 truncates rather than extends, so 5.3
    # is an upper bound there and this estimate is deliberately pessimistic.
    est_calls = len(plan) * 32 / 6
    print(f"sessions: {len(plan)}  est. calls: {est_calls:.0f}  "
          f"est. wall clock: {est_calls * SECONDS_PER_CALL / 60:.1f} min "
          f"(at {SECONDS_PER_CALL:.2f}s/call, measured in Ch 5)")
    if args.plan:
        raise SystemExit(0)

    if not args.out:
        raise SystemExit("--out is required unless --plan")
    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)

    # Erratum 29. Opened before the first emit so the config record is in
    # it too, and never closed explicitly: the process exiting flushes it,
    # and a crash is the case it exists for.
    JOURNAL = open(args.out + ".journal", "w")

    emit({"kind": "config", "model": MODEL,
          "orch_max_steps": ORCH_MAX_STEPS,
          "cap2_reps": cap2_reps, "cap5_reps": cap5_reps,
          "prompts": prompts, "handlers": ["honest", "silent"],
          "chunk_size": 500, "chunk_overlap": 50, "top_k": TOP_K,
          "n_chunks": len(CHUNKS), "sessions": len(plan)})

    t_start = time.time()
    for i, session in enumerate(plan, 1):
        q = PROMPTS[session["prompt_id"]]
        try:
            answer = run_orchestrator(session, q)
        except RuntimeError as e:
            answer = f"[RAISED] {e}"
        emit({"kind": "final", "session_id": session["id"],
              "prompt_id": session["prompt_id"], "handler": session["handler"],
              "worker_max_steps": session["worker_max_steps"],
              "rep": session["rep"], "answer": answer})
        print(f"[{i}/{len(plan)}] cap{session['worker_max_steps']} "
              f"{session['handler']:6} r{session['rep']} Q{session['prompt_id']}  "
              f"{answer[:100]!r}")

    with open(args.out, "w") as f:
        for r in RECORDS:
            f.write(json.dumps(r) + "\n")

    elapsed = time.time() - t_start
    spans = [r for r in RECORDS if r["kind"] == "span"]
    trunc = [r for r in spans if r["truncated"]]
    handoffs = [r for r in RECORDS if r["kind"] == "handoff"]
    print(f"\nwrote {len(RECORDS)} records to {args.out}")
    print(f"wall clock {elapsed:.1f}s over {len(spans)} calls "
          f"({elapsed / max(len(spans), 1):.2f}s/call)")
    print(f"truncated spans: {len(trunc)} of {len(spans)}")
    print(f"handoffs returning an empty answer: "
          f"{sum(1 for h in handoffs if h['answer_empty'])} of {len(handoffs)}")
