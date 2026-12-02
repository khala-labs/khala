"""답 형식 프로필의 §6 측정 (SPEC-nexus-answer-format-profile, 계획 records/plans/2026-12-01-…).

    capture   Pack A 질의마다 검색을 **한 번** 돌려 근거 묶음을 저장한다(두 실험군이 같은 근거를 쓴다).
    record    --arm none|brief --runs N : 저장한 근거로 답을 만들어 **기록만** 한다(채점하지 않는다).
    stream    실제 `/search/answer/stream` 에 `answer_profile=brief` 로 묻고 done 이벤트를 기록한다.
    judge     기록을 읽어 m1~m5 와 잡음 바닥, 문턱을 계산한다.
    sample    사람이 읽을 표본(모양 30, 줄인 답 20)을 시드로 뽑는다.

**지출 0** — 키리스 브리지만 쓴다(`require_free`). 기록은 `tests/eval/local/answer-format/` 에 남는다.

    docker run … python scripts/answer_format_measure.py capture
    docker run … python scripts/answer_format_measure.py record --arm none --runs 10
"""

from __future__ import annotations

import argparse
import asyncio
import json
import pickle
import random
import statistics as st
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.ko_eval_answer_quality import facts_present  # noqa: E402
from scripts.ko_eval_labels import ManifestPack, check, expired, load  # noqa: E402
from scripts.ko_eval_packb import tenant_bodies  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
LABELS = ROOT / "tests" / "eval" / "ko" / "answer-labels.yaml"
PACKA_MANIFEST = ROOT / "tests" / "eval" / "ko" / "answer-manifest.json"
OUT = ROOT / "tests" / "eval" / "local" / "answer-format"
TENANT, CLEARANCE, SEED = "ko_eval_packa", "INTERNAL", 20261201
CONCURRENCY = 3


def _queries(labels: dict) -> list[dict]:
    return [q for q in labels["queries"] if q.get("answerable")]


async def capture(args) -> int:
    from nexus import db
    from nexus.config import load_config
    from nexus.providers.embedding import embedding_service_from_config
    from nexus.search import hybrid
    from nexus.search.reconcile import packet_for_answer

    labels = load(LABELS)
    if problems := check(labels, ManifestPack(PACKA_MANIFEST), require_corpus_binding=True):
        print("✗ 라벨 게이트 실패:", *problems[:4], sep="\n  ")
        return 1
    pool = await db.get_pool()
    async with pool.acquire() as con:
        live = await tenant_bodies(con, TENANT)
    stale = expired(labels, {k: v["sha"] for k, v in live.items()})
    svc, cfg = embedding_service_from_config(), load_config()
    OUT.mkdir(parents=True, exist_ok=True)
    kept = {}
    for q in _queries(labels):
        if q["id"] in stale:
            print(f"  만료 {q['id']} — 채점하지 않는다")
            continue
        result = await hybrid.hybrid_search(q["query"], tenant=TENANT, clearance=CLEARANCE, top_k=10,
                                            embedding_svc=svc, config=cfg)
        if result.degraded:
            print(f"✗ 경로가 죽었다({result.degraded})")
            return 1
        packet = await packet_for_answer(result, TENANT, CLEARANCE, config=cfg, search=hybrid.hybrid_search,
                                         embedding_svc=svc, question=q["query"], pool=pool)
        kept[q["id"]] = {"query": q["query"], "packet": packet, "confidence": result.confidence,
                         "must_contain": q.get("must_contain") or []}
    (OUT / "packets.pkl").write_bytes(pickle.dumps(kept))
    print(f"✓ 근거 묶음 {len(kept)}건 저장 — 만료 {len(stale)}건 제외")
    return 0


class _Tap:
    """LLM 호출을 받아 적는 얇은 감싸개 — 첫 호출의 글이 줄이기 **전** 답이다."""

    def __init__(self, llm):
        self.llm, self.texts = llm, []
        self.model, self.configured = getattr(llm, "model", ""), True

    async def generate_full(self, system, user, *a, **k):
        r = await self.llm.generate_full(system, user, *a, **k)
        self.texts.append(r.text)
        return r


async def record(args) -> int:
    from nexus.llm.answer import generate_answer
    from nexus.llm.dev_spend import require_free
    from nexus.llm.prompts import PROFILES
    from nexus.providers.llm import LLMService

    llm = LLMService()
    require_free(llm, allow_paid=False, what="답 형식 측정")
    kept = pickle.loads((OUT / "packets.pkl").read_bytes())
    profile = PROFILES["brief"] if args.arm == "brief" else None
    path = OUT / f"record-{args.arm}.jsonl"
    done = set()
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            done.add((r["run"], r["qid"]))
    sem = asyncio.Semaphore(CONCURRENCY)

    async def one(run: int, qid: str, k: dict):
        async with sem:
            tap = _Tap(llm)
            t0 = time.time()
            ans = await generate_answer(k["query"], k["packet"], llm_svc=tap, confidence=k["confidence"],
                                        profile=profile)
            return {"arm": args.arm, "run": run, "qid": qid, "answer": ans.answer,
                    "first": tap.texts[0] if tap.texts else None, "format": ans.format,
                    "citations": ans.citations, "unverified_numbers": ans.unverified_numbers,
                    "llm_failed": ans.llm_failed, "abstained": ans.abstained,
                    "llm_ms": ans.timing_ms.get("llm_ms"), "shorten_ms": getattr(ans, "shorten_ms", None),
                    "total_ms": int((time.time() - t0) * 1000)}

    for run in range(args.runs):
        todo = [(run, qid, k) for qid, k in kept.items() if (run, qid) not in done]
        if not todo:
            continue
        rows = await asyncio.gather(*(one(*t) for t in todo))
        if any(r["llm_failed"] for r in rows):
            print(f"✗ {args.arm} 회차 {run}: 생성 실패가 있다 — 이 회차는 버리고 다시 돌린다")
            return 1
        with path.open("a", encoding="utf-8", newline="\n") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        print(f"  {args.arm} 회차 {run} {len(rows)}건", flush=True)
    return 0


async def stream(args) -> int:
    import httpx

    kept = pickle.loads((OUT / "packets.pkl").read_bytes())
    path = OUT / "record-stream.jsonl"
    done = {json.loads(x)["qid"] for x in path.read_text(encoding="utf-8").splitlines()} if path.exists() else set()
    headers = {"Authorization": f"Bearer {args.token}"} if args.token else {}
    sem = asyncio.Semaphore(CONCURRENCY)

    async def one(qid: str, k: dict, client: httpx.AsyncClient):
        async with sem:
            t0, first_at, ev, done_data = time.time(), None, None, None
            body = {"query": k["query"], "tenant": TENANT, "classification_max": CLEARANCE,
                    "answer_profile": "brief"}
            async with client.stream("POST", f"{args.base}/search/answer/stream", json=body,
                                     headers=headers, timeout=900) as r:
                async for line in r.aiter_lines():
                    if line.startswith("event: "):
                        ev = line[7:]
                    elif line.startswith("data: "):
                        if ev == "answer_delta" and first_at is None:
                            first_at = time.time()
                        if ev == "done":
                            done_data = json.loads(line[6:])
            return {"arm": "stream", "run": 0, "qid": qid, "done": done_data,
                    "first_ms": int((first_at - t0) * 1000) if first_at else None,
                    "total_ms": int((time.time() - t0) * 1000)}

    async with httpx.AsyncClient() as client:
        rows = await asyncio.gather(*(one(q, k, client) for q, k in kept.items() if q not in done))
    with path.open("a", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"  stream {len(rows)}건")
    return 0


def _rows(arm: str) -> list[dict]:
    p = OUT / f"record-{arm}.jsonl"
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines()] if p.exists() else []


def _facts_share(must: list, text: str) -> float | None:
    if not must:
        return None
    hits = facts_present(must, text or "")
    return sum(hits) / len(hits)


def _per_run(rows: list[dict], kept: dict, text_key: str = "answer") -> dict[int, dict]:
    out: dict[int, dict] = {}
    for run in sorted({r["run"] for r in rows}):
        rs = [r for r in rows if r["run"] == run]
        normal = [r for r in rs if not r["abstained"] and not r["llm_failed"]]
        facts = [f for r in rs if (f := _facts_share(kept[r["qid"]]["must_contain"], r[text_key] or "")) is not None]
        out[run] = {
            "n": len(rs),
            "cited": sum(any(c["verified"] for c in r["citations"]) for r in rs) / len(rs),
            "facts": st.mean(facts) if facts else None,
            "within_cap": (sum(not r["format"]["over_cap"] for r in normal) / len(normal))
            if normal and normal[0].get("format") else None,
        }
    return out


def judge(args) -> int:
    kept = pickle.loads((OUT / "packets.pkl").read_bytes())
    none, brief, strm = _rows("none"), _rows("brief"), _rows("stream")
    pn, pb = _per_run(none, kept), _per_run(brief, kept)
    pb_first = _per_run(brief, kept, "first")
    rng = lambda xs: max(xs) - min(xs)  # noqa: E731
    floor = {m: rng([v[m] for v in pn.values()]) for m in ("cited", "facts")}
    mean = lambda d, m: st.mean(v[m] for v in d.values())  # noqa: E731
    falls = {m: mean(pn, m) - mean(pb, m) > floor[m] for m in ("cited", "facts")}
    normal_b = [r for r in brief if not r["abstained"] and not r["llm_failed"]]
    before_within = (sum(r["format"]["visible_chars_before"] <= r["format"]["cap"] for r in normal_b)
                     / len(normal_b)) if normal_b else None
    after_within = (sum(not r["format"]["over_cap"] for r in normal_b) / len(normal_b)) if normal_b else None
    s_norm = [r for r in strm if r["done"] and not r["done"].get("abstained") and not r["done"].get("llm_failed")]
    stream_within = (sum(not r["done"]["format"]["over_cap"] for r in s_norm) / len(s_norm)) if s_norm else None
    outcomes: dict[str, int] = {}
    for r in brief:
        o = (r["format"] or {}).get("shorten_outcome")
        outcomes[str(o)] = outcomes.get(str(o), 0) + 1
    shortened = [r for r in brief if (r["format"] or {}).get("shortened")]
    deletion_loss = [(_facts_share(kept[r["qid"]]["must_contain"], r["first"]),
                      _facts_share(kept[r["qid"]]["must_contain"], r["answer"])) for r in shortened]

    def pct(xs, p):
        xs = sorted(x for x in xs if x is not None)
        return xs[min(len(xs) - 1, int(round(p * (len(xs) - 1))))] if xs else None

    report = {
        "n_queries": len(kept), "runs": {"none": len(pn), "brief": len(pb), "stream": len(strm)},
        "noise_floor": floor,
        "means": {"none": {m: mean(pn, m) for m in ("cited", "facts")},
                  "brief": {m: mean(pb, m) for m in ("cited", "facts")},
                  "brief_before_shortening": {"facts": mean(pb_first, "facts")}},
        "falls": falls,
        "within_cap": {"brief_before": before_within, "brief_after": after_within, "stream": stream_within},
        "thresholds": {"brief_after_ge_95": after_within is not None and after_within >= 0.95,
                       "stream_ge_90": stream_within is not None and stream_within >= 0.90,
                       "cited_not_fall": not falls["cited"], "facts_not_fall": not falls["facts"]},
        "shorten_outcomes": outcomes,
        "shortened_facts_before_after": {
            "n": len(deletion_loss),
            "before": st.mean(b for b, _ in deletion_loss if b is not None) if deletion_loss else None,
            "after": st.mean(a for _, a in deletion_loss if a is not None) if deletion_loss else None},
        "latency_ms": {
            "none_llm": {"p50": pct([r["llm_ms"] for r in none], .5), "p90": pct([r["llm_ms"] for r in none], .9)},
            "brief_llm": {"p50": pct([r["llm_ms"] for r in brief], .5), "p90": pct([r["llm_ms"] for r in brief], .9)},
            "shorten": {"p50": pct([r["shorten_ms"] for r in brief], .5),
                        "p90": pct([r["shorten_ms"] for r in brief], .9)},
            "stream_first": {"p50": pct([r["first_ms"] for r in strm], .5),
                             "p90": pct([r["first_ms"] for r in strm], .9)},
            "stream_total": {"p50": pct([r["total_ms"] for r in strm], .5),
                             "p90": pct([r["total_ms"] for r in strm], .9)}},
        "visible_chars_median": {
            "brief_before": pct([r["format"]["visible_chars_before"] for r in normal_b], .5),
            "brief_after": pct([r["format"]["visible_chars"] for r in normal_b], .5)},
        "per_run": {"none": pn, "brief": pb},
    }
    (OUT / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "per_run"}, ensure_ascii=False, indent=1))
    return 0


def sample(args) -> int:
    brief = _rows("brief")
    rng = random.Random(SEED)
    normal = [r for r in brief if not r["abstained"] and not r["llm_failed"]]
    shape = rng.sample(normal, min(30, len(normal)))
    shortened = [r for r in brief if (r["format"] or {}).get("shortened")]
    meaning = rng.sample(shortened, min(20, len(shortened)))
    out = {"seed": SEED,
           "shape": [{"run": r["run"], "qid": r["qid"], "answer": r["answer"]} for r in shape],
           "meaning": [{"run": r["run"], "qid": r["qid"], "original": r["first"], "shortened": r["answer"]}
                       for r in meaning]}
    (OUT / "samples.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"모양 {len(out['shape'])} · 줄인 답 {len(out['meaning'])}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("capture")
    r = sub.add_parser("record")
    r.add_argument("--arm", choices=("none", "brief"), required=True)
    r.add_argument("--runs", type=int, default=10)
    s = sub.add_parser("stream")
    s.add_argument("--base", default="http://localhost:8000")
    s.add_argument("--token", default="")
    sub.add_parser("judge")
    sub.add_parser("sample")
    args = ap.parse_args(argv)
    if args.cmd in ("capture", "record", "stream"):
        return asyncio.run({"capture": capture, "record": record, "stream": stream}[args.cmd](args))
    return {"judge": judge, "sample": sample}[args.cmd](args)


if __name__ == "__main__":
    raise SystemExit(main())
