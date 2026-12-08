"""Compare a Ch 5 re-embed against the 2026-08-29 retrieval run.

Both artifacts come from scripts/ch4_retrieval.py over corpus/mops.md. The
question is whether a fresh embed reproduces the recorded run before the new
artifact is scored under containment. Compared per (config, question): the
run header's environment fields, the top-5 chunk ids in rank order, every
recorded score, and the hit@1/3/5 flags under the artifact's own gold rule.

No embedding happens here. It reads two .jsonl files.

Usage: python scripts/ch5_reembed_compare.py OLD.jsonl NEW.jsonl
"""
import hashlib
import json
import sys
from datetime import datetime, timezone

HEADER_FIELDS = ["run_id", "utc", "git_commit", "corpus_sha256", "requested_model",
                 "resolved_model_path", "dimension", "python", "machine",
                 "fastembed", "onnxruntime", "numpy", "gold_match_rule"]


def load(path):
    raw = open(path, "rb").read()
    lines = [json.loads(l) for l in raw.decode("utf-8").splitlines() if l.strip()]
    recs = {(r["config"], r["question_number"]): r for r in lines[1:]}
    return raw, lines[0], recs


def main(old_path, new_path):
    old_raw, oh, old = load(old_path)
    new_raw, nh, new = load(new_path)
    print(f"compared at: {datetime.now(timezone.utc).isoformat()}")
    print(f"old: {old_path}  sha256 {hashlib.sha256(old_raw).hexdigest()}")
    print(f"new: {new_path}  sha256 {hashlib.sha256(new_raw).hexdigest()}")
    print()
    print("HEADER")
    for k in HEADER_FIELDS:
        a, b = oh.get(k), nh.get(k)
        mark = "same" if a == b else "DIFF"
        print(f"  {mark:<4}  {k}")
        if a != b:
            print(f"          old: {a}")
            print(f"          new: {b}")
    print()

    keys = list(old)
    assert set(keys) == set(new), "artifacts cover different (config, question) pairs"
    max_dscore, order_diff, flag_diff, set_diff = 0.0, [], [], []
    print("PER QUESTION  (config, Q: top-5 chunk ids old -> new, max |dscore|)")
    for k in keys:
        o, n = old[k], new[k]
        oid = [r["chunk"] for r in o["top5"]]
        nid = [r["chunk"] for r in n["top5"]]
        # scores compared by chunk id, so a reorder does not inflate the delta
        os_ = {r["chunk"]: r["score"] for r in o["top5"]}
        ns_ = {r["chunk"]: r["score"] for r in n["top5"]}
        common = set(os_) & set(ns_)
        d = max((abs(os_[c] - ns_[c]) for c in common), default=0.0)
        max_dscore = max(max_dscore, d)
        same_order = oid == nid
        if not same_order:
            order_diff.append(k)
        if set(oid) != set(nid):
            set_diff.append(k)
        flags_o = [o["results"][h] for h in ("hit@1", "hit@3", "hit@5")]
        flags_n = [n["results"][h] for h in ("hit@1", "hit@3", "hit@5")]
        if flags_o != flags_n:
            flag_diff.append((k, flags_o, flags_n))
        mark = "same" if same_order else "DIFF"
        print(f"  {mark:<4}  {k[0]:<13} Q{k[1]}  {oid} -> {nid}  max|d|={d:.6f}")
        if not same_order:
            for ro, rn in zip(o["top5"], n["top5"]):
                print(f"          r{ro['rank']}  old c{ro['chunk']:<3} {ro['score']:.6f}"
                      f"   new c{rn['chunk']:<3} {rn['score']:.6f}")
    print()
    print("SUMMARY")
    print(f"  pairs compared: {len(keys)}")
    print(f"  top-5 order identical: {len(keys) - len(order_diff)}/{len(keys)}")
    print(f"  top-5 set identical:   {len(keys) - len(set_diff)}/{len(keys)}")
    print(f"  max |score delta| on shared chunks: {max_dscore:.6f}")
    print(f"  hit@1/3/5 flags identical: {len(keys) - len(flag_diff)}/{len(keys)}")
    for k, a, b in flag_diff:
        print(f"    {k[0]} Q{k[1]}  hit@1/3/5 old {a} new {b}")
    match = not order_diff and not flag_diff
    print(f"  REPRODUCES 2026-08-29: {'YES' if match else 'NO'}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
