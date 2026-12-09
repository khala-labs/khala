-- 키워드 경로의 Okapi BM25 점수를 span 에 남길 수 있게 한다 (SPEC-nexus-bm25-okapi-scoring §3.5).
--
-- `search.keyword_scoring: bm25` 일 때 키워드 경로의 `raw_score` 는 BM25 다(클수록 좋음).
-- 값을 **더하기만** 한다 — 이전에 기록된 span 은 `ts_rank_cd` 로 남고, 설정을 되돌려도 이
-- 제약은 그대로 둔다. 저장된 span 에 두 척도가 섞이지만 각 행이 자기 척도를 표시한다.
ALTER TABLE search_span DROP CONSTRAINT IF EXISTS span_score_kind_known;
ALTER TABLE search_span ADD CONSTRAINT span_score_kind_known CHECK (score_kind IS NULL OR score_kind IN
    ('ts_rank_cd','bm25','cosine_distance','rrf'));
