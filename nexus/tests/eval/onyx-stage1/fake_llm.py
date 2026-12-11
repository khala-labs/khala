"""Local stand-in for an OpenAI-compatible chat model, for the evidence parity check (ADR-0014 measurement 2).

It records every request body Onyx sends (the exact model input) to a JSONL file and answers with fixed text:
- a request that offers tools and has no tool result yet: one document search with the user question, through an
  execute_code program when code mode offers it, otherwise through the internal_search tool;
- any other request: a short fixed answer.
Run it as a container on the Onyx compose network with no published port; nothing leaves the machine.
Usage: python fake_llm.py <port> <requests.jsonl>
"""

import json
import sys
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT, LOG = int(sys.argv[1]), sys.argv[2]
LOCK = threading.Lock()


def last_user_text(messages):
    for m in reversed(messages):
        if m.get("role") == "user":
            c = m.get("content")
            if isinstance(c, list):
                return " ".join(p.get("text", "") for p in c if isinstance(p, dict))
            return c or ""
    return ""


def search_call(body):
    tools = body.get("tools") or []
    if not tools or any(m.get("role") == "tool" for m in body.get("messages", [])):
        return None
    names = [t.get("function", {}).get("name", "") for t in tools]
    q = last_user_text(body.get("messages", []))
    # Code mode (the shipped default): document search exists only as a function inside execute_code programs.
    if "execute_code" in names:
        code = f"r = await tools.internal_search(queries=[{json.dumps(q, ensure_ascii=False)}])\nr"
        return {"name": "execute_code", "arguments": json.dumps({"code": code}, ensure_ascii=False), "offered": names}
    pick = next((t for t in tools if t.get("function", {}).get("name") == "internal_search"), None)
    if pick is None:
        return None
    fn = pick["function"]
    args = {}
    props = (fn.get("parameters") or {}).get("properties", {})
    for k in (fn.get("parameters") or {}).get("required", list(props)):
        typ = props.get(k, {}).get("type")
        args[k] = [q] if typ == "array" else q
    return {"name": fn["name"], "arguments": json.dumps(args, ensure_ascii=False), "offered": names}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        self._json({"object": "list", "data": [{"id": "placeholder", "object": "model"}]})

    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        try:
            body = json.loads(raw)
        except ValueError:
            body = {"_raw": raw.decode("utf-8", "replace")}
        call = search_call(body) if isinstance(body, dict) else None
        with LOCK, open(LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps({"t": time.time(), "path": self.path, "body": body,
                                "replied_tool_call": call}, ensure_ascii=False) + "\n")
        cid, now = "chatcmpl-" + uuid.uuid4().hex[:12], int(time.time())
        if call:
            tc = {"id": "call_" + uuid.uuid4().hex[:8], "type": "function",
                  "function": {"name": call["name"], "arguments": call["arguments"]}}
            msg, finish = {"role": "assistant", "content": None, "tool_calls": [tc]}, "tool_calls"
        else:
            msg, finish = {"role": "assistant", "content": "Fixed answer from the local stand-in model [1]."}, "stop"
        if body.get("stream"):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            delta = dict(msg)
            if "tool_calls" in delta:
                delta["tool_calls"] = [dict(delta["tool_calls"][0], index=0)]
            for d, fr in ((delta, None), ({}, finish)):
                chunk = {"id": cid, "object": "chat.completion.chunk", "created": now, "model": "placeholder",
                         "choices": [{"index": 0, "delta": d, "finish_reason": fr}]}
                self.wfile.write(b"data: " + json.dumps(chunk).encode() + b"\n\n")
            usage = {"id": cid, "object": "chat.completion.chunk", "created": now, "model": "placeholder",
                     "choices": [], "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}}
            self.wfile.write(b"data: " + json.dumps(usage).encode() + b"\n\ndata: [DONE]\n\n")
            return
        self._json({"id": cid, "object": "chat.completion", "created": now, "model": "placeholder",
                    "choices": [{"index": 0, "message": msg, "finish_reason": finish}],
                    "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}})

    def _json(self, obj):
        b = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)


ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()
