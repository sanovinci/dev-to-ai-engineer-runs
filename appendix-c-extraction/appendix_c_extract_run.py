"""
WITHDRAWN 2026-10-14. Kept because runs/appendix-c-extraction-2026-09-15.*
were produced by it. Do not cite its numbers. locate_gold scores a hit when
any chunk anywhere in the corpus covers half the gold span's offsets; the
question is never used and nothing is retrieved, and mops.md reversed scores
7/7 (runs/appendix-c-audit-2026-10-14.txt). Appendix C's numbers now come
from scripts/appendix_c_checks.py.

Appendix C: Document extraction and chunker fragility.

Round-trip mops.md through HTML/PDF extraction and measure retrieval fidelity.
Three arms: round-trip extraction, deliberate injury (table), deliberate injury (visual header).

Scoring reuses Ch 5's containment rule unchanged. No API calls, no model involved.

Usage:
    python appendix_c_extract_run.py

Requires: beautifulsoup4 and pandoc (system command).
"""

import json
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from bs4 import BeautifulSoup

# ---------------------------------------------------------------- config

CORPUS_DIR = "corpus"
GOLD_SRC = "runs/ch4-retrieval-2026-08-29.jsonl"
QUESTIONS = [1, 2, 3, 4, 5, 6, 8]  # Q7 excluded per Ch 5 rule
THRESHOLD = 0.5

# ---------------------------------------------------------------- chunking

def chunk_fixed(text: str, size: int = 500, overlap: int = 50) -> list[dict]:
    """Ch 5's chunker, copied verbatim for reproducibility."""
    out, start, step = [], 0, size - overlap
    while start < len(text):
        out.append({"start": start, "end": min(start + size, len(text)),
                    "text": text[start:start + size]})
        start += step
    return out


# ---------------------------------------------------------------- extraction

def markdown_to_html(md_text: str) -> str:
    """Render markdown to HTML using pandoc."""
    with tempfile.NamedTemporaryFile(mode='w', suffix='.md', delete=False) as f:
        f.write(md_text)
        md_path = f.name

    try:
        result = subprocess.run(
            ['pandoc', md_path, '-t', 'html'],
            capture_output=True, text=True, check=True, timeout=10
        )
        return result.stdout
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None
    except Exception:
        return None
    finally:
        try:
            Path(md_path).unlink()
        except:
            pass


def html_to_markdown(html_text: str) -> str:
    """Extract markdown from HTML using BeautifulSoup."""
    soup = BeautifulSoup(html_text, 'html.parser')

    # Remove script and style elements
    for script in soup(['script', 'style']):
        script.decompose()

    # Convert to markdown-like plain text with heading markers
    out = []
    for elem in soup.descendants:
        if isinstance(elem, str):
            text = elem.strip()
            if text:
                out.append(text)
        elif hasattr(elem, 'name'):
            if elem.name in ['h1', 'h2', 'h3', 'h4', 'h5', 'h6']:
                level = int(elem.name[1])
                text = elem.get_text().strip()
                if text:
                    out.append('\n' + '#' * level + ' ' + text + '\n')
            elif elem.name == 'hr':
                out.append('\n---\n')
            elif elem.name in ['p', 'div', 'blockquote']:
                pass  # handle via text nodes
            elif elem.name == 'pre':
                out.append('\n```\n' + elem.get_text() + '```\n')

    return '\n'.join(out)


# ---------------------------------------------------------------- scoring

def locate_gold(chunk_text: str, corpus: str, gold_span: tuple) -> bool:
    """Check if chunk overlaps gold span by at least THRESHOLD."""
    start, end = gold_span
    span_len = end - start

    # Find this chunk's position in the full corpus
    try:
        chunk_pos = corpus.find(chunk_text)
        if chunk_pos < 0:
            return False
    except:
        return False

    chunk_end = chunk_pos + len(chunk_text)

    # Overlap calculation: what fraction of gold span is covered?
    overlap_start = max(chunk_pos, start)
    overlap_end = min(chunk_end, end)
    overlap_len = max(0, overlap_end - overlap_start)

    return overlap_len >= THRESHOLD * span_len


# ---------------------------------------------------------------- main

def main():
    lines = []

    def w(s=""):
        print(s)
        lines.append(s)

    w("Appendix C: Document Extraction and Chunker Fragility")
    w("=" * 74)
    w(f"started     : {datetime.now(timezone.utc).isoformat(timespec='seconds')}")
    w(f"gold from   : {GOLD_SRC}")
    w(f"questions   : {', '.join(f'Q{q}' for q in QUESTIONS)}  (Q7 excluded)")
    w(f"rule        : chunk overlaps gold span by >= {THRESHOLD:.0%}")
    w("")

    # Load gold set
    gold = {}
    for line in open(GOLD_SRC):
        r = json.loads(line)
        qn = r.get("question_number")
        if qn in QUESTIONS and qn not in gold:
            gold[qn] = r["gold"]["span"]

    w(f"loaded gold for {len(gold)} questions")
    w("")

    # Three arms
    arms = [
        ("original", f"{CORPUS_DIR}/mops.md", None),
        ("html-roundtrip", f"{CORPUS_DIR}/mops.md", "html"),
        ("table-injury", f"{CORPUS_DIR}/mops-table.md", None),
        ("visualheader-injury", f"{CORPUS_DIR}/mops-visualheader.md", None),
    ]

    records = []

    for arm_name, corpus_path, extraction in arms:
        w("-" * 74)
        w(f"arm: {arm_name}")
        w("-" * 74)

        # Load corpus
        corpus_text = open(corpus_path).read()

        # Extract if needed
        if extraction == "html":
            w(f"  rendering to HTML with pandoc...")
            html = markdown_to_html(corpus_text)
            if html is None:
                w(f"  SKIPPED: pandoc not available")
                continue
            w(f"  extracting from HTML with BeautifulSoup...")
            corpus_text = html_to_markdown(html)

        # Chunk
        chunks = chunk_fixed(corpus_text)
        w(f"  chunked: {len(chunks)} chunks")

        # Score each question
        arm_correct = 0
        for qn in QUESTIONS:
            if qn not in gold:
                continue

            gold_span = gold[qn]
            hit = any(locate_gold(c["text"], corpus_text, gold_span) for c in chunks)

            if hit:
                arm_correct += 1

            rec = {
                "arm": arm_name,
                "question_id": f"Q{qn}",
                "hit": hit,
            }
            records.append(rec)

            w(f"    Q{qn}  {'hit' if hit else 'miss'}")

        w(f"  accuracy: {arm_correct}/{len(QUESTIONS)}")
        w("")

    # Summary
    w("-" * 74)
    w("summary")
    w("-" * 74)

    by_arm = {}
    for r in records:
        arm = r["arm"]
        if arm not in by_arm:
            by_arm[arm] = {"hit": 0, "total": 0}
        by_arm[arm]["total"] += 1
        if r["hit"]:
            by_arm[arm]["hit"] += 1

    for arm in [a[0] for a in arms]:
        if arm in by_arm:
            h = by_arm[arm]["hit"]
            t = by_arm[arm]["total"]
            w(f"  {arm:<25} {h}/{t}")

    w("")
    w(f"finished    : {datetime.now(timezone.utc).isoformat(timespec='seconds')}")

    # Write outputs
    out_dir = Path("runs")
    out_dir.mkdir(exist_ok=True)

    today = datetime.now().strftime("%Y-%m-%d")
    txt_path = out_dir / f"appendix-c-extraction-{today}.txt"
    jsonl_path = out_dir / f"appendix-c-extraction-{today}.jsonl"

    with open(txt_path, 'w') as f:
        f.write('\n'.join(lines) + '\n')

    with open(jsonl_path, 'w') as f:
        for r in records:
            f.write(json.dumps(r) + '\n')

    print(f"\nwrote {txt_path}")
    print(f"wrote {jsonl_path}")


if __name__ == "__main__":
    main()
