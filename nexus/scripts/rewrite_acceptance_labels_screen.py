"""재작성 수용 라벨 확인 화면 (SPEC-nexus-rewrite-acceptance §3.4, U2) — http://127.0.0.1:18772

얼린 초안을 네 축 체크로 미리 채워 보여 준다. owner 가 고치고 페이지 단위로 확인하면 `labels.json` 에
쌓이고, 전부 확인한 뒤 "라벨 얼리기" 를 누르면 `labels-confirmation.json` 에 sha256 이 남는다.
**후보 규칙의 판정은 계산하지도 보여 주지도 않는다.**
"""

from __future__ import annotations

import html
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from markdown_it import MarkdownIt

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import rewrite_acceptance as RA  # noqa: E402
from scripts import rewrite_acceptance_labels as L  # noqa: E402

PORT = 18772
PAGE_SIZE = 20
_MD = MarkdownIt("commonmark", {"html": False, "breaks": True}).enable(["table"])

STYLE = """body{font-family:system-ui,'Malgun Gothic',sans-serif;max-width:1100px;margin:1.5em auto;line-height:1.5}
.row{border:1px solid #ccc;border-radius:6px;padding:.7em 1em;margin:.8em 0}
.row.done{border-color:#3a7}.rw{font-size:1.1em;background:#f4f4f4;padding:.4em .6em;border-radius:4px;
white-space:pre-wrap}.meta{color:#666;font-size:.9em}.axes label{margin-right:1.4em}.ans{border-left:3px solid #ddd;
padding-left:.8em;font-size:.92em}.note{color:#555;font-size:.9em}button{font-size:1em;padding:.4em 1em}
nav a{margin-right:.5em}.bad{color:#b00;font-weight:bold}"""


def state() -> tuple[list[dict], dict, dict[str, dict], dict]:
    drafts, meta = L.frozen_draft()
    # 초안이 무효로 보거나 초안이 없는 항목을 앞에 둔다 — 어느 범위로 확인하든 이것들은 본다.
    drafts = sorted(drafts, key=lambda d: bool(d["draft"]) and all(d["draft"].values()))
    sets_snapshot, approval = RA.approved_snapshot()
    threads = {name: RA.check_set(name, json.loads(sets_snapshot[name])) for name in RA.SETS}
    return drafts, threads, L.owner_labels(), approval


def row_html(d: dict, thread: dict, saved: dict | None, rule: str) -> str:
    axes = saved["axes"] if saved else (d["draft"] or {})
    checks = "".join(
        f"<label><input type='checkbox' data-axis='{a}' {'checked' if axes.get(a, False) else ''}> "
        f"{L.AXIS_TEXT[a]}</label>" for a in L.AXES)
    draft_text = (" · ".join(f"{L.AXIS_TEXT[a]} {'유효' if d['draft'][a] else '<span class=bad>무효</span>'}"
                             for a in L.AXES) if d["draft"] else "<span class=bad>초안 없음 — 직접 정해 주세요</span>")
    history = RA.history_of(thread)
    return (f"<div class='row{' done' if saved else ''}' data-key='{html.escape(d['key'])}'>"
            f"<div class='meta'><code>{html.escape(d['key'])}</code> · 회차 {', '.join(map(str, d['runs']))}"
            f"{' · 확인함' if saved else ''}</div>"
            f"<p><b>이어 묻기</b> {html.escape(thread['followup'])}<br>"
            f"<b>지시 대상의 기준</b> {html.escape(L.referent_target(thread, rule))}</p>"
            f"<div class='rw'>{html.escape(d['candidate'])}</div>"
            f"<p class='axes'>{checks}</p>"
            f"<p class='note'>초안: {draft_text} — {html.escape(d.get('note') or '')}</p>"
            f"<details><summary>첫 질문 · 재작성기가 받은 첫 답</summary><p><b>첫 질문</b><br>"
            f"{html.escape(history[0]['content']).replace(chr(10), '<br>')}</p>"
            f"<div class='ans'>{_MD.render(history[1]['content'])}</div></details></div>")


def page_html(page: int) -> str:
    drafts, threads, labels, approval = state()
    pages = max(1, -(-len(drafts) // PAGE_SIZE))
    page = min(max(page, 0), pages - 1)
    chunk = drafts[page * PAGE_SIZE:(page + 1) * PAGE_SIZE]
    frozen = RA._out(L.CONFIRMATION).exists()
    nav = "".join(
        f"<a href='/?page={p}'>{'<b>' if p == page else ''}{p + 1}"
        f"{'✓' if all(x['key'] in labels for x in drafts[p * PAGE_SIZE:(p + 1) * PAGE_SIZE]) else ''}"
        f"{'</b>' if p == page else ''}</a>" for p in range(pages))
    first_open = next((i // PAGE_SIZE for i, x in enumerate(drafts) if x["key"] not in labels), None)
    rows = "".join(row_html(d, threads[d["set"]][d["id"]], labels.get(d["key"]), approval["ambig"]) for d in chunk)
    help_text = ("<ul><li><b>지시 대상</b> — 위의 '지시 대상의 기준'대로 가리키는가.</li>"
                 "<li><b>의도 유지</b> — 그 대상을 더 자세히 알고 싶다는 의도가 남아 있는가. "
                 "다른 질문이 되거나 세부 하나로 좁아지면 무효.</li>"
                 "<li><b>허용 변형만</b> — 지시어·주제어 채우기, 검색과 무관한 요청 빼기, 앞 턴 정보 채우기, "
                 "소스 범위 빼기만 했는가. 첫 질문·첫 답에 없는 말을 더하면 무효.</li>"
                 "<li><b>설명 없음</b> — 해설·분석·접두어·따옴표가 섞이지 않았는가.</li></ul>")
    freeze_off = "disabled" if frozen or len(labels) < len(drafts) else ""
    return f"""<!doctype html><html lang="ko"><head><meta charset="utf-8"><title>재작성 라벨 확인</title>
<style>{STYLE}</style></head><body>
<h1>재작성 수용 SPEC — 라벨 확인 (U2)</h1>
<p>체크는 유효, 빈칸은 무효입니다. 초안으로 미리 채워 두었으니 틀린 축만 고친 뒤 "이 페이지 확인"을 눌러 주세요.
후보 규칙의 판정은 이 화면에 없습니다.</p>{help_text}
<p class='meta'>확인 {len(labels)} / {len(drafts)}건 · 페이지 {page + 1} / {pages}
{'' if first_open is None else f" · <a href='/?page={first_open}'>확인하지 않은 첫 페이지로</a>"}
{' · <b>얼림</b>' if frozen else ''}</p><nav>{nav}</nav>
{rows}
<p><button id='save' onclick='save()' {'disabled' if frozen else ''}>이 페이지 확인</button> <span id='msg'></span></p>
<p><button onclick='freeze()' {freeze_off}>라벨 얼리기 (전부 확인한 뒤)</button></p>
<script>
async function post(url, body){{
  const r=await fetch(url,{{method:'POST',headers:{{'Content-Type':'application/json'}},body:JSON.stringify(body)}});
  return [r.ok, await r.text()];
}}
async function save(){{
  const items=[...document.querySelectorAll('.row')].map(row=>({{key:row.dataset.key,
    axes:Object.fromEntries([...row.querySelectorAll('input[data-axis]')].map(i=>[i.dataset.axis,i.checked]))}}));
  const [ok,text]=await post('/save',{{items}});
  document.getElementById('msg').textContent=ok?('저장됨: '+text+'건 확인'):('저장 실패: '+text);
  if(ok){{ const next={page + 1 if page + 1 < pages else page}; setTimeout(()=>location.href='/?page='+next,400); }}
}}
async function freeze(){{
  const [ok,text]=await post('/freeze',{{}});
  document.getElementById('msg').textContent=ok?('얼림: '+text):('얼리기 실패: '+text);
}}
</script></body></html>"""


class H(BaseHTTPRequestHandler):
    def do_GET(self):
        url = urlparse(self.path)
        if url.path != "/":
            self.send_error(404)
            return
        try:
            page = int(parse_qs(url.query).get("page", ["0"])[0])
            body = page_html(page).encode("utf-8")
        except (OSError, ValueError) as exc:
            self.send_error(409, str(exc)[:200].encode("ascii", "replace").decode())
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _reply(self, status: int, text: str) -> None:
        body = text.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if self.path not in ("/save", "/freeze"):
            self.send_error(404)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if self.headers.get_content_type() != "application/json" or not 0 < length <= 65536:
                raise ValueError("잘못된 요청입니다.")
            data = json.loads(self.rfile.read(length))
            if self.path == "/save":
                items = data.get("items") if isinstance(data, dict) else None
                if not isinstance(items, list) or not 0 < len(items) <= PAGE_SIZE:
                    raise ValueError("잘못된 요청입니다.")
                self._reply(200, str(L.save_owner_labels(items)))
            else:
                record = L.freeze_labels()
                self._reply(200, f"{record['count']}건, 초안에서 바꾼 것 {record['changed_from_draft']}건, "
                                 f"sha256 {record['labels_sha256']}")
        except (OSError, ValueError) as exc:
            self._reply(409, str(exc))

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    print(f"라벨 확인 화면: http://127.0.0.1:{PORT}")
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
