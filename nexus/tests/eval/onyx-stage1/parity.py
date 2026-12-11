"""Evidence parity (ADR-0014 measurement 2): is the tool result in the non-streaming chat response the same text
the model received? Questions: the first two answerable queries of each stratum in the ko labels (10 in all).

Run with fake_llm.py serving as the chat model. For each question it sends one non-streaming chat, then reads the
model requests logged during that chat and compares, per tool call:
- exact: tool message content sent to the model == tool_result in the response;
- doc ids: documents named in the response (tool_calls[].search_docs, top_documents) vs documents the model saw.
Usage: python parity.py <labels.yaml> <requests.jsonl> <out.json>
"""

import json
import sys
import time
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import onyx_client as o  # noqa: E402


def pick_questions(labels):
    seen, out = {}, []
    for q in yaml.safe_load(Path(labels).read_text(encoding="utf-8"))["queries"]:
        if not q.get("answerable"):
            continue
        n = seen.get(q["stratum"], 0)
        if n < 2:
            seen[q["stratum"]] = n + 1
            out.append(q)
    return out


def read_requests(path, start):
    lines = Path(path).read_text(encoding="utf-8").splitlines() if Path(path).exists() else []
    return [json.loads(x) for x in lines[start:]], len(lines)


def tool_messages(req):
    return [m for m in req["body"].get("messages", []) if m.get("role") == "tool"]


def text_of(content):
    if isinstance(content, list):
        return "".join(p.get("text", "") for p in content if isinstance(p, dict))
    return content or ""


def main():
    labels, log, out = sys.argv[1], sys.argv[2], Path(sys.argv[3])
    c = o.Client()
    assert c.login() in (200, 204)
    _, start = read_requests(log, 0)
    rows = []
    for q in pick_questions(labels):
        t = time.time()
        st, res = c.call("POST", "/chat/send-chat-message",
                         {"message": q["query"], "stream": False, "chat_session_info": {}}, timeout=300)
        time.sleep(1)
        reqs, start2 = read_requests(log, start)
        start = start2
        final = [r for r in reqs if tool_messages(r)]
        seen_by_model = [text_of(m.get("content")) for m in tool_messages(final[-1])] if final else []
        calls = res.get("tool_calls", []) if isinstance(res, dict) else []
        in_response = [tc.get("tool_result", "") for tc in calls]
        resp_docs = sorted({d.get("document_id") for tc in calls for d in (tc.get("search_docs") or [])})
        top = (res.get("top_documents") or []) if isinstance(res, dict) else []
        top_docs = sorted({d.get("document_id") for d in top})
        model_text = "\n".join(seen_by_model)
        rows.append({
            "id": q["id"], "stratum": q["stratum"], "status": st, "secs": round(time.time() - t, 1),
            "model_requests": len(reqs), "tool_calls": [tc.get("tool_name") for tc in calls],
            "exact_match": bool(calls) and len(in_response) == len(seen_by_model)
            and all(a == b for a, b in zip(in_response, seen_by_model)),
            "len_response": [len(x) for x in in_response], "len_model": [len(x) for x in seen_by_model],
            "response_search_docs": resp_docs, "top_documents": top_docs,
            "titles_in_model_text": model_text.count("'title': "),
            "error": None if st == 200 else str(res)[:300],
            "response": res if isinstance(res, dict) else None,
            "model_tool_messages": seen_by_model,
        })
        print(q["id"], st, rows[-1]["exact_match"], rows[-1]["len_response"], rows[-1]["len_model"],
              len(resp_docs), len(top_docs))
    summary = {"questions": len(rows), "ok": sum(r["status"] == 200 for r in rows),
               "exact_match": sum(r["exact_match"] for r in rows),
               "with_search_docs": sum(bool(r["response_search_docs"]) for r in rows),
               "with_top_documents": sum(bool(r["top_documents"]) for r in rows)}
    out.write_text(json.dumps({"summary": summary, "rows": rows}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
