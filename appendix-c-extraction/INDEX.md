# Appendix C — Document Extraction: Getting Your Documents Into Shape

The 2026-10-14 files are the appendix's checks, retrieval and injury runs. `extraction-2026-09-15.*` is an earlier run whose results were withdrawn: `audit-2026-10-14.txt` shows its scorer retrieved nothing and still scored 7/7 on the corpus reversed character by character. It is kept because the audit is about it, and its numbers are not cited. The injured corpus copies are in `../ch05-retrieval/corpus/`.

## Files

| File | Size | sha256 (first 12) | Working name |
|---|---|---|---|
| `checks-2026-10-14.txt` | 5 KB | `9f5a4e28bdf5` | `runs/appendix-c-checks-2026-10-14.txt` |
| `appendix_c_checks.py` | 6 KB | `2449401eb505` | `scripts/appendix_c_checks.py` |
| `retrieval-2026-10-14.txt` | 9 KB | `0133334e2ddc` | `runs/appendix-c-retrieval-2026-10-14.txt` |
| `retrieval-2026-10-14.jsonl` | 99 KB | `c272cfd983ea` | `runs/appendix-c-retrieval-2026-10-14.jsonl` |
| `appendix_c_retrieval.py` | 12 KB | `ab2918e93d14` | `scripts/appendix_c_retrieval.py` |
| `injury-questions-2026-10-14.txt` | 10 KB | `e8e7a35f4599` | `runs/appendix-c-injury-questions-2026-10-14.txt` |
| `injury-questions-2026-10-14.jsonl` | 45 KB | `bc0942219762` | `runs/appendix-c-injury-questions-2026-10-14.jsonl` |
| `appendix_c_injury_questions.py` | 7 KB | `8582b2a146fb` | `scripts/appendix_c_injury_questions.py` |
| `appendix_c_extract.py` | 2 KB | `fb6e40285be9` | `scripts/appendix_c_extract.py` |
| `audit-2026-10-14.txt` | 504 B | `a83bede32fcd` | `runs/appendix-c-audit-2026-10-14.txt` |
| `appendix_c_audit.py` | 3 KB | `488f2f1507b9` | `scripts/appendix_c_audit.py` |
| `extraction-2026-09-15.txt` | 2 KB | `404b17d85414` | `runs/appendix-c-extraction-2026-09-15.txt` |
| `extraction-2026-09-15.jsonl` | 1 KB | `98fbe9870bee` | `runs/appendix-c-extraction-2026-09-15.jsonl` |
| `appendix_c_extract_run.py` | 8 KB | `56e828ef41f8` | `scripts/appendix_c_extract_run.py` |

The working name is the name the book uses when it cites a file. `../PATHS.md` lists every working name in one place, and `../setup_workspace.py` lays the files out under those names so the book's commands run as printed.

---

Run records are copied verbatim and are never edited. A record is what ran; correcting one would put it out of step with the script that produced it. Corrections are in `../ERRATA.md`.
