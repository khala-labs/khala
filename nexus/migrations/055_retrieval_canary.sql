-- 검색 canary 의 실행과 기준 (SPEC-nexus-retrieval-canary §3.5).
--
-- 고정 라벨 질문을 라이브 인덱스에 물은 결과를 남기고, 사람이 받아들인 실행과 비교한다.
-- `search_log` 처럼 파생된 운영 데이터다 — CRM 자원이 아니다. 실행은 지우지 않는다(한 실행이
-- 질문 45개의 작은 기록이고, 크기가 문제인지는 측정한 뒤에 정한다).
--
-- - 점수(`top_distance` · `top_bm25`)는 `observations` 안에 `float.hex()` 문자열로 있다. JSON 수로
--   두면 되읽은 값이 비트 그대로라는 보장이 없고, 비교는 정확 일치다(§3.2 단계 5, I2).
-- - `corpus_version` 은 첫 질문 앞과 마지막 질문 뒤에 한 번씩 센 두 값을 둘 다 둔다. 다르거나 하나가
--   비면 판정은 `unsettled` 다.
-- - 기준은 테넌트마다 하나다. 바꾸는 길은 `nexus canary accept --run <id> --by <who>` 뿐이다(I5).
CREATE TABLE IF NOT EXISTS retrieval_canary_runs (
    id                     BIGSERIAL PRIMARY KEY,
    tenant                 TEXT        NOT NULL,
    clearance              TEXT        NOT NULL,
    top_k                  INTEGER     NOT NULL,
    labels_revision        TEXT        NOT NULL,
    queries_sha            TEXT        NOT NULL,
    search_fingerprint     TEXT        NOT NULL,
    embedding_model        TEXT,
    embedding_column       TEXT        NOT NULL,
    build_commit           TEXT,
    vector_index           JSONB       NOT NULL,
    corpus_version_before  TEXT        NOT NULL,
    corpus_version_after   TEXT        NOT NULL,
    started_at             TIMESTAMPTZ NOT NULL,
    finished_at            TIMESTAMPTZ NOT NULL,
    verdict                TEXT        NOT NULL CHECK (verdict IN (
                               'degraded', 'unsettled', 'no_baseline', 'baseline_mismatch',
                               'same', 'explained_change', 'unexplained_change')),
    verdict_detail         JSONB       NOT NULL,
    baseline_run_id        BIGINT      REFERENCES retrieval_canary_runs (id),
    observations           JSONB       NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_retrieval_canary_runs_tenant
    ON retrieval_canary_runs (tenant, id DESC);

CREATE TABLE IF NOT EXISTS retrieval_canary_baselines (
    tenant       TEXT        PRIMARY KEY,
    run_id       BIGINT      NOT NULL REFERENCES retrieval_canary_runs (id),
    accepted_by  TEXT        NOT NULL,
    accepted_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    note         TEXT
);
