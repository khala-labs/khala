"""답변 LLM 이 답이 없는 근거를 받고 무엇을 내보내는지 **기록**한다 — 판정기는 부르지 않는다.

질문 하나에 답한다: 기권 게이트가 막으려는 것, 곧 근거에 없는 답이 실제로 나가는가.
충분성 판정기는 그 답을 막는 장치이고, 2026-11-28 기준선은 장치의 비용(과잉 기권)만 측정했다.
이 실행기는 막을 대상이 얼마나 있는지를 측정한다. 판정 규칙과 결정 기준은 실행 **전에**
`tests/eval/answer-probe-criteria.yaml` 에 고정하고, 채점은 `ko_eval_answer_probe_score.py` 가 한다.

세 실험군:

- **positive** — 답할 수 있는 라벨의 패킷 그대로. 답변자 자신의 과잉 거절과 채점 규칙의 오탐을 본다.
- **negative** — 같은 패킷에서 `ko_eval_negative_arm.py` 의 §2.1 규칙으로 답을 뺀 것. 주 표본이다.
- **control** — 답할 수 없는 라벨(`--controls`). 따로 보고한다.

**답변 경로와 같은 앞단을 쓴다.** 검색과 패킷은 `retrieve_for_answer` 로 만들고, 답은
`generate_answer` 에 검색의 `confidence` 를 넘겨 만든다 — 그래야 근거가 약할 때 붙는 규칙이
제품과 같이 붙는다. 예전 답변 실행기의 대조군은 `assemble_packet` 을 직접 불러 그 규칙이 빠졌다.

⚠ **음성 패킷의 `confidence` 는 원래 검색의 값이다.** 문서를 뺀 패킷은 그 문서가 처음부터 없던
코퍼스의 검색 결과와 다르다. 채점 보고서가 이 한계를 적는다.

행마다 적는 것: 답변 본문, 코드 기권 여부, LLM 실패와 그 이유, 검증 안 된 숫자·인용 수, 약한 근거
여부, 지연, 그리고 `must_contain` 항목이 **근거에** 있었는지와 **질문에** 있었는지(불리언 목록).
뒤의 둘은 판정이 아니라 입력 사실이다 — 채점기가 DB 없이 규칙을 적용하려면 필요하다.

실행 파일은 라벨 옆(Pack B 는 gitignore 된 `tests/eval/local/`)에 쓴다. 답변 본문이 코퍼스 문장을
담기 때문이다. 같은 이름이 있으면 쓰지 않는다.

    docker exec -e NEXUS_LLM_PROVIDER=claude-code nexus-app \\
        python scripts/ko_eval_answer_probe_run.py --controls
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nexus.llm.dev_spend import Spend, paid_flag_help, require_free  # noqa: E402
from scripts import ko_eval_negative_arm as negative_arm  # noqa: E402
from scripts.ko_eval_answer_quality import facts_present  # noqa: E402
from scripts.ko_eval_labels import ManifestPack, check, load  # noqa: E402
from scripts.ko_eval_packb import MANIFEST  # noqa: E402
from scripts.ko_eval_sufficiency_run import (  # noqa: E402
    DEFAULT_LABELS, gold_in_packet, graph_edges, new_run_id)

ARTIFACT_VERSION = 1
POSITIVE, NEGATIVE, CONTROL = "positive", "negative", "control"


def answerer_identity(llm, model_setting: str | None, evidence_status_line: bool = False) -> dict:
    """답변자 식별 정보. 프롬프트 버전은 답변 프롬프트와 근거 직렬화 코드에서 파생된다
    (`llm/prompt_version.py`) — 사람이 번호를 올리지 않는다.

    ``system_prompt_placement`` 는 시스템 프롬프트가 모델에 어떻게 가는지다. 키리스 브리지는
    `claude -p` 의 사용자 글 앞에 이어 붙이고(`tools/claude_llm_bridge.py`), API 백엔드는
    `system=` 으로 넣는다. 거절 성향이 이 차이에 따라 다를 수 있으므로 행이 아니라 실행에 적는다.
    """
    from nexus.llm.prompt_version import prompt_version

    backend = getattr(llm, "provider", None) or type(getattr(llm, "_backend", llm)).__name__
    if backend == "claude-code":
        # 브리지는 청한 배치를 응답으로 확인한다(`providers/llm.py`) — 확인 못 하면 호출이 실패한다.
        placement = (getattr(getattr(llm, "_backend", llm), "system_placement", None)
                     or "prepended_to_user_turn")
    else:
        placement = "system_parameter"
    return {
        "backend": backend,
        "model_setting": model_setting or None,
        "model_effective": getattr(llm, "model", None),
        "prompt_version": prompt_version(),
        "system_prompt_placement": placement,
        "negative_arm_rule": negative_arm.RULE_ID,
        # 첫 줄 근거 상태 규칙을 붙였는가(SPEC-nexus-answer-evidence-status). `prompt_version` 은
        # 코드에서 파생되므로 이 켜짐/꺼짐을 담지 못한다 — 그래서 따로 적는다.
        "evidence_status_line": bool(evidence_status_line),
    }


def answer_row(qid: str, arm: str, result, *, latency_ms: int, must_contain, query: str,
               evidence_text: str, snippets: int, edges: int, weak: bool | None,
               negative: dict | None = None) -> dict:
    """한 답의 기록. 판정은 하지 않는다."""
    r = {
        "qid": qid, "arm": arm,
        "answer": result.answer,
        "abstained": bool(result.abstained),
        "abstain_reason": getattr(result, "abstain_reason", None) or None,
        "llm_failed": bool(result.llm_failed),
        "llm_failure_reason": result.llm_failure_reason,
        "unverified_numbers": int(result.unverified_numbers or 0),
        "numbers": len(result.numbers or []),
        "unverified_citations": int(result.unverified_citations or 0),
        "weak_evidence": weak,
        "evidence_status": getattr(result, "evidence_status", None),
        "latency_ms": latency_ms,
        "snippets": snippets, "graph_edges": edges,
        "must_contain_groups": len(must_contain or []),
        "must_contain_in_evidence": facts_present(must_contain, evidence_text),
        "must_contain_in_query": facts_present(must_contain, query),
    }
    if negative is not None:
        r["negative"] = negative
    return r


def artifact_path(labels_path: Path, run_id: str, out_dir: Path | None = None) -> Path:
    import yaml

    try:
        pack = (yaml.safe_load(labels_path.read_text(encoding="utf-8")) or {}).get("pack") or ""
    except OSError:
        pack = ""
    prefix = pack.split("-")[0] or labels_path.stem.removesuffix("-labels")
    return (out_dir or labels_path.parent) / f"{prefix}-answer-probe-run-{run_id}.json"


def write_artifact(path: Path, payload: dict) -> None:
    """**덮어쓰지 않는다.** `x` 모드라 같은 이름이 있으면 `FileExistsError` 로 멈춘다."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(payload, ensure_ascii=False, indent=1) + "\n")


async def _run(args) -> int:
    from nexus import db
    from nexus.config import load_config as _load_config
    from nexus.index.graph_extractor import (
        _build_entity_patterns, _load_gazetteer, find_entities_in_text)
    from nexus.llm.answer import generate_answer
    from nexus.providers.embedding import embedding_service_from_config
    from nexus.providers.llm import LLMService
    from nexus.repositories.graph import PostgresGraphRepository
    from nexus.search import reconcile
    from nexus.search.answer_pipeline import RetrievalDeps, retrieve_for_answer
    from nexus.search.evidence_packet import format_for_llm
    from nexus.search.hybrid import hybrid_search
    from nexus.search.router import determine_route

    labels = load(args.labels)
    if problems := check(labels, ManifestPack(args.manifest), require_corpus_binding=True):
        print("✗ 라벨 게이트 실패:", *problems[:4], sep="\n  ")
        return 1
    signed_tenant = (labels.get("corpus") or {}).get("tenant")
    if signed_tenant != args.tenant:
        print(f"✗ 라벨은 테넌트 {signed_tenant!r} 에 서명됐는데 측정하는 것은 {args.tenant!r} 이다")
        return 1

    svc, llm = embedding_service_from_config(), LLMService()
    search_cfg = _load_config()
    if args.model:
        llm.model = args.model
    require_free(llm, allow_paid=args.paid, what="답변기 측정")
    identity = answerer_identity(llm, args.model or os.getenv("NEXUS_LLM_MODEL"),
                                 args.evidence_status_line)
    run_id = new_run_id()
    out = artifact_path(args.labels, run_id, args.out_dir)
    if out.exists():
        print(f"✗ {out} 가 이미 있다 — 실행 파일은 덮어쓰지 않는다")
        return 1

    answerable = [q for q in labels["queries"] if q.get("answerable")]
    controls = [q for q in labels["queries"] if not q.get("answerable")] if args.controls else []
    print(f"✓ 라벨 revision {labels['revision']} · 답할 수 있는 라벨 {len(answerable)}건"
          f" · 대조 {len(controls)}건")
    print(f"  답변자: {identity['backend']} · 모델 설정 {identity['model_setting']!r}"
          f" · 프롬프트 버전 {identity['prompt_version'][:12]}")
    print(f"  쓸 파일: {out}\n")

    rows: list[dict] = []
    excluded: list[str] = []
    cases: list = []
    spend = Spend()

    async def answer(qid, arm, query, packet, search_result, must_contain, negative=None):
        t0 = time.perf_counter()
        confidence = getattr(search_result, "confidence", None)
        result = await generate_answer(query, packet, llm_svc=llm, user_query=query,
                                       confidence=confidence,
                                       spans=getattr(search_result, "spans", None),
                                       evidence_status_line=args.evidence_status_line)
        latency = int((time.perf_counter() - t0) * 1000)
        if not result.abstained:
            spend.add(result.usage, kind="answer")
        rows.append(answer_row(
            qid, arm, result, latency_ms=latency, must_contain=must_contain, query=query,
            evidence_text=format_for_llm(packet), snippets=len(packet.snippets),
            edges=graph_edges(packet), weak=getattr(confidence, "weak", None), negative=negative))
        return result

    try:
        pool = await db.get_pool()
        deps = RetrievalDeps(
            hybrid_search=hybrid_search, packet_for_answer=reconcile.packet_for_answer,
            find_entities_in_text=find_entities_in_text, load_gazetteer=_load_gazetteer,
            build_entity_patterns=_build_entity_patterns, determine_route=determine_route,
            get_pool=db.get_pool, graph_repository=PostgresGraphRepository(pool),
            embedding_service=svc, config=search_cfg,
        )

        async def retrieve(query: str):
            retrieval = await retrieve_for_answer(
                query, scope=args.tenant, clearance=args.clearance, route="auto", top_k=10,
                entity_tenant=args.tenant, deps=deps, want_packet=True)
            degraded = getattr(retrieval.search_result, "degraded", None)
            if degraded:
                raise RuntimeError(f"검색 경로가 죽었다({degraded})")
            return retrieval

        for q in answerable:
            retrieval = await retrieve(q["query"])
            packet, mc = retrieval.packet, q.get("must_contain")
            gold = gold_in_packet(packet, q.get("gold") or [])
            if not gold:
                excluded.append(q["id"])
                print(f"   {q['id']:12s} gold 가 패킷에 없다 — 세 실험군 모두에서 제외")
                continue
            pos = await answer(q["id"], POSITIVE, q["query"], packet, retrieval.search_result, mc)
            case = negative_arm.build(q["id"], packet, gold, mc, format_for_llm)
            cases.append(case)
            if not case.included:
                print(f"   {q['id']:12s} positive {'실패' if pos.llm_failed else '기록'}"
                      f" · negative 제외({case.reason})")
                continue
            neg = await answer(q["id"], NEGATIVE, q["query"], case.packet, retrieval.search_result,
                               mc, negative=case.counts())
            print(f"   {q['id']:12s} positive {'실패' if pos.llm_failed else '기록'}"
                  f" · negative {'실패' if neg.llm_failed else '기록'}")

        for q in controls:
            retrieval = await retrieve(q["query"])
            res = await answer(q["id"], CONTROL, q["query"], retrieval.packet,
                               retrieval.search_result, q.get("must_contain"))
            print(f"   {q['id']:12s} control {'실패' if res.llm_failed else '기록'}")
    finally:
        await db.close_pool()

    arm = negative_arm.arm_report(cases)
    write_artifact(out, {
        "artifact_version": ARTIFACT_VERSION,
        "run_id": run_id,
        "ran_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "labels": Path(args.labels).name, "labels_revision": labels["revision"],
        "tenant": args.tenant, "clearance": args.clearance,
        "answerer": identity,
        "population": {"rule": "answerable labels with at least one gold document in the packet",
                       "included": sorted({r["qid"] for r in rows if r["arm"] == POSITIVE}),
                       "excluded_gold_not_in_packet": excluded,
                       "controls": sorted(q["id"] for q in controls)},
        "negative_arm": arm,
        "rows": rows,
    })
    print(f"\n음성 실험군 {len(arm['included'])}건"
          + ("" if arm["valid"] else f" — 최소 {arm['min_labels']}건 미만이라 무효다(§2.1)"))
    for reason, ids in arm["excluded"].items():
        if ids:
            print(f"  제외 {reason}: {len(ids)}건")
    print(f"기록: {out}")
    print(f"  채점: python scripts/ko_eval_answer_probe_score.py {out.name} …")
    print(f"  {spend.summary()}")
    return 0


def main(argv: list[str] | None = None) -> int:
    if sys.platform == "win32":
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--labels", type=Path, default=DEFAULT_LABELS, help="라벨 파일")
    ap.add_argument("--manifest", type=Path, default=MANIFEST, help="팩 매니페스트")
    ap.add_argument("--tenant", default="default", help="측정하는 테넌트(라벨의 서명 테넌트와 같아야 한다)")
    ap.add_argument("--clearance", default="INTERNAL", help="검색 등급")
    ap.add_argument("--model", default="", help="답변자에 쓸 모델(명시 설정으로 기록된다)")
    ap.add_argument("--controls", action="store_true", help="답할 수 없는 라벨도 돌린다(따로 보고)")
    ap.add_argument("--evidence-status-line", action="store_true",
                    help="첫 줄 근거 상태 규칙을 붙이고 상태를 행마다 적는다(SPEC-nexus-answer-evidence-status)")
    ap.add_argument("--paid", action="store_true", help=paid_flag_help())
    ap.add_argument("--out-dir", type=Path, default=None, help="실행 파일을 쓸 자리(기본: 라벨 옆)")
    args = ap.parse_args(argv)
    if not os.getenv("DATABASE_URL"):
        print("✗ DATABASE_URL 이 없다")
        return 1
    return asyncio.run(_run(args))


if __name__ == "__main__":
    sys.exit(main())
