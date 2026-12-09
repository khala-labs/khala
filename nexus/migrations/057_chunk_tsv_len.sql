-- BM25 통계용 청크 길이를 저장한다 (SPEC-nexus-bm25-stored-length §3.1).
--
-- `tsv_len` = `tsvector_ko` 의 모든 어휘소의 위치 수 합(위치 없이 저장된 어휘소는 1), NULL 이면 0.
-- SPEC-nexus-bm25-okapi-scoring §3.1 의 len(c) 와 같은 정의다. 요청마다 모든 tsvector 를 풀던
-- 비용(라이브 merge2 에서 p95 +149~189 ms)을 정수 열 하나를 더하는 비용으로 바꾼다.
--
-- ⛔ 값은 트리거만 쓴다. `tsvector_ko` 를 쓰는 곳이 셋이다(index_chunk_bm25 · pipeline 의 NULL
-- 되돌림 · scripts/backfill_context_prefix.py). 트리거는 `tsvector_ko` 나 `tsv_len` 을 건드리는
-- 모든 쓰기에서 다시 계산하므로, `tsv_len` 에 직접 쓴 값도 덮어쓴다.
--
-- STORED 생성 열이 아닌 이유: 생성 열 추가는 테이블을 다시 쓰고 ivfflat 을 재학습시킨다 — 벡터
-- 경로 결과가 바뀔 수 있다. 여기서는 nullable 열을 더하고(재작성 없음) 채운 뒤 NOT NULL 로 묶는다.
-- 멱등하다. 실행기(scripts/migrate.py)가 파일 하나를 한 트랜잭션으로 감싼다.
CREATE OR REPLACE FUNCTION tsvector_tf_sum(v tsvector) RETURNS integer
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
    SELECT COALESCE(sum(COALESCE(array_length(u.positions, 1), 1)), 0)::integer
    FROM unnest(v) u
$$;

ALTER TABLE chunks ADD COLUMN IF NOT EXISTS tsv_len integer;

CREATE OR REPLACE FUNCTION chunks_set_tsv_len() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    NEW.tsv_len := tsvector_tf_sum(NEW.tsvector_ko);
    RETURN NEW;
END
$$;

DROP TRIGGER IF EXISTS chunks_tsv_len ON chunks;
CREATE TRIGGER chunks_tsv_len
    BEFORE INSERT OR UPDATE OF tsvector_ko, tsv_len ON chunks
    FOR EACH ROW EXECUTE FUNCTION chunks_set_tsv_len();

UPDATE chunks SET tsv_len = tsvector_tf_sum(tsvector_ko)
WHERE tsv_len IS DISTINCT FROM tsvector_tf_sum(tsvector_ko);

ALTER TABLE chunks ALTER COLUMN tsv_len SET DEFAULT 0;
ALTER TABLE chunks ALTER COLUMN tsv_len SET NOT NULL;
