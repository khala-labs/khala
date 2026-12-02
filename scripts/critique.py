#!/usr/bin/env python
"""Run Arbiter's critique on one SPEC or ADR in this repository's ledger — the step before approve.

    PYTHONPATH=../arbiter/src python -X utf8 scripts/critique.py <artifact-id>

It writes `records/.reviews/<id>.md` and sets the artifact to `in_review`. Then write
`records/.reviews/dispositions-<id>.json` — a JSON list of
`{"issue_id", "disposition", "reason"}` — and run `scripts/approve.py <id>`.

The critic is the keyless `claude-code` backend, so a run costs nothing. It uses the same ledger
guard as `approve.py`: the ledger is always `<repo>/records`, and the script refuses to run if a
ledger directory is missing, so it can never open an empty ledger somewhere else.
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from approve import RECORDS, ApproveError, check_ledger  # noqa: E402


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("artifact_id")
    args = ap.parse_args(argv)
    try:
        check_ledger(RECORDS)
    except ApproveError as e:
        print(f"✗ {e}")
        return 1
    from khala.arbiter.critique import critique, make_critic
    from khala.arbiter.ledger import Ledger

    ledger = Ledger(RECORDS, _utc_now)
    issues = critique(ledger, args.artifact_id, make_critic("claude-code"), _utc_now)
    for i in issues:
        d = getattr(i, "__dict__", i)
        head = f"{d.get('issue_id')} [{d.get('severity')}] {d.get('category')}"
        print(f"{head}: {d.get('description')}")
    print(f"✓ {len(issues)} issues → records/.reviews/{args.artifact_id}.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
