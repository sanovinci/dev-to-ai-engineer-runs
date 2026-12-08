"""Appendix C: real retrieval over the three round-tripped corpora.

appendix_c_checks.py measured what survives extraction without an embedding
model. This measures retrieval: Chapter 5's chunkers, embedder, questions and
gold set, imported from scripts/ch4_retrieval.py unchanged, run over each
corpus after the same HTML round trip (pandoc to HTML, appendix_c_extract.py
back).

Gold offsets do not survive extraction (0/7 verbatim at their source offset),
so the gold answer is located in each extracted text by its content: the
recorded answer text and the extracted text are both normalised the way
appendix_c_checks.py normalises them (markup characters and whitespace runs
collapsed to one space, lowercased), the answer is found once and only once,
and the match is mapped back to character offsets in the extracted text.
The gold section for the section configs is the section chunk that holds the
start of that located span.

Control, run first: mops.md with no round trip, scored two ways.
  A. recorded spans and section offsets, exactly as ch4_retrieval.py scores
     them. Must reproduce runs/ch4-retrieval-2026-08-29.jsonl's hit@1 and
     hit@3 in all 35 scored cells, or the run stops.
  B. spans and sections located by content, as the round-tripped corpora are
     scored. Every cell that disagrees with A is printed. Any disagreement is
     a property of the locating method, and the round-trip rows inherit it.

Both gold rules are reported for the fixed_* configs: overlap (the 08-29
rule) and containment (the chunk holds the whole located span). The section
configs are scored on the gold section under both, as in Chapter 5.

The embedding model revision is the one ch4_retrieval.py pins
(EMBED_REVISION). The run header records the resolved path; errata 88 to 90
explain why that matters.

Usage: python scripts/appendix_c_retrieval.py
Writes runs/appendix-c-retrieval-<date>.{txt,jsonl}; refuses to overwrite.
"""
import hashlib
import json
import os
import pathlib
import platform
import re
import subprocess
import sys
from datetime import datetime, timezone

sys.path.insert(0, "scripts")
import ch4_retrieval as c5  # noqa: E402  loads the embedding model at import
from appendix_c_extract import html_to_corpus  # noqa: E402
import bs4  # noqa: E402
import numpy as np  # noqa: E402

RECORD = "runs/ch4-retrieval-2026-08-29.jsonl"
SOURCE = "corpus/mops.md"
CORPORA = [("control-raw", "corpus/mops.md", False),
           ("original", "corpus/mops.md", True),
           ("table-injury", "corpus/mops-table.md", True),
           ("visualheader-injury", "corpus/mops-visualheader.md", True)]
SCORED = [1, 2, 3, 4, 5, 6, 8]
MARKUP = set("*_`~#|>")


def norm_map(s: str):
    """The normalisation appendix_c_checks.norm applies, with an index map
    from each normalised character back to its position in s."""
    out, idx = [], []
    for i, ch in enumerate(s):
        c = " " if (ch in MARKUP or ch.isspace()) else ch.lower()
        assert len(c) == 1, f"lowercasing changed length at {i}: {ch!r}"
        if c == " " and (not out or out[-1] == " "):
            continue
        out.append(c)
        idx.append(i)
    if out and out[-1] == " ":
        out.pop()
        idx.pop()
    return "".join(out), idx


def locate(answer: str, text: str):
    n_ans, _ = norm_map(answer)
    n_txt, idx = norm_map(text)
    count = n_txt.count(n_ans)
    if count != 1:
        return None, count
    k = n_txt.find(n_ans)
    return (idx[k], idx[k + len(n_ans) - 1] + 1), 1


def round_trip(md: str) -> str:
    html = subprocess.run(["pandoc", "-f", "markdown", "-t", "html"], input=md,
                          capture_output=True, text=True, check=True).stdout
    return html_to_corpus(html)


def main():
    stamp = datetime.now(timezone.utc)
    date = stamp.strftime("%Y-%m-%d")
    out_txt = f"runs/appendix-c-retrieval-{date}.txt"
    out_jsonl = f"runs/appendix-c-retrieval-{date}.jsonl"
    for p in (out_txt, out_jsonl):
        if os.path.exists(p):
            sys.exit(f"refusing to overwrite {p}")

    source = open(SOURCE, encoding="utf-8").read()
    answers = {q: source[g["span"][0]:g["span"][1]] for q, g in c5.GOLD.items() if g}
    record = {}
    for line in open(RECORD):
        r = json.loads(line)
        if r.get("record_type") == "run_header":
            continue
        record[(r["config"], r["question_number"])] = r["results"]

    resolved = os.path.relpath(os.path.join(c5._path, "model.onnx"))
    try:
        commit = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True,
                                text=True, check=True).stdout.strip()
    except Exception:
        commit = "(unavailable)"
    pv = subprocess.run(["pandoc", "--version"], capture_output=True,
                        text=True).stdout.split("\n")[0]
    q_vecs = c5.embed([c5.QUESTIONS[i] for i in sorted(c5.QUESTIONS)])
    q_vec = {i: q_vecs[k] for k, i in enumerate(sorted(c5.QUESTIONS))}

    L, records = [], []
    W = L.append
    header = {"record_type": "run_header", "utc": stamp.isoformat(), "git_commit": commit,
              "requested_model": c5.EMBED_MODEL, "resolved_model_path": resolved,
              "python": platform.python_version(), "machine": platform.machine(),
              "fastembed": c5.fastembed.__version__,
              "onnxruntime": c5.onnxruntime.__version__, "numpy": np.__version__,
              "pandoc": pv, "beautifulsoup4": bs4.__version__,
              "gold_answers_from": f"{SOURCE} sliced at the spans in ch4_retrieval.GOLD",
              "control_record": RECORD}
    W("Appendix C: retrieval over the round-tripped corpora")
    W("=" * 78)
    for k, v in header.items():
        if k != "record_type":
            W(f"{k:<20}: {v}")
    W("scored questions    : Q1 Q2 Q3 Q4 Q5 Q6 Q8 (n=7). Q7 has no gold; max score reported.")
    W("")

    summary = {}
    for cname, path, rt in CORPORA:
        raw = open(path, "rb").read()
        md = raw.decode("utf-8")
        text = round_trip(md) if rt else md
        W("-" * 78)
        W(f"CORPUS {cname}: {path}  sha256 {hashlib.sha256(raw).hexdigest()}")
        W(f"  round trip: {'pandoc -> html -> appendix_c_extract' if rt else 'none'}"
          f"   chars {len(text):,}   sha256 {hashlib.sha256(text.encode()).hexdigest()[:16]}...")

        located = {}
        for q in SCORED:
            span, count = locate(answers[q], text)
            located[q] = span
            W(f"  Q{q} gold answer located: "
              + (f"[{span[0]}-{span[1]}]" if span else f"NOT FOUND (matches: {count})")
              + (f"   recorded [{c5.GOLD[q]['span'][0]}-{c5.GOLD[q]['span'][1]}]"
                 if not rt else ""))
        W("")

        modes = [("recorded", True), ("located", False)] if not rt else [("located", False)]
        for cfg, params, fn in c5.CONFIGS:
            chunks = fn(text)
            vecs = c5.embed([c["text"] for c in chunks])
            is_section = cfg.startswith("section")
            for q in sorted(c5.QUESTIONS):
                scores = vecs @ q_vec[q]
                order = [int(i) for i in scores.argsort()[::-1][:5]]
                top = [{"rank": r + 1, "chunk": ci, "score": round(float(scores[ci]), 6),
                        "start": chunks[ci]["start"], "end": chunks[ci]["end"]}
                       for r, ci in enumerate(order)]
                rec = {"corpus": cname, "config": cfg, "question_number": q, "top5": top}
                if q not in SCORED:
                    rec["max_score"] = top[0]["score"]
                    records.append(rec)
                    summary.setdefault((cname, "q7"), {})[cfg] = top[0]["score"]
                    continue
                for mode, use_recorded in modes:
                    if use_recorded:
                        a, b = c5.GOLD[q]["span"]
                        gsec = c5.GOLD[q]["section"]
                    else:
                        if located[q] is None:
                            rec[mode] = None
                            continue
                        a, b = located[q]
                        holder = [c for c in fn(text) if c["start"] <= a < c["end"]] \
                            if is_section else []
                        gsec = holder[0]["start"] if holder else None

                    def gold(ci, rule):
                        c = chunks[ci]
                        if is_section:
                            return c["start"] == gsec
                        if rule == "overlap":
                            return c["start"] < b and c["end"] > a
                        return c["start"] <= a and c["end"] >= b

                    res = {}
                    for rule in ("overlap", "containment"):
                        flags = [gold(t["chunk"], rule) for t in top]
                        res[rule] = {"hit@1": flags[0], "hit@3": any(flags[:3]),
                                     "hit@5": any(flags)}
                    res["span"] = [a, b]
                    if is_section:
                        res["gold_section_start"] = gsec
                    rec[mode] = res
                records.append(rec)

    # --- control checks ---------------------------------------------------
    by = {(r["corpus"], r["config"], r["question_number"]): r for r in records}
    cfgs = [c for c, _, _ in c5.CONFIGS]
    W("=" * 78)
    W("CONTROL A: control-raw, recorded spans, overlap rule, vs " + RECORD)
    bad = []
    for cfg in cfgs:
        for q in SCORED:
            got = by[("control-raw", cfg, q)]["recorded"]["overlap"]
            want = record[(cfg, q)]
            for h in ("hit@1", "hit@3"):
                if got[h] != want[h]:
                    bad.append(f"{cfg} Q{q} {h} got {got[h]} want {want[h]}")
    W(f"  cells compared: {len(cfgs) * len(SCORED) * 2}   disagreements: {len(bad)}")
    for b_ in bad:
        W(f"    {b_}")
    if bad:
        print("\n".join(L))
        sys.exit("CONTROL A FAILED: the harness does not reproduce the 08-29 record")
    W("  PASS")
    W("")
    W("CONTROL B: control-raw, located spans vs recorded spans")
    diffs = []
    for cfg in cfgs:
        for q in SCORED:
            r = by[("control-raw", cfg, q)]
            for rule in ("overlap", "containment"):
                for h in ("hit@1", "hit@3"):
                    if r["recorded"][rule][h] != r["located"][rule][h]:
                        diffs.append(f"{cfg} Q{q} {rule} {h}: recorded "
                                     f"{r['recorded'][rule][h]} located {r['located'][rule][h]}")
    W(f"  cells compared: {len(cfgs) * len(SCORED) * 4}   disagreements: {len(diffs)}")
    for d in diffs:
        W(f"    {d}")
    W("")

    # --- summary ----------------------------------------------------------
    W("=" * 78)
    W("SUMMARY  (located spans; recall@3 and hit@1 over n=7)")
    W("")
    W(f"  {'corpus':<22}{'rule':<13}{'metric':<10}" + "".join(f"{c:<13}" for c in cfgs))
    for cname, _, _ in CORPORA:
        for rule in ("overlap", "containment"):
            for h in ("hit@3", "hit@1"):
                cells = []
                for cfg in cfgs:
                    vals = [by[(cname, cfg, q)]["located"] for q in SCORED]
                    n = sum(1 for v in vals if v and v[rule][h])
                    cells.append(f"{n}/7")
                lab = "recall@3" if h == "hit@3" else "hit@1"
                W(f"  {cname:<22}{rule:<13}{lab:<10}" + "".join(f"{c:<13}" for c in cells))
        W(f"  {cname:<22}{'':<13}{'Q7 max':<10}"
          + "".join(f"{summary[(cname, 'q7')][c]:<13.3f}" for c in cfgs))
        W("")
    W("  section and section_path are scored on the gold section under both rules.")
    W("")
    W("PER QUESTION hit@3, located spans, containment  (overlap in brackets where it differs)")
    W(f"  {'corpus':<22}{'Q':<4}" + "".join(f"{c:<13}" for c in cfgs))
    for cname, _, _ in CORPORA:
        for q in SCORED:
            cells = []
            for cfg in cfgs:
                v = by[(cname, cfg, q)]["located"]
                if v is None:
                    cells.append("-")
                    continue
                c_ = "Y" if v["containment"]["hit@3"] else "n"
                o_ = "Y" if v["overlap"]["hit@3"] else "n"
                cells.append(c_ if c_ == o_ else f"{c_} ({o_})")
            W(f"  {cname:<22}Q{q:<3}" + "".join(f"{c:<13}" for c in cells))
        W("")

    with open(out_txt, "w") as f:
        f.write("\n".join(L) + "\n")
    with open(out_jsonl, "w") as f:
        f.write(json.dumps(header, ensure_ascii=False) + "\n")
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"wrote {out_txt} and {out_jsonl}")


if __name__ == "__main__":
    main()
