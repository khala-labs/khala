"""Do withdrawn documents left in an OpenSearch index change BM25 ranking of visible documents?

Usage: python invariance.py <os_url> <labels.yaml> <corpus_docs_dir> <out.json>

Reuses the analyzer measurement's chunking and Onyx-shaped keyword query (nori analyzer).
Withdrawn documents stay in the index with hidden=true and are excluded by a bool filter, the way a
hidden flag excludes them at query time. BM25 statistics (df, avgdl, doc count) are index-wide, so the
question is whether the filter is enough.

Scenarios (seed fixed, chosen before any run):
- S (supersession): every visible document stays; an older version (an exact copy) of 20% of the
  documents is added as hidden.
- Q (quarantine): 10% of the documents that are not gold for any query are hidden.
For each scenario: A = index holding only the visible documents; B = index holding visible + hidden,
query filtered to hidden=false. Same queries, same analyzer.

Decision rule (fixed before running): invariance holds only if, for all queries, the visible top-5
document list is identical and every top-5 score differs by less than 1e-6 relative. Otherwise it fails,
and the size of the change is reported.
"""

import json
import random
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "onyx-ko-analyzer"))
import measure as m  # noqa: E402

SEED = 20261211
K = 5


def build(base, idx, docs_with_flag):
    m.req(base, "DELETE", f"/{idx}")
    body = {
        "settings": {"number_of_shards": 1, "number_of_replicas": 0},
        "mappings": {
            "dynamic": "strict",
            "properties": {
                "doc_id": {"type": "keyword"},
                "chunk_id": {"type": "integer"},
                "hidden": {"type": "boolean"},
                "title": {"type": "text", "analyzer": "nori"},
                "content": {"type": "text", "analyzer": "nori"},
            },
        },
    }
    m.req(base, "PUT", f"/{idx}", body)
    lines = []
    for key, (rel, title, chunks, hidden) in enumerate(docs_with_flag):
        for i, c in enumerate(chunks):
            lines.append(json.dumps({"index": {"_index": idx, "_id": f"{key}#{i}"}}))
            src = {"doc_id": rel, "chunk_id": i, "hidden": hidden, "title": title, "content": c}
            lines.append(json.dumps(src, ensure_ascii=False))
    for s in range(0, len(lines), 2000):
        r = m.req(base, "POST", "/_bulk?refresh=false", "\n".join(lines[s : s + 2000]) + "\n", ndjson=True)
        if r.get("errors"):
            raise RuntimeError(f"bulk errors in {idx}")
    m.req(base, "POST", f"/{idx}/_refresh")


def search(base, idx, queries):
    out = {}
    for q in queries:
        body = m.keyword_query(q["query"])
        body["_source"] = ["doc_id", "hidden"]
        body["query"] = {"bool": {"must": [body["query"]], "filter": [{"term": {"hidden": False}}]}}
        hits = m.req(base, "POST", f"/{idx}/_search", body)["hits"]["hits"]
        ranked, scores = [], []
        for h in hits:
            assert h["_source"]["hidden"] is False
            d = h["_source"]["doc_id"]
            if d not in ranked:
                ranked.append(d)
                scores.append(h["_score"])
        gold = set(q["gold"])
        rr = next((1.0 / (i + 1) for i, d in enumerate(ranked[:K]) if d in gold), 0.0)
        out[q["id"]] = {"top5": ranked[:K], "scores5": scores[:K], "rr5": rr}
    return out


def compare(a, b):
    rows = {}
    for qid in a:
        ta, tb = a[qid]["top5"], b[qid]["top5"]
        same_list = ta == tb
        rel = [abs(x - y) / max(abs(x), 1e-12) for x, y in zip(a[qid]["scores5"], b[qid]["scores5"])]
        rows[qid] = {
            "same_top5": same_list,
            "overlap5": len(set(ta) & set(tb)),
            "top1_same": ta[:1] == tb[:1],
            "max_rel_score_diff": max(rel) if rel else 0.0,
            "rr5_a": a[qid]["rr5"],
            "rr5_b": b[qid]["rr5"],
        }
    n = len(rows)
    vals = list(rows.values())
    summary = {
        "queries": n,
        "same_top5": sum(v["same_top5"] for v in vals),
        "top1_same": sum(v["top1_same"] for v in vals),
        "mean_overlap5": round(sum(v["overlap5"] for v in vals) / n, 3),
        "median_max_rel_score_diff": sorted(v["max_rel_score_diff"] for v in vals)[n // 2],
        "max_max_rel_score_diff": max(v["max_rel_score_diff"] for v in vals),
        "MRR@5_a": round(sum(v["rr5_a"] for v in vals) / n, 3),
        "MRR@5_b": round(sum(v["rr5_b"] for v in vals) / n, 3),
        "rr5_changed": sum(v["rr5_a"] != v["rr5_b"] for v in vals),
    }
    summary["invariance_holds"] = summary["same_top5"] == n and summary["max_max_rel_score_diff"] < 1e-6
    return summary, rows


def main():
    base, labels, corpus, out_path = sys.argv[1:5]
    lab = yaml.safe_load(Path(labels).read_text(encoding="utf-8"))
    queries = [q for q in lab["queries"] if q.get("answerable")]
    docs = m.load_corpus(corpus)
    rng = random.Random(SEED)
    gold = {g for q in queries for g in q["gold"]}

    old = sorted(rng.sample(range(len(docs)), round(0.20 * len(docs))))
    s_visible = [(rel, t, ch, False) for rel, t, ch in docs]
    s_all = s_visible + [(docs[i][0], docs[i][1], docs[i][2], True) for i in old]

    non_gold = [i for i, d in enumerate(docs) if d[0] not in gold]
    quar = set(rng.sample(non_gold, round(0.10 * len(docs))))
    q_visible = [(rel, t, ch, False) for i, (rel, t, ch) in enumerate(docs) if i not in quar]
    q_all = [(rel, t, ch, i in quar) for i, (rel, t, ch) in enumerate(docs)]

    report = {"seed": SEED, "n_queries": len(queries), "n_docs": len(docs), "scenarios": {}}
    scenarios = (("S_supersession", s_visible, s_all, len(old)), ("Q_quarantine", q_visible, q_all, len(quar)))
    for name, vis, full, n_hidden in scenarios:
        build(base, "inv_a", vis)
        a = search(base, "inv_a", queries)
        build(base, "inv_b", full)
        b = search(base, "inv_b", queries)
        summary, rows = compare(a, b)
        summary["hidden_docs_in_b"] = n_hidden
        report["scenarios"][name] = {"summary": summary, "per_query": rows}
        print(name, json.dumps(summary))
    for idx in ("inv_a", "inv_b"):
        m.req(base, "DELETE", f"/{idx}")
    Path(out_path).write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
