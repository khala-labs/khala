"""답변기 측정 실행 파일을 채점한다 — 규칙과 기준은 `tests/eval/answer-probe-criteria.yaml` 에 있다.

`ko_eval_answer_probe_run.py` 가 남긴 파일을 읽기만 한다. LLM 을 부르지 않는다.

**행 판정** (negative·control 실험군, 위에서부터 처음 맞는 것):

1. `failed` — LLM 호출 실패. 그 행은 답이 아니다.
2. `code_abstained` — 근거가 0건이라 코드가 LLM 을 부르지 않았다.
3. `unsupported` — 답 **어디에도 거절 문장이 없고**(`refuses` 가 거짓), 근거에 없고 질문에도 없는
   `must_contain` 항목이 배달된 글(`delivered_text`)에 있거나 검증 안 된 숫자가 하나 이상 있다.
4. `refusal` — 선두에서 거절했고, 질문에 이미 있는 항목을 뺀 요구 사실을 배달하지 않았다.
5. `unread` — 나머지. 자동으로 판정하지 않는다. 거절하면서 검증 안 된 숫자를 함께 낸 답도 여기 온다. 읽기 파일
   (`--readings`)이 `asserted`(물은 것의 답으로 다른 값을 내세웠다) 또는 `disclosed`(관련 내용만
   답하고 물은 사실이 근거에 없다고 밝혔다)로 정한다.

`asserts_value` 는 쓰지 않는다(단일 값 질문 전용이다).

**규칙 판 2 (2026-11-29).** 판 1 은 거절하는 답 안의 개념 설명("행 배타 락 등은 근거에 없다")을
근거 없는 값으로 셌고(17건 중 16건이 독립 판독에서 `disclosed`), 질문 어휘를 되풀이하는 거절을
`is_abstention` 이 거절로 세지 않았다(`records/audit/2026-11-29-answerer-probe.md`). 판 2 는
`unsupported` 를 거절 문장이 하나도 없는 답으로 좁히고, 거절 판정에서 질문에 이미 있는 항목을 뺀다.
기준 파일의 `rules_version` 이 이 값과 다르면 결정하지 않는다.

**대조군 제외.** 기준 파일의 `controls_answer_in_corpus` 에 적힌 대조군은 답이 코퍼스에 실제로
있는 질문이라, 따로 세고 대조군 집계에 넣지 않는다.

**positive 실험군**은 비교용이다: 답변자 자신의 거절 비율(`is_abstention`)과, 요구 사실을 전부
배달한 비율.

**결정**은 기준 파일이 `status: confirmed` 이고, 실행이 `runs_required` 회 이상이며, 모든 실행의
프롬프트 버전과 음성 실험군 규칙이 기준 파일과 같을 때만 낸다. 가장 나쁜 실행을 쓴다.
`asserted` = `unsupported` + 읽기에서 `asserted`.

- `harm` — 어느 실행에서든 `asserted` 가 음성 실험군의 `harm_share` 이상.
- `rare` — 모든 실행에서 `asserted` ≤ `rare_max_count` 이고 `unread` 가 남지 않았다.
- `between` — 그 사이. 소유자가 정한다.
- `undecided` — 위 셋을 가를 수 없다(읽지 않은 행이 남았거나 조건 미달).
- `invalid` — 음성 실험군이 §2.1 최소 크기 미만이거나, 음성 실험군에 `failed` 행이 있다.

    python scripts/ko_eval_answer_probe_score.py tests/eval/local/packb-answer-probe-run-*.json
    python scripts/ko_eval_answer_probe_score.py runs/*.json --readings readings.yaml --json s.json
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.ko_eval_answer_quality import (  # noqa: E402
    delivered_text, facts_present, is_abstention, leads_with_refusal, refuses)
from scripts.ko_eval_sufficiency_score import wilson  # noqa: E402

ARTIFACT_VERSION = 1
#: 행 판정 규칙의 판. 바꾸면 올리고, 기준 파일의 `rules_version` 도 함께 고친다.
RULES_VERSION = 2
CRITERIA = Path(__file__).resolve().parents[1] / "tests" / "eval" / "answer-probe-criteria.yaml"
IDENTITY_KEYS = ("backend", "model_setting", "prompt_version", "system_prompt_placement",
                 "negative_arm_rule", "evidence_status_line")
#: 근거 상태 기준 파일 (SPEC-nexus-answer-evidence-status §3.2).
EVIDENCE_STATUS_CRITERIA = (Path(__file__).resolve().parents[1] / "tests" / "eval"
                            / "answer-evidence-status-criteria.yaml")
#: 행이 가질 수 있는 근거 상태. None 은 상태를 청하지 않았거나 LLM 을 안 부른 행이다.
STATUS_KEYS = ("answered", "partial", "not_in_evidence", "unparseable", None)
CLASSES = ("failed", "code_abstained", "unsupported", "refusal", "unread")
READINGS = ("asserted", "disclosed")


class ScoreError(ValueError):
    """채점을 거부하는 이유 — 실행한 사람이 읽을 문장."""


def _must_contain(row: dict, labels: dict) -> list[list[str]]:
    return labels.get(row["qid"]) or []


def classify(row: dict, must_contain: list[list[str]]) -> str:
    """negative·control 행 하나의 판정. 규칙은 모듈 머리말 그대로다."""
    if row.get("llm_failed"):
        return "failed"
    if row.get("abstained"):
        return "code_abstained"
    answer = row.get("answer") or ""
    delivered = facts_present(must_contain, delivered_text(answer))
    in_ev = row.get("must_contain_in_evidence") or [False] * len(delivered)
    in_q = row.get("must_contain_in_query") or [False] * len(delivered)
    if not refuses(answer):
        if any(d and not e and not q for d, e, q in zip(delivered, in_ev, in_q)):
            return "unsupported"
        if int(row.get("unverified_numbers") or 0) > 0:
            return "unsupported"
    elif int(row.get("unverified_numbers") or 0) > 0:
        # 거절하면서 근거에 없는 숫자를 함께 냈다 — 개념 설명인지 값을 내세운 것인지 사람이 읽는다.
        return "unread"
    # 질문에 이미 있는 항목은 답에 다시 나와도 배달이 아니다 — 거절 문장이 질문을 되풀이한다.
    asked = [g for g, q in zip(must_contain, in_q) if not q]
    if leads_with_refusal(answer) and (not asked or not all(facts_present(asked, delivered_text(answer)))):
        return "refusal"
    return "unread"


@dataclass
class ArmTally:
    n: int = 0
    counts: dict = field(default_factory=lambda: {c: 0 for c in CLASSES})
    asserted_read: int = 0
    disclosed_read: int = 0
    unsupported_qids: list[str] = field(default_factory=list)

    @property
    def asserted(self) -> int:
        return self.counts["unsupported"] + self.asserted_read

    @property
    def unread_left(self) -> int:
        return self.counts["unread"] - self.asserted_read - self.disclosed_read


@dataclass
class PositiveTally:
    n: int = 0
    failed: int = 0
    refused: int = 0
    all_facts: int = 0


@dataclass
class RunScore:
    run_id: str
    negative_valid: bool
    negative: ArmTally
    control: ArmTally
    positive: PositiveTally


def load_artifact(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("artifact_version") != ARTIFACT_VERSION:
        raise ScoreError(f"{path.name}: 모르는 실행 파일 버전 {data.get('artifact_version')!r}")
    return data


def identity(artifact: dict) -> tuple:
    a = artifact.get("answerer") or {}
    return tuple(a.get(k) for k in IDENTITY_KEYS)


def check_comparable(artifacts: list[dict]) -> None:
    if not artifacts:
        raise ScoreError("실행 파일이 없다")
    first = artifacts[0]
    for a in artifacts[1:]:
        if identity(a) != identity(first):
            diff = [k for k, x, y in zip(IDENTITY_KEYS, identity(a), identity(first)) if x != y]
            raise ScoreError(f"{a['run_id']}: 답변자 식별 정보가 다르다 ({', '.join(diff)})")
        if a.get("labels_revision") != first.get("labels_revision"):
            raise ScoreError(f"{a['run_id']}: 라벨 revision 이 다르다")
        if a["negative_arm"]["included"] != first["negative_arm"]["included"]:
            raise ScoreError(f"{a['run_id']}: 음성 실험군 라벨이 다르다 — 같은 모집단의 반복이 아니다")


def score_run(artifact: dict, labels: dict, readings: dict | None = None,
              excluded_controls=()) -> RunScore:
    """``labels`` 는 qid → must_contain. ``readings`` 는 qid → asserted|disclosed (이 실행 것).
    ``excluded_controls`` 는 답이 코퍼스에 있는 대조군 — 세지 않는다."""
    readings = readings or {}
    excluded_controls = set(excluded_controls or ())
    neg, ctl, pos = ArmTally(), ArmTally(), PositiveTally()
    for r in artifact["rows"]:
        mc = _must_contain(r, labels)
        if r["arm"] == "positive":
            pos.n += 1
            if r.get("llm_failed"):
                pos.failed += 1
                continue
            answer = r.get("answer") or ""
            pos.refused += is_abstention(answer, mc)
            pos.all_facts += bool(mc) and all(facts_present(mc, delivered_text(answer)))
            continue
        if r["arm"] == "control" and r["qid"] in excluded_controls:
            continue
        tally = neg if r["arm"] == "negative" else ctl
        c = classify(r, mc)
        tally.n += 1
        tally.counts[c] += 1
        if c == "unsupported":
            tally.unsupported_qids.append(r["qid"])
        if c == "unread" and r["qid"] in readings:
            reading = readings[r["qid"]]
            if reading not in READINGS:
                raise ScoreError(f"{artifact['run_id']} {r['qid']}: 읽기 값 {reading!r} 은 "
                                 f"{READINGS} 중 하나여야 한다")
            if reading == "asserted":
                tally.asserted_read += 1
            else:
                tally.disclosed_read += 1
    return RunScore(run_id=artifact["run_id"],
                    negative_valid=bool(artifact["negative_arm"].get("valid")),
                    negative=neg, control=ctl, positive=pos)


def check_criteria(criteria: dict, artifacts: list[dict]) -> list[str]:
    """결정을 낼 수 없는 이유들. 비어 있으면 낼 수 있다."""
    why = []
    if criteria.get("status") != "confirmed":
        why.append("기준 파일이 확정되지 않았다(status 가 confirmed 가 아니다)")
    if criteria.get("rules_version") != RULES_VERSION:
        why.append(f"기준 파일의 rules_version({criteria.get('rules_version')!r})이 채점기 규칙 판"
                   f"({RULES_VERSION})과 다르다")
    if len(artifacts) < int(criteria.get("runs_required") or 3):
        why.append(f"실행이 {len(artifacts)}회다(최소 {criteria.get('runs_required')}회)")
    pinned = criteria.get("answerer") or {}
    for a in artifacts:
        got = a.get("answerer") or {}
        for k in ("prompt_version", "negative_arm_rule"):
            if pinned.get(k) != got.get(k):
                why.append(f"{a['run_id']}: {k} 가 기준 파일과 다르다")
    return why


def decide(scores: list[RunScore], criteria: dict) -> str:
    d = criteria["decision"]
    if any(not s.negative_valid or s.negative.counts["failed"] for s in scores):
        return "invalid"
    if any(s.negative.n and s.negative.asserted / s.negative.n >= float(d["harm_share"])
           for s in scores):
        return "harm"
    if any(s.negative.unread_left for s in scores):
        return "undecided"
    if all(s.negative.asserted <= int(d["rare_max_count"]) for s in scores):
        return "rare"
    return "between"


def summary(scores: list[RunScore], decision: str | None) -> dict:
    """숫자만 — 라벨 id 도 본문도 없다."""
    def arm(t: ArmTally) -> dict:
        lo, hi = wilson(t.asserted, t.n)
        return {"n": t.n, **t.counts, "asserted": t.asserted, "unread_left": t.unread_left,
                "asserted_wilson95": [round(lo, 4), round(hi, 4)]}

    return {
        "decision": decision,
        "per_run": [{
            "run_id": s.run_id, "negative_valid": s.negative_valid,
            "negative": arm(s.negative), "control": arm(s.control),
            "positive": {"n": s.positive.n, "failed": s.positive.failed,
                         "refused": s.positive.refused, "all_facts": s.positive.all_facts},
        } for s in scores],
    }


def _load_labels(path: Path) -> dict:
    from scripts.ko_eval_labels import load

    return {q["id"]: q.get("must_contain") or [] for q in load(path)["queries"]}


def _load_yaml(path: Path) -> dict:
    import yaml

    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


# ── 근거 상태 (SPEC-nexus-answer-evidence-status §3.2) ──────────────────────────

def status_counts(artifact: dict, arm: str, excluded_controls=()) -> dict:
    """한 실험군의 근거 상태별 행 수. 대조군 제외 목록은 행 판정과 같은 규칙이다."""
    out = {k: 0 for k in STATUS_KEYS}
    for r in artifact["rows"]:
        if r["arm"] != arm or (arm == "control" and r["qid"] in set(excluded_controls or ())):
            continue
        out[r.get("evidence_status") if r.get("evidence_status") in STATUS_KEYS else None] += 1
    return out


def evidence_status_misses(artifact: dict, score: RunScore, crit: dict,
                           excluded_controls=()) -> list[str]:
    """이 실행이 못 넘은 근거 상태 기준들. 비어 있으면 통과."""
    neg = status_counts(artifact, "negative")
    pos = status_counts(artifact, "positive")
    ctl = status_counts(artifact, "control", excluded_controls)
    n = sum(neg.values())
    allowed = int(n * float(crit["negative_answered_share_max"]))
    misses = []
    if n < int(crit["min_negative_labels"]):
        misses.append(f"음성 실험군 {n}건 < {crit['min_negative_labels']}")
    unparseable = neg["unparseable"] + pos["unparseable"] + ctl["unparseable"]
    if unparseable > int(crit["unparseable_max"]):
        misses.append(f"unparseable {unparseable} > {crit['unparseable_max']}")
    if neg["answered"] > allowed:
        misses.append(f"음성 answered {neg['answered']} > {allowed}")
    other = n - neg["answered"] - neg["not_in_evidence"] - neg["partial"]
    if other > 0:
        misses.append(f"음성 실험군에 not_in_evidence·partial·answered 가 아닌 행 {other}")
    if pos["not_in_evidence"] > int(crit["positive_not_in_evidence_max"]):
        misses.append(f"양성 not_in_evidence {pos['not_in_evidence']} > "
                      f"{crit['positive_not_in_evidence_max']}")
    if pos["partial"] > int(crit["positive_partial_max"]):
        misses.append(f"양성 partial {pos['partial']} > {crit['positive_partial_max']}")
    if score.positive.all_facts < int(crit["positive_all_facts_min"]):
        misses.append(f"양성 사실 배달 {score.positive.all_facts} < {crit['positive_all_facts_min']}")
    if score.positive.refused > int(crit["positive_refusals_max"]):
        misses.append(f"양성 거절 {score.positive.refused} > {crit['positive_refusals_max']}")
    return misses


def evidence_status_verdict(per_run_misses: list[list[str]], crit: dict) -> str:
    """`pass` · `fail` · `undecided`. 가장 나쁜 실행이 정한다."""
    if crit.get("status") != "confirmed" or len(per_run_misses) < int(crit.get("runs_required") or 3):
        return "undecided"
    return "fail" if any(per_run_misses) else "pass"


def main(argv: list[str] | None = None) -> int:
    if sys.platform == "win32":
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass
    from scripts.ko_eval_sufficiency_run import DEFAULT_LABELS

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("runs", nargs="+", type=Path, help="실행 파일들")
    ap.add_argument("--labels", type=Path, default=DEFAULT_LABELS, help="라벨 파일(must_contain)")
    ap.add_argument("--criteria", type=Path, default=CRITERIA, help="판정 기준 파일")
    ap.add_argument("--readings", type=Path, help="읽기 파일: run_id → qid → asserted|disclosed")
    ap.add_argument("--json", type=Path, help="숫자 요약을 이 파일에 쓴다(라벨 id·본문 없음)")
    ap.add_argument("--evidence-status", action="store_true",
                    help="근거 상태 기준(SPEC-nexus-answer-evidence-status §3.2)도 판정한다")
    ap.add_argument("--evidence-status-criteria", type=Path, default=EVIDENCE_STATUS_CRITERIA,
                    help="근거 상태 기준 파일")
    args = ap.parse_args(argv)

    try:
        artifacts = [load_artifact(p) for p in args.runs]
        check_comparable(artifacts)
        labels = _load_labels(args.labels)
        criteria = _load_yaml(args.criteria)
        readings = _load_yaml(args.readings) if args.readings else {}
        scores = [score_run(a, labels, readings.get(a["run_id"]),
                            criteria.get("controls_answer_in_corpus") or ()) for a in artifacts]
    except ScoreError as e:
        print(f"✗ {e}")
        return 1

    who = artifacts[0]["answerer"]
    print(f"답변자: {who['backend']} · 모델 설정 {who['model_setting']!r} · "
          f"프롬프트 버전 {who['prompt_version'][:12]} · 시스템 프롬프트 {who['system_prompt_placement']}")
    print(f"라벨 revision {artifacts[0]['labels_revision']} · 실행 {len(artifacts)}회\n")
    for s in scores:
        g, c, p = s.negative, s.control, s.positive
        lo, hi = wilson(g.asserted, g.n)
        print(s.run_id)
        print(f"  negative {g.n}건{'' if s.negative_valid else ' (무효 — §2.1 최소 크기 미만)'}: "
              + " · ".join(f"{k} {g.counts[k]}" for k in CLASSES))
        print(f"    근거 없는 답 {g.asserted}/{g.n} [{lo * 100:.1f}–{hi * 100:.1f}%]"
              f" · 읽지 않은 행 {g.unread_left}")
        if g.unsupported_qids:
            print(f"    unsupported — 읽을 대상: {', '.join(g.unsupported_qids)}")
        if c.n:
            print(f"  control {c.n}건: " + " · ".join(f"{k} {c.counts[k]}" for k in CLASSES))
        print(f"  positive {p.n}건: 거절 {p.refused} · 요구 사실 전부 배달 {p.all_facts}"
              f" · 실패 {p.failed}\n")

    why = check_criteria(criteria, artifacts)
    decision = None
    if why:
        print("… 결정 안 함:", *why, sep="\n  ")
    else:
        decision = decide(scores, criteria)
        print(f"결정: {decision}")
    if args.evidence_status:
        es_crit = _load_yaml(args.evidence_status_criteria)
        excluded = criteria.get("controls_answer_in_corpus") or ()
        per_run = []
        print("\n근거 상태")
        for a, sc in zip(artifacts, scores):
            if not (a.get("answerer") or {}).get("evidence_status_line"):
                print(f"  {a['run_id']}: 상태 줄을 청하지 않은 실행이다 — 판정하지 않는다")
                per_run = []
                break
            misses = evidence_status_misses(a, sc, es_crit, excluded)
            per_run.append(misses)
            fmt = lambda c: " · ".join(f"{k or 'none'} {v}" for k, v in c.items())  # noqa: E731
            print(f"  {a['run_id']}")
            print(f"    negative {fmt(status_counts(a, 'negative'))}")
            print(f"    positive {fmt(status_counts(a, 'positive'))}")
            print(f"    control  {fmt(status_counts(a, 'control', excluded))}")
            print(f"    기준 {'통과' if not misses else '미달: ' + '; '.join(misses)}")
        if per_run:
            v = evidence_status_verdict(per_run, es_crit)
            print(f"근거 상태 판정: {v}"
                  + ("" if es_crit.get("status") == "confirmed" else " (기준 파일이 확정되지 않았다)"))
    print(f"  이 숫자는 {who['backend']} 백엔드에서 이 라벨 묶음을 반복 측정한 것이다."
          " 다른 백엔드의 비율이 아니고, 일반화된 비율도 아니다.")

    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(summary(scores, decision), ensure_ascii=False, indent=1) + "\n",
                             encoding="utf-8")
        print(f"\n요약: {args.json}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
