# Onyx 키워드 질의에서 한국어 분석기 비교 — nori 가 english 보다 높고, cjk 는 차이가 유의하지 않았다 (2026-12-10)

## 한계

- 키워드 경로만 측정했다. 벡터 검색, 하이브리드 융합, Onyx 의 청커와 적재 경로는 포함하지 않았다. Onyx 를 실행하지 않았으므로 Onyx 최종 검색 품질에 대한 주장이 아니었다.
- 코퍼스 하나(쿠버네티스 한국어 번역 문서)와 질의 40개만 썼다. 주장 범위는 한국어 기술 문서의 키워드 경로로 한정했다.
- 실제 Onyx 빌드에서의 기준선은 계획 단계 3 에서 `english`, `cjk`, `nori` 를 사전 등록해 따로 측정하기로 했다.

## 질문

- Onyx 의 키워드 질의 구조에서 텍스트 분석기 설정만 바꾸면 한국어 키워드 검색이 얼마나 달라지는지 측정했다.
- Onyx(`7a1c248`)의 `OPENSEARCH_TEXT_ANALYZER` 기본값은 `english` 였다. 이 설정은 분석기 이름을 검증 없이 그대로 받았다(`backend/onyx/configs/app_configs.py:552`, `schema.py:466,483`).
- `cjk` 는 OpenSearch 내장 분석기라 현재 설정만으로 쓸 수 있었다.
- `nori` 는 `analysis-nori` 플러그인이 필요했고, Onyx 기본 compose 에는 이 플러그인이 없었다.
- 이 기록은 공개 증거 계획(`records/plans/2026-12-11-public-evidence-plan.md`)의 단계 0 이었다.

## 환경과 방법

- OpenSearch 3.10.1 에 `analysis-nori` 플러그인을 넣은 이미지(`nexus/tests/eval/onyx-ko-analyzer/Dockerfile`)를 단일 노드로 띄웠다.
- Onyx 자체는 실행하지 않았다. 매핑과 질의를 Onyx `7a1c248` 에 맞췄다.
  - 매핑: `title`, `content` 가 시험 대상 분석기를 쓰는 `text` 필드였다.
  - 질의: `DocumentQuery._get_title_content_combined_keyword_search_query` 와 같은 구성을 썼다(`title` `match` 0.1, `title` `match_phrase` `slop` 1 0.2, `content` `match` 1.0, `content` `match_phrase` `slop` 1 1.5, `minimum_should_match` 1).
- 청크는 Onyx 청커가 아니라 문단을 1500자 이하로 묶어 만들었다. 모든 분석기가 같은 청크를 썼다.
- 순위는 문서 단위였다. 상위 50 청크 결과를 순위 순서대로 문서로 합쳤다.
- 데이터는 ko-k8s 팩(`ko-k8s-2026-08-01`, 라벨 revision 2, CC-BY-4.0)을 썼다. 답이 있는 질의 40개, 문서 265개, 청크 1,295개였다. 정답 문서가 코퍼스에서 빠진 경우는 0건이었다.
- 지표는 MRR@5, R@5, hit@1 을 썼다. `english` 대비 질의별 RR@5 승패로 부호 검정(양측)을 했다.
- 비교한 분석기는 5개였다.
  - `english`: Onyx 기본값
  - `standard`
  - `cjk`
  - `nori`: 플러그인 기본 설정
  - `nori_mixed`: `nori_tokenizer`(`decompound_mode` `mixed`) + `nori_part_of_speech`, `nori_readingform`, `lowercase`

## 결과

표 1 (전체):

| 분석기 | MRR@5 | R@5 | hit@1 | `english` 대비 승/패/무 | 부호 검정 p |
| --- | ---: | ---: | ---: | --- | ---: |
| `english` | 0.518 | 0.671 | 0.350 | — | — |
| `standard` | 0.518 | 0.671 | 0.350 | 0/0/40 | 1.0 |
| `cjk` | 0.677 | 0.798 | 0.550 | 16/8/16 | 0.1516 |
| `nori` | 0.719 | 0.887 | 0.600 | 19/4/17 | 0.0026 |
| `nori_mixed` | 0.690 | 0.875 | 0.550 | 19/5/16 | 0.0066 |

- 결과가 0건인 질의는 모든 분석기에서 0개였다.

표 2 (층위별 MRR@5):

| 분석기 | `compound` | `loanword` | `mixed` | `particle` | `spacing` |
| --- | ---: | ---: | ---: | ---: | ---: |
| `english` | 0.729 | 0.354 | 0.729 | 0.542 | 0.237 |
| `standard` | 0.729 | 0.354 | 0.729 | 0.542 | 0.237 |
| `cjk` | 0.854 | 0.463 | 0.650 | 0.483 | 0.938 |
| `nori` | 0.854 | 0.442 | 0.838 | 0.608 | 0.854 |
| `nori_mixed` | 0.792 | 0.429 | 0.775 | 0.608 | 0.844 |

- 재실행: 2026-12-11 에 저장소에 넣은 스크립트로 같은 컨테이너에서 다시 돌렸다. 요약과 질의별 결과가 `result-2026-12-10.json` 과 완전히 같았다.

## 해석

- `english` 와 `standard` 는 40개 질의 모두에서 같았다. `english` 의 어간 처리와 불용어는 한국어 토큰에 영향을 주지 않았다.
- `nori` 가 전체에서 가장 높았다. `english` 대비 차이가 유의했다(19승 4패, p = 0.0026).
- `cjk` 는 플러그인 없이 설정만으로 쓸 수 있었고 MRR@5 0.677 이었다. 그러나 `english` 대비 차이는 유의하지 않았다(16승 8패, p = 0.15). `particle`(0.483 대 0.542)과 `mixed`(0.650 대 0.729) 층위에서는 `english` 보다 낮았다.
- `nori_mixed` 는 기본 `nori` 보다 낫지 않았다.
- 가장 크게 오른 층위는 `spacing` 이었다(`english` 0.237 → `nori` 0.854, `cjk` 0.938).
- `loanword` 층위는 어느 분석기도 고치지 못했다(0.354–0.463).

## 재현

- 재현 등급은 R1(처음부터 재실행 가능)이었다.
- `nexus/tests/eval/onyx-ko-analyzer/Dockerfile` 로 이미지를 빌드하고, 보안 플러그인을 끈 단일 노드로 띄웠다.
- 실행 명령은 다음과 같았다(`PyYAML` 필요).
  `python nexus/tests/eval/onyx-ko-analyzer/measure.py http://127.0.0.1:19200 nexus/tests/eval/ko/labels.yaml nexus/tests/eval/ko/corpus/docs out.json`
- 기준 결과 파일은 `nexus/tests/eval/onyx-ko-analyzer/result-2026-12-10.json` 이었다.
- 고정 버전은 Onyx `7a1c248259b29059751c4be0b6bd869d51809a34`, OpenSearch 3.10.1, `analysis-nori`(같은 버전 플러그인)였다. 모델은 쓰지 않았다.
