"""답 형식 프로필 재측정 (계획 records/plans/2026-12-02-answer-format-profile-remeasurement.md).

첫 측정(`answer_format_measure.py`, 2026-12-01)은 그 측정의 기록이라 고치지 않는다. 이 스크립트는 그
근거 묶음·감싸개·채점 함수를 가져다 쓰고, 재료 묶음 셋과 표기 분류를 더한다.

    capture   --set composite|unanswerable : 질의마다 검색을 **한 번** 돌려 근거 묶음을 저장한다.
              packa 묶음은 첫 측정의 근거 묶음을 그대로 복사한다(같은 근거).
    record    --set S --arm none|brief --runs N : 답을 만들어 **기록만** 한다.
    judge     --set S : 기록을 읽어 계획 §3 의 값을 계산한다.
    sample    줄인 답 20건(뜻 확인)을 시드로 뽑는다.

**지출 0** — 키리스 브리지만 쓴다(`require_free`). 기록은 `tests/eval/local/answer-format-2026-12-02/`.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import pickle
import random
import re
import shutil
import statistics as st
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.answer_format_measure import (  # noqa: E402
    CLEARANCE,
    CONCURRENCY,
    LABELS,
    PACKA_MANIFEST,
    TENANT,
    _Tap,
)
from scripts.answer_format_measure import OUT as FIRST_OUT  # noqa: E402
from scripts.ko_eval_answer_quality import facts_present  # noqa: E402
from scripts.ko_eval_labels import ManifestPack, check, expired, load  # noqa: E402
from scripts.ko_eval_packb import tenant_bodies  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
#: 기록 위치. 재측정마다 새 폴더를 쓴다 — 같은 파일에 덧붙이면 다른 지시문의 답이 섞인다.
#: `ANSWER_FORMAT_OUT` 로 폴더 이름만 바꾼다(기본값은 2026-12-02 재측정).
OUT = ROOT / "tests" / "eval" / "local" / os.environ.get("ANSWER_FORMAT_OUT", "answer-format-2026-12-02")
SEED = 20261202
SETS = ("packa", "composite", "unanswerable")

#: 표기 분류 — 판정이 아니라 **실패한 답을 나누는** 데 쓴다.
ROUND = re.compile(r"\(\s*출처\s*:")
EVIDENCE_NO = re.compile(r"근거\s*\d")


def composites(queries: list[dict]) -> list[dict]:
    """답할 수 있는 질의를 id 순으로 놓고 시드로 섞어 셋씩 묶는다. 남는 것은 버린다."""
    qs = sorted(queries, key=lambda q: q["id"])
    random.Random(SEED).shuffle(qs)
    out = []
    for i in range(0, len(qs) - len(qs) % 3, 3):
        a, b, c = qs[i:i + 3]
        out.append({"id": f"c{i // 3 + 1:02d}", "parts": [a["id"], b["id"], c["id"]],
                    "query": f"세 가지를 알려 주세요.\n1. {a['query']}\n2. {b['query']}\n3. {c['query']}",
                    "must_contain": (a.get("must_contain") or []) + (b.get("must_contain") or [])
                    + (c.get("must_contain") or [])})
    return out


def _dir(s: str) -> Path:
    return OUT / s


async def capture(args) -> int:
    d = _dir(args.set)
    d.mkdir(parents=True, exist_ok=True)
    if args.set == "packa":
        shutil.copyfile(FIRST_OUT / "packets.pkl", d / "packets.pkl")
        # 기본 프롬프트 글은 #73 에서 바뀌지 않았다 — 프로필 없는 기록은 같은 조건이라 다시 돌리지 않는다.
        shutil.copyfile(FIRST_OUT / "record-none.jsonl", d / "record-none.jsonl")
        print("✓ 첫 측정의 근거 묶음과 프로필 없는 기록을 복사했다")
        return 0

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
    if args.set == "composite":
        items = composites([q for q in labels["queries"] if q.get("answerable") and q["id"] not in stale])
    else:
        items = [{"id": q["id"], "query": q["query"], "must_contain": []}
                 for q in labels["queries"] if not q.get("answerable")]
    svc, cfg = embedding_service_from_config(), load_config()
    kept = {}
    for q in items:
        result = await hybrid.hybrid_search(q["query"], tenant=TENANT, clearance=CLEARANCE, top_k=10,
                                            embedding_svc=svc, config=cfg)
        if result.degraded:
            print(f"✗ 경로가 죽었다({result.degraded})")
            return 1
        packet = await packet_for_answer(result, TENANT, CLEARANCE, config=cfg, search=hybrid.hybrid_search,
                                         embedding_svc=svc, question=q["query"], pool=pool)
        kept[q["id"]] = {"query": q["query"], "packet": packet, "confidence": result.confidence,
                         "must_contain": q["must_contain"], "parts": q.get("parts")}
    (d / "packets.pkl").write_bytes(pickle.dumps(kept))
    print(f"✓ {args.set} 근거 묶음 {len(kept)}건 저장 — 만료 {len(stale)}건 제외")
    return 0


async def record(args) -> int:
    from nexus.llm.answer import generate_answer
    from nexus.llm.dev_spend import require_free
    from nexus.llm.prompts import PROFILES
    from nexus.providers.llm import LLMService

    llm = LLMService()
    require_free(llm, allow_paid=False, what="답 형식 재측정")
    d = _dir(args.set)
    kept = pickle.loads((d / "packets.pkl").read_bytes())
    # `brief` 실험군이 쓸 프로필. 기본은 `brief`; `ANSWER_FORMAT_PROFILE=brief-detail` 로 상한만 다른 프로필을 측정한다.
    profile = PROFILES[os.environ.get("ANSWER_FORMAT_PROFILE", "brief")] if args.arm == "brief" else None
    path = d / f"record-{args.arm}.jsonl"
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
            print(f"✗ {args.set}/{args.arm} 회차 {run}: 생성 실패가 있다 — 이 회차는 버리고 다시 돌린다")
            return 1
        with path.open("a", encoding="utf-8", newline="\n") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        print(f"  {args.set}/{args.arm} 회차 {run} {len(rows)}건", flush=True)
    return 0


def _rows(s: str, arm: str) -> list[dict]:
    p = _dir(s) / f"record-{arm}.jsonl"
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines()] if p.exists() else []


def _facts(must: list, text: str | None) -> float | None:
    if not must:
        return None
    hits = facts_present(must, text or "")
    return sum(hits) / len(hits)


def _cited(r: dict) -> int:
    return sum(1 for c in r["citations"] if c["verified"])


def shape_class(r: dict) -> str:
    """검증된 인용이 0건인 답을 표기로 나눈다."""
    a = r["answer"] or ""
    if r["abstained"]:
        return "abstained"
    if ROUND.search(a):
        return "round_bracket"
    if EVIDENCE_NO.search(a):
        return "evidence_number"
    if "[" in a:
        return "unresolved_bracket"
    return "no_citation_text"


def bare_tail(r: dict) -> bool:
    """끝 줄이 `출처:` 로 시작하고 대괄호가 있는데 출처 줄로 세지 않은 답."""
    f = r.get("format") or {}
    lines = [x for x in (r["answer"] or "").splitlines() if x.strip()]
    if not lines or f.get("sources_line") is not False:
        return False
    last = lines[-1].strip().lstrip("-* ").replace("**", "")
    return last.startswith("출처") and "[" in last


def _per_run(rows: list[dict], kept: dict, text_key: str = "answer") -> dict[int, dict]:
    out: dict[int, dict] = {}
    for run in sorted({r["run"] for r in rows}):
        rs = [r for r in rows if r["run"] == run]
        facts = [f for r in rs if (f := _facts(kept[r["qid"]]["must_contain"], r[text_key])) is not None]
        normal = [r for r in rs if not r["abstained"] and not r["llm_failed"]]
        out[run] = {"n": len(rs), "cited": sum(_cited(r) > 0 for r in rs) / len(rs),
                    "facts": st.mean(facts) if facts else None,
                    "within_cap": (sum(not r["format"]["over_cap"] for r in normal) / len(normal))
                    if normal and normal[0].get("format") else None}
    return out


def _pct(xs, p):
    xs = sorted(x for x in xs if x is not None)
    return xs[min(len(xs) - 1, int(round(p * (len(xs) - 1))))] if xs else None


def judge(args) -> int:
    d = _dir(args.set)
    kept = pickle.loads((d / "packets.pkl").read_bytes())
    none, brief = _rows(args.set, "none"), _rows(args.set, "brief")
    pn, pb = _per_run(none, kept), _per_run(brief, kept)
    nq = len(kept)
    floor_cited = max((max(v["cited"] for v in pn.values()) - min(v["cited"] for v in pn.values())) if pn else 0,
                      1 / nq)
    fn = [v["facts"] for v in pn.values() if v["facts"] is not None]
    fb = [v["facts"] for v in pb.values() if v["facts"] is not None]
    floor_facts = max(max(fn) - min(fn), 1 / nq) if fn else None
    normal_b = [r for r in brief if not r["abstained"] and not r["llm_failed"]]
    zero_b = [r for r in brief if _cited(r) == 0]
    zero_n = [r for r in none if _cited(r) == 0]
    shortened = [r for r in brief if (r["format"] or {}).get("shortened")]
    outcomes: dict[str, int] = {}
    for r in brief:
        o = str((r["format"] or {}).get("shorten_outcome"))
        outcomes[o] = outcomes.get(o, 0) + 1
    dist = {}
    for arm, rows in (("none", none), ("brief", brief)):
        c: dict[int, int] = {}
        for r in rows:
            c[_cited(r)] = c.get(_cited(r), 0) + 1
        dist[arm] = dict(sorted(c.items()))
    report = {
        "set": args.set, "n_queries": nq, "rows": {"none": len(none), "brief": len(brief)},
        "abstained": {"none": sum(r["abstained"] for r in none), "brief": sum(r["abstained"] for r in brief)},
        "within_cap": {
            "before": (sum(r["format"]["visible_chars_before"] <= r["format"]["cap"] for r in normal_b)
                       / len(normal_b)) if normal_b else None,
            "after": (sum(not r["format"]["over_cap"] for r in normal_b) / len(normal_b)) if normal_b else None},
        "cited_pooled": {"none": (1 - len(zero_n) / len(none)) if none else None,
                         "brief": (1 - len(zero_b) / len(brief)) if brief else None},
        "cited_floor": floor_cited,
        "cited_falls": bool(pn and pb and st.mean(v["cited"] for v in pn.values())
                            - st.mean(v["cited"] for v in pb.values()) > floor_cited),
        "facts": {"none": st.mean(fn) if fn else None, "brief": st.mean(fb) if fb else None,
                  "floor": floor_facts,
                  "falls": bool(fn and fb and st.mean(fn) - st.mean(fb) > floor_facts)},
        "zero_cited_brief": [{"run": r["run"], "qid": r["qid"], "class": shape_class(r)} for r in zero_b],
        "zero_cited_none": [{"run": r["run"], "qid": r["qid"], "class": shape_class(r)} for r in zero_n],
        "round_bracket_answers": {"none": sum(bool(ROUND.search(r["answer"] or "")) for r in none),
                                  "brief": sum(bool(ROUND.search(r["answer"] or "")) for r in brief)},
        "sources_line": {"brief": sum(bool((r["format"] or {}).get("sources_line")) for r in brief),
                         "bare_tail": sum(bare_tail(r) for r in brief)},
        "cited_distribution": dist,
        "shorten_outcomes": outcomes,
        "shortened_facts": {
            "n": len(shortened),
            "before": st.mean(f for r in shortened if (f := _facts(kept[r["qid"]]["must_contain"], r["first"]))
                              is not None) if shortened and kept[shortened[0]["qid"]]["must_contain"] else None,
            "after": st.mean(f for r in shortened if (f := _facts(kept[r["qid"]]["must_contain"], r["answer"]))
                             is not None) if shortened and kept[shortened[0]["qid"]]["must_contain"] else None},
        "visible_chars_median": {"before": _pct([r["format"]["visible_chars_before"] for r in normal_b], .5),
                                 "after": _pct([r["format"]["visible_chars"] for r in normal_b], .5)},
        "latency_ms": {"none_llm_p50": _pct([r["llm_ms"] for r in none], .5),
                       "brief_llm_p50": _pct([r["llm_ms"] for r in brief], .5),
                       "shorten_p50": _pct([r["shorten_ms"] for r in brief], .5),
                       "shorten_p90": _pct([r["shorten_ms"] for r in brief], .9)},
        "per_run": {"none": pn, "brief": pb},
    }
    (d / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "per_run"}, ensure_ascii=False, indent=1))
    return 0


def sample(args) -> int:
    shortened = [r | {"set": s} for s in SETS for r in _rows(s, "brief") if (r["format"] or {}).get("shortened")]
    rng = random.Random(SEED)
    picked = rng.sample(shortened, min(20, len(shortened)))
    queries = {s: pickle.loads((_dir(s) / "packets.pkl").read_bytes()) for s in SETS
               if (_dir(s) / "packets.pkl").exists()}
    out = {"seed": SEED, "n_shortened": len(shortened),
           "meaning": [{"set": r["set"], "run": r["run"], "qid": r["qid"],
                        "query": queries[r["set"]][r["qid"]]["query"],
                        "original": r["first"], "shortened": r["answer"]} for r in picked]}
    (OUT / "samples.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"줄인 답 {len(shortened)}건 중 {len(picked)}건")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("capture", "record", "judge"):
        p = sub.add_parser(name)
        p.add_argument("--set", choices=SETS, required=True)
        if name == "record":
            p.add_argument("--arm", choices=("none", "brief"), required=True)
            p.add_argument("--runs", type=int, default=10)
    sub.add_parser("sample")
    args = ap.parse_args(argv)
    if args.cmd in ("capture", "record"):
        return asyncio.run({"capture": capture, "record": record}[args.cmd](args))
    return {"judge": judge, "sample": sample}[args.cmd](args)


if __name__ == "__main__":
    raise SystemExit(main())
