"""Independent expectation for SPEC-nexus-citation-shape-tolerance §6 — written before any code change.

Uses only existing functions (bracket_spans, _classify, visible_chars, split_sources) plus its own
predicate, so the implementation can be checked against it.
"""
import json, pickle, re, sys
sys.path.insert(0, "/app")
from nexus.search.citation_syntax import bracket_spans
from nexus.search.format_compliance import split_sources, visible_chars
from nexus.llm.citations import _classify, _norm, validate_citations

LABEL = re.compile(r"^(?:출처|참고|Sources?)\s*:\s*")
LIST_HEAD = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")

def labelled(line):
    body = LIST_HEAD.sub("", line.strip()).replace("**", "").replace("__", "").strip()
    m = LABEL.match(body)
    if not m: return None
    rest = body[m.end():]
    spans = bracket_spans(rest)
    if not spans: return None
    gap, last = [], 0
    for a, b in spans:
        if not rest[a+1:b-1].strip(): return None          # empty bracket is not a span
        if rest[b:b+1] == "(": return None                 # markdown link is not a span
        gap.append(rest[last:a]); last = b
    gap.append(rest[last:])
    return rest if re.fullmatch(r"[\s,·;]*", "".join(gap)) else None

SETS = [("2026-12-01", "brief", "tests/eval/local/answer-format", "record-brief.jsonl"),
        ("2026-12-02/packa", "brief", "tests/eval/local/answer-format-2026-12-02/packa", "record-brief.jsonl"),
        ("2026-12-02/composite", "brief", "tests/eval/local/answer-format-2026-12-02/composite", "record-brief.jsonl"),
        ("2026-12-02/unanswerable", "brief", "tests/eval/local/answer-format-2026-12-02/unanswerable", "record-brief.jsonl"),
        ("2026-12-01", "none", "tests/eval/local/answer-format", "record-none.jsonl"),
        ("2026-12-02/composite", "none", "tests/eval/local/answer-format-2026-12-02/composite", "record-none.jsonl"),
        ("2026-12-02/unanswerable", "none", "tests/eval/local/answer-format-2026-12-02/unanswerable", "record-none.jsonl")]
rows = []
for tag, arm, d, f in SETS:
    k = pickle.loads(open(f"{d}/packets.pkl", "rb").read())
    for l in open(f"{d}/{f}", encoding="utf-8"):
        r = json.loads(l); text = r["answer"] or ""
        pk = k[r["qid"]]["packet"]
        known = {_norm(s.doc_title): s.doc_title for s in pk.snippets if s.doc_title}
        ordered = [s.doc_title for s in pk.snippets]
        old = validate_citations(text, pk)
        # pass 3: every span on a labelled line, per line, deduped against the actual list
        pairs = {(c.title, c.section) for c in old.citations}
        titles = {c.title for c in old.citations}
        p3 = []
        for line in text.splitlines():
            rest = labelled(line)
            if rest is None: continue
            for a, b in bracket_spans(rest):
                inner = rest[a+1:b-1]
                key = re.sub(r"^출처:\s*", "", inner.strip())
                c = _classify(key, known, ordered)
                if not c.verified:
                    key2 = re.sub(r"^출처:\s*", "", inner.replace("**", "").replace("__", "").strip())
                    c2 = _classify(key2, known, ordered)
                    if c2.verified: c = c2
                if c.verified:
                    if (c.title, c.section) not in pairs:
                        pairs.add((c.title, c.section)); titles.add(c.title)
                        p3.append({"title": c.title, "section": c.section, "verified": True})
                elif key not in titles:
                    titles.add(key); p3.append({"title": key, "section": "", "verified": False})
        # block: trailing run of lines that are old-block lines or labelled lines
        body, src = split_sources(text)
        lines = text.splitlines(keepends=True)
        i = len(lines)
        while i > 0 and not lines[i-1].strip(): i -= 1
        end = i
        old_cut_lines = len(body.splitlines(keepends=True))
        while i > 0 and (labelled(lines[i-1]) is not None or (i-1) >= old_cut_lines and lines[i-1].strip()):
            i -= 1
        new_block = i < end and i < old_cut_lines
        if new_block:
            cut = sum(len(x) for x in lines[:i]); kk = cut
            while kk > 0 and text[kk-1] in " \t\r\n": kk -= 1
            new_body = text[:kk]
        else:
            new_body = body
        rows.append({"set": tag, "arm": arm, "run": r["run"], "qid": r["qid"],
                     "old_citations": [[c.title, c.section, c.verified] for c in old.citations],
                     "unverified_old": old.unverified_count, "pass3": p3,
                     "sources_line_old": "[출처:" in src,
                     "sources_line_new": ("[출처:" in text[len(new_body):]) or any(labelled(x) is not None for x in text[len(new_body):].splitlines()), "new_block": new_block,
                     "body_end": len(new_body),
                     "visible_old": visible_chars(body), "visible_new": visible_chars(new_body)})
json.dump(rows, open("/app/tests/eval/local/citation-shape-expected.json", "w", encoding="utf-8"), ensure_ascii=False)
prof = [x for x in rows if x["arm"] == "brief"]
print("rows", len(rows), "profiled", len(prof), "new_block", sum(x["new_block"] for x in prof),
      "unprofiled new_block", sum(x["new_block"] for x in rows if x["arm"] == "none"))
print("pass3 rows", [(x["set"], x["arm"], x["run"], x["qid"], x["pass3"]) for x in rows if x["pass3"]])
print("sources_line old/new profiled", sum(x["sources_line_old"] for x in prof), sum(x["sources_line_new"] for x in prof))
