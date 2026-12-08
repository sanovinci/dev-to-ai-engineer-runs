"""Ch 14: what the SDK actually raises, and what it retries.

Every harness in this book has run clean. Across 1,303 JSONL records there is
not one 429, 529, timeout or context-length error, and no harness contains any
retry logic. So the chapter's advice about where to put retries rested on
experience rather than on anything in the artifacts. This probe closes the part
of that gap that can honestly be closed.

Three failures are deterministic and can be produced on demand:

  401  a malformed API key
  404  a model id that does not exist
  400  a request whose input exceeds the context window

For each, this records the exception class, the HTTP status, the `type` field
in the error body, the message, and — the part that matters for a retry policy
— **whether the SDK retried it before raising**, measured by counting requests
with a counting HTTP transport rather than by trusting the documentation.

Two failures are NOT produced here, deliberately:

  429  rate limit
  529  overloaded

Neither can be triggered on demand without abusing the API, and a book that
fabricated them would be doing the thing this book spends fifteen chapters
refusing. What the probe records for those two is what the SDK's own retry
configuration says it will do with them, which is a different and weaker claim,
and the chapter says so.

Costs nothing measurable: a 401 and a 404 are rejected before inference, and an
over-length 400 is rejected before inference too.

Usage:
    export ANTHROPIC_API_KEY=...        # for the 404 and 400 cases
    python ch10_error_probe.py

Requires: anthropic.
"""

import json
import os
import platform
import time
from datetime import date, datetime, timezone

import anthropic
import httpx2

MODEL = os.environ.get("BOOK_MODEL", "claude-opus-4-6")
RECORDS = []


class CountingTransport(httpx2.HTTPTransport):
    """Counts HTTP requests actually sent, so 'did the SDK retry?' is measured
    rather than read off the documentation."""

    def __init__(self):
        super().__init__()
        self.count = 0

    def handle_request(self, request):
        self.count += 1
        return super().handle_request(request)


def probe(label, expect, build, api_key=None):
    """Run one failing call and record exactly what came back."""
    transport = CountingTransport()
    http_client = anthropic.DefaultHttpxClient(transport=transport)
    client = anthropic.Anthropic(
        api_key=api_key or os.environ.get("ANTHROPIC_API_KEY"),
        http_client=http_client,
    )
    t0 = time.time()
    rec = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "case": label, "expected": expect,
        "raised": None, "status_code": None, "error_type": None,
        "message": None, "http_requests_sent": None,
        "sdk_max_retries": client.max_retries,
        "elapsed_s": None,
    }
    try:
        build(client)
        rec["raised"] = "NOTHING — the call succeeded"
    except anthropic.APIStatusError as e:
        rec["raised"] = type(e).__name__
        rec["status_code"] = e.status_code
        body = getattr(e, "body", None)
        if isinstance(body, dict):
            rec["error_type"] = (body.get("error") or {}).get("type")
        rec["message"] = str(e)[:400]
    except Exception as e:
        rec["raised"] = type(e).__name__
        rec["message"] = str(e)[:400]
    rec["elapsed_s"] = round(time.time() - t0, 3)
    rec["http_requests_sent"] = transport.count
    rec["retried_before_raising"] = transport.count > 1
    RECORDS.append(rec)
    return rec


def main():
    txt = f"runs/ch10-error-probe-{date.today().isoformat()}.txt"
    out = f"runs/ch10-error-probe-{date.today().isoformat()}.jsonl"
    lines = []

    def w(s=""):
        print(s)
        lines.append(s)

    w("Ch 14: what the SDK raises, and what it retries")
    w("=" * 74)
    w(f"started    : {datetime.now(timezone.utc).isoformat(timespec='seconds')}")
    w(f"anthropic  : {anthropic.__version__}")
    w(f"model      : {MODEL}")
    w(f"python     : {platform.python_version()}  {platform.platform()}")
    w("")
    w("Every failure below was produced deliberately. 429 and 529 are not here,")
    w("because they cannot be triggered on demand without abusing the API. What")
    w("this probe can say about those two is only what the retry configuration")
    w("says, and that is stated as such.")
    w("")

    # 401 — a malformed key. Never sends a real credential.
    probe("401 bad api key", 401,
          lambda c: c.messages.create(
              model=MODEL, max_tokens=16,
              messages=[{"role": "user", "content": "hi"}]),
          api_key="sk-ant-not-a-real-key-probe-only")

    # 404 — a model that does not exist.
    probe("404 unknown model", 404,
          lambda c: c.messages.create(
              model="claude-does-not-exist-9", max_tokens=16,
              messages=[{"role": "user", "content": "hi"}]))

    # 400 — input past the context window. Rejected before inference.
    big = "word " * 1_200_000
    probe("400 input over context window", 400,
          lambda c: c.messages.create(
              model=MODEL, max_tokens=16,
              messages=[{"role": "user", "content": big}]))

    w("-" * 74)
    w("results")
    w("-" * 74)
    for r in RECORDS:
        w(f"\n  {r['case']}")
        w(f"    raised            : {r['raised']}")
        w(f"    status_code       : {r['status_code']}")
        w(f"    error.type        : {r['error_type']}")
        w(f"    http requests sent: {r['http_requests_sent']}  "
          f"(sdk max_retries = {r['sdk_max_retries']})")
        w(f"    retried first     : {r['retried_before_raising']}")
        w(f"    elapsed           : {r['elapsed_s']}s")
        w(f"    message           : {r['message']}")

    w("")
    w("-" * 74)
    w("what this does and does not establish")
    w("-" * 74)
    w("  Measured here : the exception class, the status, the error type and")
    w("                  whether the SDK resent the request, for 401, 404 and")
    w("                  an over-length 400.")
    w("  NOT measured  : 429 and 529. No run in this book has produced either.")
    w("                  The SDK's documented behaviour is to retry both up to")
    w(f"                  max_retries ({RECORDS[0]['sdk_max_retries']}), and the")
    w("                  probe below reports that configuration rather than an")
    w("                  observation of it.")
    w("  Also untested : any retry library. No harness in this book uses one.")
    w("")
    w(f"finished   : {datetime.now(timezone.utc).isoformat(timespec='seconds')}")

    with open(out, "w") as f:
        f.write(json.dumps({
            "record_type": "run_header",
            "utc": datetime.now(timezone.utc).isoformat(),
            "anthropic": anthropic.__version__,
            "model": MODEL,
            "python": platform.python_version(),
            "platform": platform.platform(),
            "not_measured": ["429 rate_limit", "529 overloaded"],
            "not_measured_reason":
                "cannot be triggered on demand without abusing the API",
        }) + "\n")
        for r in RECORDS:
            f.write(json.dumps(r) + "\n")
    with open(txt, "w") as f:
        f.write("\n".join(lines) + "\n")
    print(f"\nwrote {txt}\nwrote {out}")


if __name__ == "__main__":
    main()
