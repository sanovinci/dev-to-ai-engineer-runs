# Chapter 3 — Structured Output: Getting Data Back, Not Text

The deliberate truncation result (`max_tokens=3`, raising `ValidationError`) is in the `.txt` console captures only: the call raised before the harness reached its save step, so the JSONL has no row for it. Chapter 3 says so; it is a defect in the instrument, not in the finding. The 2026-10-14 run repeats 2026-09-14 on Python 3.12, the book's pinned version, with identical results; 2026-09-14 ran on Python 3.14.

## Files

| File | Size | sha256 (first 12) | Working name |
|---|---|---|---|
| `run-2026-09-14.txt` | 3 KB | `4dc5e5e224ec` | `runs/ch3-router-typed-2026-09-14.txt` |
| `run-2026-09-14.jsonl` | 3 KB | `7dba4d85835e` | `runs/ch3-router-typed-2026-09-14.jsonl` |
| `run-2026-10-14.txt` | 3 KB | `64f884caf896` | `runs/ch3-router-typed-2026-10-14.txt` |
| `run-2026-10-14.jsonl` | 3 KB | `7dba4d85835e` | `runs/ch3-router-typed-2026-10-14.jsonl` |
| `ch3_route_typed.py` | 6 KB | `e0fbf50b7f88` | `scripts/ch3_route_typed.py` |

The working name is the name the book uses when it cites a file. `../PATHS.md` lists every working name in one place, and `../setup_workspace.py` lays the files out under those names so the book's commands run as printed.

---

Run records are copied verbatim and are never edited. A record is what ran; correcting one would put it out of step with the script that produced it. Corrections are in `../ERRATA.md`.
