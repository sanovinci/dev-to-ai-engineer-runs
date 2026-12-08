"""Ch 13: what a question costs, cached and uncached, on two model tiers.

Four arms, one pass each, the seven scored Ch 4 gold-set questions (Q7, the
unanswerable control, is excluded because "cost per answered question" has no
meaning for a question with no answer):

  1  claude-haiku-4-5-20251001  uncached
  2  claude-opus-5              uncached
  3  claude-haiku-4-5-20251001  cached
  4  claude-opus-5              cached

Every call is independent: one user question, no history. The static prefix is
the tool schema plus a system block carrying the whole corpus. In the cached
arms that system block carries cache_control (5-minute TTL), and the cache is
written once per arm by a max_tokens=0 call before the seven questions, so all
seven are reads rather than one write and six reads. The write call is logged
with question_id "prewarm" and its cost counts toward the arm.

Scoring is Ch 4's containment rule, applied to the model's citation instead of
to a retrieved chunk. The model must call `answer_with_citation` with verbatim
quotes from the corpus. Each quote is located in the corpus (exact match, then
whitespace-normalised, because the corpus line-wraps). contains_gold_span is
True when any one quote covers >= THRESHOLD of the gold span, which is
`gold_under("containment", ...)` from ch4_gold_containment.py. Strict full
containment is logged alongside it.

No refusal fallbacks are configured: a fallback would put a second model's
tokens inside an arm. stop_reason is logged instead.

Logs per-call usage.input_tokens, usage.output_tokens,
usage.cache_read_input_tokens and usage.cache_creation_input_tokens.

Usage:
    export ANTHROPIC_API_KEY=...
    python ch13_cost_caching.py --preflight     # count_tokens only, free
    python ch13_cost_caching.py

    # Haiku uncached only, three repetitions, three artifacts. Added
    # 2026-10-14: the 09-15 re-run that printed "Haiku uncached arm only"
    # came from code that was never committed, so it could not be repeated.
    for r in 1 2 3; do python ch13_cost_caching.py --arms 1 --rep $r; done

An existing artifact is never overwritten: a second run on the same day
without a new --rep exits before any billed call.

Requires: anthropic, corpus/mops.md, runs/ch4-retrieval-2026-08-29.jsonl.
"""

import argparse
import hashlib
import json
import os
import platform
import re
import time
from datetime import date, datetime, timezone

import anthropic
from anthropic import Anthropic

client = Anthropic()

CORPUS = "corpus/mops.md"
GOLD_SRC = "runs/ch4-retrieval-2026-08-29.jsonl"
QUESTIONS = [1, 2, 3, 4, 5, 6, 8]
THRESHOLD = 0.5          # Ch 4's containment threshold
MAX_TOKENS = 16000
TTL_BUDGET_S = 280       # stop a cached arm before the 5-minute TTL is at risk

HAIKU = "claude-haiku-4-5-20251001"
OPUS = "claude-opus-5"

# USD per million tokens, verified Sep 2026 (run brief).
PRICES = {
    HAIKU: {"input": 1.00, "output": 5.00, "cache_read": 0.10, "cache_write": 1.25},
    OPUS:  {"input": 5.00, "output": 25.00, "cache_read": 0.50, "cache_write": 6.25},
}

ARMS = [
    (1, HAIKU, "uncached"),
    (2, OPUS, "uncached"),
    (3, HAIKU, "cached"),
    (4, OPUS, "cached"),
]

TOOL = {
    "name": "answer_with_citation",
    "description": (
        "Give the answer to the operator's question and the passages of the "
        "document set that support it. Each quote must be copied verbatim from "
        "the documents, as one contiguous passage."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "answer": {"type": "string", "description": "The answer, in one to three sentences."},
            "quotes": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Verbatim contiguous passages from the documents that support the answer.",
            },
        },
        "required": ["answer", "quotes"],
    },
}

INSTRUCTIONS = (
    "You answer questions from network operations staff using only the "
    "documents below. Answer by calling the answer_with_citation tool exactly "
    "once. Copy each supporting quote verbatim from the documents.\n\n"
    "<documents>\n"
)


def system_blocks(corpus, cached):
    block = {"type": "text", "text": INSTRUCTIONS + corpus + "\n</documents>"}
    if cached:
        block["cache_control"] = {"type": "ephemeral"}
    return [block]


# ---------------------------------------------------------------- scoring


def normalise(text):
    """Collapse whitespace runs to one space; return text and index map."""
    out, idx = [], []
    prev_ws = False
    for i, ch in enumerate(text):
        if ch.isspace():
            if prev_ws:
                continue
            out.append(" ")
            prev_ws = True
        else:
            out.append(ch)
            prev_ws = False
        idx.append(i)
    return "".join(out), idx


def locate(quote, corpus, norm_corpus, norm_idx):
    q = quote.strip()
    if not q:
        return None, "empty"
    i = corpus.find(q)
    if i >= 0:
        return (i, i + len(q)), "exact"
    nq, _ = normalise(q)
    nq = nq.strip()
    j = norm_corpus.find(nq)
    if j >= 0:
        return (norm_idx[j], norm_idx[j + len(nq) - 1] + 1), "whitespace_normalised"
    return None, "not_found"


def covered(span, gold):
    a, b = gold
    return max(0, min(span[1], b) - max(span[0], a))


def union_covered(spans, gold):
    a, b = gold
    hit = set()
    for s, e in spans:
        hit.update(range(max(s, a), min(e, b)))
    return len(hit)


# ---------------------------------------------------------------- run


def cost(model, u):
    p = PRICES[model]
    return (u["usage_input_tokens"] * p["input"]
            + u["usage_output_tokens"] * p["output"]
            + u["usage_cache_read_input_tokens"] * p["cache_read"]
            + u["usage_cache_creation_input_tokens"] * p["cache_write"]) / 1e6


def usage_dict(r):
    return {
        "usage_input_tokens": r.usage.input_tokens,
        "usage_output_tokens": r.usage.output_tokens,
        "usage_cache_read_input_tokens": r.usage.cache_read_input_tokens or 0,
        "usage_cache_creation_input_tokens": r.usage.cache_creation_input_tokens or 0,
    }


def call(model, system, messages, max_tokens):
    t0 = time.time()
    r = client.messages.create(
        model=model, max_tokens=max_tokens, system=system,
        tools=[TOOL], tool_choice={"type": "auto", "disable_parallel_tool_use": True},
        messages=messages,
    )
    return r, round(time.time() - t0, 3)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--preflight", action="store_true",
                    help="count prefix tokens per model and exit; no billed calls")
    ap.add_argument("--out", default=None)
    ap.add_argument("--txt", default=None)
    ap.add_argument("--arms", default="1,2,3,4",
                    help="comma-separated arm numbers to run, e.g. 1")
    ap.add_argument("--rep", default=None,
                    help="repetition tag, appended to the artifact names")
    args = ap.parse_args()

    corpus = open(CORPUS).read()
    corpus_sha = hashlib.sha256(corpus.encode()).hexdigest()
    norm_corpus, norm_idx = normalise(corpus)

    gold, qtext = {}, {}
    for line in open(GOLD_SRC):
        r = json.loads(line)
        qn = r.get("question_number")
        if qn in QUESTIONS and qn not in gold:
            gold[qn] = r["gold"]
            qtext[qn] = r["question"]

    lines = []

    def w(s=""):
        print(s)
        lines.append(s)

    w("Ch 13: cost per question, cached and uncached, two tiers")
    w("=" * 74)
    w(f"started     : {datetime.now(timezone.utc).isoformat(timespec='seconds')}")
    w(f"corpus      : {CORPUS}  {len(corpus)} chars  sha256 {corpus_sha[:16]}...")
    w(f"gold from   : {GOLD_SRC}")
    w(f"questions   : {', '.join(f'Q{q}' for q in QUESTIONS)}  (Q7 excluded)")
    w(f"rule        : any one quote covers >= {THRESHOLD:.0%} of the gold span")
    w(f"max_tokens  : {MAX_TOKENS}, thinking and effort left at model defaults")
    w(f"anthropic {anthropic.__version__}, python {platform.python_version()}")
    w(f"arms        : {args.arms}" + (f"   rep {args.rep}" if args.rep else ""))
    w("")

    # count_tokens on the prefix with a one-word placeholder question.
    prefix_tokens = {}
    w("prefix size (count_tokens, tools + system + 'warmup')")
    for model in (HAIKU, OPUS):
        ct = client.messages.count_tokens(
            model=model, system=system_blocks(corpus, True), tools=[TOOL],
            messages=[{"role": "user", "content": "warmup"}])
        prefix_tokens[model] = ct.input_tokens
        w(f"  {model:<28} {ct.input_tokens} tokens")
    w("")
    if args.preflight:
        print("preflight only; no billed calls made")
        return

    today = date.today().isoformat()
    tag = f"-arm{args.arms.replace(',', '')}-rep{args.rep}" if args.rep else ""
    out = args.out or f"runs/ch13-cost-caching-{today}{tag}.jsonl"
    txt = args.txt or f"runs/ch13-cost-caching-{today}{tag}.txt"
    for path in (out, txt):
        if os.path.exists(path):
            raise SystemExit(f"{path} exists; refusing to overwrite. Use --rep.")
    selected = {int(a) for a in args.arms.split(",")}
    arms = [a for a in ARMS if a[0] in selected]

    records = []
    flags = []

    for arm_no, model, arm in arms:
        cached = arm == "cached"
        system = system_blocks(corpus, cached)
        w("-" * 74)
        w(f"arm {arm_no}: {model} {arm}")
        w("-" * 74)
        arm_t0 = time.time()

        if cached:
            r, el = call(model, system, [{"role": "user", "content": "warmup"}], 0)
            rec = {
                "ts": datetime.now(timezone.utc).isoformat(),
                "arm_no": arm_no, "model": model, "response_model": r.model,
                "arm": arm, "question_id": "prewarm", "request_id": r._request_id,
                "stop_reason": r.stop_reason, **usage_dict(r),
                "wall_clock_seconds": el, "answer_text": None,
                "contains_gold_span": None,
            }
            rec["cost_usd"] = cost(model, rec)
            records.append(rec)
            w(f"  prewarm  write {rec['usage_cache_creation_input_tokens']:>5}  "
              f"read {rec['usage_cache_read_input_tokens']:>5}  "
              f"in {rec['usage_input_tokens']:>5}  out {rec['usage_output_tokens']:>4}  "
              f"{el:6.2f}s  ${rec['cost_usd']:.5f}")
            if rec["usage_cache_creation_input_tokens"] == 0:
                flags.append(f"arm {arm_no}: prewarm wrote 0 tokens to cache "
                             f"(prefix {prefix_tokens[model]} tokens)")

        for qn in QUESTIONS:
            if cached and time.time() - arm_t0 > TTL_BUDGET_S:
                msg = (f"arm {arm_no}: stopped before Q{qn}, "
                       f"{time.time() - arm_t0:.0f}s elapsed, TTL at risk")
                flags.append(msg)
                w(f"  STOP {msg}")
                break
            try:
                r, el = call(model, system, [{"role": "user", "content": qtext[qn]}], MAX_TOKENS)
            except anthropic.APIError as e:
                msg = f"arm {arm_no} Q{qn}: {type(e).__name__}: {e}"
                flags.append(msg)
                w(f"  ERROR {msg}")
                records.append({
                    "ts": datetime.now(timezone.utc).isoformat(), "arm_no": arm_no,
                    "model": model, "arm": arm, "question_id": f"Q{qn}",
                    "error": f"{type(e).__name__}: {e}",
                })
                continue

            tool = next((b for b in r.content if b.type == "tool_use"), None)
            text = "".join(b.text for b in r.content if b.type == "text").strip()
            answer = tool.input.get("answer") if tool else text
            quotes = list(tool.input.get("quotes") or []) if tool else []
            g = tuple(gold[qn]["span"])
            glen = g[1] - g[0]

            located = []
            for q in quotes:
                span, how = locate(q, corpus, norm_corpus, norm_idx)
                frac = covered(span, g) / glen if span else 0.0
                located.append({"quote": q, "span": list(span) if span else None,
                                "match": how, "covers_gold_fraction": round(frac, 4)})
            spans = [tuple(x["span"]) for x in located if x["span"]]
            contains = any(x["covers_gold_fraction"] >= THRESHOLD for x in located)
            strict = any(x["covers_gold_fraction"] >= 1.0 for x in located)
            union_frac = union_covered(spans, g) / glen if spans else 0.0

            rec = {
                "ts": datetime.now(timezone.utc).isoformat(),
                "arm_no": arm_no, "model": model, "response_model": r.model,
                "arm": arm, "question_id": f"Q{qn}", "request_id": r._request_id,
                "question": qtext[qn], "stop_reason": r.stop_reason,
                **usage_dict(r),
                "wall_clock_seconds": el,
                "answer_text": answer,
                "tool_called": tool is not None,
                "text_outside_tool": text or None,
                "content_block_types": [b.type for b in r.content],
                "quotes": located,
                "gold_label": gold[qn]["label"], "gold_span": list(g),
                "contains_gold_span": contains,
                "strict_contains_gold_span": strict,
                "union_covers_gold_fraction": round(union_frac, 4),
            }
            rec["cost_usd"] = cost(model, rec)
            records.append(rec)
            if tool is None:
                flags.append(f"arm {arm_no} Q{qn}: no tool call, stop_reason {r.stop_reason}")
            if any(x["match"] == "not_found" for x in located):
                flags.append(f"arm {arm_no} Q{qn}: a quote was not found in the corpus")
            if cached and rec["usage_cache_read_input_tokens"] == 0:
                flags.append(f"arm {arm_no} Q{qn}: cache_read_input_tokens 0 in a cached arm")
            w(f"  Q{qn}  in {rec['usage_input_tokens']:>5}  "
              f"write {rec['usage_cache_creation_input_tokens']:>5}  "
              f"read {rec['usage_cache_read_input_tokens']:>5}  "
              f"out {rec['usage_output_tokens']:>5}  {el:6.2f}s  "
              f"gold {'Y' if contains else 'n'}  strict {'Y' if strict else 'n'}  "
              f"${rec['cost_usd']:.5f}  {r.stop_reason}")
        w(f"  arm wall clock {time.time() - arm_t0:.1f}s")
        w("")

    # ------------------------------------------------------------ summary
    w("-" * 74)
    w("summary (USD, prices from the run brief)")
    w("-" * 74)
    hdr = (f"{'arm':<32} {'calls':>5} {'input':>6} {'c.write':>7} {'c.read':>7} "
           f"{'output':>6} {'cost':>9} {'$/q':>9} {'$/correct':>9} {'acc':>4} "
           f"{'strict':>6} {'mean s':>6}")
    w(hdr)
    summary = []
    for arm_no, model, arm in arms:
        rs = [r for r in records if r["arm_no"] == arm_no and "error" not in r]
        qs = [r for r in rs if r["question_id"] != "prewarm"]
        tot = lambda k: sum(r[k] for r in rs)
        c = sum(r["cost_usd"] for r in rs)
        correct = sum(1 for r in qs if r["contains_gold_span"])
        strict = sum(1 for r in qs if r["strict_contains_gold_span"])
        lat = sum(r["wall_clock_seconds"] for r in qs) / len(qs) if qs else 0
        row = {
            "record_type": "arm_summary", "arm_no": arm_no, "model": model, "arm": arm,
            "calls": len(rs), "question_calls": len(qs),
            "input_tokens": tot("usage_input_tokens"),
            "cache_creation_input_tokens": tot("usage_cache_creation_input_tokens"),
            "cache_read_input_tokens": tot("usage_cache_read_input_tokens"),
            "output_tokens": tot("usage_output_tokens"),
            "cost_usd": round(c, 6),
            "cost_per_question_usd": round(c / len(qs), 6) if qs else None,
            "cost_per_correct_usd": round(c / correct, 6) if correct else None,
            "correct": correct, "strict_correct": strict, "n": len(qs),
            "mean_wall_clock_seconds": round(lat, 3),
        }
        summary.append(row)
        pc = f"{row['cost_per_correct_usd']:.5f}" if correct else "n/a"
        w(f"{arm_no} {model + ' ' + arm:<30} {row['calls']:>5} {row['input_tokens']:>6} "
          f"{row['cache_creation_input_tokens']:>7} {row['cache_read_input_tokens']:>7} "
          f"{row['output_tokens']:>6} {c:>9.5f} {c / len(qs) if qs else 0:>9.5f} "
          f"{pc:>9} {correct}/{len(qs)} {strict:>4}/{len(qs)} {lat:>6.2f}")
    w("")
    w("flags")
    if not flags:
        w("  none")
    for f_ in flags:
        w(f"  {f_}")
    w(f"finished    : {datetime.now(timezone.utc).isoformat(timespec='seconds')}")

    with open(out, "w") as f:
        f.write(json.dumps({
            "record_type": "run_header",
            "utc": datetime.now(timezone.utc).isoformat(),
            "corpus": CORPUS, "corpus_sha256": corpus_sha, "gold_source": GOLD_SRC,
            "questions": QUESTIONS, "threshold": THRESHOLD, "max_tokens": MAX_TOKENS,
            "prefix_tokens_count_tokens": prefix_tokens, "prices_usd_per_mtok": PRICES,
            "tool": TOOL, "instructions": INSTRUCTIONS, "ttl": "5m",
            "anthropic": anthropic.__version__, "python": platform.python_version(),
        }) + "\n")
        for r in records:
            f.write(json.dumps(r) + "\n")
        for s in summary:
            f.write(json.dumps(s) + "\n")
    with open(txt, "w") as f:
        f.write("\n".join(lines) + "\n")
    print(f"\nwrote {txt}\nwrote {out}")


if __name__ == "__main__":
    main()
