"""Chapter 11 control run. Settles two flags raised against
runs/ch11-pgvector-2026-09-06.{txt,jsonl} on 2026-09-06.

FLAG 1. In the main run, arm C1 (ivfflat) at fixed_250 lost recall@3 from 4/7
to 3/7 and reordered 4 of the 8 questions asked. The diagnosis was that the
harness built the index with lists = max(1, len(chunks) // 10) = 4, a rule of
thumb invented for that harness, while pgvector's guidance is rows / 1000,
which is 1 at 44 rows. With ivfflat.probes defaulting to 1, that index searched
roughly a quarter of the table. This run tests the diagnosis in three cells:

    lists=1, probes=1          one list is the whole table   -> expect identical
    lists=4, probes=1          reproduces the main run       -> expect Q3 lost
    lists=4, probes=4          four probes over four lists   -> expect identical

Two independent fixes and one reproduction. If the middle cell does not
reproduce the main run question for question, the diagnosis is wrong.

FLAG 2. The main run's "float32 -> float4 round trip" check measured the
harness, not pgvector: vectors were written through a text COPY formatted at
six decimals, so the ~4.99e-07 delta is that formatting's half-ulp, and the
1.000e-06 max score deltas are the same thing downstream. This run loads the
identical vectors twice, once through that text path and once through binary
COPY, and measures the round trip over all 44 chunks rather than chunk 0.

Run from the repo root, same working directory as ch4_retrieval.py.
Postgres is expected up on the DSN below with the vector extension available.

    python ch11_ivfflat_control.py

Outputs runs/ch11-ivfflat-control-<date>.txt and .jsonl.
"""
import os
import json
import pathlib
import statistics
import subprocess
import sys
import time
from datetime import datetime, timezone

import numpy as np

import ch4_retrieval as ch4
from ch4_retrieval import (CORPUS, GOLD, QUESTIONS, TESTING, chunk_fixed, embed,
                           heading_breadcrumbs, label_for_offset)

DIM = 384
# Documented default: the throwaway container Ch 11 describes bringing up.
# Override with BOOK_PG_DSN to point at your own Postgres.
DSN = os.environ.get("BOOK_PG_DSN",
                     "postgresql://postgres:ch11@localhost:5433/postgres")
LATENCY_REPS = 20
CONFIG = ("fixed_250", "size=250, overlap=50", lambda t: chunk_fixed(t, 250, 50))

# From runs/ch11-pgvector-2026-09-06.jsonl, fixed_250. The control has to
# reproduce these or the diagnosis does not hold.
MAIN_RUN = {
    "A_recall3": 4, "A_hit1": 2,
    "C1_recall3": 3, "C1_hit1": 2,
    "C1_top5": {  # only the four that diverged from numpy
        2: [6, 5, 4, 15, 14],
        3: [23, 16, 26, 24, 28],
        5: [25, 32, 19, 31, 29],
        7: [37, 22, 36, 20, 28],
    },
}

CELLS = [("lists_1", 1, 1), ("lists_4_probes_1", 4, 1), ("lists_4_probes_4", 4, 4)]


def is_gold(chunk, target, is_section=False):
    if target is None:
        return False
    a, b = target["span"]
    return chunk["start"] < b and chunk["end"] > a


def score(chunks, order, qn):
    g = GOLD[qn]
    gold = [is_gold(chunks[int(ci)], g) for ci in order]
    if g is None:
        return {"scored": False, "hit@1": None, "hit@3": None,
                "top5": [int(c) for c in order]}
    return {"scored": True, "hit@1": gold[0], "hit@3": any(gold[:3]),
            "top5": [int(c) for c in order]}


def rollup(per_q):
    scored = [q for q in per_q if per_q[q]["scored"]]
    return {"recall@3": sum(1 for q in scored if per_q[q]["hit@3"]),
            "hit@1": sum(1 for q in scored if per_q[q]["hit@1"]),
            "of": len(scored)}


def query(cur, table, q_vec, chunks, reps=LATENCY_REPS):
    sql = f"SELECT idx, embedding <=> %s::vector AS d FROM {table} ORDER BY d LIMIT 5"
    out, times = {}, {}
    for qn in sorted(QUESTIONS):
        qv = q_vec[qn].tolist()
        samples = []
        for _ in range(reps):
            t0 = time.perf_counter()
            cur.execute(sql, (qv,))
            rows = cur.fetchall()
            samples.append(time.perf_counter() - t0)
        out[qn] = score(chunks, [r[0] for r in rows], qn)
        out[qn]["scores"] = [round(1.0 - float(r[1]), 9) for r in rows]
        times[qn] = samples
    return out, times


def main():
    import psycopg
    from pgvector.psycopg import register_vector

    text = open(CORPUS, "rb").read().decode("utf-8")
    breadcrumbs = heading_breadcrumbs(text)
    cname, cparams, fn = CONFIG
    chunks = fn(text)
    for i, c in enumerate(chunks):
        c["idx"] = i
        c["label"] = c.get("label") or label_for_offset(breadcrumbs, c["start"])
    vecs = embed([c["text"] for c in chunks])
    assert np.allclose(np.linalg.norm(vecs, axis=1), 1.0, atol=1e-6)

    q_names = sorted(QUESTIONS)
    q_all = embed([QUESTIONS[i] for i in q_names])
    q_vec = {i: q_all[k] for k, i in enumerate(q_names)}

    conn = psycopg.connect(DSN, autocommit=False)
    cur = conn.cursor()
    cur.execute("CREATE EXTENSION IF NOT EXISTS vector")
    conn.commit()
    # Registered before any cursor that reads a vector column is made, because
    # psycopg3 snapshots the adapter map into the cursor at creation. This is
    # the bug the main run hit; recorded here as the shape the code has to have.
    register_vector(conn)
    cur = conn.cursor()

    cur.execute("SELECT version()")
    pg_version = cur.fetchone()[0]
    cur.execute("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
    pgv = cur.fetchone()[0]

    stamp = datetime.now(timezone.utc)
    run_id = f"ch11-ivfflat-control-{stamp.strftime('%Y%m%dT%H%M%SZ')}"
    date = stamp.strftime("%Y-%m-%d")
    try:
        commit = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True,
                                text=True, check=True).stdout.strip()
    except Exception:
        commit = "(unavailable)"

    L, W = [], None
    L.append(f"run_id: {run_id}")
    L.append(f"utc: {stamp.isoformat()}")
    L.append(f"git commit: {commit}")
    L.append(f"config: {cname} ({cparams})   chunks: {len(chunks)}")
    L.append(f"postgres: {pg_version}")
    L.append(f"pgvector: {pgv}   pgvector-python: "
             f"{__import__('pgvector').__version__ if hasattr(__import__('pgvector'), '__version__') else '(unknown)'}")
    L.append(f"embed model: {ch4.EMBED_MODEL}   dim: {DIM}")
    L.append(f"latency reps: {LATENCY_REPS}")
    W = L.append

    # ---------------------------------------------------------- load paths
    load = {}
    for path in ("text6", "binary"):
        table = f"ctl_{path}"
        cur.execute(f"DROP TABLE IF EXISTS {table}")
        cur.execute(f"CREATE TABLE {table} (idx int PRIMARY KEY, embedding vector({DIM}))")
        conn.commit()
        t0 = time.perf_counter()
        if path == "text6":
            # Byte-for-byte the main run's writer, including the six decimals.
            with cur.copy(f"COPY {table} (idx, embedding) FROM STDIN") as cp:
                for i, row in enumerate(vecs):
                    cp.write_row([i, "[" + ",".join(f"{x:.6f}" for x in row) + "]"])
            how = "text COPY, f\"{x:.6f}\""
        else:
            try:
                with cur.copy(f"COPY {table} (idx, embedding) FROM STDIN "
                              f"WITH (FORMAT BINARY)") as cp:
                    cp.set_types(["int4", "vector"])
                    for i, row in enumerate(vecs):
                        cp.write_row([i, row])
                how = "binary COPY, set_types int4/vector"
            except Exception as e:
                conn.rollback()
                cur.execute(f"TRUNCATE {table}")
                cur.executemany(f"INSERT INTO {table} (idx, embedding) VALUES (%s, %s)",
                                [(i, row) for i, row in enumerate(vecs)])
                how = f"executemany parameter binding (binary COPY failed: {e})"
        secs = time.perf_counter() - t0
        cur.execute(f"ANALYZE {table}")
        conn.commit()

        # Round trip over all 44 chunks, not chunk 0.
        cur.execute(f"SELECT idx, embedding FROM {table} ORDER BY idx")
        got = []
        for idx, v in cur.fetchall():
            arr = v.to_numpy() if hasattr(v, "to_numpy") else np.asarray(v)
            got.append(np.asarray(arr, dtype=np.float32))
        got = np.vstack(got)
        delta = float(np.max(np.abs(got - vecs)))
        exact = bool(np.array_equal(got, vecs))
        load[path] = {"table": table, "how": how, "load_seconds": round(secs, 4),
                      "roundtrip_max_abs_delta": delta, "bitwise_identical": exact}
        W("")
        W(f"LOAD PATH: {path}  ({how})")
        W(f"  load seconds: {secs:.4f}")
        W(f"  round trip over all {len(chunks)} vectors: "
          f"max abs delta {delta:.6e}   bitwise identical: {exact}")

    # ------------------------------------------------------- numpy baseline
    base = {}
    base_t = []
    for qn in q_names:
        samples = []
        for _ in range(LATENCY_REPS):
            t0 = time.perf_counter()
            s = vecs @ q_vec[qn]
            order = s.argsort()[::-1][:5]
            samples.append(time.perf_counter() - t0)
        base[qn] = score(chunks, order, qn)
        base[qn]["scores"] = [round(float(s[i]), 9) for i in order]
        base_t += samples
    b_roll = rollup(base)
    W("")
    W("=" * 78)
    W(f"NUMPY BASELINE (arm A, Chapter 4's retrieval): "
      f"recall@3 {b_roll['recall@3']}/{b_roll['of']}   hit@1 {b_roll['hit@1']}/{b_roll['of']}   "
      f"median {statistics.median(base_t) * 1000:.4f} ms")
    W(f"  main run reported recall@3 {MAIN_RUN['A_recall3']}/7 hit@1 {MAIN_RUN['A_hit1']}/7: "
      f"{'MATCH' if (b_roll['recall@3'], b_roll['hit@1']) == (MAIN_RUN['A_recall3'], MAIN_RUN['A_hit1']) else 'MISMATCH'}")

    # ---------------------------------------- seq scan on both load paths
    results = {"load": load, "baseline": {"rollup": b_roll,
                                          "per_question": {str(q): base[q] for q in base}},
               "seq": {}, "cells": {}}
    for path in ("text6", "binary"):
        cur.execute("SET LOCAL enable_seqscan = on")
        per_q, times = query(cur, load[path]["table"], q_vec, chunks)
        roll = rollup(per_q)
        same = sum(1 for q in q_names if per_q[q]["top5"] == base[q]["top5"])
        dmax = max((abs(a - b) for q in q_names
                    for a, b in zip(per_q[q]["scores"], base[q]["scores"])), default=0.0)
        results["seq"][path] = {"rollup": roll, "top5_identical_to_numpy": same,
                                "max_score_delta_vs_numpy": dmax,
                                "per_question": {str(q): per_q[q] for q in per_q},
                                "median_ms": round(statistics.median(
                                    [x for q in times for x in times[q]]) * 1000, 4)}
        W("")
        W(f"SEQ SCAN, no index, load path {path}: "
          f"recall@3 {roll['recall@3']}/{roll['of']}   hit@1 {roll['hit@1']}/{roll['of']}   "
          f"top-5 identical to numpy on {same}/8   max score delta {dmax:.3e}")

    # -------------------------------------------------------- ivfflat cells
    table = load["binary"]["table"]
    W("")
    W("=" * 78)
    W("IVFFLAT CELLS, on the binary load path so the index is the only variable.")
    W("")
    W(f"  {'cell':<20} {'lists':<6} {'probes':<7} {'recall@3':<10} {'hit@1':<7} "
      f"{'top5==numpy':<13} {'planner used index':<19}")
    for cell, lists, probes in CELLS:
        cur.execute("DROP INDEX IF EXISTS ctl_ivfflat")
        conn.commit()
        t0 = time.perf_counter()
        cur.execute(f"CREATE INDEX ctl_ivfflat ON {table} USING ivfflat "
                    f"(embedding vector_cosine_ops) WITH (lists = {lists})")
        build = time.perf_counter() - t0
        cur.execute(f"ANALYZE {table}")
        conn.commit()
        cur.execute(f"SET ivfflat.probes = {probes}")
        # The planner will refuse the index at 44 rows, exactly as in the main
        # run. Forcing it is the only way to observe what the index returns,
        # and that is the point of this control rather than a workaround.
        cur.execute("SET enable_seqscan = off")
        per_q, times = query(cur, table, q_vec, chunks)
        cur.execute(f"EXPLAIN SELECT idx FROM {table} ORDER BY embedding <=> %s::vector LIMIT 5",
                    (q_vec[1].tolist(),))
        plan_forced = [r[0] for r in cur.fetchall()]
        cur.execute("SET enable_seqscan = on")
        cur.execute(f"EXPLAIN SELECT idx FROM {table} ORDER BY embedding <=> %s::vector LIMIT 5",
                    (q_vec[1].tolist(),))
        plan_free = [r[0] for r in cur.fetchall()]
        conn.commit()

        roll = rollup(per_q)
        same = sum(1 for q in q_names if per_q[q]["top5"] == base[q]["top5"])
        diverged = [q for q in q_names if per_q[q]["top5"] != base[q]["top5"]]
        used = any("Index Scan" in ln for ln in plan_free)

        results["cells"][cell] = {
            "lists": lists, "probes": probes, "build_seconds": round(build, 4),
            "rollup": roll, "top5_identical_to_numpy": same,
            "diverged_questions": diverged,
            "planner_chose_index_when_free": used,
            "plan_free": plan_free, "plan_forced": plan_forced,
            "median_ms": round(statistics.median(
                [x for q in times for x in times[q]]) * 1000, 4),
            "per_question": {str(q): per_q[q] for q in per_q},
        }
        r3 = "%d/%d" % (roll["recall@3"], roll["of"])
        h1 = "%d/%d" % (roll["hit@1"], roll["of"])
        W(f"  {cell:<20} {lists:<6} {probes:<7} {r3:<10} {h1:<7} "
          f"{f'{same}/8':<13} {str(used):<19}")

    # ------------------------------------------------- diagnosis check
    W("")
    W("DIAGNOSIS CHECK")
    mid = results["cells"]["lists_4_probes_1"]
    repro_roll = (mid["rollup"]["recall@3"] == MAIN_RUN["C1_recall3"]
                  and mid["rollup"]["hit@1"] == MAIN_RUN["C1_hit1"])
    repro_q = {}
    for qn, top5 in MAIN_RUN["C1_top5"].items():
        got = mid["per_question"][str(qn)]["top5"]
        repro_q[qn] = (got == top5)
        W(f"  Q{qn}  main run C1 {top5}")
        W(f"       control     {got}   {'MATCH' if repro_q[qn] else 'DIFFERS'}")
    unchanged = [q for q in q_names if q not in MAIN_RUN["C1_top5"]
                 and mid["per_question"][str(q)]["top5"] != base[q]["top5"]]
    W(f"  rollup reproduces main run C1 (recall@3 {MAIN_RUN['C1_recall3']}/7, "
      f"hit@1 {MAIN_RUN['C1_hit1']}/7): {'YES' if repro_roll else 'NO'}")
    W(f"  questions the main run left unchanged that moved here: "
      f"{unchanged if unchanged else 'none'}")

    fix1 = results["cells"]["lists_1"]["top5_identical_to_numpy"] == 8
    fix2 = results["cells"]["lists_4_probes_4"]["top5_identical_to_numpy"] == 8
    verdict = repro_roll and all(repro_q.values()) and not unchanged and fix1 and fix2
    W("")
    W(f"  lists=1 returns numpy's ordering on all 8:        {fix1}")
    W(f"  lists=4 probes=4 returns numpy's ordering on all 8: {fix2}")
    W("")
    W(f"  VERDICT: the lists/probes diagnosis is "
      f"{'CONFIRMED' if verdict else 'NOT CONFIRMED — see rows above'}")
    if not verdict:
        W("  The chapter states the mechanism as diagnosis, not as measurement.")

    results["diagnosis"] = {"reproduces_rollup": repro_roll,
                            "reproduces_per_question": {str(k): v for k, v in repro_q.items()},
                            "unexpected_moves": unchanged,
                            "lists_1_matches_numpy": fix1,
                            "lists_4_probes_4_matches_numpy": fix2,
                            "confirmed": verdict}

    W("")
    W("=" * 78)
    W("FLAG 2 READ-OUT")
    W(f"  text COPY at six decimals: max abs delta "
      f"{load['text6']['roundtrip_max_abs_delta']:.6e}   "
      f"bitwise identical {load['text6']['bitwise_identical']}")
    W(f"  binary COPY:               max abs delta "
      f"{load['binary']['roundtrip_max_abs_delta']:.6e}   "
      f"bitwise identical {load['binary']['bitwise_identical']}")
    W(f"  seq-scan score delta vs numpy, text6:  "
      f"{results['seq']['text6']['max_score_delta_vs_numpy']:.3e}")
    W(f"  seq-scan score delta vs numpy, binary: "
      f"{results['seq']['binary']['max_score_delta_vs_numpy']:.3e}")
    W("  If the binary path is bitwise identical and its score delta is 0, the")
    W("  main run's 1.000e-06 deltas are the harness's serialization and not")
    W("  pgvector, and the main artifact's round-trip line is mislabelled.")

    pathlib.Path("runs").mkdir(exist_ok=True)
    out_txt = f"runs/ch11-ivfflat-control-{date}.txt"
    out_jsonl = f"runs/ch11-ivfflat-control-{date}.jsonl"
    pathlib.Path(out_txt).write_text("\n".join(L) + "\n")
    with open(out_jsonl, "w") as f:
        f.write(json.dumps({"run_id": run_id, "kind": "header",
                            "utc": stamp.isoformat(), "commit": commit,
                            "config": cname, "chunks": len(chunks),
                            "postgres": pg_version, "pgvector": pgv,
                            "embed_model": ch4.EMBED_MODEL, "dim": DIM,
                            "settles": ["ch11 flag 1 ivfflat lists/probes",
                                        "ch11 flag 2 round trip label"]}) + "\n")
        f.write(json.dumps({"run_id": run_id, "kind": "control", **results}) + "\n")
    print("\n".join(L))
    print(f"\nwrote {out_txt}\nwrote {out_jsonl}", file=sys.stderr)
    conn.close()


if __name__ == "__main__":
    main()
