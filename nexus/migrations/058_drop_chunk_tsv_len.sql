-- 마이그레이션 057(저장된 청크 길이)을 되돌린다 (SPEC-nexus-bm25-stored-length §6 5항).
--
-- 개정 Unit 2 의 지연 측정이 기준(p95 증가 50 ms 이하)을 넘었다. 매칭 행이 많은 질의에서는
-- 일치한 행의 tsvector 를 푸는 비용만으로 기준을 넘는다. 기록:
-- records/audit/2026-12-10-bm25-stored-length-unit2.md.
--
-- 쓰지 않는 트리거를 라이브 DB 에 남기지 않으려고 트리거·함수·열을 모두 지운다.
-- 마이그레이션 056(span score_kind 에 'bm25' 허용)은 그대로 둔다.
-- 두 번 실행해도 안전하다.
DROP TRIGGER IF EXISTS chunks_tsv_len ON chunks;
DROP FUNCTION IF EXISTS chunks_set_tsv_len();
ALTER TABLE chunks DROP COLUMN IF EXISTS tsv_len;
DROP FUNCTION IF EXISTS tsvector_tf_sum(tsvector);
