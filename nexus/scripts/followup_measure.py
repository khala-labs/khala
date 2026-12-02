"""이어 묻기 측정 — 지금 경로가 앞 답에서 빠진 사실을 되찾는가 (계획 records/plans/2026-12-03-followup-baseline.md).

    build   얼린 첫 답(답 형식 2026-12-02 per-part `brief`, 복합 질문 회차 0–2)에서 필수 사실이 빠진
            부분마다 이어 묻기 항목 하나를 만든다. 결정적이다.
    record  --arm full|cut|standalone|relaxed --runs N --base URL --token T :
            실제 `POST /search/answer` 에 묻고 **기록만** 한다(채점하지 않는다).
              full        이력 = [첫 질문, 첫 답 그대로], 질의 = "{n}번 부분을 더 자세히 알려 주세요."
              cut         같은 질의, 첫 답을 앞 2 KiB 로 자른 이력(웹·슬랙 클라이언트가 보내는 모양)
              standalone  이력 없음, 질의 = 그 부분의 원래 질문(상한)
              relaxed     full 과 같은 요청. 재작성 길이 배수 규칙을 끈 서버에 보낸다
    judge   기록을 읽어 계획 §3 의 값을 계산한다.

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
#: 측정마다 기록 폴더를 가른다 — 다른 측정의 기록과 섞이지 않게.
OUT = LOCAL / os.environ.get("FOLLOWUP_DIR", "followup-2026-12-03")
TENANT = "ko_eval_packa"
FIRST_RUNS = (0, 1, 2)
#: `relaxed` 의 요청은 `full` 과 같다. 다른 것은 서버다 — 재작성 길이 배수 규칙을 끈 채로 띄운다
#: (records/plans/2026-12-03-followup-rewrite-length.md).
ARMS = ("full", "cut", "standalone", "relaxed")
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


def _request(item: dict, arm: str) -> dict:
    if arm == "standalone":
        return {"query": item["part_query"], "tenant": TENANT, "answer_profile": "brief", "history": []}
    answer = item["first_answer"] if arm in ("full", "relaxed") else _head(item["first_answer"], CUT_BYTES)
    return {"query": f"{item['part_no']}번 부분을 더 자세히 알려 주세요.", "tenant": TENANT,
            "answer_profile": "brief",
            "history": [{"role": "user", "content": item["first_query"]},
                        {"role": "assistant", "content": answer}]}


async def record(args) -> int:
    import httpx

    items = json.loads((OUT / "items.json").read_text(encoding="utf-8"))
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
            r = await client.post(f"{args.base}/search/answer", json=_request(item, args.arm),
                                  headers=headers, timeout=900)
            body = r.json()
            data = body.get("data") or {}
            return {"arm": args.arm, "run": run, "id": item["id"], "status": r.status_code,
                    "answer": data.get("answer"), "llm_failed": data.get("llm_failed"),
                    "abstained": data.get("abstained"), "format": data.get("format"),
                    "unverified_citations": data.get("unverified_citations"),
                    "n_citations": len(data.get("citations") or []),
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
    if {"full", "relaxed", "standalone"} <= a.keys():
        floor = max(a["full"]["recovery_range"], a["relaxed"]["recovery_range"], 1 / n)
        diff = a["relaxed"]["recovery_mean"] - a["full"]["recovery_mean"]
        control = abs(a["standalone"]["recovery_mean"] - 0.982) <= floor
        report["rewrite_length"] = {
            "floor": floor, "relaxed_minus_full": diff, "control_within_floor": control,
            "remaining_gap": a["standalone"]["recovery_mean"] - a["relaxed"]["recovery_mean"],
            "verdict": ("cause" if diff > max(floor, 0.10) and control else
                        "not_cause" if diff <= floor else "inconclusive")}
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
    args = ap.parse_args(argv)
    if args.cmd == "record":
        return asyncio.run(record(args))
    return {"build": build, "judge": judge}[args.cmd](args)


if __name__ == "__main__":
    raise SystemExit(main())
