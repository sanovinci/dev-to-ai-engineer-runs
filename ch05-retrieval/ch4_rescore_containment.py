"""Rescore the Ch 4 retrieval artifact under a containment gold rule.

The 2026-08-29 run credited a fixed_* chunk as gold when it overlapped the
gold answer span by any amount, which rewards width (BOOK.md, From Ch 4).
The settling test is a containment rule: the chunk must hold the whole span.

This is a rescore, not a rerun. Ranking does not depend on the gold rule, so
the top-5 rows already recorded in the artifact (chunk start/end, score) are
everything the containment rule needs. No embedding is recomputed. Section
configs match on the gold section's start offset under both rules and are
reported unchanged.

Before rescoring, the overlap rule is recomputed from the recorded spans and
checked against the recorded `gold` flag on every row, so a disagreement
between this script and the original scorer stops the run.

Usage: python scripts/ch4_rescore_containment.py runs/ch4-retrieval-2026-08-29.jsonl
"""
import hashlib
import json
import sys
from datetime import datetime, timezone

SCORED = [1, 2, 3, 4, 5, 6, 8]


def overlaps(r, a, b):
    return r["start"] < b and r["end"] > a


def contains(r, a, b):
    return r["start"] <= a and r["end"] >= b


def main(path):
    raw = open(path, "rb").read()
    lines = [json.loads(l) for l in raw.decode("utf-8").splitlines() if l.strip()]
    header, records = lines[0], lines[1:]
    configs = list(dict.fromkeys(r["config"] for r in records))
    by = {(r["config"], r["question_number"]): r for r in records}

    print(f"rescore of: {path}")
    print(f"artifact sha256: {hashlib.sha256(raw).hexdigest()}")
    print(f"artifact run_id: {header['run_id']}   utc: {header['utc']}")
    print(f"artifact gold_match_rule: {header['gold_match_rule']}")
    print(f"rescored at: {datetime.now(timezone.utc).isoformat()}")
    print(f"python: {sys.version.split()[0]}")
    print("method: rankings and spans read from the artifact's top5 rows; no")
    print("  embedding recomputed. fixed_* containment: chunk.start <= span.start")
    print("  and chunk.end >= span.end. section configs unchanged.")
    print()

    # Check: overlap rule recomputed from spans reproduces every recorded flag.
    checked = mismatched = 0
    for r in records:
        if not r["config"].startswith("fixed_") or r["gold"] is None:
            continue
        a, b = r["gold"]["span"]
        for row in r["top5"]:
            checked += 1
            if overlaps(row, a, b) != row["gold"]:
                mismatched += 1
                print(f"MISMATCH {r['config']} Q{r['question_number']} rank {row['rank']}")
    print(f"overlap rule recomputed vs recorded gold flag: {checked} rows, "
          f"{mismatched} mismatches")
    if mismatched:
        sys.exit(1)
    # Check: recorded hit@1/hit@3 reproduce from the flags.
    bad = 0
    for r in records:
        if r["gold"] is None:
            continue
        flags = [row["gold"] for row in r["top5"]]
        if r["results"]["hit@1"] != flags[0] or r["results"]["hit@3"] != any(flags[:3]):
            bad += 1
    print(f"recorded hit@1/hit@3 vs recorded flags: {bad} disagreements")
    print()

    print("PER QUESTION — hit@3, overlap -> containment (fixed_* only)")
    print()
    print(f"  {'':<6}" + "".join(f"{c:<16}" for c in configs))
    out = {c: {"r3_o": 0, "r1_o": 0, "r3_c": 0, "r1_c": 0} for c in configs}
    detail = []
    for qn in SCORED:
        cells = []
        for c in configs:
            r = by[(c, qn)]
            a, b = r["gold"]["span"]
            rows = r["top5"]
            if c.startswith("fixed_"):
                cflags = [contains(row, a, b) for row in rows]
            else:
                cflags = [row["gold"] for row in rows]
            oflags = [row["gold"] for row in rows]
            o3, c3 = any(oflags[:3]), any(cflags[:3])
            out[c]["r3_o"] += o3
            out[c]["r1_o"] += oflags[0]
            out[c]["r3_c"] += c3
            out[c]["r1_c"] += cflags[0]
            cells.append(f"{'Y' if o3 else 'n'} -> {'Y' if c3 else 'n'}")
            if o3 and not c3 and c.startswith("fixed_"):
                hits = [f"rank {row['rank']} c{row['chunk']} [{row['start']}-{row['end']}]"
                        for row, f in zip(rows[:3], oflags[:3]) if f]
                detail.append(f"  {c} Q{qn} gold span [{a}-{b}] {b - a}c: "
                              f"overlap credited {', '.join(hits)}; none contains the span")
        print(f"  Q{qn:<5}" + "".join(f"{x:<16}" for x in cells))
    print()
    print(f"  {'recall@3 overlap':<22}" + "".join(f"{'%d/7' % out[c]['r3_o']:<11}" for c in configs))
    print(f"  {'recall@3 containment':<22}" + "".join(f"{'%d/7' % out[c]['r3_c']:<11}" for c in configs))
    print(f"  {'hit@1    overlap':<22}" + "".join(f"{'%d/7' % out[c]['r1_o']:<11}" for c in configs))
    print(f"  {'hit@1    containment':<22}" + "".join(f"{'%d/7' % out[c]['r1_c']:<11}" for c in configs))
    print(f"  {'':<22}" + "".join(f"{c:<11}" for c in configs))
    print()
    print("CELLS LOST UNDER CONTAINMENT")
    for d in detail:
        print(d)
    if not detail:
        print("  none")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "runs/ch4-retrieval-2026-08-29.jsonl")
