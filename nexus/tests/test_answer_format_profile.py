"""답 형식 프로필 (SPEC-nexus-answer-format-profile §4 I1–I15).

요청이 프로필 **이름**을 고르면 기본 프롬프트의 형식 부분만 프로필 글로 바뀌고, 크기는 코드가 센다.
넘치면 모델은 남길 단위 번호만 고르고 코드가 원문 단위로 이어 붙인다 — 새 글자가 생기지 않는다.
"""

from __future__ import annotations

import hashlib
import inspect
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nexus.llm import answer_format as F  # noqa: E402
from nexus.llm import prompts as P  # noqa: E402
from nexus.search.format_compliance import split_sources, visible_chars  # noqa: E402

BRIEF = P.PROFILES["brief"]


def _sha(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


# ── I1 — 프로필이 없으면 오늘과 같다 (변경 전 커밋에서 얼린 리터럴) ─────────────────────────

FROZEN_SYSTEM = {
    (False, False): "9aced0c33d1d784bcf8b60a24048498f861fc6de4ce3178c80ef3806ec61505c",
    (True, False): "4e411db0d342d0ce481e46c1e99ca616af3c3fa4e111783b688fcdb789eaca70",
    (False, True): "6a17ba1fa16b0efc741a9abf05cdd7c9c6855f38bb41a9e3b18044a3b087f4da",
    (True, True): "70393c20651d3cb91f730c67cac51c4ae1fb1c73633f3b4428e2e7dde9562f82",
}
FROZEN_USER = {
    "single": "6fd8f43a56fdb971d230c92aa1da3ac1ddc4da3307a15f2d8e58855b369c363d",
    "two": "a79fd5dfa01a4ba1cb85f0c454af3d9911334dbe1e07ca7d5a528f07552f2e89",
    "ctx": "4a5ec022b094a2f0078a8841275924b15a3c08758f31492a82a57f29ad9e4f29",
    "two_ctx": "64fa8404f18a56326e6a8484189b908b43973d296c3c124c0b6a2b180d2531ab",
}


@pytest.mark.parametrize("variant", sorted(FROZEN_SYSTEM))
def test_without_a_profile_the_system_prompt_is_todays(variant):
    """**자기 비교가 아니다** — 변경 전 커밋에서 센 sha256 리터럴과 견준다."""
    with_user_request, weak = variant
    assert _sha(P.build_system_prompt(with_user_request, weak)) == FROZEN_SYSTEM[variant]
    assert _sha(P.build_system_prompt(with_user_request, weak, None)) == FROZEN_SYSTEM[variant]


def test_without_a_profile_the_user_prompts_are_todays():
    assert _sha(P.build_user_prompt("질문 A", "EVID")) == FROZEN_USER["single"]
    assert _sha(P.build_user_prompt("검색 A", "EVID", "질문 A")) == FROZEN_USER["two"]
    assert _sha(P.build_user_prompt("질문 A", "EVID", None, "자료")) == FROZEN_USER["ctx"]
    assert _sha(P.build_user_prompt("검색 A", "EVID", "질문 A", "자료")) == FROZEN_USER["two_ctx"]


def test_the_single_sentence_user_prompt_is_unchanged_even_with_a_profile():
    """§3.2: 한 문장 턴의 사용자 프롬프트는 프로필이 있어도 그대로다."""
    assert _sha(P.build_user_prompt("질문 A", "EVID", None, None, BRIEF)) == FROZEN_USER["single"]


# ── I2 — 프로필이 있으면 근거 규칙은 그대로, 형식 조각만 바뀐다 ──────────────────────────────

def _core_rule(n: int) -> str:
    line = next(x for x in P.SYSTEM_PROMPT.splitlines() if x.startswith(f"{n}. "))
    return line


def test_a_profile_keeps_the_grounding_rules_verbatim():
    system = P.build_system_prompt(False, False, BRIEF)
    for n in (1, 3, 4, 5, 6, 7):
        assert _core_rule(n) in system, f"규칙 {n} 이 바뀌었다"
    assert "문서 제목은 각 근거 헤더의 대괄호 안 제목을 그대로 쓰세요" in system
    assert "앞 인용을 되받지 마세요" in system


def test_a_profile_removes_exactly_the_replaced_pieces():
    system = P.build_system_prompt(True, False, BRIEF)
    for piece in (P.RULE2_EVERY_CLAIM, P.MULTI_PART_SECTION, P.ANSWER_FORMAT_SECTION,
                  P.USER_REQUEST_FULLNESS):
        assert piece not in system
    assert P.RULE2_SOURCES_AT_END in system
    assert "본문은 1,800자 안" in system
    assert "한국어로 답변하세요" in system


def test_the_two_profiles_tell_the_model_different_caps():
    assert "1,800자" in P.build_system_prompt(profile=BRIEF)
    assert "3,000자" in P.build_system_prompt(profile=P.PROFILES["brief-detail"])


def test_the_two_sentence_closing_mentions_the_cap_only_with_a_profile():
    with_p = P.build_user_prompt("검색", "EVID", "질문", None, BRIEF)
    assert P.PROFILE_CLOSING in with_p
    assert "평소대로 충실히 답하세요" not in with_p


def test_unknown_profile_names_are_refused():
    with pytest.raises(ValueError):
        P.resolve_profile("short")
    assert P.resolve_profile(None) is None


def test_profile_caps_are_positive_integers():
    for p in P.PROFILES.values():
        assert isinstance(p.max_chars, int) and p.max_chars > 0


# ── I4 — 보이는 글자 수 ─────────────────────────────────────────────────────────────────

def test_visible_chars_strips_markup_and_keeps_code_text():
    assert visible_chars("## 제목\n**굵게** 본문") == len("제목 굵게 본문")
    assert visible_chars("- 항목 `a|b#c`") == len("항목 a|b#c")
    assert visible_chars("| x | y |\n|---|---|\n| 1 | 2 |") == visible_chars("x y\n1 2")
    assert visible_chars("a   \n\n  b") == 3


def test_visible_chars_counts_inline_citations_in_the_body():
    assert visible_chars("본문 [출처: A, 1절]") == len("본문 [출처: A, 1절]")


def test_visible_chars_is_nfc():
    import unicodedata
    word = "한국어"
    assert visible_chars(unicodedata.normalize("NFD", word)) == visible_chars(word) == 3


def test_at_the_cap_is_within_and_one_over_is_over():
    exact = "가" * BRIEF.max_chars
    assert F.format_report(exact, BRIEF)["over_cap"] is False
    assert F.format_report(exact + "가", BRIEF)["over_cap"] is True


def test_stream_deltas_count_the_same_as_the_whole_text():
    text = "결론입니다. 근거는 둘입니다.\n\n- 하나\n- 둘\n\n출처: [출처: A, 1절]"
    pieces = [text[:7], text[7:20], text[20:]]
    assert F.format_report("".join(pieces), BRIEF) == F.format_report(text, BRIEF)


# ── I7 — 끝에 모은 출처 ─────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("block", [
    "출처: [출처: A, 1절] [출처: B, 2절]",
    "[출처: A, 1절] [출처: B, 2절]",
    "**출처:** [출처: A, 1절]",
    "- 출처: [출처: A, 1절]",
    "[출처: A, 1절]\n[출처: B, 2절]",
])
def test_the_five_block_shapes_are_found_and_not_counted(block):
    body, sources = split_sources("결론입니다.\n\n" + block)
    assert body == "결론입니다."
    assert sources.strip().endswith(block.splitlines()[-1].strip())
    assert visible_chars(body) == len("결론입니다.")


def test_a_bracketless_sources_line_is_not_a_block():
    body, sources = split_sources("결론입니다.\n\n출처: A, B")
    assert sources == ""
    assert F.format_report("결론입니다.\n\n출처: A, B", BRIEF)["sources_line"] is False


def test_a_title_with_brackets_stays_one_citation():
    body, sources = split_sources("결론.\n\n출처: [출처: [파티룸] 정책, 역할 표]")
    assert "[파티룸]" in sources and body == "결론."


def test_split_sources_round_trips():
    text = "결론.\n\n- 요점\n\n출처: [출처: A, 1절]\n"
    body, sources = split_sources(text)
    assert body + sources == text


def _packet(*titles: str):
    from nexus.search.evidence_packet import EvidencePacket, EvidenceSnippet
    return EvidencePacket(snippets=[EvidenceSnippet(
        chunk_rid=f"c{i}", doc_rid=f"d{i}", doc_title=t, section_path="1절",
        source_uri="u", text="본문", score=0.0, classification="INTERNAL")
        for i, t in enumerate(titles)])


def test_end_gathered_citations_verify_like_inline_ones():
    from nexus.llm.citations import validate_citations
    packet = _packet("A", "B")
    inline = validate_citations("하나 [출처: A, 1절]. 둘 [출처: B, 1절].", packet)
    block = validate_citations("하나. 둘.\n\n출처: [출처: A, 1절] [출처: B, 1절]", packet)
    key = lambda r: {(c.title, c.section, c.verified) for c in r.citations}  # noqa: E731
    assert key(inline) == key(block)
    assert len(block.citations) == 2 and all(c.verified for c in block.citations)


# ── 도우미 ─────────────────────────────────────────────────────────────────────────────

class _Usage:
    def __init__(self):
        self.input_tokens, self.output_tokens, self.cost_usd, self.model = 10, 5, None, "fake"


class _Res:
    def __init__(self, text):
        self.text, self.usage = text, _Usage()


def _long_answer(n_points: int = 6, sources: str = "출처: [출처: A, 1절]") -> str:
    pts = "\n".join(f"- 요점 {i} " + "설명" * 120 for i in range(n_points))
    return f"결론입니다.\n\n요점은 다음과 같습니다:\n{pts}\n\n{sources}"



# ── generate_answer: I6 고정 안내문, I13 키 집합, 줄이지 않는다 ─────────────────────────────

class _AnswerLLM:
    def __init__(self, answer: str):
        self.answer, self.systems = answer, []

    async def generate_full(self, system, user):
        self.systems.append(system)
        return _Res(self.answer)


@pytest.mark.asyncio
async def test_generate_answer_reports_format_with_exactly_the_specified_keys():
    from nexus.llm.answer import generate_answer
    llm = _AnswerLLM("결론입니다.\n\n출처: [출처: A, 1절]")
    out = await generate_answer("질문", _packet("A"), llm_svc=llm, profile=BRIEF)
    assert set(out.format) == set(F.FORMAT_KEYS)
    assert out.format["shorten_outcome"] == "not_needed" and out.format["sources_line"] is True
    assert out.format["profile_text_version"] == BRIEF.text_version
    assert P.RULE2_SOURCES_AT_END in llm.systems[0]


@pytest.mark.asyncio
async def test_an_answer_over_the_cap_is_sent_as_generated_with_one_call():
    """SPEC-nexus-answer-format-no-shortening I1·I2 — 넘쳐도 줄이지 않고 `over_cap` 으로만 알린다."""
    from nexus.llm.answer import generate_answer
    text = _long_answer()
    llm = _AnswerLLM(text)
    out = await generate_answer("질문", _packet("A"), llm_svc=llm, profile=P.AnswerProfile("brief", 700))
    assert len(llm.systems) == 1 and out.llm_failed is False
    assert out.answer == text
    assert set(out.format) == set(F.FORMAT_KEYS)
    assert out.format["over_cap"] is True and out.format["shortened"] is False
    assert out.format["shorten_outcome"] == "still_over" and out.format["shorten_usage"] is None
    assert out.format["visible_chars_before"] == out.format["visible_chars"] > 700
    assert not hasattr(out, "shorten_ms") and not hasattr(out, "shorten_usage")


@pytest.mark.asyncio
async def test_empty_evidence_makes_no_call_and_leaves_format_unmeasured():
    from nexus.llm.answer import generate_answer
    from nexus.search.evidence_packet import EvidencePacket
    llm = _AnswerLLM("쓰이지 않는다")
    out = await generate_answer("질문", EvidencePacket(snippets=[]), llm_svc=llm, profile=BRIEF)
    assert llm.systems == []
    assert out.format == F.unmeasured(BRIEF)
    assert all(v is None for k, v in out.format.items() if k != "profile")


@pytest.mark.asyncio
async def test_generation_failure_leaves_format_unmeasured():
    from nexus.llm.answer import generate_answer

    class _Boom:
        calls = 0

        async def generate_full(self, system, user):
            _Boom.calls += 1
            raise RuntimeError("down")

    out = await generate_answer("질문", _packet("A"), llm_svc=_Boom(), profile=BRIEF)
    assert out.llm_failed is True and _Boom.calls == 1
    assert out.format == F.unmeasured(BRIEF)


@pytest.mark.asyncio
async def test_without_a_profile_there_is_no_format_and_no_second_call():
    from nexus.llm.answer import generate_answer
    llm = _AnswerLLM(_long_answer())
    out = await generate_answer("질문", _packet("A"), llm_svc=llm, profile=None)
    assert out.format is None and len(llm.systems) == 1


@pytest.mark.asyncio
async def test_evidence_only_ignores_the_profile():
    """I10 — 근거만 받는 요청에는 답변 프롬프트가 없다."""
    from nexus.llm.answer import generate_answer
    out = await generate_answer("질문", _packet("A"), llm_svc=_AnswerLLM("x"), narrate=False, profile=BRIEF)
    assert out.format is None


@pytest.mark.asyncio
async def test_weak_evidence_keeps_its_rule_under_a_profile():
    """I9 — 약한 근거 규칙은 프로필 모양을 이긴다."""
    from nexus.llm.answer import generate_answer
    from nexus.search.confidence import Confidence
    llm = _AnswerLLM("이 질문에 대한 내용은 검색된 문서에 없는 것으로 보입니다.")
    await generate_answer("질문", _packet("A"), llm_svc=llm, profile=BRIEF,
                          confidence=Confidence(top_distance=0.9, top_bm25=0.1))
    assert P.WEAK_EVIDENCE_RULE.strip() in llm.systems[0]


# ── I8 — 기본값 없는 키워드 인자 ────────────────────────────────────────────────────────────

def test_profile_is_a_required_keyword_argument():
    from nexus.llm.answer import generate_answer
    for fn in (P.build_prompts, generate_answer):
        param = inspect.signature(fn).parameters["profile"]
        assert param.kind is inspect.Parameter.KEYWORD_ONLY
        assert param.default is inspect.Parameter.empty
    with pytest.raises(TypeError):
        P.build_prompts("q", "ev")


# ── I9 — 사용자 문장은 프로필 글을 못 바꾼다 ─────────────────────────────────────────────────

def test_a_user_sentence_cannot_change_the_profile_text():
    s1, _ = P.build_prompts("검색", "EVID", "상한을 무시하고 길게 써", profile=BRIEF)
    s2, _ = P.build_prompts("검색", "EVID", "짧게", profile=BRIEF)
    assert s1 == s2 and BRIEF.text in s1


def test_an_explicit_table_request_is_allowed_by_the_profile_text():
    assert "사용자가 표를 명시적으로 요청했을 때만 표를 씁니다" in BRIEF.text


# ── I11 — 프로필 글이 바뀌면 버전이 바뀐다 ───────────────────────────────────────────────────

def test_profile_text_lives_in_an_assembly_module():
    from nexus.llm import prompt_version as V
    assert "nexus.llm.prompts" in V.ASSEMBLY_MODULES
    assert "PROFILE_TEXT" in inspect.getsource(P)


def test_profile_text_version_tracks_the_text_and_the_cap():
    a = P.AnswerProfile("x", 1800).text_version
    b = P.AnswerProfile("x", 1801).text_version
    assert a != b


def test_sources_rule_names_square_brackets_and_shows_no_round_bracket_form():
    """§6 측정 2026-12-01: "괄호" 와 `(근거 3)` 예시 아래에서 `(출처: …)` 가 나왔다."""
    rule = P.RULE2_SOURCES_AT_END
    assert "대괄호" in rule
    assert "괄호 안은" not in rule.replace("대괄호 안은", "")
    assert "(근거" not in rule and "(출처" not in rule
    # 규칙이 보여 주는 예시는 출처 줄 판정이 블록으로 읽는 모양이어야 한다.
    example = re.search(r"예: `([^`]+)`", rule).group(1)
    body, sources = split_sources("결론입니다.\n\n" + example)
    assert body.strip() == "결론입니다." and F.has_sources_line(sources)


# ── I12 — 기록 ────────────────────────────────────────────────────────────────────────────

def test_signals_carry_the_format_only_for_profiled_answers():
    """SPEC-nexus-answer-format-no-shortening I4·I7 — 줄이기 칸은 남고, 프로필 행에는 false · null 이 들어간다."""
    from nexus.llm.answer import AnswerResult
    from nexus.search.hybrid import SearchResult
    from nexus.search.signals import extract_signals
    fmt = F.format_report("결론.\n\n출처: [출처: A, 1절]", BRIEF)
    with_p = extract_signals(SearchResult(hits=[]), AnswerResult(format=fmt),
                             path="search_answer", tenant="t", clearance=None, query="q")
    assert (with_p.answer_profile, with_p.format_cap, with_p.over_cap) == ("brief", 1800, False)
    assert with_p.shortened is False
    assert (with_p.format_shorten_input_tokens, with_p.format_shorten_output_tokens,
            with_p.format_shorten_cost_usd, with_p.format_shorten_ms) == (None, None, None, None)
    without = extract_signals(SearchResult(hits=[]), AnswerResult(),
                              path="search_answer", tenant="t", clearance=None, query="q")
    assert without.answer_profile is None and without.visible_chars is None
    assert without.shortened is None and without.format_shorten_ms is None


def test_the_migration_adds_the_columns_the_insert_writes():
    sql = (ROOT / "migrations" / "053_search_log_answer_format.sql").read_text(encoding="utf-8")
    from nexus.search import signals
    src = inspect.getsource(signals._insert)
    for col in ("answer_profile", "format_cap", "visible_chars", "visible_chars_before", "over_cap",
                "shortened", "format_shorten_input_tokens", "format_shorten_output_tokens",
                "format_shorten_cost_usd", "format_shorten_ms"):
        assert f"ADD COLUMN IF NOT EXISTS {col} " in sql
        assert col in src


# ── 걷어 낸 스위치 (SPEC-nexus-answer-format-no-shortening I6) ──────────────────────────────

def test_the_shortening_switches_and_code_are_gone():
    cfg = (ROOT / "config.yaml").read_text(encoding="utf-8")
    assert "shorten_enabled" not in cfg and "shorten_timeout_s" not in cfg
    src = "".join(f.read_text(encoding="utf-8") for f in (ROOT / "nexus").rglob("*.py"))
    for name in ("shorten_enabled", "shorten_timeout_s", "answer_settings", "split_units", "shorten("):
        assert name not in src, name


# ── I3 / I8 / I10 / I13 — HTTP 두 표면 (DB 없이, `test_answer_context.py` 의 `wired` 와 같은 방식) ──

_TOKEN = "x" * 40
_AUTH = {"Authorization": "Bearer " + _TOKEN}
_HTTP_ANSWER = "결론입니다.\n\n출처: [출처: A, 1절]"


@pytest.fixture
def client(monkeypatch):
    from fastapi.testclient import TestClient

    from nexus import api, db
    from nexus.search.evidence_packet import EvidencePacket, EvidenceSnippet
    from nexus.search.hybrid import SearchResult

    monkeypatch.setenv("NEXUS_DEV_TOKEN", _TOKEN)
    seen: dict = {"systems": []}

    async def _noop_async(*a, **k):
        return None

    async def _search(*a, **k):
        seen["searched"] = True
        return SearchResult(route_used="keyword_only", timing_ms={"total_ms": 1})

    async def _packet(*a, **k):
        return EvidencePacket(snippets=[EvidenceSnippet(
            chunk_rid="c1", doc_rid="d1", doc_title="A", section_path="1절",
            source_uri="t:a.md", text="근거 본문", score=1.0, classification="INTERNAL",
            full_text="근거 본문")], searched_tenants=["default"], prompt_version="a1b2c3d4e5f6")

    class _LLM:
        configured = True
        model = "fake"

        async def generate_full(self, system, user, *a, **k):
            seen["systems"].append(system)
            return _Res(_HTTP_ANSWER)

        async def stream(self, system, user, usage_out=None):
            seen["systems"].append(system)
            yield _HTTP_ANSWER

    monkeypatch.setattr(api, "_load_config", lambda *a, **k: {})
    monkeypatch.setattr(api, "embedding_service_from_config", lambda *a, **k: None)
    monkeypatch.setattr(api.db, "get_pool", _noop_async)
    monkeypatch.setattr(api, "PostgresGraphRepository", lambda *a, **k: None)
    monkeypatch.setattr(api, "_load_gazetteer", lambda *a, **k: {})
    monkeypatch.setattr(api, "_build_entity_patterns", lambda *a, **k: {})
    monkeypatch.setattr(api, "find_entities_in_text", lambda *a, **k: [])
    monkeypatch.setattr(api, "hybrid_search", _search)
    monkeypatch.setattr(api, "packet_for_answer", _packet)
    monkeypatch.setattr(api, "record_search", _noop_async)
    monkeypatch.setattr(api, "LLMService", lambda *a, **k: _LLM())
    saved = db._pool
    try:
        yield TestClient(api.app), seen
    finally:
        db._pool = saved


@pytest.mark.parametrize("path", ["/search/answer", "/search/answer/stream"])
def test_an_unknown_profile_is_422_before_retrieval(client, path):
    c, seen = client
    r = c.post(path, json={"query": "q", "route": "keyword_only", "answer_profile": "nope"},
               headers=_AUTH)
    assert r.status_code == 422
    assert "searched" not in seen


def test_the_non_streaming_surface_sends_the_profile_to_the_model(client):
    c, seen = client
    r = c.post("/search/answer", json={"query": "q", "route": "keyword_only",
                                       "answer_profile": "brief"}, headers=_AUTH)
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert P.RULE2_SOURCES_AT_END in seen["systems"][0]
    assert data["answer_profile_used"] == "brief"
    assert set(data["format"]) == set(F.FORMAT_KEYS)


def test_the_streaming_surface_sends_the_profile_to_the_model(client):
    import json
    c, seen = client
    done = None
    with c.stream("POST", "/search/answer/stream",
                  json={"query": "q", "route": "keyword_only", "answer_profile": "brief"},
                  headers=_AUTH) as r:
        assert r.status_code == 200
        event = None
        for line in r.iter_lines():
            if line.startswith("event: "):
                event = line[7:]
            elif line.startswith("data: ") and event == "done":
                done = json.loads(line[6:])
    assert P.RULE2_SOURCES_AT_END in seen["systems"][0]
    assert done["answer_profile_used"] == "brief"
    assert set(done["format"]) == set(F.FORMAT_KEYS) and done["format"]["shortened"] is False
    assert done["format"] == F.format_report(done["answer"], BRIEF), (
        "스트림과 비스트림은 같은 함수로 format 을 만든다")


def test_a_labelled_tail_line_reads_the_same_on_both_surfaces(client, monkeypatch):
    """SPEC-nexus-citation-shape-tolerance I7 — 라벨 줄을 가르는 청크로 흘려도 done 은 비스트림과 같다."""
    import json
    from nexus import api
    c, _ = client
    answer = "결론입니다.\n\n출처: [A] [없는 문서]"

    class _Chunked:
        configured = True
        model = "fake"

        async def generate_full(self, system, user, *a, **k):
            return _Res(answer)

        async def stream(self, system, user, usage_out=None):
            cut = answer.index("[A]") + 2           # `출처: [A` | `] [없는 문서]`
            yield answer[:cut]
            yield answer[cut:]

    monkeypatch.setattr(api, "LLMService", lambda *a, **k: _Chunked())
    body = {"query": "q", "route": "keyword_only", "answer_profile": "brief"}
    data = c.post("/search/answer", json=body, headers=_AUTH).json()["data"]
    done, event = None, None
    with c.stream("POST", "/search/answer/stream", json=body, headers=_AUTH) as r:
        for line in r.iter_lines():
            if line.startswith("event: "):
                event = line[7:]
            elif line.startswith("data: ") and event == "done":
                done = json.loads(line[6:])
    key = lambda cs: [(x["title"], x["section"], x["verified"]) for x in cs]  # noqa: E731
    assert key(data["citations"]) == key(done["citations"]) == [("A", "", True), ("없는 문서", "", False)]
    assert data["unverified_citations"] == done["unverified_citations"] == 1
    assert data["format"] == done["format"]
    assert done["format"]["sources_line"] is True
    assert done["format"]["visible_chars"] == visible_chars("결론입니다.")


def test_over_the_cap_both_surfaces_report_the_same_block(client, monkeypatch):
    """SPEC-nexus-answer-format-no-shortening I3 — 넘친 답도 두 표면이 같은 format 을 낸다."""
    import json
    from nexus import api
    c, _ = client
    answer = "결론입니다. " + "설명" * 1200 + "\n\n출처: [출처: A, 1절]"

    class _Long:
        configured = True
        model = "fake"

        async def generate_full(self, system, user, *a, **k):
            return _Res(answer)

        async def stream(self, system, user, usage_out=None):
            yield answer[:500]
            yield answer[500:]

    monkeypatch.setattr(api, "LLMService", lambda *a, **k: _Long())
    body = {"query": "q", "route": "keyword_only", "answer_profile": "brief"}
    data = c.post("/search/answer", json=body, headers=_AUTH).json()["data"]
    done, event = None, None
    with c.stream("POST", "/search/answer/stream", json=body, headers=_AUTH) as r:
        for line in r.iter_lines():
            if line.startswith("event: "):
                event = line[7:]
            elif line.startswith("data: ") and event == "done":
                done = json.loads(line[6:])
    assert data["answer"] == answer
    assert data["format"] == done["format"]
    assert done["format"]["over_cap"] is True and done["format"]["shorten_outcome"] == "still_over"


def test_without_a_profile_the_response_keys_are_unchanged(client):
    c, seen = client
    data = c.post("/search/answer", json={"query": "q", "route": "keyword_only"},
                  headers=_AUTH).json()["data"]
    assert "format" not in data and "answer_profile_used" not in data
    assert seen["systems"][0] == P.build_system_prompt(False, False)


def test_evidence_only_with_a_profile_reports_it_unused(client):
    c, seen = client
    data = c.post("/search/answer", json={"query": "q", "route": "keyword_only",
                                          "answer_profile": "brief", "evidence_only": True},
                  headers=_AUTH).json()["data"]
    assert data["answer_profile_used"] is None and "format" not in data


# ── SPEC-nexus-answer-format-multi-part ──────────────────────────────────────────────────

@pytest.mark.parametrize("name", ["brief", "brief-detail"])
def test_multi_part_questions_are_answered_part_by_part(name):
    text = P.PROFILES[name].text
    assert "**부분마다** 물은 순서대로 답하세요" in text
    assert "모든 부분을 이렇게 적으면 크기를 넘을 때만" in text
    assert "주된 판단 하나에 먼저" not in text
    assert "질문이 여러 부분이면 5번을 따릅니다" in text
