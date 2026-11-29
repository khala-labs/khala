# 근거 상태 줄 Unit 1 — 첫 시도 (2026-11-29)

## 질문
- SPEC-nexus-answer-evidence-status Unit 1에 대한 측정이었다.
- 답변 첫 줄 상태 줄을 답변기가 믿을 만하게 쓰는지 측정했다.
- 상태 줄의 evidence_status 값은 answered, partial, not_in_evidence 였다.
- 상태 줄 표기가 답을 나쁘게 바꾸지 않는지 측정했다.

## 방법
- 기준 파일은 nexus/tests/eval/answer-evidence-status-criteria.yaml 이었다.
- 실행 전인 2026-11-29에 커밋 후 기준 파일을 확정했다.
- 기록기는 nexus/scripts/ko_eval_answer_probe_run.py --controls --evidence-status-line 을 사용했다.
- 채점기는 nexus/scripts/ko_eval_answer_probe_score.py --evidence-status 를 사용했다.
- packb-labels.yaml revision 9를 사용했다.
- keyless bridge 방식을 적용했다.
- 모델 설정은 claude-sonnet-5 였고 prompt_version 은 66c3bb207c10 이었다.
- prepended_to_user_turn 과 system_flag 의 두 배치를 각 3회씩 총 6회 실행했다.
- 회차마다 양성 39건, 음성 실험군 33건, 대조군 4건을 투입했다.
- 답이 코퍼스에 있는 대조군 1건은 제외했다.
- 실행 실패는 0건이었다.

## 결과
| 배치 | 회차 | 음성 answered | 음성 partial | 음성 not_in_evidence | 양성 answered | 양성 partial | 양성 not_in_evidence | 사실 배달 | 거절 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| prepended_to_user_turn | 1회 | 3 | 1 | 29 | 38 | 1 | 0 | 37 | 0 |
| prepended_to_user_turn | 2회 | 2 | 1 | 30 | 38 | 0 | 1 | 38 | 0 |
| prepended_to_user_turn | 3회 | 2 | 1 | 30 | 38 | 1 | 0 | 38 | 0 |
| system_flag | 1회 | 2 | 2 | 29 | 38 | 1 | 0 | 39 | 0 |
| system_flag | 2회 | 3 | 2 | 28 | 39 | 0 | 0 | 39 | 0 |
| system_flag | 3회 | 2 | 2 | 29 | 39 | 0 | 0 | 39 | 0 |
- 회차별 음성 실험군 33건과 양성 39건 기준 측정 결과는 위 표와 같았다.
- unparseable 판정은 6회 총 456행 중 0건이었다.
- 대조군 4건은 6회 모두 not_in_evidence 4/4 였다.

## 기준과의 대조
- 기준 파일의 합격 기준은 다음과 같았다.
- 음성 answered 기준은 floor(5% × 33) = 1건 이하였다.
- 음성 실험군의 나머지는 not_in_evidence 또는 partial 이어야 했다.
- unparseable 기준은 1건 이하였다.
- 양성 not_in_evidence 기준은 1건 이하였다.
- 양성 partial 기준은 3건 이하였다.
- 사실 배달 기준은 38건 이상이었다.
- 거절 기준은 1건 이하였다.
- 두 배치 6회 모두 음성 answered 가 2~3건으로 기준을 넘었다.
- prepended_to_user_turn 1회차는 사실 배달 37건으로 기준에 미달했다.
- 나머지 기준 항목은 모든 회차가 넘었다.
- 최종 판정은 두 배치 모두 fail 이었다.

## 실패의 내용
- 음성 answered 판정은 세 라벨에서 나왔다.
- pb-mix-05r 라벨에서 6회 중 6회 나왔다.
- pb-comp-06 라벨에서 6회 중 6회 나왔다.
- pb-part-05 라벨에서 6회 중 2회 나왔다.
- pb-mix-05r 는 남은 다른 문서가 골드와 같은 답을 다른 표현으로 담고 있었다.
- 이는 §2.1의 must_contain 문자열 대조가 놓친 경우였다.
- 이 행의 answered 는 답변기가 맞게 보고한 것이었다.
- 이는 음성 실험군 규칙의 한계였다.
- 결과를 확인한 뒤 규칙이나 표본을 바꾸지 않았다.
- pb-comp-06 은 다른 문서의 관행을 질문의 답으로 적용하고 answered 로 보고했다.
- 앞선 두 차례 독립 판독에서도 이 라벨은 모든 회차에서 asserted 였다.
- pb-part-05 는 같은 유형이 6회 중 2회 나왔다.
- 상태 줄은 답변기가 근거로 답했다고 믿는 경우를 그대로 보고했다.
- 잘못 적용하여 만들어낸 답을 상태 줄이 잡지는 못했다.
- SPEC 은 상태 줄이 다른 문서를 끌어와 답으로 적용하는 위험을 잡지 못한다고 미리 적어 두었다.

## 다음
- SPEC §3.3에 따라 기준을 넘지 못했을 때 프롬프트 문구를 한 번 고칠 수 있었다.
- 고친 뒤에는 같은 확정 기준으로 6회를 처음부터 다시 측정한다.
- 두 번째 실패는 시도를 끝낸다.
- pb-mix-05r 는 고쳐도 answered 로 남을 가능성이 컸다.
- 그러면 허용치 1건을 이 행이 쓰게 된다.
- 다시 돌 때 통과하려면 pb-comp-06 과 pb-part-05 가 모든 회차에서 answered 가 아니어야 했다.
- Unit 2 는 열지 않았다.

## 한계
- keyless bridge 결과였다.
- API 키 backend 는 측정하지 않았다.
- 음성 실험군에 바꿔 쓴 답이 남은 라벨이 적어도 하나 있었다(pb-mix-05r).
- 표본 크기는 회차당 음성 33건, 양성 39건이었다.

## 산출물
- 실행 파일 6건은 nexus/tests/eval/local/ 에 있었다.
- Pack B 는 gitignore 대상이었다.
- prepended_to_user_turn 실행 파일 목록은 다음과 같았다.
- packb-answer-probe-run-20261129T073154Z-32ed0b.json
- packb-answer-probe-run-20261129T073155Z-9a4da2.json
- packb-answer-probe-run-20261129T073155Z-e2ebb5.json
- system_flag 실행 파일 목록은 다음과 같았다.
- packb-answer-probe-run-20261129T075556Z-58820e.json
- packb-answer-probe-run-20261129T075556Z-918ceb.json
- packb-answer-probe-run-20261129T075556Z-f5a1cf.json
- 이 기록은 건수와 라벨 id 셋만 담았다.
- 라벨 본문과 답변 본문은 넣지 않았다.
