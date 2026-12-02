"""이어 묻기 참조 토큰 (SPEC-nexus-followup-answer-reference).

완료된 답 하나에 서버가 서명한 토큰을 붙인다. 토큰이 싣는 것은 **앞 질문**과 그 답이 검증된
인용으로 쓴 **청크 id** 뿐이다 — 앞 답 본문은 싣지 않는다(§3.1). 그래서 생성된 글이 다음 턴으로
넘어가는 경로가 없다.

⛔ **서명이지 암호화가 아니다.** 클라이언트는 내용을 읽을 수 있다. 질문은 자기가 보낸 것이고,
청크 id 는 지금 요청자의 정책 필터로 다시 가져오므로 그것만으로 새로 열리는 것이 없다(§8).

⛔ **토큰은 bearer 값이다.** 로그에도 `search_log` 에도 쓰지 않는다(§3.2, I7).

키가 없으면(`NEXUS_ANSWER_TOKEN_KEY` 미설정) 발급도 수용도 하지 않는다 — 기능이 꺼지고 응답은
오늘과 같다(I1).
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import os
import re
import time
from dataclasses import dataclass

VERSION = 1
USE = "followup"
TTL_S = 24 * 60 * 60
REFS_MAX = 10
REFS_PER_TITLE = 3
DEFAULT_KID = "1"

#: §3.4 단계 5 — 지금 질의가 **부분을 가리키는가**. 모델이 아니라 코드가 정한다.
REFERENCE = re.compile(r"[0-9]+ *번|(첫|두|세|네|다섯) *번째")

ACCEPTED = "accepted"
BAD_SIGNATURE = "bad_signature"
BAD_FORMAT = "bad_format"
EXPIRED = "expired"
OTHER_PRINCIPAL = "other_principal"
NOT_REFERENCED = "not_referenced"
STATUSES = (ACCEPTED, BAD_SIGNATURE, BAD_FORMAT, EXPIRED, OTHER_PRINCIPAL, NOT_REFERENCED)

_FIELDS = ("v", "kid", "use", "iat", "exp", "principal", "tenants", "clearance", "question", "refs")


@dataclass(frozen=True)
class Key:
    kid: str
    secret: bytes


@dataclass(frozen=True)
class Check:
    """토큰 하나를 검사한 결과. `payload` 는 `status == ACCEPTED` 일 때만 있다."""
    status: str
    payload: dict | None = None

    @property
    def accepted(self) -> bool:
        return self.status == ACCEPTED

    @property
    def question(self) -> str | None:
        return self.payload["question"] if self.payload else None

    @property
    def refs(self) -> list[str]:
        return list(self.payload["refs"]) if self.payload else []


def key_from_env(env=None) -> Key | None:
    """환경에서 키를 읽는다. 키가 없거나 비면 None — 기능이 꺼진다."""
    env = os.environ if env is None else env
    secret = (env.get("NEXUS_ANSWER_TOKEN_KEY") or "").strip()
    if not secret:
        return None
    kid = (env.get("NEXUS_ANSWER_TOKEN_KID") or "").strip() or DEFAULT_KID
    return Key(kid=kid, secret=secret.encode("utf-8"))


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def payload_bytes(payload: dict) -> bytes:
    """서명하는 바이트(§3.2): 키 정렬, 구분자 `,` `:`, `ensure_ascii` 끔, UTF-8."""
    return json.dumps(payload, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False).encode("utf-8")


def _mac(key: Key, raw: bytes) -> bytes:
    return hmac.new(key.secret, raw, hashlib.sha256).digest()


def _sign(payload: dict, key: Key) -> str:
    raw = payload_bytes(payload)
    return f"{_b64(raw)}.{_b64(_mac(key, raw))}"


def issue(*, key: Key, principal: str, tenants, clearance: str, question: str,
          refs: list[str], now: float | None = None) -> str:
    """새 토큰. `refs` 는 `refs_from` 이 고른 것이고 여기서 상한을 한 번 더 건다."""
    iat = int(time.time() if now is None else now)
    return _sign({
        "v": VERSION, "kid": key.kid, "use": USE, "iat": iat, "exp": iat + TTL_S,
        "principal": principal, "tenants": sorted(set(tenants)), "clearance": clearance,
        "question": question, "refs": list(refs)[:REFS_MAX],
    }, key)


def chained(payload: dict, *, key: Key, now: float | None = None) -> str:
    """받아들인 토큰으로 만든 답의 토큰(§3.2 연쇄, I9): 질문·refs·만료를 그대로, `iat` 만 바꾼다."""
    out = dict(payload)
    out["iat"] = int(time.time() if now is None else now)
    out["kid"] = key.kid
    return _sign(out, key)


def check(token: str, *, key: Key | None, principal: str, tenants, clearance: str,
          query: str, now: float | None = None) -> Check:
    """§3.4 의 순서대로 검사한다. 하나라도 실패하면 그 이유만 돌려주고 토큰은 버려진다(I2)."""
    if key is None:
        return Check(BAD_SIGNATURE)
    try:
        body, mac = token.split(".")
        raw, got = _unb64(body), _unb64(mac)
    except (ValueError, binascii.Error):
        return Check(BAD_SIGNATURE)
    # 1. 서명 — **받은 바이트**에 대해, 상수 시간 비교로. 그다음에야 파싱한다.
    if not hmac.compare_digest(_mac(key, raw), got):
        return Check(BAD_SIGNATURE)
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return Check(BAD_FORMAT)
    if not isinstance(payload, dict) or set(payload) != set(_FIELDS):
        return Check(BAD_FORMAT)
    # 지금 키가 아닌 kid 는 서명 실패로 센다 — 키를 돌리면 옛 토큰이 끝난다.
    if payload["kid"] != key.kid:
        return Check(BAD_SIGNATURE)
    # 2. 버전과 용도
    if payload["v"] != VERSION or payload["use"] != USE:
        return Check(BAD_FORMAT)
    if not (isinstance(payload["refs"], list) and isinstance(payload["question"], str)
            and isinstance(payload["exp"], int) and isinstance(payload["tenants"], list)):
        return Check(BAD_FORMAT)
    # 3. 만료
    if int(time.time() if now is None else now) >= payload["exp"]:
        return Check(EXPIRED)
    # 4. 결속 — 이름, 읽기 범위(집합), 등급(문자열 그대로)
    if (payload["principal"] != principal or set(payload["tenants"]) != set(tenants)
            or payload["clearance"] != clearance):
        return Check(OTHER_PRINCIPAL)
    # 5. 지금 질의가 부분을 가리키는가
    if not REFERENCE.search(query or ""):
        return Check(NOT_REFERENCED)
    return Check(ACCEPTED, payload)


def refs_from(citations: list[dict], snippets) -> list[str]:
    """§3.3: 검증된 인용이 처음 나온 순서대로, 그 제목의 근거 청크를 근거 묶음 순서로.

    제목 하나당 3개, 전체 10개. 검증 안 된 인용은 아무것도 보태지 않는다.
    """
    titles: list[str] = []
    for c in citations or []:
        title = (c.get("title") or "").strip()
        if c.get("verified") and title and title not in titles:
            titles.append(title)
    out: list[str] = []
    for title in titles:
        taken = 0
        for s in snippets or []:
            if taken >= REFS_PER_TITLE or len(out) >= REFS_MAX:
                break
            if (s.doc_title or "").strip() == title and s.chunk_rid not in out:
                out.append(s.chunk_rid)
                taken += 1
        if len(out) >= REFS_MAX:
            break
    return out


def report(check_result: Check | None, *, sent: int = 0, used: int = 0) -> dict | None:
    """응답의 `followup` (§3.5). 토큰을 안 보냈으면 None."""
    if check_result is None:
        return None
    return {"token_status": check_result.status, "refs_sent": sent, "refs_used": used,
            "refs_dropped": sent - used}
