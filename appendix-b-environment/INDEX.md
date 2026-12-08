# Appendix B — Environment Setup

`clean-install-2026-10-14.txt` is the transcript of the clean install the appendix describes, including the steps that failed. `model-size-2026-12-08.txt` is the embedding model's cache measured with `du`: 91,103,778 bytes, the 91.1 MB the appendix prints.

## Files

| File | Size | sha256 (first 12) | Working name |
|---|---|---|---|
| `clean-install-2026-10-14.txt` | 3 KB | `47c23fa411c4` | `runs/appendix-b-clean-install-2026-10-14.txt` |
| `model-size-2026-12-08.txt` | 2 KB | `9fba5a4b0b82` | `runs/appendix-b-model-size-2026-12-08.txt` |
| `appendix_b_versions.py` | 241 B | `d687af65ce7e` | `scripts/appendix_b_versions.py` |
| `appendix_b_pgsmoke.py` | 1 KB | `de2724961f74` | `scripts/appendix_b_pgsmoke.py` |

The working name is the name the book uses when it cites a file. `../PATHS.md` lists every working name in one place, and `../setup_workspace.py` lays the files out under those names so the book's commands run as printed.

---

Run records are copied verbatim and are never edited. A record is what ran; correcting one would put it out of step with the script that produced it. Corrections are in `../ERRATA.md`.
