"""재작성 수용 SPEC U1 — H1/H2 세트 확인 화면 (127.0.0.1:18771).

세트 요약과 스레드 전부를 보여 주고, 소유자의 확인(또는 다시 만들기)과 해석 선택을 로컬 파일에 적는다.
"""

# ruff: noqa: E501  — the page below is an inline HTML template.
from __future__ import annotations

import collections
import html
import json
import sys
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from markdown_it import MarkdownIt

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import rewrite_acceptance as sets  # noqa: E402

PORT = 18771
_MD = MarkdownIt("commonmark", {"html": False, "breaks": True}).enable(["table"])


def section(rows: list[dict], sha256: str, title: str, note: str) -> str:
    phrases = collections.Counter(r["followup"] for r in rows)
    firsts = len({r["first_query"] for r in rows})
    head = (f"<h2>{html.escape(title)}</h2><p>{note}</p>"
            f"<p class='meta'>스레드 {len(rows)}건 · 서로 다른 첫 질문 {firsts}개 · sha256 <code>{sha256}</code></p>"
            "<table><tr><th>이어 묻기 문장</th><th>건수</th></tr>"
            + "".join(f"<tr><td>{html.escape(k)}</td><td>{v}</td></tr>" for k, v in phrases.most_common())
            + "</table>")
    body = []
    for r in rows:
        body.append(
            f"<details><summary><code>{html.escape(r['id'])}</code> — {html.escape(r['followup'])}</summary>"
            f"<p><b>첫 질문</b> {html.escape(r['first_query'])}</p>"
            f"<div class='ans'>{_MD.render(r['first_answer'] or '')}</div>"
            "<details><summary>재작성기에 전달되는 첫 답</summary>"
            f"<div class='ans'>{_MD.render(sets.history_of(r)[1]['content'])}</div></details></details>")
    return head + "".join(body)


PAGE = """<!doctype html><html lang="ko"><head><meta charset="utf-8"><title>H1/H2 세트 확인</title>
<style>body{{font-family:system-ui,sans-serif;max-width:980px;margin:2em auto;line-height:1.55;padding:0 1em}}
table{{border-collapse:collapse;margin:.5em 0}}td,th{{border:1px solid #ccc;padding:.25em .6em}}
details{{border-bottom:1px solid #eee;padding:.3em 0}}.ans{{background:#f7f7f7;padding:.4em 1em;font-size:.92em}}
.meta{{color:#555}}.box{{border:2px solid #444;padding:1em;margin:1.5em 0;background:#fffbe8}}
button{{font-size:1.05em;padding:.5em 1.2em;margin-right:.8em}}#done{{font-weight:bold;color:#060}}</style></head><body>
<h1>재작성 수용 SPEC — H1/H2 세트 확인 (U1)</h1>
<p>SPEC §3.2 의 규칙으로 결정적으로 만든 세트입니다. 손으로 고른 항목은 없습니다. 세트가 SPEC 의 설명대로인지 확인해 주세요.
확인하면 아래 sha256 으로 얼리고, 그 뒤에 재작성 본문을 녹화합니다.</p>
<div class="box"><h3>확인할 것 두 가지</h3>
<ol><li><b>SPEC 의 개수 서술 오류.</b> SPEC 은 H2 를 "33 questions" 로 적었지만, 같은 규칙(30자 이하 Pack A 질문 전부)으로 세면 <b>34개</b>입니다.
규칙이 정본이므로 세트는 34건입니다. 승인된 SPEC 본문은 고치지 않고 U1 보고에 정정으로 적습니다.</li>
<li><b>"그 부분을 더 자세히 설명해 주세요." 의 지시 대상.</b> H1 의 첫 답은 부분이 셋인 답이라, 이 문장은 어느 부분을 가리키는지 정해지지 않습니다.
라벨의 '지시 대상' 축을 이 문장에서 어떻게 볼지 골라 주세요.
<p><label><input type="radio" name="ambig" value="any_named_part"> 첫 답에 있는 부분 하나를 이름으로 채웠거나, 지어내지 않고 모호한 채로 두면 유효</label><br>
<label><input type="radio" name="ambig" value="not_applicable"> 이 문장의 스레드는 '지시 대상' 축을 판정하지 않음(나머지 세 축만)</label><br>
<label><input type="radio" name="ambig" value="target_part_only"> 항목의 원래 부분(n)을 채웠을 때만 유효</label></p></li></ol>
<p>메모(선택): <input id="memo" size="70"></p>
<button onclick="send('confirmed')">세트 확인 — 얼린다</button><button onclick="send('rebuild')">다시 만들기</button> <span id="done"></span></div>
{sections}
<script>
const sha256 = {hashes};
async function send(decision){{
  const ambig=document.querySelector('input[name=ambig]:checked')?.value;
  if(decision==='confirmed' && !ambig){{
    document.getElementById('done').textContent='지시 대상 판정 방식을 선택해 주세요.';
    return;
  }}
  const r=await fetch('/decide',{{method:'POST',headers:{{'Content-Type':'application/json'}},
    body:JSON.stringify({{decision,ambig,sha256,memo:document.getElementById('memo').value}})}});
  document.getElementById('done').textContent=r.ok?('기록됨: '+decision):
    (r.status===409?'세트가 바뀌었거나 작업 중입니다. 화면을 새로 고쳐 주세요.':'저장 실패');
}}
</script></body></html>"""


def save_decision(data: dict) -> None:
    if not isinstance(data, dict):
        raise ValueError("Invalid decision")
    decision, ambig, memo = data.get("decision"), data.get("ambig"), data.get("memo", "")
    if (decision not in ("confirmed", "rebuild") or not isinstance(memo, str)
            or (decision == "confirmed" and ambig not in sets.REFERENT_RULES)):
        raise ValueError("Invalid decision")
    with sets.output_lock():
        snapshot = sets.set_snapshot()
        hashes = sets.set_hashes(snapshot)
        if data.get("sha256") != hashes:
            raise ValueError("The displayed sets have changed")
        for name, raw in snapshot.items():
            sets.check_set(name, json.loads(raw))
        record = {"decision": decision, "ambig": ambig if decision == "confirmed" else None, "memo": memo,
                  "at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "sha256": hashes}
        sets.write_atomic(sets._out("sets-confirmation.json"), json.dumps(record, ensure_ascii=False, indent=1))


class H(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/":
            self.send_error(404)
            return
        try:
            snapshot = sets.set_snapshot()
            hashes = sets.set_hashes(snapshot)
            h1 = section(json.loads(snapshot["h1"]), hashes["h1"], "H1 — 복합 질문 회차 3–9 의 이어 묻기",
                         "F34 와 같은 복합 질문에서 나왔고, 첫 답만 다릅니다.")
            h2 = section(json.loads(snapshot["h2"]), hashes["h2"], "H2 — 30자 이하 Pack A 질문",
                         "처음 보는 첫 질문입니다. 선택 단계(A)에만 씁니다.")
        except (OSError, ValueError):
            self.send_error(409, "Cannot read the current sets")
            return
        body = PAGE.format(hashes=json.dumps(hashes), sections=h1 + h2).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if self.path != "/decide":
            self.send_error(404)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if self.headers.get_content_type() != "application/json" or not 0 < length <= 8192:
                raise ValueError("Invalid request")
            data = json.loads(self.rfile.read(length))
        except ValueError:
            self.send_error(400)
            return
        try:
            save_decision(data)
        except (OSError, ValueError):
            self.send_error(409, "Cannot save the set decision")
            return
        self.send_response(200)
        self.end_headers()

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
