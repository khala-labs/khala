"""Minimal client for the local stage-1 Onyx stack. Credentials come from .test-user.json (generated,
local only) and are never printed."""

import http.cookiejar
import json
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

BASE = "http://127.0.0.1:18080"
HERE = Path(__file__).resolve().parent


class Client:
    def __init__(self, base: str = BASE):
        self.base = base
        self.jar = http.cookiejar.CookieJar()
        self.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))

    def call(self, method, path, body=None, form=False, timeout=300):
        data, headers = None, {}
        if body is not None:
            if form:
                data = urllib.parse.urlencode(body).encode()
                headers["Content-Type"] = "application/x-www-form-urlencoded"
            else:
                data = json.dumps(body).encode()
                headers["Content-Type"] = "application/json"
        req = urllib.request.Request(self.base + path, data=data, method=method, headers=headers)
        try:
            with self.op.open(req, timeout=timeout) as r:
                raw = r.read()
                return r.status, (json.loads(raw) if raw[:1] in (b"{", b"[") else raw.decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode("utf-8", "replace")[:800]

    def login(self):
        c = json.loads((HERE / ".test-user.json").read_text())
        st, _ = self.call("POST", "/auth/login", {"username": c["email"], "password": c["password"]}, form=True)
        return st


def register():
    c = json.loads((HERE / ".test-user.json").read_text())
    return Client().call("POST", "/auth/register", c)[0]
