"""Chapter 11 run. Implements docs/ch11-run-spec.md rev 1.

Question the run answers: what changes when the index outlives the process,
and does an index do anything measurable on this corpus.

Design rule: the chunkers, the embedder and the gold set are IMPORTED from
ch4_retrieval, not copied. Identity with Chapter 4 is enforced by the import,
not by a diff. The scorer here is a reimplementation, so arm A exists purely
to validate it: if arm A does not reproduce Chapter 4's published recall@3 of
4/7, 4/7, 7/7, 4/7, 5/7 and hit@1 of 2/7, 3/7, 4/7, 2/7, 1/7, the scorer is
wrong and every other arm in this run is uninterpretable.

Run from the repo root, same working directory as ch4_retrieval.py, because
that module opens corpus/mops.md by relative path at call time.

Postgres:
    docker run -d --name ch11-pg -e POSTGRES_PASSWORD=ch11 \
        -p 5433:5432 pgvector/pgvector:pg17

    Port 5433 deliberately, so a local Postgres on 5432 is not touched.

Usage:
    python ch11_pgvector.py --verify            # offline checks, no Postgres
    python ch11_pgvector.py                     # arms A, B, C1, C2
    python ch11_pgvector.py --planner-probe     # adds arm D, see below

Outputs runs/ch11-pgvector-<date>.txt and runs/ch11-pgvector-<date>.jsonl.
"""
import argparse
import hashlib
import os
import json
import platform
import statistics
import subprocess
import sys
import time
from datetime import datetime, timezone

import numpy as np

# ------------------------------------------------------------------ §1 import
# Chapter 4's chunkers, embedder, corpus path, questions and gold set. Importing
# ch4_retrieval loads the fastembed model at module level, which is wanted here.
# Its main() is guarded, so nothing from Chapter 4's run executes.

import ch4_retrieval as ch4
from ch4_retrieval import (CONFIGS, CORPUS, GOLD, QUESTIONS, REQUIRED_STRINGS,
                           TESTING, embed, heading_breadcrumbs, label_for_offset,
                           preview)

# Chapter 4's published table, used as the control on arm A.
CH4_PUBLISHED = {
    "fixed_250":    {"chunks": 44, "recall@3": 4, "hit@1": 2},
    "fixed_500":    {"chunks": 20, "recall@3": 4, "hit@1": 3},
    "fixed_1000":   {"chunks": 10, "recall@3": 7, "hit@1": 4},
    "section":      {"chunks": 30, "recall@3": 4, "hit@1": 2},
    "section_path": {"chunks": 30, "recall@3": 5, "hit@1": 1},
}

DIM = 384
# Documented default: the throwaway container Ch 11 describes bringing up.
# Override with BOOK_PG_DSN to point at your own Postgres.
DSN = os.environ.get("BOOK_PG_DSN",
                     "postgresql://postgres:ch11@localhost:5433/postgres")
LATENCY_REPS = 20

# pgvector operators. All three are recorded because the ordering they produce
# is only guaranteed to agree while the vectors are unit norm, which is an
# assertion in Chapter 4's embed block and is re-asserted here.
OPERATORS = {
    "cosine":        ("<=>", "vector_cosine_ops"),
    "inner_product": ("<#>", "vector_ip_ops"),
    "l2":            ("<->", "vector_l2_ops"),
}

# ------------------------------------------------------------------ §2 scorer
# Reimplemented from ch4_retrieval.main(), which holds this logic inside the
# function rather than exposing it. Validated by arm A against CH4_PUBLISHED.


def is_gold(chunk, target, is_section):
    if target is None:
        return False
    if is_section:
        return chunk["start"] == target["section"]
    a, b = target["span"]
    return chunk["start"] < b and chunk["end"] > a


def score_ranking(chunks, order, qn, is_section):
    """order: chunk indices, best first. Returns the per-question record."""
    g = GOLD[qn]
    rows = [{"rank": r, "chunk": int(ci), "gold": is_gold(chunks[int(ci)], g, is_section)}
            for r, ci in enumerate(order, 1)]
    if g is None:
        return {"scored": False, "hit@1": None, "hit@3": None, "top5": [r["chunk"] for r in rows]}
    return {
        "scored": True,
        "hit@1": rows[0]["gold"],
        "hit@3": any(r["gold"] for r in rows[:3]),
        "top5": [r["chunk"] for r in rows],
    }


# ------------------------------------------------------------------- §3 arms


def arm_numpy(vecs, q_vec, chunks, is_section):
    """Chapter 4's §3, unchanged: a dot product over a list of vectors."""
    out, timings = {}, {}
    for qn in sorted(QUESTIONS):
        qv = q_vec[qn]
        samples = []
        for _ in range(LATENCY_REPS):
            t0 = time.perf_counter()
            scores = vecs @ qv
            order = scores.argsort()[::-1][:5]
            samples.append(time.perf_counter() - t0)
        out[qn] = score_ranking(chunks, order, qn, is_section)
        out[qn]["scores"] = [round(float(scores[i]), 6) for i in order]
        timings[qn] = samples
    return out, timings


def arm_pg(cur, table, q_vec, chunks, is_section, op="<=>"):
    """One SELECT per question. Same k, same ordering semantics, different engine.

    Similarity is reported as the numpy-comparable quantity for each operator,
    so the score columns can be diffed against arm A directly:
      <=> cosine distance      -> 1 - d
      <#> negative inner prod  -> -d
      <-> L2 distance          -> 1 - d*d/2   (unit vectors only)
    """
    out, timings = {}, {}
    sql = f"SELECT idx, embedding {op} %s::vector AS d FROM {table} ORDER BY d LIMIT 5"
    for qn in sorted(QUESTIONS):
        qv = q_vec[qn].tolist()
        samples = []
        for _ in range(LATENCY_REPS):
            t0 = time.perf_counter()
            cur.execute(sql, (qv,))
            rows = cur.fetchall()
            samples.append(time.perf_counter() - t0)
        order = [r[0] for r in rows]
        ds = [float(r[1]) for r in rows]
        if op == "<=>":
            sims = [1.0 - d for d in ds]
        elif op == "<#>":
            sims = [-d for d in ds]
        else:
            sims = [1.0 - (d * d) / 2.0 for d in ds]
        out[qn] = score_ranking(chunks, order, qn, is_section)
        out[qn]["scores"] = [round(s, 6) for s in sims]
        timings[qn] = samples
    return out, timings


def explain(cur, table, qv, op="<=>", force_index=False):
    """Verbatim EXPLAIN output, and the scan node the planner chose.

    force_index runs the same query with enable_seqscan off. If the planner
    refuses an index on its own, that is the finding; what the index costs when
    forced is the number that makes the finding actionable rather than a shrug.
    """
    if force_index:
        cur.execute("SET LOCAL enable_seqscan = off")
    cur.execute(
        f"EXPLAIN (ANALYZE, BUFFERS, TIMING) "
        f"SELECT idx FROM {table} ORDER BY embedding {op} %s::vector LIMIT 5",
        (qv.tolist(),))
    lines = [r[0] for r in cur.fetchall()]
    node = "unknown"
    for ln in lines:
        s = ln.strip()
        if s.startswith("->") or s.startswith("Seq Scan") or s.startswith("Index Scan"):
            node = s.lstrip("-> ").split("  ")[0]
            break
    if force_index:
        cur.execute("SET LOCAL enable_seqscan = on")
    return {"plan": lines, "scan_node": node,
            "used_index": "Index Scan" in " ".join(lines)}


# --------------------------------------------------------------- §4 arm D


PROBE_DEFAULT_SIZES = (1_000, 10_000, 100_000)


def planner_probe(conn, sizes=PROBE_DEFAULT_SIZES, seed=11, keep=False):
    """Optional. Finds the row count at which the planner starts choosing the
    index, using RANDOM unit vectors.

    This measures Postgres, not retrieval. No recall number is computed here and
    none can be: random vectors are not a corpus. It exists because "the index
    does nothing on 44 rows" is only useful to a reader who knows roughly where
    that stops being true, and manufacturing a real corpus of a million chunks
    to find out would be manufacturing the need this chapter argues against.

    Sizes are cumulative and rows are only ever appended, so running
    --probe-sizes 1000000 --probe-keep after a default run extends the existing
    table rather than rebuilding it. 1M is opt-in because the hnsw build at
    384 dimensions is the one step in this harness that can run for tens of
    minutes.

    Both index types are built at every scale. Their build costs differ by
    roughly an order of magnitude, and build cost is the ops burden this
    chapter is about.
    """
    rng = np.random.default_rng(seed)
    results = []
    cur = conn.cursor()
    cur.execute("SHOW maintenance_work_mem")
    mwm = cur.fetchone()[0]
    cur.execute("SELECT to_regclass('probe')")
    exists = cur.fetchone()[0] is not None
    if not exists:
        cur.execute(f"CREATE TABLE probe (idx bigserial PRIMARY KEY, "
                    f"embedding vector({DIM}))")
        conn.commit()
    cur.execute("SELECT count(*) FROM probe")
    inserted = cur.fetchone()[0]
    print(f"  probe starting at {inserted} existing rows, "
          f"maintenance_work_mem={mwm}", file=sys.stderr)

    for n in sizes:
        if n <= inserted:
            print(f"  probe {n:>9} rows already present, skipping insert",
                  file=sys.stderr)
        t_scale = time.perf_counter()
        batch, step = n - inserted, 10_000
        while batch > 0:
            m = min(step, batch)
            v = rng.normal(size=(m, DIM)).astype(np.float32)
            v /= np.linalg.norm(v, axis=1, keepdims=True)
            with cur.copy("COPY probe (embedding) FROM STDIN") as cp:
                for row in v:
                    cp.write_row(["[" + ",".join(f"{x:.6f}" for x in row) + "]"])
            batch -= m
            conn.commit()
        inserted = max(inserted, n)
        t_insert = time.perf_counter() - t_scale

        q = rng.normal(size=DIM).astype(np.float32)
        q /= np.linalg.norm(q)
        cur.execute("SELECT pg_relation_size('probe')")
        tbl_bytes = cur.fetchone()[0]

        scale = {"rows": n, "insert_seconds": round(t_insert, 2),
                 "table_bytes": tbl_bytes, "indexes": {}}

        for kind in ("ivfflat", "hnsw"):
            iname = f"probe_{kind}"
            cur.execute(f"DROP INDEX IF EXISTS {iname}")
            conn.commit()
            if kind == "ivfflat":
                lists = max(1, min(2000, n // 1000))
                stmt = (f"CREATE INDEX {iname} ON probe USING ivfflat "
                        f"(embedding vector_cosine_ops) WITH (lists = {lists})")
            else:
                lists = None
                stmt = (f"CREATE INDEX {iname} ON probe USING hnsw "
                        f"(embedding vector_cosine_ops)")
            t0 = time.perf_counter()
            cur.execute(stmt)
            conn.commit()
            build = time.perf_counter() - t0
            cur.execute("ANALYZE probe")
            conn.commit()
            cur.execute(f"SELECT pg_relation_size('{iname}')")
            isize = cur.fetchone()[0]
            free = explain(cur, "probe", q)
            forced = explain(cur, "probe", q, force_index=True)
            scale["indexes"][kind] = {
                "lists": lists, "build_seconds": round(build, 2),
                "index_bytes": isize,
                "planner_chose_index": free["used_index"],
                "scan_node_free": free["scan_node"],
                "scan_node_forced": forced["scan_node"],
                "plan_free": free["plan"], "plan_forced": forced["plan"],
            }
            cur.execute(f"DROP INDEX IF EXISTS {iname}")
            conn.commit()
            print(f"  probe {n:>9} rows  {kind:<8} build={build:>8.2f}s  "
                  f"index={isize:>12}B  planner_chose_index={free['used_index']}",
                  file=sys.stderr)

        scale["scale_wall_seconds"] = round(time.perf_counter() - t_scale, 2)
        results.append(scale)
        print(f"  probe {n:>9} rows  scale wall clock "
              f"{scale['scale_wall_seconds']}s", file=sys.stderr)

    if not keep:
        cur.execute("DROP TABLE IF EXISTS probe")
        conn.commit()
    return {"maintenance_work_mem": mwm, "seed": seed, "kept": keep,
            "scales": results}


# ------------------------------------------------------------------- §5 verify


def verify_offline():
    """Real checks, offline. Named for what it does rather than for what would
    be reassuring: this imports Chapter 4 and re-derives its chunk counts. It
    does not touch Postgres and cannot catch a Postgres problem.
    """
    text = open(CORPUS, "rb").read().decode("utf-8")
    ok = True
    for name, params, fn in CONFIGS:
        n = len(fn(text))
        want = CH4_PUBLISHED[name]["chunks"]
        good = n == want
        ok &= good
        print(f"  {name:<14} chunks {n:>3}  expected {want:>3}  {'OK' if good else 'MISMATCH'}")
    v = embed(["unit norm probe"])
    norm = float(np.linalg.norm(v[0]))
    print(f"  embed dim {v.shape[1]} (expected {DIM})   unit norm {norm:.8f}")
    ok &= v.shape[1] == DIM and abs(norm - 1.0) < 1e-6
    print("  verify:", "PASS" if ok else "FAIL")
    return ok


# --------------------------------------------------------------------- §6 run


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("--planner-probe", action="store_true",
                    help="arm D. Defaults to 1k/10k/100k rows.")
    ap.add_argument("--probe-sizes", type=int, nargs="+", default=None,
                    help="override arm D scales. 1000000 is opt-in and slow.")
    ap.add_argument("--probe-keep", action="store_true",
                    help="leave the probe table in place so a later, larger "
                         "run appends rather than rebuilds.")
    ap.add_argument("--dsn", default=DSN)
    args = ap.parse_args()

    if args.verify:
        sys.exit(0 if verify_offline() else 1)

    import psycopg
    from pgvector.psycopg import register_vector

    t_wall = time.perf_counter()
    raw = open(CORPUS, "rb").read()
    text = raw.decode("utf-8")
    sha = hashlib.sha256(raw).hexdigest()
    breadcrumbs = heading_breadcrumbs(text)

    q_names = sorted(QUESTIONS)
    q_all = embed([QUESTIONS[i] for i in q_names])
    q_vec = {i: q_all[k] for k, i in enumerate(q_names)}
    assert np.allclose(np.linalg.norm(q_all, axis=1), 1.0, atol=1e-6)

    conn = psycopg.connect(args.dsn, autocommit=False)
    cur = conn.cursor()
    cur.execute("CREATE EXTENSION IF NOT EXISTS vector")
    conn.commit()
    # register_vector has to happen before the cursor that reads vectors is
    # made. psycopg3 snapshots the connection's adapter map into the cursor at
    # cursor creation, so a cursor older than the registration keeps returning
    # vector columns as raw text. Registering here and re-making the cursor is
    # the whole fix; doing it later, per table, registers on the connection and
    # changes nothing for a cursor that already exists.
    register_vector(conn)
    cur = conn.cursor()
    # Docker's default is 64MB, which makes an hnsw build time unreproducible
    # for anyone who does not know that. Set it and record it.
    cur.execute("SET maintenance_work_mem = '512MB'")
    conn.commit()
    cur.execute("SHOW maintenance_work_mem")
    mwm = cur.fetchone()[0]
    cur.execute("SELECT version()")
    pg_version = cur.fetchone()[0]
    cur.execute("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
    pgvector_version = cur.fetchone()[0]

    stamp = datetime.now(timezone.utc)
    run_id = f"ch11-pgvector-{stamp.strftime('%Y%m%dT%H%M%SZ')}"
    date = stamp.strftime("%Y-%m-%d")
    try:
        commit = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True,
                                text=True, check=True).stdout.strip()
    except Exception:
        commit = "(unavailable)"

    L, records = [], []
    W = L.append
    W(f"run_id: {run_id}")
    W(f"utc: {stamp.isoformat()}")
    W(f"git commit: {commit}")
    W(f"corpus: {CORPUS}   sha256: {sha}")
    W(f"corpus chars: {len(text)}   words: {len(text.split())}")
    W(f"embed model: {ch4.EMBED_MODEL}   dim: {DIM}")
    W(f"postgres: {pg_version}")
    W(f"pgvector: {pgvector_version}")
    W(f"maintenance_work_mem: {mwm}")
    W(f"python: {sys.version.split()[0]}   machine: {platform.machine()}")
    W(f"latency reps per question per arm: {LATENCY_REPS} (median reported)")
    W("")
    W("arms:")
    W("  A   numpy      in-memory dot product, Chapter 4's retrieval unchanged")
    W("  B   pg_seq     pgvector, no index")
    W("  C1  pg_ivfflat pgvector, ivfflat index")
    W("  C2  pg_hnsw    pgvector, hnsw index")
    W("")
    W("arm A is the scorer control. It must reproduce Chapter 4's published")
    W("recall@3 and hit@1 for all five configs or this run is void.")
    W("=" * 78)

    control_ok = True

    for cname, cparams, fn in CONFIGS:
        chunks = fn(text)
        for i, c in enumerate(chunks):
            c["idx"] = i
            c["label"] = c.get("label") or label_for_offset(breadcrumbs, c["start"])
        is_section = cname.startswith("section")
        vecs = embed([c["text"] for c in chunks])
        assert np.allclose(np.linalg.norm(vecs, axis=1), 1.0, atol=1e-6)

        table = f"ch11_{cname}"
        cur.execute(f"DROP TABLE IF EXISTS {table}")
        cur.execute(f"CREATE TABLE {table} (idx int PRIMARY KEY, embedding vector({DIM}))")
        t0 = time.perf_counter()
        with cur.copy(f"COPY {table} (idx, embedding) FROM STDIN") as cp:
            for i, row in enumerate(vecs):
                cp.write_row([i, "[" + ",".join(f"{x:.6f}" for x in row) + "]"])
        load_seconds = time.perf_counter() - t0
        cur.execute(f"ANALYZE {table}")
        conn.commit()

        # Storage round trip. pgvector stores float4, numpy holds float32, so
        # this should be exact. If it is not, every score diff below has a
        # second cause and the comparison is not clean.
        cur.execute(f"SELECT embedding FROM {table} WHERE idx = 0")
        # pgvector-python >= 0.3 returns a Vector object here, not an ndarray.
        # to_numpy() is the documented accessor; np.array() on it raises.
        got = cur.fetchone()[0]
        stored = np.asarray(got.to_numpy() if hasattr(got, "to_numpy") else got,
                            dtype=np.float32)
        roundtrip_max = float(np.max(np.abs(stored - vecs[0])))

        W("")
        W(f"CONFIG: {cname} ({cparams})")
        W(f"  chunks: {len(chunks)}   expected from Ch 4: {CH4_PUBLISHED[cname]['chunks']}")
        cur.execute(f"SELECT pg_relation_size('{table}')")
        W(f"  table bytes: {cur.fetchone()[0]}   COPY seconds: {load_seconds:.4f}")
        W(f"  float32 -> float4 round trip, max abs delta on chunk 0: {roundtrip_max:.3e}")

        arms = {}
        arms["A"], t_a = arm_numpy(vecs, q_vec, chunks, is_section)
        arms["B"], t_b = arm_pg(cur, table, q_vec, chunks, is_section)
        timings = {"A": t_a, "B": t_b}

        # Operator agreement, arm B only. Unit vectors make all three orderings
        # equivalent in theory. Recorded rather than assumed.
        op_orders = {}
        for opname, (op, _ops) in OPERATORS.items():
            o, _ = arm_pg(cur, table, q_vec, chunks, is_section, op=op)
            op_orders[opname] = {qn: o[qn]["top5"] for qn in q_names}
        op_agree = all(op_orders["cosine"][qn] == op_orders[k][qn]
                       for qn in q_names for k in op_orders)

        index_info = {}
        for label, kind in (("C1", "ivfflat"), ("C2", "hnsw")):
            iname = f"{table}_{kind}"
            cur.execute(f"DROP INDEX IF EXISTS {iname}")
            if kind == "ivfflat":
                lists = max(1, len(chunks) // 10)
                stmt = (f"CREATE INDEX {iname} ON {table} USING ivfflat "
                        f"(embedding vector_cosine_ops) WITH (lists = {lists})")
            else:
                lists = None
                stmt = (f"CREATE INDEX {iname} ON {table} USING hnsw "
                        f"(embedding vector_cosine_ops)")
            t0 = time.perf_counter()
            cur.execute(stmt)
            build = time.perf_counter() - t0
            cur.execute(f"ANALYZE {table}")
            conn.commit()
            cur.execute(f"SELECT pg_relation_size('{iname}')")
            isize = cur.fetchone()[0]
            plan_free = explain(cur, table, q_vec[1])
            plan_forced = explain(cur, table, q_vec[1], force_index=True)
            arms[label], t_i = arm_pg(cur, table, q_vec, chunks, is_section)
            timings[label] = t_i
            index_info[label] = {
                "kind": kind, "lists": lists, "build_seconds": round(build, 4),
                "index_bytes": isize, "table_rows": len(chunks),
                "planner_chose_index": plan_free["used_index"],
                "scan_node_free": plan_free["scan_node"],
                "scan_node_forced": plan_forced["scan_node"],
                "plan_free": plan_free["plan"], "plan_forced": plan_forced["plan"],
            }
            cur.execute(f"DROP INDEX IF EXISTS {iname}")
            conn.commit()

        # Scoring roll-up, all arms.
        W("")
        W(f"  {'arm':<12} {'recall@3':<10} {'hit@1':<8} {'median ms/query':<18} "
          f"{'top-5 identical to A':<22}")
        summary = {}
        for label in ("A", "B", "C1", "C2"):
            a = arms[label]
            scored = [qn for qn in q_names if a[qn]["scored"]]
            r3 = sum(1 for qn in scored if a[qn]["hit@3"])
            h1 = sum(1 for qn in scored if a[qn]["hit@1"])
            med = statistics.median([s for qn in q_names for s in timings[label][qn]]) * 1000
            same = all(a[qn]["top5"] == arms["A"][qn]["top5"] for qn in q_names)
            summary[label] = {"recall@3": r3, "hit@1": h1, "of": len(scored),
                              "median_ms": round(med, 4), "top5_identical_to_A": same}
            W(f"  {label:<12} {f'{r3}/{len(scored)}':<10} {f'{h1}/{len(scored)}':<8} "
              f"{med:<18.4f} {str(same):<22}")

        want = CH4_PUBLISHED[cname]
        a_ok = (summary["A"]["recall@3"] == want["recall@3"]
                and summary["A"]["hit@1"] == want["hit@1"]
                and len(chunks) == want["chunks"])
        control_ok &= a_ok
        W(f"  arm A vs Chapter 4 published "
          f"(recall@3 {want['recall@3']}/7, hit@1 {want['hit@1']}/7, "
          f"{want['chunks']} chunks): {'MATCH' if a_ok else 'MISMATCH'}")
        W(f"  operator agreement across <=> <#> <->: "
          f"{'identical top-5 on all questions' if op_agree else 'DIVERGED, see jsonl'}")

        for label in ("C1", "C2"):
            ii = index_info[label]
            W(f"  {label} {ii['kind']}: build {ii['build_seconds']}s   "
              f"index {ii['index_bytes']}B over {ii['table_rows']} rows   "
              f"planner chose index: {ii['planner_chose_index']}")
            W(f"     plan when free:   {ii['scan_node_free']}")
            W(f"     plan when forced: {ii['scan_node_forced']}")

        # Per-question detail, so a disagreement is readable rather than a flag.
        for qn in q_names:
            base = arms["A"][qn]
            line = (f"  Q{qn} [{TESTING[qn]}] A top5={base['top5']} "
                    f"scores={base['scores']}")
            W(line)
            for label in ("B", "C1", "C2"):
                a = arms[label][qn]
                if a["top5"] != base["top5"]:
                    W(f"     {label} DIFFERS: top5={a['top5']} scores={a['scores']}")
                else:
                    dmax = max(abs(x - y) for x, y in zip(a["scores"], base["scores"]))
                    W(f"     {label} same order, max score delta {dmax:.3e}")

        records.append({
            "run_id": run_id, "config": cname, "config_params": cparams,
            "chunks": len(chunks), "table_load_seconds": round(load_seconds, 4),
            "roundtrip_max_abs_delta": roundtrip_max,
            "ch4_published": want, "arm_A_matches_ch4": a_ok,
            "summary": summary, "index": index_info,
            "operator_agreement": op_agree,
            "operator_orders": {k: {str(q): v for q, v in d.items()}
                                for k, d in op_orders.items()},
            "per_question": {str(qn): {label: arms[label][qn] for label in arms}
                             for qn in q_names},
            "timings_ms": {label: {str(qn): [round(s * 1000, 5) for s in timings[label][qn]]
                                   for qn in q_names} for label in timings},
        })

    probe = None
    if args.planner_probe:
        W("")
        W("=" * 78)
        W("ARM D: planner probe on RANDOM unit vectors.")
        W("Measures Postgres, not retrieval. No recall is computed and none is")
        W("meaningful here. Random vectors are not a corpus.")
        sizes = tuple(args.probe_sizes) if args.probe_sizes else PROBE_DEFAULT_SIZES
        W(f"scales: {', '.join(str(s) for s in sizes)}   "
          f"maintenance_work_mem: {mwm}")
        probe = planner_probe(conn, sizes=sizes, keep=args.probe_keep)
        W("")
        W(f"  {'rows':>9}  {'index':<8} {'build s':>10} {'index bytes':>14} "
          f"{'planner chose index':<21} {'forced node':<24}")
        for r in probe["scales"]:
            for kind, ii in r["indexes"].items():
                W(f"  {r['rows']:>9}  {kind:<8} {ii['build_seconds']:>10.2f} "
                  f"{ii['index_bytes']:>14} "
                  f"{str(ii['planner_chose_index']):<21} {ii['scan_node_forced']:<24}")
            W(f"  {r['rows']:>9}  table {r['table_bytes']}B   "
              f"insert {r['insert_seconds']}s   scale wall {r['scale_wall_seconds']}s")

    W("")
    W("=" * 78)
    W(f"scorer control across all five configs: {'PASS' if control_ok else 'FAIL'}")
    W(f"wall clock seconds: {time.perf_counter() - t_wall:.2f}")
    if not control_ok:
        W("Arm A did not reproduce Chapter 4. Nothing else in this file is usable.")

    import pathlib
    pathlib.Path("runs").mkdir(exist_ok=True)
    out_txt = f"runs/ch11-pgvector-{date}.txt"
    out_jsonl = f"runs/ch11-pgvector-{date}.jsonl"
    pathlib.Path(out_txt).write_text("\n".join(L) + "\n")
    with open(out_jsonl, "w") as f:
        f.write(json.dumps({"run_id": run_id, "kind": "header",
                            "utc": stamp.isoformat(), "commit": commit,
                            "corpus_sha256": sha, "postgres": pg_version,
                            "pgvector": pgvector_version,
                            "embed_model": ch4.EMBED_MODEL, "dim": DIM,
                            "latency_reps": LATENCY_REPS,
                            "scorer_control_pass": control_ok}) + "\n")
        for r in records:
            f.write(json.dumps(r) + "\n")
        if probe is not None:
            f.write(json.dumps({"run_id": run_id, "kind": "planner_probe",
                                "note": "random unit vectors, no retrieval quality measured",
                                "results": probe}) + "\n")
    print("\n".join(L))
    print(f"\nwrote {out_txt}\nwrote {out_jsonl}", file=sys.stderr)
    conn.close()


if __name__ == "__main__":
    main()
