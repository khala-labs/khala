---
target: SPEC-nexus-bm25-stored-length
critiqued_hash: sha256:34944a6e1d80f09e6a73bf0948adc47455b2f677006b903f3126d643ffc1b951
critiqued_at: '2026-12-09T18:11:28Z'
issues:
- issue_id: I-001
  category: undefined
  severity: medium
  description: §3.2 gives `avglen = sum(tsv_len) / N` with an integer column and count(*).
    In PostgreSQL, bigint/bigint is integer division, which truncates avglen and changes
    scores compared with parent §3.1. The text also does not say what happens when
    N = 0 (an empty visible set means division by zero). The cast to float/numeric
    and the N = 0 behaviour need to be written down, along with a test that catches
    truncation. The 1e-15 prototype match does not show that the spec text itself
    is correct.
  status: accepted
  disposition_reason: §3.2 now writes N and avglen with explicit float8 casts and
    NULLIF; N = 0 means no visible row, so nothing matches and avglen is unused. §7
    (c) adds a truncation test.
- issue_id: I-002
  category: missing-invariant
  severity: high
  description: 'The column is added as nullable, and §3.1 claims `tsv_len` ''cannot
    diverge'' from `tsvector_ko`. Nothing enforces that: there is no NOT NULL / DEFAULT
    0 after the backfill, no CHECK, and nothing stops a direct `UPDATE chunks SET
    tsv_len = ...`. A NULL `tsv_len` is skipped by `sum()` but still counted by `count(*)`,
    so avglen comes out lower without any error. The spec should require SET NOT NULL
    after the backfill, or state that a NULL means failure, and should narrow the
    claim to ''every write to tsvector_ko''.'
  status: accepted
  disposition_reason: '§3.1: migration 057 sets tsv_len NOT NULL DEFAULT 0 after the
    back-fill, and the trigger fires on UPDATE OF tsvector_ko, tsv_len, so a direct
    write is overwritten. The claim is narrowed to inserts and updates touching either
    column; §7 tests the direct-write case.'
- issue_id: I-003
  category: risky-assumption
  severity: medium
  description: §3.3 says matched-row df is exact because the keyword tsquery is 'an
    OR of the query tokens'. That holds only if the df lexeme set is exactly the tsquery's
    lexeme set and the tsquery has no prefix (`:*`), phrase, AND, or negation operators.
    The spec does not pin down how the tsquery is built or forbid those operators,
    so a future change to the query builder could quietly make df wrong. The invariant
    (tsquery = pure OR over exactly the df lexemes, with no prefix matching) should
    be stated and asserted in code or tests.
  status: accepted
  disposition_reason: 'Verified: to_tsquery(''simple'') turns a token like ''foo-bar''
    into a phrase, so matched-row df would undercount its parts. §3.3 now counts df
    from matched rows only for covered lexemes and counts the rest over the visible
    set through the GIN index; the claim is scoped to the current builder and §7 (b)
    asserts the builder''s shape.'
- issue_id: I-004
  category: untestable-requirement
  severity: medium
  description: The equivalence of matched-row df and full-visible-set df is a general
    claim, but §3.3 and §7 support it only with a fixture test and with the earlier
    observation that no chunk appeared on just one side. Matching sets being equal
    is a different property from df being equal. A fixture cannot cover tsquery shapes
    that are not built yet. The test should either be a property-style check over
    the real query builder, or the claim should be scoped to 'the current tsquery
    builder'.
  status: accepted
  disposition_reason: §7 (a) adds a fixture with a hyphenated token whose parts appear
    in non-matching rows; §7 (b) checks the real tokenizer and builder over every
    label-set query text; the exactness claim is scoped to the current builder.
- issue_id: I-005
  category: missing-invariant
  severity: medium
  description: 'In Unit 2, migrations 056 and 057 are applied to the live DB before
    the latency check, and §6.4 says Unit 2 stops if latency fails. Neither section
    says what happens to the trigger, the function, and the column after such a failure:
    keep them, or roll them back with a down migration. If they stay, live keeps the
    repo''s first trigger and pays its cost on every write with nothing using it.
    This contradicts §0''s framing that the amendment is conditional.'
  status: accepted
  disposition_reason: '§5 and §6 item 5: if Unit 2 stops on latency, down migration
    058 drops the trigger, function and column; migration 056 stays.'
- issue_id: I-006
  category: undefined
  severity: medium
  description: §6.3 applies 'the p95 50 ms cap' to the first 50 calls on a cold connection.
    It does not say whether this means a 50 ms absolute p95 or a 50 ms p95 increase
    over `ts_rank_cd`, as in parent §6.4. It also does not say which query set those
    50 calls use, or whether they go through `_bm25_search` with a fresh pool connection.
    As written, the criterion cannot be judged.
  status: accepted
  disposition_reason: '§6 item 3 now defines the fresh-pool check: first 50 calls
    of the fixed set through _bm25_search, modes alternating, bound = p95 increase
    over ts_rank_cd at most 50 ms on both tenants.'
- issue_id: I-007
  category: untestable-requirement
  severity: medium
  description: §8 says cost grows with the number of matched rows (a common token
    unnests most tenant rows), but the acceptance sets in §6 (fixed 20, longest 10)
    do not include a high-df or common-token query. The worst case the design names
    is therefore never measured. A high-match query should be added to the latency
    set, or the risk should be accepted explicitly with a bound.
  status: accepted
  disposition_reason: §6 item 4 adds a high-match set per tenant (the 10 label-set
    query texts with the most matched rows) under the same bound; §8 points to it.
- issue_id: I-008
  category: risky-assumption
  severity: medium
  description: '§3.4 rests on generic-plan behaviour whose cause is unknown: a 700x
    slowdown on the 573-chunk corpus, no difference on Pack A. Live may behave like
    either one. The spec also does not check whether `SET LOCAL` plus an explicit
    transaction per call works with the deployment''s pooling (for example a transaction-mode
    pooler, or asyncpg statement caching across pooled connections), or whether the
    `ts_rank_cd` baseline gets the same wrapping. Without that, the latency comparison
    is not like-for-like.'
  status: accepted
  disposition_reason: 'Checked: no pooler in the compose files; the app uses an asyncpg
    pool directly (nexus/db.py). §3.4 states this, that SET LOCAL is transaction-scoped,
    and that the baseline is the unwrapped product default path so the extra round
    trip is charged to bm25.'
- issue_id: I-009
  category: risky-assumption
  severity: low
  description: The backfill is a single `UPDATE` over every live chunk. That holds
    row locks on every chunk for the whole statement, which blocks or deadlocks concurrent
    ingest and reindex writes, and it creates a new version of every row, adding an
    entry to each non-HOT index including ivfflat. §8 mentions bloat but not locking,
    batching, or VACUUM/ANALYZE afterwards. Stale statistics after the backfill could
    themselves change plans and latency before §6 runs.
  status: accepted
  disposition_reason: '§5 Unit 2 and §8: the back-fill locks every chunk row, is applied
    when no ingest runs, and VACUUM (ANALYZE) chunks runs before any §6 measurement.'
- issue_id: I-010
  category: unverifiable-claim
  severity: low
  description: §3.1 says there are exactly two write paths for `tsvector_ko` (`index_chunk_bm25`,
    `pipeline.py`), and that `chunks` has no triggers or views. No grep or `pg_trigger`
    check is cited, and other writers such as scripts, migrations, or tests could
    exist. The trigger makes the first claim matter less for correctness, but the
    'first trigger, no views' statement should be backed by a recorded query.
  status: accepted
  disposition_reason: 'Re-checked 2026-12-10: a third writer exists (scripts/backfill_context_prefix.py
    sets tsvector_ko to NULL) and two views read chunks. §3.1 now lists three writers,
    cites the grep and pg_trigger check, and explains that the views'' column lists
    are fixed at creation.'
- issue_id: I-011
  category: missing-invariant
  severity: low
  description: 'The spec does not require migration 057 to be idempotent: CREATE OR
    REPLACE FUNCTION, ADD COLUMN IF NOT EXISTS, DROP TRIGGER IF EXISTS before CREATE,
    and a backfill that is safe to re-run. It also does not require the column, function,
    trigger, and backfill to run in one transaction, which would close the window
    where rows written between ADD COLUMN and CREATE TRIGGER get NULL. The repo''s
    migration convention in ADR-0006 (''idempotent DDL'') expects this.'
  status: accepted
  disposition_reason: §3.1 requires idempotent DDL; §5 notes the migration runner
    wraps each file in one transaction, so no row is written between adding the column
    and creating the trigger.
- issue_id: I-012
  category: unverifiable-claim
  severity: low
  description: Unit 1 claims behaviour 'byte-identical to the current product' in
    default `ts_rank_cd` mode. Migration 057 still changes every chunk write (trigger
    cost), the table shape (`SELECT *` consumers, export paths), and the plan statistics.
    The claim should be narrowed to 'identical search results in default mode', which
    §7's default-mode regression test can actually check.
  status: accepted
  disposition_reason: §5 Unit 1 now claims identical search results (rows, order,
    scores, confidence input) in the default mode, and states that the table gains
    a column and every chunk write runs the trigger.
- issue_id: I-013
  category: adr-contradiction
  severity: low
  description: ADR-0008 §5 requires that ADR to be re-read at the start of any work
    that materially expands Nexus's retrieval stack, and §6 says the Korean measurement
    gap blocks tokenizer and embedding decisions. Switching keyword scoring to BM25
    and adding a stored per-chunk statistic changes the incumbent's retrieval behaviour,
    yet the amendment lists no linked ADRs and does not say whether this counts as
    a backstop event or how the default flip relates to the unmeasured Korean-quality
    gap.
  status: rejected
  disposition_reason: The front matter links ADR-0004, ADR-0006 and ADR-0008, and
    parent §2.1 analyses ADR-0008, with the re-read left to the owner in parent §9.
    §0 now says this amendment only changes how the parent's statistics are obtained
    and adds nothing to that analysis.
- issue_id: I-014
  category: risky-assumption
  severity: low
  description: The live headroom estimate (+16.9 to +30.5 ms against a 50 ms cap)
    left out the visible-set `sum(tsv_len)`, replaced per-row lengths with a constant,
    called SQL directly, and did not include the extra round trip from §3.4. The direct
    baseline (9–10 ms) is also 4–7 ms below `_bm25_search` (13.7–16.6 ms). Together
    these unmeasured costs could take up much of the margin on `merge2` fixed-20,
    so the spec should not present the estimate as evidence that the design is likely
    to pass.
  status: accepted
  disposition_reason: §3.5 and §8 now list what the live estimate omitted (visible-set
    sum, the extra round trip, the direct-SQL vs _bm25_search gap) and say it shows
    where the cost was, not that §6 will pass.
approved_by: LivingLikeKrillin
approved_at: '2026-12-09T18:14:34Z'
---

