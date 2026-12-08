# Chapter 14 — Streaming, Async, and Jobs: Handling the Wait

The `async-2026-10-28` run is the concurrency arm cut from the 2026-09-06 run and measured later, on a different machine, with the same agent, tools and prompts. The `sdk-probe-*-2026-10-10` files repeat the SDK probe on Linux. Files named `ch10*` are this chapter's: they keep the number they were written under.

## Files

| File | Size | sha256 (first 12) | Working name |
|---|---|---|---|
| `run-2026-09-06.txt` | 105 B | `ae926e0dd233` | `runs/ch10-2026-09-06.txt` |
| `run-2026-09-06.jsonl` | 22 KB | `907abe10c8aa` | `runs/ch10-2026-09-06.jsonl` |
| `cancel-2026-09-06.txt` | 51 B | `cdfd4d11909c` | `runs/ch10-cancel-2026-09-06.txt` |
| `cancel-2026-09-06.jsonl` | 2 KB | `d12e72a571ab` | `runs/ch10-cancel-2026-09-06.jsonl` |
| `events-2026-09-06.jsonl` | 11 KB | `ac0e3b201260` | `runs/ch10-events-2026-09-06.jsonl` |
| `sdk-probe-2026-09-06.txt` | 21 KB | `78c420057a5d` | `runs/ch10-sdk-probe-2026-09-06.txt` |
| `sdk-probe-verify-2026-09-06.txt` | 1 KB | `bf370cc85ea0` | `runs/ch10-sdk-probe-verify-2026-09-06.txt` |
| `ch10_run.py` | 19 KB | `84aefcd86120` | `scripts/ch10_run.py` |
| `ch10_sdk_probe.py` | 12 KB | `840746d576b7` | `scripts/ch10_sdk_probe.py` |
| `ch10_sdk_probe_verify.py` | 2 KB | `84e4c5f0054c` | `scripts/ch10_sdk_probe_verify.py` |
| `sdk-probe-2026-10-10.txt` | 22 KB | `7ec030369649` | `runs/ch10-sdk-probe-2026-10-10.txt` |
| `sdk-probe-verify-2026-10-10.txt` | 1 KB | `4bf5ba63e525` | `runs/ch10-sdk-probe-verify-2026-10-10.txt` |
| `error-probe-2026-09-07.txt` | 3 KB | `cdf2b5438254` | `runs/ch10-error-probe-2026-09-07.txt` |
| `error-probe-2026-09-07.jsonl` | 2 KB | `1a6418584950` | `runs/ch10-error-probe-2026-09-07.jsonl` |
| `ch10_error_probe.py` | 7 KB | `1f5114f3f24d` | `scripts/ch10_error_probe.py` |
| `async-2026-10-28.txt` | 927 B | `f15f770ab5e0` | `runs/ch14-async-2026-10-28.txt` |
| `async-2026-10-28.jsonl` | 13 KB | `a5df126f4e25` | `runs/ch14-async-2026-10-28.jsonl` |
| `ch14_async_run.py` | 12 KB | `472927ee89b1` | `scripts/ch14_async_run.py` |
| `retry-count-2026-12-08.txt` | 1 KB | `27793cd1d942` | `runs/ch14-retry-count-2026-12-08.txt` |
| `retry-count-2026-12-08.jsonl` | 917 B | `5a358d169c37` | `runs/ch14-retry-count-2026-12-08.jsonl` |
| `ch14_retry_count_probe.py` | 7 KB | `b1cc4203ce49` | `scripts/ch14_retry_count_probe.py` |

The working name is the name the book uses when it cites a file. `../PATHS.md` lists every working name in one place, and `../setup_workspace.py` lays the files out under those names so the book's commands run as printed.

---

Run records are copied verbatim and are never edited. A record is what ran; correcting one would put it out of step with the script that produced it. Corrections are in `../ERRATA.md`.
