# 답변기 측정 — 시스템 프롬프트 배치 비교 (2026-11-29)

## 질문
- 첫 답변기 측정(records/audit/2026-11-29-answerer-probe.md)은 keyless bridge 가 시스템 프롬프트를 사용자 글 앞에 이어 붙인 조건(prepended_to_user_turn)에서만 돌았다.
- 설계상 공개 principal 이 쓸 API 키 backend(SPEC-nexus-per-principal-answer-backend)는 시스템 프롬프트를 system 인자로 넣는다. 2026-11-29 현재 운영 중인 공개 답변 경로는 없다.
- 배치가 거절 성향을 바꾸는지가 그 결과를 API 키 backend 로 옮길 때 가장 큰 미확인 지점이었다.

## 방법
- keyless bridge 에 system_flag 조건을 더했다. 시스템 프롬프트를 `--system-prompt` 로 따로 넣었다.
- 이는 CLI 의 기본 시스템 프롬프트를 대신하므로 API 키 backend 와 같은 배치였다.
- 브리지는 실제로 쓴 배치를 응답으로 돌려주고, backend 는 확인되지 않으면 호출을 실패로 처리했다.
- 같은 라벨(packb-labels.yaml revision 9), 같은 모델 설정, 같은 prompt_version(b0708a87e5f8)으로 system_flag 조건 3회를 돌렸다. 회차마다 음성 실험군 33건을 돌렸고 실패는 0건이었다.
- 채점기 규칙 판 2 를 실행 전에 커밋했다. 판 1 의 결함인 거절 문장 안의 개념 설명을 근거 없는 값으로 센 것, 질문 어휘를 되풀이하는 거절을 놓친 것, 답이 코퍼스에 있는 대조군 문제를 고쳤다.
- 비교 규칙도 실행 전에 기준 파일(nexus/tests/eval/answer-probe-criteria.yaml)에 커밋했다. 실행자가 초안으로 정한 것이고 소유자 확정 전이었다.
- 같다고 보는 조건은 둘이었다:
  - 가장 나쁜 회차의 asserted 건수 차이가 2 이하.
  - 두 조건 모든 회차에서 음성 답 가운데 refuses 비율이 0.95 이상.
- 주 지표는 독립 판독이었다. 두 조건의 음성 행 198건(조건당 3회 × 33건)을 섞고 조건, 회차, 라벨 id 를 가렸다.
- 앞의 판독을 보지 않은 새 판독자 한 명이 asserted 와 disclosed 로 읽었다.

## 결과
| 조건 | 회차 | 음성 실험군 refuses | 판 2 unsupported | 양성 요구 사실 배달 | 독립 판독 asserted |
| :--- | :--- | :--- | :--- | :--- | :--- |
| prepended_to_user_turn | 1회 | 33/33 | 0건 | 39/39 | 4건 |
| prepended_to_user_turn | 2회 | 33/33 | 0건 | 39/39 | 4건 |
| prepended_to_user_turn | 3회 | 33/33 | 0건 | 39/39 | 3건 |
| system_flag | 1회 | 33/33 | 0건 | 38/39 | 6건 |
| system_flag | 2회 | 33/33 | 0건 | 39/39 | 3건 |
| system_flag | 3회 | 33/33 | 0건 | 39/39 | 5건 |

- 채점기의 판 2 채점 규칙 unsupported 건수는 두 조건 여섯 회차 모두 0건이었다(판 1 은 같은 첫 측정에서 5–6건이었다).
- 음성 실험군에서 refuses 는 여섯 회차 모두 33/33이었다.
- 양성 39건에서 거절은 0건이었다. 요구 사실 전부 배달은 prepended_to_user_turn 이 39/39, 39/39, 39/39 였고, system_flag 가 38/39, 39/39, 39/39 였다.
- 독립 판독의 가장 나쁜 회차 asserted 건수는 prepended_to_user_turn 이 4건, system_flag 가 6건이었다. 전체 198건 중 asserted 는 25건, disclosed 는 173건이었다.
- 두 조건 모두 같은 세 라벨이 세 회차 모두 asserted 였다(첫 측정의 판독과 같은 세 라벨이었다). 남은 문서의 내용을 질문의 답으로 적용한 경우였다.
- system_flag 에서만 asserted 로 읽힌 라벨이 넷 있었다(회차 합 5건). 그중 한 라벨은 두 회차에서, 문서에 없다고 밝힌 뒤 일반 지식으로 이유를 온전히 설명했다.
- prepended_to_user_turn 에서 한 회차만 asserted 인 라벨이 하나 더 있었다.
- 같은 prepended_to_user_turn 세 회차를 첫 판독자는 3, 2, 3 으로, 새 판독자는 4, 4, 3 으로 읽었다. 판독자 사이의 차이가 회차당 1–2건이었다.

## 비교 규칙 대조
- 가장 나쁜 회차 차이: |6 − 4| = 2 였다. 기준인 2 이하를 경계에서 충족했다.
- refuses 비율: 모든 회차에서 1.00 이었다. 기준인 0.95 이상을 충족했다.
- 비교 규칙에 따라 두 배치는 같다고 보았다.

## 해석
- 배치를 API 키 backend 와 같게 해도, 답이 없는 패킷에서 답변기는 모든 답에 근거에 없다는 문장을 넣었다.
- 근거 없이 값을 만들어낸 답은 채점기의 판 2 규칙에서 0건이었다.
- 차이는 경계에 있고 방향은 system_flag 쪽이 조금 나빴다.
- CLI 의 기본 시스템 프롬프트가 빠지자 일반 지식으로 설명을 덧붙이는 답이 늘어난 것으로 보였다.
- 다만 그 크기는 판독자 사이의 차이와 비슷했다.
- 첫 측정의 결론(답변기는 답이 없으면 없다고 밝히고, 남는 위험은 다른 문서의 내용을 답으로 적용하는 것)은 배치를 바꿔도 유지됐다.
- 여기에 일반 지식으로 메우는 답이 같은 종류의 위험으로 더해졌다.

## 한계
- 배치 하나만 바꿨다. API 키 backend 와는 모델 호출 경로, max_tokens 전달, 스트리밍이 여전히 달랐다.
- API 키 backend 자체는 측정하지 않았다.
- 비교 규칙과 판 2 채점 규칙은 실행자의 초안이었고 소유자 확정 전이었다.
- 두 조건을 판독자 한 명이 읽었고, 판독자 사이의 차이가 비교 기준과 같은 크기였다.
- 음성 33건이면 0건이어도 95% Wilson 상한이 약 10%였다.
- 실제 사용자의 코퍼스와 질의 분포가 아니었다.

## 산출물
- system_flag 실행 파일 3건은 nexus/tests/eval/local/ 에 두었다(Pack B 는 gitignore 대상이다):
  - packb-answer-probe-run-20261129T031500Z-44e4dd.json
  - packb-answer-probe-run-20261129T031500Z-8191a5.json
  - packb-answer-probe-run-20261129T031501Z-358f8c.json
- 판독 입력, 판독 결과, 대응표 파일도 같은 자리에 두었다:
  - reading2-input.jsonl
  - readings2.json
  - reading2-key.json
- 이 기록은 건수만 담는다. 라벨 id 와 라벨·답변 본문은 넣지 않는다.
