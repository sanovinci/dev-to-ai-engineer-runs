"""
Build runs/ch5-summary.md from a Ch 5 JSONL (or two, structured + prose).

Reads only the JSONL. Computes no accuracy or quality score: answer quality
is Ch 7, and a hand-rolled scorer here would produce a number the chapter
cannot defend. Verbatim text is printed for a human to judge.

Usage:
    python scripts/ch5_summary.py --jsonl runs/ch5-2026-08-30.jsonl \
        --jsonl runs/ch5-2026-08-30-prose.jsonl --out runs/ch5-summary.md
"""

import argparse
import ast
import json
import os
import re
from collections import defaultdict

EXPECTED_STOP = {"tool_use", "end_turn"}


def load(path):
    with open(path) as f:
        return [json.loads(line) for line in f if line.strip()]


def calls(rs):
    return [r for r in rs if "input_tokens" in r]


def handoffs(rs):
    return [r for r in rs if r.get("loop") == "handoff"]


def finals(rs):
    return {(r["prompt_id"], r["arm"]): r["answer"]
            for r in rs if r.get("loop") == "final"}


def fence(s, lang=""):
    s = "" if s is None else str(s)
    return f"```{lang}\n{s}\n```"


def section(out, title, level=2):
    out.append(f"\n{'#' * level} {title}\n")


def render(tag, rs, out):
    cs, pids = calls(rs), sorted({r["prompt_id"] for r in rs})
    fin = finals(rs)

    section(out, f"Run: `{os.path.basename(tag)}`", 2)
    models = sorted({r.get("run_id", "") for r in rs})
    out.append(f"Records: {len(rs)} total, {len(cs)} `messages.create` calls, "
               f"{len(handoffs(rs))} handoffs. run_id {', '.join(models)}\n")

    # ---- calls per prompt per arm
    section(out, "Calls per prompt, per arm", 3)
    out.append("| prompt | single | orchestrator | orch / single |")
    out.append("|---|---|---|---|")
    tot = defaultdict(int)
    for pid in pids:
        s = len([r for r in cs if r["prompt_id"] == pid and r["arm"] == "single"])
        o = len([r for r in cs if r["prompt_id"] == pid and r["arm"] == "orchestrator"])
        tot["single"] += s
        tot["orchestrator"] += o
        ratio = f"{o / s:.2f}x" if s else "—"
        out.append(f"| Q{pid} | {s} | {o} | {ratio} |")
    r = f"{tot['orchestrator'] / tot['single']:.2f}x" if tot["single"] else "—"
    out.append(f"| **total** | **{tot['single']}** | **{tot['orchestrator']}** | **{r}** |")

    # ---- steps per loop, never summed
    section(out, "Steps per loop, per prompt", 3)
    out.append("Orchestrator and worker loops are kept separate and are never "
               "summed. The composition is the finding.\n")
    loops = sorted({r["loop"] for r in cs})
    out.append("| prompt | " + " | ".join(f"`{l}`" for l in loops) + " |")
    out.append("|---" * (len(loops) + 1) + "|")
    for pid in pids:
        row = [f"Q{pid}"]
        for l in loops:
            sel = [r for r in cs if r["prompt_id"] == pid and r["loop"] == l]
            row.append(str(max((x["step"] for x in sel), default=-1) + 1) if sel else "–")
        out.append("| " + " | ".join(row) + " |")

    # ---- peak input tokens per loop
    section(out, "Peak `input_tokens` per loop, per prompt", 3)
    out.append("count_tokens estimate, taken on the exact payload before each call.\n")
    out.append("| prompt | " + " | ".join(f"`{l}`" for l in loops) + " |")
    out.append("|---" * (len(loops) + 1) + "|")
    for pid in pids:
        row = [f"Q{pid}"]
        for l in loops:
            sel = [r["input_tokens"] for r in cs
                   if r["prompt_id"] == pid and r["loop"] == l]
            row.append(f"{max(sel):,}" if sel else "–")
        out.append("| " + " | ".join(row) + " |")

    # ---- growth curve, single arm
    section(out, "Token growth curve — single arm", 3)
    out.append("`input_tokens` by step, and the step-over-step delta. A constant "
               "delta is linear growth; a rising delta is faster than linear.\n")
    maxstep = max((r["step"] for r in cs if r["loop"] == "single"), default=-1)
    hdr = " | ".join(f"step {i}" for i in range(maxstep + 1))
    out.append(f"| prompt | {hdr} | step 0 → last | mean delta |")
    out.append("|---" * (maxstep + 4) + "|")
    for pid in pids:
        sel = sorted([r for r in cs if r["prompt_id"] == pid and r["loop"] == "single"],
                     key=lambda r: r["step"])
        if not sel:
            continue
        vals = [r["input_tokens"] for r in sel]
        cells = [f"{v:,}" for v in vals] + ["–"] * (maxstep + 1 - len(vals))
        deltas = [b - a for a, b in zip(vals, vals[1:])]
        grow = f"+{vals[-1] - vals[0]:,}" if len(vals) > 1 else "–"
        mean = f"+{sum(deltas) // len(deltas):,}" if deltas else "–"
        out.append(f"| Q{pid} | " + " | ".join(cells) + f" | {grow} | {mean} |")

    out.append("\nStep-over-step deltas, single arm (rising = faster than linear):\n")
    out.append("| prompt | deltas | verdict |")
    out.append("|---|---|---|")
    for pid in pids:
        sel = sorted([r for r in cs if r["prompt_id"] == pid and r["loop"] == "single"],
                     key=lambda r: r["step"])
        vals = [r["input_tokens"] for r in sel]
        deltas = [b - a for a, b in zip(vals, vals[1:])]
        if not deltas:
            out.append(f"| Q{pid} | (single call, no growth) | n/a |")
            continue
        if len(deltas) == 1:
            v = "one delta only"
        elif deltas[-1] > deltas[0]:
            v = "**rising**"
        elif deltas[-1] < deltas[0]:
            v = "falling"
        else:
            v = "flat"
        out.append(f"| Q{pid} | " + ", ".join(f"+{d:,}" for d in deltas) + f" | {v} |")

    # ---- estimate vs billed
    section(out, "count_tokens estimate vs reported `usage.input_tokens`", 3)
    out.append("The chapter must not quote a threshold tighter than this gap.\n")
    out.append("| loop | n | mean est | mean reported | mean gap | max abs gap | max gap % |")
    out.append("|---|---|---|---|---|---|---|")
    allg = []
    for l in loops + ["ALL"]:
        sel = cs if l == "ALL" else [r for r in cs if r["loop"] == l]
        if not sel:
            continue
        g = [r["input_tokens"] - r["usage_input_tokens"] for r in sel]
        pct = [abs(d) / r["usage_input_tokens"] * 100 for d, r in zip(g, sel)
               if r["usage_input_tokens"]]
        e = sum(r["input_tokens"] for r in sel) / len(sel)
        u = sum(r["usage_input_tokens"] for r in sel) / len(sel)
        if l != "ALL":
            allg.extend(g)
        lab = "**all calls**" if l == "ALL" else f"`{l}`"
        out.append(f"| {lab} | {len(sel)} | {e:,.1f} | {u:,.1f} | "
                   f"{sum(g) / len(g):+,.1f} | {max(abs(x) for x in g):,} | "
                   f"{max(pct):.2f}% |")

    # ---- handoffs
    section(out, "Handoffs — every record where `loop == \"handoff\"`", 3)
    hs = handoffs(rs)
    if not hs:
        out.append("_None._")
    for h in hs:
        out.append(f"\n**Q{h['prompt_id']} → `{h['worker']}`** — status `{h['status']}`\n")
        out.append("_Task sent:_")
        out.append(fence(h.get("task")))
        out.append("_Answer returned:_")
        out.append(fence(h.get("returned")))

    # ---- anomalies
    section(out, "Anomalies — non-ok status, unexpected stop_reason, caps", 3)
    bad = [r for r in rs if r.get("status") not in (None, "ok")]
    stops = [r for r in cs if r.get("stop_reason") not in EXPECTED_STOP]
    raised = [k for k, v in fin.items() if isinstance(v, str)
              and v.startswith("[RAISED]")]
    capped = [r for r in cs
              if r["loop"] != "handoff" and r["step"] == max(
                  (x["step"] for x in cs
                   if x["prompt_id"] == r["prompt_id"] and x["loop"] == r["loop"]),
                  default=0) and r["stop_reason"] == "tool_use"]
    out.append(f"- non-`ok` handoff status: **{len(bad)}**"
               + ("" if not bad else " → " + ", ".join(
                   f"Q{r['prompt_id']}/{r.get('worker')}={r['status']}" for r in bad)))
    out.append(f"- unexpected `stop_reason`: **{len(stops)}**"
               + ("" if not stops else " → " + ", ".join(
                   f"Q{r['prompt_id']}/{r['loop']}/step{r['step']}={r['stop_reason']}"
                   for r in stops)))
    out.append(f"- loops whose last call still asked for a tool (cap fired): "
               f"**{len(capped)}**"
               + ("" if not capped else " → " + ", ".join(
                   f"Q{r['prompt_id']}/{r['loop']}" for r in capped)))
    out.append(f"- final answers that are a `[RAISED]` cap error: **{len(raised)}**"
               + ("" if not raised else " → " + ", ".join(
                   f"Q{pid}/{arm}" for (pid, arm) in raised)))

    orch0 = [r for r in cs if r["loop"] == "orchestrator" and r["step"] == 0
             and not r["tools_requested"]]
    out.append(f"- orchestrator answered without delegating (0 tools on step 0): "
               f"**{len(orch0)}**"
               + ("" if not orch0 else " → " + ", ".join(
                   f"Q{r['prompt_id']}" for r in orch0)))
    single0 = [r for r in cs if r["loop"] == "single" and r["step"] == 0
               and not r["tools_requested"]]
    out.append(f"- single agent answered with no tool call at all: "
               f"**{len(single0)}**"
               + ("" if not single0 else " → " + ", ".join(
                   f"Q{r['prompt_id']}" for r in single0)))

    # ---- wall clock
    secs = defaultdict(float)
    for r in cs:
        secs[r["arm"]] += r.get("seconds", 0.0)
    section(out, "Wall clock in `messages.create`, by arm", 3)
    for a, v in sorted(secs.items()):
        out.append(f"- `{a}`: {v:,.1f}s across "
                   f"{len([r for r in cs if r['arm'] == a])} calls")

    # ---- final answers verbatim
    section(out, "Final answers, verbatim (no score computed)", 3)
    for pid in pids:
        out.append(f"\n**Q{pid}**\n")
        for arm in ("single", "orchestrator"):
            if (pid, arm) in fin:
                out.append(f"_{arm}:_")
                out.append(fence(fin[(pid, arm)]))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--jsonl", action="append", required=True)
    p.add_argument("--out", required=True)
    args = p.parse_args()

    out = ["# Ch 5 run summary",
           "",
           "Generated from the JSONL by `scripts/ch5_summary.py`. No accuracy or "
           "quality score is computed here; that is Ch 7.",
           "",
           "Prompts:",
           ""]
    # Prompts come from the run script, so the summary cannot drift from it.
    src = open("scripts/ch5_run.py").read()
    block = re.search(r"^PROMPTS = (\{.*?^\})", src, re.S | re.M).group(1)
    for pid, text in sorted(ast.literal_eval(block).items()):
        out.append(f"{pid}. {text}")

    for path in args.jsonl:
        render(path, load(path), out)

    with open(args.out, "w") as f:
        f.write("\n".join(out) + "\n")
    print(f"wrote {args.out}")
