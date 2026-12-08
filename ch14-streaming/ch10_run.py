"""
ch10_run.py

Ch 10 run: the same agent loop, streamed and not.

Three arms.

  Arm 1  nostream vs stream over Ch 5's six prompts. Per model call it records
         when the first event arrived, when the first text delta arrived, when
         a tool call's arguments became dispatchable, and when `stop_reason`
         became known. The chapter's argument is the distance between the
         second and the fourth.

  Arm 1b event families, one prompt. `messages.stream` yields
         ParsedMessageStreamEvent; `messages.create(stream=True)` yields
         RawMessageStreamEvent. This arm records which type names each one
         actually produces rather than describing them.

  Arm 3  cancellation. Abandon a stream partway and record what the loop can
         still say about the call. Closes the ambiguity Ch 9 left: a span can
         end early because a step cap fired, or because the reader walked away,
         and `truncated` alone does not distinguish them.

Corpus, chunker, tools and prompts are imported from ch5_run so the two
chapters cannot disagree about what a chunk or a tool is. Nothing is
reimplemented here.

Records are flushed per record, not buffered (erratum 29).

Usage:
    export ANTHROPIC_API_KEY=...
    python ch10_run.py --model <model-id> --out runs/ch10-2026-09-06.jsonl

    # offline, no key, no call. Exercises StreamRecorder against fabricated
    # stub events only. It does not import ch5_run, so it cannot catch an
    # import or path problem there (erratum 34):
    python ch10_run.py --selftest

Requires: anthropic 1.2.0, plus ch5_run.py and corpus/mops.md on the path.
"""

import argparse
import json
import sys
import time
from datetime import datetime, timezone

# ---------------------------------------------------------------- recorder


class Writer:
    """One JSON object per line, flushed on every write."""

    def __init__(self, path):
        self.fh = open(path, "w") if path else None

    def write(self, obj):
        if self.fh is None:
            print(json.dumps(obj))
            return
        self.fh.write(json.dumps(obj) + "\n")
        self.fh.flush()

    def close(self):
        if self.fh is not None:
            self.fh.close()


class StreamRecorder:
    """Timing marks taken off a stream, by event type.

    Handles both event families. An event type it does not know is counted by
    name rather than dropped, so the report can say what arrived.
    """

    def __init__(self, t0):
        self.t0 = t0
        self.type_counts = {}
        self.first_event = None
        self.first_text_delta = None
        self.first_json_delta = None
        self.stop_reason_known = None
        self.last_event = None
        self.stop_reason = None
        self.blocks = {}          # index -> {"kind", "start", "stop", "json_chars"}
        self.text_chars = 0
        self.n_events = 0

    def mark(self):
        return round(time.time() - self.t0, 4)

    def observe(self, ev):
        t = self.mark()
        self.n_events += 1
        kind = getattr(ev, "type", "<no type attribute>")
        self.type_counts[kind] = self.type_counts.get(kind, 0) + 1
        if self.first_event is None:
            self.first_event = t
        self.last_event = t

        if kind == "content_block_start":
            block = getattr(ev, "content_block", None)
            self.blocks[getattr(ev, "index", -1)] = {
                "kind": getattr(block, "type", None),
                "start": t,
                "stop": None,
                "json_chars": 0,
            }

        elif kind == "content_block_delta":
            delta = getattr(ev, "delta", None)
            dtype = getattr(delta, "type", None)
            if dtype == "text_delta":
                if self.first_text_delta is None:
                    self.first_text_delta = t
                self.text_chars += len(getattr(delta, "text", "") or "")
            elif dtype == "input_json_delta":
                if self.first_json_delta is None:
                    self.first_json_delta = t
                b = self.blocks.get(getattr(ev, "index", -1))
                if b is not None:
                    b["json_chars"] += len(getattr(delta, "partial_json", "") or "")

        elif kind == "content_block_stop":
            b = self.blocks.get(getattr(ev, "index", -1))
            if b is not None:
                b["stop"] = t

        elif kind == "message_delta":
            delta = getattr(ev, "delta", None)
            reason = getattr(delta, "stop_reason", None)
            if reason is not None and self.stop_reason_known is None:
                self.stop_reason_known = t
                self.stop_reason = reason

    def summary(self):
        """The four numbers the chapter argues from, plus the block detail."""
        tool_blocks = [
            {
                "index": i,
                "start": b["start"],
                "dispatchable_at": b["stop"],
                "json_chars": b["json_chars"],
                "held_for": (None if b["stop"] is None
                             else round(b["stop"] - b["start"], 4)),
            }
            for i, b in sorted(self.blocks.items())
            if b["kind"] == "tool_use"
        ]
        gap = None
        if self.first_text_delta is not None and self.stop_reason_known is not None:
            gap = round(self.stop_reason_known - self.first_text_delta, 4)
        return {
            "n_events": self.n_events,
            "event_types": self.type_counts,
            "t_first_event": self.first_event,
            "t_first_text_delta": self.first_text_delta,
            "t_first_json_delta": self.first_json_delta,
            "t_stop_reason_known": self.stop_reason_known,
            "t_last_event": self.last_event,
            "text_ahead_of_stop_reason": gap,
            "stop_reason": self.stop_reason,
            "text_chars": self.text_chars,
            "tool_blocks": tool_blocks,
        }


# ---------------------------------------------------------------- selftest


class _Stub:
    def __init__(self, **kw):
        self.__dict__.update(kw)


def selftest():
    """Plumbing only. No key, no network, no SDK types.

    Feeds a fabricated event sequence through the recorder and asserts the
    four marks land in the right order. This is not a measurement and no
    number from it goes anywhere near the chapter.
    """
    t0 = time.time()
    r = StreamRecorder(t0)
    seq = [
        _Stub(type="message_start"),
        _Stub(type="content_block_start", index=0,
              content_block=_Stub(type="text")),
        _Stub(type="content_block_delta", index=0,
              delta=_Stub(type="text_delta", text="Let me check")),
        _Stub(type="content_block_delta", index=0,
              delta=_Stub(type="text_delta", text=" the stock.")),
        _Stub(type="content_block_stop", index=0),
        _Stub(type="content_block_start", index=1,
              content_block=_Stub(type="tool_use")),
        _Stub(type="content_block_delta", index=1,
              delta=_Stub(type="input_json_delta", partial_json='{"query":')),
        _Stub(type="content_block_delta", index=1,
              delta=_Stub(type="input_json_delta", partial_json='"KB-01"}')),
        _Stub(type="content_block_stop", index=1),
        _Stub(type="message_delta", delta=_Stub(type=None, stop_reason="tool_use")),
        _Stub(type="message_stop"),
    ]
    for ev in seq:
        time.sleep(0.005)
        r.observe(ev)

    s = r.summary()
    assert s["n_events"] == 11, s["n_events"]
    assert s["stop_reason"] == "tool_use", s["stop_reason"]
    assert s["text_chars"] == len("Let me check the stock."), s["text_chars"]
    assert s["t_first_text_delta"] < s["t_stop_reason_known"], "ordering wrong"
    assert s["text_ahead_of_stop_reason"] > 0
    assert len(s["tool_blocks"]) == 1, s["tool_blocks"]
    tb = s["tool_blocks"][0]
    assert tb["json_chars"] == len('{"query":"KB-01"}'), tb
    assert tb["dispatchable_at"] is not None
    assert tb["dispatchable_at"] > s["t_first_text_delta"]

    print("selftest OK")
    print(json.dumps(s, indent=2))
    print()
    print("The ordering this asserts is the chapter's argument: text reaches the")
    print("reader before the loop is told why the model stopped.")


# ---------------------------------------------------------------- arms


def run_arms(args):
    import os

    import ch5_run as ch5   # corpus, chunker, tools, tool fns, prompts

    from anthropic import Anthropic

    client = Anthropic()
    out = Writer(args.out)
    run_id = datetime.now(timezone.utc).isoformat(timespec="seconds")

    def base(**kw):
        rec = {"run_id": run_id, "model": args.model}
        rec.update(kw)
        return rec

    # environment header, so the artifact carries its own provenance
    out.write(base(
        record="env",
        python=sys.version.split()[0],
        sdk_max_retries=client.max_retries,
        sdk_timeout=str(client.timeout),
        corpus_path=ch5.CORPUS_PATH,
        n_chunks=len(ch5.CHUNKS),
        chunk_fn="chunk_fixed(500, 50)",
        max_steps=ch5.MAX_STEPS,
        prompts=list(ch5.PROMPTS),
    ))

    tools = ch5.SINGLE_TOOLS

    # ---------------------------------------------------------- arm: nostream

    def loop_nostream(pid, question):
        messages = [{"role": "user", "content": question}]
        for step in range(ch5.MAX_STEPS):
            t0 = time.time()
            resp = client.messages.create(model=args.model, max_tokens=1024,
                                          tools=tools, messages=messages)
            elapsed = round(time.time() - t0, 4)
            calls = [{"name": b.name, "input": b.input}
                     for b in resp.content if b.type == "tool_use"]
            out.write(base(record="span", arm="nostream", prompt_id=pid, step=step,
                           seconds=elapsed,
                           stop_reason=resp.stop_reason,
                           usage_input=resp.usage.input_tokens,
                           usage_output=resp.usage.output_tokens,
                           tool_calls=calls,
                           text_chars=len(ch5.text_of(resp))))
            if resp.stop_reason != "tool_use":
                return ch5.text_of(resp)
            messages.append({"role": "assistant", "content": resp.content})
            results = []
            for b in resp.content:
                if b.type == "tool_use":
                    fn = ch5.TOOL_FNS[b.name]
                    results.append({"type": "tool_result", "tool_use_id": b.id,
                                    "content": fn(**b.input)})
            messages.append({"role": "user", "content": results})
        return None

    # ------------------------------------------------------------ arm: stream

    def loop_stream(pid, question, dump=None):
        messages = [{"role": "user", "content": question}]
        for step in range(ch5.MAX_STEPS):
            t0 = time.time()
            rec = StreamRecorder(t0)
            with client.messages.stream(model=args.model, max_tokens=1024,
                                        tools=tools, messages=messages) as stream:
                for ev in stream:
                    rec.observe(ev)
                    if dump is not None:
                        dump.write({"prompt_id": pid, "step": step,
                                    "t": rec.mark(),
                                    "type": getattr(ev, "type", None),
                                    "delta_type": getattr(
                                        getattr(ev, "delta", None), "type", None),
                                    "index": getattr(ev, "index", None)})
                final = stream.get_final_message()
            elapsed = round(time.time() - t0, 4)

            s = rec.summary()
            calls = [{"name": b.name, "input": b.input}
                     for b in final.content if b.type == "tool_use"]
            out.write(base(record="span", arm="stream", prompt_id=pid, step=step,
                           seconds=elapsed,
                           usage_input=final.usage.input_tokens,
                           usage_output=final.usage.output_tokens,
                           tool_calls=calls,
                           final_stop_reason=final.stop_reason,
                           **s))

            if final.stop_reason != "tool_use":
                return ch5.text_of(final)
            messages.append({"role": "assistant", "content": final.content})
            results = []
            for b in final.content:
                if b.type == "tool_use":
                    fn = ch5.TOOL_FNS[b.name]
                    results.append({"type": "tool_result", "tool_use_id": b.id,
                                    "content": fn(**b.input)})
            messages.append({"role": "user", "content": results})
        return None

    # ------------------------------------------------------- arm 1b: families

    def families(pid):
        question = ch5.PROMPTS[pid]
        messages = [{"role": "user", "content": question}]

        helper_types = {}
        with client.messages.stream(model=args.model, max_tokens=1024,
                                    tools=tools, messages=messages) as stream:
            for ev in stream:
                n = getattr(ev, "type", "<none>")
                helper_types[n] = helper_types.get(n, 0) + 1

        raw_types = {}
        raw = client.messages.create(model=args.model, max_tokens=1024,
                                     tools=tools, messages=messages, stream=True)
        for ev in raw:
            n = getattr(ev, "type", "<none>")
            raw_types[n] = raw_types.get(n, 0) + 1

        out.write(base(record="families", prompt_id=pid,
                       helper_event_types=helper_types,
                       raw_event_types=raw_types,
                       helper_class="messages.stream -> MessageStreamManager",
                       raw_class="messages.create(stream=True)"))

    # ---------------------------------------------------- arm 3: cancellation

    def cancel(pid, at_event):
        """Walk away mid-stream, then ask the stream what it still knows.

        The trigger is a raw event count, not a text-delta count. The first
        version counted text deltas, and on 2026-09-06 the model emitted fewer
        than five before its first tool block in two of three repetitions, so
        the break did not fire and the stream ran to completion. Two of the
        three records described a cancellation that had not happened.

        `broke_early` is written at the moment of the break rather than
        inferred afterwards from event counts, which is Ch 9's rule applied to
        the harness that broke it.
        """
        question = ch5.PROMPTS[pid]
        messages = [{"role": "user", "content": question}]
        t0 = time.time()
        rec = StreamRecorder(t0)
        snapshot_blocks, err = None, None
        broke_early = False
        events_at_break = None
        text_deltas_at_break = None
        seen_text = 0
        try:
            with client.messages.stream(model=args.model, max_tokens=1024,
                                        tools=tools, messages=messages) as stream:
                for ev in stream:
                    rec.observe(ev)
                    d = getattr(ev, "delta", None)
                    if getattr(d, "type", None) == "text_delta":
                        seen_text += 1
                    if rec.n_events >= at_event:
                        broke_early = True
                        events_at_break = rec.n_events
                        text_deltas_at_break = seen_text
                        break
                snap = stream.current_message_snapshot
                snapshot_blocks = [b.type for b in snap.content]
                snapshot_stop = snap.stop_reason
        except Exception as exc:            # noqa: BLE001
            err = f"{type(exc).__name__}: {exc}"
            snapshot_stop = None

        s = rec.summary()
        out.write(base(record="cancel", prompt_id=pid,
                       trigger="events",
                       break_at_event=at_event,
                       broke_early=broke_early,
                       events_at_break=events_at_break,
                       text_deltas_at_break=text_deltas_at_break,
                       seconds=round(time.time() - t0, 4),
                       snapshot_blocks=snapshot_blocks,
                       snapshot_stop_reason=snapshot_stop,
                       stop_reason_was_known=s["t_stop_reason_known"] is not None,
                       exception=err,
                       **s))

    # ---------------------------------------------------------------- driver

    ids = [args.only_prompt] if args.only_prompt else sorted(ch5.PROMPTS)

    dump = Writer(args.events) if args.events else None
    for pid in ids:
        q = ch5.PROMPTS[pid]
        if args.arms in ("both", "nostream"):
            loop_nostream(pid, q)
        if args.arms in ("both", "stream"):
            loop_stream(pid, q, dump=dump if pid == args.events_prompt else None)

    if args.families:
        families(args.events_prompt)

    if args.cancel:
        for rep in range(args.cancel_reps):
            cancel(args.events_prompt, args.break_at_event)

    if dump is not None:
        dump.close()
    out.close()
    print(f"done. records -> {args.out}")
    if args.events:
        print(f"events  -> {args.events} (prompt {args.events_prompt} only)")


# ---------------------------------------------------------------- main

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--selftest", action="store_true",
                   help="offline StreamRecorder check on stub events; does not import ch5_run")
    p.add_argument("--model")
    p.add_argument("--out")
    p.add_argument("--events", help="raw event dump, one prompt only")
    p.add_argument("--events-prompt", type=int, default=5,
                   help="which prompt gets the event dump, the families arm "
                        "and the cancellation arm. 5 is Ch 5's line card prompt.")
    p.add_argument("--arms", choices=["both", "stream", "nostream", "none"],
                   default="both",
                   help="none skips arm 1 entirely, for re-running the "
                        "cancellation arm without paying for the rest")
    p.add_argument("--only-prompt", type=int, default=None)
    p.add_argument("--families", action="store_true")
    p.add_argument("--cancel", action="store_true")
    p.add_argument("--break-at-event", type=int, default=8,
                   help="break once this many stream events have arrived. "
                        "An event count, because a text-delta count depends "
                        "on the model being chatty and did not fire twice on "
                        "2026-09-06.")
    p.add_argument("--cancel-reps", type=int, default=3)
    args = p.parse_args()

    if args.selftest:
        selftest()
        sys.exit(0)

    if not args.model or not args.out:
        p.error("--model and --out are required unless --selftest")

    run_arms(args)
