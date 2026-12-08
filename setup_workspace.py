#!/usr/bin/env python3
"""Lay the files out under the names the book uses, in workspace/.

The book cites scripts and runs by their working names, such as
scripts/ch4_retrieval.py and runs/ch4-retrieval-2026-08-29.jsonl, and the
scripts read and write paths relative to the directory they are run from:
corpus/, runs/ and scripts/. This repository is organised by chapter instead.
This script copies every file listed in PATHS.md to its working name, so the
commands in the book run as printed:

    python setup_workspace.py
    cd workspace
    python scripts/ch4_retrieval.py

New output lands in workspace/runs/ next to the original records. Nothing in
the chapter directories is changed. Standard library only.
"""
import os
import re
import shutil
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
ROW = re.compile(r"^\| `([^`]+)` \| `([^`]+)` \|")


def main(argv):
    dest = os.path.abspath(argv[1]) if len(argv) > 1 else os.path.join(ROOT, "workspace")
    if os.path.exists(dest):
        sys.exit(f"{dest} already exists; remove it or pass another directory")
    copied = 0
    with open(os.path.join(ROOT, "PATHS.md"), encoding="utf-8") as f:
        for line in f:
            m = ROW.match(line)
            if not m:
                continue
            working, here = m.groups()
            target = os.path.join(dest, working)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            shutil.copyfile(os.path.join(ROOT, here), target)
            copied += 1
    print(f"copied {copied} files into {dest}")


if __name__ == "__main__":
    main(sys.argv)
