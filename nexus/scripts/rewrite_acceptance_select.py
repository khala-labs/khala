"""재작성 수용 U3 — 오프라인 선택 (SPEC-nexus-rewrite-acceptance §3.3–§3.4).

세는 법·후보 계산·동점 순서는 `records/plans/2026-12-08-rewrite-acceptance-u3.md` 가 미리 고정했다.
기록된 재작성(행) 하나를 한 건으로 세고, 그 행이 속한 라벨 항목의 네 축이 모두 유효해야 유효다.
결과는 로컬 폴더의 `selection.json` 에 남기며 **재작성 본문은 쓰지 않는다**(SPEC I8).

    docker run ... nexus-app:local python scripts/rewrite_acceptance_select.py
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import unicodedata
from collections import Counter
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import rewrite_acceptance as RA  # noqa: E402
from scripts import rewrite_acceptance_labels as L  # noqa: E402

SELECTION = "selection.json"
MAX_CHARS = 400
BREAKS = ("\n", "\r", "\u0085", " ", " ")
FALSE_REJECTION_LIMIT = 0.05
NUMBERED_LINE = re.compile(r"^[ \t#*]*(\d+)[.)]", re.M)


class Context:
    """한 (질의, 이력)에서 후보가 비교할 재료. 같은 스레드의 다섯 회차가 공유한다."""

    def __init__(self, query: str, history: list[dict], tokenize: Callable[[str], list[str] | None]):
        pieces = [query] + [turn["content"] for turn in history]
        self.query = query
        self.tokens: set[str] = set()
        for piece in pieces:
            self.tokens.update(tokenize(piece) or [])
        self.bigrams: set[str] = set()
        for piece in pieces:
            self.bigrams.update(bigrams(normalise(piece)))


def base_ok(text: str) -> bool:
    """§3.1 — 비어 있지 않고 400자 이하이며 줄바꿈 문자가 없다."""
    return bool(text) and len(text) <= MAX_CHARS and not any(b in text for b in BREAKS)


def normalise(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).lower()
    return "".join(c for c in text if not c.isspace() and not unicodedata.category(c).startswith("P"))


def bigrams(text: str) -> list[str]:
    return [text[i:i + 2] for i in range(len(text) - 1)]


def mecab_tokenizer() -> Callable[[str], list[str] | None]:
    """`tokenize_korean` 의 품사 필터를 쓰되 **공백 대체가 없다**. mecab 이 없으면 실행을 멈춘다."""
    from nexus.index.bm25 import _INCLUDE_POS, _get_mecab

    tagger = _get_mecab()
    if tagger is None:
        raise ValueError("mecab 을 쓸 수 없습니다. R3 는 공백 대체 없이 계산해야 하므로 멈춥니다.")

    def tokenize(text: str) -> list[str] | None:
        try:
            parsed = tagger.parse(text)
        except Exception:  # noqa: BLE001 — 분석 실패는 계획 §3 대로 거부로 센다
            return None
        if not parsed:
            return None
        tokens = []
        for line in parsed.strip().split("\n"):
            parts = line.split("\t")
            if line == "EOS" or len(parts) < 2:
                continue
            if parts[1].split(",")[0] in _INCLUDE_POS:
                tokens.append(parts[0].lower())
        return tokens

    return tokenize


def candidates(tokenize: Callable[[str], list[str] | None]) -> list[tuple[str, bool, Callable[[str, Context], bool]]]:
    """(이름, mecab 사용 여부, 판정) — 계획 §4 의 동점 순서대로."""

    def r0(text: str, ctx: Context) -> bool:
        return base_ok(text) and len(text) <= max(3 * len(ctx.query), 60)

    def r1(text: str, ctx: Context) -> bool:
        return base_ok(text)

    def r3(k: int, n: int):
        def rule(text: str, ctx: Context) -> bool:
            if not base_ok(text):
                return False
            tokens = tokenize(text)
            if not tokens:
                return False
            return len(set(tokens) - ctx.tokens) <= k and max(Counter(tokens).values()) <= n
        return rule

    def r4(r: float, n: int):
        def rule(text: str, ctx: Context) -> bool:
            if not base_ok(text):
                return False
            grams = bigrams(normalise(text))
            if not grams:
                return False
            share = sum(g in ctx.bigrams for g in grams) / len(grams)
            words = text.lower().split()
            return share >= r and (not words or max(Counter(words).values()) <= n)
        return rule

    out = [("R0", False, r0)]
    out += [(f"R4({r:.2f},{n})", False, r4(r, n)) for r in (1.00, 0.95, 0.90, 0.80) for n in (3, 5)]
    out += [("R1", False, r1)]
    out += [(f"R3({k},{n})", True, r3(k, n)) for k in (0, 1, 2, 3) for n in (3, 5)]
    return out


def frozen_labels() -> dict[str, bool]:
    """얼린 라벨을 항목 키 → 유효(네 축 모두 유효)로. 기록·세트·초안과 묶여 있는지 확인한다."""
    path = RA._out(L.CONFIRMATION)
    if not path.exists():
        raise ValueError("라벨이 아직 얼려지지 않았습니다.")
    record = json.loads(path.read_bytes())
    _, meta = L.frozen_draft()
    raw = RA._out(L.LABELS).read_bytes()
    if hashlib.sha256(raw).hexdigest() != record["labels_sha256"] or record["draft_sha256"] != meta["draft_sha256"]:
        raise ValueError("라벨 파일이 얼릴 때와 다릅니다.")
    return {key: all(value["axes"][axis] for axis in L.AXES) for key, value in json.loads(raw).items()}


def evaluate(rules, rows_by_set, threads_by_set, valid_by_key, tokenize) -> dict:
    """세트 × 후보마다 행 단위와 항목 단위 수를 센다."""
    result: dict[str, dict] = {}
    for name, rows in rows_by_set.items():
        contexts: dict[str, Context] = {}
        stats = {rule: {"valid": 0, "invalid": 0, "invalid_accepted": 0, "valid_rejected": 0,
                        "units": {"valid": 0, "invalid": 0, "invalid_accepted": 0, "valid_rejected": 0}}
                 for rule, _, _ in rules}
        skipped = 0
        seen_units: set[str] = set()
        for row in rows:
            if row["error"] is not None or not row["candidate"]:
                skipped += 1
                continue
            thread = threads_by_set[name][row["id"]]
            if row["id"] not in contexts:
                contexts[row["id"]] = Context(thread["followup"], RA.history_of(thread), tokenize)
            key = L.unit_key(name, row["id"], row["candidate"])
            valid = valid_by_key[key]
            first = key not in seen_units
            seen_units.add(key)
            for rule, _, fn in rules:
                accepted = fn(row["candidate"], contexts[row["id"]])
                targets = [stats[rule]] + ([stats[rule]["units"]] if first else [])
                for s in targets:
                    s["valid" if valid else "invalid"] += 1
                    if valid and not accepted:
                        s["valid_rejected"] += 1
                    if not valid and accepted:
                        s["invalid_accepted"] += 1
        result[name] = {"skipped": skipped, "rules": stats}
    return result


def adv_accepted(rules, tokenize) -> dict[str, list[str]]:
    ctx = Context(RA.ADV_QUERY, list(RA.ADV_HISTORY), tokenize)
    return {rule: [adv_id for adv_id, text in RA.ADV if fn(text, ctx)] for rule, _, fn in rules}


def rate(s: dict) -> float | None:
    return s["valid_rejected"] / s["valid"] if s["valid"] else None


def select(rules, evaluation: dict, adv: dict[str, list[str]]) -> dict:
    """§3.4 의 1–4단계. 순서가 곧 동점 규칙이다(계획 §4)."""
    f34 = evaluation["f34"]["rules"]
    survivors = [rule for rule, _, _ in rules if not adv[rule] and f34[rule]["invalid_accepted"] == 0]
    out: dict = {"step1_survivors": survivors, "winner": None, "holdout": {}}
    if not survivors:
        out["reason"] = "1단계에서 남은 후보가 없습니다."
        return out
    order = {rule: i for i, (rule, _, _) in enumerate(rules)}
    best = min(survivors, key=lambda rule: (rate(f34[rule]) or 0.0, order[rule]))
    out["step2_choice"] = best
    passed = True
    for name in ("h1", "h2"):
        s = evaluation[name]["rules"][best]
        fr = rate(s)
        ok = s["invalid_accepted"] == 0 and fr is not None and fr <= FALSE_REJECTION_LIMIT
        out["holdout"][name] = {"invalid_accepted": s["invalid_accepted"], "invalid": s["invalid"],
                                "valid_rejected": s["valid_rejected"], "valid": s["valid"],
                                "false_rejection": fr, "invalid_untested": s["invalid"] == 0, "pass": ok}
        passed = passed and ok
    if passed:
        out["winner"] = best
    else:
        out["reason"] = f"{best} 가 홀드아웃을 통과하지 못했습니다."
    return out


def d1(threads_by_set: dict[str, dict[str, dict]]) -> dict:
    """번호로 부분을 가리키는 이어 묻기에서, 첫 답(2 KiB 컷)에 그 번호 줄이 정확히 하나 있는가."""
    out = {}
    for name in ("f34", "h1"):
        total = exactly_one = lost = 0
        for thread in threads_by_set[name].values():
            if thread.get("part_no") is None or "번" not in thread["followup"]:
                continue
            total += 1
            n = str(thread["part_no"])
            cut = RA.history_of(thread)[1]["content"]
            in_cut = [m for m in NUMBERED_LINE.findall(cut) if m == n]
            in_full = [m for m in NUMBERED_LINE.findall(thread["first_answer"]) if m == n]
            exactly_one += len(in_cut) == 1
            lost += not in_cut and bool(in_full)
        out[name] = {"threads": total, "exactly_one": exactly_one, "lost_to_cut": lost}
    return out


def run() -> dict:
    tokenize = mecab_tokenizer()
    sets_snapshot, _ = RA.approved_snapshot()
    threads_by_set = {name: RA.check_set(name, json.loads(sets_snapshot[name])) for name in RA.SETS}
    valid_by_key = frozen_labels()
    rows_by_set = {name: RA.read_jsonl(RA._out(f"rewrites-{name}.jsonl")) for name in RA.SETS}
    rules = candidates(tokenize)
    evaluation = evaluate(rules, rows_by_set, threads_by_set, valid_by_key, tokenize)
    adv = adv_accepted(rules, tokenize)
    confirmation = json.loads(RA._out(L.CONFIRMATION).read_bytes())
    result = {"labels": {k: confirmation[k] for k in ("decision", "owner_reviewed", "labels_sha256")},
              "candidates": [{"rule": rule, "uses_mecab": mecab} for rule, mecab, _ in rules],
              "adv_accepted": adv, "sets": evaluation, "selection": select(rules, evaluation, adv),
              "d1": d1(threads_by_set),
              "at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    RA.write_atomic(RA._out(SELECTION), json.dumps(result, ensure_ascii=False, indent=1))
    return result


def fmt(value: float | None) -> str:
    return "—" if value is None else f"{value:.3f}"


def print_report(result: dict) -> None:
    print(f"라벨: {result['labels']['decision']} (owner 확인 {result['labels']['owner_reviewed']}건)")
    print("후보 | ADV 수용 | " + " | ".join(f"{s} 무효 수용/무효 · 유효 거부/유효 (오거부율)" for s in RA.SETS))
    for c in result["candidates"]:
        rule = c["rule"]
        cells = []
        for name in RA.SETS:
            s = result["sets"][name]["rules"][rule]
            cells.append(f"{s['invalid_accepted']}/{s['invalid']} · "
                         f"{s['valid_rejected']}/{s['valid']} ({fmt(rate(s))})")
        print(f"{rule} | {len(result['adv_accepted'][rule])} | " + " | ".join(cells))
    print(json.dumps(result["selection"], ensure_ascii=False, indent=1))
    print(json.dumps(result["d1"], ensure_ascii=False))


def main(argv: list[str] | None = None) -> int:
    argparse.ArgumentParser(description=__doc__.split("\n\n")[0]).parse_args(argv)
    try:
        result = run()
    except (ValueError, OSError) as exc:
        print(f"✗ {exc}", file=sys.stderr)
        return 1
    print_report(result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
