"""Korean keyword retrieval in OpenSearch under Onyx's keyword query: analyzer A/B.

Usage: python measure.py <os_url> <labels.yaml> <corpus_docs_dir> <out.json>

- Same chunks for every analyzer (paragraph packing, <= CHUNK_CHARS chars).
- Mapping mirrors Onyx schema.py: title/content are `text` with the analyzer under test.
- Query mirrors DocumentQuery._get_title_content_combined_keyword_search_query
  at onyx 7a1c248 (title match 0.1, title phrase slop1 0.2, content match 1.0,
  content phrase slop1 1.5, minimum_should_match 1).
- Scoring is document-level: chunk hits are collapsed to their document in rank order.
"""
import json
import math
import re
import sys
import urllib.request
from pathlib import Path

import yaml

CHUNK_CHARS = 1500
NUM_HITS = 50
K = 5

ANALYZERS = {
    "english": {"analyzer": "english"},  # Onyx default
    "standard": {"analyzer": "standard"},
    "cjk": {"analyzer": "cjk"},  # built-in, settable today via OPENSEARCH_TEXT_ANALYZER
    "nori": {"analyzer": "nori"},  # plugin analyzer, default settings
    "nori_mixed": {
        "analyzer": "ko_mixed",
        "settings": {
            "analysis": {
                "tokenizer": {"ko_tok": {"type": "nori_tokenizer", "decompound_mode": "mixed"}},
                "analyzer": {
                    "ko_mixed": {
                        "type": "custom",
                        "tokenizer": "ko_tok",
                        "filter": ["nori_part_of_speech", "nori_readingform", "lowercase"],
                    }
                },
            }
        },
    },
}


def req(base, method, path, body=None, ndjson=False):
    data = None
    headers = {}
    if body is not None:
        data = body.encode() if ndjson else json.dumps(body).encode()
        headers["Content-Type"] = "application/x-ndjson" if ndjson else "application/json"
    r = urllib.request.Request(base + path, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(r) as resp:
            return json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as e:
        if method == "DELETE" and e.code == 404:
            return {}
        raise RuntimeError(f"{method} {path}: {e.code} {e.read()[:500]!r}")


def chunk_doc(text):
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks, cur = [], ""
    for p in paras:
        if cur and len(cur) + len(p) + 2 > CHUNK_CHARS:
            chunks.append(cur)
            cur = ""
        while len(p) > CHUNK_CHARS:
            chunks.append(p[:CHUNK_CHARS])
            p = p[CHUNK_CHARS:]
        cur = (cur + "\n\n" + p) if cur else p
    if cur:
        chunks.append(cur)
    return chunks


def load_corpus(root):
    docs = []
    for f in sorted(Path(root).rglob("*.md")):
        rel = f.relative_to(root).as_posix()
        text = f.read_text(encoding="utf-8")
        m = re.search(r"^#\s+(.+)$", text, re.M)
        title = m.group(1).strip() if m else f.stem
        docs.append((rel, title, chunk_doc(text)))
    return docs


def keyword_query(q):
    return {
        "size": NUM_HITS,
        "_source": ["doc_id"],
        "query": {
            "bool": {
                "should": [
                    {"match": {"title": {"query": q, "operator": "or", "boost": 0.1}}},
                    {"match_phrase": {"title": {"query": q, "slop": 1, "boost": 0.2}}},
                    {"match": {"content": {"query": q, "operator": "or", "boost": 1.0}}},
                    {"match_phrase": {"content": {"query": q, "slop": 1, "boost": 1.5}}},
                ],
                "minimum_should_match": 1,
            }
        },
    }


def build_index(base, name, spec, docs):
    idx = f"ko_eval_{name}"
    req(base, "DELETE", f"/{idx}")
    body = {
        "settings": {"number_of_shards": 1, "number_of_replicas": 0, **spec.get("settings", {})},
        "mappings": {
            "dynamic": "strict",
            "properties": {
                "doc_id": {"type": "keyword"},
                "chunk_id": {"type": "integer"},
                "title": {"type": "text", "analyzer": spec["analyzer"]},
                "content": {"type": "text", "analyzer": spec["analyzer"]},
            },
        },
    }
    req(base, "PUT", f"/{idx}", body)
    lines = []
    for rel, title, chunks in docs:
        for i, c in enumerate(chunks):
            lines.append(json.dumps({"index": {"_index": idx, "_id": f"{rel}#{i}"}}))
            lines.append(json.dumps({"doc_id": rel, "chunk_id": i, "title": title, "content": c}, ensure_ascii=False))
    for s in range(0, len(lines), 2000):
        r = req(base, "POST", "/_bulk?refresh=false", "\n".join(lines[s : s + 2000]) + "\n", ndjson=True)
        if r.get("errors"):
            raise RuntimeError(f"bulk errors in {idx}")
    req(base, "POST", f"/{idx}/_refresh")
    return idx


def run(base, idx, queries):
    out = {}
    for q in queries:
        hits = req(base, "POST", f"/{idx}/_search", keyword_query(q["query"]))["hits"]["hits"]
        ranked = []
        for h in hits:
            d = h["_source"]["doc_id"]
            if d not in ranked:
                ranked.append(d)
        gold = set(q["gold"])
        rr = 0.0
        for i, d in enumerate(ranked[:K]):
            if d in gold:
                rr = 1.0 / (i + 1)
                break
        out[q["id"]] = {
            "stratum": q["stratum"],
            "rr5": rr,
            "r5": len(gold & set(ranked[:K])) / len(gold),
            "hit1": float(bool(ranked) and ranked[0] in gold),
            "n_docs": len(ranked),
            "top5": ranked[:K],
        }
    return out


def sign_test_p(wins, losses):
    n = wins + losses
    if n == 0:
        return 1.0
    k = min(wins, losses)
    p = sum(math.comb(n, i) for i in range(k + 1)) / 2**n
    return min(1.0, 2 * p)


def main():
    base, labels, corpus, out_path = sys.argv[1:5]
    lab = yaml.safe_load(Path(labels).read_text(encoding="utf-8"))
    queries = [q for q in lab["queries"] if q.get("answerable")]
    docs = load_corpus(corpus)
    n_chunks = sum(len(c) for _, _, c in docs)
    gold_missing = sorted({g for q in queries for g in q["gold"]} - {d for d, _, _ in docs})
    results = {}
    for name, spec in ANALYZERS.items():
        idx = build_index(base, name, spec, docs)
        results[name] = run(base, idx, queries)
    summary = {}
    strata = sorted({q["stratum"] for q in queries})
    for name, per in results.items():
        vals = list(per.values())
        s = {
            "MRR@5": round(sum(v["rr5"] for v in vals) / len(vals), 3),
            "R@5": round(sum(v["r5"] for v in vals) / len(vals), 3),
            "hit@1": round(sum(v["hit1"] for v in vals) / len(vals), 3),
            "zero_result": sum(1 for v in vals if v["n_docs"] == 0),
            "by_stratum_MRR@5": {
                st: round(
                    sum(v["rr5"] for v in vals if v["stratum"] == st)
                    / max(1, sum(1 for v in vals if v["stratum"] == st)),
                    3,
                )
                for st in strata
            },
        }
        if name != "english":
            wins = sum(1 for qid in per if per[qid]["rr5"] > results["english"][qid]["rr5"])
            losses = sum(1 for qid in per if per[qid]["rr5"] < results["english"][qid]["rr5"])
            s["vs_english"] = {
                "wins": wins,
                "losses": losses,
                "ties": len(per) - wins - losses,
                "sign_p": round(sign_test_p(wins, losses), 4),
            }
        summary[name] = s
    report = {
        "onyx_sha": "7a1c248259b29059751c4be0b6bd869d51809a34",
        "opensearch": "3.10.1 + analysis-nori",
        "pack": lab.get("pack"),
        "labels_revision": lab.get("revision"),
        "n_queries": len(queries),
        "n_docs": len(docs),
        "n_chunks": n_chunks,
        "chunk_chars": CHUNK_CHARS,
        "gold_missing_from_corpus": gold_missing,
        "summary": summary,
        "per_query": results,
    }
    Path(out_path).write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    head = {k: report[k] for k in ("n_queries", "n_docs", "n_chunks", "gold_missing_from_corpus")}
    print(json.dumps(head, ensure_ascii=False))
    for name, s in summary.items():
        print(name, json.dumps(s, ensure_ascii=False))


if __name__ == "__main__":
    main()
