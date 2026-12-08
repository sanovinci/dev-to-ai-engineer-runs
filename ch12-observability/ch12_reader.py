"""Ch 12's printed reader, run against the chapter's artifact.

The two blocks under "Reading it back" in chapter-12-observability.md are
pasted below verbatim (the loader, then print_session). They exist in no
other script: ch9_grade.py is the grader that printed the chapter's table.
This file runs the printed reader so it has a record, and tallies with a
Counter the counts the chapter says came out of it. No API calls.

Usage: python scripts/ch12_reader.py runs/ch9-caps-2026-09-05.jsonl
"""
import sys
from collections import Counter

path = sys.argv[1]

# ---- verbatim from the chapter: the loader
import collections, json

spans = collections.defaultdict(list)
finals, handoffs = {}, collections.defaultdict(list)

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

# ---- verbatim from the chapter: print_session
def print_session(session_id):
    by_parent = collections.defaultdict(list)
    for s in spans[session_id]:
        by_parent[s["parent_span_id"]].append(s)

    def walk(parent, depth):
        for s in by_parent[parent]:
            names = ",".join(c["name"] for c in s["tool_calls"]) or "-"
            flag = " TRUNCATED" if s["truncated"] else ""
            print(f"{'  ' * depth}{s['loop']} step={s['step']} "
                  f"stop={s['stop_reason']} tools={names}{flag}")
            walk(s["span_id"], depth + 1)

    walk(None, 0)

# ---- tallies, with a Counter
n_records = sum(1 for _ in open(path))
all_spans = [s for ss in spans.values() for s in ss]
print("records", n_records)
print("sessions with spans", len(spans))
print("spans", len(all_spans))
print("truncated spans", sum(1 for s in all_spans if s["truncated"]))
print("stop_reason", dict(Counter(s["stop_reason"] for s in all_spans)))
print("finals", len(finals), "handoffs", sum(len(h) for h in handoffs.values()))
first = sorted(spans)[0]
print("\nprint_session(%r):" % first)
print_session(first)
