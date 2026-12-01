-- 답 형식 프로필의 흔적 (SPEC-nexus-answer-format-profile §3.8).
--
-- 요청이 프로필(`answer_profile`)을 골랐을 때만 채워진다. 프로필 없는 요청의 행은 이 칸들이
-- NULL 이고 나머지는 그대로다 — NULL 은 "프로필을 안 썼다" 이고, 0 · false 가 아니다.
--
-- 줄이기는 **두 번째 모델 호출**이라 그 토큰 · 비용 · 시간을 따로 둔다. 답변의 `prompt_tokens` ·
-- `cost_usd` 는 계속 첫 생성만 뜻한다 — 재작성기의 `rewrite_*` 와 같은 이유다(한 칸에 접으면
-- "답변 1회 비용" 이 조용히 편향된다).
ALTER TABLE search_log ADD COLUMN IF NOT EXISTS answer_profile               TEXT;
ALTER TABLE search_log ADD COLUMN IF NOT EXISTS format_cap                   INTEGER;
ALTER TABLE search_log ADD COLUMN IF NOT EXISTS visible_chars                INTEGER;
ALTER TABLE search_log ADD COLUMN IF NOT EXISTS visible_chars_before         INTEGER;
ALTER TABLE search_log ADD COLUMN IF NOT EXISTS over_cap                     BOOLEAN;
ALTER TABLE search_log ADD COLUMN IF NOT EXISTS shortened                    BOOLEAN;
ALTER TABLE search_log ADD COLUMN IF NOT EXISTS format_shorten_input_tokens  INTEGER;
ALTER TABLE search_log ADD COLUMN IF NOT EXISTS format_shorten_output_tokens INTEGER;
ALTER TABLE search_log ADD COLUMN IF NOT EXISTS format_shorten_cost_usd      DOUBLE PRECISION;
ALTER TABLE search_log ADD COLUMN IF NOT EXISTS format_shorten_ms            INTEGER;
