"""이어 묻기 측정 — 지금 경로가 앞 답에서 빠진 사실을 되찾는가 (계획 records/plans/2026-12-03-followup-baseline.md).

    build   얼린 첫 답(답 형식 2026-12-02 per-part `brief`, 복합 질문 회차 0–2)에서 필수 사실이 빠진
            부분마다 이어 묻기 항목 하나를 만든다. 결정적이다.
    record  --arm full|cut|standalone --runs N --base URL --token T :
            실제 `POST /search/answer` 에 묻고 **기록만** 한다(채점하지 않는다).
              full        이력 = [첫 질문, 첫 답 그대로], 질의 = "{n}번 부분을 더 자세히 알려 주세요."
              cut         같은 질의, 첫 답을 앞 2 KiB 로 자른 이력(웹·슬랙 클라이언트가 보내는 모양)
              standalone  이력 없음, 질의 = 그 부분의 원래 질문(상한)
    judge   기록을 읽어 계획 §3 의 값을 계산한다.

U4 (SPEC-nexus-followup-answer-reference §6) 이 더하는 것:
    mint    얼린 첫 답과 그 근거 묶음으로 항목마다 토큰을 만든다 — **서버의 발급 함수**와 **서버의
            principal·읽기 범위 해석**을 그대로 쓴다. 측정 서버 컨테이너 안에서 같은 키로 돈다.
    refs    토큰이 가리킨 청크가 지금 전부 있고 정책을 통과하는지 본다. 하나라도 없으면 멈춘다.
    record  --arm token      full 과 같고 토큰을 더한다
            --arm unrelated  그 부분의 원래 질문 + **다른 복합 질문** 항목의 토큰(대조군)
    judge   --u4 : §6 의 바닥(full·token 두 범위)과 채택 규칙.

**지출 0** — 서버가 키리스 브리지로 답한다. 기록은 `tests/eval/local/followup-2026-12-03/`.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import statistics as st
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.ko_eval_answer_quality import facts_present  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
LABELS = ROOT / "tests" / "eval" / "ko" / "answer-labels.yaml"
LOCAL = ROOT / "tests" / "eval" / "local"
FIRST = LOCAL / "answer-format-2026-12-02-multipart" / "composite" / "record-brief.jsonl"
PACKETS = LOCAL / "answer-format-2026-12-02" / "composite" / "packets.pkl"
#: 기록 자리. 기본은 기준선(2026-12-03). U4 는 `FOLLOWUP_DIR=followup-u4` 로 따로 둔다 — 실험군 이름이
#: 같아서(full · standalone) 한 자리에 두면 두 측정의 기록이 섞인다.
OUT = LOCAL / os.environ.get("FOLLOWUP_DIR", "followup-2026-12-03")
TENANT = "ko_eval_packa"
FIRST_RUNS = (0, 1, 2)
ARMS = ("full", "cut", "standalone", "token", "unrelated")
CONCURRENCY = 3
#: 웹·슬랙 클라이언트가 이력에 담는 어시스턴트 한 턴의 상한(`nexus/search/history.py`, #81).
CUT_BYTES = 2 * 1024


def _head(text: str, max_bytes: int) -> str:
    """클라이언트와 같은 규칙으로 앞부분만 남긴다 — 글자 경계에서 자르고 `…` 를 붙인다."""
    if len(text.encode("utf-8")) <= max_bytes:
        return text
    budget, out, used = max_bytes - len("…".encode("utf-8")), [], 0
    for ch in text:
        n = len(ch.encode("utf-8"))
        if used + n > budget:
            break
        out.append(ch)
        used += n
    return "".join(out).rstrip() + "…"


def build(args) -> int:
    import pickle

    import yaml
    labels = {q["id"]: q for q in yaml.safe_load(LABELS.read_text(encoding="utf-8"))["queries"]}
    packets = pickle.loads(PACKETS.read_bytes())
    items = []
    for line in FIRST.read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        if r["run"] not in FIRST_RUNS:
            continue
        k = packets[r["qid"]]
        for n, part in enumerate(k["parts"], 1):
            must = labels[part]["must_contain"]
            hits = facts_present(must, r["answer"])
            if all(hits):
                continue
            items.append({"id": f"{r['qid']}-r{r['run']}-p{n}", "composite": r["qid"], "first_run": r["run"],
                          "part_no": n, "part_qid": part, "part_query": labels[part]["query"],
                          "first_query": k["query"], "first_answer": r["answer"], "must": must,
                          "missing": [i for i, h in enumerate(hits) if not h]})
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "items.json").write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"✓ 이어 묻기 항목 {len(items)}건")
    return 0


def _tokens() -> dict:
    p = OUT / "tokens.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def _unrelated_of(items: list[dict]) -> dict:
    """항목마다 **다른 복합 질문**의 항목 하나 — 결정적이다(정렬 순서로 한 칸 민 첫 후보)."""
    ids = sorted(it["id"] for it in items)
    comp = {it["id"]: it["composite"] for it in items}
    out = {}
    for i, k in enumerate(ids):
        for j in range(1, len(ids)):
            other = ids[(i + j) % len(ids)]
            if comp[other] != comp[k]:
                out[k] = other
                break
    return out


def _request(item: dict, arm: str, tokens: dict | None = None, unrelated: dict | None = None) -> dict:
    if arm in ("standalone", "unrelated"):
        req = {"query": item["part_query"], "tenant": TENANT, "answer_profile": "brief", "history": []}
        if arm == "unrelated":
            req["previous_answer_token"] = tokens[unrelated[item["id"]]]
        return req
    answer = item["first_answer"] if arm in ("full", "token") else _head(item["first_answer"], CUT_BYTES)
    return {"query": f"{item['part_no']}번 부분을 더 자세히 알려 주세요.", "tenant": TENANT,
            "answer_profile": "brief",
            "history": [{"role": "user", "content": item["first_query"]},
                        {"role": "assistant", "content": answer}],
            **({"previous_answer_token": tokens[item["id"]]} if arm == "token" else {})}


async def record(args) -> int:
    import httpx

    items = json.loads((OUT / "items.json").read_text(encoding="utf-8"))
    tokens = _tokens()
    unrelated = _unrelated_of(items)
    if args.arm in ("token", "unrelated") and len(tokens) != len(items):
        print("✗ 토큰이 없다 — mint 를 먼저 돌린다")
        return 1
    path = OUT / f"record-{args.arm}.jsonl"
    done = set()
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            done.add((r["run"], r["id"]))
    headers = {"Authorization": f"Bearer {args.token}"} if args.token else {}
    sem = asyncio.Semaphore(CONCURRENCY)

    async def one(run: int, item: dict, client):
        async with sem:
            t0 = time.time()
            r = await client.post(f"{args.base}/search/answer",
                                  json=_request(item, args.arm, tokens, unrelated),
                                  headers=headers, timeout=900)
            body = r.json()
            data = body.get("data") or {}
            return {"arm": args.arm, "run": run, "id": item["id"], "status": r.status_code,
                    "answer": data.get("answer"), "llm_failed": data.get("llm_failed"),
                    "abstained": data.get("abstained"), "format": data.get("format"),
                    "unverified_citations": data.get("unverified_citations"),
                    "n_citations": len(data.get("citations") or []),
                    "followup": data.get("followup"),
                    "total_ms": int((time.time() - t0) * 1000)}

    async with httpx.AsyncClient() as client:
        for run in range(args.runs):
            todo = [it for it in items if (run, it["id"]) not in done]
            if not todo:
                continue
            rows = await asyncio.gather(*(one(run, it, client) for it in todo))
            bad = [r for r in rows if r["status"] != 200 or r["llm_failed"]]
            if bad:
                print(f"✗ {args.arm} 회차 {run}: 실패 {len(bad)}건 — 이 회차는 버리고 다시 돌린다")
                return 1
            with path.open("a", encoding="utf-8", newline="\n") as f:
                for r in rows:
                    f.write(json.dumps(r, ensure_ascii=False) + "\n")
            print(f"  {args.arm} 회차 {run} {len(rows)}건", flush=True)
    return 0


def mint(args) -> int:
    """§6 — 얼린 첫 답마다 토큰. 서버와 **같은 함수**로: principal 해석 · 읽기 범위 · 발급 · refs 고르기."""
    import os
    import pickle

    from nexus.api import _auth_config, _resolve_read_scope
    from nexus.auth.deps import resolve_request_principal
    from nexus.llm import followup_token as F

    key = F.key_from_env()
    if key is None:
        print("✗ NEXUS_ANSWER_TOKEN_KEY 가 없다")
        return 1
    principal = resolve_request_principal("Bearer " + os.environ["NEXUS_DEV_TOKEN"], _auth_config())
    scope, _clearance, out = _resolve_read_scope(principal, TENANT, None)
    if out:
        print(f"✗ {TENANT} 가 읽기 범위 밖이다")
        return 1
    packets = pickle.loads(PACKETS.read_bytes())
    first = {}
    for line in FIRST.read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        first[(r["qid"], r["run"])] = r
    items = json.loads((OUT / "items.json").read_text(encoding="utf-8"))
    tokens, refs = {}, {}
    for it in items:
        r = first[(it["composite"], it["first_run"])]
        chosen = F.refs_from(r["citations"], packets[it["composite"]]["packet"].snippets)
        tokens[it["id"]] = F.issue(key=key, principal=principal.name, tenants=tuple(scope),
                                   clearance=principal.clearance, question=it["first_query"],
                                   refs=chosen)
        refs[it["id"]] = chosen
    (OUT / "tokens.json").write_text(json.dumps(tokens, indent=1), encoding="utf-8")
    (OUT / "token-refs.json").write_text(json.dumps(refs, indent=1), encoding="utf-8")
    n = sum(len(v) for v in refs.values())
    print(f"✓ 토큰 {len(tokens)}건 · refs {n}개 (항목당 최소 {min(map(len, refs.values()))})")
    return 0


async def check_refs(args) -> int:
    """§6 — 실행 전에: 토큰이 가리킨 청크가 지금 전부 있고 정책을 통과하는가. 하나라도 없으면 멈춘다."""
    import os

    from nexus import db
    from nexus.api import _auth_config, _resolve_read_scope
    from nexus.auth.deps import resolve_request_principal
    from nexus.search.section_fill import fill_for_chunks

    principal = resolve_request_principal("Bearer " + os.environ["NEXUS_DEV_TOKEN"], _auth_config())
    scope, _c, _o = _resolve_read_scope(principal, TENANT, None)
    refs = json.loads((OUT / "token-refs.json").read_text(encoding="utf-8"))
    wanted = sorted({r for v in refs.values() for r in v})
    await db.get_pool()
    rows = await fill_for_chunks(tuple(scope), principal.clearance, wanted)
    missing = sorted(set(wanted) - {r["rid"] for r in rows})
    if missing:
        print(f"✗ 정책을 통과하지 못한 ref {len(missing)}/{len(wanted)}개 — 재료를 다시 만든다: {missing[:5]}")
        return 1
    print(f"✓ ref {len(wanted)}개 모두 있음")
    return 0


def judge(args) -> int:
    items = {it["id"]: it for it in json.loads((OUT / "items.json").read_text(encoding="utf-8"))}
    n = len(items)
    report: dict = {"n_items": n, "arms": {}}
    for arm in ARMS:
        p = OUT / f"record-{arm}.jsonl"
        if not p.exists():
            continue
        rows = [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines()]
        per_run: dict[int, list[float]] = {}
        all_groups: dict[int, list[float]] = {}
        for r in rows:
            it = items[r["id"]]
            hits = facts_present(it["must"], r["answer"] or "")
            rec = sum(hits[i] for i in it["missing"]) / len(it["missing"])
            per_run.setdefault(r["run"], []).append(rec)
            all_groups.setdefault(r["run"], []).append(sum(hits) / len(hits))
        means = {k: st.mean(v) for k, v in per_run.items()}
        report["arms"][arm] = {
            "runs": len(means), "rows": len(rows),
            "recovery_mean": st.mean(means.values()),
            "recovery_range": max(means.values()) - min(means.values()),
            "all_groups_mean": st.mean(st.mean(v) for v in all_groups.values()),
            "abstained": sum(bool(r["abstained"]) for r in rows),
            "over_cap": sum(bool((r["format"] or {}).get("over_cap")) for r in rows),
            "zero_citations": sum(r["n_citations"] == 0 for r in rows),
            "unverified_citations": sum(r["unverified_citations"] or 0 for r in rows),
            "per_run": means,
        }
    a = report["arms"]
    if {"full", "standalone"} <= a.keys():
        floor = max(a["full"]["recovery_range"], 1 / n)
        gap = a["standalone"]["recovery_mean"] - a["full"]["recovery_mean"]
        report["floor"] = floor
        report["gap_full"] = gap
        report["verdict_full"] = ("today_suffices" if gap <= floor else
                                  "gap" if gap > max(floor, 0.10) else "inconclusive")
    if {"full", "cut"} <= a.keys():
        report["cut_minus_full"] = a["cut"]["recovery_mean"] - a["full"]["recovery_mean"]
        report["cut_hurts"] = report["cut_minus_full"] < -max(a["full"]["recovery_range"], 1 / n)
    if {"full", "token"} <= a.keys():
        floor = max(a["full"]["recovery_range"], a["token"]["recovery_range"], 1 / n)
        diff = a["token"]["recovery_mean"] - a["full"]["recovery_mean"]
        controls = all(abs(a[k]["recovery_mean"] - 0.982) <= floor
                       for k in ("standalone", "unrelated") if k in a)
        report["u4"] = {
            "floor": floor, "token_minus_full": diff, "controls_within_floor": controls,
            "remaining_gap": (a["standalone"]["recovery_mean"] - a["token"]["recovery_mean"]
                              if "standalone" in a else None),
            "verdict": ("keep" if diff > max(floor, 0.10) and controls else
                        "remove" if diff <= floor else "inconclusive"),
        }
        for arm in ("token", "unrelated"):
            if arm in a:
                rows = [json.loads(x) for x in (OUT / f"record-{arm}.jsonl").read_text(
                    encoding="utf-8").splitlines()]
                st_counts: dict[str, int] = {}
                for r in rows:
                    s = (r.get("followup") or {}).get("token_status", "none")
                    st_counts[s] = st_counts.get(s, 0) + 1
                a[arm]["token_status"] = st_counts
                a[arm]["refs_dropped"] = sum((r.get("followup") or {}).get("refs_dropped") or 0
                                             for r in rows)
    (OUT / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items()}, ensure_ascii=False, indent=1))
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("build")
    r = sub.add_parser("record")
    r.add_argument("--arm", choices=ARMS, required=True)
    r.add_argument("--runs", type=int, default=5)
    r.add_argument("--base", default="http://localhost:8000")
    r.add_argument("--token", default="")
    sub.add_parser("judge")
    sub.add_parser("mint")
    sub.add_parser("refs")
    args = ap.parse_args(argv)
    if args.cmd == "record":
        return asyncio.run(record(args))
    if args.cmd == "refs":
        return asyncio.run(check_refs(args))
    return {"build": build, "judge": judge, "mint": mint}[args.cmd](args)


if __name__ == "__main__":
    raise SystemExit(main())
