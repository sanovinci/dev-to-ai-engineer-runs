"""Ch 6: re-derive the token cost on Ch 5's model (claude-opus-4-6).

ch6_run.py measured the two schemas on claude-opus-5. Ch 5's numbers were
taken on claude-opus-4-6 (see scripts/ch5_context_composition.py), so this
re-runs count_tokens on that model to make the two chapters comparable.

Reads the exact schemas measured by the run, from the run artifact, so no
schema is retyped. The artifact is read only; this script writes its own
dated record beside it.
"""
import json, os, sys
from datetime import date
from pathlib import Path

import anthropic

MODEL = "claude-opus-4-6"

# Read and write are now two different files. They used to be one: this script
# appended its record to the artifact it reads, so every re-run mutated the
# published 2026-09-01 record.
RUN = Path(os.environ.get("BOOK_IN", "runs/ch6-mcp-vs-function-2026-09-01.jsonl"))
OUT = Path(os.environ.get("BOOK_OUT",
                          f"runs/ch6-tokens-{date.today().isoformat()}.jsonl"))
MSG = [{"role": "user", "content": "How many headsets are in stock?"}]

records = [json.loads(l) for l in RUN.read_text().splitlines()]
by_stage = {r["stage"]: r for r in records}

handwritten = by_stage["schema_handwritten"]["tool"]
generated = by_stage["schema_converted"]["tools"]

client = anthropic.Anthropic()

base = client.messages.count_tokens(model=MODEL, messages=MSG)
hand = client.messages.count_tokens(model=MODEL, messages=MSG, tools=[handwritten])
gen = client.messages.count_tokens(model=MODEL, messages=MSG, tools=generated)

out = {
    "stage": "tokens_ch5_model",
    "model": MODEL,
    "no_tools": base.input_tokens,
    "handwritten": hand.input_tokens,
    "generated": gen.input_tokens,
    "handwritten_minus_no_tools": hand.input_tokens - base.input_tokens,
    "generated_minus_no_tools": gen.input_tokens - base.input_tokens,
    "generated_minus_handwritten": gen.input_tokens - hand.input_tokens,
}
print(json.dumps(out))
with OUT.open("a") as f:
    f.write(json.dumps(out) + "\n")
print(f"wrote {OUT}", file=sys.stderr)
