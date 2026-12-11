# Onyx 단계 1 초기 점검 — EE 제거 빌드는 돌았고, 숨김 플래그만으로는 BM25 불변성이 깨졌다 (2026-12-11)

## 한계

- 단일 Windows PC에서 항목당 1회만 실행했다. 메모리 수치는 5초 간격 `docker stats` 표본이므로 표본 사이의 짧은 피크는 포착하지 못했다.
- 실제 채팅 모델은 쓰지 않았다. 증거 동등성 검증에는 고정 응답을 반환하는 로컬 대체 모델을 썼으므로, Onyx 검색 내부의 질의 재작성과 섹션 선택에 의미 없는 입력이 들어갔다. 해당 실행에서 검색된 문서는 부산물이며 동등성 비교만 의미가 있다.
- 증거 동등성 검증은 기본 코드 모드의 단일 턴 비스트리밍 채팅만 다뤘다. `CODE_MODE_ENABLED=false`, 멀티턴 이력 재생(R12), 스트리밍은 실행하지 않았다.
- 읽기 경로 지도는 정적 조사와 표본 확인 결과이며, 다른 경로가 없다는 증명은 아니다. `backend/ee`, `web/src/app/ee`, `.agents`는 열지 않았다.
- BM25 불변성은 실행 중인 Onyx 내부가 아니라 단계 0 측정 스크립트로 구축한 OpenSearch 인덱스(동일한 청킹과 Onyx 형식 키워드 질의, `nori`)에서 검증했다.
- 웹 이미지는 `web/src/app/ee` 없이 빌드되는지 확인하는 용도로만 빌드했으며, Onyx UI는 사용하지 않았다.

## 질문

- 공개 증거 계획(`records/plans/2026-12-11-public-evidence-plan.md`)의 단계 1(초기 점검)로서, ADR-0014(`records/adr/ADR-0014-structure-for-building-on-onyx.md`)의 측정 1(EE 제거 빌드), 측정 2(증거 동등성), 측정 3(읽기 경로 지도)을 수행했다.
- 함께 스택당 메모리, LLM 연결, KURE-v1 적재, BM25 통계 불변성, `web/src/app/ee` 없는 웹 빌드 가능 여부를 확인했다.

## 환경과 방법

- Onyx는 커밋 `7a1c248259b29059751c4be0b6bd869d51809a34`로 고정했다. 이 기록의 파일은 `nexus/tests/eval/onyx-stage1/`에 있다.
- 단일 Windows PC에서 실행했다. Docker VM 메모리는 호스트의 31.8 GB가 아니라 15.5 GiB였고, 실행 중 무관한 다른 컨테이너들이 약 1.3-1.5 GiB를 사용했다.
- EE 제거 빌드: `nexus/tests/eval/onyx-stage1/build_stripped.sh`가 `backend`와 `web`만 단일 `git archive`로 추출하면서 아카이브 단계에서 `backend/ee`와 `web/src/app/ee`를 제외해 해당 파일과 `.agents`가 기록되지 않도록 했다. 업스트림 MIT 미러와 같이 빈 `backend/ee/__init__.py`를 만들고, 백엔드는 `--target runtime`(Dockerfile의 마지막 단계는 dev 변형)으로 빌드했다. 스택은 OpenSearch 3.10.1, `analysis-nori`, `OPENSEARCH_TEXT_ANALYZER`를 `nori`로 설정한 `override.yml`로 구동했다.
- 증거 동등성: `nexus/tests/eval/ko/labels.yaml`의 각 계층에서 답변 가능한 처음 두 질의씩 10개를 사용했다. 채팅 모델로 `fake_llm.py`를 포트 노출 없이 Onyx compose 네트워크의 컨테이너로 실행해 Onyx가 보내는 모든 요청 본문(정확한 모델 입력)을 기록하고 고정 출력을 반환하게 했다. `parity.py`가 각 질의를 비스트리밍 `POST /chat/send-chat-message` 1회로 전송하고 응답과 기록된 모델 입력을 비교했다.
- BM25 통계 불변성: `invariance.py`(시드 `20261211`)로 실행 전 판정 기준을 고정했다. 모든 질의에서 가시 문서 상위 5개 목록이 동일하고 상위 5개 점수의 상대 차이가 `1e-6` 미만일 때만 불변성이 성립하는 것으로 정했다. 시나리오 S(대체)는 문서 20%의 이전 동일 사본을 숨김으로 추가했고, 시나리오 Q(격리)는 어떤 질의의 정답도 아닌 문서 10%를 숨김 처리했다. A는 가시 문서만 담은 인덱스, B는 가시 문서와 숨김 문서를 함께 넣고 `hidden=false`로 필터링한 인덱스였으며, 답변 가능한 질의 40개로 비교했다.

## 결과

### 1. EE 제거 빌드 (ADR-0014 측정 1)

- 빌드 과정에서 두 가지 실패를 수정했다. Windows에서 `tar`가 `.agents` 아래 심볼릭 링크를 만들지 못해 `backend`와 `web`만 아카이브하도록 바꿨다. 전역 `core.autocrlf=true`로 인해 `supervisord_entrypoint.sh`가 CRLF로 변환되어 background 컨테이너가 127로 종료되었고, `-c core.autocrlf=false -c core.eol=lf`와 스크립트 내 CRLF 검사로 해결했다.
- 이미지 크기는 백엔드 3.11 GB, 모델 서버 12.5 GB였다. 실행 중인 이미지에서 `is_ee_available()`는 `False`를 반환했다.
- 관찰했으나 조사하지 않은 사항: 스택의 nginx 컨테이너가 `/tmp/run-nginx.sh: not found`로 127 종료되었고, API는 18080 포트에 직접 연결해 사용했다.

### 2. 스택당 메모리

- 유휴 스택(api, background, 모델 서버 2개, PostgreSQL, Redis, OpenSearch)은 약 8.6 GiB였다(background 3.61, OpenSearch 2.68, inference 모델 서버 1.30, api 0.62, indexing 모델 서버 0.26, PostgreSQL 0.12 GiB).
- 기본 임베딩 모델 `ibm-granite/granite-embedding-97m-multilingual-r2`(384차원)로 ko-k8s 팩(문서 265건, 청크 1,535개)을 `POST /onyx-api/ingestion`으로 적재한 결과 265/265건이 366초 만에 성공했다(문서당 중앙값 1.06초, 최대 6.75초). 피크 메모리는 9.70 GiB였다.
- KURE-v1으로 재임베딩할 때 피크 메모리는 11.83 GiB였다(indexing 모델 서버 3.01, background 4.12, OpenSearch 2.84 GiB).
- 이전 적재 시도에서는 다른 프로젝트 컨테이너들이 동시에 기동되면서 문서 2건 이후 멈췄고, VM의 OOM 킬러가 OpenSearch 프로세스를 종료했다. 이후 스택이 올라간 상태에서 웹 이미지 빌드(`next build`)를 실행하자 VM의 4 GiB 스왑이 가득 찼고, docker CLI가 약 17분간 응답하지 않았으며 취소된 빌드는 VM 내부에서 17분 34초간 계속 돌다 멈췄다.

### 3. LLM 연결

- `/search/raw`는 모델을 호출하지 않지만 기본 채팅 모델이 설정되지 않으면 실패했다(`server/features/search/api.py`가 `get_default_llm()`을 호출하고 `llm/factory.py:463`이 `"No default LLM model found"`를 발생시켰다).
- 장비에 있던 유일한 로컬 모델 서버 선택지는 외부 서비스로 텍스트를 전송했으므로 사용하지 않았다.
- 의도적으로 연결할 수 없는 기본 URL(`http://127.0.0.1:9/v1`)을 가진 임시 공급자를 기본값으로 등록하자 `/search/raw`가 200을 반환했다. 첫 질의는 23.1초(콜드), 이후 질의는 0.4-0.5초였다. API 로그에 모델 호출 시도는 없었다. 유료 서비스는 사용하지 않았다.
- 적재 시 `concepts/workloads/...` 형태로 보낸 `document_id`가 결과에서는 퍼센트 인코딩(`concepts%2Fworkloads%2F...`)되어 돌아왔다. 라벨 매칭 전에 디코딩이 필요했다.

### 4. KURE-v1 적재

- KURE-v1은 Onyx의 모델 레지스트리에 없으며 `model_server/embedding_model_loader.py:182-191`의 `_load_legacy_model`을 통해 `trust_remote_code=False`로 적재되었다.
- `POST /search-settings/set-new-search-settings`에 `nlpai-lab/KURE-v1`, 1024차원, `scalar_7_bit` 양자화(기본 모델과 동일), `reindex`를 보내자 커스텀 모델(id 3)로 등록되었다. 모델은 indexing 모델 서버의 CPU에 내려받아 적재되었고 청크 8개당 약 12-14초가 걸렸다. 1,535개 청크 전체가 약 47분 만에 실패 0건으로 재임베딩되어 KURE-v1이 현재 모델이 되었고, 이전 인덱스는 유지되었다.

### 5. 읽기 경로 지도 (ADR-0014 측정 3)

- `file:line`을 포함한 28개 경로(R1-R28)를 `nexus/tests/eval/onyx-stage1/read-paths.md`에 정리했다.
- 팩토리가 두 개였다. `get_default_document_index` 외에 `build_opensearch_document_index`(`factory.py:18`)가 백그라운드 작업 4곳(`run_tabular_rechunk.py:356`, `cc_pair_ids_backfill/tasks.py:128`, `port_copy.py:250/265/296`, `chat_artifact_index.py:97`)에서 직접 호출되었다. `get_default_document_index` 래퍼만으로는 이 경로들을 덮지 못했다.
- 저장된 사본을 재사용하는 경로(채팅 이력 재생 R12, 일시 중지된 실행 재개 R13, 프롬프트에 넣은 파일 R18, 파일 읽기 도구 R19)는 인덱스를 거치지 않으므로 인덱스 래퍼로 덮을 수 없었다. `POST /admin/search`(R1)는 숨김 문서를 포함했다(`include_hidden=True`).

### 6. 증거 동등성 (ADR-0014 측정 2)

- 두 가지 선행 조건을 확인했다. 적재 API만으로 넣은 문서는 커넥터 0에 속하며 `SearchTool.is_available()`은 커넥터 0을 무시하므로(`db/connector.py:33-38`), 다른 커넥터가 하나 생기기 전까지 문서 검색 도구가 제공되지 않았다. 빈 커넥터 행 하나를 생성했다. 또한 기본 코드 모드(`CODE_MODE_ENABLED=true`)에서는 `internal_search`가 독립 도구가 아니며, 모델은 `execute_code`를 받아 프로그램 안에서 `await tools.internal_search(queries=[...])`를 호출하고 프로그램이 출력한 결과를 보았다.
- 10/10 질의가 200을 반환했고 결과는 `result-evidence-parity.json`에 기록했다. 응답의 `tool_calls[].tool_result`는 10/10 모두 모델에 전달된 도구 메시지와 바이트 단위로 동일했다(878-4,543자). `tool_calls[].search_docs`는 모델이 본 문서를 나열했다. `top_documents`는 모델의 증거가 아니었다(이번 실행에서 모델이 본 문서는 1건인데 `top_documents`는 질의당 36-39건이었다).
- 채팅 1건당 모델 호출은 8회였다(채팅 제목 생성, 답변 턴, 도구 결과 이후 턴, 검색 내부의 의미 질의 재작성, 키워드 질의 재작성, 시간 필터, 섹션 선택). 섹션 선택 호출은 후보 섹션 20-23개(약 80,000자)를 모델에 보냈으며, 응답에는 이 입력이 포함되지 않았다. 도구 메시지 이후 마지막 모델 요청에는 문서 내용 없이 고정된 인용 안내 사용자 메시지 1건이 추가되었다.

### 7. BM25 통계 불변성

- 결과는 실패였다(`result-bm25-invariance.json`).
- 시나리오 S: 40개 질의 중 6개에서 상위 5개 목록이 바뀌었고 상위 1개 변경은 0건이었다. 점수 차이는 중앙값 2.5%, 최대 5.2%였고 MRR@5는 0.719에서 0.725로 변했다.
- 시나리오 Q: 40개 질의 중 4개에서 상위 5개 목록이 바뀌었다. 점수 차이는 중앙값 1.5%, 최대 2.8%였고 MRR@5는 변하지 않았다.

### 8. `web/src/app/ee` 없는 웹 빌드

- `web/src/app/ee`를 제외하고 웹 이미지를 빌드하자 `next build`에서 오류 2건(`Module not found: Can't resolve '@/app/ee/admin/standard-answer/hooks'`)으로 실패했다. 비-EE 페이지 두 곳(`src/app/admin/bots/[bot-id]/channels/new/page.tsx:14`, `src/app/admin/bots/[bot-id]/channels/[id]/page.tsx:13`)에서 발생했다.
- 세 번째 비-EE 파일(`src/views/admin/WorkspaceAnalyticsPage/UsageReports.tsx:31`)도 EE 디렉터리에서 타입(`UsageReport`)을 가져왔으나 오류로 보고되지는 않았다. 이 커밋에서는 EE 디렉터리 없이 웹 UI가 빌드되지 않았다.

## 해석

- 측정 1은 통과했다. 단일 스크립트로 EE를 제거한 백엔드를 빌드해 `nori`와 함께 구동했고 `is_ee_available()`은 `False`였다.
- BM25 불변성이 실패했으므로 숨김 플래그만으로는 `SPEC-nexus-bm25-okapi-scoring` §3.2(호출자의 가시 집합에 대한 채점 통계)가 깨졌다. 철회된 문서는 숨기기만 해서는 안 되고 인덱스에서 삭제해야 했다. 이 결과는 제안 상태로 남아 있는 ADR-0014의 입력 자료였다.
- 인덱스 래퍼는 `get_default_document_index`를 거치는 경로만 덮었다. 두 번째 팩토리의 백그라운드 작업 4곳과 저장된 사본 경로(R12, R13, R18, R19)는 별도로 닫아야 했다.
- 증거 동등성: HTTP 기반 외부 검증기는 `tool_calls[].tool_result`(또는 `search_docs`)에서 답변 작성에 쓰인 정확한 증거를 읽을 수 있었으며 `top_documents`를 써서는 안 되었다. 이를 위해 프로세스 내부 훅은 필요하지 않았다(ADR-0014 결정 5). 섹션 선택 호출은 후보 문서 텍스트를 받는 분류 단계이므로, 그 이전에 철회 문서를 차단하는 것은 검증기가 아니라 래퍼의 역할이었다.
- 웹 UI에는 라이선스 상태가 미검증인 EE 디렉터리를 쓰거나 훅 1개와 타입 1개를 별도로 대체 구현하는 선택이 필요했다. 어느 쪽을 택할지는 ADR-0014의 결정 사항이며 여기서는 결정하지 않았다.
- 메모리: KURE-v1을 올린 단일 스택은 15.5 GiB VM에서 다른 작업 약 1.5 GiB와 함께 약 2 GiB 여유를 두고 돌아갔다. 계획에서 가정한 두 스택 동시 실행은 이 VM 크기에 들어가지 않았으므로 VM 크기나 실행 순서를 바꿔야 했다.

## 재현

- 재현 등급은 R2(Docker가 있는 장비에서 동일 절차로 재실행 가능, 빌드에 고정 커밋의 Onyx 클론 필요)였다.
- 빌드: `bash nexus/tests/eval/onyx-stage1/build_stripped.sh <onyx clone> 7a1c248259b29059751c4be0b6bd869d51809a34 <work dir>`로 빌드했고, Onyx의 `deployment/docker_compose/docker-compose.yml`과 `override.yml`, 저장소에 포함되지 않은 생성 비밀키 env 파일로 스택을 구동했다.
- 적재와 메모리 표본 수집: `python ingest_ko.py nexus/tests/eval/ko/corpus/docs <out.json>`, `sample_mem.sh`를 사용했다.
- 증거 동등성: `fake_llm.py`를 compose 네트워크의 컨테이너로 실행하고 기본 공급자의 기본 URL을 그쪽으로 지정한 뒤 `python parity.py nexus/tests/eval/ko/labels.yaml <requests.jsonl> <out.json>`을 실행했다.
- BM25 불변성: 단계 0 OpenSearch 이미지(`nexus/tests/eval/onyx-ko-analyzer/Dockerfile`)를 대상으로 `python invariance.py <OpenSearch URL> nexus/tests/eval/ko/labels.yaml nexus/tests/eval/ko/corpus/docs <out.json>`을 실행했다.
- 클라이언트는 저장소에 포함되지 않은 로컬 `.test-user.json`에서 테스트 관리자 자격 증명을 읽었다.
