---
target: SPEC-nexus-bm25-okapi-scoring
critiqued_hash: sha256:b70b3c2c6a78f1a02c89ebea5b8e4747e24b9ad968efad76328c78a41f04d57f
critiqued_at: '2026-12-09T13:19:29Z'
issues:
- issue_id: I-001
  category: adr-contradiction
  severity: high
  description: The doc does not link ADR-0008, but it reports exactly the kind of
    Korean tokenizer comparison (mecab vs nori, khala vs Onyx with nori) that ADR-0008
    §2.6/§5(b) says does not exist and that would reopen the Onyx question. ADR-0008
    condition (b) requires the comparison to run on 'Khala's real corpus'. This evaluation
    used a public 122-document corpus, and Onyx-with-nori beat deployed khala on it
    (0.819 vs 0.783). The SPEC should say whether ADR-0008's resume condition (b)
    or its backstop re-read is triggered, or explain why not. Silently using Onyx
    results as motivation while ignoring the ADR's resume logic leaves the two documents
    inconsistent.
  status: accepted
  disposition_reason: 'New §2.1 states the relation to ADR-0008: the corpus is public,
    not Khala''s real corpus, so resume condition (b) is not met; the tokenizer comparison
    showed no difference, which is recorded as not favouring mecab-ko either; (a)
    is untouched; the change is not one of the §5 backstop events. Whether to re-read
    ADR-0008 now is listed in §9. ADR-0008 was already in linked_adrs.'
- issue_id: I-002
  category: adr-contradiction
  severity: medium
  description: ADR-0008 §3 item 3 requires a Korean evaluation set or retrieval-quality
    instrument to be proposed 'through its own SPEC and gate', with the ADR-0002 gate
    'declared fired by the director and recorded in that direction's first SPEC'.
    This SPEC builds a new 240-query public-corpus set plus a judging pipeline (dual
    model judges, min-grade merge, owner adjudication), and §6 item 3 makes that pipeline
    a binding acceptance procedure. It neither cites such a SPEC nor records that
    the gate fired.
  status: accepted
  disposition_reason: '§2.1 now says this SPEC establishes no Korean evaluation instrument:
    the 240-question set and its judging are an uncommitted local measurement, used
    in §6 item 1 only to check that the product computes what the harness computed.
    A standing instrument would need its own SPEC and gate. Declaring the ADR-0002
    gate is listed in §9 as the owner''s declaration.'
- issue_id: I-003
  category: missing-invariant
  severity: medium
  description: §3.4 says Unit 1 ships default ts_rank_cd and §5 requires behaviour
    'byte-identical' to production. But adding `search.keyword_scoring` to the `search`
    section changes `search_fingerprint`, which hashes the whole section, even in
    the default state. Unit 1 alone will therefore make the retrieval canary report
    an explained_change and may force a baseline reset under canary I5. The invariant
    should state whether the default-state fingerprint must stay unchanged (for example
    by omitting the key when it is the default) or explicitly accept the Unit 1 fingerprint
    change.
  status: accepted
  disposition_reason: '§3.4: Unit 1 does not add the key to config.yaml and the code
    reads an absent key as ts_rank_cd, so search_fingerprint and the canary are unchanged
    in Unit 1. Unit 2 writes keyword_scoring: bm25, which the canary reports as explained_change.'
- issue_id: I-004
  category: risky-assumption
  severity: medium
  description: §3.4 justifies instant rollback by saying 'no data is persisted from
    the score', yet §3.5 records BM25 values in `LegHit.score` spans under a new `bm25`
    score kind and adds a CHECK-constraint migration. Spans are persisted scores.
    After a rollback, the stored spans contain mixed score kinds, and the migration
    is not reverted by flipping the key. The rollback claim needs restating.
  status: accepted
  disposition_reason: '§3.4 rollback restated: ranking reverts with the key; spans
    written while it was on keep score_kind bm25, so stored spans mix scales but each
    row labels its own; the CHECK migration is additive and stays; search_log.top_bm25
    keeps its scale.'
- issue_id: I-005
  category: undefined
  severity: medium
  description: 'The §6 parity criterion (≥99% top-10 match with harness H1) depends
    on the harness computing N/avglen/df over the same scope as the product path:
    the per-request visible set filtered by tenant, clearance, quarantine and active
    status. §2 and §3.1 only say the harness read the same stored tsvector_ko. They
    never say which row set the harness''s statistics covered. If the harness used
    tenant-wide or unfiltered statistics, parity can fail for reasons unrelated to
    floating-point ties, or pass only because all eval callers had maximal clearance.'
  status: accepted
  disposition_reason: '§3.2 now states the harness scope: all active chunks of the
    tenant. In both evaluation stores every chunk is INTERNAL, not quarantined and
    in an active document (checked 2026-12-09), so for an INTERNAL caller the harness
    scope equals the visible set.'
- issue_id: I-006
  category: untestable-requirement
  severity: medium
  description: §6 item 1 requires that 'every non-matching case be explained by floating-point
    ties' but gives no procedure or tolerance for deciding that a divergence is a
    tie rather than a defect. Ties are broken by `c.rid` per SPEC-nexus-deterministic-retrieval-order,
    so true ties should be deterministic on both sides. The allowed 1% slack and the
    'explained by ties' judgment are therefore not mechanically checkable.
  status: accepted
  disposition_reason: '§6 item 1 is now mechanical: per-chunk keyword scores from
    SQL and harness must differ by less than 1e-9 everywhere; top-10 documents identical
    on at least 99% of questions; each differing question must trace to a pair of
    keyword-leg chunks within 1e-9 that the two sides ordered differently.'
- issue_id: I-007
  category: undefined
  severity: medium
  description: '§6 item 2 says existing sets must not regress ''according to their
    own pre-registered rules''. §6 item 3 then requires blind re-judging of newly
    surfaced documents for any set whose labels came from a ts_rank_cd pool, which
    plausibly includes the Korean eval gate and Pack B. The doc does not say which
    rule governs when they conflict: the original pre-registered scoring with unjudged
    documents counted as non-relevant, or the augmented judgments. Without that, the
    same run could pass or fail item 2.'
  status: accepted
  disposition_reason: §6 now says that when items 2 and 3 apply to the same set, pass
    or fail is decided on the relevance including the blind judgments of item 3, and
    the result on the original labels alone is reported next to it.
- issue_id: I-008
  category: unverifiable-claim
  severity: medium
  description: §2 says 'all conclusions stay the same whether or not the 69 disputed
    judgments are counted as relevant'. The same section reports the khala-vs-Onyx(nori)
    comparison moving from p = 0.088 to p = 0.018 under exactly that change, which
    crosses the 0.05 threshold. It is also unclear why 69 disagreements remain open
    when 0-vs-2 splits were supposedly sent to the owner for adjudication.
  status: accepted
  disposition_reason: §2 now limits the claim to the decomposition table and states
    that the khala vs Onyx(nori) comparison moves from p 0.088 to 0.018. It also says
    the 69 disputes are on the owner's screen and not yet ruled, and that the numbers
    use the lower of the two grades.
- issue_id: I-009
  category: unverifiable-claim
  severity: medium
  description: In the Pack A augmented-judgment table, both relevance criteria (new
    2-point documents only vs new ≥1-point documents) show identical MRR@5 values
    (0.921 → 0.925), while their win/loss counts differ sharply (6–5 vs 14–3, p =
    0.013). The table does not say which metric the '@5 wins/losses' column counts.
    The identical MRR figures look like a copy error, so the claim that BM25 'finds
    more partially relevant documents without hurting top quality' cannot be checked
    from the data as given.
  status: accepted
  disposition_reason: 'Rechecked 2026-12-09: the identical MRR@5 values are real,
    not a copy error. The newly relevant documents sit below each question''s first
    gold document except one question for H1, so the first relevant rank does not
    move. §2 now says this and that wins and losses follow the harness rule (Recall@5
    first, then MRR@5).'
- issue_id: I-010
  category: undefined
  severity: medium
  description: §3.1 defines the query term set as `active_tokenizer().tokenize(query)`
    and tf(t, c) as positions of lexeme t in `tsvector_ko`. It never states that tokenizer
    output is normalized the same way lexemes are stored (`to_tsquery('simple', ...)`
    lowercasing and normalization, and any escaping in `tokens_to_tsquery`). If they
    differ, a term can match in the WHERE clause yet get tf = 0 in the score, or the
    reverse. That would break the 'matched set unchanged' invariant and the Python
    reference test.
  status: accepted
  disposition_reason: §3.1 now defines query terms as the distinct lexemes of to_tsvector('simple',
    ...) over the space-joined tokens, the same function that writes tsvector_ko,
    so terms and stored lexemes share normalisation. §7 adds a test that every matched
    row scores above zero.
- issue_id: I-011
  category: risky-assumption
  severity: medium
  description: The latency criterion (§6 item 4) is measured only on the two largest
    current tenants (about 2k active chunks) and presumably on typical queries. Per-request
    df computation is roughly visible chunks × distinct query terms. §8 acknowledges
    that roughly 2,000-character identifier-heavy queries produce hundreds of OR tokens,
    but the latency gate does not include such queries or any growth headroom. Corpus
    growth or long queries could blow the budget with no acceptance check catching
    it.
  status: accepted
  disposition_reason: §6 item 4 now applies the same 50 ms p95 bound separately to
    the ten longest questions in the existing label sets.
- issue_id: I-012
  category: risky-assumption
  severity: low
  description: Statistics scoped per caller's clearance mean the same chunk gets different
    BM25 scores, and possibly different ranks, for callers at different clearance
    levels. In very small visible sets (low-clearance callers, small tenants) N and
    df are tiny, which makes IDF unstable. Neither the acceptance criteria nor the
    tests cover low-N behaviour or cross-clearance rank consistency.
  status: accepted
  disposition_reason: §3.2 now states that scores and ranks can differ between callers
    of different clearance as a consequence of the security choice, that cross-clearance
    rank consistency is not promised, and that the idf formula stays positive for
    N >= 1.
- issue_id: I-013
  category: undefined
  severity: low
  description: §9 lists the statistics scope (visible set vs tenant-wide) as an open
    owner decision. However, §3.2 already fixes the visible-set design and §7 encodes
    it in the clearance-isolation and non-security-filter tests. Either the decision
    is open, and Unit 1's tests depend on its outcome, or it is decided, and §9 should
    drop it.
  status: accepted
  disposition_reason: The statistics-scope item was removed from §9; §3.2 decides
    the visible set and gives the reason.
- issue_id: I-014
  category: unverifiable-claim
  severity: low
  description: §8 says the gap of never measuring the production corpus with BM25
    is 'covered by §6 item 2'. Item 2 is only a non-regression check on existing sets,
    which per §6 item 3 are biased toward ts_rank_cd. It cannot show that the gain
    reproduces on production data, so the §1 completion criterion ('the offline improvement
    reproduces on the product path') is only checked through harness parity, not through
    production quality.
  status: accepted
  disposition_reason: §1 completion now names parity, no regression and latency only,
    and says a gain on the live corpora is not a completion condition. §8 no longer
    claims §6 item 2 covers that gap.
- issue_id: I-015
  category: risky-assumption
  severity: low
  description: tf and len(c) come from the stored tsvector, which caps positions at
    256 per lexeme and 16383 overall. Long chunks therefore have tf and length undercounted
    relative to true Okapi BM25. Harness/product parity hides this, but the doc presents
    the score as 'Okapi BM25' without noting that it diverges for long chunks, which
    may matter for the long-chunk tenants named in the latency gate.
  status: accepted
  disposition_reason: §3.1 now notes the 16383 position limit next to the 256-position
    cap, that neither was hit in the two evaluation stores (max tf 162, max chunk
    length 1,128), and that longer chunks depart from textbook Okapi BM25.
approved_by: LivingLikeKrillin
approved_at: '2026-12-09T13:36:11Z'
---

