---
id: SPEC-nexus-bm25-stored-length
type: spec
title: Keep BM25 statistics cheap — store chunk length and count df from matched rows,
  an amendment to SPEC-nexus-bm25-okapi-scoring §3.2
status: approved
date: '2026-12-10'
retractions:
- SPEC-nexus-bm25-stored-length
linked_adrs:
- ADR-0004
- ADR-0006
- ADR-0008
linked_specs:
- SPEC-nexus-bm25-okapi-scoring
tags:
- nexus
- search
- ranking
- amendment
approved_by: LivingLikeKrillin
reviewed_at: '2026-12-09T18:14:34Z'
content_hash: sha256:f21a123fcd2668336973b837fe6cae4610afad4887336ddac5b5002a0494f4f2
---

# Keep BM25 statistics cheap — store chunk length and count df from matched rows, an amendment to SPEC-nexus-bm25-okapi-scoring §3.2

## 0. Why this is a separate document

상위 문서 `SPEC-nexus-bm25-okapi-scoring`은 2026-12-09에 승인되었고 콘텐츠 해시가 찍혀 있다. `scripts/ledger_integrity.py`가 매 푸시마다 이 해시를 검사하므로 상위 문서는 수정하지 않는다. 상위 문서 §3.2 자체도 §6 지연 기준이 실패하면 `tsvector_ko`와 함께 기록되는 청크별 길이 컬럼 저장을 검토하고 별도 개정 문서로 작성하도록 명시했다. 본 문서가 그 개정이다. ADR-0008과의 관계는 상위 §2.1에 서술된 바와 같으며, 본 개정은 상위 문서의 통계 산출 방식만 바꿀 뿐 해당 분석에 추가하는 내용은 없다.

## 1. Goal

**`SPEC-nexus-bm25-okapi-scoring`의 점수 수식과 가시성 경계를 그대로 유지하면서, `N`, `avglen`, `df(t)` 산출 비용을 낮춰 §6 지연 기준(p95 증가 50 ms 이하)을 충족한다.** 본 개정은 상위 문서 §3.2의 통계 산출 방식만 바꾸며, 이에 따라 §6 검증을 다시 수행한다.

## 2. What was wrong

상위 문서 Unit 1은 커밋(`fd8ae1a`)되었다. Unit 2 기록(`records/audit/2026-12-09-bm25-unit2.md`)에서 동등성(상위 §6 1)은 통과했다. 청크별 SQL 점수와 하니스 간 최대 차이는 두 세트 모두 `7.1e-15`였고, 상위 10개 결과는 하니스 H1과 `239/240`, `45/45`에서 일치했다. 유일한 차이 1건은 점수가 `2e-15` 다른 키워드 경로 청크 두 개의 순서였다.

그러나 지연 기준(상위 §6 4)이 실패했다. 라이브 DB에서 `ts_rank_cd` 대비 `bm25`의 키워드 경로 p95 증가량은 허용 상한 50 ms를 크게 넘었다. 이에 따라 Unit 2는 중단되었고, 기본값은 바꾸지 않았으며 마이그레이션 056도 라이브 DB에 적용하지 않았다.

| 코퍼스 및 쿼리 세트 | `bm25` p95 증가량 (vs `ts_rank_cd`) | 상한 |
| --- | ---: | ---: |
| `merge2` 고정 20개 | +189.0 ms | 50 ms |
| `merge2` 최장 10개 | +169.2 ms | 50 ms |
| `design_docs` 고정 20개 | +164.8 ms | 50 ms |
| `design_docs` 최장 10개 | +149.1 ms | 50 ms |

라이브 `merge2`(가시 청크 1,985개) 분해 측정 결과, 병목은 BM25 산술이 아니라 **요청마다 모든 가시 행의 `tsvector_ko`를 읽는 비용**이었다.

- 모든 가시 `tsvector_ko`를 unnest해 길이와 `N`을 구하는 비용: 58.8 ms
- 가시 행의 `length(tsvector_ko)`만 읽는 비용: 46.3 ms
- GIN 인덱스를 통해 어휘소 3개의 `df`를 세는 비용: 5.7 ms

Pack A 스크래치 DB에서 먼저 시도한 대안(저장된 길이 + 어휘소별 상관 `df` 서브쿼리)은 점수는 같았으나 같은 DB의 Unit 1 SQL(107.0 ms) 대비 p95 1,125.9 ms가 나왔다. 원인은 확인하지 않았으며, 본 개정의 쿼리 형태는 어휘소별 서브쿼리를 쓰지 않는다.

## 3. Decision

### 3.1 Chunk length is stored

`chunks` 테이블에 `tsv_len integer` 컬럼을 추가한다. 값은 상위 §3.1의 `len(c)`와 같다. 즉 `tsvector_ko`의 모든 어휘소에 대해 위치 개수(위치 없이 저장된 경우 1)를 합한 값이다. `tsvector_ko`가 `NULL`이면 `0`으로 기록해, `tsvector_ko`가 없는 가시 행도 길이 0으로 `N`에 포함되는 상위 정의를 유지한다.

이 값은 `IMMUTABLE` SQL 함수 `tsvector_tf_sum(tsvector)`로 계산하고, `chunks`의 `BEFORE INSERT OR UPDATE OF tsvector_ko, tsv_len` 트리거로 동기화한다. 트리거가 `tsv_len` 갱신에도 동작하므로 `tsv_len`에 직접 값을 써도 계산된 값으로 덮어쓴다. 마이그레이션 057은 멱등하게 작성하며(`CREATE OR REPLACE FUNCTION`, `ADD COLUMN IF NOT EXISTS`, `CREATE TRIGGER` 앞의 `DROP TRIGGER IF EXISTS`, 재실행해도 안전한 백필), nullable 컬럼(테이블 재작성 없음), 함수, 트리거를 추가하고 단일 `UPDATE`로 기존 행을 백필한 뒤 `tsv_len`에 `NOT NULL DEFAULT 0`을 설정한다.

- **애플리케이션 코드(`nexus/index/bm25.py`) 대신 트리거를 쓰는 이유**: 현재 `tsvector_ko` 쓰기 경로는 세 곳이다. `index_chunk_bm25`(`nexus/index/bm25.py`)가 값을 채우고, `nexus/ingest/pipeline.py`와 `scripts/backfill_context_prefix.py`는 `NULL`로 되돌린다(2026-12-10 `nexus/` 전체 grep과 라이브 DB의 `pg_trigger` 조회로 확인했으며, `chunks`에 비내부 트리거는 없었다). 트리거는 모든 삽입과 `tsvector_ko` 또는 `tsv_len`을 건드리는 모든 갱신에서 `tsv_len`을 `tsvector_tf_sum(tsvector_ko)`와 같게 유지한다. 저장 통계의 불일치 가능성은 상위 문서가 저장 방식을 배제한 이유였다.
- **`STORED` 생성 컬럼을 쓰지 않는 이유**: 생성 컬럼 추가는 테이블을 재작성하고 모든 인덱스를 다시 만든다. 스크래치 DB에서 이 과정이 `ivfflat` 벡터 인덱스를 재구축했다(PostgreSQL이 `ivfflat` 빌드 알림을 출력했다). `ivfflat` 재구축은 리스트를 다시 학습시켜 벡터 경로 결과를 바꿀 수 있으므로 피해야 한다. 트리거 경로는 테이블 재작성 없이 nullable 컬럼을 추가하며, 백필 `UPDATE`는 새 인덱스 항목만 삽입할 뿐 `ivfflat`을 재학습시키지 않는다.

이 트리거는 저장소 마이그레이션 최초의 트리거다. `chunks`를 읽는 뷰는 두 개(`v_entropy_signals`, `v_entropy_signals_by_tenant`) 있으나, PostgreSQL 뷰의 컬럼 목록은 생성 시점에 고정되므로 컬럼 추가는 이 뷰들을 바꾸지 않는다. 코퍼스 버전(`nexus/search/versions.py`)은 `documents` 행을 해시하므로 백필은 어느 쪽에도 영향을 주지 않는다.

### 3.2 N and average length

`N`과 `avglen`은 여전히 요청마다 같은 SQL 문 안에서 상위 문서의 가시 집합(테넌트, 등급, 비격리, 활성 청크, 활성 문서)에 대해 계산한다.

```sql
N = count(*)::float8
avglen = sum(tsv_len)::float8 / NULLIF(count(*), 0)
```

정수 나눗셈은 `avglen`의 소수부를 잘라내므로 부동소수점 캐스트를 명시한다. `N = 0`이면 가시 행이 없으므로 매칭되는 행도 없고 문장은 행을 반환하지 않아 `NULL`인 `avglen`은 사용되지 않는다. 절삭 여부는 테스트로 검증한다(§7).

매칭되지 않은 행에 대해서는 정수 컬럼 하나만 읽고 `tsvector_ko`를 unnest하지 않는다. 상위 §3.2의 보안 속성은 그대로 유지된다.

### 3.3 df from matched rows

`df(t)`는 가시 집합 안에서 키워드 `tsquery`에 매칭된 행을 기준으로 센다. 이때 origin-time 윈도우와 doc-type 제외 조건은 적용하지 않는다(상위 문서와 같이 반환 행 필터링에만 적용한다). 매칭된 행의 `tsvector_ko`만 unnest하고 쿼리 어휘소만 남긴다.

`tokens_to_tsquery`(`nexus/index/bm25.py`)는 각 토큰을 따옴표로 감싸 ` | `로 연결하며 접두사(`:*`), AND, 부정 연산자를 쓰지 않는다. 그러나 `to_tsquery('simple', ...)`는 파서가 여러 어휘소로 나누는 토큰을 구(phrase)로 바꾼다. 예를 들어 `'foo-bar'`는 `'foo-bar' <-> 'foo' <-> 'bar'`가 된다(2026-12-10 라이브 DB에서 확인). 이 경우 `foo`는 포함하지만 해당 구는 포함하지 않는 가시 행은 매칭되지 않으므로, 매칭된 행에서만 `foo`의 `df`를 세면 과소 집계된다.

이에 따라 다음과 같이 결정한다. 어떤 토큰이 `to_tsvector('simple', token)` 아래에서 정확히 해당 어휘소 하나만 생성할 때 그 쿼리 어휘소를 "포괄(covered)" 어휘소로 정의한다. 포괄 어휘소의 `df`는 매칭된 행에서 센다(정확함: 포괄 어휘소를 포함한 모든 가시 행은 해당 OR 피연산자에 매칭된다). 그 외 쿼리 어휘소의 `df`는 같은 SQL 문 안에서 GIN 인덱스를 통해 전체 가시 집합에 대해 어휘소당 1회씩 센다. 저장소 레이블 세트의 전체 170개 쿼리 텍스트에서는 모든 토큰이 한글, 라틴 문자, 숫자로만 이루어져 포괄되지 않는 어휘소가 없었으므로 두 번째 경로는 드물다. 이 정확성 주장은 현재 빌더에 한정하며, 빌더가 따옴표로 감싼 피연산자를 ` | `로만 연결함을 테스트로 단언해 빌더가 바뀌면 테스트가 실패하게 한다(§7).

행별 길이는 unnest 결과가 아니라 `tsv_len`에서 읽는다.

### 3.4 Custom plan

해당 SQL 문은 단일 쿼리를 감싸는 트랜잭션 안에서 `SET LOCAL`로 `plan_cache_mode = force_custom_plan`을 설정해 실행한다. DB 계층은 `asyncpg`를 사용하며 문장을 prepare하므로, 반복 실행 후 PostgreSQL이 generic plan으로 전환할 수 있다. 애플리케이션과 PostgreSQL 사이에 커넥션 풀러는 없다. 애플리케이션은 `asyncpg` 풀(`nexus/db.py`, min 2, max 10)을 직접 사용하며 compose 파일에도 풀러가 없다. `SET LOCAL`은 트랜잭션 범위로 한정되므로 풀링된 연결의 다른 사용으로 누출되지 않는다.

가이드 코퍼스 스크래치 DB(573개 청크)에서 프로토타입 SQL로 65개 쿼리(`tests/eval/latency_queries.yaml` 20개 + Pack A 레이블 45개)를 웜업 후 측정한 결과는 다음과 같다.

| `plan_cache_mode` | p95 | max |
| --- | ---: | ---: |
| `auto` | 4,689.9 ms | 10,076.0 ms |
| `force_generic_plan` | 4,686.7 ms | 10,110.4 ms |
| `force_custom_plan` | 6.7 ms | 9.4 ms |

가장 느린 쿼리의 custom plan `EXPLAIN ANALYZE`는 10.6 ms였다. Pack A 스크래치 DB(1,906개 청크)에서는 세 모드 간 차이가 없었다(p95 약 41–42 ms). generic plan이 느려지는 원인은 조사하지 않았다. `ts_rank_cd` 기준선은 제품 기본 경로로 트랜잭션으로 감싸지 않으므로, 이 설정에 따른 추가 왕복 1회는 지연 비교에서 `bm25` 쪽 비용으로 산입된다.

### 3.5 What stays the same

다음 항목은 `SPEC-nexus-bm25-okapi-scoring`과 동일하다.

- 점수 수식(상위 §3.1: Okapi BM25, `k1 = 1.2`, `b = 0.75`, `tf`는 `tsvector_ko` 내 해당 어휘소 위치 개수이며 위치가 없으면 1, `len`은 `tf`의 합)
- 통계의 가시 집합 범위
- 신뢰도 입력(플래그 1을 쓴 최상위 `ts_rank_cd`)
- 스위치 `search.keyword_scoring`(기본값 `ts_rank_cd`)
- span 점수 종류 및 마이그레이션 056

#### 프로토타입 측정 요약 (참고, 승인 기준 아님)

스크래치 DB(임시 컬럼으로 마이그레이션 모사 후 제거)에서 Unit 1 SQL 대비 같은 65개 쿼리 4라운드를 비교한 결과, 점수 목록은 `1e-9` 이내로 일치했다(최대 차이 Pack A `7.1e-15`, 가이드 코퍼스 `1.8e-15`). 최상위 `ts_rank_cd` 값은 동일했고, Pack A에서 rid 순서가 달랐던 8회 실행은 모두 동점 허용 오차 안이었다.

| 스크래치 DB | `ts_rank_cd` p95 | Unit 1 `bm25` p95 | 프로토타입 p95 |
| --- | ---: | ---: | ---: |
| Pack A (1,906개 청크) | 14.6 ms | 106.6 ms | 42.7 ms |
| 가이드 코퍼스 (573개 청크) | 2.7 ms | 22.2 ms | 6.7 ms (custom plan) |

라이브 DB 읽기 전용 추정(저장 컬럼이 없어 `avglen`을 상수로 전달하고 행별 길이도 그 값으로 대체, custom plan, 직접 SQL 호출)에서는 `ts_rank_cd` 쿼리(약 9–10 ms; Unit 2 기록의 `_bm25_search` 측정치는 13.7–16.6 ms) 대비 p95 증가량이 다음과 같았다.

| 라이브 DB 추정 (vs `ts_rank_cd`) | 저장 길이 가정 | 매칭 행 unnest로 길이 계산 |
| --- | ---: | ---: |
| `merge2` 고정 20개 | +30.5 ms | +66.8 ms |
| `merge2` 최장 10개 | +19.4 ms | +42.3 ms |
| `design_docs` 고정 20개 | +27.6 ms | +54.4 ms |
| `design_docs` 최장 10개 | +16.9 ms | +38.8 ms |

매칭 행 unnest만으로 길이를 계산하면 고정 세트에서 50 ms를 넘기므로, 매칭 행 `df`뿐 아니라 저장된 길이 컬럼이 함께 필요하다. 다만 이 라이브 추정치는 가시 집합 `sum(tsv_len)` 계산, §3.4의 추가 왕복 1회, 그리고 직접 SQL 호출과 `_bm25_search` 사이의 격차(직접 호출 `ts_rank_cd` p95 약 9–10 ms 대 Unit 2 기록 13.7–16.6 ms)를 모두 생략했다. 따라서 이 결과는 모든 `tsvector`를 읽는 것이 주된 비용이었음을 보여 줄 뿐 §6 통과를 입증하는 근거는 아니며, 실제 판정은 §6을 따른다.

## 4. Non-goals

- 수식, `k1`, `b`, 신뢰도 입력, 스위치, span 종류, 가시 집합 범위 변경
- `N`, `avglen`, `df`를 위한 별도 통계 테이블이나 캐시 도입(모두 요청별 계산 유지; 저장하는 값은 해당 행 `tsvector_ko`의 순수 함수인 청크 길이뿐이다)
- PostgreSQL 확장 또는 외부 서비스 도입
- custom plan 강제 이상의 generic plan 저하 원인 규명

## 5. Units

- **Unit 1 (코드, 기본값 유지)**: 마이그레이션 057(함수, nullable 컬럼, 트리거, 백필, `NOT NULL DEFAULT 0`)을 추가하고, `_bm25_okapi_rows`(`nexus/search/hybrid.py`)의 `bm25` SQL을 §3.2–3.4 형태로 교체하며 §7 테스트를 작성한다. 기본 `ts_rank_cd` 모드에서 검색 결과(행, 순서, 점수, 신뢰도 입력)는 동일하며, 테이블에 컬럼 하나가 추가되고 모든 청크 쓰기에서 트리거가 실행된다.
- **Unit 2 (검증 및 전환)**: 스위치를 끈 상태로 라이브 DB에 마이그레이션 056과 057을 적용한다(랭킹 변화 없음). 마이그레이션 057은 단일 트랜잭션으로 실행되므로(저장소의 마이그레이션 실행기 `nexus/scripts/migrate.py`가 각 파일을 트랜잭션으로 감싼다) 컬럼 추가와 트리거 생성 사이에 행이 기록되지 않는다. 백필은 실행되는 동안 모든 청크 행에 락을 걸므로 인제스트가 실행되지 않는 시점에 적용한다. 적용 후 오래된 통계가 실행 계획을 바꾸지 않도록 §6 측정 전에 `VACUUM (ANALYZE) chunks`를 실행한다. 모든 라이브 청크에서 `tsv_len`이 `tsvector_tf_sum(tsvector_ko)`와 같은지 확인한 뒤, 상위 §6 항목을 `1(동등성) → 4(지연) → 2(회귀) → 3(블라인드 평가)` 순으로 상위 임계치 그대로 실행한다. 지연 기준이 실패해 Unit 2를 중단하면 롤백 마이그레이션(058)으로 트리거, 함수, 컬럼을 제거해 라이브 DB에 쓰지 않는 트리거를 남기지 않는다(마이그레이션 056은 유지한다). 모두 통과하면 상위 §5에 따라 기본값을 전환한다(카나리는 `explained_change`를 보고하며, 소유자가 새 베이스라인을 설정한다 — `SPEC-nexus-retrieval-canary` I5).

## 6. Acceptance (fixed before Unit 2 runs)

1. **상위 §6 1–4 전체 재실행**: SQL이 바뀌었으므로 내용과 임계치를 그대로 두고 전부 다시 실행한다.
   - 동등성: 가이드 코퍼스(240개) 및 Pack A(45개)
   - 지연: 라이브 `merge2` 및 `design_docs`의 고정 세트와 레이블 세트 최장 10개 질문, Unit 2 기록과 같은 스크립트로 `_bm25_search`를 통해 측정, p95 증가량 50 ms 이하
   - 회귀 세트
   - 블라인드 평가: `bm25`만 상위 10위 안에 올리는 문서 대상
2. **신규 — 백필 정합성**: 백필 후 라이브 청크 중 `tsv_len`이 `tsvector_tf_sum(tsvector_ko)`와 다른 행이 0건이어야 한다.
3. **신규 — 콜드 커넥션 50회 지연**: 새 풀에서 고정 20개 쿼리 세트를 반복해 처음 50회 호출에 대해 쿼리마다 두 모드를 번갈아 `_bm25_search`로 호출한다. 기준은 상위 §6 4와 같으며, `merge2`와 `design_docs`에서 `ts_rank_cd` 대비 `bm25`의 p95 증가량이 50 ms 이하여야 한다.
4. **신규 — 다수 매칭 쿼리 지연**: `merge2`와 `design_docs` 각각에 대해 저장소 레이블 세트에서 해당 테넌트의 매칭 행이 가장 많은 쿼리 텍스트 10개를 세 번째 세트로 삼아 같은 기준(`ts_rank_cd` 대비 `bm25`의 p95 증가량 50 ms 이하)을 적용한다.
5. 지연 기준이 다시 실패하면 Unit 2를 중단한다. 이 경우 롤백 마이그레이션(058)으로 트리거, 함수, 컬럼을 제거해 라이브 DB에 쓰지 않는 트리거를 남기지 않으며, 마이그레이션 056(CHECK 허용 값 1개 추가)은 유지한다. 본 문서는 추가 개정을 약속하지 않는다.

## 7. Tests (Unit 1)

- **트리거**: 삽입 직후와 `tsvector_ko` 갱신 후 `tsv_len`이 상위 §3.1 길이와 같고, `tsvector_ko`를 `NULL`로 바꾸면 `0`이 되며, `tsv_len`에 직접 쓴 값은 계산값으로 덮어써지며, 두 열을 모두 건드리지 않는 갱신에서는 값이 유지됨을 확인한다.
- **백필**: 마이그레이션 057 백필 후 `tsv_len`이 `tsvector_tf_sum(tsvector_ko)`와 다른 행이 없음을 확인한다.
- **매칭 행 `df` 및 `avglen` 정확성**: (a) 픽스처에서 SQL 문이 계산한 `df`가 전체 가시 집합의 `df`와 같음을 확인한다(구에는 매칭되지 않지만 부분 어휘소가 나타나는 행이 있는 하이픈 토큰 쿼리 포함). (b) 저장소 레이블 세트의 모든 쿼리 텍스트에 대해 실제 토크나이저와 `tokens_to_tsquery`가 따옴표로 감싼 피연산자를 ` | `로만 연결한 결과를 생성함을 확인한다. (c) 정수 나눗셈이면 소수부가 잘리는 픽스처에서 SQL 문이 계산한 `avglen`이 정확한 몫과 같음을 확인한다.
- **상위 Unit 1 테스트**: `nexus/tests/test_keyword_bm25_scoring.py` 전체가 새 SQL에 대해 수정 없이 통과한다(Python 참조 구현과 `1e-9` 이내 일치, 희귀어 우위, 등급 격리, 필터 독립성, 두 모드의 매칭 집합 일치, 기본 모드 불변, 모든 매칭 행 0 초과).
- **Custom plan**: 문장이 `plan_cache_mode = force_custom_plan`으로 실행됨을 같은 트랜잭션 안에서 확인한다.
- **기본 모드 회귀**: `tests/test_bm25_length_normalization.py`가 기본 설정에서 계속 통과한다.

## 8. Risks and limits

- **저장소 최초의 트리거**: 코드 리뷰어와 `nexus/CLAUDE.md` 독자가 아직 예상하지 않는 종류의 동작 요소다. Unit 1에서 `nexus/CLAUDE.md`의 seam map에 한 줄을 추가한다.
- **백필에 따른 락과 테이블 팽창**: 백필이 실행되는 동안 모든 청크 행에 락을 걸고 한 번씩 갱신하므로 인제스트가 없을 때 적용해야 하며, vacuum 전까지 테이블 bloat가 발생한다. 오래된 통계로 실행 계획이 바뀌지 않도록 §6 측정 전에 `VACUUM (ANALYZE) chunks`를 실행한다.
- **라이브 추정치의 한계**: 라이브 DB 추정치는 가시 집합 `sum(tsv_len)`, §3.4의 추가 왕복 1회, 그리고 직접 SQL과 `_bm25_search` 사이의 격차를 생략했다. 실제 판정은 §6이다.
- **매칭 행 수에 비례하는 비용**: 흔한 쿼리 토큰이 테넌트 청크 대부분에 매칭되면 그 행들이 모두 unnest된다(§6 4에서 검증한다).
- **Generic plan 원인 미확인**: custom plan 강제는 증상을 완화할 뿐 원인을 밝히지 않는다. 기본 `ts_rank_cd` 쿼리가 같은 현상에 노출되는지는 여기서 확인하지 않았다.
- **트랜잭션 오버헤드**: `SET LOCAL`을 위해 호출마다 트랜잭션이 필요하므로 왕복이 1회 늘어나며, `ts_rank_cd` 기준선은 트랜잭션으로 감싸지 않으므로 이 비용은 지연 비교에서 `bm25` 쪽에 산입된다. 커넥션 풀러는 없고 `SET LOCAL`은 트랜잭션 범위로 한정되므로 풀링된 연결의 다른 사용으로 누출되지 않는다.

## 9. Open decisions (owner)

- 본 개정 문서의 승인 여부.
- 상위 문서의 미결 결정(§9)은 그대로 유지되며, 본 개정이 추가하는 항목은 없다.

## 10. Backstop record

본문에 둔다. 승인 해시는 본문만 덮으므로(`Artifact.recompute_hash()`), 머리말에 둔 판정은 승인 뒤 고쳐져도 드러나지 않는다.

```yaml
backstop:
- row: adr-0008-retrieval-stack
  reread: performed 2026-12-10 — ADR-0008 §5 와 재개 조건 표를 이 기록을 쓰면서 읽었다. 작업이
    끝난 뒤의 재독이며, 재개 조건 (a)(b)(c) 는 다시 확인하지 않았다.
  clause: none
  ruling: does-not-fire
  declared_by: LivingLikeKrillin
  declared_at: '2026-12-10'
  reason: >-
    기존 키워드 경로의 점수 함수를 설정 뒤에서 바꿀 뿐이다. 새 검색 경로, 두 번째 색인 백엔드,
    토크나이저·임베딩 모델 교체, 새 커넥터 중 어느 것도 아니며 기본값은 꺼져 있다. 저장 길이
    열(마이그레이션 057)은 Unit 2 중단과 함께 058 로 되돌렸다.
```

판정은 2026-12-10 대화에서 소유자가 내렸다. 이 칸들은 그 판정을 옮겨 적은 것이며, 판정이 있었다는 사실을 증명하지는 않는다. 해시도 머리말에 있어서, 본문을 고치고 해시를 다시 계산하면 커밋 하나로 끝나고 이를 감지할 장치가 없다.
