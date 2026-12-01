"""SPEC-nexus-citation-shape-tolerance §6 — 녹화 1,560행을 새 코드로 다시 채점해 기대값과 대조한다.

기대값(`citation-shape-expected.json`)은 구현 **전에** `expected_shape.py` 가 만든 것이다. 두 파일의
해시는 SPEC §6 에 적혀 있다. 녹화는 로컬(`tests/eval/local/`)에만 있다 — 커밋하지 않는다.

    docker run … python tests/eval/citation-shape/rejudge.py
"""
import hashlib
import json
import pickle
import sys
from pathlib import Path

sys.path.insert(0, "/app")
from nexus.llm.answer_format import has_sources_line  # noqa: E402
from nexus.llm.citations import validate_citations  # noqa: E402
from nexus.search.format_compliance import split_sources, visible_chars  # noqa: E402

HERE = Path(__file__).resolve().parent
EXPECTED_SHA = {"citation-shape-expected.json": "37163937c5caa21a7cfa3953a670ef95adc8f0d71d5f6023191368ae05c1cf65",
                "expected_shape.py": "2bb8d314d1c4908b92a92cc5c174add9776db90e681f7814626636cb8978acba"}
LOCAL = Path("/app/tests/eval/local")
DIRS = {"2026-12-01": LOCAL / "answer-format", "2026-12-02/packa": LOCAL / "answer-format-2026-12-02/packa",
        "2026-12-02/composite": LOCAL / "answer-format-2026-12-02/composite",
        "2026-12-02/unanswerable": LOCAL / "answer-format-2026-12-02/unanswerable"}


def main() -> int:
    for name, sha in EXPECTED_SHA.items():
        got = hashlib.sha256((HERE / name).read_bytes()).hexdigest()
        if got != sha:
            print(f"✗ {name} 해시가 SPEC 과 다르다: {got}")
            return 1
    expected = json.loads((HERE / "citation-shape-expected.json").read_text(encoding="utf-8"))
    packets = {k: pickle.loads((d / "packets.pkl").read_bytes()) for k, d in DIRS.items()}
    answers = {}
    for k, d in DIRS.items():
        for arm in ("brief", "none"):
            p = d / f"record-{arm}.jsonl"
            if k == "2026-12-02/packa" and arm == "none":
                continue          # 2026-12-01 행의 재사용 — 두 번 세지 않는다
            if p.exists():
                for line in p.read_text(encoding="utf-8").splitlines():
                    r = json.loads(line)
                    answers[(k, arm, r["run"], r["qid"])] = r["answer"] or ""
    bad, new_blocks = [], 0
    for e in expected:
        key = (e["set"], e["arm"], e["run"], e["qid"])
        text = answers[key]
        packet = packets[e["set"]][e["qid"]]["packet"]
        rep = validate_citations(text, packet)
        got = [[c.title, c.section, c.verified] for c in rep.citations]
        want = e["old_citations"] + [[x["title"], x["section"], x["verified"]] for x in e["pass3"]]
        body, sources = split_sources(text)
        checks = {
            "citations": got == want,
            "unverified": rep.unverified_count == e["unverified_old"] + sum(not x["verified"] for x in e["pass3"]),
            "body_end": len(body) == e["body_end"],
            "visible": visible_chars(body) == e["visible_new"],
            "sources_line": has_sources_line(sources) == e["sources_line_new"],
        }
        new_blocks += e["new_block"]
        if not all(checks.values()):
            bad.append((key, [k for k, v in checks.items() if not v]))
    print(f"행 {len(expected)} · 새 블록(기대) {new_blocks} · 불일치 {len(bad)}")
    for b in bad[:20]:
        print("  ✗", b)
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
