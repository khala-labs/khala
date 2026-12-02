"""재작성 수용 SPEC U1 — H1/H2 세트 확인 화면 (127.0.0.1:18771).

세트 요약과 스레드 전부를 보여 주고, 소유자의 확인(또는 다시 만들기)과 해석 선택을 로컬 파일에 적는다.
"""

# ruff: noqa: E501  — the page below is an inline HTML template.
from __future__ import annotations

import collections
import hashlib
import html
import json
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from markdown_it import MarkdownIt

KHALA = Path(__file__).resolve().parents[2]
DIR = KHALA / "nexus" / "tests" / "eval" / "local" / "rewrite-acceptance"
OUT = DIR / "sets-confirmation.json"
PORT = 18771
_MD = MarkdownIt("commonmark", {"html": False, "breaks": True}).enable(["table"])


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def section(name: str, title: str, note: str) -> str:
    p = DIR / f"set-{name}.json"
    rows = json.loads(p.read_text(encoding="utf-8"))
    phrases = collections.Counter(r["followup"] for r in rows)
    firsts = len({r["first_query"] for r in rows})
    head = (f"<h2>{html.escape(title)}</h2><p>{note}</p>"
            f"<p class='meta'>스레드 {len(rows)}건 · 서로 다른 첫 질문 {firsts}개 · sha256 <code>{_sha(p)}</code></p>"
            "<table><tr><th>이어 묻기 문장</th><th>건수</th></tr>"
            + "".join(f"<tr><td>{html.escape(k)}</td><td>{v}</td></tr>" for k, v in phrases.most_common())
            + "</table>")
    body = []
    for r in rows:
        body.append(
            f"<details><summary><code>{html.escape(r['id'])}</code> — {html.escape(r['followup'])}</summary>"
            f"<p><b>첫 질문</b> {html.escape(r['first_query'])}</p>"
            f"<div class='ans'>{_MD.render(r['first_answer'] or '')}</div></details>")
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
<p><label><input type="radio" name="ambig" value="any_named_part" checked> 첫 답에 있는 부분 하나를 이름으로 채웠거나, 지어내지 않고 모호한 채로 두면 유효</label><br>
<label><input type="radio" name="ambig" value="not_applicable"> 이 문장의 스레드는 '지시 대상' 축을 판정하지 않음(나머지 세 축만)</label><br>
<label><input type="radio" name="ambig" value="target_part_only"> 항목의 원래 부분(n)을 채웠을 때만 유효</label></p></li></ol>
<p>메모(선택): <input id="memo" size="70"></p>
<button onclick="send('confirmed')">세트 확인 — 얼린다</button><button onclick="send('rebuild')">다시 만들기</button> <span id="done"></span></div>
{sections}
<script>
async function send(decision){{
  const ambig=document.querySelector('input[name=ambig]:checked').value;
  const r=await fetch('/decide',{{method:'POST',headers:{{'Content-Type':'application/json'}},
    body:JSON.stringify({{decision,ambig,memo:document.getElementById('memo').value}})}});
  document.getElementById('done').textContent=r.ok?('기록됨: '+decision):'실패';
}}
</script></body></html>"""


class H(BaseHTTPRequestHandler):
    def do_GET(self):
        body = PAGE.format(sections=section("h1", "H1 — 복합 질문 회차 3–9 의 이어 묻기",
                                            "F34 와 같은 복합 질문에서 나왔고, 첫 답만 다릅니다. 13개 중 회차 3–9 에서 빠진 사실이 있는 것은 10개입니다.")
                           + section("h2", "H2 — 30자 이하 Pack A 질문", "처음 보는 첫 질문입니다. 선택 단계(A)에만 씁니다.")
                           ).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        data = json.loads(self.rfile.read(int(self.headers["Content-Length"])) or b"{}")
        data["at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        data["sha256"] = {n: _sha(DIR / f"set-{n}.json") for n in ("f34", "h1", "h2")}
        OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        self.send_response(200)
        self.end_headers()

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
