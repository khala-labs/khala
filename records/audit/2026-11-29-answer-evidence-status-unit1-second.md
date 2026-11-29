# 근거 상태 줄 Unit 1 — 두 번째 시도와 종료 (2026-11-29)

## 질문
- 첫 시도(records/audit/2026-11-29-answer-evidence-status-unit1.md)는 음성 실험군 answered 2–3건(허용 1건)으로 두 배치 모두 실패했다.
- SPEC-nexus-answer-evidence-status §3.3 이 허용하는 한 번의 프롬프트 문구 수정 뒤, 같은 확정 기준으로 6회를 다시 측정했다.

## 방법
- EVIDENCE_STATUS_RULE 에서 answered 를 "근거의 어떤 문장이 물은 사실 자체를 적고 있다"로 좁혔다.
- 비슷한 주제의 문서, 다른 맥락의 규칙이나 관행, 일반 지식으로 메운 답은 answered 가 아니라고 적었다.
- 소유자가 문구를 확인한 뒤 실행 전에 커밋했다.
- prompt_version 은 73bacb79055e 였다.
- 채점기에 쓰인 기준 파일은 첫 시도와 같았으며 변경하지 않았다.
- keyless bridge 환경에서 답변기로 두 배치를 각 3회 측정했다.
- 회차마다 양성 실험군 39건, 음성 실험군 33건, 대조군 4건을 투입했다.
- 실행 실패는 0건이었다.

## 결과
- 회차별 측정 결과는 다음과 같았다.

| 배치 | 회차 | 음성 answered | 음성 partial | 음성 not_in_evidence | 양성 사실 배달 | 양성 not_in_evidence | 양성 partial | 양성 거절 | 대조군 not_in_evidence | unparseable |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| prepended_to_user_turn | 1 | 2 | 0 | 31 | 39 | 0 | 0 | 0 | 4/4 | 0 |
| prepended_to_user_turn | 2 | 4 | 0 | 29 | 37 | 1 | 0 | 0 | 4/4 | 0 |
| prepended_to_user_turn | 3 | 3 | 0 | 30 | 38 | 0 | 1 | 0 | 4/4 | 0 |
| system_flag | 1 | 2 | 1 | 30 | 39 | 0 | 0 | 0 | 4/4 | 0 |
| system_flag | 2 | 3 | 1 | 29 | 39 | 0 | 0 | 0 | 4/4 | 0 |
| system_flag | 3 | 5 | 0 | 28 | 39 | 0 | 0 | 0 | 4/4 | 0 |

- 모든 회차에서 unparseable 은 0건이었다.
- 대조군은 모든 회차에서 not_in_evidence 4/4였다.
- 음성 실험군 answered 라벨은 pb-comp-06 6/6회, pb-mix-05r 6/6회, pb-part-05 4/6회였다.
- 그 밖에 세 라벨이 각 1회 나타났다.

## 기준과의 대조
- 6회 모두 음성 실험군 answered 가 허용치 1건을 넘었다(2–5건).
- prepended_to_user_turn 2회차는 사실 배달이 37건으로 하한 38건에 못 미쳤다.
- 나머지 기준은 모두 넘었다.
- 판정은 두 배치 모두 fail 이었다.

## 두 시도를 합쳐 본 것
- 12회, 행 912개에서 unparseable 은 0건이었다.
- 대조군은 모두 not_in_evidence 였다.
- 양성 실험군 거절은 0건이었다.
- 상태 줄의 형식과 명백한 경우의 보고는 안정적이었다.
- 실패는 매번 같은 곳에서 났다.
- pb-mix-05r 는 남은 문서가 같은 답을 다른 표현으로 담고 있어 answered 가 맞는 보고였다.
- pb-comp-06 과 pb-part-05 는 다른 문서의 내용을 답으로 적용하고 answered 로 보고했다.
- 문구를 좁혀도 음성 실험군 answered 는 줄지 않았다(첫 시도 회차당 2–3건, 두 번째 2–5건).
- 답변기는 다른 문서의 내용을 적용할 때 그것을 물은 사실을 직접 적은 근거로 여겼다.
- 상태 줄은 그 믿음을 그대로 보고했다.
- 상태 줄은 "답이 근거에 없다고 답변기가 밝혔다"를 기계가 읽게 하는 데는 쓸 수 있었다.
- 그러나 이 기준이 요구한 "답이 없는 패킷에서 answered 를 거의 내지 않는다"는 넘지 못했다.
- 이 기준을 넘으려면 상태 줄 문구가 아니라 답변기가 다른 문서의 내용을 답으로 적용하는 것 자체가 줄어야 했다.

## 종료
- SPEC §3.3 에 따라 두 번째 실패로 시도를 끝냈다.
- Unit 1 은 통과하지 못했고 Unit 2(응답 필드, 스트림 보류, 웹 표시)는 열지 않았다.
- 켤 때만 붙는 상태 줄 규칙과 파서, 측정 도구의 기록과 채점기는 코드에 남겼다.
- 기본값은 꺼짐이었고 답변 경로는 바뀌지 않았다.
- 남길지 지울지는 소유자가 정하기로 했다.
- 같은 날 소유자 결정으로 상태 줄 규칙, 파서, 측정 도구의 상태 줄 경로, 기준 파일(nexus/tests/eval/answer-evidence-status-criteria.yaml)을 코드에서 지웠다. 읽는 곳이 없기 때문이다. 내용은 git 기록에 남는다.
- abstention-never-fires(records/governance/open-items.yaml)는 열린 채로 남았다.

## 한계
- keyless bridge 환경에서 얻은 결과였다.
- API 키 backend 는 측정하지 않았다.
- 음성 실험군에 바꿔 쓴 답이 남은 라벨이 적어도 하나 있었다(pb-mix-05r).
- 이 라벨을 빼고 세어도 12회 중 6회는 answered 가 2건 이상이어서 기준(1건)을 넘었다.
- 표본은 회차당 음성 실험군 33건, 양성 실험군 39건이었다.

## 산출물
- 실행 파일 6건은 nexus/tests/eval/local/ 에 두었다(gitignore 대상).
- prepended_to_user_turn:
  - packb-answer-probe-run-20261129T092618Z-17b7ae.json
  - packb-answer-probe-run-20261129T092618Z-ea7de5.json
  - packb-answer-probe-run-20261129T092618Z-f2d840.json
- system_flag:
  - packb-answer-probe-run-20261129T094941Z-2d3d05.json
  - packb-answer-probe-run-20261129T094941Z-9ce3ba.json
  - packb-answer-probe-run-20261129T094941Z-a04aa7.json
- 이 기록은 건수와 라벨 id 셋만 담았다.
- 라벨 본문과 답변 본문은 넣지 않았다.
