# Chapter 4 — Your First Agent: A Loop, a Tool, and a Stop Condition

**No artifact of the book's run was kept**, only the script. Chapter 4's trace table (steps per prompt 2/2/3/2/4/1, and the edge cases drawn from it) was recorded on 2026-08-28 and the output was not saved. The nearest standing record is `ch10-evaluation/`: Chapter 10 built its harness from Chapter 4's printed code and reproduced the table 18/18 across three arms. `ch03_trace.py` is shipped for reading. It was later brought into line with Chapter 4's printed tool (parameter `query`, with the product-name fallback), so it is the chapter's code rather than the exact file of 2026-08-28. It keeps the number it was written under, which was 3. The four SDK behaviours the edge cases cite were repeated on 2026-11-21 with `ch4_shape_probe.py`, three repetitions each on the same model, and all four held: `shape-probe-2026-11-21.*`.

## Files

| File | Size | sha256 (first 12) | Working name |
|---|---|---|---|
| `ch03_trace.py` | 3 KB | `8a47fd44a0dc` | `scripts/ch03_trace.py` |
| `ch4_shape_probe.py` | 11 KB | `d56f6e17fa6f` | `scripts/ch4_shape_probe.py` |
| `shape-probe-2026-11-21.txt` | 2 KB | `64c794daefc6` | `runs/ch4-shape-probe-2026-11-21.txt` |
| `shape-probe-2026-11-21.jsonl` | 7 KB | `1236125ce2d2` | `runs/ch4-shape-probe-2026-11-21.jsonl` |
| `shape-probe-env-2026-11-21.txt` | 375 B | `498ec9ebd04f` | `runs/ch4-shape-probe-2026-11-21-env.txt` |

The working name is the name the book uses when it cites a file. `../PATHS.md` lists every working name in one place, and `../setup_workspace.py` lays the files out under those names so the book's commands run as printed.

---

Run records are copied verbatim and are never edited. A record is what ran; correcting one would put it out of step with the script that produced it. Corrections are in `../ERRATA.md`.
