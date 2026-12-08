"""Ch 2 run: collapse a three-step routing chain into one call.

The chapter's exercise. It was previously left as a reader-only exercise with
no numbers reported; this harness runs it so the chapter can report what the
collapse actually cost and bought, the way every other chapter does.

Three things the chapter withholds from the reader are here, because a run
needs them: the answer key, `single()`, and the scorer wiring.

**The answer key is a judgement, not a measurement.** Ten tickets, four
queues, and several are arguable — which is why the exercise makes the reader
write their own before seeing any model output. Mine is below with a one-line
reason per ticket, written before this script was first run, so a reader can
disagree with a specific row rather than with a number.

`ask`, `QUEUES`, `TICKETS`, `chain` and `score` are the chapter's printed code,
verbatim. Only `MODEL` is filled in.

Logs per-call usage.input_tokens and usage.output_tokens to JSONL. Every
harness in this book does.

Usage:
    export ANTHROPIC_API_KEY=...
    python ch2_collapse.py --model <model-id> --out runs/ch2-collapse-<date>.jsonl

Requires: anthropic.
"""

import argparse
import json
import re
import platform
import sys
import time
from datetime import date, datetime, timezone

from anthropic import Anthropic

client = Anthropic()
MODEL = None          # set from --model
RECORDS = []

# ---------------------------------------------------------------- chapter code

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


def ask(prompt: str, stage: str = "", ticket: int = -1) -> str:
    t0 = time.time()
    resp = client.messages.create(
        model=MODEL,
        max_tokens=1024,
        messages=[{"role": "user", "content": prompt}],
    )
    RECORDS.append({
        "ts": datetime.now(timezone.utc).isoformat(),
        "stage": stage,
        "ticket": ticket,
        "model": MODEL,
        "prompt": prompt,
        "text": resp.content[0].text,
        "stop_reason": resp.stop_reason,
        "usage_input_tokens": resp.usage.input_tokens,
        "usage_output_tokens": resp.usage.output_tokens,
        "elapsed_s": round(time.time() - t0, 3),
    })
    return resp.content[0].text


def chain(ticket: str, i: int = -1) -> str:
    summary = ask(f"Summarize this support ticket in one sentence:\n\n{ticket}",
                  "chain:summarize", i)
    candidates = ask(
        f"Which of these queues could own this? "
        f"{', '.join(QUEUES)}\n\n{summary}",
        "chain:candidates", i)
    return ask(
        f"Pick exactly one queue from this list. "
        f"Reply with one word.\n\n{candidates}",
        "chain:pick", i).strip().lower()


def normalise(s: str) -> str:
    """Strip everything but letters. Separates a wrong queue from a right queue
    wearing markdown. Ch 1's edge case says format breaks before content does;
    this is the line that measures which one happened."""
    return re.sub(r"[^a-z]", "", s.strip().lower())


def score(fn, key: list[str]) -> int:
    return sum(fn(t, i) == k for i, (t, k) in enumerate(zip(TICKETS, key)))


# ---------------------------------------------------------------- the exercise

# Step 3. One call. The four queue names, a sentence on what each owns, and an
# instruction to reply with one word.
SINGLE_PROMPT = """Route this support ticket to exactly one queue.

billing  - charges, invoices, refunds, plan renewals, anything about money
auth     - sign-in, passwords, sessions, lockouts, account access
bug      - the software is behaving incorrectly: crashes, errors, broken features
general  - anything else, including permissions, sharing, and "who do I ask"

Reply with one word: billing, auth, bug, or general.

Ticket: {ticket}"""


def single(ticket: str, i: int = -1) -> str:
    return ask(SINGLE_PROMPT.format(ticket=ticket), "single", i).strip().lower()


# Step 2. Written before step 3 was run. One reason per ticket.
KEY = ["billing", "billing", "auth", "bug", "auth",
       "bug", "billing", "bug", "billing", "general"]

KEY_REASONS = [
    "double charge - money, unambiguous",
    "unexplained debit - the Ch 1 paraphrase; still money, so billing",
    "password reset email - account access",
    "crashes on open after update - software behaving incorrectly",
    "locked out, session expired - account access",
    "export hangs and downloads nothing - a broken feature",
    "when does my plan renew - a billing question, not a fault",
    "500 on a page - an error",
    "cancelled and billed anyway - money",
    "team cannot see a shared folder - permissions; arguable against auth, "
    "and the one I expect to disagree with a reader",
]

# ---------------------------------------------------------------- run


def main():
    global MODEL
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--txt", required=True)
    args = ap.parse_args()
    MODEL = args.model

    lines = []

    def w(s=""):
        print(s)
        lines.append(s)

    w("Ch 2 run: collapse the chain")
    w("=" * 74)
    w(f"model    : {MODEL}")
    w(f"started  : {datetime.now(timezone.utc).isoformat(timespec='seconds')}")
    w(f"tickets  : {len(TICKETS)}    queues: {', '.join(QUEUES)}")
    w("")
    w("The answer key is the author's judgement, written before `single` was")
    w("run. A reader's key may differ, and the exercise asks them to write")
    w("their own. Disagree with a row, not with the total.")
    w("")
    for i, (t, k, why) in enumerate(zip(TICKETS, KEY, KEY_REASONS), 1):
        w(f"  {i:>2}. {k:<8} {t}")
        w(f"      {why}")
    w("")

    w("-" * 74)
    w("chain, three calls per ticket")
    w("-" * 74)
    chain_out = []
    for i, t in enumerate(TICKETS):
        r = chain(t, i)
        chain_out.append(r)
        ok = "OK " if r == KEY[i] else "MISS"
        w(f"  {i+1:>2}. {ok}  got {r!r:<12} key {KEY[i]!r}")
    chain_score = sum(a == b for a, b in zip(chain_out, KEY))

    w("")
    w("-" * 74)
    w("single, one call per ticket")
    w("-" * 74)
    single_out = []
    for i, t in enumerate(TICKETS):
        r = single(t, i)
        single_out.append(r)
        ok = "OK " if r == KEY[i] else "MISS"
        w(f"  {i+1:>2}. {ok}  got {r!r:<12} key {KEY[i]!r}")
    single_score = sum(a == b for a, b in zip(single_out, KEY))

    n_chain = sum(1 for r in RECORDS if r["stage"].startswith("chain"))
    n_single = sum(1 for r in RECORDS if r["stage"] == "single")

    w("")
    w("-" * 74)
    w("result")
    w("-" * 74)
    w(f"  chain   {chain_score}/10 matches   {n_chain} calls "
      f"({n_chain/len(TICKETS):.0f} per ticket)")
    w(f"  single  {single_score}/10 matches   {n_single} calls "
      f"({n_single/len(TICKETS):.0f} per ticket)")
    w("")
    w("  disagreements between the two versions:")
    any_diff = False
    for i, (c, s) in enumerate(zip(chain_out, single_out), 1):
        if c != s:
            any_diff = True
            w(f"    ticket {i}: chain {c!r}, single {s!r}, key {KEY[i-1]!r}")
    if not any_diff:
        w("    none. Both versions returned the same queue for all ten.")
    chain_norm = sum(normalise(a) == b for a, b in zip(chain_out, KEY))
    single_norm = sum(normalise(a) == b for a, b in zip(single_out, KEY))
    w("")
    w("  scored again after stripping non-letters, which separates a wrong")
    w("  queue from a right queue wearing markdown:")
    w(f"    chain   {chain_score}/10 exact -> {chain_norm}/10 normalised")
    w(f"    single  {single_score}/10 exact -> {single_norm}/10 normalised")
    w("")
    w("  values returned that are not one of the four queue names:")
    bad = [(i + 1, v) for i, v in enumerate(chain_out + single_out)
           if v not in QUEUES]
    w("    none" if not bad else "    " + str(bad))
    w(f"    chain  {sum(1 for v in chain_out if v not in QUEUES)}/10")
    w(f"    single {sum(1 for v in single_out if v not in QUEUES)}/10")
    w("    A caller doing QUEUE_HANDLERS[route(ticket)] raises KeyError on")
    w("    every one of those. Ch 1's Before/After predicts exactly this.")

    tin = sum(r["usage_input_tokens"] for r in RECORDS)
    tout = sum(r["usage_output_tokens"] for r in RECORDS)
    w("")
    w("-" * 74)
    w("token usage")
    w("-" * 74)
    for stage in ["chain:summarize", "chain:candidates", "chain:pick", "single"]:
        rs = [r for r in RECORDS if r["stage"] == stage]
        w(f"  {stage:<18} {len(rs):>3} calls  "
          f"in {sum(r['usage_input_tokens'] for r in rs):>6}  "
          f"out {sum(r['usage_output_tokens'] for r in rs):>6}")
    w(f"  {'TOTAL':<18} {len(RECORDS):>3} calls  in {tin:>6}  out {tout:>6}")
    w("")
    w(f"  anthropic {__import__('anthropic').__version__}, "
      f"python {platform.python_version()}, {platform.platform()}")
    w(f"finished : {datetime.now(timezone.utc).isoformat(timespec='seconds')}")

    with open(args.out, "w") as f:
        f.write(json.dumps({
            "record_type": "run_header",
            "utc": datetime.now(timezone.utc).isoformat(),
            "model": MODEL,
            "tickets": TICKETS,
            "queues": QUEUES,
            "key": KEY,
            "key_reasons": KEY_REASONS,
            "key_note": "author's judgement, written before `single` was run",
            "single_prompt": SINGLE_PROMPT,
            "chain_score": chain_score,
            "single_score": single_score,
            "chain_score_normalised": chain_norm,
            "single_score_normalised": single_norm,
            "chain_out": chain_out,
            "single_out": single_out,
            "chain_calls": n_chain,
            "single_calls": n_single,
            "anthropic": __import__("anthropic").__version__,
            "python": platform.python_version(),
            "platform": platform.platform(),
        }) + "\n")
        for r in RECORDS:
            f.write(json.dumps(r) + "\n")
    with open(args.txt, "w") as f:
        f.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
