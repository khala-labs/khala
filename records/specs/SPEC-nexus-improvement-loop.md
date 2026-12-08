---
id: SPEC-nexus-improvement-loop
type: spec
title: Improvement loop — a production question becomes a label, a change becomes
  a version, and the two halves are compared by version
status: approved
date: '2026-11-02T16:01:49Z'
linked_adrs:
- ADR-0002
- ADR-0003
- ADR-0004
- ADR-0006
tags:
- nexus
- evaluation
- observability
- llmops
approved_by: LivingLikeKrillin
reviewed_at: '2026-12-08T19:21:16Z'
content_hash: sha256:9c0b329d2149a38dad3020110355a45946c5622b796e34d12edc7a9f19a4bf6f
---

# Improvement loop — a production question becomes a label, a change becomes a version, and the two halves are compared by version

> **인용 표기.** 코드 인용은 **2026-12-09 재확인**이고 파일과 심볼로 적는다. 줄 번호는 꼭 필요한 곳에만
> 두었다 — 5판까지 같은 사실을 두 줄 번호로 적은 자리가 있었다(3차 비평 I-014).
>
> **판.** 6판이다. 1판 → Arbiter 비평 1차 21건 → 2판 → 외부 모델 검토(「승인 불가」) → 3판 → Arbiter 비평 2차
> 17건 → 4판 → 새 저장소로 옮기며 코드로 재확인 → 5판 → Arbiter 비평 3차 17건(사이드카는 커밋 `1393cfe` 의
> `records/.reviews/SPEC-nexus-improvement-loop.md`) → 그 뒤 들어온 코드와 2026-11-29 수동 한 바퀴로 재확인 →
> 6판. 판마다 바뀐 것은 §0 에 있다.

## 0. 판마다 무엇이 틀렸었나

### 0.1 2판 → 3판 (외부 검토)

1. MCP 는 미루지 않아도 됐다 — `NEXUS_MCP_TOKEN` 을 넘기는 HTTP 클라이언트이고 `nexus_answer` 는
   `/search/answer` 를 부른다.
2. 기록·보존용 `req.tenant` 는 `principal.tenant` 다. `read_tenants=T` 만으로는 T 의 보존 정책을 보지 않는다.
3. 「어느 둘도 조인되지 않는다」는 과장이었다. 맞는 말은 「직접 공유하는 키를 두지 않는다」까지다.
4. CLI 재생은 운영 요청의 재생이 아니다(clearance 고정, `degraded` 미출력, `--no-answer` 행의 빈 버전 값).
5. 답변 하니스는 `search_log` 에 쓰지 않고 매니페스트를 요구한다.

### 0.2 3판 → 4판 (비평 2차)

1. n=1 은 재현이 아니라 **경로가 한 번 관통했다**는 것이다. 재현은 두 번째 질문이다.
2. 14일 판정은 ADR-0002 gate ⓐ(이해도 계측)가 아니라 이 SPEC 자신의 멈춤 규칙이다.
3. before 도 3회다. 전후 표본이 비대칭이면 분산을 개선으로 읽는다.
4. 코퍼스는 고침 구간에서 움직이지 않아야 한다. before 는 고침 직전에 다시 받는다.
5. 실행 기록은 두 겹(만료하는 원문 겹 · 남는 환원본)이다. 같은 조건에 요청 옵션과 principal 을 넣었다.

### 0.3 4판 → 5판 (코드로 재확인, 2026-11-13)

1. 「스니펫 ≥1 이고 `abstained`」는 성립할 수 없다 — `abstention()` 은 답변 근거가 0건일 때만 참이다.
2. 모델 id 는 응답 `usage.model` 에 있다. 조건 ④ 를 판정 조건으로 올렸다.
3. 답변 하니스는 `hybrid_search` 를 직접 부르고 HTTP 는 `retrieve_for_answer` 를 탄다 — 다른 경로다.
4. MCP 는 서식 텍스트만 돌려줘 U3 기록을 못 남긴다. before/after 는 직접 HTTP 로만 받는다.
5. `corpus_version` 은 호출자 등급의 함수이기도 하다.
6. A2A 는 principal 을 받지만 `record_search` 에 넘기지 않는다. 넓히지 않는다.

### 0.4 5판 → 6판 (비평 3차 17건 · 그 뒤 들어온 코드 · 수동 한 바퀴)

**그 뒤 들어온 코드.**

1. **`search_log` 가 어느 모델이 답했는지 적는다** — `llm_provider` · `llm_model` · `llm_model_served` ·
   `llm_served_missing` · `rewrite_model_served`(migration 054, `SPEC-nexus-llm-call-record`). 응답의
   `usage` 도 `provider` · `served_model` 을 낸다(`llm/answer.py` `generate_answer`). 조건 ④ 는 응답 모델로
   판정하고, 설정 모델(`model`)이 아니라 **응답이 밝힌 모델**(`served_model`)을 쓴다.
2. **인증을 거치는 `GET /version` 이 있다**(`nexus/version_info.py` `build_version`) — `prompt_version` ·
   재작성 해시 · `search_fingerprint` · 임베딩 모델 · 기동 커밋(`NEXUS_BUILD_COMMIT`). 검색 코드 고침은 세 버전
   값 어디에도 안 잡히는데(비평 I-006) 기동 커밋으로는 잡힌다. 6판은 이것을 네 번째 지목 값으로 쓴다(§3.4).
3. **검색 canary 가 있다**(`nexus canary run`, `SPEC-nexus-retrieval-canary`). 고정 라벨 질문의 검색 결과가
   바뀌었는지, 바뀌었다면 기록된 버전이 설명하는지를 판정한다. 5판의 「하니스 회귀 검사」는 다른 검색 경로와
   다른 코퍼스를 보고 있어 고침에 대해 아무것도 말하지 못했다(I-009). 6판은 하니스를 U3 에서 뺀다. 검색 쪽
   고침에는 canary 를 전후에 돌리되, canary 도 T 를 보지 않으므로 관통 조건이 아니라 곁 기록이다(§3.4).
4. **보존을 켜는 CLI 는 일부러 없다.** `nexus/cli.py` 의 query-text 절 머리말: CLI 한 줄로 켜지게 하면
   「고지 없는 켜짐이 기본 경로가 된다」. 켤 때는 `query_retention` 에 직접 INSERT 하고 무엇을 고지로
   가리켰는지 PR 본문에 인용한다(`SPEC-nexus-query-text-retention` §3.2). 5판 U1 의 `query-text enable`
   명령은 그 결정을 뒤집는 것이었다. 6판은 명령을 만들지 않고 그 절차를 따른다.
5. **응답 모델을 principal 마다 고를 수 있다**(`config.yaml` `principals`, `SPEC-nexus-per-principal-answer-backend`).
   키리스 브리지(`claude-code`)는 `owner: true` 인 principal 만 쓴다. U2·U3 의 HTTP 실행은 그런 principal 로
   보내 지출을 0 으로 둔다(I-016).

**2026-11-29 수동 한 바퀴**(`records/audit/2026-11-29-improvement-loop-manual-01.md`). 승인 전에 평가 라벨
`pb-comp-06` 으로 손으로 한 바퀴를 돌렸다. 단계는 다 돌았고 고침은 효과가 없었다. 이 SPEC 에 남긴 것 셋:

6. **그 실패는 `facts_present` 로 판정되지 않는다.** 실패는 「다른 문서의 관행을 질문의 답으로 단정한다」였고,
   가려진 판독자가 `asserted` / `disclosed` 로 읽어야 했다. `facts_present` 는 요구 사실이 답에 있는지만 본다.
   그래서 6판의 첫 관통은 **요구 사실이 빠지는 실패**로 한정하고, 단정형 실패는 첫 관통의 질문으로 쓰지 않는다
   (§3.3, §4).
7. **시간은 고침이 아니라 실행과 판독에 들었다.** 전후 3회 × 2 와 판독이 대부분이었다. U3 의 실행을 스크립트
   하나가 하도록 둔 것(§3.4)은 이 때문이다.
8. **비교가 성립한 이유는 실행 파일에 `prompt_version` 이 남아 있었기 때문이다.** 환원본이 버전 값을 반드시
   든다는 설계(§3.4)가 맞았다.

**비평 3차의 처분은 사이드카의 처분 파일에 있다.** 본문에서 바뀐 자리: I-001 재생 principal(§3.2) ·
I-002 임시 요구를 먼저 서명(§3.3) · I-003 근거 틀림은 회차별 `unverified_citations` 로만 · I-004 「다수」 정의 ·
I-005 LLM 호출 실패는 첫 관통에서 뺀다 · I-006 네 번째 지목 값 · I-007 만료 중간 규칙 · I-008 환원본 해시 입력 ·
I-009 하니스 제거 · I-010/I-011 근거 문장 · I-012 ⑤ 의 한계 · I-013 동결 확인 · I-014 인용 · I-015
`evidence_snippets` 와 기권의 같음 · I-016 백엔드 · I-017 U4 의 clearance 열.

**6판 초안에 대한 비평 4차 15건**도 같은 판 안에서 반영했다(처분 파일). 바뀐 자리: 부류의 적용 순서(I-001) ·
앞 3회 전부 불성립과 ① 의 요구 확인(I-002 · I-009, 우연 관통 확률 §1) · 적재 시각 규칙을 코퍼스 고침의 새
문서로 한정(I-003) · `P` 와 `R` 의 같은 백엔드(I-004) · `P`/`R` 의 같은 검색 결과 확인(I-005) · 빈
`served_model` 회차(I-006) · 고침 종류 표와 `task up`, 회차별 `HEAD`(I-007 · I-015) · supersede 는 코퍼스
고침(I-008) · 후보 id 와 라벨의 만료(I-010) · 만료를 지우는 명령(I-011) · canary 가 보는 코퍼스(I-012) ·
U1 의 근거 문장(I-013) · ①② 의 멈춤 규칙(I-014).

## 1. Goal

khala 의 답변 품질을 고치는 순환의 **경로를 끝까지 한 번 관통**한다. 조각은 다 있는데 이음매 셋이
끊어져 있다. 운영 질문이 평가 라벨이 되는 경로가 없고, 고침의 전후를 **같은 조건**으로 대 본 기록이
없고, 변경 전후를 버전으로 가른 집계가 없다.

「관통했다」의 정의: **보존된 실제 질문 하나에 대해, 고침 직전 3회와 고침 뒤 3회의 응답이 같은 조건으로
보호된 실행 기록에 남고, 고침이 지목한 버전 값만 다르고, 사람이 서명한 요구가 앞 3회에서 전부 불성립 ·
뒤 3회에서 2회 이상 성립한다.** 두 번째 질문이 독립적으로 같은 경로를 지나면 그때 「재현됐다」고 적는다.
집계(U4)는 운영 관측이고 증명이 아니다.

**관통은 고침이 들었다는 증거가 아니다**(4차 비평 I-009). 생성은 결정론이 아니다. 고침이 아무것도 바꾸지
않았어도 한 질문의 참 성립률이 p 면 「앞 3회 전부 불성립 · 뒤 3회 중 2회 이상 성립」이 우연히 나올 확률은
(1−p)³ · (3p²(1−p) + p³) 이고, 가장 큰 값은 p ≈ 0.36 에서 약 **7.7%** 다(앞을 「3회 중 2회」로 두면 p = 0.5 에서
25% 였다 — 그래서 앞을 전부 불성립으로 올렸다). 관통은 경로가 한 번 돌았다는 기록이고, 고침의 효과는 두 번째
관통과 그 뒤의 운영 관측으로만 말한다.

**왜 승인을 먼저 받는가.** 이 저장소의 규칙이다 — SPEC 은 critique → disposition → approve 를 거친 뒤에
구현한다(`CONVENTIONS.md`, `records/` 원장과 `scripts/ledger_integrity.py`). ADR-0003 §4 는 이 규칙의 근거가
아니다(I-010). 14일 판정(§3.2)은 이 SPEC 의 멈춤 규칙이고 ADR-0002 의 게이트가 아니다.

**수요 신호와의 관계**(3차 I-011 · 4차 I-013). ADR-0002 는 기능을 관측된 신호에 묶으라고 한다. U0 는 이미 있는
기능의 결함 고침이다. **U1 은 신호 없이 시작한다** — principal 둘과 테넌트 `T-replay` 를 더하고 T 의 질문
텍스트 보존을 켠다. 보존은 프라이버시 비용이 있다. U1 이 신호 없이 서는 이유는 U1 자체가 그 신호를 얻는
수단이기 때문이다: 유입이 있는지는 보존을 켜야 보인다. 그래서 U1 은 기한으로 묶는다 — 14일 판정의 멈춤
규칙(§3.2)이 U1 을 끝낸다. U2 이하는 그 판정이라는 신호가 있어야 시작하고, U4 는 두 번째 관통 뒤로 미뤘다(§3.5).

## 2. What exists

### 2.1 관측

- `search_log`(`nexus/init.sql`): `path` · `route` · `tenant` · `read_scope` · `clearance` · `no_answer` ·
  `llm_failed` · `n_citations` · `unverified_citations` · `prompt_version` · `corpus_version` ·
  `search_fingerprint` · `degraded`, 그리고 migration 054 의 `llm_provider` · `llm_model` · `llm_model_served`.
- `/search/answer` 응답(`nexus/api.py`): `evidence_snippets` · `unverified_citations` · `usage`(`model` ·
  `provider` · `served_model`) · `abstained` · `abstain_reason` · `llm_failed` · `degraded` · 세 버전 값.
- **`abstained` 와 「스니펫 0건」은 같은 조건이다**(I-015). `abstention()`(`llm/answer.py`)은
  `packet.snippets` 가 비었을 때만 참이고, 응답의 `evidence_snippets` 는 `evidence_view(packet)` 이 같은
  `packet.snippets` 를 하나도 거르지 않고 옮긴 것이다(`annotate_staleness` 는 표시만 더한다,
  `documents/staleness.py`).
- `prompt_version` 은 프롬프트 모듈 소스 전체의 해시다(`llm/prompt_version.py` 머리말). `search_fingerprint` 는
  런타임 설정의 함수, `corpus_version` 은 **읽기 범위 안 active 문서 · 호출자 등급 이하**의 함수다
  (`search/versions.py`). 검색 **코드**는 셋 어디에도 안 들어간다.
- `GET /version` 의 `build_commit` 은 기동할 때의 `NEXUS_BUILD_COMMIT` 이다. 라이브는 `--reload`
  (`nexus/Dockerfile`)라 코드 파일이 바뀌어도 이 값은 다음 `task up` 까지 그대로다. 프롬프트 모듈 밖의 답변
  코드(`evidence_view` · `documents/staleness.py` 등)는 어느 버전 값에도 안 들어간다.
- **키리스 브리지는 응답 모델을 밝힌다.** 2026-12-08 라이브(ROADMAP 「다음 실험」 2): 브리지로 답한
  `ko_eval_packa` 라벨 질문 5건 모두 `llm_model_served` 가 기록됐다. 밝히지 못하면 `llm_served_missing` 에
  이유가 남는다.
- `v_search_health`: 7일 · `path, route` · 비율 열.
- **principal 은 저장되지 않는다**(`search/query_retention.py` `retain`).

### 2.2 피드백

- `answer_key`(CSPRNG)는 질의·신원과 직접 공유하는 키가 없고 답변 본문과는 조인된다. 사유 넷 고정.
- Slack 포인터 90일 NULL 은 설계일 뿐 `purge_pointers()`(`feedback/store.py`)를 부르는 곳이 테스트밖에 없다.

### 2.3 질의 텍스트 보존

- 게이트(`query_retention.retain`): 테넌트 행 · `notice_shown` · principal 허용목록. 허용목록 밖이면
  `out_of_scope` 를 센다. **테넌트 행이 없으면 아무것도 세지 않고 `off` 다.**
- 켜는 CLI 는 일부러 없다(§0.4-4).
- `kind='user'|'rewritten'`. **`query-text export` 는 `kind` 도 만료도 안 보고 `kind` 를 내지도 않는다**
  (`cli.py` `query_text_export` — `tenant` 와 `seen_count` 만 거른다).
- HTTP 와 MCP 는 보존된다. CLI 와 A2A 는 안 된다.

### 2.4 평가 · 검색 감시

- 라이브 테넌트 라벨은 Pack B(`scripts/ko_eval_packb.py`): 스냅샷 테넌트 + `tests/eval/local/` 매니페스트.
- 답변 하니스(`scripts/ko_eval_answer_run.py`)는 `hybrid_search` 를 직접 부르고 `search_log` 에 쓰지 않는다.
  `--qid` 는 없다.
- 채점기 `facts_present(must_contain, text)`(`scripts/ko_eval_answer_quality.py`).
- 검색 canary(§0.4-3): `ko_eval_packa` 의 라벨 질문 45개, 판정 일곱, 기준은 사람이 수락한다.

## 3. Design

**순서: U0(a·b) → U1 → 14일 판정 → U2 → U3(첫 관통) → 두 번째 관통 → U4 → U5.**

### 3.1 U0 — 설계와 무관한 결함 둘 (각각 작은 PR, 승인 전 가능)

| # | 결함 | 고침 |
|---|---|---|
| U0-a | `query-text export` 가 `kind` 와 만료를 안 본다 | `--kind user` 기본, `first_seen + retain_days` 지난 행 제외, 출력에 `kind` 와 `expires_at` |
| U0-b | `purge_pointers()` 호출처 없음 | `purge_schedule.run_once` 에 연결 |

5판의 `--exclude-prefix`(합성 표식 거르기)는 뺐다 — 재생이 보존 행을 남기지 않게 했으므로(§3.2) 거를 것이 없다.

### 3.2 U1 — 유입, 재생 principal, 14일 멈춤 규칙

- **운영 principal** `P`: `tenant=T` · `read_tenants=(T,)` · clearance 고정(권고 INTERNAL) ·
  `llm_provider: claude-code` · `owner: true`. **에이전트(세션) 하나에 토큰 하나.** 공유 토큰은 principal 을
  뭉친다. `P` 는 소유자 본인의 에이전트가 쓰는 신원이라 브리지 조건(`owner: true`)에 맞는다.
- **재생 principal** `R`(3차 I-001): `tenant=T-replay` · `read_tenants=(T,)` · `P` 와 같은 clearance ·
  `P` 와 **같은 백엔드**(4차 I-004). 운영에서 본 실패를 다른 모델로 다시 보면 「같은 질문, 같은 조건」이
  `R` 끼리의 말이 된다. 같은지는 `search_log` 의 `llm_model_served` 로 확인한다 — `P` 의 행과 `R` 의 행이
  같은 응답 모델이어야 한다. `T-replay` 에는 `query_retention` 행을 두지 않는다. 그러면
  `R` 의 요청은 **같은 질문 텍스트 그대로** T 의 코퍼스를 같은 등급으로 읽고, 보존 행도 `out_of_scope` 도
  남기지 않는다(§2.3). 질문에 표식을 붙이지 않으므로 검색 입력이 운영 질문과 같다. `search_log` 의 귀속
  테넌트는 `T-replay` 가 되어 운영 행과 섞이지 않는다.
- **보존 켜기**: `query_retention` 에 `T` 행을 INSERT — `principals=[P]` · `notice_shown` · `retain_days`(권고 30).
  PR 본문에 고지를 인용한다(`SPEC-nexus-query-text-retention` §3.2). 「프라이버시 비용 없음」이라 하지 않는다.
- **즉시 확인**: 켠 직후 `P` 로 고유 질문 하나 → export 에 `kind=user` 로 보이고, 같은 질문을 `R` 로 보내면
  `seen_count` 가 그대로인지. **그리고 두 응답의 `evidence_snippets` 가 같은 `chunk_rid` 를 같은 순서로
  드는지**(4차 I-005) — `principal.tenant` 가 검색에 끼어드는 자리가 있으면 여기서 갈린다. 검색은 같은 입력에
  비트 단위로 같은 결과를 낸다(canary 측정, `KOREAN_SEARCH_QUALITY.md` §9). 다르면 U1 을 멈추고 그 자리를
  찾는다. 그 질문 행은 확인 뒤 지운다.
- **14일 판정 = 분류**: ① 무유입 → 배선 · 그 프로젝트의 CLAUDE.md · 토큰 범위. ② 보존 실패 → `out_of_scope` ·
  `refused_no_notice` 카운터. ③ 후보 없음 → 다음 14일. **① 이나 ② 가 2회 연속이면 이 SPEC 을 멈추고
  소유자에게 돌린다**(4차 I-014). ③ 이 3회 연속이면 U2 의 부류 기준을 재검토하고, 6회 연속이면 멈추고
  소유자에게 돌린다. 「주 10건」 문턱은 두지 않는다.
- 그 프로젝트 리포의 「khala 를 먼저 치라」는 **전제**이고 입구는 MCP/HTTP 토큰이다
  (`nexus/docs/TENANT_ONBOARDING.md`).

### 3.3 U2 — 선별: 임시 요구, 재검색 3회, 부류

후보 하나를 고르는 순서:

1. **후보 질문**: 보존 질문(`kind=user`) 중 하나. 👎 피드백이 붙은 답은 우선 후보다 — 👎 는 **후보를 고르는
   데만** 쓰고 회차별 판정에는 쓰지 않는다(I-003).
2. **임시 요구를 먼저 쓴다**(I-002). 에이전트가 보존 원문(또는 👎 답 본문)에서 `must_contain` 초안을 쓰고
   소유자가 서명한다. 후보 파일에 `requirement_from: <cand id>` · `requirement_signed_at` 을 남긴다. 이 요구가
   부류 판정의 기준이다. **코퍼스 고침에만 붙는 규칙**(4차 I-003): 그 고침이 **새로 넣는 문서**의 적재 시각이
   `requirement_signed_at` 뒤여야 한다. 아니면 「문서에 맞춰 쓴 요구」이고 첫 관통의 질문으로 쓰지 않는다.
   프롬프트 · 검색 설정 · 코드 고침은 문서를 넣지 않으므로 이 규칙이 걸리지 않는다.
3. **재검색 3회**(I-004): `R` 로 HTTP `/search/answer` — single-turn · 고정 `top_k` · history 없음.
4. **부류**: 3회 **전부** 요구 불성립일 때만 후보다(§1 의 앞 3회 조건과 같다). 회차마다 아래 표를 **위에서부터**
   적용해 처음 맞는 부류 하나를 붙이고(4차 I-001 — 부류는 서로 겹치지 않는다), 3회 중 2회 이상이 같은 부류면
   그것이 후보의 부류다. 2회 이상인 부류가 없으면 부류는 「섞임」이고 첫 관통에 쓰지 않는다.

| 순서 | 부류 | 회차 판정(응답 필드, 요구 불성립인 회차에서) | 보통의 고침 |
|---|---|---|---|
| 1 | 검색 실패 | `evidence_snippets` 0건(= `abstained`) | 코퍼스 · 검색 설정 · 코드 |
| 2 | 근거 틀림 | 스니펫 ≥1 · `unverified_citations > 0` | 검색 설정 · 코퍼스(supersede 포함) |
| 3 | 생성 실패 | 스니펫 ≥1 · `unverified_citations = 0` | 프롬프트 · 코퍼스 |

- **supersede 는 코퍼스 고침이다**(4차 I-008). `documents.status` 를 바꾸므로 `corpus_version` 을 움직인다.
  고침 구간의 「적재 · 개정 · supersede 금지」(§3.4)는 고침 그 자체 하나를 뺀 나머지에 대한 규칙이다.

- **「요구 성립」의 정의**(I-004): 한 회차의 답에서 `facts_present` 가 그 요구의 `must_contain` **전부**에 대해
  참. 「다수」라는 말은 회차 수(3회 중 2회)에만 쓴다.
- **후보가 아닌 것**: `degraded` 가 찍힌 회차(일시 장애), `llm_failed=true` 인 회차(I-005 — 모델 호출 실패는
  배관이고 답변 품질의 실패가 아니다). 그런 회차가 있으면 그 재검색을 버리고 다시 3회를 받는다.
- **첫 관통의 질문이 아닌 것**: 요구 사실은 다 있는데 다른 문서의 내용을 질문의 답으로 단정하는 실패
  (§0.4-6). 그 판정은 가려진 판독자가 해야 하고 `facts_present` 로는 안 된다. 그런 후보는 후보 파일에 남기되
  첫 관통에 쓰지 않는다.
- **`qid`**: 라벨 파일의 `id`. 후보 단계의 임시 식별자는 `cand-<임의 8자>` 다(4차 I-010). 5판은
  `retention_key` 앞 8자를 썼는데, 그 키는 소금 없는 `sha256(tenant‖\0‖text)` 이라(`query_retention.retention_key`)
  질문에서 나온 값이다. 라벨로 올릴 때 `qid` 를 발급하고 후보 파일에 매핑을 남긴다.
- **자리**: `tests/eval/local/<tenant>/`(이미 `.gitignore`). 후보 · export 원본 · **라벨 파일** · 실행 기록.
  만료 메타는 사이드카 `expiry.json`(파일별 `expires_at`)이고 서명 대상 라벨 파일 안에는 넣지 않는다.
  `expires_at ≤ 해당 보존 행의 first_seen + retain_days`.
- **라벨도 만료된다**(4차 I-010). `from_user_query` 라벨은 질문 원문과 그 원문에서 쓴 `must_contain` 을 들고
  있어 원문 겹이다. `expiry.json` 이 라벨 파일도 덮는다. 만료 뒤에 남는 것은 `record.json` 뿐이다. 라벨을
  만료 너머로 두려면 §7-5 의 사람 검토로 공개 승격하는 길 하나다.
- **만료를 지우는 것**(4차 I-011): 루프의 실행 스크립트(`scripts/improvement_loop.py`, U2 에서 만든다)가
  **어느 명령이든 시작할 때** `expiry.json` 을 읽고 지난 파일을 지운다. `task up` 도 같은 명령(`expire`)을
  부른다. 이 파일들은 DB 행이 아니라 `purge_schedule` 이 닿지 않는다.
- **만료가 중간에 오면**(3차 I-007): 원문 겹이 만료되기 전에 U3 의 after-3 까지 끝나지 않으면 그 후보는
  **버린다**. 환원본에 `abandoned: expired` 를 남기고 다음 후보로 간다. 만료를 늘리기 위해 `retain_days` 를
  고치지 않는다. U2 를 시작할 때 남은 기간이 7일 미만인 후보는 고르지 않는다.
- **U0-c**: `label_authoring_check.py` 가 `ko_eval_labels.check(..., require_corpus_binding=True)` 를 먼저
  부르고 실패면 0 을 돌려주지 않는다. 이 설계의 판정 기준을 바꾸므로 U2 안에서 한다.
- 성공 기준: 서명된 `from_user_query` 라벨 1건 이상.

### 3.4 U3 — 관통: 한 질문의 보호된 실행 기록, 두 겹

before/after 는 **`R` 로 직접 HTTP `/search/answer`** 에 보낸다. 한 번의 실행은 스크립트 하나가 한다: 먼저
`GET /version` 을 받고, 라이브가 읽는 체크아웃의 `HEAD` 와 작업 트리가 깨끗한지를 적고, 질문을 보내고,
응답을 저장한다(§0.4-7).

**고침 종류와 그 고침을 라이브에 올리는 법**(4차 I-007 · I-015):

| 종류 | 지목 값 | 올리는 법 |
|---|---|---|
| 코퍼스(적재 · 개정 · supersede) | `corpus_version` | 그 적재 하나. 재기동 없음 |
| 프롬프트 | `prompt_version` | 커밋 → `task up` |
| 검색 설정(`config.yaml`) | `search_fingerprint` | 커밋 → `task up` |
| 코드(검색 · 답변 경로, 프롬프트 모듈 밖) | `build_commit` | 커밋 → `task up` |

코퍼스가 아닌 고침은 **전부 커밋 뒤 `task up` 으로 다시 띄운다.** `--reload` 가 설정 파일을 다시 읽는지에
기대지 않고, `build_commit` 이 실제로 도는 코드를 가리키게 하기 위해서다. 프롬프트 모듈 안의 프롬프트 아닌
고침도 `prompt_version` 을 움직이므로, 프롬프트 고침이 아니면 그 모듈을 건드리지 않는다.

`tests/eval/local/<tenant>/runs/<qid>/`:

- **원문 겹**(만료 대상): `before-1..3.json` · `after-1..3.json` — 요청 본문 · `GET /version` 응답 · 응답 전체.
- **환원본 겹**(남는다): `record.json` — qid · 날짜 · 고침 종류(위 표) ·
  PR 또는 적재 명령 · 지목 값 · 회차별 [세 버전 값 · `build_commit` · 체크아웃 `HEAD` · 작업 트리 깨끗함 · 부류 ·
  `evidence_snippets` 개수 ·
  `unverified_citations` · `llm_failed` · `usage.provider` · `usage.served_model` · 요구 성립 여부] · 옵션 해시 ·
  라벨 revision · canary 실행 id(있으면). **원문도, 원문에서 나온 해시도 없다**(I-008) — 옵션 해시는 요청
  본문에서 `query` 를 뺀 나머지의 해시다. 답 본문의 해시도 두지 않는다.
- **관통 조건**(기계 판정):
  ① before 3회 **전부** 요구 불성립이고, 2회 이상이 U2 에서 고른 그 부류(4차 I-002 — 부류만 보고 요구를
  안 보면, 이미 요구를 채우는 답이 「근거 틀림」으로 골라져 아무것도 나아지지 않은 채 관통한다).
  ② after 3회 중 2회 이상 요구 성립.
  ③ 지목 값만 전후가 다르고, 나머지 값은 **before 3회 · after 3회 전부 같다.** 값은 넷이다 —
  `prompt_version` · `search_fingerprint` · `corpus_version` · `build_commit`(3차 I-006). 그리고 6회 전부
  체크아웃 `HEAD` 가 그 회차의 `build_commit` 과 같고 작업 트리가 깨끗하다(4차 I-007) — 그래야
  `--reload` 가 집어 든 커밋 안 된 고침이 없다는 것이 기록으로 남는다.
  ④ 모델을 부른 회차(스니펫 ≥1)는 전부 `usage.served_model` 이 있고 같다. 스니펫 0건 회차는 모델을 부르지
  않으므로 뺀다. `served_model` 이 빈 회차는 그 회차를 다시 받는다(4차 I-006 — 브리지는 밝힌다, §2.1).
  같은 회차가 세 번 연속 비면 관통을 멈추고 `llm_served_missing` 의 이유를 적는다. `llm_failed=true` 회차도
  다시 받는다(3차 I-005).
  ⑤ 옵션 해시 · `R` 의 이름 · clearance 가 6회 전부 같다.
- **⑤ 의 한계**(I-012): principal 은 서버에 저장되지 않으므로 「같은 토큰」은 서버가 확인하지 않는다. 실행
  스크립트가 토큰을 환경 변수 하나에서만 읽고 그 이름을 적는 것으로 지킨다. 이것은 구성에 의한 보장이고
  검증이 아니다. 5판의 「공유 토큰을 런북 검사가 잡는다」는 아무것도 잡지 못하므로 지웠다.
- **동결과 그 확인**(I-001 · I-013): before 는 고침 **직전 한 시간 안**에 받는다. before-1 → after-3 동안 T 에
  적재 · 개정 · supersede 를 하지 않는다. **주기 재적재가 걸린 테넌트는 대상이 아니다** — 수동 적재 테넌트만
  쓴다. 확인은 ③ 자체다: 코퍼스 고침이 아니면 `corpus_version` 이 6회 전부 같아야 하고, 코퍼스 고침이면
  그 적재 하나만 하고 before 3회끼리 · after 3회끼리 같아야 한다.
- **검색 쪽 고침의 회귀 확인**: 고침 종류가 검색 설정 · 코드면 before-1 직전과 after-3 직후에
  `nexus canary run` 을 돌리고 실행 id 를 `record.json` 에 남긴다(`task up` 이 이미 한 번 돌린다). 기대 판정은
  `same` 또는 `explained_change` 다. `unexplained_change` 면 관통 판정과 별개로 소유자에게 올린다.
  **canary 는 T 를 보지 않는다**(4차 I-012) — `ko_eval_packa` 의 고정 질문 45개를 본다. 그래서 이것은 「T 에서
  무엇이 바뀌었나」가 아니라 「같은 검색 고침이 고정 평가 코퍼스의 결과를 움직였나」의 기록이고, 관통 조건이
  아니다. canary 도 하니스처럼 `hybrid_search` 를 직접 부르고 `retrieve_for_answer` 의 경로 · 엔티티 단계를
  타지 않는다. 하니스 대신 이것을 쓰는 이유는 하나다 — 결과가 바뀌었을 때 그것을 설명하는 버전 값이 있는지를
  판정하고, 사람이 수락한 기준과 비교한다. 고친 질문에 대해서는 아무것도 말하지 않는다.
- **지출**(I-016): `R` 은 키리스 브리지 principal 이라 지출이 0 이다. `record.json` 의 `usage.provider` 가 그것을
  보인다. 다른 백엔드로 돌리려면 소유자의 사전 승인이 필요하다.
- `docs/src/content/docs/engineering-log.md` 한 줄(공개): qid · 고침 종류 · 지목 값 · 전후 3회 결과. 원문 없음.

### 3.5 U4 — 운영 관측: 버전별 집계 (두 번째 관통 뒤)

5판은 첫 관통 뒤였다. 집계가 볼 「버전이 둘 이상인 운영 트래픽」이 생기는 것은 고침이 두 번은 들어간 뒤라
두 번째 관통 뒤로 미뤘다(I-011).

- `v_search_health_by_version` — `tenant, clearance, path, prompt_version, search_fingerprint, corpus_version,
  llm_model_served`, 30일(I-017: `corpus_version` 이 등급의 함수라 `clearance` 를 묶음 키에 넣는다).
  열: `n` · `no_answer_n` · `llm_failed_n` · `degraded_n` · `n_citations_measured` · `n_citations_sum` ·
  `unverified_citations_sum` · `first_ts` · `last_ts`. **비율 없음, 억제 없음.**
- 한계를 뷰 주석에 적는다: 생성의 기권은 `search_log` 에 없다. `build_commit` 도 `search_log` 에 없다.
- `nexus status` 에 `--by-version --tenant T` 를 더하고 `n<10` 에 `(표본 부족)` 을 표시한다. `v_search_health`
  는 그대로 둔다.

### 3.6 U5 — 릴리스 기록 (선택)

`release_events` · `release record` 는 첫 관통의 조건이 아니다. `record.json` 이 커밋과 네 값을 든다.
두 번째 관통 뒤에도 `GET /version` 과 canary 기록으로 모자란 것이 보일 때만 다시 연다.

## 4. Non-goals

- 트레이싱 플랫폼 · LLM 심판 · 자동 수정 · 자동 프롬프트 최적화 없음.
- principal 을 `search_log` 에, 출처 칸을 보존 행에 저장하지 않는다. 보존 키와 `query_sha256` 을 직접 공유하는
  키로 만들지 않는다. 환원본에 원문이나 원문의 해시를 두지 않는다.
- 보존을 켜는 CLI 를 만들지 않는다(§0.4-4).
- 사람 principal 의 보존 기본값 · A2A 보존 계약 · MCP 의 별도 principal 전달 · `v_search_health` 를 바꾸지 않는다.
- 원문 겹을 커밋하지 않는다. 라벨의 공개 승격은 §7-5 의 사람 검토 뒤에만.
- `degraded` · `llm_failed` 회차를 후보로 올리지 않는다. A/B 집계 두 행을 개선으로 읽지 않는다.
  **n=1 을 「재현」이라 부르지 않는다.**
- 단정형 실패(§0.4-6)를 첫 관통에 쓰지 않는다. 그 판정 경로는 이 SPEC 밖이다.
- ADR-0002 gate ⓐ(이해도 계측)를 이 SPEC 이 구현한다고 주장하지 않는다.

## 5. Test plan

| 유닛 | 테스트 | 깨뜨리기 |
|---|---|---|
| U0-a | `rewritten` 1 + 만료 1 + 정상 1 → export 정상 1, 출력에 `kind` · `expires_at` | 필터 빼면 3 |
| U0-b | 91일 포인터 → `run_once` 뒤 NULL | 연결을 빼면 그대로 |
| U1 | `P` 로 고유 질문 → export `kind=user` · `seen_count=1`; 같은 질문을 `R` 로 → `seen_count=1` 그대로, `out_of_scope` 카운터 0, 두 응답의 `chunk_rid` 순서 같음, 두 `search_log` 행의 `llm_model_served` 같음 | `T-replay` 에 보존 행을 넣으면 `R` 의 요청이 세어진다; `R` 의 백엔드를 다르게 두면 응답 모델 검사가 실패 |
| U2 | fixture 응답 3개씩으로 세 부류가 각각 판정됨; 요구 성립은 `must_contain` 전부일 때만; 스니펫 ≥1 · `unverified_citations > 0` · 요구 불성립인 회차는 「근거 틀림」 하나만 받음; 후보 id 가 `retention_key` 와 무관 | 3회 중 1회라도 요구 성립이면 후보 아님; 부류가 1·1·1 로 갈리면 「섞임」; `degraded` 또는 `llm_failed` 회차가 있으면 후보 없음; 남은 기간 6일인 후보는 거부; 코퍼스 고침에서 새 문서의 적재 시각이 `requirement_signed_at` 앞이면 저술 검사가 거부, 프롬프트 고침 라벨은 같은 시각 관계여도 통과; U0-c 뒤 서명 없는 라벨은 0 이 아닌 코드 |
| U3 | fixture 12파일(before×3 · after×3 · version×6 · record)에서 ①~⑤ 참 | before 중 1회라도 성립이면 ① 거짓; 한 회차의 `HEAD` 가 `build_commit` 과 다르거나 작업 트리가 더러우면 ③ 거짓; 지목 외 값(`build_commit` 포함)이 한 회차만 달라도 ③ 거짓; 스니펫 있는 after 하나의 `served_model` 이 다르거나 비면 ④ 거짓, 스니펫 0건 before 의 빈 `usage` 는 영향 없음; `top_k` 다른 after 하나 → ⑤ 거짓; 원문 겹을 지운 뒤 `record.json` 만으로 ①~⑤ 를 다시 판정할 수 있음; `record.json` 에 `query` 문자열이나 그 sha256 이 없음 |
| U3 만료 | 시계를 옮겨 `expires_at` 을 지나게 하면 `improvement_loop.py` 의 어느 명령이든 시작할 때 원문 겹과 라벨 파일을 지우고, after-3 전이었으면 `abandoned: expired` 를 남김 | `expire` 를 빼면 파일이 남는다 |
| U4 | path · clearance · 빈 버전 · NULL 측정값이 섞인 fixture 에서 그룹별 개수와 `n_citations_measured` 정확, clearance 가 다른 행은 다른 그룹 | 비율 열 없음(스키마); `n=9` 도 전부 값 |
| 전체 | disposable 테스트 테넌트에서 §3.4 디렉터리를 끝까지 만들고 다섯 조건을 기계 판정 | — |

## 6. Risks

- **분모 0**: 14일 판정 ① 이면 U2 이하를 시작하지 않는다. 지금 khala 는 이 PC 의 로컬 스택에만 있다 — 유입이
  0 일 가능성이 가장 크고, 그 판정 자체가 이 SPEC 의 첫 결과다.
- **고칠 수 없는 실패**: 2026-11-29 한 바퀴는 고침이 듣지 않았다. 관통 조건 ② 가 거짓이면 기록은 남고
  「고쳐지지 않았다」가 결과다. 그것을 관통이라 부르지 않는다.
- **사람 문장**: `retain_days` 30 · U0-a · 사이드카 만료 ≤ 보존 만료 · `query-text status` 월 1회.
- **같은 조건 실패**: ③·⑤ 가 거짓이면 기록은 남되 「한 고침」이 아니다.
- **고침 구간의 적재 정지**: 수동 적재 테넌트만 대상이다.
- **`--reload` 와 `build_commit`**: 라이브는 커밋 안 된 파일도 다시 읽는다. ③ 이 회차마다 체크아웃 `HEAD` 와
  작업 트리를 확인하므로 섞이면 ③ 이 거짓이 된다. 고침 구간에는 main 체크아웃에 다른 머지를 받지 않는다.
- **Pack B 재서명 비용**: 코퍼스 고침마다 `extend`/`align`.

## 7. Open decisions (owner)

1. 테넌트 T · `P` 와 `R` 의 이름 · 고정 clearance(권고 INTERNAL) · 에이전트별 토큰 발급 방식.
2. `retain_days`(권고 30) · 고지 문구와 자리.
3. U0-a·b 를 승인 전 별도 PR 로(권고: 먼저).
4. 보호 디렉터리 `tests/eval/local/<tenant>/` 와 환원본 `record.json` 의 보존 기간(권고: 무기한 — 원문과
   원문의 해시가 없으므로).
5. 공개 라벨 승격 기준 — 기본 올리지 않음.
6. U5 를 다시 열 조건 — 권고: 두 번째 관통 뒤 모자란 것이 보일 때. 「재현됐다」의 선언도 그때.
