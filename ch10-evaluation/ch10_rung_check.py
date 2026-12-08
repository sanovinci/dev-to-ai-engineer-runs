"""Ch 10 exercise check: which rungs move between chunk_fixed 500 and 1000.

Chapter 10's exercise asks the reader to score three rungs at two chunk sizes
and says which should move. No run in this book implemented the exercise, so
this recomputes what it can from the Chapter 5 retrieval record, without
re-embedding anything:

  R1  the printed r1_structural rule: k chunks came back, none empty;
  R2  the printed r2_recall rule: some top-3 chunk has
      start <= gold_offset < end, with gold_offset the gold span's start;
  R3  NOT run. r3_content is the reader's to write. What this prints for it is
      only whether the phrase that distinguishes the correct line card
      procedure (MOP-021's "do not reseat") is present in Q8's recorded top-3
      text. That is an input R3 would read, not R3's result.

No API key, no network, no model. Reads runs/ch4-retrieval-2026-08-29.jsonl.

Usage:
    python scripts/ch10_rung_check.py
"""

import json
from datetime import date

RECORD = "runs/ch4-retrieval-2026-08-29.jsonl"
PHRASE = "do not reseat"


def main():
    lines = []

    def w(s=""):
        print(s)
        lines.append(s)

    rows = [json.loads(l) for l in open(RECORD) if l.strip()]
    header, rows = rows[0], rows[1:]
    w("Ch 10 exercise check: R1 and R2 recomputed from the Ch 5 record")
    w("=" * 74)
    w(f"record     : {RECORD} (run_id {header['run_id']})")
    w(f"embedder   : {header['requested_model']}, corpus sha256 "
      f"{header['corpus_sha256'][:16]}...")
    w("")
    for cfg in ("fixed_500", "fixed_1000"):
        r1 = r2 = n = 0
        per_q = []
        q8 = None
        for r in rows:
            if r["config"] != cfg:
                continue
            top = r["top5"][:3]
            r1 += int(len(top) == 3 and all(c["text"].strip() for c in top))
            if r["gold"]:
                n += 1
                off = r["gold"]["span"][0]
                hit = any(c["start"] <= off < c["end"] for c in top)
                r2 += int(hit)
                per_q.append(f"Q{r['question_number']}:{'Y' if hit else 'n'}")
            else:
                per_q.append(f"Q{r['question_number']}:no-gold")
            if r["question_number"] == 8:
                q8 = (any(PHRASE in c["text"].lower() for c in top),
                      [(c["start"], c["end"]) for c in top])
        w(f"{cfg:11} R1 {r1}/8   R2 {r2}/{n}   {' '.join(per_q)}")
        w(f"{'':11} Q8 top-3 spans {q8[1]}; '{PHRASE}' in top-3 text: {q8[0]}")
    w("")
    w("R3 was not run. The Q8 line above is an input R3 would read, not its result.")

    out = f"runs/ch10-rung-check-{date.today().isoformat()}.txt"
    with open(out, "w") as f:
        f.write("\n".join(lines) + "\n")
    print(f"\nwrote {out}")


if __name__ == "__main__":
    main()
