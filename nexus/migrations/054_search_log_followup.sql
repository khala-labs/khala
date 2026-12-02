-- 이어 묻기 토큰의 흔적 (SPEC-nexus-followup-answer-reference §3.5).
--
-- 요청이 `previous_answer_token` 을 보냈을 때만 채워진다. 안 보낸 요청의 행은 이 칸들이 NULL 이다 —
-- NULL 은 "토큰을 안 보냈다" 이고, 0 이 아니다. 토큰 자체는 기록하지 않는다(bearer 값이다).
--
-- token_status: accepted · bad_signature · bad_format · expired · other_principal · not_referenced
ALTER TABLE search_log ADD COLUMN IF NOT EXISTS followup_token_status TEXT;
ALTER TABLE search_log ADD COLUMN IF NOT EXISTS followup_refs_sent    INTEGER;
ALTER TABLE search_log ADD COLUMN IF NOT EXISTS followup_refs_used    INTEGER;
ALTER TABLE search_log ADD COLUMN IF NOT EXISTS followup_refs_dropped INTEGER;
