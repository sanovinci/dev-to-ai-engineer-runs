#!/usr/bin/env python3
"""
count_api_calls.py — how many API calls the book actually made.

Chapter 13's opening claims a total. The draft said 681 and nothing in the
repo derives it, so it was replaced with a marker. This script derives it,
and where it cannot, it says so rather than guessing.

The problem: the artifacts do not share a schema. Some log one record per
API call with a `request_id`. Some log one record per trial with a `calls`
count inside it. Some log stream events, where 108 records are one call.
Some log no API calls at all, because the run was retrieval or indexing
only. A single heuristic across all of them produces a number that looks
authoritative and is wrong.

So: one explicit rule per file, three buckets, and a total that is stated
as a floor rather than a fact.

Rules:
  per_call      one record per API call, identified by request_id or a
                usage field
  sum_calls     one record per trial, with an integer `calls` field to sum
  events        stream events, not calls; counted separately and excluded
  no_api        no model calls in this run at all (retrieval, indexing,
                scoring, schema probes)
  unknown       needs a human to look

Usage:
    python3 count_api_calls.py [DIR]
"""

import json
import sys
import glob
import pathlib

# Explicit per-file rules. Add a line when you add a run. An artifact with
# no rule lands in `unknown` and shows up in the output, which is the point.
RULES = {
    "ch1-sampling":            "per_call",
    "ch2-collapse":            "per_call",
    "ch3-router-typed":        "ch3_special",
    "ch4-retrieval":           "no_api",
    "ch4-gold-containment":    "no_api",
    "ch5":                     "per_call",
    "ch5-runA-syscontrol-1":   "per_call",
    "ch5-runA-syscontrol-2":   "per_call",
    "ch5-runB-baseline-logged": "per_call",
    "ch5-runB-chunk1000":      "per_call",
    "ch5-runB-chunk1000-logged": "per_call",
    "ch5-runB-k4-logged":      "per_call",
    "ch5-runBprime-k4":        "per_call",
    # ch6's direct/remote pairs time a local function against an MCP round
    # trip. Neither is a model completion. Section 4 issues six
    # count_tokens requests, which are API requests and are free.
    "ch6-mcp-vs-function":     "no_api",
    "ch7-grader-rungs":        "per_call",
    "ch7-grader-rungs-round2": "per_call",
    "ch7-judge-blind":         "per_call",
    "ch7-state":               "per_call",
    "ch8-injection":           "sum_calls",
    "ch9-caps":                "per_call",
    "ch9-smoke":               "per_call",
    "ch10":                    "per_call",
    "ch10-cancel":             "per_call",
    "ch10-error-probe":        "sum_http_requests",
    "ch10-events":             "events",
    "ch11-pgvector":           "no_api",
    "ch11-ivfflat-control":    "no_api",
    "ch11-ivfflat-rebuild":    "no_api",
    "ch13-cost-caching":       "per_call",
    "ch13-router-classifier":  "per_call",
    "ch13-router-replay":      "no_api",
    # one record per session with a `calls` count, plus per-arm summaries
    # that repeat the total, so the summaries must be skipped
    "ch14-async":              "sum_calls_sessions",
}

# Artifact prefix -> the book chapter that spends it, in the numbering after
# the 2026-09-07 renumber. Filenames keep the number they were written under,
# so ch9-caps is Chapter 12. Longest prefix wins, as for RULES.
BOOK_CHAPTER = {
    "ch1-": 1, "ch2-": 2, "ch3-": 3, "ch4-": 5, "ch5": 8, "ch6-": 9,
    "ch7-grader": 10, "ch7-judge": 10, "ch7-state": 7, "ch8-": 11,
    "ch9-": 12, "ch10": 14, "ch11-": 6, "ch13-": 13, "ch14-": 14,
}

META = {"run_header", "arm_summary", "summary", "header", "config", "env"}
# A record is one API call if it carries any of these. Different harnesses
# log different fields, and `stop_reason` is the only one present in the
# Ch 7 and Ch 10 cancel artifacts, so it has to be in the list.
CALL_KEYS = ("request_id", "usage_input_tokens", "usage_input", "usage",
             "usage_output_tokens", "stop_reason")


def records(path):
    for line in open(path):
        line = line.strip()
        if not line:
            continue
        try:
            d = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(d, dict):
            yield d


DATE_SUFFIX = __import__("re").compile(r"-\d{4}-\d{2}-\d{2}$")


def stem(name):
    """Rule key: filename without .jsonl and without a trailing ISO date.

    `ch5-2026-08-30.jsonl` becomes `ch5`, which is why the RULES table has
    a `ch5` key as well as the longer run names.
    """
    s = name[:-6] if name.endswith(".jsonl") else name
    s = DATE_SUFFIX.sub("", s)
    return s


def main(argv):
    root = pathlib.Path(argv[1] if len(argv) > 1 else ".")
    files = sorted(glob.glob(str(root / "*.jsonl")))
    if not files:
        sys.exit(f"no .jsonl artifacts in {root}")

    counted, unknown, events, noapi = [], [], [], []

    for path in files:
        name = pathlib.Path(path).name
        # longest-prefix match, so ch5-2026-08-30-prose.jsonl and
        # ch5-runB-k4-logged.jsonl both resolve without a rule per date
        key = stem(name)
        matches = [k for k in RULES if key.startswith(k)]
        rule = RULES[max(matches, key=len)] if matches else "unknown"
        recs = list(records(path))

        if rule == "per_call":
            n = sum(1 for d in recs
                    if d.get("record_type") not in META
                    and any(k in d for k in CALL_KEYS))
            counted.append((name, rule, n, len(recs)))
        elif rule == "sum_calls":
            n = sum(int(d["calls"]) for d in recs if isinstance(
                d.get("calls"), int))
            counted.append((name, rule, n, len(recs)))
        elif rule == "sum_calls_sessions":
            n = sum(int(d["calls"]) for d in recs
                    if d.get("record_type") not in META
                    and isinstance(d.get("calls"), int))
            counted.append((name, rule, n, len(recs)))
        elif rule == "sum_http_requests":
            n = sum(int(d["http_requests_sent"]) for d in recs
                    if "http_requests_sent" in d)
            counted.append((name, rule, n, len(recs)))
        elif rule == "ch3_special":
            # A_before and B_after are ten completions each. C_usage
            # re-reports those same twenty, keyed before_N / after_N, and
            # is not a third set. The script also makes one truncation
            # probe call that raises before the save step, so it is in the
            # .txt capture and not in the JSONL. That call is real and is
            # added here.
            n = sum(len(d["results"]) for d in recs if "results" in d) + 1
            counted.append((name, rule + " (+1 unlogged)", n, len(recs)))
        elif rule == "events":
            events.append((name, rule, len(recs), len(recs)))
        elif rule == "no_api":
            noapi.append((name, rule, 0, len(recs)))
        else:
            unknown.append((name, rule, None, len(recs)))

    def table(title, rows):
        print(f"\n{title}")
        print("-" * 74)
        for name, rule, n, tot in rows:
            shown = "?" if n is None else str(n)
            print(f"{name:<44}{rule:<12}{shown:>7} calls /{tot:>5} records")

    table("COUNTED", counted)
    table("STREAM EVENTS (not calls, excluded from the total)", events)
    table("NO API CALLS IN THIS RUN", noapi)
    table("UNKNOWN — needs a rule before the total means anything", unknown)

    # Chapter 13 opens with the number of calls the book made before it,
    # in reading order, so the subtotal it needs is Chapters 1 to 12.
    by_ch = {}
    for name, _, n, _ in counted:
        key = stem(name)
        hits = [k for k in BOOK_CHAPTER if key.startswith(k)]
        ch = BOOK_CHAPTER[max(hits, key=len)] if hits else None
        by_ch[ch] = by_ch.get(ch, 0) + n
    print("\nBY BOOK CHAPTER (counted artifacts only)")
    print("-" * 74)
    for ch in sorted(c for c in by_ch if c is not None):
        print(f"Chapter {ch:<3}{by_ch[ch]:>7} calls")
    if None in by_ch:
        print(f"no chapter{by_ch[None]:>7} calls")
    before13 = sum(n for c, n in by_ch.items() if c is not None and c < 13)
    print(f"\nChapters 1 to 12, the runs before Chapter 13 in reading order: "
          f"{before13} calls")
    print("Every unknown artifact above belongs to Appendix C, which comes after")
    print("Chapter 13, so this subtotal does not depend on them. It is still a")
    print("floor: Chapter 1's first trial and Chapter 4's trace run were not kept.")

    total = sum(n for _, _, n, _ in counted)
    print("\n" + "=" * 74)
    print(f"derived floor: {total} API calls across {len(counted)} artifacts")
    print("=" * 74)
    if unknown:
        print(f"{len(unknown)} artifacts have no rule. Until they do, this")
        print("number is a floor, not a total.")
        print()
        print("Suggested sentence for Chapter 13's opening:")
        print(f'  "it has made more than {total} API calls"')
        print("which is defensible from the records as they stand.")
    else:
        print("Every artifact has a rule. This is a total, not a floor,")
        print("and the derivation is this script.")
    print()
    print("Chapter 1's re-run adds calls. Re-run this after it and after")
    print("any new harness, and put the output in the repo's")
    print("'how to check a number' page.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
