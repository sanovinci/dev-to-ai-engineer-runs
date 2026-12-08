"""Ch 5: recompute the recall table under a containment gold rule.

The shipped run scores a chunk as gold when it overlaps the gold answer span
by any amount. That rule rewards width: a 1000-character chunk can overlap a
180-character span while carrying nine tenths of some other document, and
`fixed_1000` scores 7/7 on it. The chapter reported the table and then
dismantled it in an edge case. This script recomputes both rules so the table
can stand on its own and the edge case can explain the difference.

It does not re-embed anything. Every input it needs is already in the run
artifact: the gold span, and each top-5 chunk's start and end. Recomputing the
published table from the raw record rather than re-running the pipeline is the
method Ch 15 argues for, applied to the chapter that needed it.

  overlap     chunk overlaps the gold span by any amount   (the shipped rule)
  containment chunk covers at least THRESHOLD of the gold span
  strict      chunk covers the whole gold span
  density     at least DENSITY of the chunk is gold span

The first three all measure recall of the span and none of them penalises a
chunk for carrying other documents, which is what the edge case actually
complains about. `density` is the one that does, and it is included because
the other three do not answer the question they were run to answer.

Section configs are scored by section identity in the shipped run, so their
`overlap` column is reproduced from the record rather than recomputed.

Usage:
    python ch4_gold_containment.py
    python ch4_gold_containment.py --threshold 0.5 --in runs/<file>.jsonl

Requires: nothing but the standard library and the run artifact.
"""

import argparse
import json
import os
from collections import defaultdict
from datetime import date, datetime, timezone

DEFAULT_IN = "runs/ch4-retrieval-2026-08-29.jsonl"
CONFIGS = ["fixed_250", "fixed_500", "fixed_1000", "section", "section_path"]


def covered(chunk, span):
    """Characters of the gold span this chunk covers."""
    a, b = span
    return max(0, min(chunk["end"], b) - max(chunk["start"], a))


def gold_under(rule, chunk, span, threshold, shipped, density=0.25):
    if rule == "overlap":
        return shipped
    a, b = span
    span_len = b - a
    if span_len <= 0:
        return False
    frac = covered(chunk, span) / span_len
    if rule == "containment":
        return frac >= threshold
    if rule == "strict":
        return frac >= 1.0
    if rule == "density":
        chunk_len = chunk["end"] - chunk["start"]
        if chunk_len <= 0:
            return False
        return covered(chunk, span) / chunk_len >= density
    raise ValueError(rule)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="src", default=DEFAULT_IN)
    ap.add_argument("--threshold", type=float, default=0.5,
                    help="fraction of the gold span a chunk must cover")
    ap.add_argument("--density", type=float, default=0.25,
                    help="fraction of the chunk that must be gold span")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    recs = [json.loads(l) for l in open(args.src) if l.strip()]
    header = next(r for r in recs if r.get("record_type") == "run_header")
    rows = [r for r in recs if "config" in r and "top5" in r]

    rules = ["overlap", "containment", "strict", "density"]
    # rule -> config -> counters
    recall3 = {r: defaultdict(int) for r in rules}
    hit1 = {r: defaultdict(int) for r in rules}
    scored = defaultdict(int)
    detail = []

    for row in rows:
        if not row.get("scored"):
            continue
        cfg, qn = row["config"], row["question_number"]
        span = row["gold"]["span"]
        scored[cfg] += 1
        top5 = row["top5"]
        per_rule = {}
        for rule in rules:
            flags = [gold_under(rule, c, span, args.threshold, c["gold"], args.density)
                     for c in top5]
            if any(flags[:3]):
                recall3[rule][cfg] += 1
            if flags and flags[0]:
                hit1[rule][cfg] += 1
            per_rule[rule] = flags
        detail.append((cfg, qn, row["gold"]["label"], span, top5, per_rule))

    out_path = args.out or f"runs/ch4-gold-containment-{date.today().isoformat()}.txt"
    jsonl_path = out_path.rsplit(".", 1)[0] + ".jsonl"
    lines = []

    def w(s=""):
        print(s)
        lines.append(s)

    w("Ch 5 gold rule: overlap vs containment")
    w("=" * 74)
    w(f"recomputed  : {datetime.now(timezone.utc).isoformat(timespec='seconds')}")
    w(f"from        : {args.src}")
    w(f"source run  : {header['run_id']}")
    w(f"corpus      : {header['corpus']}  sha256 {header['corpus_sha256'][:16]}...")
    w(f"threshold   : {args.threshold:.2f} of the gold span")
    w(f"density     : {args.density:.2f} of the chunk")
    w("")
    w("No embeddings were computed. The rankings are the ones in the artifact;")
    w("only the gold decision is recomputed. That is the whole point: the table")
    w("moves without the pipeline moving.")
    w("")
    w("Rules:")
    w("  overlap      chunk overlaps the gold span by any amount   (shipped)")
    w(f"  containment  chunk covers >= {args.threshold:.0%} of the gold span")
    w("  strict       chunk covers the whole gold span")
    w(f"  density      >= {args.density:.0%} of the chunk is gold span "
      "(the only rule here that penalises width)")
    w("")
    w("-" * 74)
    w("recall@3, by rule")
    w("-" * 74)
    w(f"{'config':<14} {'n':>3}  " + "  ".join(f"{r:>12}" for r in rules))
    for cfg in CONFIGS:
        n = scored[cfg]
        cells = "  ".join(f"{recall3[r][cfg]:>7}/{n:<4}" for r in rules)
        w(f"{cfg:<14} {n:>3}  {cells}")
    w("")
    w("-" * 74)
    w("hit@1, by rule")
    w("-" * 74)
    w(f"{'config':<14} {'n':>3}  " + "  ".join(f"{r:>12}" for r in rules))
    for cfg in CONFIGS:
        n = scored[cfg]
        cells = "  ".join(f"{hit1[r][cfg]:>7}/{n:<4}" for r in rules)
        w(f"{cfg:<14} {n:>3}  {cells}")

    w("")
    w("-" * 74)
    w("what moved, per question")
    w("-" * 74)
    for cfg, qn, label, span, top5, per_rule in detail:
        o, c = per_rule["overlap"], per_rule["containment"]
        if any(o[:3]) != any(c[:3]):
            span_len = span[1] - span[0]
            w(f"  {cfg:<14} Q{qn}  recall@3 {any(o[:3])} -> {any(c[:3])}   "
              f"gold {label} ({span_len}c)")
            for rank, ch in enumerate(top5[:3], 1):
                frac = covered(ch, span) / span_len if span_len else 0
                w(f"      rank{rank} chunk {ch['chunk']:>3} "
                  f"[{ch['start']}:{ch['end']}] {ch['end']-ch['start']:>5}c  "
                  f"covers {frac:6.1%}  {ch['label'][:44]}")
    w("")
    w("-" * 74)
    w("summary")
    w("-" * 74)
    for rule in rules:
        tot = " / ".join(f"{recall3[rule][c]}" for c in CONFIGS)
        w(f"  recall@3 under {rule:<12} {tot}   (order: {', '.join(CONFIGS)})")

    with open(out_path, "w") as f:
        f.write("\n".join(lines) + "\n")

    with open(jsonl_path, "w") as f:
        f.write(json.dumps({
            "record_type": "recompute_header",
            "source_run": header["run_id"],
            "source_file": args.src,
            "corpus_sha256": header["corpus_sha256"],
            "threshold": args.threshold,
            "density": args.density,
            "rules": rules,
            "note": "gold decision recomputed from the record; no embeddings run",
            "utc": datetime.now(timezone.utc).isoformat(),
        }) + "\n")
        for rule in rules:
            for cfg in CONFIGS:
                f.write(json.dumps({
                    "rule": rule, "config": cfg, "scored": scored[cfg],
                    "recall_at_3": recall3[rule][cfg], "hit_at_1": hit1[rule][cfg],
                }) + "\n")
    print(f"\nwrote {out_path}")
    print(f"wrote {jsonl_path}")


if __name__ == "__main__":
    main()
