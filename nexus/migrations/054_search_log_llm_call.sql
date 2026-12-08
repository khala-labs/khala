-- 어느 백엔드 · 모델이 답했나 (SPEC-nexus-llm-call-record §3.3).
--
-- `prompt_version` · `corpus_version` · `search_fingerprint` 가 같아도 다른 모델이 쓴 답일 수 있는데,
-- 그것을 가를 칸이 없었다. 다섯 칸 모두 NULL 허용이다.
--
-- - `llm_provider` · `llm_model`: 요청이 쓴 `LLMService` 의 백엔드와 설정 모델. LLM 호출(재작성 또는
--   답변)을 시도하지 않았으면 NULL. `llm_provider` 가 NULL 이면 곧 "부르지 않았다" 이다.
-- - `llm_model_served`: 답변 호출의 응답이 **스스로 밝힌** 모델. 설정값을 베끼지 않는다.
-- - `llm_served_missing`: 답변 호출을 시도했는데 위 칸이 빈 사유 — call_failed · several_models ·
--   not_reported · rejected_name. 측정하지 않은 행과 측정했는데 빈 행을 가른다.
-- - `rewrite_model_served`: 재작성 호출의 응답이 밝힌 모델.
--
-- 브리지의 토큰 · 비용은 여기 없다 — CLI 자체 프롬프트가 입력의 대부분이라 API 수와 비교할 수 없다(§2).
-- 옛 행은 NULL 그대로다(소급 없음).
ALTER TABLE search_log ADD COLUMN IF NOT EXISTS llm_provider         TEXT;
ALTER TABLE search_log ADD COLUMN IF NOT EXISTS llm_model            TEXT;
ALTER TABLE search_log ADD COLUMN IF NOT EXISTS llm_model_served     TEXT;
ALTER TABLE search_log ADD COLUMN IF NOT EXISTS llm_served_missing   TEXT;
ALTER TABLE search_log ADD COLUMN IF NOT EXISTS rewrite_model_served TEXT;
