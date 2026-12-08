"""Appendix C: the four corpus checks, run on the original and two injury corpora.

Replaces appendix_c_extract_run.py as the source of Appendix C's numbers.
That harness scored a "hit" when any chunk anywhere in the corpus covered
half of the gold span's character offsets. It never used the question and
never retrieved anything, and the offsets came from mops.md while the chunks
came from a different file. mops.md reversed character by character scored
7/7 under it. Nothing it printed measured retrieval.

This script measures only what can be measured without an embedding model:

  1. heading presence   ATX heading lines before and after the round trip
  2. heading form       bold-only lines that look like headings
  3. stability          extract twice, byte-identical or not; whether
                        each gold answer survives verbatim, and where
  4. text presence      each gold answer, whitespace and markup normalised,
                        found in the extracted text or not
  5. chunk holds answer whether one chunk under chunk_fixed(500, 50) and
                        under chunk_sections holds a whole gold answer.
                        This is containment, not retrieval: it says the
                        answer can be returned, not that it would be.

Round trip: markdown -> HTML with pandoc -> back with appendix_c_extract.py.

Usage: python scripts/appendix_c_checks.py > runs/appendix-c-checks-<date>.txt
"""
import ast
import hashlib
import json
import platform
import re
import subprocess
import sys
from datetime import datetime, timezone

sys.path.insert(0, "scripts")
from appendix_c_extract import html_to_corpus  # noqa: E402
import bs4  # noqa: E402

GOLD_SRC = "runs/ch4-retrieval-2026-08-29.jsonl"
SOURCE = "corpus/mops.md"
CORPORA = [("original", "corpus/mops.md"),
           ("table-injury", "corpus/mops-table.md"),
           ("visualheader-injury", "corpus/mops-visualheader.md")]


def load_chunkers():
    """chunk_fixed and chunk_sections, read from the Chapter 5 script by AST
    so the embedding model it loads at import is never touched."""
    src = open("scripts/ch4_retrieval.py").read()
    ns = {"re": re}
    for node in ast.parse(src).body:
        if isinstance(node, ast.FunctionDef) and node.name in ("chunk_fixed", "chunk_sections"):
            exec(compile(ast.Module([node], []), "ch4_retrieval.py", "exec"), ns)
    return ns["chunk_fixed"], ns["chunk_sections"]


def norm(s: str) -> str:
    s = re.sub(r"[*_`~#|>]", " ", s)
    return re.sub(r"\s+", " ", s).strip().lower()


def round_trip(md: str) -> str:
    html = subprocess.run(["pandoc", "-f", "markdown", "-t", "html"], input=md,
                          capture_output=True, text=True, check=True).stdout
    return html_to_corpus(html)


def main():
    chunk_fixed, chunk_sections = load_chunkers()
    source = open(SOURCE, encoding="utf-8").read()
    gold = {}
    for line in open(GOLD_SRC):
        r = json.loads(line)
        q = r.get("question_number")
        if r.get("gold") and q not in gold:
            a, b = r["gold"]["span"]
            gold[q] = (a, source[a:b])
    pv = subprocess.run(["pandoc", "--version"], capture_output=True, text=True).stdout.split("\n")[0]

    print("Appendix C: corpus checks after an HTML round trip")
    print("=" * 74)
    print(f"utc          : {datetime.now(timezone.utc).isoformat(timespec='seconds')}")
    print(f"python       : {platform.python_version()}   {pv}   beautifulsoup4 {bs4.__version__}")
    print(f"platform     : {platform.platform()}")
    print(f"gold answers : {len(gold)} spans from {GOLD_SRC}, sliced from {SOURCE}")
    print("no embedding model was loaded. nothing below is a retrieval score.")
    print()

    for name, path in CORPORA:
        raw = open(path, "rb").read()
        md = raw.decode("utf-8")
        out1, out2 = round_trip(md), round_trip(md)
        print("-" * 74)
        print(f"{name}: {path}  sha256 {hashlib.sha256(raw).hexdigest()[:16]}...")
        print("-" * 74)
        h_in = len(re.findall(r"^#{1,6} ", md, re.M))
        h_out = len(re.findall(r"^#{1,6} ", out1, re.M))
        b_in = len(re.findall(r"^\*\*[^*\n]+\*\*\s*$", md, re.M))
        b_out = len(re.findall(r"^\*\*[^*\n]+\*\*\s*$", out1, re.M))
        print(f"  1 heading presence : {h_in} ATX headings in, {h_out} out")
        print(f"  2 heading form     : {b_in} bold-only lines in source "
              f"(headings that are not headings)")
        print(f"  3 stability        : two extractions byte-identical: {out1 == out2}")
        print(f"                       chars in {len(md):,}, out {len(out1):,}")
        present = 0
        holds_f = holds_s = 0
        cf = [norm(c["text"]) for c in chunk_fixed(out1, 500, 50)]
        cs = [norm(c["text"]) for c in chunk_sections(out1)]
        nout = norm(out1)
        for q, (a, text) in sorted(gold.items()):
            t = norm(text)
            found = t in nout
            present += found
            # The whole answer, not a prefix: MOP-014 and MOP-021 open their
            # procedures with the same sentence, so a prefix finds the wrong one.
            pos = out1.find(text)
            shift = "reformatted" if pos < 0 else f"verbatim, {pos - a:+d} chars"
            f_ok = any(t in c for c in cf)
            s_ok = any(t in c for c in cs)
            holds_f += f_ok
            holds_s += s_ok
            print(f"    Q{q}  {len(text):4d}c  present {'Y' if found else 'n'}  "
                  f"offset shift {shift:<20} one fixed_500 chunk holds it {'Y' if f_ok else 'n'}"
                  f"  one section chunk holds it {'Y' if s_ok else 'n'}")
        print(f"  4 text presence    : {present}/{len(gold)} answers present after extraction")
        print(f"  5 chunk holds whole answer: fixed_500 {holds_f}/{len(gold)}, "
              f"sections {holds_s}/{len(gold)}  ({len(cf)} and {len(cs)} chunks)")
        print()


if __name__ == "__main__":
    main()
