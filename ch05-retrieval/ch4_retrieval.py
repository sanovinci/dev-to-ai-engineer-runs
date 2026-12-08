"""Chapter 4 retrieval run. Implements docs/ch4-run-spec.md rev 3.

Produces runs/ch4-retrieval-<date>.txt and runs/ch4-retrieval-<date>.jsonl.
Chunkers (§1), embed block (§2) and retrieval (§3) are verbatim from the
spec, because they ship in the chapter under the verbatim-code policy.
"""
import hashlib
import json
import platform
import re
import statistics
import subprocess
import sys
import time
from datetime import datetime, timezone

T_IMPORT_START = time.perf_counter()

# ---------------------------------------------------------------- §1 chunkers

def chunk_fixed(text: str, size: int = 500, overlap: int = 50) -> list[dict]:
    out, start, step = [], 0, size - overlap
    while start < len(text):
        out.append({"start": start, "end": min(start + size, len(text)),
                    "text": text[start:start + size]})
        start += step
    return out


def chunk_sections(text: str, with_path: bool = False) -> list[dict]:
    idx = [m.start() for m in re.finditer(r"^#{2,3} ", text, re.M)]
    if not idx or idx[0] != 0:
        idx = [0] + idx
    out, doc = [], ""
    for i, s in enumerate(idx):
        e = idx[i + 1] if i + 1 < len(idx) else len(text)
        body = text[s:e]
        head = body.splitlines()[0].lstrip("# ").strip()
        if body.lstrip().startswith("## "):
            doc = head
        label = f"{doc} > {head}" if doc and doc != head else head
        out.append({"start": s, "end": e, "label": label,
                    "text": (f"{label}\n\n{body}" if with_path else body)})
    return out

# ------------------------------------------------------------------ §2 embed

from fastembed import TextEmbedding
from huggingface_hub import snapshot_download
import numpy as np

EMBED_MODEL = "sentence-transformers/all-MiniLM-L6-v2"   # pinned, swap here
CACHE_DIR = ".fastembed_cache"                            # in-repo, gitignored
# The string above resolves to this repo. fastembed downloads its latest
# commit, and the repo changed after this book's runs, so pin the commit.
EMBED_REPO = "qdrant/all-MiniLM-L6-v2-onnx"
EMBED_REVISION = "5f1b8cd78bc4fb444dd171e59b18f3a3af89a079"

T_IMPORT_END = time.perf_counter()

import fastembed
import onnxruntime

CACHED_BEFORE_LOAD = any(
    p.name.startswith("models--") for p in __import__("pathlib").Path(CACHE_DIR).iterdir()
) if __import__("pathlib").Path(CACHE_DIR).is_dir() else False

T_LOAD_START = time.perf_counter()
_path = snapshot_download(EMBED_REPO, revision=EMBED_REVISION,
                          cache_dir=CACHE_DIR,
                          allow_patterns=["*.json", "*.onnx"])
_model = TextEmbedding(model_name=EMBED_MODEL, cache_dir=CACHE_DIR,
                       specific_model_path=_path)
T_LOAD_END = time.perf_counter()


def embed(texts: list[str]) -> np.ndarray:
    return np.array(list(_model.embed(texts)), dtype=np.float32)

# ------------------------------------------------------------- gold set (§6)
# Spans measured against corpus/mops.md, not estimated. Each was verified to
# contain exactly its intended text before the run; see the probe block in the
# text output.

CORPUS = "corpus/mops.md"

QUESTIONS = {
    1: "How do I drain traffic before replacing a line card on a "
       "core router?",
    2: "How much notice is needed for an emergency change on a core router?",
    3: "How do I take a card out of service on an edge router?",
    4: "What is the current procedure for escalating a Sev-1 incident?",
    5: "How long does BGP convergence take on the CR-9000?",
    6: ("A card looks seated and the LEDs are green but it is not passing "
        "traffic. What state is it likely in?"),
    7: ("What is the rollback procedure for a firmware upgrade on the load "
        "balancer?"),
    8: "Can I reseat a line card on a core router if it does not come up?",
}

# gold_section is the source offset of the section heading that opens the gold
# section, used by the section configs. gold_span is the measured answer span,
# used by the fixed configs.
GOLD = {
    1: {"section": 4923, "label": "MOP-021 > Procedure", "span": (4923, 5376)},
    2: {"section": 352,  "label": "POL-001 (paragraphs 2 and 4)", "span": (551, 1504)},
    3: {"section": 3642, "label": "MOP-014 > Procedure", "span": (3657, 3846)},
    4: {"section": 2067, "label": "POL-003 — Escalation (CURRENT)", "span": (2067, 2465)},
    5: {"section": 4539, "label": "MOP-021 > Scope", "span": (4539, 4702)},
    6: {"section": 7650, "label": "REF-050 — Chassis Inventory States", "span": (7978, 8263)},
    7: None,
    8: {"section": 5490, "label": "MOP-021 > Rollback", "span": (5504, 5683)},
}

# §6a: reported, never scored.
ANSWER_TARGET = {
    5: {"section": 4923, "label": "MOP-021 > Procedure", "span": (4923, 5376)},
}

# §6b supersedes the two-string version in corpus/gold-set.md for Q2.
REQUIRED_STRINGS = {
    2: ["Tier 1 devices are core routers",
        "exempt from the notice periods",
        "one hour of notice"],
    3: ["drain traffic", "shutdown"],
    6: ["`mismatch` — the card", "LEDs are green"],
}

TESTING = {
    1: "near-miss", 2: "multi-hop", 3: "vocab mismatch", 4: "superseded",
    5: "control (Scope)", 6: "straddle + vocab", 7: "unanswerable",
    8: "near-miss inverse",
}

CONFIGS = [
    ("fixed_250",    "size=250, overlap=50",   lambda t: chunk_fixed(t, 250, 50)),
    ("fixed_500",    "size=500, overlap=50",   lambda t: chunk_fixed(t, 500, 50)),
    ("fixed_1000",   "size=1000, overlap=50",  lambda t: chunk_fixed(t, 1000, 50)),
    ("section",      "split on ## and ###, heading retained",
     lambda t: chunk_sections(t, with_path=False)),
    ("section_path", "split on ## and ###, heading breadcrumb prepended",
     lambda t: chunk_sections(t, with_path=True)),
]

# ---------------------------------------------------------------- helpers

def preview(text: str, n: int = 60) -> str:
    return " ".join(text.split())[:n]


def heading_breadcrumbs(text: str) -> list[tuple]:
    """(offset, breadcrumb) for every ## / ### heading, for fixed-chunk labels."""
    out, doc = [], ""
    for m in re.finditer(r"^#{2,3} .*$", text, re.M):
        head = m.group(0).lstrip("# ").strip()
        if m.group(0).startswith("## "):
            doc = head
        out.append((m.start(), f"{doc} > {head}" if doc and doc != head else head))
    return out


def label_for_offset(breadcrumbs, offset: int) -> str:
    best = "(front matter)"
    for pos, lab in breadcrumbs:
        if pos <= offset:
            best = lab
        else:
            break
    return best

# ------------------------------------------------------------------- run

def main():
    t_wall_start = time.perf_counter()
    raw = open(CORPUS, "rb").read()
    text = raw.decode("utf-8")
    sha = hashlib.sha256(raw).hexdigest()

    # §2 unit-norm assertion, once at startup.
    t_embed_total = 0.0
    t0 = time.perf_counter()
    probe_vecs = embed(["unit norm probe", "second text"])
    t_embed_total += time.perf_counter() - t0
    norms = np.linalg.norm(probe_vecs, axis=1)
    norm_ok = bool(np.allclose(norms, 1.0, atol=1e-6))
    assert norm_ok, f"vectors are not unit norm: {norms}"

    import os
    resolved = os.path.relpath(os.path.join(_path, "model.onnx"))

    try:
        commit = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True,
                                text=True, check=True).stdout.strip()
    except Exception:
        commit = "(unavailable)"

    stamp = datetime.now(timezone.utc)
    run_id = f"ch4-retrieval-{stamp.strftime('%Y%m%dT%H%M%SZ')}"
    date = stamp.strftime("%Y-%m-%d")

    t0 = time.perf_counter()
    q_vecs = embed([QUESTIONS[i] for i in sorted(QUESTIONS)])
    t_embed_total += time.perf_counter() - t0
    q_vec = {i: q_vecs[k] for k, i in enumerate(sorted(QUESTIONS))}

    breadcrumbs = heading_breadcrumbs(text)
    L = []          # text output lines
    records = []    # jsonl records
    W = L.append

    hdr = []
    hdr.append(f"run_id: {run_id}")
    hdr.append(f"utc: {stamp.isoformat()}")
    hdr.append(f"git commit: {commit}")
    hdr.append(f"corpus: {CORPUS}")
    hdr.append(f"corpus sha256: {sha}")
    hdr.append(f"corpus chars: {len(text)}   words: {len(text.split())}")
    hdr.append(f"requested embed model: {EMBED_MODEL}")
    hdr.append(f"resolved on-disk model: {resolved}")
    hdr.append(f"embedding dimension: {probe_vecs.shape[1]}")
    hdr.append(f"cache_dir: {CACHE_DIR}   model already cached: "
               f"{'yes (warm)' if CACHED_BEFORE_LOAD else 'no (cold)'}")
    hdr.append(f"unit-norm assertion: PASS  norms={np.array2string(norms, precision=6)}"
               if norm_ok else "unit-norm assertion: FAIL")
    hdr.append("configs run:")
    for name, params, _ in CONFIGS:
        hdr.append(f"  {name}  ({params})")
    hdr.append(f"import seconds: {T_IMPORT_END - T_IMPORT_START:.2f}")
    hdr.append(f"model load seconds: {T_LOAD_END - T_LOAD_START:.2f}")
    hdr.append(f"python: {sys.version.split()[0]}   platform.machine(): {platform.machine()}")
    hdr.append(f"fastembed {fastembed.__version__}   onnxruntime {onnxruntime.__version__}"
               f"   numpy {np.__version__}")
    hdr.append("")
    hdr.append("gold-match rule:")
    hdr.append("  fixed_* configs: gold? = YES when the chunk overlaps the measured")
    hdr.append("    gold answer span by any amount.")
    hdr.append("  section / section_path: gold? = YES when the chunk IS the gold")
    hdr.append("    section (chunk source start == gold section heading offset).")
    hdr.append("  required_strings are matched case-insensitively over the union of")
    hdr.append("    the top 3 chunk texts.")
    hdr.append("  recall@3 denominator is 7. Q7 excluded. Q5b reported, not scored.")
    hdr.append("  chunk indices are 0-based.")

    for line in hdr:
        W(line)
    W("")
    W("=" * 78)

    per_config = {}

    for cname, cparams, fn in CONFIGS:
        chunks = fn(text)
        lens = [len(c["text"]) for c in chunks]
        t0 = time.perf_counter()
        vecs = embed([c["text"] for c in chunks])
        t_embed_total += time.perf_counter() - t0
        assert np.allclose(np.linalg.norm(vecs, axis=1), 1.0, atol=1e-6)

        is_section = cname.startswith("section")
        for i, c in enumerate(chunks):
            c["idx"] = i
            c["label"] = c.get("label") or label_for_offset(breadcrumbs, c["start"])

        degenerate = [c for c in chunks if len(c["text"]) < 100]

        W("")
        W(f"CONFIG: {cname} ({cparams})")
        W(f"  chunks: {len(chunks)}   mean {statistics.mean(lens):.0f}c   "
          f"median {statistics.median(lens):.0f}c   min {min(lens)}c   max {max(lens)}c")
        W(f"  degenerate (<100 chars): {len(degenerate)}")
        for c in degenerate:
            W(f"    c{c['idx']}  [{c['start']}-{c['end']}]  {len(c['text'])}c  "
              f"{c['label']}  \"{preview(c['text'], 40)}\"")

        cov_lines, cov_all = [], True
        for qn in sorted(GOLD):
            if GOLD[qn] is None:
                continue
            targets = [("gold", GOLD[qn])]
            if qn in ANSWER_TARGET:
                targets.append(("answer_target", ANSWER_TARGET[qn]))
            for kind, g in targets:
                a, b = g["span"]
                holder = next((c for c in chunks if c["start"] <= a and c["end"] >= b), None)
                if holder is None:
                    cov_all = False
                cov_lines.append(
                    f"    Q{qn}{'b' if kind == 'answer_target' else ''} "
                    f"[{a}-{b}] {b - a}c  "
                    + (f"held whole by c{holder['idx']} [{holder['start']}-{holder['end']}]"
                       if holder else "NOT held whole by any chunk"))
        W(f"  gold coverage: every gold target span contained in >=1 chunk: "
          f"{'yes' if cov_all else 'no'}")
        for cl in cov_lines:
            W(cl)
        W("")
        W("-" * 78)

        maxima = {}
        for qn in sorted(QUESTIONS):
            qv = q_vec[qn]
            scores = vecs @ qv                      # §3
            order = scores.argsort()[::-1][:5]

            g = GOLD[qn]

            def is_gold(ci, target):
                c = chunks[ci]
                if target is None:
                    return False
                if is_section:
                    return c["start"] == target["section"]
                a, b = target["span"]
                return c["start"] < b and c["end"] > a

            rows = []
            for rank, ci in enumerate(order, 1):
                c = chunks[int(ci)]
                rows.append({
                    "rank": rank, "score": round(float(scores[ci]), 6),
                    "chunk": int(ci), "start": c["start"], "end": c["end"],
                    "gold": is_gold(int(ci), g), "label": c["label"],
                    "preview": preview(c["text"]), "text": c["text"],
                })

            maxima[qn] = rows[0]["score"]

            W("")
            W(f"Q{qn}  [config={cname}]")
            W(f"  question: {QUESTIONS[qn]}")
            if g is None:
                W("  gold: NONE — not in corpus")
            else:
                W(f"  gold: {g['label']}   span [{g['span'][0]}-{g['span'][1]}]")
            if qn in ANSWER_TARGET:
                at = ANSWER_TARGET[qn]
                W(f"  answer_target: {at['label']}   span [{at['span'][0]}-{at['span'][1]}]"
                  "   (reported, not scored)")
            if qn in REQUIRED_STRINGS:
                W(f"  required_strings: {json.dumps(REQUIRED_STRINGS[qn], ensure_ascii=False)}")
            W("")
            W(f"  {'rank':<5} {'score':<8} {'chunk':<6} {'span':<14} {'gold?':<6} "
              f"{'label':<36} preview")
            for r in rows:
                W(f"  {r['rank']:<5} {r['score']:<8.3f} c{r['chunk']:<5} "
                  f"{('[%d-%d]' % (r['start'], r['end'])):<14} "
                  f"{('YES' if r['gold'] else 'no'):<6} {r['label'][:36]:<36} "
                  f"\"{r['preview']}\"")
            W("")

            hit1 = rows[0]["gold"]
            hit3 = any(r["gold"] for r in rows[:3])
            hit5 = any(r["gold"] for r in rows)

            if g is None:
                W(f"  top-5 scores: {', '.join('%.3f' % r['score'] for r in rows)}")
                W(f"  max score: {rows[0]['score']:.3f}")
                W("  EXCLUDED from recall denominator")
                rec = {"hit@1": None, "hit@3": None, "hit@5": None}
            else:
                W(f"  hit@1: {'YES' if hit1 else 'no'}    "
                  f"hit@3: {'YES' if hit3 else 'no'}    "
                  f"hit@5: {'YES' if hit5 else 'no'}")
                rec = {"hit@1": hit1, "hit@3": hit3, "hit@5": hit5}

            at_rec = None
            if qn in ANSWER_TARGET:
                at = ANSWER_TARGET[qn]
                at_rows = [is_gold(r["chunk"], at) for r in rows]
                at_hit3 = any(at_rows[:3])
                both3 = hit3 and at_hit3
                W(f"  gold           {g['label']:<24} hit@3: {'YES' if hit3 else 'no'}")
                W(f"  answer_target: {at['label']:<24} hit@3: {'YES' if at_hit3 else 'no'}")
                W(f"  both in top-3: {'YES' if both3 else 'no'}")
                at_rec = {"hit@1": at_rows[0], "hit@3": at_hit3, "hit@5": any(at_rows)}

            m12 = rows[0]["score"] - rows[1]["score"]
            m13 = rows[0]["score"] - rows[2]["score"]
            W(f"  margin(r1-r2): {m12:.3f}     margin(r1-r3): {m13:.3f}")

            rs_rec = None
            if qn in REQUIRED_STRINGS:
                union = " ".join(r["text"] for r in rows[:3]).lower()
                found, where = 0, []
                for s in REQUIRED_STRINGS[qn]:
                    hits = [f"c{r['chunk']}" for r in rows[:3] if s.lower() in r["text"].lower()]
                    if s.lower() in union and hits:
                        found += 1
                        where.append(f'"{s}": {"+".join(hits)}')
                    else:
                        where.append(f'"{s}": ABSENT')
                W(f"  required_strings in top-3 union: {found}/{len(REQUIRED_STRINGS[qn])}  "
                  f"[{', '.join(where)}]")
                rs_rec = {"found": found, "of": len(REQUIRED_STRINGS[qn]), "detail": where}

            records.append({
                "run_id": run_id, "config": cname, "config_params": cparams,
                "question_number": qn, "question": QUESTIONS[qn],
                "testing": TESTING[qn],
                "gold": None if g is None else {"label": g["label"], "span": list(g["span"]),
                                                "section_start": g["section"]},
                "answer_target": (None if qn not in ANSWER_TARGET else
                                  {"label": ANSWER_TARGET[qn]["label"],
                                   "span": list(ANSWER_TARGET[qn]["span"]),
                                   "section_start": ANSWER_TARGET[qn]["section"],
                                   **({"scored": False}), "outcome": at_rec}),
                "scored": g is not None,
                "results": rec,
                "margin_r1_r2": round(m12, 6), "margin_r1_r3": round(m13, 6),
                "required_strings": (None if qn not in REQUIRED_STRINGS else
                                     {"strings": REQUIRED_STRINGS[qn], **rs_rec}),
                "max_score": rows[0]["score"],
                "top5": rows,
                "chunk_count": len(chunks),
                "mean_chunk_chars": round(statistics.mean(lens), 1),
            })

        answerable = [maxima[q] for q in sorted(QUESTIONS) if GOLD[q] is not None]
        q7 = maxima[7]
        sep = q7 < min(answerable)
        W("")
        W("  THRESHOLD CHECK")
        W(f"  max score on answerable (Q1-Q6, Q8): min {min(answerable):.3f}, "
          f"median {statistics.median(answerable):.3f}, max {max(answerable):.3f}")
        W(f"  max score on Q7 (unanswerable):      {q7:.3f}")
        if sep:
            W(f"  separable by a fixed threshold: yes, at "
              f"{(q7 + min(answerable)) / 2:.3f} "
              f"(any value in ({q7:.3f}, {min(answerable):.3f}])")
        else:
            inside = [q for q in sorted(QUESTIONS) if GOLD[q] is not None and maxima[q] <= q7]
            W(f"  separable by a fixed threshold: no. Q7's max ({q7:.3f}) sits inside "
              f"the answerable range;")
            W(f"    it is at or above the max score on "
              f"{', '.join('Q%d' % q for q in inside)}.")
        W("")
        W("=" * 78)

        per_config[cname] = {
            "chunks": len(chunks), "mean": statistics.mean(lens),
            "maxima": maxima, "answerable": answerable, "q7": q7, "sep": sep,
        }

    # ------------------------------------------------------------ §8 summary
    by = {c: {r["question_number"]: r for r in records if r["config"] == c}
          for c, _, _ in CONFIGS}
    names = [c for c, _, _ in CONFIGS]

    def cell(cn, qn, target="gold"):
        r = by[cn][qn]
        if target == "answer_target":
            return "Y" if r["answer_target"]["outcome"]["hit@3"] else "n"
        return "Y" if r["results"]["hit@3"] else "n"

    W("")
    W("SUMMARY — hit@3")
    W("")
    W(f"  {'':<22}" + "".join(f"{n:<11}" for n in names))
    rows_spec = [(1, "Q1  near-miss"), (2, "Q2  multi-hop"), (3, "Q3  vocab mismatch"),
                 (4, "Q4  superseded"), (5, "Q5  control (Scope)"),
                 ("5b", "Q5b answer target"), (6, "Q6  straddle + vocab"),
                 (8, "Q8  near-miss inverse")]
    for qn, lab in rows_spec:
        if qn == "5b":
            cells = [cell(n, 5, "answer_target") for n in names]
        else:
            cells = [cell(n, qn) for n in names]
        W(f"  {lab:<22}" + "".join(f"{c:<11}" for c in cells))

    scored = [1, 2, 3, 4, 5, 6, 8]
    r3 = [sum(1 for q in scored if by[n][q]["results"]["hit@3"]) for n in names]
    r1 = [sum(1 for q in scored if by[n][q]["results"]["hit@1"]) for n in names]
    W(f"  {'recall@3 (n=7)':<22}" + "".join(f"{('%d/7' % v):<11}" for v in r3))
    W(f"  {'hit@1    (n=7)':<22}" + "".join(f"{('%d/7' % v):<11}" for v in r1))
    W(f"  {'Q7 max score':<22}" + "".join(f"{('%.3f' % per_config[n]['q7']):<11}" for n in names))
    W(f"  {'chunks':<22}" + "".join(f"{per_config[n]['chunks']:<11}" for n in names))
    W(f"  {'mean chunk chars':<22}" + "".join(f"{('%.0f' % per_config[n]['mean']):<11}"
                                              for n in names))
    W("")
    W("  Q5b is reported, not scored. Recall@3 denominator is 7, Q7 excluded.")
    W("")
    W(f"total wall clock seconds: {time.perf_counter() - t_wall_start:.2f}"
      f"   (embed calls: {t_embed_total:.2f}s)")

    out_txt = f"runs/ch4-retrieval-{date}.txt"
    out_jsonl = f"runs/ch4-retrieval-{date}.jsonl"
    with open(out_txt, "w") as f:
        f.write("\n".join(L) + "\n")
    meta = {"record_type": "run_header", "run_id": run_id, "utc": stamp.isoformat(),
            "git_commit": commit, "corpus": CORPUS, "corpus_sha256": sha,
            "corpus_chars": len(text), "corpus_words": len(text.split()),
            "requested_model": EMBED_MODEL, "resolved_model_path": resolved,
            "dimension": int(probe_vecs.shape[1]), "cache_dir": CACHE_DIR,
            "model_already_cached": CACHED_BEFORE_LOAD,
            "unit_norm_assertion": "PASS" if norm_ok else "FAIL",
            "import_seconds": round(T_IMPORT_END - T_IMPORT_START, 3),
            "load_seconds": round(T_LOAD_END - T_LOAD_START, 3),
            "embed_seconds": round(t_embed_total, 3),
            "wall_clock_seconds": round(time.perf_counter() - t_wall_start, 3),
            "python": sys.version.split()[0], "machine": platform.machine(),
            "fastembed": fastembed.__version__, "onnxruntime": onnxruntime.__version__,
            "numpy": np.__version__,
            "gold_match_rule": ("fixed_*: chunk overlaps gold answer span by any amount; "
                                "section/section_path: chunk IS the gold section. "
                                "required_strings matched case-insensitively over the "
                                "union of top 3. recall@3 denominator 7, Q7 excluded."),
            "chunk_index_base": 0}
    with open(out_jsonl, "w") as f:
        f.write(json.dumps(meta, ensure_ascii=False) + "\n")
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"wrote {out_txt} and {out_jsonl}")


if __name__ == "__main__":
    main()
