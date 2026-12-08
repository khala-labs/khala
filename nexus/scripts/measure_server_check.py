"""Check the measurement server and bridge without generating an answer."""

import json
import os
from urllib.error import HTTPError
from urllib.request import Request, urlopen


def check_status(status: dict, tenant: str) -> None:
    data = status["data"]
    if data.get("db_connected") is not True or data.get("embedding_backend_connected") is not True:
        raise ValueError("The database or embedding backend is unavailable")
    if not any(row["tenant"] == tenant and row["active"] > 0 for row in data.get("embedding_coverage", [])):
        raise ValueError(f"The evaluation corpus has no active chunks: {tenant}")


def check_bridge(url: str, token: str) -> None:
    # The bridge validates placement after authentication and before starting Claude.
    request = Request(url.rstrip("/") + "/v1/generate", data=b'{"system_placement":"probe"}',
                      headers={"Content-Type": "application/json", "X-Bridge-Token": token})
    try:
        with urlopen(request, timeout=5):
            pass
    except HTTPError as exc:
        with exc:
            if exc.code == 400 and json.load(exc).get("error", "").startswith("system_placement "):
                return
        raise
    raise ValueError("The bridge did not return the expected validation error")


def main() -> None:
    from nexus.api import _auth_config
    from nexus.auth.principal import resolve_principal
    from nexus.providers.llm import _DEFAULT_BRIDGE_URL
    from scripts.followup_measure import TENANT

    auth = _auth_config()
    auth.validate_startup()
    principal = resolve_principal(os.environ["NEXUS_DEV_TOKEN"], auth.principals)
    if (principal is None or principal.name != "local-dev" or not principal.owner
            or principal.llm_provider != "claude-code" or TENANT not in principal.read_scope):
        raise ValueError("The evaluation principal needs the keyless backend and access to the evaluation corpus")

    with urlopen("http://localhost:8000/status", timeout=12) as response:
        if response.status != 200:
            raise ValueError("The measurement status endpoint did not return HTTP 200")
        check_status(json.load(response), TENANT)
    check_bridge(os.environ.get("NEXUS_LLM_BRIDGE_URL") or _DEFAULT_BRIDGE_URL,
                 os.environ.get("NEXUS_LLM_BRIDGE_TOKEN", ""))


if __name__ == "__main__":
    main()
