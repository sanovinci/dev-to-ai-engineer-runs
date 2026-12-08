"""HTML to the corpus shape: ATX headings, paragraphs, list items, tables.

This is the extractor Appendix C prints, verbatim. It replaces the version
printed in Draft 1, which collected headings and rules but never collected
paragraph text, so it returned 1,149 of mops.md's 8,804 bytes and none of the
answers (runs/appendix-c-checks-2026-10-14.txt records that).

Usage: python scripts/appendix_c_extract.py document.html > document.md
"""
import sys

from bs4 import BeautifulSoup

BLOCKS = {"p", "li", "pre", "blockquote", "table",
          "h1", "h2", "h3", "h4", "h5", "h6", "hr"}


def html_to_corpus(html_text: str) -> str:
    soup = BeautifulSoup(html_text, "html.parser")
    for elem in soup(["script", "style", "nav", "header", "footer"]):
        elem.decompose()

    def flat(tag):
        # HTML wraps long lines, headings included. Collapse to one line.
        return " ".join(tag.get_text(" ").split())

    out = []
    for tag in soup.find_all(BLOCKS):
        if tag.find_parent(BLOCKS - {"hr"}):
            continue                      # nested: its parent emits it
        name = tag.name
        if name[0] == "h" and name[1:].isdigit():
            out.append("#" * int(name[1]) + " " + flat(tag))
        elif name == "hr":
            out.append("---")
        elif name == "pre":
            out.append("~~~\n" + tag.get_text().rstrip("\n") + "\n~~~")
        elif name == "table":
            rows = [[flat(c) for c in r.find_all(["th", "td"])]
                    for r in tag.find_all("tr")]
            lines = ["| " + " | ".join(r) + " |" for r in rows]
            if rows:
                lines.insert(1, "|" + "---|" * len(rows[0]))
            out.append("\n".join(lines))
        elif name == "li":
            out.append("- " + flat(tag))
        else:
            out.append(flat(tag))
    return "\n\n".join(t for t in out if t.strip())


if __name__ == "__main__":
    print(html_to_corpus(open(sys.argv[1], encoding="utf-8").read()))
