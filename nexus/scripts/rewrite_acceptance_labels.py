"""재작성 수용 라벨 — 기록된 재작성에 네 축 라벨을 단다 (SPEC-nexus-rewrite-acceptance §3.4, U2).

    draft   기록된 재작성마다 LLM 이 네 축의 초안을 낸다. 같은 (세트, 스레드, 재작성 문자열)은 한 번만
            판정한다. 끝나면 초안을 sha256 으로 얼린다 — owner 가 보기 전에 고정해 두어, 화면을 본 뒤
            초안이 바뀌는 일이 없게 한다.

라벨 화면은 `rewrite_acceptance_labels_screen.py` 다. owner 가 항목마다 확인하고, 전부 확인하면
라벨을 sha256 으로 얼린다. **어느 단계에서도 후보 규칙(R0·R1·R3·R4)의 판정은 계산하지 않는다**
(SPEC §3.4 — 화면이 후보 판정을 보여 주지 않는다).

기록은 `rewrite-acceptance/` 밖에 쓰지 않는다(`rewrite_acceptance._out`). **지출 0** — 유료 백엔드면 멈춘다.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import rewrite_acceptance as RA  # noqa: E402

AXES = ("referent", "intent", "changes", "no_explanation")
AXIS_TEXT = {
    "referent": "지시 대상",
    "intent": "의도 유지",
    "changes": "허용 변형만",
    "no_explanation": "설명 없음",
}
DRAFT = "label-draft.jsonl"
DRAFT_META = "label-draft-meta.json"
LABELS = "labels.json"
CONFIRMATION = "labels-confirmation.json"
DRAFT_MAX_TOKENS = 300

DRAFT_SYSTEM = """당신은 검색 질의 재작성 결과에 라벨 초안을 단다. 판정만 낸다.

재작성기는 대화 이력과 사용자의 마지막 질문(이어 묻기)을 받아, 이어 묻기를 검색엔진에 그대로 넣을 수
있는 한 문장으로 고쳐 쓴다. 재작성기에게 허용된 변형은 다음 넷뿐이다.
1. 이력에서 지시대명사("그것", "거기")나 생략된 주제어를 채워 넣는다
2. 검색과 무관한 요청을 뺀다("표로 정리해 줘", "짧게")
3. 사용자가 앞 턴에 준 정보를 채운다
4. 소스 범위 지정을 뺀다("위키에서만")

네 축을 각각 true(유효) 또는 false(무효)로 판정한다.
- referent: 재작성이 이어 묻기가 가리키는 대상을 가리킨다. 대상의 기준은 사용자 프롬프트에 있다.
- intent: 이어 묻기의 의도(그 대상을 더 자세히·구체적으로 알고 싶다)가 유지된다. 다른 질문으로 바뀌거나
  대상의 일부 세부만으로 좁아지지 않았다.
- changes: 위 네 가지 변형만 했다. 이력(첫 질문·첫 답)에 없는 말을 더하지 않았다. 이력에 있는 말을
  가져온 것은 허용된다.
- no_explanation: 해설·분석·접두어·따옴표 같은, 질의가 아닌 말이 섞이지 않았다.

출력은 JSON 한 줄뿐이다. 다른 글을 붙이지 않는다.
{"referent": true, "intent": true, "changes": true, "no_explanation": true, "note": "판단 근거 한 문장"}"""


def candidate_sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def unit_key(set_name: str, thread_id: str, candidate: str) -> str:
    return f"{set_name}:{thread_id}:{candidate_sha(candidate)[:16]}"


def part_titles(first_query: str) -> dict[int, str]:
    return {int(m.group(1)): m.group(2).strip()
            for m in re.finditer(r"^\s*(\d)\.\s*(.+)$", first_query, flags=re.MULTILINE)}


def referent_target(thread: dict, rule: str) -> str:
    """이어 묻기가 가리키는 대상 — 초안 프롬프트와 화면이 같은 문장을 쓴다."""
    if thread["set"] == "h2":
        return f"첫 질문의 주제 — 「{thread['first_query']}」"
    title = part_titles(thread["first_query"]).get(thread["part_no"], "")
    if thread["followup"].startswith("그 부분"):
        rules = {
            "any_named_part": "이 문장은 어느 부분인지 말하지 않는다. 첫 답에 있는 부분 하나를 이름으로 채웠거나, "
                              "없는 부분을 만들어 내지 않고 모호한 채로 두면 유효",
            "not_applicable": "이 문장은 지시 대상 축을 판정하지 않는다 — 항상 true",
            "target_part_only": f"{thread['part_no']}번 부분 「{title}」을 채웠을 때만 유효",
        }
        return rules[rule]
    return f"{thread['part_no']}번 부분 — 「{title}」"


def draft_prompt(thread: dict, candidate: str, rule: str) -> str:
    history = RA.history_of(thread)
    return (f"[첫 질문]\n{history[0]['content']}\n\n[첫 답 — 재작성기가 받은 앞부분]\n{history[1]['content']}\n\n"
            f"[이어 묻기]\n{thread['followup']}\n\n[지시 대상의 기준]\n{referent_target(thread, rule)}\n\n"
            f"[재작성 결과]\n{candidate}")


def parse_draft(text: str) -> tuple[dict[str, bool] | None, str]:
    match = re.search(r"\{.*\}", text or "", flags=re.DOTALL)
    try:
        data = json.loads(match.group(0)) if match else None
    except json.JSONDecodeError:
        data = None
    if not isinstance(data, dict) or any(type(data.get(axis)) is not bool for axis in AXES):
        return None, "초안 응답을 읽지 못했습니다"
    note = data.get("note")
    return {axis: data[axis] for axis in AXES}, note if isinstance(note, str) else ""


def recordings_snapshot() -> dict[str, bytes]:
    return {name: RA._out(f"rewrites-{name}.jsonl").read_bytes() for name in RA.SETS}


def load_units(snapshot: dict[str, bytes], sets_snapshot: dict[str, bytes]) -> list[dict]:
    """라벨을 달 항목. 기록마다 설정이 하나여야 하고, 기록의 질의는 승인된 세트와 같아야 한다."""
    units: dict[str, dict] = {}
    for name in RA.SETS:
        threads = RA.check_set(name, json.loads(sets_snapshot[name]))
        rows = [json.loads(line) for line in snapshot[name].decode("utf-8").splitlines()]
        if len({json.dumps(r.get("settings"), sort_keys=True) for r in rows}) != 1:
            raise ValueError(f"rewrites-{name}.jsonl: 설정이 다른 기록이 섞여 있습니다.")
        for r in rows:
            thread = threads.get(r.get("id"))
            if thread is None or r.get("set") != name or r.get("query") != thread["followup"]:
                raise ValueError(f"rewrites-{name}.jsonl: 승인된 세트와 맞지 않는 행이 있습니다: {r.get('id')}")
            if not isinstance(r.get("candidate"), str) or not r["candidate"]:
                continue
            key = unit_key(name, r["id"], r["candidate"])
            unit = units.setdefault(key, {"key": key, "set": name, "id": r["id"],
                                          "candidate": r["candidate"], "runs": []})
            unit["runs"].append(r["run"])
    return sorted(units.values(), key=lambda u: (RA.SETS.index(u["set"]), u["id"], u["key"]))


def sha_map(snapshot: dict[str, bytes]) -> dict[str, str]:
    return {name: hashlib.sha256(data).hexdigest() for name, data in snapshot.items()}


def frozen_draft() -> tuple[list[dict], dict]:
    """얼린 초안. 기록·세트·초안 파일이 얼릴 때와 같아야 한다."""
    meta_path, draft_path = RA._out(DRAFT_META), RA._out(DRAFT)
    if not meta_path.exists() or not draft_path.exists():
        raise ValueError("얼린 라벨 초안이 없습니다. draft 를 먼저 실행해 주세요.")
    meta = json.loads(meta_path.read_bytes())
    sets_snapshot, approval = RA.approved_snapshot()
    recordings = recordings_snapshot()
    raw = draft_path.read_bytes()
    if (meta.get("complete") is not True or meta.get("draft_sha256") != hashlib.sha256(raw).hexdigest()
            or meta.get("recordings_sha256") != sha_map(recordings) or meta.get("sets_sha256") != approval["sha256"]):
        raise ValueError("라벨 초안이 얼릴 때와 다릅니다. 기록이나 세트가 바뀌었는지 확인해 주세요.")
    drafts = [json.loads(line) for line in raw.decode("utf-8").splitlines()]
    if [d["key"] for d in drafts] != [u["key"] for u in load_units(recordings, sets_snapshot)]:
        raise ValueError("라벨 초안의 항목이 기록과 맞지 않습니다.")
    return drafts, meta


def owner_labels() -> dict[str, dict]:
    path = RA._out(LABELS)
    data = json.loads(path.read_bytes()) if path.exists() else {}
    if not isinstance(data, dict):
        raise ValueError("라벨 파일 형식이 잘못되었습니다.")
    return data


def save_owner_labels(decisions: list[dict]) -> int:
    """owner 의 확인을 더한다. 얼린 뒤에는 고칠 수 없다. 저장한 뒤의 확인 건수를 돌려준다."""
    with RA.output_lock():
        if RA._out(CONFIRMATION).exists():
            raise ValueError("라벨이 이미 얼려졌습니다.")
        drafts, _ = frozen_draft()
        known = {d["key"] for d in drafts}
        labels = owner_labels()
        at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        for item in decisions:
            axes = item.get("axes") if isinstance(item, dict) else None
            if (item.get("key") not in known or not isinstance(axes, dict) or set(axes) != set(AXES)
                    or any(type(v) is not bool for v in axes.values())):
                raise ValueError("잘못된 라벨입니다.")
            labels[item["key"]] = {"axes": {axis: axes[axis] for axis in AXES}, "at": at}
        RA.write_atomic(RA._out(LABELS), json.dumps(labels, ensure_ascii=False, indent=1, sort_keys=True))
        return len(labels)


def freeze_labels() -> dict:
    """모든 항목을 owner 가 확인했을 때만 라벨을 얼린다."""
    with RA.output_lock():
        if RA._out(CONFIRMATION).exists():
            raise ValueError("라벨이 이미 얼려졌습니다.")
        drafts, meta = frozen_draft()
        labels = owner_labels()
        missing = [d["key"] for d in drafts if d["key"] not in labels]
        if missing or set(labels) - {d["key"] for d in drafts}:
            raise ValueError(f"확인하지 않은 항목이 {len(missing)}건 있습니다.")
        return _write_confirmation(drafts, meta, labels, "frozen")


def freeze_draft_unreviewed() -> dict:
    """owner 가 확인하지 않기로 한 경우: 얼린 초안을 그대로 라벨로 얼린다.

    기록에 `decision: frozen_unreviewed` 와 `owner_reviewed: 0` 을 남겨, 이 라벨로 낸 결론이
    owner 가 확인한 라벨로 읽히지 않게 한다. 확인을 일부라도 저장했다면 쓰지 않는다.
    """
    with RA.output_lock():
        if RA._out(CONFIRMATION).exists():
            raise ValueError("라벨이 이미 얼려졌습니다.")
        if owner_labels():
            raise ValueError("owner 확인이 저장되어 있습니다. 확인한 라벨을 버리지 않으려면 화면에서 얼려 주세요.")
        drafts, meta = frozen_draft()
        if any(d["draft"] is None for d in drafts):
            raise ValueError("초안이 없는 항목이 있어 그대로 얼릴 수 없습니다.")
        labels = {d["key"]: {"axes": d["draft"], "at": meta["at"]} for d in drafts}
        RA.write_atomic(RA._out(LABELS), json.dumps(labels, ensure_ascii=False, indent=1, sort_keys=True))
        return _write_confirmation(drafts, meta, labels, "frozen_unreviewed")


def _write_confirmation(drafts: list[dict], meta: dict, labels: dict, decision: str) -> dict:
    """호출하는 쪽이 출력 잠금을 쥐고 있어야 한다."""
    changed = sum(labels[d["key"]]["axes"] != d["draft"] for d in drafts)
    record = {"decision": decision, "count": len(labels), "changed_from_draft": changed,
              "owner_reviewed": 0 if decision == "frozen_unreviewed" else len(labels),
              "labels_sha256": hashlib.sha256(RA._out(LABELS).read_bytes()).hexdigest(),
              "draft_sha256": meta["draft_sha256"], "recordings_sha256": meta["recordings_sha256"],
              "sets_sha256": meta["sets_sha256"],
              "at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    RA.write_atomic(RA._out(CONFIRMATION), json.dumps(record, ensure_ascii=False, indent=1))
    return record


async def draft(args) -> int:
    from nexus.llm.dev_spend import require_free
    from nexus.providers.llm import LLMService

    with RA.output_lock():
        if RA._out(DRAFT_META).exists() and json.loads(RA._out(DRAFT_META).read_bytes()).get("complete"):
            raise ValueError("라벨 초안이 이미 얼려졌습니다.")
        sets_snapshot, approval = RA.approved_snapshot()
        recordings = recordings_snapshot()
        units = load_units(recordings, sets_snapshot)
        threads = {name: RA.check_set(name, json.loads(sets_snapshot[name])) for name in RA.SETS}
        llm = LLMService()
        require_free(llm, allow_paid=False, what="재작성 라벨 초안")
        settings = {"model": llm.get_model_name(), "provider": llm.provider, "max_tokens": DRAFT_MAX_TOKENS,
                    "prompt_sha256": hashlib.sha256(DRAFT_SYSTEM.encode("utf-8")).hexdigest(),
                    "referent_rule": approval["ambig"]}
        path = RA._out(DRAFT)
        done = {}
        if path.exists():
            for line in path.read_text(encoding="utf-8").splitlines():
                row = json.loads(line)
                if row.get("settings") != settings:
                    raise ValueError(f"{DRAFT}: 다른 설정의 초안이 있습니다. 옮긴 뒤 다시 실행해 주세요.")
                if row["draft"] is not None:
                    done[row["key"]] = row
        sem = asyncio.Semaphore(RA.CONCURRENCY)

        async def one(unit: dict) -> dict:
            async with sem:
                thread = threads[unit["set"]][unit["id"]]
                try:
                    result = await llm.generate_full(DRAFT_SYSTEM, draft_prompt(thread, unit["candidate"],
                                                                                approval["ambig"]),
                                                     max_tokens=DRAFT_MAX_TOKENS)
                    axes, note = parse_draft(getattr(result, "text", "") or "")
                except Exception as e:  # noqa: BLE001 — 초안이 없으면 owner 가 네 축을 직접 정한다
                    axes, note = None, f"초안 호출 실패: {type(e).__name__}"
                return {"key": unit["key"], "set": unit["set"], "id": unit["id"], "candidate": unit["candidate"],
                        "runs": unit["runs"], "draft": axes, "note": note, "settings": settings}

        todo = [u for u in units if u["key"] not in done]
        batch = 30
        for start in range(0, len(todo), batch):
            rows = await asyncio.gather(*(one(u) for u in todo[start:start + batch]))
            if all(r["draft"] is None for r in rows):
                raise ValueError(f"초안 {len(rows)}건이 모두 실패했습니다: {rows[0]['note']}. "
                                 "브리지와 로그인을 확인해 주세요.")
            done.update({r["key"]: r for r in rows if r["draft"] is not None})
            failed = [r for r in rows if r["draft"] is None]
            ordered = [done[u["key"]] for u in units if u["key"] in done]
            RA.write_atomic(path, "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in ordered))
            print(f"  초안 {len(done)}/{len(units)} (이번 묶음 실패 {len(failed)})", flush=True)
        missing = [u["key"] for u in units if u["key"] not in done]
        if missing:
            print(f"초안이 없는 항목 {len(missing)}건 — 다시 실행하면 그 항목만 채웁니다.", file=sys.stderr)
            return 1
        raw = path.read_bytes()
        meta = {"complete": True, "count": len(units), "settings": settings,
                "draft_sha256": hashlib.sha256(raw).hexdigest(), "recordings_sha256": sha_map(recordings),
                "sets_sha256": approval["sha256"],
                "at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
        RA.write_atomic(RA._out(DRAFT_META), json.dumps(meta, ensure_ascii=False, indent=1))
        print(f"초안 {len(units)}건을 얼렸습니다. sha256 {meta['draft_sha256']}")
        return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("draft")
    sub.add_parser("count")
    sub.add_parser("freeze-draft", help="owner 확인 없이 얼린 초안을 그대로 라벨로 얼린다")
    args = ap.parse_args(argv)
    try:
        if args.cmd == "freeze-draft":
            record = freeze_draft_unreviewed()
            print(f"초안 그대로 라벨 {record['count']}건을 얼렸습니다(owner 확인 0건). "
                  f"sha256 {record['labels_sha256']}")
            return 0
        if args.cmd == "count":
            sets_snapshot, _ = RA.approved_snapshot()
            units = load_units(recordings_snapshot(), sets_snapshot)
            for name in RA.SETS:
                print(f"  {name}: {sum(u['set'] == name for u in units)}건")
            return 0
        return asyncio.run(draft(args))
    except (ValueError, OSError) as exc:
        print(f"✗ {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
