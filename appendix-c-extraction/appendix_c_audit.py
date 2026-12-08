"""Audit of Appendix C Draft 1: why its 7/7 results and its printed extractor
were withdrawn on 2026-10-14.

Two tests, both offline:

  A. The Draft 1 scorer (appendix_c_extract_run.locate_gold over chunk_fixed)
     run on mops.md and on two corpora that hold no answers at all: mops.md
     reversed character by character, and its words shuffled. If an
     answerless corpus scores 7/7, the scorer does not measure retrieval.
  B. The extractor printed in Draft 1, run on mops.md rendered to HTML by
     pandoc: bytes kept, and whether CR-9000 (named twice in the corpus)
     survives.

Usage: python scripts/appendix_c_audit.py > runs/appendix-c-audit-<date>.txt
"""
import json
import random
import subprocess
import sys

sys.path.insert(0, "scripts")
import appendix_c_extract_run as draft1  # noqa: E402
from bs4 import BeautifulSoup  # noqa: E402


def draft1_printed_extractor(html_text):
    # Verbatim from Appendix C Draft 1, the "HTML extraction" block.
    soup = BeautifulSoup(html_text, 'html.parser')

    # Remove script and style elements
    for elem in soup(['script', 'style']):
        elem.decompose()

    # Collect text, converting headings to ATX
    out = []
    for tag in soup.descendants:
        if tag.name in ['h1', 'h2', 'h3', 'h4', 'h5', 'h6']:
            level = int(tag.name[1])
            text = tag.get_text().strip()
            if text:
                out.append('#' * level + ' ' + text)
        elif tag.name == 'hr':
            out.append('---')
        elif tag.name == 'pre':
            out.append('```\n' + tag.get_text() + '```')

    markdown = '\n'.join(out)
    return markdown


def main():
    gold = {}
    for line in open(draft1.GOLD_SRC):
        r = json.loads(line)
        q = r.get("question_number")
        if q in draft1.QUESTIONS and q not in gold:
            gold[q] = r["gold"]["span"]
    real = open("corpus/mops.md", encoding="utf-8").read()
    words = real.split()
    random.Random(0).shuffle(words)

    print("A. Draft 1 scorer on corpora with and without the answers")
    for name, text in [("mops.md", real),
                       ("mops.md reversed character by character", real[::-1]),
                       ("mops.md words shuffled, seed 0", " ".join(words))]:
        chunks = draft1.chunk_fixed(text)
        hits = sum(any(draft1.locate_gold(c["text"], text, gold[q]) for c in chunks)
                   for q in gold)
        print(f"   {name:42} {hits}/{len(gold)}")
    print()

    html = subprocess.run(["pandoc", "-f", "markdown", "-t", "html", "corpus/mops.md"],
                          capture_output=True, text=True, check=True).stdout
    out = draft1_printed_extractor(html)
    print("B. Draft 1 printed extractor on mops.md via pandoc HTML")
    print(f"   bytes in  : {len(real.encode()):,}")
    print(f"   bytes out : {len(out.encode()):,}")
    print(f"   'CR-9000' occurrences in / out: {real.count('CR-9000')} / {out.count('CR-9000')}")
    print("   first five output lines:")
    for line in out.splitlines()[:5]:
        print(f"     {line}")


if __name__ == "__main__":
    main()
