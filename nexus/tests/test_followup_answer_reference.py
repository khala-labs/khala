"""이어 묻기 참조 토큰 (SPEC-nexus-followup-answer-reference §5 I1–I9).

토큰은 **앞 질문과 청크 id** 만 싣는다. 앞 답 본문은 턴을 넘지 않는다(I3). 검사에 실패한 토큰은
오늘의 경로와 같고(I2), 지금 질문이 부분을 가리키지 않으면 효과가 없다(I8). refs 는 지금
요청자의 정책으로 다시 가져온다(I4).
"""

from __future__ import annotations

import base64
import inspect
import json
from types import SimpleNamespace

import pytest

from nexus.llm import followup_token as F
from nexus.llm.prompts import (PREVIOUS_QUESTION_HEADER, PROFILES, build_prompts,
                               build_user_prompt)

KEY = F.Key(kid="1", secret=b"test-secret")
NOW = 1_800_000_000
Q = "Secret 의 종류, 볼륨 마운트 방법, 그리고 RBAC 제한을 알려 주세요."


def _issue(**over):
    args = dict(key=KEY, principal="alice", tenants=("ko_eval_packa",), clearance="INTERNAL",
                question=Q, refs=["c1", "c2"], now=NOW)
    args.update(over)
    return F.issue(**args)


def _check(token, **over):
    args = dict(key=KEY, principal="alice", tenants=("ko_eval_packa",), clearance="INTERNAL",
                query="2번 부분을 더 자세히 알려 주세요.", now=NOW + 60)
    args.update(over)
    return F.check(token, **args)


def _tamper_payload(token: str, **fields) -> str:
    body, mac = token.split(".")
    payload = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
    payload.update(fields)
    raw = F.payload_bytes(payload)
    return base64.urlsafe_b64encode(raw).decode().rstrip("=") + "." + mac


# ── 발급과 검사 (I2) ──────────────────────────────────────────────────────────

def test_a_fresh_token_is_accepted_and_carries_question_and_refs():
    c = _check(_issue())
    assert c.accepted and c.question == Q and c.refs == ["c1", "c2"]


@pytest.mark.parametrize("make, status", [
    (lambda t: _tamper_payload(t, question="다른 질문"), F.BAD_SIGNATURE),
    (lambda t: t[:-2] + ("AA" if t[-2:] != "AA" else "BB"), F.BAD_SIGNATURE),
    (lambda t: "not-a-token", F.BAD_SIGNATURE),
])
def test_a_tampered_token_is_rejected(make, status):
    assert _check(make(_issue())).status == status


def test_an_expired_token_is_rejected():
    assert _check(_issue(), now=NOW + F.TTL_S).status == F.EXPIRED


@pytest.mark.parametrize("over", [
    {"principal": "bob"},
    {"tenants": ("ko_eval_packa", "default")},
    {"clearance": "RESTRICTED"},
])
def test_a_token_is_bound_to_principal_scope_and_clearance(over):
    assert _check(_issue(), **over).status == F.OTHER_PRINCIPAL


def test_scope_is_compared_as_a_set():
    token = _issue(tenants=("b", "a"))
    assert _check(token, tenants=("a", "b")).accepted


def test_a_wrong_version_or_use_is_bad_format():
    for field in ({"v": 2}, {"use": "other"}):
        body = F.payload_bytes({**json.loads(_raw(_issue())), **field})
        token = (base64.urlsafe_b64encode(body).decode().rstrip("=") + "."
                 + base64.urlsafe_b64encode(F._mac(KEY, body)).decode().rstrip("="))
        assert _check(token).status == F.BAD_FORMAT


def test_another_key_id_is_rejected():
    assert _check(_issue(key=F.Key(kid="2", secret=KEY.secret))).status == F.BAD_SIGNATURE


def test_no_key_accepts_nothing():
    assert _check(_issue(), key=None).status == F.BAD_SIGNATURE
    assert F.key_from_env({}) is None
    assert F.key_from_env({"NEXUS_ANSWER_TOKEN_KEY": "  "}) is None
    assert F.key_from_env({"NEXUS_ANSWER_TOKEN_KEY": "s"}) == F.Key(kid="1", secret=b"s")


def _raw(token: str) -> str:
    body = token.split(".")[0]
    return base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)).decode("utf-8")


# ── 부분을 가리키는가 (I8) ────────────────────────────────────────────────────

@pytest.mark.parametrize("query", ["2번 부분을 더 자세히", "3 번은?", "두 번째 부분 자세히", "첫번째는?"])
def test_a_query_pointing_at_a_part_uses_the_token(query):
    assert _check(_issue(), query=query).accepted


@pytest.mark.parametrize("query", ["ConfigMap 은 무엇인가요?", "번역해 주세요", ""])
def test_an_unrelated_query_does_not_use_the_token(query):
    assert _check(_issue(), query=query).status == F.NOT_REFERENCED


# ── 연쇄 (I9) ─────────────────────────────────────────────────────────────────

def test_a_chained_token_keeps_the_first_question_refs_and_expiry():
    first = _check(_issue())
    second = F.chained(first.payload, key=KEY, now=NOW + 120)
    c = _check(second, query="3번은?", now=NOW + 180)
    assert c.accepted and c.question == Q and c.refs == ["c1", "c2"]
    assert c.payload["exp"] == NOW + F.TTL_S and c.payload["iat"] == NOW + 120


# ── 토큰이 싣는 것 (I6, I7) ───────────────────────────────────────────────────

def test_the_token_holds_only_the_spec_fields():
    payload = json.loads(_raw(_issue()))
    assert set(payload) == {"v", "kid", "use", "iat", "exp", "principal", "tenants",
                            "clearance", "question", "refs"}


def _snip(rid, title):
    return SimpleNamespace(chunk_rid=rid, doc_title=title)


def test_refs_come_only_from_verified_citations_in_citation_order():
    cites = [{"title": "B", "verified": True}, {"title": "X", "verified": False},
             {"title": "A", "verified": True}, {"title": "B", "verified": True}]
    snippets = [_snip("a1", "A"), _snip("x1", "X"), _snip("b1", "B"), _snip("b2", "B")]
    assert F.refs_from(cites, snippets) == ["b1", "b2", "a1"]


def test_refs_take_at_most_three_per_title_and_ten_in_all():
    cites = [{"title": t, "verified": True} for t in "ABCDE"]
    snippets = [_snip(f"{t}{i}", t) for t in "ABCDE" for i in range(5)]
    refs = F.refs_from(cites, snippets)
    assert refs == ["A0", "A1", "A2", "B0", "B1", "B2", "C0", "C1", "C2", "D0"]


def test_issue_caps_refs():
    payload = json.loads(_raw(_issue(refs=[f"c{i}" for i in range(20)])))
    assert len(payload["refs"]) == F.REFS_MAX


def test_report_is_none_without_a_token():
    assert F.report(None) is None
    assert F.report(F.Check(F.ACCEPTED, {}), sent=3, used=2) == {
        "token_status": "accepted", "refs_sent": 3, "refs_used": 2, "refs_dropped": 1}


# ── 프롬프트 (I1, I3) ─────────────────────────────────────────────────────────

@pytest.mark.parametrize("profile", [None, PROFILES["brief"]])
def test_without_a_previous_question_the_prompt_is_todays(profile):
    """I1 — 앞 질문이 없으면 바이트 단위로 오늘과 같다."""
    args = ("Secret 볼륨", "EVIDENCE", "2번 부분을 더 자세히")
    assert (build_prompts(*args, profile=profile)
            == build_prompts(*args, profile=profile, previous_question=None))
    assert build_user_prompt(*args) == build_user_prompt(*args, previous_question="")


def test_only_the_token_question_crosses_turns():
    """I3 — 앞 답 본문은 프롬프트에 없다. 앞 질문은 앞 질문 절에만 있다."""
    system, user = build_prompts("Secret 볼륨", "EVIDENCE", "2번 부분을 더 자세히",
                                 profile=PROFILES["brief"], previous_question="QMARK-앞질문")
    assert "QMARK-앞질문" not in system
    head, _, rest = user.partition(PREVIOUS_QUESTION_HEADER)
    assert "QMARK-앞질문" not in head and rest.count("QMARK-앞질문") == 1
    assert rest.index("QMARK-앞질문") < rest.index("EVIDENCE")


def test_the_handlers_pass_no_history_to_the_prompt():
    """I3 — 두 핸들러가 프롬프트에 넘기는 앞 턴 텍스트는 토큰의 질문뿐이다."""
    from nexus import api
    src = inspect.getsource(api)
    assert src.count("previous_question=followup.question if use_followup else None") == 2


# ── 근거 묶음 (I4, I5) ────────────────────────────────────────────────────────

def test_the_ref_fetch_uses_the_shared_policy_helpers():
    """I4 — 범위·종류는 같은 도우미로, 등급·격리·활성은 다른 필과 같은 줄로."""
    from nexus.search import section_fill
    src = inspect.getsource(section_fill.fill_for_chunks)
    for needle in ("tenant_predicate(", "doc_type_exclusion_predicate(",
                   "c.classification <= $3::classification_level",
                   "c.is_quarantined = false", "c.status = 'active'",
                   "d.status = 'active'", "d.is_quarantined = false"):
        assert needle in src, needle


def _row(rid, title="T"):
    return {"rid": rid, "doc_rid": "d-" + rid, "doc_title": title, "section_path": "s",
            "source_uri": "u", "source_version": "", "chunk_text": "본문 " + rid,
            "n_images": 0, "provenance_tier": "authored", "classification": "INTERNAL",
            "approved_hash": "", "doc_type": "", "updated_at": None, "labels": [],
            "tenant": "t"}


def _result(hit_rids=()):
    from nexus.search.hybrid import SearchHit
    hits = [SearchHit(rid=r, doc_rid="d", doc_title="H", section_path="s", source_uri="u",
                      source_version="", snippet="x", chunk_text="x", score=1.0,
                      classification="INTERNAL") for r in hit_rids]
    return SimpleNamespace(hits=hits, fill=[], graph=None, excluded_doc_types=(),
                           enrichment_failed=[], spans=None)


async def test_refs_join_the_packet_after_fills_without_duplicates(monkeypatch):
    from nexus.search import reconcile, section_fill

    seen = {}

    async def fake(tenant, clearance, rids, exclude_doc_types=()):
        seen["args"] = (tenant, clearance, list(rids))
        return [_row(r) for r in rids if r != "gone"]

    monkeypatch.setattr(section_fill, "fill_for_chunks", fake)
    packet = await reconcile.packet_for_answer(
        _result(["hit"]), ("t",), "INTERNAL", config={}, search=None,
        followup_refs=["hit", "r1", "gone", "r2"])
    rids = [s.chunk_rid for s in packet.snippets]
    assert rids == ["hit", "r1", "r2"]
    assert packet.followup_refs_used == 3          # hit · r1 · r2 — gone 은 정책이 막았다
    assert seen["args"] == (("t",), "INTERNAL", ["hit", "r1", "gone", "r2"])


async def test_no_refs_no_fetch(monkeypatch):
    from nexus.search import reconcile, section_fill

    async def boom(*a, **k):
        raise AssertionError("refs 없이 불렸다")

    monkeypatch.setattr(section_fill, "fill_for_chunks", boom)
    packet = await reconcile.packet_for_answer(_result(["hit"]), ("t",), "INTERNAL",
                                               config={}, search=None)
    assert [s.chunk_rid for s in packet.snippets] == ["hit"] and packet.followup_refs_used == 0


async def test_a_failed_ref_fetch_is_reported_not_fatal(monkeypatch):
    from nexus.search import reconcile, section_fill

    async def boom(*a, **k):
        raise RuntimeError("db down")

    monkeypatch.setattr(section_fill, "fill_for_chunks", boom)
    res = _result(["hit"])
    packet = await reconcile.packet_for_answer(res, ("t",), "INTERNAL", config={}, search=None,
                                               followup_refs=["r1"])
    assert [s.chunk_rid for s in packet.snippets] == ["hit"]
    assert "followup_refs" in res.enrichment_failed


# ── 핸들러 (I1, I6) ───────────────────────────────────────────────────────────

def test_no_token_is_issued_without_a_key_or_for_abstentions(monkeypatch):
    from nexus import api
    principal = SimpleNamespace(name="alice", clearance="INTERNAL")
    req = SimpleNamespace(query=Q, evidence_only=False)
    cites = [{"title": "A", "verified": True}]
    snips = [_snip("a1", "A")]
    monkeypatch.delenv("NEXUS_ANSWER_TOKEN_KEY", raising=False)
    assert api._answer_token(req, principal, ("t",), None, citations=cites, snippets=snips,
                             abstained=False, llm_failed=False) is None
    monkeypatch.setenv("NEXUS_ANSWER_TOKEN_KEY", "k")
    for kw in ({"abstained": True, "llm_failed": False}, {"abstained": False, "llm_failed": True}):
        assert api._answer_token(req, principal, ("t",), None, citations=cites,
                                 snippets=snips, **kw) is None
    only = SimpleNamespace(query=Q, evidence_only=True)
    assert api._answer_token(only, principal, ("t",), None, citations=cites, snippets=snips,
                             abstained=False, llm_failed=False) is None
    token = api._answer_token(req, principal, ("t",), None, citations=cites, snippets=snips,
                              abstained=False, llm_failed=False)
    payload = json.loads(_raw(token))
    assert payload["question"] == Q and payload["refs"] == ["a1"]
    assert payload["clearance"] == "INTERNAL" and payload["tenants"] == ["t"]
