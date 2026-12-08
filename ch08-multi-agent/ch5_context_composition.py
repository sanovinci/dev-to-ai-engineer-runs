"""
Ch 5 fallback measurement: what the context is MADE OF at each turn.

The Ch 5 run's peak context is ~2k tokens against a 200k window, so
"one context stopped holding" is not what happens at this scale. The
threshold is structural, not absolute. This script measures the structure:
how many tokens each component of the payload costs, by differencing
count_tokens over incrementally larger payloads.

No messages.create calls. count_tokens only.

Usage:
    python scripts/ch5_context_composition.py --model claude-opus-4-6 \
        --out runs/ch5-context-composition.txt
"""

import argparse
import json
import sys

sys.path.insert(0, "scripts")
from ch5_run import (  # noqa: E402  reuse the exact objects the run used
    CHUNKS, ORCH_SYSTEM, ORCH_TOOLS, PROMPTS, SINGLE_TOOLS, T_CALC,
    T_LOOKUP, T_SEARCH, WORKERS, client, lookup_stock, search_docs,
)

MINIMAL = [{"role": "user", "content": "x"}]


def count(model, messages, tools=None, system=None):
    kw = {"model": model, "messages": messages}
    if tools:
        kw["tools"] = tools
    if system:
        kw["system"] = system
    return client.messages.count_tokens(**kw).input_tokens


def main(model, out_path):
    L = []
    def p(s=""):
        print(s)
        L.append(s)

    p(f"Ch 5 context composition — count_tokens only, model {model}")
    p("=" * 74)
    p()
    p("Method: token cost of each component, by differencing count_tokens over")
    p("incrementally larger payloads. Floor is a one-character user message with")
    p("no tools and no system prompt.")
    p()

    floor = count(model, MINIMAL)
    p(f"floor (1-char message, no tools, no system) : {floor:5d} tokens")
    p()

    # The chapter's threshold rests on this number, so it is measured here in
    # the artifact rather than asserted. One tool, empty schema, differenced
    # against a payload with no `tools` key at all.
    p("--- the fixed cost of passing `tools` at all ---")
    tiny = {"name": "n", "description": "d",
            "input_schema": {"type": "object", "properties": {}}}
    tiny_n = count(model, MINIMAL, tools=[tiny])
    p(f"{'no tools key at all':40} {floor:5d} tokens")
    p(f"{'one minimal tool, empty schema':40} {tiny_n:5d} tokens")
    p(f"{'-> fixed cost of tool use':40} {tiny_n - floor:5d} tokens")
    p("   (schema JSON above is: "
      + json.dumps(tiny, separators=(",", ":")) + ")")
    p()

    p("--- cumulative cost as real tools are added, in this order ---")
    p("NOTE: these are order-dependent CUMULATIVE increments, not the standalone")
    p("cost of each tool. Adding the same tool in a different position gives a")
    p("different increment.")
    prev = tiny_n
    for label, tool in [("+ T_SEARCH", T_SEARCH), ("+ T_CALC", T_CALC),
                        ("+ T_LOOKUP", T_LOOKUP)]:
        cur = count(model, MINIMAL,
                    tools=[T_SEARCH, T_CALC, T_LOOKUP][:["+ T_SEARCH", "+ T_CALC",
                                                        "+ T_LOOKUP"].index(label) + 1])
        p(f"{label:40} {cur:5d} tokens   (+{cur - prev} on the previous line)")
        prev = cur
    p()

    p("--- tool schemas (the fixed cost of having tools at all) ---")
    for label, tools in [
        ("T_LOOKUP alone", [T_LOOKUP]),
        ("T_CALC alone", [T_CALC]),
        ("T_SEARCH alone", [T_SEARCH]),
        ("single arm  [lookup, calc, search]", SINGLE_TOOLS),
        ("orchestrator [ask_inventory, ask_docs]", ORCH_TOOLS),
        ("worker:inventory [lookup, calc]", WORKERS["inventory"]["tools"]),
        ("worker:docs [search]", WORKERS["docs"]["tools"]),
    ]:
        n = count(model, MINIMAL, tools=tools)
        p(f"{label:40} {n - floor:5d} tokens")
    p()

    p("--- system prompts ---")
    for label, sysp in [
        ("single arm (none)", None),
        ("orchestrator", ORCH_SYSTEM),
        ("worker:inventory", WORKERS["inventory"]["system"]),
        ("worker:docs", WORKERS["docs"]["system"]),
    ]:
        if sysp is None:
            p(f"{label:40} {0:5d} tokens")
            continue
        n = count(model, MINIMAL, system=sysp)
        p(f"{label:40} {n - floor:5d} tokens")
    p()

    p("--- the questions themselves ---")
    for pid, q in PROMPTS.items():
        n = count(model, [{"role": "user", "content": q}])
        p(f"Q{pid:<3} {n - floor + 1:5d} tokens   {q[:52]}")
    p()

    p("--- tool RESULTS: what one call injects into the history ---")
    p("search_docs returns the top-3 chunk texts joined by a separator.")
    p()
    p(f"{'question':6} {'chars':>7} {'tokens':>7}   (search_docs result)")
    sd_tok, sd_chr = [], []
    for pid, q in PROMPTS.items():
        r = search_docs(q)
        n = count(model, [{"role": "user", "content": r}]) - floor + 1
        sd_tok.append(n)
        sd_chr.append(len(r))
        p(f"Q{pid:<5} {len(r):7d} {n:7d}")
    p(f"{'mean':6} {sum(sd_chr) / len(sd_chr):7.0f} {sum(sd_tok) / len(sd_tok):7.0f}")
    p()
    p(f"{'query':22} {'chars':>7} {'tokens':>7}   (lookup_stock result)")
    for qy in ["headset", "webcam", "mice", "mouse", "line card", "CR-9000"]:
        r = lookup_stock(qy)
        n = count(model, [{"role": "user", "content": r}]) - floor + 1
        p(f"{qy:22} {len(r):7d} {n:7d}")
    p()

    p("--- chunk sizing (chunk_fixed 500/50, the Ch 4 chunker) ---")
    ln = [len(c["text"]) for c in CHUNKS]
    p(f"chunks: {len(CHUNKS)}   mean {sum(ln) / len(ln):.0f}c   "
      f"min {min(ln)}c   max {max(ln)}c")
    p(f"top-3 raw chars per search_docs call: {sum(sd_chr) / len(sd_chr):.0f} mean, "
      f"{min(sd_chr)}–{max(sd_chr)} range")
    p()

    p("--- share of a first-call payload, single arm ---")
    tools_n = count(model, MINIMAL, tools=SINGLE_TOOLS) - floor
    p(f"{'component':34} {'tokens':>7} {'share':>7}")
    for pid, q in PROMPTS.items():
        qn = count(model, [{"role": "user", "content": q}]) - floor + 1
        total = count(model, [{"role": "user", "content": q}], tools=SINGLE_TOOLS)
        p(f"Q{pid} total step-0 payload{'':13} {total:7d}")
        p(f"    tool schemas{'':22} {tools_n:7d} {tools_n / total * 100:6.1f}%")
        p(f"    the question{'':22} {qn:7d} {qn / total * 100:6.1f}%")
        rest = total - tools_n - qn
        p(f"    envelope / fixed overhead{'':9} {rest:7d} {rest / total * 100:6.1f}%")
    p()

    with open(out_path, "w") as f:
        f.write("\n".join(L) + "\n")
    print(f"\nwrote {out_path}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    main(a.model, a.out)
