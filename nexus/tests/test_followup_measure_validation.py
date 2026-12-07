import json
from io import BytesIO
from types import SimpleNamespace
from urllib.error import HTTPError

import pytest

from scripts import followup_measure as measure
from scripts import measure_server_check as server


def write_rows(path, rows):
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")


def test_judge_rejects_incomplete_duplicate_or_failed_arm(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(measure, "OUT", tmp_path)
    items = [{"id": "q", "must": [["answer"]], "missing": [0]}]
    (tmp_path / "items.json").write_text(json.dumps(items), encoding="utf-8")
    for arm in ("full", "relaxed", "standalone"):
        rows = [{"arm": arm, "run": run, "id": "q", "status": 200, "llm_failed": False, "answer": "answer",
                 "abstained": False, "format": {}, "n_citations": 1, "unverified_citations": 0}
                for run in range(measure.RUNS)]
        write_rows(tmp_path / f"record-{arm}.jsonl", rows)
    path = tmp_path / "record-standalone.jsonl"
    for bad in (rows[:-1], [*rows[:-1], rows[0]], [*rows[:-1], dict(rows[-1], llm_failed=True)],
                [*rows[:-1], dict(rows[-1], arm="full")]):
        write_rows(path, bad)
        with pytest.raises(ValueError, match="standalone"):
            measure.judge(SimpleNamespace(experiment="rewrite-length"))
        assert not (tmp_path / "report.json").exists()
    path.unlink()
    with pytest.raises(ValueError, match="standalone"):
        measure.judge(SimpleNamespace(experiment="rewrite-length"))

    write_rows(path, rows)
    assert measure.judge(SimpleNamespace(experiment="rewrite-length")) == 0
    report = json.loads(capsys.readouterr().out)
    assert set(report["arms"]) == {"full", "relaxed", "standalone"}
    assert report["arms"]["full"]["recovery_mean"] == 1.0


def test_readiness_requires_the_database_embedding_backend_and_target_corpus():
    ready = {"db_connected": True, "embedding_backend_connected": True,
             "embedding_coverage": [{"tenant": "eval", "active": 1}]}
    server.check_status({"data": ready}, "eval")
    for key in ("db_connected", "embedding_backend_connected"):
        with pytest.raises(ValueError, match="unavailable"):
            server.check_status({"data": dict(ready, **{key: False})}, "eval")
    with pytest.raises(ValueError, match="no active chunks"):
        server.check_status({"data": ready}, "wrong-corpus")


@pytest.mark.parametrize(("code", "error", "ready"), [
    (400, "system_placement must be valid", True),
    (400, "malformed or non-UTF-8 JSON body", False),
    (403, "forbidden", False),
    (404, "not found", False),
])
def test_readiness_requires_the_authenticated_bridge_validation_response(monkeypatch, code, error, ready):
    def request(req, timeout):
        assert req.full_url == "http://bridge/v1/generate"
        assert req.get_header("X-bridge-token") == "local-token"
        assert json.loads(req.data) == {"system_placement": "probe"}
        raise HTTPError(req.full_url, code, error, {}, BytesIO(json.dumps({"error": error}).encode()))

    monkeypatch.setattr(server, "urlopen", request)
    if ready:
        server.check_bridge("http://bridge", "local-token")
    else:
        with pytest.raises(HTTPError):
            server.check_bridge("http://bridge", "local-token")
