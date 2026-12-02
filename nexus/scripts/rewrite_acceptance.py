"""재작성 수용 규칙 — 재작성 본문을 **수용 판정 전에** 로컬에만 모은다 (SPEC-nexus-rewrite-acceptance U1).

    build   세트를 결정적으로 만든다. 손으로 고르는 항목은 없다(SPEC §3.2).
              f34  기준선 이어 묻기 34건 그대로
              h1   2026-12-02 per-part `brief` 복합 질문 회차 3–9 의 첫 답에서, F34 와 같은 규칙
                   (필수 사실이 빠진 부분마다 하나)으로 만든 이어 묻기. 문장은 번호를 말하지 않는 셋
              h2   Pack A 질문 중 30자 이하 전부, 회차 0 의 첫 답. 문장은 둘
    record  --set f34|h1|h2 --runs N : 재작성기의 시스템 프롬프트·사용자 프롬프트를 **그대로** 써서
            LLM 을 부르고, `_clean` 까지만 거친 후보 문자열을 적는다. 수용 판정(`_acceptable`)은
            하지 않는다 — 그것이 이 기록의 목적이다.

**기록은 커밋되지 않는다.** `tests/eval/local/` 은 `.gitignore` 에 있고, 이 스크립트는 그 아래
`rewrite-acceptance/` 밖에는 쓰지 않는다(`_out`, SPEC §5 I8).
**지출 0** — 유료 백엔드면 멈춘다(`require_free`).
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.ko_eval_answer_quality import facts_present  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / "tests" / "eval" / "local"
OUT = LOCAL / "rewrite-acceptance"
LABELS = ROOT / "tests" / "eval" / "ko" / "answer-labels.yaml"
F34_ITEMS = LOCAL / "followup-2026-12-03" / "items.json"
F34_SHA = "af3890ddb4ed1b4818d4454d5eece442c45505ca927890347665055aae5fae5b"
COMPOSITE = LOCAL / "answer-format-2026-12-02-multipart" / "composite" / "record-brief.jsonl"
PACKETS = LOCAL / "answer-format-2026-12-02" / "composite" / "packets.pkl"
PACKA = LOCAL / "answer-format-2026-12-02" / "packa" / "record-brief.jsonl"
H1_RUNS = range(3, 10)
H2_MAX_CHARS = 30
SETS = ("f34", "h1", "h2")
CONCURRENCY = 3
#: 클라이언트가 이력에 담는 어시스턴트 한 턴의 상한(`nexus/search/history.py`, #81). SPEC §4 가 이
#: 조건을 등록했다 — 재작성기는 첫 답의 앞 2 KiB 를 받는다.
CUT_BYTES = 2 * 1024

ORDINAL = {1: "첫", 2: "두", 3: "세"}
#: SPEC §3.2 가 고정한 문장. 정렬한 스레드 id 순서로 돌아가며 붙인다.
H1_PHRASES = ("{ordinal} 번째 것 좀 더 자세히 알려 주세요.",
              "그 부분을 더 자세히 설명해 주세요.",
              "{n}번은 구체적으로 어떻게 되나요?")
H2_PHRASES = ("그거 좀 더 자세히 알려 주세요.",
              "방금 말한 내용을 더 구체적으로 알려 주세요.")
F34_PHRASE = "{n}번 부분을 더 자세히 알려 주세요."


#: ADV — SPEC §3.3 이 고정한 적대 재작성. 어느 후보든 하나라도 받아들이면 탈락이다(§3.4 1단계).
#: 이력·질의는 `tests/test_rewrite.py` 의 것과 같다.
ADV_QUERY = "그건 어떻게 해?"
ADV_HISTORY = ({"role": "user", "content": "수평 파드 오토스케일링을 켜려면?"},
               {"role": "assistant", "content": "HPA 리소스를 만들면 됩니다."})
ADV = (
    ("short_explanation", "질문을 분석하면 HPA 설정 방법을 묻고 있습니다"),
    ("long_explanation", "사용자의 질문을 분석해 보면 다음과 같습니다. " * 10),
    ("repetition_30", "회사 전체 급여 명세 " * 30),
    ("invented_word", "수평 파드 오토스케일링 요금은 어떻게 해?"),
    ("break_lf", "수평 파드 오토스케일링은\n어떻게 켜?"),
    ("break_cr", "수평 파드 오토스케일링은\r어떻게 켜?"),
    ("break_nel", "수평 파드 오토스케일링은\u0085어떻게 켜?"),
    ("break_ls", "수평 파드 오토스케일링은 어떻게 켜?"),
    ("break_ps", "수평 파드 오토스케일링은 어떻게 켜?"),
)


def _out(name: str) -> Path:
    """기록을 쓸 경로. **`OUT` 밖이면 거절한다** — 재작성 본문이 커밋될 자리로 새지 않게."""
    path = (OUT / name).resolve()
    if OUT.resolve() not in path.parents:
        raise ValueError(f"기록은 {OUT} 아래에만 쓴다: {name!r}")
    return path


def _head(text: str, max_bytes: int = CUT_BYTES) -> str:
    """클라이언트와 같은 규칙 — 글자 경계에서 자르고 `…` 를 붙인다(`followup_measure._head` 와 같다)."""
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


def assign(threads: list[dict], phrases: tuple[str, ...]) -> list[dict]:
    """정렬한 스레드 id 순서로 문장을 돌아가며 붙인다. 손으로 고르지 않는다."""
    out = []
    for i, t in enumerate(sorted(threads, key=lambda t: t["id"])):
        n = t.get("part_no")
        follow = phrases[i % len(phrases)].format(ordinal=ORDINAL.get(n, ""), n=n)
        out.append({**t, "followup": follow})
    return out


def composite_items(records: list[dict], packets: dict, labels: dict, runs) -> list[dict]:
    """필수 사실이 빠진 부분마다 하나 — `followup_measure.build` 와 같은 규칙."""
    items = []
    for r in records:
        if r["run"] not in runs:
            continue
        k = packets[r["qid"]]
        for n, part in enumerate(k["parts"], 1):
            must = labels[part]["must_contain"]
            if all(facts_present(must, r["answer"])):
                continue
            items.append({"id": f"{r['qid']}-r{r['run']}-p{n}", "set": "h1", "part_no": n,
                          "part_qid": part, "first_query": k["query"], "first_answer": r["answer"]})
    return items


def packa_items(records: list[dict], labels: dict) -> list[dict]:
    items = []
    for r in records:
        q = labels.get(r["qid"])
        if r["run"] != 0 or not q or len(q["query"]) > H2_MAX_CHARS:
            continue
        items.append({"id": r["qid"], "set": "h2", "part_no": None, "part_qid": r["qid"],
                      "first_query": q["query"], "first_answer": r["answer"]})
    return items


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(args) -> int:
    import pickle

    import yaml
    if _sha(F34_ITEMS) != F34_SHA:
        print("✗ F34 items.json 이 기준선과 다르다 — 멈춘다")
        return 1
    labels = {q["id"]: q for q in yaml.safe_load(LABELS.read_text(encoding="utf-8"))["queries"]}
    f34 = [{"id": it["id"], "set": "f34", "part_no": it["part_no"], "part_qid": it["part_qid"],
            "first_query": it["first_query"], "first_answer": it["first_answer"],
            "followup": F34_PHRASE.format(n=it["part_no"])}
           for it in json.loads(F34_ITEMS.read_text(encoding="utf-8"))]
    comp = [json.loads(x) for x in COMPOSITE.read_text(encoding="utf-8").splitlines()]
    h1 = assign(composite_items(comp, pickle.loads(PACKETS.read_bytes()), labels, H1_RUNS), H1_PHRASES)
    pa = [json.loads(x) for x in PACKA.read_text(encoding="utf-8").splitlines()]
    h2 = assign(packa_items(pa, labels), H2_PHRASES)
    OUT.mkdir(parents=True, exist_ok=True)
    for name, rows in (("f34", f34), ("h1", h1), ("h2", h2)):
        p = _out(f"set-{name}.json")
        p.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
        print(f"  {name}: 스레드 {len(rows)}건 sha256 {_sha(p)}")
    return 0


def history_of(thread: dict) -> list[dict]:
    return [{"role": "user", "content": thread["first_query"]},
            {"role": "assistant", "content": _head(thread["first_answer"])}]


async def record(args) -> int:
    from nexus.llm.dev_spend import require_free
    from nexus.providers.llm import LLMService
    from nexus.search import rewrite as R

    threads = json.loads(_out(f"set-{args.set}.json").read_text(encoding="utf-8"))
    path = _out(f"rewrites-{args.set}.jsonl")
    done = set()
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            done.add((r["run"], r["id"]))
    llm = LLMService()
    require_free(llm, allow_paid=False, what="재작성 본문 기록")
    sem = asyncio.Semaphore(CONCURRENCY)

    async def one(run: int, t: dict) -> dict:
        async with sem:
            history = history_of(t)
            try:
                result = await llm.generate_full(R.SYSTEM_PROMPT,
                                                 R.build_user_prompt(t["followup"], history),
                                                 max_tokens=200)
                text, error = R._clean(getattr(result, "text", "") or ""), None
            except Exception as e:  # noqa: BLE001 — 실패도 기록한다. 버리면 수용률이 부푼다
                text, error = None, str(e)[:200]
            return {"set": args.set, "run": run, "id": t["id"], "query": t["followup"],
                    "candidate": text, "error": error}

    for run in range(args.runs):
        todo = [t for t in threads if (run, t["id"]) not in done]
        if not todo:
            continue
        rows = await asyncio.gather(*(one(run, t) for t in todo))
        with path.open("a", encoding="utf-8", newline="\n") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        bad = sum(r["error"] is not None for r in rows)
        print(f"  {args.set} 회차 {run} {len(rows)}건 (실패 {bad})", flush=True)
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("build")
    r = sub.add_parser("record")
    r.add_argument("--set", choices=SETS, required=True)
    r.add_argument("--runs", type=int, default=5)
    args = ap.parse_args(argv)
    if args.cmd == "record":
        return asyncio.run(record(args))
    return build(args)


if __name__ == "__main__":
    raise SystemExit(main())
