"""재작성 수용 규칙 — 재작성 본문을 **수용 판정 전에** 로컬에만 모은다 (SPEC-nexus-rewrite-acceptance U1).

    build   세트를 결정적으로 만든다. 손으로 고르는 항목은 없다(SPEC §3.2).
              f34  기준선 이어 묻기 34건 그대로
              h1   2026-12-02 per-part `brief` 복합 질문 회차 3–9 의 첫 답에서, F34 와 같은 규칙
                   (필수 사실이 빠진 부분마다 하나)으로 만든 이어 묻기. 문장은 SPEC §3.2가 고정한 셋
              h2   Pack A 질문 중 30자 이하 전부, 회차 0 의 첫 답. 문장은 둘
    record  --set f34|h1|h2 --runs N : 재작성기의 시스템 프롬프트·사용자 프롬프트를 **그대로** 써서
            LLM 을 부르고, `_clean` 까지만 거친 후보 문자열을 적는다. 수용 판정(`_acceptable`)은
            하지 않는다 — 그것이 이 기록의 목적이다.

**기록은 커밋되지 않는다.** `tests/eval/local/` 은 `.gitignore` 에 있고, 이 스크립트는 그 아래
`rewrite-acceptance/` 밖에는 쓰지 않는다(`_out`, SPEC §5 I8).
세트 확인과 sha256 검증을 통과한 뒤 기록하며, 세트·모델·프롬프트가 같을 때만 이어서 기록한다.
**지출 0** — 유료 백엔드면 멈춘다(`require_free`).
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import inspect
import json
import os
import sys
from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nexus.search.history import ASSISTANT_TURN_BYTES, head_within  # noqa: E402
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
REFERENT_RULES = ("any_named_part", "not_applicable", "target_part_only")
CONCURRENCY = 3
MAX_TOKENS = 200
#: 클라이언트가 이력에 담는 어시스턴트 한 턴의 상한(`nexus/search/history.py`, #81). SPEC §4 가 이
#: 조건을 등록했다 — 재작성기는 첫 답의 앞 2 KiB 를 받는다.
CUT_BYTES = ASSISTANT_TURN_BYTES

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
    if OUT.resolve() != OUT or OUT not in path.parents:
        raise ValueError(f"기록은 {OUT} 아래에만 쓴다: {name!r}")
    return path


@contextmanager
def output_lock():
    """Serialize builds, approvals and recorders across processes."""
    path = _out(".lock")
    OUT.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as lock:
        try:
            if os.name == "nt":
                import msvcrt

                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise ValueError("다른 세트 생성, 확인 또는 기록 작업이 진행 중입니다.") from exc
        try:
            yield
        finally:
            if os.name == "nt":
                # msvcrt asks callers to unlock before closing; the OS release on close may lag.
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)


def write_atomic(path: Path, text: str) -> None:
    handle = NamedTemporaryFile(dir=path.parent, delete=False)
    temp = Path(handle.name)
    try:
        with handle:
            handle.write(text.encode("utf-8"))
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def read_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle]


def set_snapshot() -> dict[str, bytes]:
    return {name: _out(f"set-{name}.json").read_bytes() for name in SETS}


def set_hashes(snapshot: dict[str, bytes]) -> dict[str, str]:
    return {name: hashlib.sha256(data).hexdigest() for name, data in snapshot.items()}


def confirmation() -> dict:
    path = _out("sets-confirmation.json")
    data = json.loads(path.read_bytes()) if path.exists() else {}
    if not isinstance(data, dict):
        raise ValueError("세트 승인 파일 형식이 잘못되었습니다.")
    return data


def approved_snapshot() -> tuple[dict[str, bytes], dict]:
    snapshot = set_snapshot()
    decision = confirmation()
    if (decision.get("decision") != "confirmed" or decision.get("ambig") not in REFERENT_RULES
            or decision.get("sha256") != set_hashes(snapshot)):
        raise ValueError("현재 세트와 일치하는 승인이 없습니다. 확인 화면에서 다시 확인해 주세요.")
    return snapshot, decision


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


def check_source(rows, ids, runs, name: str) -> None:
    expected = {(run, qid) for run in runs for qid in ids}
    observed = set()
    for row in rows:
        key = (row["run"], row["qid"])
        if key not in expected:
            continue
        if key in observed or row.get("llm_failed") or not isinstance(row.get("answer"), str):
            raise ValueError(f"{name} 원본에 중복 또는 실패 회차가 있습니다: {key}")
        observed.add(key)
    if observed != expected:
        raise ValueError(f"{name} 원본에 {len(expected - observed)}건이 빠져 있습니다.")


def check_set(name: str, rows: list[dict]) -> dict[str, dict]:
    by_id = {row["id"]: row for row in rows}
    if len(by_id) != len(rows) or any(row["set"] != name for row in rows):
        raise ValueError(f"{name}에 중복 ID 또는 다른 세트의 스레드가 있습니다.")
    if (name == "f34" and len(rows) != 34) or (name != "f34" and len(rows) < 20):
        raise ValueError(f"{name}의 스레드 수가 사양을 충족하지 않습니다: {len(rows)}")
    return by_id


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
    comp = read_jsonl(COMPOSITE)
    packets = pickle.loads(PACKETS.read_bytes())
    check_source(comp, packets, H1_RUNS, "H1")
    h1 = assign(composite_items(comp, packets, labels, H1_RUNS), H1_PHRASES)
    pa = read_jsonl(PACKA)
    short_packa = {qid for qid, label in labels.items()
                   if label.get("answerable") and len(label["query"]) <= H2_MAX_CHARS}
    check_source(pa, short_packa, (0,), "H2")
    pa = [row for row in pa if row["qid"] in short_packa]
    h2 = assign(packa_items(pa, labels), H2_PHRASES)
    payloads = {}
    for name, rows in (("f34", f34), ("h1", h1), ("h2", h2)):
        check_set(name, rows)
        payloads[name] = json.dumps(rows, ensure_ascii=False, indent=1).encode("utf-8")
    with output_lock():
        decision = confirmation()
        hashes = set_hashes(payloads)
        if decision.get("decision") == "confirmed" and (
                decision.get("sha256") != hashes or set_snapshot() != payloads):
            raise ValueError("승인된 세트는 덮어쓸 수 없습니다. 확인 화면에서 다시 만들기를 선택해 주세요.")
        for name, payload in payloads.items():
            path = _out(f"set-{name}.json")
            if not path.exists() or path.read_bytes() != payload:
                write_atomic(path, payload.decode("utf-8"))
            print(f"  {name}: 스레드 {len(json.loads(payload))}건 sha256 {hashes[name]}")
    return 0


def history_of(thread: dict) -> list[dict]:
    return [{"role": "user", "content": thread["first_query"]},
            {"role": "assistant", "content": head_within(thread["first_answer"], CUT_BYTES)}]


def existing_records(path: Path, settings: dict, threads: dict[str, dict],
                     runs: int | None) -> tuple[list[dict], set[tuple[int, str]]]:
    rows = []
    done = set()
    if path.exists():
        for r in read_jsonl(path):
            if not isinstance(r, dict):
                raise ValueError(f"{path.name}: 기록 행 형식이 잘못되었습니다.")
            key = (r.get("run"), r.get("id"))
            thread = threads.get(key[1]) if isinstance(key[1], str) else None
            if runs is not None and type(key[0]) is int and key[0] >= runs:
                raise ValueError(f"{path.name}: 회차 {key[0]}까지 기록되어 있습니다. "
                                 f"--runs를 {key[0] + 1} 이상으로 주세요.")
            if (r.get("settings") != settings or type(key[0]) is not int or key[0] < 0
                    or not thread or r.get("query") != thread["followup"] or key in done
                    or r.get("set") != thread["set"] or not valid_outcome(r)):
                raise ValueError(f"{path.name}: 기존 기록의 설정 또는 행이 다릅니다. 새 기록에 섞을 수 없습니다.")
            done.add(key)
            rows.append(r)
    return rows, done


def valid_outcome(row: dict) -> bool:
    if not {"candidate", "error"} <= row.keys():
        return False
    return (isinstance(row["candidate"], str) and row["error"] is None
            or row["candidate"] is None and isinstance(row["error"], str))


async def record(args) -> int:
    if args.runs < 1:
        raise ValueError("--runs는 1 이상이어야 합니다.")
    with output_lock():
        snapshot, approval = approved_snapshot()
        return await record_approved(args, snapshot, approval)


async def record_approved(args, snapshot: dict[str, bytes], approval: dict) -> int:
    from nexus.llm.dev_spend import require_free
    from nexus.providers.llm import LLMService, _bridge_timeout
    from nexus.search import rewrite as R

    threads = check_set(args.set, json.loads(snapshot[args.set]))
    path = _out(f"rewrites-{args.set}.jsonl")
    llm = LLMService()
    require_free(llm, allow_paid=False, what="재작성 본문 기록")
    prompts = [R.SYSTEM_PROMPT, inspect.getsource(R._history_block), inspect.getsource(R.build_user_prompt),
               inspect.getsource(R._clean), inspect.getsource(head_within), inspect.getsource(history_of)]
    settings = {"sha256": approval["sha256"], "referent_rule": approval["ambig"],
                "provider": llm.provider, "model": llm.get_model_name(), "max_tokens": MAX_TOKENS,
                "bridge_timeout_s": _bridge_timeout(), "history_bytes": CUT_BYTES,
                "prompt_sha256": hashlib.sha256(json.dumps(prompts).encode()).hexdigest(),
                "bridge_sha256": hashlib.sha256(json.dumps([
                    os.environ.get(key, "") for key in ("NEXUS_LLM_BRIDGE_URL", "NEXUS_LLM_BRIDGE_SYSTEM_PLACEMENT")
                ]).encode()).hexdigest()}
    rows, done = existing_records(path, settings, threads, args.runs)
    for name in SETS:
        other_path = _out(f"rewrites-{name}.jsonl")
        if name != args.set and other_path.exists():
            existing_records(other_path, settings, check_set(name, json.loads(snapshot[name])), runs=None)
    sem = asyncio.Semaphore(CONCURRENCY)

    async def one(run: int, t: dict) -> dict:
        async with sem:
            history = history_of(t)
            try:
                result = await llm.generate_full(R.SYSTEM_PROMPT,
                                                 R.build_user_prompt(t["followup"], history),
                                                 max_tokens=MAX_TOKENS)
                text, error = R._clean(getattr(result, "text", "") or ""), None
            except Exception as e:  # noqa: BLE001 — 실패도 기록한다. 버리면 수용률이 부푼다
                text, error = None, type(e).__name__
            return {"set": args.set, "run": run, "id": t["id"], "query": t["followup"],
                    "candidate": text, "error": error, "settings": settings}

    for run in range(args.runs):
        todo = [t for t in threads.values() if (run, t["id"]) not in done]
        if not todo:
            continue
        new_rows = await asyncio.gather(*(one(run, t) for t in todo))
        _, current = approved_snapshot()
        if (current["sha256"], current["ambig"]) != (settings["sha256"], settings["referent_rule"]):
            raise ValueError("기록 도중 세트 승인 정보가 바뀌었습니다.")
        if all(r["error"] is not None for r in new_rows):
            # Every call failing points at the backend (expired login, full bridge queue), not the
            # rewriter. Writing these rows would occupy every slot and block a rerun from retrying.
            kinds = sorted({r["error"] for r in new_rows})
            raise ValueError(f"{args.set} 회차 {run}: 호출 {len(new_rows)}건이 모두 실패해 기록하지 않았습니다 "
                             f"({', '.join(kinds)}). 브리지와 로그인 상태를 확인한 뒤 다시 실행해 주세요.")
        rows.extend(new_rows)
        write_atomic(path, "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
        failed = sum(r["error"] is not None for r in new_rows)
        empty = sum(r["candidate"] == "" for r in new_rows)
        print(f"  {args.set} 회차 {run} {len(new_rows)}건 (호출 실패 {failed}, 빈 출력 {empty})", flush=True)
    if not any(r["candidate"] for r in rows):
        print(f"{args.set}: 라벨링할 재작성 본문이 없습니다.", file=sys.stderr)
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("build")
    r = sub.add_parser("record")
    r.add_argument("--set", choices=SETS, required=True)
    r.add_argument("--runs", type=int, default=5)
    args = ap.parse_args(argv)
    try:
        if args.cmd == "record":
            if args.runs < 1:
                r.error("--runs는 1 이상이어야 합니다.")
            return asyncio.run(record(args))
        return build(args)
    except (ValueError, OSError) as exc:
        print(f"✗ {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
