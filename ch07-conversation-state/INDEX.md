# Chapter 7 — Conversation State: What to Keep and What to Drop

`ch7_state_transcript.py` is the synthetic twelve-turn conversation every arm replays, and the module the chapter's exercise imports. The sha256 recorded in `env-2026-09-14.txt` is that of the file the run used; the file here differs only in its docstring and line wrapping. `../ERRATA.md` gives all three hashes.

## Files

| File | Size | sha256 (first 12) | Working name |
|---|---|---|---|
| `run-2026-09-14.txt` | 8 KB | `43666b83a458` | `runs/ch7-state-2026-09-14.txt` |
| `run-2026-09-14.jsonl` | 2.1 MB | `c86c58b53b87` | `runs/ch7-state-2026-09-14.jsonl` |
| `summary-2026-09-14.md` | 13 KB | `76d4e6fd7373` | `runs/ch7-state-summary-2026-09-14.md` |
| `env-2026-09-14.txt` | 952 B | `79b7da47f730` | `runs/ch7-state-env-2026-09-14.txt` |
| `ch7_state_run.py` | 14 KB | `87426f4ba636` | `scripts/ch7_state_run.py` |
| `ch7_state_summary.py` | 5 KB | `6c54ce98eee3` | `scripts/ch7_state_summary.py` |
| `ch7_state_transcript.py` | 11 KB | `d398e85af728` | `scripts/ch7_state_transcript.py` |

The working name is the name the book uses when it cites a file. `../PATHS.md` lists every working name in one place, and `../setup_workspace.py` lays the files out under those names so the book's commands run as printed.

---

Run records are copied verbatim and are never edited. A record is what ran; correcting one would put it out of step with the script that produced it. Corrections are in `../ERRATA.md`.
