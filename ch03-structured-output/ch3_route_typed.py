"""Ch 3 harness: types Chapter 1's router return with messages.parse.

Reuses Chapter 2's exact TICKETS and QUEUES so the run is directly
comparable to Chapter 1's Before and Chapter 2's chain/single scores.

Three parts:
  A. Before -- Chapter 1's untyped route(), unchanged, over all ten tickets.
     Flags any output that is not exactly one of QUEUES (the KeyError bug,
     caught here instead of at dict lookup).
  B. After -- typed route() via messages.parse(output_format=TicketRoute).
     Same tickets, same prompt wording. Records parsed_output.queue and
     whether the call raised instead.
  C. Deliberate truncation -- one call with max_tokens forced low enough to
     cut the JSON off mid-object, on the TicketRoute schema specifically
     (Ch 3's edge case used Invoice; this confirms the same failure mode on
     this chapter's own schema before the chapter claims it).

Token usage is logged per call (usage_input_tokens / usage_output_tokens)
per the book's new-chapter cost-tracking rule. Everything that touches the
network is labelled REAL CALL. Run with an ANTHROPIC_API_KEY set.
"""
import json
import sys
from typing import Literal

import anthropic
import pydantic
from pydantic import BaseModel

MODEL = "claude-opus-4-6"  # matches Ch 1/Ch 2, so this run is directly
                            # comparable to their numbers

client = anthropic.Anthropic()

QUEUES = ["billing", "auth", "bug", "general"]

TICKETS = [
    "I was charged twice for the same month.",
    "Money left my account and I do not know why.",
    "Password reset email never arrives. I have checked spam.",
    "After the update the app closes as soon as I open it.",
    "Locked out since yesterday, it keeps saying session expired.",
    "The export button spins forever and then nothing downloads.",
    "Can you tell me when my plan renews?",
    "Getting a 500 on the reports page, started this morning.",
    "I cancelled last month and was billed anyway.",
    "Not sure who to ask, but our team cannot see the shared folder.",
]


class TicketRoute(BaseModel):
    queue: Literal["billing", "auth", "bug", "general"]


def rule(title):
    print("\n" + "=" * 72)
    print(title)
    print("=" * 72)


def usage_row(label, r):
    return {
        "label": label,
        "usage_input_tokens": r.usage.input_tokens,
        "usage_output_tokens": r.usage.output_tokens,
    }


print("python    :", sys.version.split()[0])
print("anthropic :", anthropic.__version__)
print("pydantic  :", pydantic.VERSION)
print("model     :", MODEL)

records = []

# ---------------------------------------------------------------- A ----
rule("A. REAL CALLS: Before -- Chapter 1's untyped route(), ten tickets")


def route_before(ticket: str):
    r = client.messages.create(
        model=MODEL,
        max_tokens=20,
        messages=[{
            "role": "user",
            "content": (
                "Route this support ticket to exactly one of: "
                "billing, auth, bug, general. Reply with one word.\n\n"
                f"{ticket}"
            ),
        }],
    )
    return r.content[0].text.strip(), r


before_results = []
for i, t in enumerate(TICKETS, 1):
    out, r = route_before(t)
    clean = out in QUEUES
    print(f"  [{i:2}] {out!r:30} in QUEUES: {clean}")
    before_results.append({"ticket_index": i, "raw": out, "exact_match": clean})
    records.append(usage_row(f"before_{i}", r))

n_clean = sum(x["exact_match"] for x in before_results)
print(f"\n  {n_clean}/10 outputs were exactly one of QUEUES with no cleanup.")

# ---------------------------------------------------------------- B ----
rule("B. REAL CALLS: After -- typed route() via messages.parse(), ten tickets")


def route_after(ticket: str):
    r = client.messages.parse(
        model=MODEL,
        max_tokens=20,
        messages=[{
            "role": "user",
            "content": (
                "Route this support ticket to exactly one of: "
                "billing, auth, bug, general.\n\n"
                f"{ticket}"
            ),
        }],
        output_format=TicketRoute,
    )
    return r.parsed_output.queue, r


after_results = []
for i, t in enumerate(TICKETS, 1):
    try:
        queue, r = route_after(t)
        print(f"  [{i:2}] {queue!r:30} raised: False")
        after_results.append({"ticket_index": i, "queue": queue, "raised": False})
        records.append(usage_row(f"after_{i}", r))
    except Exception as e:
        print(f"  [{i:2}] RAISED {type(e).__name__}: {e}")
        after_results.append({
            "ticket_index": i, "queue": None, "raised": True,
            "exception_type": type(e).__name__,
        })

n_typed_ok = sum(1 for x in after_results if not x["raised"])
print(f"\n  {n_typed_ok}/10 calls returned a typed queue. "
      f"{10 - n_typed_ok}/10 raised instead of returning a wrong shape.")

# ---------------------------------------------------------------- C ----
rule("C. REAL CALL: deliberate truncation on TicketRoute (max_tokens=3)")
try:
    r = client.messages.parse(
        model=MODEL,
        max_tokens=3,
        messages=[{
            "role": "user",
            "content": (
                "Route this support ticket to exactly one of: "
                "billing, auth, bug, general.\n\n"
                f"{TICKETS[0]}"
            ),
        }],
        output_format=TicketRoute,
    )
    print("  NO RAISE. r.parsed_output =", repr(r.parsed_output))
    print("  stop_reason =", r.stop_reason)
except Exception as e:
    print(f"  RAISED {type(e).__name__}")
    for line in str(e).splitlines():
        print("   ", line)
    if isinstance(e, pydantic.ValidationError):
        print("  e.errors():", json.dumps(e.errors(), default=str))

# ---------------------------------------------------------------- save --
rule("Writing artifact")
out_path = "ch3-router-typed.jsonl"
with open(out_path, "w") as f:
    f.write(json.dumps({
        "part": "A_before", "results": before_results, "n_clean": n_clean,
    }) + "\n")
    f.write(json.dumps({
        "part": "B_after", "results": after_results, "n_typed_ok": n_typed_ok,
    }) + "\n")
    f.write(json.dumps({"part": "C_usage", "records": records}) + "\n")
print(f"  wrote {out_path}")
print("\nRename both this script's stdout (tee it) and the .jsonl with "
      "today's date to match the repo's naming convention, e.g. "
      "ch3-router-typed-2026-09-10.txt / .jsonl")
