"""
Ch 5 run: single agent vs orchestrator/worker, instrumented.

Measures three things per prompt, per arm:
  1. call count   - every messages.create, all loops summed
  2. step count   - per loop, kept separate (orchestrator steps and worker
                    steps do NOT sum; the composition is the finding)
  3. context tokens - count_tokens on the exact payload before every create

Writes one JSONL record per create call. The chapter's numbers come out of
that file, not out of stdout.

Usage:
    export ANTHROPIC_API_KEY=...
    python ch5_run.py --model <model-id> --out runs/ch5-2026-08-30.jsonl
    python ch5_run.py --model <model-id> --handoff prose --out runs/ch5-prose.jsonl

Requires: anthropic, fastembed, numpy, and corpus/mops.md from Ch 4.
"""

import argparse
import json
import os
import time
from datetime import datetime, timezone

import numpy as np
from anthropic import Anthropic
from fastembed import TextEmbedding
from huggingface_hub import snapshot_download

# ---------------------------------------------------------------- config

MAX_STEPS = 5          # same cap in every loop, on purpose. Ch 3 used 5.
EMBED_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
CACHE_DIR = ".fastembed_cache"
# The string above resolves to this repo. fastembed downloads its latest
# commit, and the repo changed after this book's runs, so pin the commit.
EMBED_REPO = "qdrant/all-MiniLM-L6-v2-onnx"
EMBED_REVISION = "5f1b8cd78bc4fb444dd171e59b18f3a3af89a079"
CORPUS_PATH = "corpus/mops.md"

client = Anthropic()

# ---------------------------------------------------------------- corpus

# Ch 4's chunk_sections is withheld from the reader as the exercise, so this
# harness uses chunk_fixed at 500, which Ch 4 prints verbatim. If you want the
# section chunker here, import it from the Ch 4 run script rather than
# reimplementing it, or the two chapters disagree about what a chunk is.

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
# Embedded once at startup, not per call. Ch 4's `retrieve` re-embeds inside
# the function; that is flagged in BOOK.md and it would distort the timing here.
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


TOP_K = 3      # Run B': the only lever that changes what reaches the context
               # without moving chunk boundaries. Overridden by --k.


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

# ---------------------------------------------------------------- recorder

RECORDS = []
RUN_ID = datetime.now(timezone.utc).isoformat(timespec="seconds")


def counted_create(*, prompt_id, arm, loop, step, messages, tools, system=None):
    """One create call, with the payload token count taken first."""
    kw = {"model": MODEL, "max_tokens": 1024, "tools": tools,
          "messages": messages}
    if system:
        kw["system"] = system

    count_kw = {k: v for k, v in kw.items() if k != "max_tokens"}
    tokens = client.messages.count_tokens(**count_kw).input_tokens

    t0 = time.time()
    resp = client.messages.create(**kw)
    elapsed = time.time() - t0

    requested = [b.name for b in resp.content if b.type == "tool_use"]
    # The model composes the `question` it sends to search_docs; it is not the
    # user's question. Without this the retrieval cannot be reproduced offline.
    calls = [{"name": b.name, "input": b.input}
             for b in resp.content if b.type == "tool_use"]
    RECORDS.append({
        "run_id": RUN_ID,
        "prompt_id": prompt_id,
        "arm": arm,
        "loop": loop,                 # "single" | "orchestrator" | "worker:docs" | ...
        "step": step,
        "input_tokens": tokens,       # count_tokens estimate, taken pre-call
        "usage_input_tokens": resp.usage.input_tokens,   # what the call actually billed
        "usage_output_tokens": resp.usage.output_tokens,
        "n_messages": len(messages),
        "tools_available": [t["name"] for t in tools],
        "tools_requested": requested,
        "tool_calls": calls,
        "stop_reason": resp.stop_reason,
        "seconds": round(elapsed, 3),
    })
    return resp


def text_of(resp) -> str:
    return "".join(b.text for b in resp.content if b.type == "text")

# ---------------------------------------------------------------- arm 1

SINGLE_TOOLS = [T_LOOKUP, T_CALC, T_SEARCH]


def run_single(prompt_id, question, system=None) -> str:
    messages = [{"role": "user", "content": question}]
    for step in range(MAX_STEPS):
        resp = counted_create(prompt_id=prompt_id, arm="single", loop="single",
                              step=step, messages=messages, tools=SINGLE_TOOLS,
                              system=system)
        if resp.stop_reason != "tool_use":
            return text_of(resp)
        messages.append({"role": "assistant", "content": resp.content})
        results = []
        for b in resp.content:
            if b.type != "tool_use":
                continue
            out = TOOL_FNS[b.name](**b.input)
            RECORDS.append({"run_id": RUN_ID, "prompt_id": prompt_id,
                            "arm": "single", "loop": "tool_result", "step": step,
                            "name": b.name, "input": b.input, "returned": out})
            results.append({"type": "tool_result", "tool_use_id": b.id,
                            "content": out})
        messages.append({"role": "user", "content": results})
    raise RuntimeError(f"single agent did not finish in {MAX_STEPS} steps")

# ---------------------------------------------------------------- arm 2

# A worker is a separate `messages` list in this same process, with its own
# system prompt and its own tool subset. Not a service. Gap 7 default.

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


def run_worker(prompt_id, name, task) -> dict:
    """Returns a structured result. The orchestrator never sees this history."""
    spec = WORKERS[name]
    messages = [{"role": "user", "content": task}]
    for step in range(MAX_STEPS):
        resp = counted_create(prompt_id=prompt_id, arm="orchestrator",
                              loop=f"worker:{name}", step=step,
                              messages=messages, tools=spec["tools"],
                              system=spec["system"])
        if resp.stop_reason != "tool_use":
            return {"worker": name, "status": "ok", "answer": text_of(resp)}
        messages.append({"role": "assistant", "content": resp.content})
        results = [
            {"type": "tool_result", "tool_use_id": b.id,
             "content": TOOL_FNS[b.name](**b.input)}
            for b in resp.content if b.type == "tool_use"
        ]
        messages.append({"role": "user", "content": results})
    # The inner cap fires. The orchestrator sees a tool failure, not an abort.
    # This is the edge case, so record it rather than crashing the run.
    return {"worker": name, "status": "cap_exceeded",
            "answer": None, "detail": f"worker did not finish in {MAX_STEPS} steps"}


# Run A: the single agent's confound control. The two arms differed in system
# prompt as well as tool partitioning, so the Q4 caveat difference was
# unattributable. This is the workers' two system prompts concatenated verbatim,
# in WORKERS order, joined by one space. Nothing else about the single arm moves.
SINGLE_SYSTEM_WORKERS = " ".join(WORKERS[n]["system"] for n in WORKERS)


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


def run_orchestrator(prompt_id, question, handoff) -> str:
    messages = [{"role": "user", "content": question}]
    for step in range(MAX_STEPS):
        resp = counted_create(prompt_id=prompt_id, arm="orchestrator",
                              loop="orchestrator", step=step,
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
            out = run_worker(prompt_id, name, b.input["task"])
            RECORDS.append({"run_id": RUN_ID, "prompt_id": prompt_id,
                            "arm": "orchestrator", "loop": "handoff",
                            "worker": name, "status": out["status"],
                            "task": b.input["task"], "returned": out.get("answer")})
            if handoff == "structured":
                payload = json.dumps(out)
            else:
                payload = out.get("answer") or out["detail"]
            results.append({
                "type": "tool_result", "tool_use_id": b.id,
                "content": payload,
                **({"is_error": True} if out["status"] != "ok" else {}),
            })
        messages.append({"role": "user", "content": results})
    raise RuntimeError(f"orchestrator did not finish in {MAX_STEPS} steps")

# ---------------------------------------------------------------- prompts

# Six. Two single-domain, two crossing both, one that needs neither, one where
# a single agent should win outright. A prompt set the orchestrator wins on
# every question is a prompt set that designed itself to win.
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

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--model", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--handoff", choices=["structured", "prose"], default="structured")
    # Everything below defaults to the behaviour of the 2026-08-30 baseline runs.
    p.add_argument("--single-system", choices=["none", "workers"], default="none",
                   help="system prompt for the single arm. none = the baseline.")
    p.add_argument("--arms", choices=["both", "single", "orchestrator"], default="both")
    p.add_argument("--only-prompt", type=int, default=None,
                   help="run one prompt id only")
    p.add_argument("--chunk-size", type=int, default=500)
    p.add_argument("--chunk-overlap", type=int, default=50)
    p.add_argument("--k", type=int, default=3, help="top-k for search_docs")
    args = p.parse_args()

    MODEL = args.model
    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)

    # Run B: re-chunk and re-embed if the chunker moved. Module-level CHUNKS is
    # built at import before argv is parsed, so it is rebuilt here, not patched.
    if (args.chunk_size, args.chunk_overlap) != (500, 50):
        CHUNKS = chunk_fixed(CORPUS, args.chunk_size, args.chunk_overlap)
        CHUNK_VECS = embed([c["text"] for c in CHUNKS])
        assert np.allclose(np.linalg.norm(CHUNK_VECS, axis=1), 1.0, atol=1e-5)
        print(f"re-chunked: size={args.chunk_size} overlap={args.chunk_overlap} "
              f"-> {len(CHUNKS)} chunks, mean "
              f"{sum(len(c['text']) for c in CHUNKS) / len(CHUNKS):.0f}c")

    TOP_K = args.k
    single_system = SINGLE_SYSTEM_WORKERS if args.single_system == "workers" else None
    prompts = ({args.only_prompt: PROMPTS[args.only_prompt]}
               if args.only_prompt else PROMPTS)
    arms = ("single", "orchestrator") if args.arms == "both" else (args.arms,)

    RECORDS.append({"run_id": RUN_ID, "loop": "config", "model": MODEL,
                    "handoff": args.handoff, "single_system": args.single_system,
                    "arms": list(arms), "prompts": sorted(prompts),
                    "chunk_size": args.chunk_size, "chunk_overlap": args.chunk_overlap,
                    "top_k": args.k,
                    "n_chunks": len(CHUNKS), "max_steps": MAX_STEPS})

    answers = {}
    for pid, q in prompts.items():
        for arm in arms:
            try:
                if arm == "single":
                    a = run_single(pid, q, system=single_system)
                else:
                    a = run_orchestrator(pid, q, args.handoff)
            except RuntimeError as e:
                a = f"[RAISED] {e}"
            answers[(pid, arm)] = a
            print(f"\n=== Q{pid} / {arm} ===\n{q}\n---\n{a}")

    with open(args.out, "w") as f:
        for r in RECORDS:
            f.write(json.dumps(r) + "\n")
        for (pid, arm), a in answers.items():
            f.write(json.dumps({"run_id": RUN_ID, "prompt_id": pid, "arm": arm,
                                "loop": "final", "answer": a}) + "\n")

    # stdout summary only. The chapter's numbers come from the JSONL.
    print("\n--- calls / steps / peak context tokens ---")
    for pid in prompts:
        for arm in arms:
            rs = [r for r in RECORDS
                  if "input_tokens" in r
                  and r.get("prompt_id") == pid and r.get("arm") == arm]
            if not rs:
                continue
            loops = {}
            for r in rs:
                loops[r["loop"]] = max(loops.get(r["loop"], 0), r["step"] + 1)
            peak = max(r["input_tokens"] for r in rs)
            print(f"Q{pid} {arm:13} calls={len(rs):2}  "
                  f"steps={loops}  peak_tokens={peak}")
