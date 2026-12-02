// 이어 묻기 토큰을 들고 다닌다 (SPEC-nexus-followup-answer-reference §3.6).
//
// 서버는 완료된 답마다 `answer_token` 을 준다(키가 없으면 null). 웹은 **마지막으로 완료된 답의
// 토큰 하나**만 들고 있다가 다음 질문과 함께 보낸다. 토큰을 쓸지(지금 질문이 부분을 가리키는지)는
// 서버가 정한다 — 여기서는 판단하지 않는다.
//
// ⛔ 중단·실패한 답은 토큰을 **지운다.** 그대로 두면 다음 질문이 더 오래된 답을 가리킨다.

/**
 * 완료 이벤트 → 다음 질문에 보낼 토큰. 생성 실패거나 토큰이 없으면 null.
 * @param {object|null|undefined} done - `/search/answer/stream` 의 done 데이터
 * @returns {string|null}
 */
export function tokenAfter(done) {
  if (!done || done.llm_failed) return null;
  return typeof done.answer_token === 'string' && done.answer_token !== '' ? done.answer_token : null;
}

/**
 * 요청 본문에 붙일 필드. 토큰이 없으면 빈 객체 — 본문은 오늘과 같다.
 * @param {string|null} token
 * @returns {{previous_answer_token?: string}}
 */
export function tokenField(token) {
  return token ? { previous_answer_token: token } : {};
}
