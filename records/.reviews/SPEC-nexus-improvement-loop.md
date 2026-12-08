---
target: SPEC-nexus-improvement-loop
critiqued_hash: sha256:3a756b4a6c02423eb4ed6b0ea9e817ee1032a8b08362ad34cb5d59b19a7f8796
critiqued_at: '2026-12-08T19:06:40Z'
issues:
- issue_id: I-001
  category: missing-invariant
  severity: high
  description: '§3.3 class table: the per-run classes overlap. A run with snippets
    ≥1, llm_failed=false, requirement not met and unverified_citations>0 is both 생성
    실패 and 근거 틀림. Nothing sets a precedence or makes the classes mutually exclusive,
    so the rule ''≥2 of 3 runs in the same class'' (§3.3 step 4) and passthrough condition
    ① (§3.4) can give different answers depending on which class is checked. Add a
    precedence order (e.g. 검색 실패 > 근거 틀림 > 생성 실패) or split the classes so they are
    exclusive.'
  status: open
  disposition_reason: null
- issue_id: I-002
  category: missing-invariant
  severity: high
  description: Condition ① (§3.4) does not match the §1 definition of passthrough.
    §1 requires the signed requirement to fail in ≥2 of the 3 before runs. ① only
    requires ≥2 before runs to be in the selected class. 근거 틀림 is defined only by
    unverified_citations>0, and 검색 실패 only by abstained, so neither definition checks
    the requirement. A 근거 틀림 candidate whose before runs already meet the requirement
    passes ① and ② trivially, and is recorded as a passthrough although nothing improved.
    ① needs an explicit check that the requirement fails in ≥2 before runs for every
    class.
  status: open
  disposition_reason: null
- issue_id: I-003
  category: risky-assumption
  severity: high
  description: The 'ingest time must be after requirement_signed_at' rule (§3.3 step
    2 and the U2 test row) says neither which document's ingest time is meant nor
    how the rule applies to fixes that ingest nothing. For prompt, search-config and
    search-code fixes, the documents behind the answer were always ingested before
    signing. Read literally, every such label is 'a requirement written to fit the
    document' and is rejected, which makes three of the four fix kinds impossible
    for the first passthrough. Scope the rule to the corpus-fix kind and to the documents
    added by that fix.
  status: open
  disposition_reason: null
- issue_id: I-004
  category: risky-assumption
  severity: high
  description: 'The replay principal R is pinned to llm_provider: claude-code with
    owner: true (§3.2, §3.4 spending). Production principal P is an agent token and
    per-principal answer backends are allowed (§0.4-5), so P may be answered by a
    different model. Candidate failures seen in production under P''s model are then
    selected and re-measured under a different model, and the ''same question, same
    conditions'' claim covers R vs R only. Either require P and R to share a backend,
    or state that the loop measures R''s model, not the production answer.'
  status: open
  disposition_reason: null
- issue_id: I-005
  category: risky-assumption
  severity: medium
  description: R uses tenant=T-replay with read_tenants=(T,) (§3.2), on the assumption
    that only retention attribution depends on principal.tenant. If retrieval or answering
    reads any per-tenant setting keyed on principal.tenant (entity lists, tenant search
    config, history, staleness rules), R's retrieval differs from P's. The SPEC does
    not say this was checked. Cite the code paths that use principal.tenant versus
    read_tenants, or add a U1 check that R and P return identical evidence_snippets
    for the same question.
  status: open
  disposition_reason: null
- issue_id: I-006
  category: unverifiable-claim
  severity: medium
  description: Condition ④ requires usage.served_model to be present and identical
    on every run that called the model. R is pinned to the keyless claude-code bridge,
    and the schema has a llm_served_missing column, which suggests the served model
    can be absent. If the bridge does not report served_model, ④ fails on every run
    and no passthrough is possible. The SPEC should cite that the claude-code backend
    fills usage.served_model, or define what ④ does when it is absent.
  status: open
  disposition_reason: null
- issue_id: I-007
  category: missing-invariant
  severity: medium
  description: The four version values in ③ (§3.4) do not cover answer-path code outside
    the prompt module, such as llm/answer.py evidence_view/abstention and documents/staleness.py.
    Live runs under --reload, so such edits take effect while build_commit stays the
    same (§2.1). ③ therefore cannot detect unintended code drift during the fix window,
    and the fix-kind list has no 'answer code' kind. The mitigation, 'do not pull
    other merges' (§6), is procedural and leaves no record. Record a working-tree
    commit/dirty hash per run, or restart on every change so build_commit stays truthful.
  status: open
  disposition_reason: null
- issue_id: I-008
  category: undefined
  severity: medium
  description: §3.3 lists supersede as a typical fix for 근read틀림 (§3.3 table), but
    the fix kinds in record.json are corpus / prompt / search config / search code
    (§3.4). The SPEC does not say which kind a supersede is or which designated value
    it moves. Under ADR-0006, supersede changes documents.status and so corpus_version,
    so a supersede is a corpus fix. The freeze rule 'no supersede during the window'
    then conflicts with using supersede as the fix. Classify supersede explicitly.
  status: open
  disposition_reason: null
- issue_id: I-009
  category: unverifiable-claim
  severity: medium
  description: 'With a nondeterministic generator, a 2-of-3 failure before and 2-of-3
    success after can happen with no fix at all: a question with a true ~50% pass
    rate passes the before/after pattern about 25% of the time. The SPEC calls the
    result passthrough of ''a fix'' (§1) without stating this false-positive rate
    or requiring that the before runs show a stable failure. At minimum, state the
    chance level so a passthrough is not read as evidence that the fix worked.'
  status: open
  disposition_reason: null
- issue_id: I-010
  category: missing-invariant
  severity: medium
  description: Privacy invariant gap. cand-<retention_key first 8 chars> (§3.3) puts
    a prefix of the retention key into the candidate/qid mapping, and signed from_user_query
    labels (must_contain drafted from the retained raw text) have no expiry, since
    expiry.json deliberately leaves label files out. If retention_key or must_contain
    is derived from the query text, query-derived material outlives retain_days, contradicting
    §4 ('no raw text or hash of raw text in the reduced record') and the retention
    SPEC's expiry. State that labels and the mapping are subject to expiry, or prove
    they are not query-derived.
  status: open
  disposition_reason: null
- issue_id: I-011
  category: untestable-requirement
  severity: medium
  description: 'The expiry rule (§3.3 and the ''U3 만료'' test row) says the raw layer
    is deleted and abandoned: expired is written when expires_at passes before after-3,
    but no component or schedule is named to do it. Files under tests/eval/local are
    gitignored local files, not DB rows that purge_schedule covers. Without a named
    enforcer the test row has nothing to test, and expiry depends on someone remembering.'
  status: open
  disposition_reason: null
- issue_id: I-012
  category: unverifiable-claim
  severity: low
  description: The canary check for search-side fixes (§3.4) runs nexus canary run
    over the ko_eval_packa 45-question label set. §0.4-3 dismissed the answer harness
    because it 'looks at a different corpus'. If Pack A's corpus is not tenant T,
    the canary has the same blind spot for T. State which tenant/corpus the canary
    covers relative to T, or narrow the claim that it shows 'what changed outside
    the fixed question'.
  status: open
  disposition_reason: null
- issue_id: I-013
  category: adr-contradiction
  severity: low
  description: §1 says U1 'creates no new surface' and therefore needs no demand signal
    under ADR-0002's demand-pull discipline. U1 still adds a new principal R and a
    new tenant T-replay (with cross-tenant read_tenants), and turns on text retention
    for T, which carries a privacy cost. Under ADR-0002 that is a capability gated
    on a signal. Either name the signal U1 is justified by, or reword the justification
    instead of calling it 'one line of config'.
  status: open
  disposition_reason: null
- issue_id: I-014
  category: undefined
  severity: low
  description: 'The 14-day decision (§3.2) gives continuation and stop rules only
    for outcome ③ (no candidate: re-review after 3 rounds, stop after 6). Outcomes
    ① (no intake) and ② (retention failure) say only to diagnose, with no repeat count
    and no stop rule, so the SPEC can stay in U1 indefinitely. Give ①/② the same bounded
    escalation.'
  status: open
  disposition_reason: null
- issue_id: I-015
  category: risky-assumption
  severity: low
  description: search_fingerprint is 'a function of runtime config' (§2.1). The SPEC
    assumes a search-config fix shows up in it during the window, but does not say
    whether config.yaml edits are picked up by --reload (which usually watches .py
    files) or need task up. If they are not reloaded, the after runs execute the old
    config and ③ sees no change. State the restart procedure for each fix kind.
  status: open
  disposition_reason: null
approved_by: null
approved_at: null
---

