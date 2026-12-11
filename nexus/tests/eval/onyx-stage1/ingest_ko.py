"""Ingest the ko-k8s pack into the local stack through POST /onyx-api/ingestion.
Usage: python ingest_ko.py <corpus_docs_dir> <out.json>
Document id = path relative to the corpus root (the same id the labels use as gold)."""

import json
import re
import sys
import time
from pathlib import Path

import onyx_client as o


def main():
    root, out = Path(sys.argv[1]), Path(sys.argv[2])
    c = o.Client()
    assert c.login() in (200, 204)
    rows, t0 = [], time.time()
    for f in sorted(root.rglob("*.md")):
        rel = f.relative_to(root).as_posix()
        text = f.read_text(encoding="utf-8")
        m = re.search(r"^#\s+(.+)$", text, re.M)
        title = m.group(1).strip() if m else f.stem
        body = {"document": {"id": rel, "semantic_identifier": title, "source": "ingestion_api",
                             "sections": [{"text": text, "link": None}], "metadata": {}}}
        t = time.time()
        st, res = c.call("POST", "/onyx-api/ingestion", body, timeout=600)
        rows.append({"doc": rel, "status": st, "secs": round(time.time() - t, 2),
                     "err": None if st == 200 else str(res)[:300]})
        if st != 200 and len([r for r in rows if r["status"] != 200]) >= 3:
            break
    summary = {"docs": len(rows), "ok": sum(r["status"] == 200 for r in rows), "secs": round(time.time() - t0, 1)}
    out.write_text(json.dumps({"summary": summary, "rows": rows}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summary))
    for r in rows:
        if r["err"]:
            print(r["doc"], r["status"], r["err"][:200])


if __name__ == "__main__":
    main()
