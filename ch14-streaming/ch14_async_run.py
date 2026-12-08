#!/usr/bin/env python3
"""
ch14_async_run.py

Ch 14's concurrency arm, the one cut before the 2026-09-06 run. Ch 14
recommends async with no number behind it and Ch 15 lists the gap. This
closes it: the same agent sessions, run one at a time and then N at a time,
with wall clock, per-session latency, HTTP requests actually sent (so SDK
retries are counted, not assumed), errors by type, and tokens.

What a session is: Ch 8's single agent (Ch 4's loop, three tools) answering
one of Ch 8's six prompts. Corpus, chunker, tools, tool functions and prompts
are imported from ch5_run, as ch10_run does, so the chapters cannot disagree
about what a tool or a prompt is.

Arms, all over the same sessions (six prompts x --reps):
  sync         the sync client, one session after another. The baseline.
  async_N      AsyncAnthropic, at most N sessions in flight (a semaphore),
               for each N in --concurrency. async_1 isolates the cost of the
               async path itself from the effect of overlapping.

The prediction, fixed here before any call: wall clock falls roughly as 1/N
until the account's rate limit, per-session latency stays flat, tokens are
unchanged across arms (overlap moves waiting, not work), and the first sign
of the limit is HTTP requests sent rising above calls made (SDK retries on
429 or 529) before any error reaches the code.

Tool functions are CPU-bound and synchronous (the embedder). In the async
arms they run in a worker thread so one session's search does not stall
the event loop for the others.

Records are flushed per record. Model from BOOK_MODEL, default the book's
main model. --dry-run swaps in a stand-in client with a fixed delay, to check
the harness offline; its output is not a measurement and is never saved
under runs/.

Usage:
    python scripts/ch14_async_run.py --reps 2 --concurrency 1 2 4 8 \\
        --out runs/ch14-async-<date>.jsonl | tee runs/ch14-async-<date>.txt
"""

import argparse
import asyncio
import json
import os
import platform
import statistics
import sys
import time
from datetime import datetime, timezone

import anthropic
import httpx2

MODEL = os.environ.get("BOOK_MODEL", "claude-opus-4-6")
MAX_STEPS = 5          # Ch 8's cap
MAX_TOKENS = 1024      # Ch 8's value

# ---------------------------------------------------------------- recorder


class Writer:
    """One JSON object per line, flushed on every write."""

    def __init__(self, path):
        self.fh = open(path, "w") if path else None

    def write(self, obj):
        if self.fh is not None:
            self.fh.write(json.dumps(obj) + "\n")
            self.fh.flush()


class CountingTransport(httpx2.HTTPTransport):
    """Counts HTTP requests actually sent, as ch10_error_probe does."""

    def __init__(self):
        super().__init__()
        self.count = 0

    def handle_request(self, request):
        self.count += 1
        return super().handle_request(request)


class CountingAsyncTransport(httpx2.AsyncHTTPTransport):
    def __init__(self):
        super().__init__()
        self.count = 0

    async def handle_async_request(self, request):
        self.count += 1
        return await super().handle_async_request(request)

# ---------------------------------------------------------------- sessions


def tool_results(content, fns):
    return [{"type": "tool_result", "tool_use_id": b.id,
             "content": fns[b.name](**b.input)}
            for b in content if b.type == "tool_use"]


def run_session_sync(client, ch5, question):
    messages = [{"role": "user", "content": question}]
    calls, tin, tout = 0, 0, 0
    for _ in range(MAX_STEPS):
        resp = client.messages.create(model=MODEL, max_tokens=MAX_TOKENS,
                                      tools=ch5.SINGLE_TOOLS, messages=messages)
        calls += 1
        tin += resp.usage.input_tokens
        tout += resp.usage.output_tokens
        if resp.stop_reason != "tool_use":
            return {"calls": calls, "input_tokens": tin, "output_tokens": tout,
                    "stop_reason": resp.stop_reason, "finished": True}
        messages.append({"role": "assistant", "content": resp.content})
        messages.append({"role": "user",
                         "content": tool_results(resp.content, ch5.TOOL_FNS)})
    return {"calls": calls, "input_tokens": tin, "output_tokens": tout,
            "stop_reason": "tool_use", "finished": False}


async def run_session_async(client, ch5, question):
    messages = [{"role": "user", "content": question}]
    calls, tin, tout = 0, 0, 0
    for _ in range(MAX_STEPS):
        resp = await client.messages.create(model=MODEL, max_tokens=MAX_TOKENS,
                                            tools=ch5.SINGLE_TOOLS,
                                            messages=messages)
        calls += 1
        tin += resp.usage.input_tokens
        tout += resp.usage.output_tokens
        if resp.stop_reason != "tool_use":
            return {"calls": calls, "input_tokens": tin, "output_tokens": tout,
                    "stop_reason": resp.stop_reason, "finished": True}
        messages.append({"role": "assistant", "content": resp.content})
        results = await asyncio.to_thread(tool_results, resp.content,
                                          ch5.TOOL_FNS)
        messages.append({"role": "user", "content": results})
    return {"calls": calls, "input_tokens": tin, "output_tokens": tout,
            "stop_reason": "tool_use", "finished": False}

# ---------------------------------------------------------------- arms


def session_list(ch5, reps):
    return [(pid, rep, ch5.PROMPTS[pid])
            for rep in range(1, reps + 1) for pid in ch5.PROMPTS]


def arm_sync(client, transport, ch5, sessions, out):
    rows = []
    t0 = time.time()
    for pid, rep, q in sessions:
        s0 = time.time()
        rec = {"arm": "sync", "prompt_id": pid, "rep": rep}
        try:
            rec.update(run_session_sync(client, ch5, q))
            rec["error"] = None
        except anthropic.APIError as e:
            rec["error"] = type(e).__name__
            rec["status_code"] = getattr(e, "status_code", None)
        rec["started_s"] = round(s0 - t0, 3)
        rec["seconds"] = round(time.time() - s0, 3)
        out.write(rec)
        rows.append(rec)
    return rows, time.time() - t0, transport.count


async def arm_async(n, ch5, sessions, out, make_client):
    client, transport = make_client()
    sem = asyncio.Semaphore(n)
    t0 = time.time()

    async def one(pid, rep, q):
        async with sem:
            s0 = time.time()
            rec = {"arm": f"async_{n}", "prompt_id": pid, "rep": rep}
            try:
                rec.update(await run_session_async(client, ch5, q))
                rec["error"] = None
            except anthropic.APIError as e:
                rec["error"] = type(e).__name__
                rec["status_code"] = getattr(e, "status_code", None)
            rec["started_s"] = round(s0 - t0, 3)
            rec["seconds"] = round(time.time() - s0, 3)
            out.write(rec)
            return rec

    rows = await asyncio.gather(*(one(*s) for s in sessions))
    wall = time.time() - t0
    await client.close()
    return list(rows), wall, transport.count


def summarize(name, rows, wall, requests, out):
    secs = [r["seconds"] for r in rows]
    calls = sum(r.get("calls", 0) for r in rows)
    summary = {
        "record_type": "arm_summary", "arm": name,
        "sessions": len(rows),
        "wall_clock_s": round(wall, 3),
        "session_seconds_median": round(statistics.median(secs), 3),
        "session_seconds_max": round(max(secs), 3),
        "calls": calls,
        "http_requests_sent": requests,
        "retries_seen": requests - calls,
        "errors": sum(1 for r in rows if r["error"]),
        "error_types": sorted({r["error"] for r in rows if r["error"]}),
        "unfinished": sum(1 for r in rows if r.get("finished") is False),
        "input_tokens": sum(r.get("input_tokens", 0) for r in rows),
        "output_tokens": sum(r.get("output_tokens", 0) for r in rows),
    }
    out.write(summary)
    print(f"{name:<10}{summary['sessions']:>5}{summary['wall_clock_s']:>10.1f}"
          f"{summary['session_seconds_median']:>9.1f}"
          f"{summary['session_seconds_max']:>8.1f}{calls:>7}{requests:>7}"
          f"{summary['retries_seen']:>8}{summary['errors']:>7}"
          f"{summary['input_tokens']:>10}{summary['output_tokens']:>9}")
    return summary

# ---------------------------------------------------------------- dry run


class _FakeBlock:
    def __init__(self, **kw):
        self.__dict__.update(kw)


class _FakeResp:
    def __init__(self, content, stop):
        self.content, self.stop_reason = content, stop
        self.usage = _FakeBlock(input_tokens=100, output_tokens=20)


class _FakeMessages:
    """Answers after one search, with a fixed delay standing in for latency."""

    def __init__(self, transport, delay, is_async):
        self.t, self.delay, self.is_async = transport, delay, is_async

    def _reply(self, messages):
        self.t.count += 1
        if isinstance(messages[-1]["content"], list):
            return _FakeResp([_FakeBlock(type="text", text="ok")], "end_turn")
        return _FakeResp([_FakeBlock(type="tool_use", id="t1", name="search_docs",
                                     input={"question": "q"})], "tool_use")

    def create(self, **kw):
        if self.is_async:
            async def go():
                await asyncio.sleep(self.delay)
                return self._reply(kw["messages"])
            return go()
        time.sleep(self.delay)
        return self._reply(kw["messages"])


class _FakeClient:
    def __init__(self, transport, delay, is_async):
        self.messages = _FakeMessages(transport, delay, is_async)

    async def close(self):
        pass


class _FakeCh5:
    PROMPTS = {i: f"prompt {i}" for i in range(1, 7)}
    SINGLE_TOOLS = []
    TOOL_FNS = {"search_docs": lambda question: "passage"}

# ---------------------------------------------------------------- main


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--reps", type=int, default=2)
    ap.add_argument("--concurrency", type=int, nargs="+", default=[1, 2, 4, 8])
    ap.add_argument("--out")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv[1:])
    if args.dry_run and args.out and "runs/" in args.out:
        sys.exit("a dry run is not a measurement; do not write it under runs/")

    out = Writer(args.out)
    if args.dry_run:
        ch5 = _FakeCh5()

        def make_sync():
            t = _FakeBlock(count=0)
            return _FakeClient(t, 0.2, False), t

        def make_async():
            t = _FakeBlock(count=0)
            return _FakeClient(t, 0.2, True), t
    else:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import ch5_run as ch5   # corpus, chunker, tools, tool fns, prompts

        def make_sync():
            t = CountingTransport()
            return anthropic.Anthropic(
                http_client=anthropic.DefaultHttpxClient(transport=t)), t

        def make_async():
            t = CountingAsyncTransport()
            return anthropic.AsyncAnthropic(
                http_client=anthropic.DefaultAsyncHttpxClient(transport=t)), t

    sessions = session_list(ch5, args.reps)
    header = {
        "record_type": "run_header",
        "utc": datetime.now(timezone.utc).isoformat(),
        "model": MODEL, "dry_run": args.dry_run,
        "sdk": anthropic.__version__, "python": platform.python_version(),
        "platform": platform.platform(),
        "sessions_per_arm": len(sessions), "reps": args.reps,
        "concurrency": args.concurrency, "max_steps": MAX_STEPS,
        "max_tokens": MAX_TOKENS,
    }
    out.write(header)
    print(json.dumps(header, indent=1))
    print(f"\n{'arm':<10}{'sess':>5}{'wall s':>10}{'med s':>9}{'max s':>8}"
          f"{'calls':>7}{'http':>7}{'retries':>8}{'errors':>7}"
          f"{'in tok':>10}{'out tok':>9}")

    client, transport = make_sync()
    rows, wall, req = arm_sync(client, transport, ch5, sessions, out)
    summarize("sync", rows, wall, req, out)
    for n in args.concurrency:
        rows, wall, req = asyncio.run(
            arm_async(n, ch5, sessions, out, make_async))
        summarize(f"async_{n}", rows, wall, req, out)
    print(f"\nfinished   : {datetime.now(timezone.utc).isoformat(timespec='seconds')}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
