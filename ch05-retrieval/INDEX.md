# Chapter 5 — RAG: When to Retrieve, and How to Tell It Failed

`run-2026-08-29.*` is the chapter's run. The embedding model is pinned to revision `5f1b8cd` of `qdrant/all-MiniLM-L6-v2-onnx` because the model repository's later commits changed tokenizer truncation (`embedder-revisions-2026-10-14.txt`). The `-pinned` and `-pinned-cold` files of 2026-10-14 re-embed the corpus at that revision and reproduce the 08-29 run (`reembed-compare-2026-10-14-pinned*.txt`); the `-rev-d139546` files are the same harness at the later commit, for comparison. `corpus/` is the corpus, the questions and the gold set that every retrieval chapter uses.

## Files

| File | Size | sha256 (first 12) | Working name |
|---|---|---|---|
| `run-2026-08-29.txt` | 55 KB | `1cf6634d8023` | `runs/ch4-retrieval-2026-08-29.txt` |
| `run-2026-08-29.jsonl` | 167 KB | `ad07fbccb6ae` | `runs/ch4-retrieval-2026-08-29.jsonl` |
| `install-timing-2026-08-29.txt` | 197 B | `0e46a5e734ca` | `runs/install-timing.txt` |
| `ch4_retrieval.py` | 22 KB | `1d18acd98123` | `scripts/ch4_retrieval.py` |
| `gold-containment-2026-09-07.txt` | 4 KB | `47d40950c9a8` | `runs/ch4-gold-containment-2026-09-07.txt` |
| `gold-containment-2026-09-07.jsonl` | 2 KB | `19134fcc51a7` | `runs/ch4-gold-containment-2026-09-07.jsonl` |
| `ch4_gold_containment.py` | 8 KB | `fdbe5b767702` | `scripts/ch4_gold_containment.py` |
| `containment-rescore-2026-10-10.txt` | 3 KB | `147f60b09fde` | `runs/ch4-containment-rescore-2026-10-10.txt` |
| `ch4_rescore_containment.py` | 5 KB | `e4af3e4b0922` | `scripts/ch4_rescore_containment.py` |
| `embedder-revisions-2026-10-14.txt` | 3 KB | `446d387e5aba` | `runs/embedder-revisions-2026-10-14.txt` |
| `embedder_revisions.py` | 2 KB | `6e4f9c59ed3e` | `scripts/embedder_revisions.py` |
| `run-2026-10-14-pinned.txt` | 55 KB | `d1901648ba70` | `runs/ch4-retrieval-2026-10-14.txt` |
| `run-2026-10-14-pinned.jsonl` | 167 KB | `bbb53550d633` | `runs/ch4-retrieval-2026-10-14.jsonl` |
| `run-2026-10-14-pinned-cold.txt` | 55 KB | `bf9df7ae7d6a` | `runs/ch4-retrieval-2026-10-14-pinned-cold.txt` |
| `run-2026-10-14-pinned-cold.jsonl` | 167 KB | `dea27562faab` | `runs/ch4-retrieval-2026-10-14-pinned-cold.jsonl` |
| `run-2026-10-14-rev-d139546.txt` | 55 KB | `159bd29a84a2` | `runs/ch4-retrieval-2026-10-14-rev-d139546.txt` |
| `run-2026-10-14-rev-d139546.jsonl` | 169 KB | `281f56287e15` | `runs/ch4-retrieval-2026-10-14-rev-d139546.jsonl` |
| `reembed-compare-2026-10-14-pinned.txt` | 4 KB | `75905bede5ed` | `runs/ch5-reembed-compare-2026-10-14.txt` |
| `reembed-compare-2026-10-14-pinned-cold.txt` | 4 KB | `499d65730d12` | `runs/ch5-reembed-compare-pinned-cold-2026-10-14.txt` |
| `reembed-compare-2026-10-14-rev-d139546.txt` | 8 KB | `057143a9a75b` | `runs/ch5-reembed-compare-rev-d139546-2026-10-14.txt` |
| `ch5_reembed_compare.py` | 4 KB | `13246c27ed63` | `scripts/ch5_reembed_compare.py` |
| `containment-2026-10-14-pinned.txt` | 3 KB | `31996dda8f0d` | `runs/ch5-containment-2026-10-14.txt` |
| `containment-2026-10-14-rev-d139546.txt` | 3 KB | `5ecb025d712d` | `runs/ch5-containment-rev-d139546-2026-10-14.txt` |
| `corpus/README.md` | 2 KB | `f99f0223752c` | `corpus/README.md` |
| `corpus/gold-set.md` | 8 KB | `0675aeb20ee0` | `corpus/gold-set.md` |
| `corpus/mops-table.md` | 9 KB | `a8128953a5a0` | `corpus/mops-table.md` |
| `corpus/mops-visualheader.md` | 9 KB | `0b84f34d9c56` | `corpus/mops-visualheader.md` |
| `corpus/mops.md` | 9 KB | `a639d380a781` | `corpus/mops.md` |
| `corpus/questions.md` | 678 B | `d80c67495c52` | `corpus/questions.md` |

The working name is the name the book uses when it cites a file. `../PATHS.md` lists every working name in one place, and `../setup_workspace.py` lays the files out under those names so the book's commands run as printed.

---

Run records are copied verbatim and are never edited. A record is what ran; correcting one would put it out of step with the script that produced it. Corrections are in `../ERRATA.md`.
