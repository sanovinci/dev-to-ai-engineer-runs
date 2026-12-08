# Chapter 1 — Why AI Development Feels Different

`run-2026-09-07.*` is the chapter's run, on `claude-opus-4-6`, and the chapter's numbers come from it. **On a newer model both arms of `ch1_sampling.py` can break.** On `claude-opus-5`, checked 2026-11-08 with anthropic 1.2.0, the API refused `temperature` sent through `extra_body` (400, "`temperature` is deprecated for this model.", `opus-5-temperature-probe-2026-11-08.txt`), and thinking is on by default, so all 20 calls at `max_tokens=100` stopped on `max_tokens` with no answer (`opus-5-sampling-2026-11-08.*`; `opus-5-thinking-probe-2026-11-08.txt` shows the single empty thinking block one such call returned). To run the exercise on such a model, skip the temperature arm and raise `max_tokens`: at 1,000 the same 20 calls returned 20 answers, all different (`opus-5-sampling-max-tokens-1000-2026-11-08.*`). These four runs were made with the course's copy of the harness, with the chapter's prompt; that harness is course material and is not here.

## Files

| File | Size | sha256 (first 12) | Working name |
|---|---|---|---|
| `run-2026-09-07.txt` | 4 KB | `b35d6f880e86` | `runs/ch1-sampling-2026-09-07.txt` |
| `run-2026-09-07.jsonl` | 26 KB | `f57b82420976` | `runs/ch1-sampling-2026-09-07.jsonl` |
| `env-2026-09-07.txt` | 2 KB | `8d13133be98c` | `runs/ch1-env-2026-09-07.txt` |
| `ch1_sampling.py` | 8 KB | `c7880a7a396a` | `scripts/ch1_sampling.py` |
| `opus-5-sampling-2026-11-08.txt` | 2 KB | `4fc86411e273` | `runs/ch1-course-sampling-2026-11-08.txt` |
| `opus-5-sampling-2026-11-08.jsonl` | 9 KB | `d85c685b5148` | `runs/ch1-course-sampling-2026-11-08.jsonl` |
| `opus-5-sampling-max-tokens-1000-2026-11-08.txt` | 9 KB | `ddf4e5017059` | `runs/ch1-course-sampling-2026-11-08-mt1000.txt` |
| `opus-5-sampling-max-tokens-1000-2026-11-08.jsonl` | 17 KB | `cf82d8a364a9` | `runs/ch1-course-sampling-2026-11-08-mt1000.jsonl` |
| `opus-5-temperature-probe-2026-11-08.txt` | 400 B | `903528fed08b` | `runs/ch1-course-temperature-probe-2026-11-08.txt` |
| `opus-5-thinking-probe-2026-11-08.txt` | 166 B | `570d9b1564d2` | `runs/ch1-course-thinking-probe-2026-11-08.txt` |

The working name is the name the book uses when it cites a file. `../PATHS.md` lists every working name in one place, and `../setup_workspace.py` lays the files out under those names so the book's commands run as printed.

---

Run records are copied verbatim and are never edited. A record is what ran; correcting one would put it out of step with the script that produced it. Corrections are in `../ERRATA.md`.
