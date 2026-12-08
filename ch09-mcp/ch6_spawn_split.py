"""Interleaved re-run: cases round-robin so warm-up bias hits all equally.
Discards a warm-up round before timing."""
import os, statistics, subprocess, sys, time

# Resolved from this file's own location so a clone runs. Override either with
# an env var: BOOK_PY to point at a different interpreter, BOOK_SCRIPTS to
# point at the directory holding ch6_server.py.
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

PY = os.environ.get("BOOK_PY", os.path.join(ROOT, ".venv-ch6", "bin", "python"))
SCRIPTS = os.environ.get("BOOK_SCRIPTS", HERE)
N = 12

if not os.path.exists(PY):
    sys.exit(f"interpreter not found: {PY}\n"
             "Create .venv-ch6 with the mcp package installed, or set BOOK_PY "
             "to an interpreter that has it.")

CASES = [
    ("bare_interpreter",        ["-c", "pass"],                              None),
    ("plus_mcp_server_imports", ["-c", "import json, mcp.server.mcpserver"], None),
    ("plus_ch6_server_import",  ["-c", "import ch6_server"],                 SCRIPTS),
]

# warm-up round, untimed
for _, args, cwd in CASES:
    subprocess.run([PY, *args], cwd=cwd, capture_output=True)

res = {n: [] for n, _, _ in CASES}
for _ in range(N):
    for name, args, cwd in CASES:
        t = time.perf_counter()
        subprocess.run([PY, *args], cwd=cwd, capture_output=True)
        res[name].append(time.perf_counter() - t)

for name, _, _ in CASES:
    ts = res[name]
    print(f"{name:26s} n={N} "
          f"mean_ms={statistics.mean(ts)*1000:8.2f} "
          f"median_ms={statistics.median(ts)*1000:8.2f} "
          f"min_ms={min(ts)*1000:8.2f} max_ms={max(ts)*1000:8.2f}")
