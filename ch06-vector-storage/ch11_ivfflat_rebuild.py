"""Chapter 11 follow-up. Separates the two variables the ivfflat control
changed at once.

runs/ch11-ivfflat-control-2026-09-06.txt returned NOT CONFIRMED: the
lists=4, probes=1 cell did not reproduce the main run's arm C1. It differed in
two ways from that arm at the same time, so the non-reproduction cannot be
attributed from that artifact alone:

  1. the load path, text COPY at six decimals in the main run vs binary COPY
     in the control, and
  2. the index itself, which was dropped and rebuilt.

This run holds the load path fixed and rebuilds the index REPS times on each
of the two tables the control left behind, with lists=4 and probes=1 in every
build. Nothing else varies within a table.

  If the orderings are stable across rebuilds on ctl_text6 and reproduce the
  main run, the load path explains it.
  If the orderings vary across rebuilds of the same table, the index build is
  not deterministic and the main run's C1 is one sample rather than a property
  of lists=4.

No recall claim is made for ivfflat at this scale either way. This settles
attribution, not quality.

    python ch11_ivfflat_rebuild.py
"""
import os
import json
import pathlib
import subprocess
import sys
from collections import Counter
from datetime import datetime, timezone

import numpy as np

import ch4_retrieval as ch4
from ch4_retrieval import CORPUS, GOLD, QUESTIONS, chunk_fixed, embed

# Documented default: the throwaway container Ch 11 describes bringing up.
# Override with BOOK_PG_DSN to point at your own Postgres.
DSN = os.environ.get("BOOK_PG_DSN",
                     "postgresql://postgres:ch11@localhost:5433/postgres")
REPS = 5
LISTS, PROBES = 4, 1

# runs/ch11-pgvector-2026-09-06.jsonl, fixed_250, arm C1.
MAIN_C1_TOP5 = {2: [6, 5, 4, 15, 14], 3: [23, 16, 26, 24, 28],
                5: [25, 32, 19, 31, 29], 7: [37, 22, 36, 20, 28]}
MAIN_C1_ROLLUP = {"recall@3": 3, "hit@1": 2}


def is_gold(chunk, target):
    if target is None:
        return False
    a, b = target["span"]
    return chunk["start"] < b and chunk["end"] > a


def score(chunks, order, qn):
    g = GOLD[qn]
    gold = [is_gold(chunks[int(ci)], g) for ci in order]
    if g is None:
        return {"scored": False, "top5": [int(c) for c in order]}
    return {"scored": True, "hit@1": gold[0], "hit@3": any(gold[:3]),
            "top5": [int(c) for c in order]}


def rollup(per_q):
    s = [q for q in per_q if per_q[q]["scored"]]
    return {"recall@3": sum(1 for q in s if per_q[q]["hit@3"]),
            "hit@1": sum(1 for q in s if per_q[q]["hit@1"]), "of": len(s)}


def main():
    import psycopg
    from pgvector.psycopg import register_vector

    text = open(CORPUS, "rb").read().decode("utf-8")
    chunks = chunk_fixed(text, 250, 50)
    vecs = embed([c["text"] for c in chunks])
    q_names = sorted(QUESTIONS)
    q_all = embed([QUESTIONS[i] for i in q_names])
    q_vec = {i: q_all[k] for k, i in enumerate(q_names)}

    base = {}
    for qn in q_names:
        s = vecs @ q_vec[qn]
        base[qn] = score(chunks, s.argsort()[::-1][:5], qn)

    conn = psycopg.connect(DSN, autocommit=False)
    cur = conn.cursor()
    cur.execute("CREATE EXTENSION IF NOT EXISTS vector")
    conn.commit()
    register_vector(conn)
    cur = conn.cursor()
    cur.execute("SELECT version()")
    pg_version = cur.fetchone()[0]

    stamp = datetime.now(timezone.utc)
    run_id = f"ch11-ivfflat-rebuild-{stamp.strftime('%Y%m%dT%H%M%SZ')}"
    date = stamp.strftime("%Y-%m-%d")
    try:
        commit = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True,
                                text=True, check=True).stdout.strip()
    except Exception:
        commit = "(unavailable)"

    L = [f"run_id: {run_id}", f"utc: {stamp.isoformat()}",
         f"git commit: {commit}", f"postgres: {pg_version}",
         f"config: fixed_250, 44 chunks   lists={LISTS} probes={PROBES}   "
         f"rebuilds per table: {REPS}",
         "",
         "Same table, same rows, same lists, same probes. Only the CREATE INDEX",
         "is repeated. enable_seqscan is off for every cell, as in the control.",
         "=" * 78]
    W = L.append

    sql = "SELECT idx, embedding <=> %s::vector AS d FROM {t} ORDER BY d LIMIT 5"
    results = {}
    for table in ("ctl_text6", "ctl_binary"):
        cur.execute(f"SELECT count(*) FROM {table}")
        assert cur.fetchone()[0] == len(chunks)
        builds = []
        W("")
        W(f"TABLE {table}")
        for rep in range(1, REPS + 1):
            cur.execute("DROP INDEX IF EXISTS rb_ivfflat")
            conn.commit()
            cur.execute(f"CREATE INDEX rb_ivfflat ON {table} USING ivfflat "
                        f"(embedding vector_cosine_ops) WITH (lists = {LISTS})")
            cur.execute(f"ANALYZE {table}")
            conn.commit()
            cur.execute(f"SET ivfflat.probes = {PROBES}")
            cur.execute("SET enable_seqscan = off")
            per_q = {}
            for qn in q_names:
                cur.execute(sql.format(t=table), (q_vec[qn].tolist(),))
                per_q[qn] = score(chunks, [r[0] for r in cur.fetchall()], qn)
            cur.execute("SET enable_seqscan = on")
            conn.commit()
            roll = rollup(per_q)
            same_numpy = sum(1 for q in q_names if per_q[q]["top5"] == base[q]["top5"])
            repro = all(per_q[qn]["top5"] == t5 for qn, t5 in MAIN_C1_TOP5.items()) \
                and roll["recall@3"] == MAIN_C1_ROLLUP["recall@3"] \
                and roll["hit@1"] == MAIN_C1_ROLLUP["hit@1"]
            sig = json.dumps({str(q): per_q[q]["top5"] for q in q_names}, sort_keys=True)
            builds.append({"rep": rep, "rollup": roll, "top5_same_as_numpy": same_numpy,
                           "reproduces_main_C1": repro, "signature": sig,
                           "per_question": {str(q): per_q[q] for q in q_names}})
            W(f"  build {rep}: recall@3 {roll['recall@3']}/{roll['of']}  "
              f"hit@1 {roll['hit@1']}/{roll['of']}  top5==numpy {same_numpy}/8  "
              f"reproduces main-run C1: {repro}")
            for qn in q_names:
                if per_q[qn]["top5"] != base[qn]["top5"]:
                    W(f"      Q{qn} {per_q[qn]['top5']}   numpy {base[qn]['top5']}")
        sigs = Counter(b["signature"] for b in builds)
        rec = Counter(b["rollup"]["recall@3"] for b in builds)
        W(f"  distinct orderings across {REPS} rebuilds: {len(sigs)}")
        W(f"  recall@3 values observed: "
          f"{', '.join(f'{k}/7 x{v}' for k, v in sorted(rec.items()))}")
        W(f"  builds reproducing main-run C1: "
          f"{sum(1 for b in builds if b['reproduces_main_C1'])}/{REPS}")
        results[table] = {"builds": builds, "distinct_orderings": len(sigs),
                          "recall_counts": {str(k): v for k, v in rec.items()},
                          "reproduced": sum(1 for b in builds if b["reproduces_main_C1"])}
        cur.execute("DROP INDEX IF EXISTS rb_ivfflat")
        conn.commit()

    W("")
    W("=" * 78)
    W("ATTRIBUTION")
    t6, bn = results["ctl_text6"], results["ctl_binary"]
    unstable = t6["distinct_orderings"] > 1 or bn["distinct_orderings"] > 1
    W(f"  ctl_text6  distinct orderings over {REPS} rebuilds: {t6['distinct_orderings']}")
    W(f"  ctl_binary distinct orderings over {REPS} rebuilds: {bn['distinct_orderings']}")
    if unstable:
        W("  The index build is NOT deterministic at lists=4 on 44 rows. The main")
        W("  run's C1 is one sample of a distribution, not a property of lists=4,")
        W("  and the control's non-reproduction is explained without reference to")
        W("  the load path.")
    else:
        W("  Rebuilds are stable within a table, so the load path is the remaining")
        W("  candidate for the control's non-reproduction.")
    W(f"  main-run C1 reproduced on ctl_text6 in {t6['reproduced']}/{REPS} builds, "
      f"on ctl_binary in {bn['reproduced']}/{REPS}")

    pathlib.Path("runs").mkdir(exist_ok=True)
    out_txt = f"runs/ch11-ivfflat-rebuild-{date}.txt"
    out_jsonl = f"runs/ch11-ivfflat-rebuild-{date}.jsonl"
    pathlib.Path(out_txt).write_text("\n".join(L) + "\n")
    with open(out_jsonl, "w") as f:
        f.write(json.dumps({"run_id": run_id, "kind": "header", "commit": commit,
                            "utc": stamp.isoformat(), "postgres": pg_version,
                            "lists": LISTS, "probes": PROBES, "reps": REPS,
                            "settles": "attribution of the ivfflat control's "
                                       "non-reproduction"}) + "\n")
        f.write(json.dumps({"run_id": run_id, "kind": "rebuild",
                            "numpy_baseline": {str(q): base[q] for q in base},
                            "results": results}) + "\n")
    print("\n".join(L))
    print(f"\nwrote {out_txt}\nwrote {out_jsonl}", file=sys.stderr)
    conn.close()


if __name__ == "__main__":
    main()
