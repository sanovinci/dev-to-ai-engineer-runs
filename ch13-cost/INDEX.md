# Chapter 13 — Cost: What It Spends, and How to Spend Less

The 2026-09-14 run is the chapter's four-arm table. 2026-09-15 and the three `haiku-uncached-rep*` runs of 2026-10-14 repeat the Haiku uncached arm. `router-replay` makes no API calls: it replays routing rules against the uncached records above, and `router-classifier` is the one router row that made calls (21, on Haiku). `count-api-calls` is the source of the chapter's opening number, the calls made before Chapter 13; the `after-new-runs` copy was taken once the 2026-10-28 runs existed and gives the same subtotal.

## Files

| File | Size | sha256 (first 12) | Working name |
|---|---|---|---|
| `run-2026-09-14.txt` | 6 KB | `734c5b239829` | `runs/ch13-cost-caching-2026-09-14.txt` |
| `run-2026-09-14.jsonl` | 49 KB | `89f5b0127a5e` | `runs/ch13-cost-caching-2026-09-14.jsonl` |
| `run-2026-09-15.txt` | 2 KB | `084f212529d5` | `runs/ch13-cost-caching-2026-09-15.txt` |
| `run-2026-09-15.jsonl` | 12 KB | `33b04b277e6b` | `runs/ch13-cost-caching-2026-09-15.jsonl` |
| `haiku-uncached-rep1-2026-10-14.txt` | 2 KB | `b958f74ba9df` | `runs/ch13-cost-caching-2026-10-14-arm1-rep1.txt` |
| `haiku-uncached-rep1-2026-10-14.jsonl` | 12 KB | `df42200b5659` | `runs/ch13-cost-caching-2026-10-14-arm1-rep1.jsonl` |
| `haiku-uncached-rep2-2026-10-14.txt` | 2 KB | `d5e07a8ee9a6` | `runs/ch13-cost-caching-2026-10-14-arm1-rep2.txt` |
| `haiku-uncached-rep2-2026-10-14.jsonl` | 12 KB | `58ab55206112` | `runs/ch13-cost-caching-2026-10-14-arm1-rep2.jsonl` |
| `haiku-uncached-rep3-2026-10-14.txt` | 2 KB | `9299cf09ed19` | `runs/ch13-cost-caching-2026-10-14-arm1-rep3.txt` |
| `haiku-uncached-rep3-2026-10-14.jsonl` | 12 KB | `de984537b236` | `runs/ch13-cost-caching-2026-10-14-arm1-rep3.jsonl` |
| `ch13_cost_caching.py` | 17 KB | `44872ebfe616` | `scripts/ch13_cost_caching.py` |
| `router-replay-2026-10-28.txt` | 2 KB | `85320e3dbe14` | `runs/ch13-router-replay-2026-10-28.txt` |
| `ch13_router_replay.py` | 5 KB | `27e13a67de23` | `scripts/ch13_router_replay.py` |
| `count-api-calls-2026-10-28.txt` | 5 KB | `a2d1aee2aa6a` | `runs/count-api-calls-2026-10-28.txt` |
| `count-api-calls-2026-10-28-after-new-runs.txt` | 5 KB | `61e88af491a5` | `runs/count-api-calls-2026-10-28-after-new-runs.txt` |
| `router-classifier-2026-10-28.txt` | 790 B | `bb364b2b6c1b` | `runs/ch13-router-classifier-2026-10-28.txt` |
| `router-classifier-2026-10-28.jsonl` | 7 KB | `24b5f50f6e78` | `runs/ch13-router-classifier-2026-10-28.jsonl` |
| `ch13_router_classifier.py` | 6 KB | `4a852e8bfb4c` | `scripts/ch13_router_classifier.py` |
| `count_api_calls.py` | 9 KB | `29ad4f8db121` | `scripts/count_api_calls.py` |
| `cost-recount-2026-12-06.txt` | 2 KB | `cb6c525ce511` | `runs/cost-recount-2026-12-06.txt` |
| `cost_recount.py` | 3 KB | `47e6e974546f` | `scripts/cost_recount.py` |

The working name is the name the book uses when it cites a file. `../PATHS.md` lists every working name in one place, and `../setup_workspace.py` lays the files out under those names so the book's commands run as printed.

---

Run records are copied verbatim and are never edited. A record is what ran; correcting one would put it out of step with the script that produced it. Corrections are in `../ERRATA.md`.
