"""Ch 14: how many HTTP requests one failing call makes on a 429 and a 529.

`scripts/ch10_error_probe.py` measured what the SDK does with a 401, a 404 and
an over-length 400 (one request each, no retry), and could only report the
retry configuration for 429 and 529, because neither can be produced on demand
against the real API. Chapter 14 then deduced a nested-retry worst case from
that configuration. This probe observes it instead, for free: the client is
pointed at a stub server on 127.0.0.1 that answers every request with a 429
(or a 529) and `retry-after: 0`, and the same counting transport as the error
probe counts the requests the SDK actually sends.

No API key, no network, no model call. The key passed to the client is a
placeholder and only reaches the local stub.

Two measurements per status:
  1. one `messages.create` call on a default client (`max_retries` as shipped):
     how many requests reach the server before the SDK raises;
  2. the same call inside an outer loop of four attempts, the "retry policy of
     your own at four attempts" Chapter 14 describes: total requests.

Usage:
    python scripts/ch14_retry_count_probe.py

Requires: anthropic (the book pins 1.2.0).
"""

import json
import platform
import threading
import time
from datetime import date, datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import anthropic
import httpx2

OUTER_ATTEMPTS = 4
STATUSES = {
    429: ("rate_limit_error", anthropic.RateLimitError),
    529: ("overloaded_error", anthropic.APIStatusError),
}


class Stub(BaseHTTPRequestHandler):
    """Answers every POST with the configured error status."""

    status = 429
    error_type = "rate_limit_error"
    hits = 0

    def do_POST(self):
        length = int(self.headers.get("content-length", 0))
        self.rfile.read(length)
        type(self).hits += 1
        body = json.dumps({"type": "error", "error": {
            "type": self.error_type, "message": "stub: always fails"}}).encode()
        self.send_response(self.status)
        self.send_header("content-type", "application/json")
        self.send_header("retry-after", "0")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class CountingTransport(httpx2.HTTPTransport):
    """Same as ch10_error_probe.py: counts HTTP requests actually sent."""

    def __init__(self):
        super().__init__()
        self.count = 0

    def handle_request(self, request):
        self.count += 1
        return super().handle_request(request)


def make_client(base_url):
    transport = CountingTransport()
    client = anthropic.Anthropic(
        api_key="sk-ant-not-a-real-key-local-stub-only",
        base_url=base_url,
        http_client=anthropic.DefaultHttpxClient(transport=transport),
    )
    return client, transport


def one_call(client):
    return client.messages.create(
        model="claude-opus-4-6", max_tokens=16,
        messages=[{"role": "user", "content": "hi"}])


def main():
    stamp = date.today().isoformat()
    txt = f"runs/ch14-retry-count-{stamp}.txt"
    out = f"runs/ch14-retry-count-{stamp}.jsonl"
    lines, records = [], []

    def w(s=""):
        print(s)
        lines.append(s)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Stub)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base_url = f"http://127.0.0.1:{server.server_address[1]}"

    w("Ch 14: requests sent per failing call, 429 and 529, against a local stub")
    w("=" * 74)
    w(f"started    : {datetime.now(timezone.utc).isoformat(timespec='seconds')}")
    w(f"anthropic  : {anthropic.__version__}")
    w(f"httpx2     : {httpx2.__version__}")
    w(f"python     : {platform.python_version()}  {platform.platform()}")
    w(f"stub       : {base_url}, every POST answered with the status below and")
    w("             retry-after: 0. No API key, no network, no model call.")
    w("")

    for status, (etype, exc) in STATUSES.items():
        Stub.status, Stub.error_type = status, etype

        # 1. one call, default client
        Stub.hits = 0
        client, transport = make_client(base_url)
        t0 = time.time()
        raised = None
        try:
            one_call(client)
        except exc as e:
            raised = f"{type(e).__name__} (status {getattr(e, 'status_code', None)})"
        rec = {"case": f"{status} single call", "status": status,
               "sdk_max_retries": client.max_retries,
               "transport_requests": transport.count, "stub_hits": Stub.hits,
               "raised": raised, "elapsed_s": round(time.time() - t0, 3)}
        records.append(rec)
        w(f"{status} {etype}: one messages.create, default client")
        w(f"    sdk max_retries   : {rec['sdk_max_retries']}")
        w(f"    requests sent     : {rec['transport_requests']} (transport), "
          f"{rec['stub_hits']} (stub)")
        w(f"    raised            : {rec['raised']}")
        w(f"    elapsed           : {rec['elapsed_s']}s")

        # 2. the same call inside an outer loop of four attempts
        Stub.hits = 0
        client, transport = make_client(base_url)
        per_attempt = []
        t0 = time.time()
        for attempt in range(OUTER_ATTEMPTS):
            before = transport.count
            try:
                one_call(client)
                break
            except exc:
                per_attempt.append(transport.count - before)
        rec = {"case": f"{status} outer loop x{OUTER_ATTEMPTS}", "status": status,
               "outer_attempts": OUTER_ATTEMPTS,
               "requests_per_attempt": per_attempt,
               "transport_requests": transport.count, "stub_hits": Stub.hits,
               "elapsed_s": round(time.time() - t0, 3)}
        records.append(rec)
        w(f"{status} {etype}: the same call inside {OUTER_ATTEMPTS} outer attempts")
        w(f"    requests per outer attempt: {per_attempt}")
        w(f"    total requests    : {rec['transport_requests']} (transport), "
          f"{rec['stub_hits']} (stub)")
        w(f"    elapsed           : {rec['elapsed_s']}s")
        w("")

    server.shutdown()
    w(f"finished   : {datetime.now(timezone.utc).isoformat(timespec='seconds')}")

    with open(out, "w") as f:
        f.write(json.dumps({
            "record_type": "run_header",
            "utc": datetime.now(timezone.utc).isoformat(),
            "anthropic": anthropic.__version__,
            "httpx2": httpx2.__version__,
            "python": platform.python_version(),
            "platform": platform.platform(),
            "server": "local stub on 127.0.0.1, retry-after: 0",
        }) + "\n")
        for r in records:
            f.write(json.dumps(r) + "\n")
    with open(txt, "w") as f:
        f.write("\n".join(lines) + "\n")
    print(f"\nwrote {txt}\nwrote {out}")


if __name__ == "__main__":
    main()
