"""재작성 수용 라벨 (SPEC-nexus-rewrite-acceptance §3.4, U2).

지키는 것: 초안은 owner 가 보기 전에 얼린다 · 기록·세트가 바뀌면 초안을 쓰지 않는다 · 모든 항목을
owner 가 확인해야 라벨을 얼린다 · 얼린 뒤에는 고칠 수 없다 · 화면에 후보 규칙의 판정이 없다.
"""

from __future__ import annotations

import json
import sys
from importlib import import_module
from types import ModuleType, SimpleNamespace

import pytest

from scripts import rewrite_acceptance as RA
from scripts import rewrite_acceptance_labels as L
from scripts import rewrite_acceptance_labels_screen as screen

FIRST_QUERY = "세 가지를 알려 주세요.\n1. 볼륨 접근 모드\n2. 시크릿 만들기\n3. 노드어피니티"
VALID = {"referent": True, "intent": True, "changes": True, "no_explanation": True}


@pytest.fixture
def label_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(RA, "OUT", tmp_path.resolve())
    for name in RA.SETS:
        rows = [{"id": f"t{i:02d}", "set": name, "part_no": None if name == "h2" else 2, "first_query": FIRST_QUERY,
                 "first_answer": "첫 답", "followup": "그 부분을 더 자세히 설명해 주세요." if i == 0 else "2번은요?"}
                for i in range(34 if name == "f34" else 20)]
        (tmp_path / f"set-{name}.json").write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    snapshot = RA.set_snapshot()
    approval = {"decision": "confirmed", "ambig": "any_named_part", "sha256": RA.set_hashes(snapshot)}
    (tmp_path / "sets-confirmation.json").write_text(json.dumps(approval), encoding="utf-8")
    for name in RA.SETS:
        threads = json.loads(snapshot[name])
        rows = [{"set": name, "run": run, "id": t["id"], "query": t["followup"],
                 "candidate": f"{t['id']} 시크릿 만들기 자세히" if run < 2 else None,
                 "error": None if run < 2 else "ReadTimeout", "settings": {"model": "m"}}
                for run in range(3) for t in threads[:2]]
        (tmp_path / f"rewrites-{name}.jsonl").write_text(
            "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    return tmp_path


def fake_llm(monkeypatch, reply):
    async def generate(system, user, **kwargs):
        return SimpleNamespace(text=reply(user))

    async def gather(*coroutines):
        return [await coro for coro in coroutines]

    modules = {
        "nexus.llm.dev_spend": {"require_free": lambda *args, **kwargs: None},
        "nexus.providers.llm": {"LLMService": lambda: SimpleNamespace(
            provider="claude-code", get_model_name=lambda: "m", generate_full=generate)},
    }
    for name, fields in modules.items():
        module = ModuleType(name)
        vars(module).update(fields)
        monkeypatch.setitem(sys.modules, name, module)
        parent, _, attribute = name.rpartition(".")
        monkeypatch.setattr(import_module(parent), attribute, module, raising=False)
    monkeypatch.setattr(L.asyncio, "gather", gather)


def run(coro):
    with pytest.raises(StopIteration) as stopped:
        coro.send(None)
    return stopped.value.value


def draft(monkeypatch, reply=lambda user: json.dumps(dict(VALID, note="근거"))):
    fake_llm(monkeypatch, reply)
    return run(L.draft(SimpleNamespace()))


def test_units_skip_failed_calls_and_merge_identical_rewrites(label_dir):
    units = L.load_units(L.recordings_snapshot(), RA.set_snapshot())
    assert len(units) == 6
    assert all(u["runs"] == [0, 1] for u in units)


def test_units_refuse_recordings_with_mixed_settings(label_dir):
    path = label_dir / "rewrites-h1.jsonl"
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    rows[0]["settings"] = {"model": "other"}
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    with pytest.raises(ValueError, match="설정"):
        L.load_units(L.recordings_snapshot(), RA.set_snapshot())


def test_referent_target_names_the_part_and_the_ambiguous_rule():
    thread = {"set": "h1", "part_no": 2, "first_query": FIRST_QUERY, "followup": "2번은요?"}
    assert L.referent_target(thread, "any_named_part") == "2번 부분 — 「시크릿 만들기」"
    vague = dict(thread, followup="그 부분을 더 자세히 설명해 주세요.")
    assert "모호한 채로" in L.referent_target(vague, "any_named_part")
    assert "시크릿 만들기" in L.referent_target(vague, "target_part_only")
    assert "주제" in L.referent_target(dict(thread, set="h2"), "any_named_part")


@pytest.mark.parametrize("text", ["", "not json", '{"referent": true}', '{"referent": "yes", "intent": true, '
                                  '"changes": true, "no_explanation": true}'])
def test_unreadable_drafts_leave_the_axes_to_the_owner(text):
    assert L.parse_draft(text)[0] is None


def test_draft_reads_json_inside_extra_text():
    axes, note = L.parse_draft('```json\n{"referent": false, "intent": true, "changes": true, '
                               '"no_explanation": true, "note": "다른 부분"}\n```')
    assert axes == dict(VALID, referent=False) and note == "다른 부분"


def test_draft_is_frozen_and_bound_to_recordings_and_sets(label_dir, monkeypatch):
    assert draft(monkeypatch) == 0
    drafts, meta = L.frozen_draft()
    assert meta["complete"] and len(drafts) == 6 and drafts[0]["draft"] == VALID
    with pytest.raises(ValueError, match="이미 얼려"):
        draft(monkeypatch)
    path = label_dir / "rewrites-h2.jsonl"
    path.write_bytes(path.read_bytes() + b"")
    path.write_text(path.read_text(encoding="utf-8").replace("t00 시크릿", "t00 다른"), encoding="utf-8")
    with pytest.raises(ValueError, match="얼릴 때와 다릅니다"):
        L.frozen_draft()


def test_a_draft_batch_that_fails_entirely_is_not_written(label_dir, monkeypatch):
    with pytest.raises(ValueError, match="모두 실패"):
        draft(monkeypatch, reply=lambda user: "모르겠습니다")
    assert not (label_dir / L.DRAFT).exists()
    assert not (label_dir / L.DRAFT_META).exists()


def test_labels_freeze_only_after_every_item_is_confirmed(label_dir, monkeypatch):
    draft(monkeypatch)
    drafts, _ = L.frozen_draft()
    with pytest.raises(ValueError, match="잘못된 라벨"):
        L.save_owner_labels([{"key": "unknown", "axes": VALID}])
    with pytest.raises(ValueError, match="잘못된 라벨"):
        L.save_owner_labels([{"key": drafts[0]["key"], "axes": {"referent": True}}])
    assert L.save_owner_labels([{"key": d["key"], "axes": VALID} for d in drafts[:5]]) == 5
    with pytest.raises(ValueError, match="1건"):
        L.freeze_labels()
    L.save_owner_labels([{"key": drafts[5]["key"], "axes": dict(VALID, intent=False)}])
    record = L.freeze_labels()
    assert record["count"] == 6 and record["changed_from_draft"] == 1
    with pytest.raises(ValueError, match="이미 얼려"):
        L.save_owner_labels([{"key": drafts[0]["key"], "axes": VALID}])


def test_unreviewed_freeze_keeps_the_draft_and_says_nobody_checked(label_dir, monkeypatch):
    draft(monkeypatch)
    drafts, _ = L.frozen_draft()
    L.save_owner_labels([{"key": drafts[0]["key"], "axes": VALID}])
    with pytest.raises(ValueError, match="owner 확인이 저장"):
        L.freeze_draft_unreviewed()
    (label_dir / L.LABELS).unlink()
    record = L.freeze_draft_unreviewed()
    assert record["decision"] == "frozen_unreviewed" and record["owner_reviewed"] == 0
    assert record["count"] == 6 and record["changed_from_draft"] == 0
    assert all(v["axes"] == VALID for v in L.owner_labels().values())
    with pytest.raises(ValueError, match="이미 얼려"):
        L.freeze_draft_unreviewed()


def test_screen_shows_drafts_but_no_candidate_verdicts(label_dir, monkeypatch):
    draft(monkeypatch)
    page = screen.page_html(0)
    assert "t00 시크릿 만들기 자세히" in page and "확인 0 / 6건" in page
    for verdict in ("R0", "R1", "R3(", "R4(", "accept", "reject", "_acceptable"):
        assert verdict not in page
