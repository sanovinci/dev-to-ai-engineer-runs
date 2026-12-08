"""usage_log.py — log the usage of every Anthropic API call a harness makes.

Written 2026-12-06 because the Ch 9 (MCP) and Ch 11 (security) harnesses,
`ch6_run.py` and `ch8_run.py`, never logged usage, so COST.md could not cost
them. This module changes nothing those scripts measure. It wraps two SDK
methods at class level, so a client created anywhere (module level in
`ch8_run.py`, inside `main()` in `ch6_run.py`) is covered:

    messages.create        -> one record with the response's full `usage`
    messages.count_tokens  -> one record with the response's `input_tokens`

The wrapped methods return the SDK's own response object, untouched. Each
record also carries whatever the caller put in CONTEXT at the time, so a
call can be tied to its session.

Usage:
    import usage_log
    usage_log.install("runs/<chapter>-<topic>-<date>-usage.jsonl")
    usage_log.CONTEXT.update(session=3, mode="agent_guard")
"""

import json
import time
from datetime import datetime, timezone

from anthropic.resources.messages import Messages

CONTEXT = {}
_state = {"path": None, "n": 0}


def _write(rec):
    _state["n"] += 1
    rec = {"seq": _state["n"],
           "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
           **CONTEXT, **rec}
    with open(_state["path"], "a") as f:
        f.write(json.dumps(rec, default=str) + "\n")


def install(path):
    """Wrap Messages.create and Messages.count_tokens. Idempotent."""
    _state["path"] = path
    if getattr(Messages, "_usage_log_installed", False):
        return
    orig_create = Messages.create
    orig_count = Messages.count_tokens

    def create(self, *args, **kw):
        t0 = time.perf_counter()
        resp = orig_create(self, *args, **kw)
        _write({
            "endpoint": "messages.create",
            "model_requested": kw.get("model"),
            "model": getattr(resp, "model", None),
            "id": getattr(resp, "id", None),
            "stop_reason": getattr(resp, "stop_reason", None),
            "content_types": [b.type for b in resp.content],
            "usage": resp.usage.model_dump(),
            "elapsed_s": round(time.perf_counter() - t0, 3),
        })
        return resp

    def count_tokens(self, *args, **kw):
        t0 = time.perf_counter()
        resp = orig_count(self, *args, **kw)
        _write({
            "endpoint": "messages.count_tokens",
            "model_requested": kw.get("model"),
            "n_tools": len(kw.get("tools") or []),
            "response": resp.model_dump(),
            "elapsed_s": round(time.perf_counter() - t0, 3),
        })
        return resp

    Messages.create = create
    Messages.count_tokens = count_tokens
    Messages._usage_log_installed = True


def read(path):
    return [json.loads(l) for l in open(path) if l.strip()]
