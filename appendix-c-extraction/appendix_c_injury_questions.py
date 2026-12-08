"""Appendix C: two questions whose answers sit inside the injuries.

Appendix C Draft 2 says its injuries "did not touch a single answer", and
that a fair test needs "a question whose answer sits inside the damage".
These are those questions, written and committed before this script was
first run.

  Q9   table injury. POL-002's prose list of role codes becomes a table.
       The answer is the route-reflector row: `rr` for route reflector.
  Q10  visual-header injury. MOP-014's `### Scope` becomes `**Scope**`.
       The answer is its platform line: NX-4200. MOP-021's Scope is the
       near-miss: same sentence shape, CR-9000.

The answers change form between corpora (prose list against table row), so
gold is a regex over the normalised text rather than a source span. It must
match exactly once in every corpus; the match is mapped back to character
offsets, and scoring is otherwise appendix_c_retrieval.py's: overlap and
containment for fixed_*, the section chunk holding the span for section
configs. Chunkers, embedder and the pinned model revision are imported from
ch4_retrieval.py unchanged.

Usage: python scripts/appendix_c_injury_questions.py
Writes runs/appendix-c-injury-questions-<date>.{txt,jsonl}; refuses to overwrite.
"""
import hashlib
import json
import os
import platform
import re
import subprocess
import sys
from datetime import datetime, timezone

sys.path.insert(0, "scripts")
import ch4_retrieval as c5  # noqa: E402  loads the pinned embedding model
from appendix_c_retrieval import CORPORA, norm_map, round_trip  # noqa: E402

QUESTIONS = {
    9: "Which two-letter code identifies a route reflector in a device hostname?",
    10: "Which hardware platform is the edge router line card replacement "
        "procedure for?",
}
# Over the normalised text: markup and whitespace runs are one space, lowercase.
GOLD = {
    9: r"rr (for )?route reflector",
    10: r"applies to the nx-4200 platform only",
}
INJURED = {9: "table-injury", 10: "visualheader-injury"}


def locate(pattern, text):
    n, idx = norm_map(text)
    ms = list(re.finditer(pattern, n))
    if len(ms) != 1:
        return None, len(ms)
    m = ms[0]
    return (idx[m.start()], idx[m.end() - 1] + 1), 1


def main():
    stamp = datetime.now(timezone.utc)
    date = stamp.strftime("%Y-%m-%d")
    out_txt = f"runs/appendix-c-injury-questions-{date}.txt"
    out_jsonl = f"runs/appendix-c-injury-questions-{date}.jsonl"
    for p in (out_txt, out_jsonl):
        if os.path.exists(p):
            sys.exit(f"refusing to overwrite {p}")

    commit = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True,
                            text=True).stdout.strip()
    qv = c5.embed([QUESTIONS[q] for q in sorted(QUESTIONS)])
    q_vec = {q: qv[k] for k, q in enumerate(sorted(QUESTIONS))}
    cfgs = [c for c, _, _ in c5.CONFIGS]

    L, records = [], []
    W = L.append
    header = {"record_type": "run_header", "utc": stamp.isoformat(), "git_commit": commit,
              "resolved_model_path": os.path.relpath(os.path.join(c5._path, "model.onnx")),
              "python": platform.python_version(), "fastembed": c5.fastembed.__version__,
              "questions": QUESTIONS, "gold_patterns": GOLD, "injured_corpus": INJURED}
    W("Appendix C: questions whose answers sit inside the injuries")
    W("=" * 78)
    for k, v in header.items():
        if k != "record_type":
            W(f"{k:<20}: {v}")
    W("")

    res = {}
    for cname, path, rt in CORPORA:
        raw = open(path, "rb").read()
        text = round_trip(raw.decode("utf-8")) if rt else raw.decode("utf-8")
        W("-" * 78)
        W(f"CORPUS {cname}: {path}  sha256 {hashlib.sha256(raw).hexdigest()[:16]}...")
        spans = {}
        for q in sorted(QUESTIONS):
            span, n = locate(GOLD[q], text)
            spans[q] = span
            W(f"  Q{q} gold located: " + (f"[{span[0]}-{span[1]}] "
              f"{text[span[0]:span[1]]!r}" if span else f"NOT FOUND ({n} matches)"))
        for cfg, _, fn in c5.CONFIGS:
            chunks = fn(text)
            vecs = c5.embed([c["text"] for c in chunks])
            sec = cfg.startswith("section")
            for q in sorted(QUESTIONS):
                if spans[q] is None:
                    continue
                a, b = spans[q]
                gsec = next((c["start"] for c in chunks if c["start"] <= a < c["end"]), None)
                scores = vecs @ q_vec[q]
                order = [int(i) for i in scores.argsort()[::-1][:5]]

                def gold(ci, rule):
                    c = chunks[ci]
                    if sec:
                        return c["start"] == gsec
                    if rule == "overlap":
                        return c["start"] < b and c["end"] > a
                    return c["start"] <= a and c["end"] >= b

                top = []
                for r, ci in enumerate(order, 1):
                    c = chunks[ci]
                    head = c.get("label") or " ".join(c["text"].split())[:40]
                    top.append({"rank": r, "chunk": ci, "score": round(float(scores[ci]), 6),
                                "start": c["start"], "end": c["end"],
                                "gold_overlap": gold(ci, "overlap"),
                                "gold_containment": gold(ci, "containment"),
                                "label": head})
                hits = {rule: {"hit@1": top[0][f"gold_{rule}"],
                               "hit@3": any(t[f"gold_{rule}"] for t in top[:3])}
                        for rule in ("overlap", "containment")}
                res[(cname, cfg, q)] = hits
                records.append({"corpus": cname, "config": cfg, "question_number": q,
                                "gold_span": [a, b], "gold_section_start": gsec if sec else None,
                                "results": hits, "top5": top})
                W(f"  Q{q:<3}{cfg:<14} hit@3 containment "
                  f"{'Y' if hits['containment']['hit@3'] else 'n'}  overlap "
                  f"{'Y' if hits['overlap']['hit@3'] else 'n'}   top3: "
                  + " | ".join(f"{t['score']:.3f} {t['label'][:28]}" for t in top[:3]))
        W("")

    W("=" * 78)
    W("SUMMARY  hit@3 / hit@1 under containment (overlap in brackets where it differs)")
    W(f"  {'Q':<5}{'corpus':<22}" + "".join(f"{c:<14}" for c in cfgs))
    for q in sorted(QUESTIONS):
        for cname, _, _ in CORPORA:
            cells = []
            for cfg in cfgs:
                h = res.get((cname, cfg, q))
                if h is None:
                    cells.append("-")
                    continue
                c3, c1 = h["containment"]["hit@3"], h["containment"]["hit@1"]
                o3, o1 = h["overlap"]["hit@3"], h["overlap"]["hit@1"]
                s = f"{'Y' if c3 else 'n'}/{'Y' if c1 else 'n'}"
                if (c3, c1) != (o3, o1):
                    s += f" ({'Y' if o3 else 'n'}/{'Y' if o1 else 'n'})"
                cells.append(s)
            mark = "  <- injured" if INJURED[q] == cname else ""
            W(f"  Q{q:<4}{cname:<22}" + "".join(f"{c:<14}" for c in cells) + mark)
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
