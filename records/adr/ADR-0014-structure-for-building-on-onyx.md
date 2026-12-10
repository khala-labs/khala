---
id: ADR-0014
type: adr
title: Structure for building on Onyx while absorbing upstream changes
status: proposed
date: '2026-12-10'
tags:
- ecosystem
- strategy
- retrieval
- licensing
- governance
linked_adrs:
- ADR-0008
- ADR-0013
---

# Structure for building on Onyx while absorbing upstream changes

## Status

Proposed. Follows ADR-0013 (pivot to enhancing Onyx), which left the form of the work open; this record proposes that form.

## Date

2026-12-10

## Context

ADR-0013 and the owner fix the following premises: Onyx provides search, ingestion, and UI, while Khala's trust layer moves onto Onyx. That trust layer covers governance (tenant and clearance isolation, quarantine, supersession, active-documents-only), answer verification (citation, number, staleness), and evaluation. Any capability that lives in Onyx's `ee/` directory is implemented by Khala under MIT in a clean room; `ee/` code is never copied or patched.

Onyx changes rapidly. Between `27e26de` (2026-08-01) and `main` on 2026-12-10, upstream accumulated 3,258 commits, removed its previous index backend, and restructured `chat/`. Over the preceding 90 days, commit volume varied sharply across the tree:

| Path | 90-day commits |
| --- | ---: |
| `document_index/factory.py` | 2 |
| `context/search/retrieval/search_runner.py` | 4 |
| `document_index/interfaces.py` | 7 |
| `chat/citation_processor.py` | 8 |
| `context/search/pipeline.py` | 9 |
| `document_index/opensearch/search.py` | 14 |
| `access/access.py` | 15 |
| `chat/execution.py` | 53 |
| `backend/alembic/versions` | 165 |
| `chat/` | 217 |

Several upstream properties constrain where governance can live:

- Standard Onyx images load EE code. The official MIT mirror `onyx-foss` is produced by `backend/scripts/make_foss_repo.sh`, which strips `backend/ee` from history with `git filter-repo` and force-pushes; it intentionally keeps `web/src/app/ee`.
- `access/access.py::censor_chunks_for_user` is an EE dispatch point (`fetch_ee_implementation_or_noop`) that is a no-op in CE, did not exist at `27e26de`, and is not called by every read path.
- `search_runner.py:178-179` reads by document ID with `access_control_list=None`.
- `db/feedback.py:138-143` propagates Onyx's `hidden` flag to the search index asynchronously through a background sync.
- `access.py:100` in the MIT version wipes user groups on update, so clearance cannot be stored in Onyx ACL strings.

## Decision

1. **Base tree.** Build deployment images from a pinned upstream release SHA with `backend/ee` removed by our own build script. Do not base deployments on standard Onyx images or on the `onyx-foss` mirror.
2. **Single-seam patch.** Maintain one patch that wraps the document index returned by `document_index/factory.py::get_default_document_index` with a wrapper from an external MIT package. The wrapper filters every retrieval result against Khala's canonical state in PostgreSQL (active, quarantine, supersession) and fails closed whenever state is missing or unreadable. Candidate reduction uses Onyx's existing `hidden` flag (asynchronous) or index deletion for superseded documents. The patch queue is capped at 3 patches; exceeding that cap reopens this record.
3. **No patches in high-churn or EE-dispatch paths.** Do not patch `chat/` or `chat/execution.py`, and do not patch inside `censor_chunks_for_user`.
4. **Separate PostgreSQL schema.** Store Khala's state tables and ledger in a dedicated PostgreSQL schema with its own migrations, outside Onyx's alembic chain.
5. **External verification and evaluation.** Run answer verification and the evaluation harness outside Onyx over HTTP (`/search/raw` and the non-streaming chat response). Add an in-process hook at the run-completion point only if measurement shows that the HTTP response does not carry the exact evidence sent to the model.
6. **Tenant isolation.** Run one Onyx instance per Khala tenant. This also isolates BM25 statistics per tenant without an upstream patch.
8. **Clearance isolation.** Inside a tenant, run cumulative clearance instances (`PUBLIC`, `PUBLIC+INTERNAL`, and all), so that BM25 statistics stay within the caller's visible set as `SPEC-nexus-bm25-okapi-scoring` §3.2 requires. No clearance filter patch is added.
7. **Supersession rewrite.** Port the supersession rules from `nexus/nexus/supersede.py`, not its implementation. Rewrite the body with row locks: the current implementation reads state outside the transaction and writes chunks and ledger entries even when the conditional `UPDATE` modifies no row, which produces duplicate ledger events under concurrent requests.

## Paths outside the seam

Every read path that bypasses the document index wrapper must either call the same Khala policy function or remain closed until verified:

- **Admin search:** `server/query_and_chat/query_backend.py:37` calls `keyword_retrieval(..., include_hidden=True)` and ignores `hidden`. Khala canonical state must still apply.
- **Content-filtered counts:** `tools/tool_implementations/postgres/content.py:244` returns counts only. Keep this path closed with `DISABLE_POSTGRES_QUERY_CONTENT_FILTER=true` until the canonical state condition is applied before counting.
- **Stored evidence reuse:** Chat history, checkpoint restore, and stream re-send reuse previously stored evidence (`chat/chat_utils.py:285`, `chat/process_message.py:1208`, `server/query_and_chat/chat_backend.py:1815`, `server/query_and_chat/chat_backend.py:2126`).
- **Secondary content paths:** `open_url` web fallback (`tools/tool_implementations/open_url/open_url_tool.py:1001`) and chat attachments (`chat/files.py:606`).
- **Raw single-index handles:** Background jobs construct raw handles directly (`background/indexing/run_tabular_rechunk.py:152`, `document_index/opensearch/port_copy.py:238`). These handles must not be reachable from user reads, and reindexing must not revive withdrawn state.

## Drift detection

- **Daily:** Apply the patch queue to upstream `main` (apply check only).
- **Weekly:** Run L0 and L1 against upstream `main`.
- **Monthly:** Advance the pinned release SHA, run L0, L1, and L2, and record the elapsed time required for the update.
- **L0 (static):** Snapshot the abstract method list of the document index interface, all raw-handle construction and access sites, and the response schema fields consumed by the harness.
- **L1 (behaviour, Onyx running):** Run against a seeded corpus containing superseded, quarantined, other-tenant, and stateless documents. Verify zero exposure across every path listed above, restoration of visibility after unsupersede, and preservation of hidden state across re-ingestion. Negative control: a build with the wrapper disabled must fail L1.
- **L2 (quality):** Run the frozen Korean evaluation set; MRR@5 must remain above an agreed floor, and the `nori` analyser configuration must be present.
- **Fail closed:** In governance mode, the API server refuses to start if the wrapper is not registered.

## Clean-room rules

- Work trees contain no EE code. Forbidden paths include `backend/ee/**` and `web/src/app/ee/**`.
- Requirements come solely from Khala SPECs under `records/specs/`. Every PR cites its source SPEC section.
- CI rejects `ee.` imports and packages named `ee.*`. Dispatch through `fetch_versioned_implementation` with an `ee.`-named package is forbidden.
- Some MIT-licensed files under `.agents/feature-map/` describe EE internals. Implementers do not read them. Any reading is logged with date, file, and reader; a log entry exists for the reading performed while preparing this record (`records/audit/clean-room-reading-log.md`).
- The licence status of `web/src/app/ee` in `onyx-foss` is unverified and requires legal counsel before any use.

## Consequences

- Upstream absorption cost is bounded by one patch in a file with 2 commits in 90 days, plus the contract test suite.
- Post-filtering in the wrapper can shrink top-k while asynchronous `hidden` propagation lags; this effect is measured in the first two weeks.
- Cumulative clearance instances cost up to 3x storage and indexing per tenant, and a clearance change must move a document between instances.
- Nexus is frozen rather than deleted until L1 passes and an organisation-domain corpus is re-measured.
- Engineering effort is directed toward integrating governance into an existing platform rather than building search and ingestion from scratch.

## Owner decision on clearance levels

Decided by the owner on 2026-12-10: documents of different clearance levels inside a single tenant do **not** share one search index. The options considered were:

- **Do not share:** Deploy cumulative clearance instances (`PUBLIC`, `PUBLIC+INTERNAL`, and all). Preserves `SPEC-nexus-bm25-okapi-scoring` §3.2 (scoring statistics computed over the caller's visible set). Costs up to 3x storage and requires no additional patch.
- **Share:** Add a clearance filter patch in the OpenSearch query path (4–5 files) and amend §3.2 for the clearance axis, recorded explicitly as a weakening of governance: higher-clearance documents can influence ranking for lower-clearance callers without exposing text, title, or existence.

## Measurements for the first two weeks

1. **EE-stripped build:** An EE-stripped build runs with `nori`, `is_ee_available()` returns `False`, and the build is produced by one reproducible script.
2. **Evidence parity:** Compare tool results in the non-streaming chat response against the actual model input across 10 questions; this decides out-of-process versus in-process verification.
3. **Read-path map:** Produce a complete inventory of every path that hands chunk content to a user or model, with `file:line` and whether it passes through the wrapper.
4. **Propagation delay:** Measure `hidden` propagation delay after supersession; this decides whether asynchronous propagation is sufficient for candidate reduction.
5. **Minimal wrapper and contract tests:** Land patch 0001 and the minimal wrapper (PostgreSQL state lookup, deny by default); L0 and L1 pass with the wrapper enabled and L1 fails with the wrapper disabled.
6. **Drift cadence:** Execute both the daily apply check and the weekly `main` run at least once.
7. **Retrieval baseline:** Run the frozen 240-question evaluation set through `/search/raw` and reproduce round-2 MRR@5 of 0.819 within ±0.01, or document the cause of any divergence.
8. **Wrapper overhead:** Measure p95 latency increase and top-k shrink rate with the wrapper enabled.
