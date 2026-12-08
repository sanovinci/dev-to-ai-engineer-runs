"""
Ch 1 run: sampling variance, two conditions.

Closes the ch01-sampling ABSENT note. The 10/20 and 3/20 figures in Ch 1's
tradeoff section and in BOOK.md's Measured findings table were measured on
2026-08-27, before this repo existed, and no file stands behind them. This
harness reproduces the two conditions the chapter describes so a file does.

The conditions come from Ch 1's exercise code, verbatim:
  arm A  default sampling, nothing passed
  arm B  extra_body={"temperature": 0}
20 calls each, one prompt, max_tokens=100, unique counted on md5[:8] of the
stripped text. Same as the chapter prints, because the chapter's rule is that
the code printed is the code that ran.

Writes one JSONL record per messages.create, carrying usage.input_tokens and
usage.output_tokens. Every harness in this book logs those.

Usage:
    export ANTHROPIC_API_KEY=...
    python ch1_sampling.py --model <model-id> --out runs/ch1-sampling-<date>.jsonl

Requires: anthropic. No corpus, no embeddings.
"""

import argparse
import hashlib
import json
import os
import platform
import subprocess
import sys
import time
from collections import Counter
from datetime import datetime, timezone

from anthropic import Anthropic

# ---------------------------------------------------------------- config

N = 20                 # calls per condition, as the chapter states
MAX_TOKENS = 100       # as the chapter's exercise sets it

PROMPT = ("A customer says their invoice is wrong but doesn't say how. "
          "Write one sentence explaining what you would check first.")

# label -> extra_body, or None for the default path
CONDITIONS = [
    ("default sampling", None),
    ("temperature 0", {"temperature": 0}),
]

client = Anthropic()

# ---------------------------------------------------------------- run


def h(text):
    return hashlib.md5(text.encode()).hexdigest()[:8]


def run_condition(label, extra_body, model, jsonl):
    """20 calls, same prompt. Returns the list of stripped texts."""
    texts = []
    for i in range(N):
        t0 = time.time()
        kwargs = dict(
            model=model,
            max_tokens=MAX_TOKENS,
            messages=[{"role": "user", "content": PROMPT}],
        )
        if extra_body:
            kwargs["extra_body"] = extra_body
        r = client.messages.create(**kwargs)
        elapsed = time.time() - t0
        text = r.content[0].text.strip()
        texts.append(text)
        jsonl.write(json.dumps({
            "ts": datetime.now(timezone.utc).isoformat(),
            "condition": label,
            "extra_body": extra_body,
            "call": i,
            "model": model,
            "model_returned": r.model,
            "max_tokens": MAX_TOKENS,
            "prompt": PROMPT,
            "text": text,
            "hash": h(text),
            "chars": len(text),
            "stop_reason": r.stop_reason,
            "usage_input_tokens": r.usage.input_tokens,
            "usage_output_tokens": r.usage.output_tokens,
            "elapsed_s": round(elapsed, 3),
        }) + "\n")
        jsonl.flush()
    return texts


# ---------------------------------------------------------------- env


def pkg_version(name):
    try:
        from importlib.metadata import version
        return version(name)
    except Exception:
        return "not installed"


def git(*args):
    try:
        return subprocess.check_output(["git"] + list(args),
                                       stderr=subprocess.DEVNULL).decode().strip()
    except Exception:
        return "unknown"


def write_env(path, model, artifacts):
    dirty = "yes" if git("status", "--porcelain") else "no"
    with open(path, "w") as f:
        w = f.write
        w("Ch 1 run environment\n")
        w("=" * 74 + "\n\n")
        w(f"recorded (local)   : {datetime.now().isoformat(timespec='seconds')}\n")
        w(f"recorded (utc)     : {datetime.now(timezone.utc).isoformat(timespec='seconds')}\n")
        w(f"git commit         : {git('rev-parse', 'HEAD')}\n")
        w(f"git branch         : {git('rev-parse', '--abbrev-ref', 'HEAD')}\n")
        w(f"git dirty          : {dirty}\n")
        w("\n--- model ---\n")
        w(f"model id           : {model}\n")
        w("  chosen for continuity: the 10/20 and 3/20 figures this run is\n"
          "  compared against were measured on this id on 2026-08-27, and every\n"
          "  Measured findings row in BOOK.md carries it. BOOK.md Scope names the\n"
          "  tier ('Opus'), not a literal string, per the model string policy set\n"
          "  in Ch 1.\n")
        w(f"max_tokens         : {MAX_TOKENS} (set in ch1_sampling.py)\n")
        w(f"calls per condition: {N}\n")
        w("sampling           : arm A, SDK defaults, nothing passed\n")
        w("                     arm B, extra_body={\"temperature\": 0}\n")
        w("prompt caching     : none requested\n")
        w("\n--- prompt ---\n")
        w(f"{PROMPT}\n")
        w("  one prompt, both arms, byte-identical. The only axis varied between\n"
          "  the two arms is the sampling parameter.\n")
        w("\n--- run artifacts ---\n")
        for a in artifacts:
            state = "present" if os.path.exists(a) else "PENDING"
            w(f"{a:<38} {state}\n")
        w("\n--- corpus ---\n")
        w("none. Ch 1 makes no retrieval claim.\n")
        w("\n--- embedding ---\n")
        w("none. Ch 1 makes no embedding claim.\n")
        w("\n--- versions ---\n")
        for name in ["anthropic", "pydantic", "httpx"]:
            w(f"{name:<19}: {pkg_version(name)}\n")
        w(f"{'python':<19}: {platform.python_version()}\n")
        w(f"{'platform':<19}: {platform.platform()}\n")
        w(f"{'machine':<19}: {platform.machine()}\n")
        w(f"{'venv':<19}: {os.path.basename(sys.prefix)}\n")


# ---------------------------------------------------------------- main


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--out", required=True, help="path to the .jsonl artifact")
    ap.add_argument("--txt", required=True, help="path to the .txt artifact")
    ap.add_argument("--env", required=True, help="path to the env artifact")
    args = ap.parse_args()

    lines = []

    def out(s=""):
        print(s)
        lines.append(s)

    out("Ch 1 sampling run")
    out("=" * 74)
    out(f"model      : {args.model}")
    out(f"n          : {N} calls per condition")
    out(f"max_tokens : {MAX_TOKENS}")
    out(f"started    : {datetime.now(timezone.utc).isoformat(timespec='seconds')}")
    out()
    out(f"prompt: {PROMPT}")
    out()

    results = {}
    with open(args.out, "w") as jsonl:
        for label, extra_body in CONDITIONS:
            texts = run_condition(label, extra_body, args.model, jsonl)
            results[label] = texts
            hashes = [h(t) for t in texts]
            top = Counter(hashes).most_common(1)[0][1]
            out(f"{label}: {len(set(hashes))} unique / {N}, most common seen {top}x")

    out()
    out("-" * 74)
    out("per-condition detail")
    out("-" * 74)
    for label, _ in CONDITIONS:
        texts = results[label]
        hashes = [h(t) for t in texts]
        counts = Counter(hashes)
        out()
        out(f"[{label}]  {len(set(hashes))} unique / {N}")
        for hh, c in counts.most_common():
            first = texts[hashes.index(hh)]
            out(f"  {hh}  x{c}")
            out(f"      {first}")

    out()
    out("-" * 74)
    out("token usage, from the JSONL")
    out("-" * 74)
    with open(args.out) as f:
        recs = [json.loads(l) for l in f]
    for label, _ in CONDITIONS:
        rs = [r for r in recs if r["condition"] == label]
        tin = sum(r["usage_input_tokens"] for r in rs)
        tout = sum(r["usage_output_tokens"] for r in rs)
        out(f"{label}: {len(rs)} calls, input {tin} tokens, output {tout} tokens")
    out(f"total: {len(recs)} calls, "
        f"input {sum(r['usage_input_tokens'] for r in recs)} tokens, "
        f"output {sum(r['usage_output_tokens'] for r in recs)} tokens")
    out()
    out(f"finished   : {datetime.now(timezone.utc).isoformat(timespec='seconds')}")

    with open(args.txt, "w") as f:
        f.write("\n".join(lines) + "\n")
    write_env(args.env, args.model, [args.out, args.txt])


if __name__ == "__main__":
    main()
