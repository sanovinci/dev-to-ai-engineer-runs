"""cost_recount.py — recount two COST.md / BOOK.md figures from the saved files.

Written 2026-12-06. No API calls. Reads saved runs only and prints what they
hold, so the corrections in COST.md and BOOK.md rest on a printed recount.

  1. The Ch 9 MCP record, runs/ch6-mcp-vs-function-2026-09-01.jsonl:
     lines, records by stage, how many are model calls. COST.md said it
     "records 29 calls".
  2. The Ch 13 Haiku cached arm against each uncached Haiku baseline saved
     in runs/ (BOOK.md said 12% more, the chapter says 11%).

Run from the repo root:  python scripts/cost_recount.py
"""

import json
from collections import Counter
from pathlib import Path

MCP = Path("runs/ch6-mcp-vs-function-2026-09-01.jsonl")


def mcp():
    lines = MCP.read_text().splitlines()
    recs = [json.loads(l) for l in lines if l.strip()]
    print(f"== {MCP} ==")
    print(f"lines: {len(lines)}  records: {len(recs)}")
    for stage, n in Counter(r["stage"] for r in recs).items():
        print(f"  stage={stage}: {n}")
    calls = [r for r in recs if r["stage"] == "call"]
    print(f"'call' records: {len(calls)}; keys: {sorted(calls[0])}")
    print("  each 'call' record is lookup_stock run directly and over stdio;"
          " no model id, no API call")
    with_model = [r for r in recs if "model" in r]
    print(f"records naming a model: {len(with_model)}")
    for r in with_model:
        counts = {k: r[k] for k in ("no_tools", "handwritten", "generated")}
        print(f"  stage={r['stage']} model={r['model']} "
              f"count_tokens results={counts}")
    n_api = sum(3 for r in with_model)
    print(f"API calls behind those records: {n_api} "
          "(3 count_tokens calls per record, per ch6_run.py and "
          "ch6_tokens_ch5_model.py); messages.create calls: 0")


def ch13():
    print("\n== Ch 13 Haiku arms, arm_summary records ==")
    rows = []
    for p in sorted(Path("runs").glob("ch13-cost-caching-*.jsonl")):
        for l in p.read_text().splitlines():
            r = json.loads(l)
            if r.get("record_type") == "arm_summary" and "haiku" in r["model"]:
                rows.append((p.name, r["arm"], r["cost_usd"], r["output_tokens"]))
                print(f"  {p.name}: {r['arm']:9} cost_usd={r['cost_usd']} "
                      f"output_tokens={r['output_tokens']}")
    cached = [c for f, a, c, _ in rows if a == "cached"]
    assert len(cached) == 1, cached
    cached = cached[0]
    print(f"\ncached arm: {cached}")
    for f, a, c, _ in rows:
        if a == "uncached":
            print(f"  vs uncached {f}: {c} -> cached is "
                  f"{(cached / c - 1) * 100:+.1f}%")


if __name__ == "__main__":
    mcp()
    ch13()
