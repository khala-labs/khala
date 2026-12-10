---
id: ADR-0013
type: adr
title: Stop building Nexus's own keyword engine; move the work to enhancing Onyx
status: proposed
date: '2026-12-10'
tags:
- ecosystem
- strategy
- retrieval
- licensing
- governance
linked_adrs:
- ADR-0002
- ADR-0004
- ADR-0008
- ADR-0009
---

# Stop building Nexus's own keyword engine; move the work to enhancing Onyx

## Status

Proposed. Owner: LivingLikeKrillin.

Drafted by the agent from the owner's words; not yet through the accountable-review gate (record → critique → human disposition → approve). ADR-0008 is accepted and immutable; it is not edited. When approved, the ADR index (`records/adr/README.md`) carries the pointer.

## Date

2026-12-10

## Context

- ADR-0008 (accepted 2026-08-01) kept Nexus's own retrieval substrate and deferred adopting Onyx, with three resume conditions: (a) an extension point for the governance layer under MIT or a measured in-process alternative, (b) a Korean evaluation on the real corpus that does not favour mecab-ko, and (c) maintaining the retrieval stack visibly crowding out governance work. Condition (a) is necessary and alone sufficient to reopen. ADR-0008's backstop re-reads ADR-0008 at the start of work that would materially expand the retrieval stack, including "a second index backend".
- A round-2 comparison on one public Korean corpus (240 frozen questions, 122 documents of one company's frontend guides, model judges, draft relevance labels; file `nexus/tests/eval/local/toss-ff/round2/RESULTS.md`, not committed) measured MRR@5 as follows: khala as shipped 0.783; Onyx with its default English analyzer 0.718; Onyx with the nori Korean analyzer 0.819. Replacing khala's keyword scoring (`ts_rank_cd`) with BM25 over the same tokens gave 0.847 on the same set. These are draft labels on a single corpus; corrections recorded on 2026-12-10 note that which BM25 component mattered was not isolated.
- BM25 inside PostgreSQL via hand-written SQL (`SPEC-nexus-bm25-okapi-scoring`, `SPEC-nexus-bm25-stored-length`) failed the latency criterion (keyword-path p95 increase ≤ 50 ms) and was stopped; migration 057 was undone by 058.
- On 2026-12-10 the `vchord_bm25` PostgreSQL extension was trialled on a scratch copy of the live database (record: `records/audit/2026-12-10-vchord-bm25-trial.md`):
  - Single-tenant: same ranking as the SQL BM25 (top-1 63–64 of 65 queries) at `ts_rank_cd` latency (p95 20.9–33.9 ms vs 19.0–37.0 ms). Costs: PostgreSQL ≥ 16.16 (Nexus runs 16.15), `shared_preload_libraries`, and AGPL-3.0.
  - Multi-tenant scope broke it: searching each tenant separately and merging lost quality on Pack A (MRR@5 0.698 → 0.622, 1 win 11 losses). One shared index across tenants kept quality (0.707) but breaks `SPEC-nexus-bm25-okapi-scoring` §3.2, which limits statistics to rows the caller can see for security reasons; the owner rejected that as weakening governance.
  - A rule-preserving variant (per-tenant candidates, summed statistics, rescoring) found no hard blocker in part measurements, but requires a stored length column and one index per (tenant × clearance), and its end-to-end latency was estimated near the limit and not measured.
- Before the trial, the owner stated the condition: if a blocker appears here, adopting a separate search engine is right. Across the discussion, the owner's position was that if Onyx is clearly better, khala should not keep rebuilding what Onyx already has, and a dual-store architecture (database plus search index) is not a reason against it, since Onyx itself runs PostgreSQL plus OpenSearch, with ACL copied into index documents and filtered at query time, and a background worker syncing about every 20 seconds.

## Decision

Following the owner's direction on 2026-12-10 ("오닉스 오픈소스를 고도화하는 방향으로 틀자" — "let's turn toward enhancing the Onyx open source"):

1. Stop new work on Nexus's own keyword engine path (BM25 in PostgreSQL by SQL or by extension). The `search.keyword_scoring` switch stays at its default `ts_rank_cd`; nothing already merged is removed by this record.
2. Move the direction of work to enhancing the Onyx open-source project.
3. What exactly "enhancing Onyx" covers, and what happens to Nexus, is not decided by this record (see Open items for the owner).

## Alternatives considered

- **Keep hand-written SQL BM25**: Not chosen because it failed the latency criterion (keyword-path p95 increase ≤ 50 ms).
- **`vchord_bm25` per-tenant indexes with merge**: Not chosen because it lost quality on multi-tenant scope (Pack A MRR@5 0.698 → 0.622, 1 win 11 losses).
- **One shared `vchord_bm25` index across tenants**: Not chosen because it breaks the visible-set statistics rule (`SPEC-nexus-bm25-okapi-scoring` §3.2); the owner rejected it as weakening governance.
- **Rule-preserving rescoring over `vchord_bm25` candidates**: Not blocked yet, but adds a stored length column, per-scope indexes, two scoring paths, a PostgreSQL upgrade, and AGPL-3.0, with end-to-end latency unmeasured. Not chosen because the owner decided to stop investing in an own engine.

## Consequences

- The trial artefacts stay as records.
- BM25 SPECs remain approved and unedited; their retracted claims are in `records/specs/retractions.yaml`.
- Roadmap and plan items that assume continued work on Nexus's keyword path become stale and should point to this record.
- The live nexus stack is unchanged.

## Conflicts with ADR-0008 that this record does not resolve

- ADR-0008 §2.1 found that Onyx's hook framework executes only in the Enterprise edition (the community-edition executor is a no-op), for both query processing and ingestion; §2.2 found the Enterprise licence incompatible with Khala's distribution model. Resume condition (a) — the only sufficient one — has not been re-checked against the current Onyx release. Where Khala's governance (clearance, quarantine and supersession applied in one transaction, citation verification) would live inside Onyx is therefore open.
- ADR-0008 §2.3 found that an ingestion hook could not have carried Khala's supersession. Onyx accepts index lag (about 20 s sync); Khala commits quarantine and supersession in the same transaction. Whether that guarantee is kept, relaxed, or rebuilt is open.
- ADR-0008's backstop was meant to fire on a "second index backend"; this record is that re-read.

## Open items for the owner

- **Form of the work** (open): upstream contributions, a fork, or plugins/extensions on top of Onyx?
- **Fate of Nexus and Arbiter** (open): whether Nexus code and the live nexus stack are kept, frozen, or retired, and what happens to Arbiter.
- **Scope and order of migration** (open): which Khala capabilities move onto Onyx, and in what order?
- **Licence boundary** (open): community vs Enterprise code must be re-examined before any code is written.
- **Evaluation before further commitments** (open): whether the round-2 comparison needs a larger corpus with organisation-domain content before further commitments (the owner earlier named two conditions for a fair match: a large enough set to decide the contest, and domain content an organisation that needs RAG would actually hold).
