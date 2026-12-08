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
  status: accepted
  disposition_reason: '§3.3 now applies the class table top to bottom and gives each
    run the first class that matches: search failure, then wrong evidence, then generation
    failure. Classes no longer overlap. If no class holds for 2 of 3 runs, the candidate
    is ''mixed'' and not used for the first passthrough.'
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
  status: accepted
  disposition_reason: Condition ① now requires the signed requirement to fail in all
    3 before runs, and §3.3 requires the same of every candidate. A wrong-evidence
    candidate whose answers already meet the requirement is no longer a candidate.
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
  status: accepted
  disposition_reason: The ingest-time rule now applies only to corpus fixes and only
    to the documents that fix adds. Prompt, search-config and code fixes ingest nothing,
    so the rule does not apply to them. The U2 test row checks both cases.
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
  status: accepted
  disposition_reason: §3.2 now gives P and R the same backend (P is the owner's own
    agent identity, so the keyless bridge's owner condition holds). U1 checks that
    P's and R's search_log rows carry the same llm_model_served.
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
  status: accepted
  disposition_reason: 'Added a U1 check: the same question sent as P and as R must
    return the same chunk_rid list in the same order. Retrieval is bit-for-bit repeatable
    for the same input (canary measurement), so any difference points to a principal.tenant
    dependency, and U1 stops until it is found.'
- issue_id: I-006
  category: unverifiable-claim
  severity: medium
  description: Condition ④ requires usage.served_model to be present and identical
    on every run that called the model. R is pinned to the keyless claude-code bridge,
    and the schema has a llm_served_missing column, which suggests the served model
    can be absent. If the bridge does not report served_model, ④ fails on every run
    and no passthrough is possible. The SPEC should cite that the claude-code backend
    fills usage.served_model, or define what ④ does when it is absent.
  status: accepted
  disposition_reason: '§2.1 cites the 2026-12-08 live result: the bridge reported
    the served model on all 5 label questions. §3.4 ④ now re-takes a run whose served_model
    is empty and stops the passthrough, recording llm_served_missing, if the same
    run is empty three times.'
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
  status: accepted
  disposition_reason: Added a 'code' fix kind (search and answer path outside the
    prompt module) whose designated value is build_commit. Every non-corpus fix is
    committed and brought up with task up. Each run records the live checkout's HEAD
    and whether the working tree is clean, and ③ requires HEAD to equal build_commit
    with a clean tree on all 6 runs.
- issue_id: I-008
  category: undefined
  severity: medium
  description: §3.3 lists supersede as a typical fix for 근read틀림 (§3.3 table), but
    the fix kinds in record.json are corpus / prompt / search config / search code
    (§3.4). The SPEC does not say which kind a supersede is or which designated value
    it moves. Under ADR-0006, supersede changes documents.status and so corpus_version,
    so a supersede is a corpus fix. The freeze rule 'no supersede during the window'
    then conflicts with using supersede as the fix. Classify supersede explicitly.
  status: accepted
  disposition_reason: '§3.3 states that supersede is a corpus fix: it changes documents.status
    and so corpus_version. The freeze rule covers every change except the fix itself.'
- issue_id: I-009
  category: unverifiable-claim
  severity: medium
  description: 'With a nondeterministic generator, a 2-of-3 failure before and 2-of-3
    success after can happen with no fix at all: a question with a true ~50% pass
    rate passes the before/after pattern about 25% of the time. The SPEC calls the
    result passthrough of ''a fix'' (§1) without stating this false-positive rate
    or requiring that the before runs show a stable failure. At minimum, state the
    chance level so a passthrough is not read as evidence that the fix worked.'
  status: accepted
  disposition_reason: §1 states the chance rate. With all 3 before runs failing and
    2 of 3 after runs passing, a fix that changes nothing passes at most about 7.7%
    of the time (at a true pass rate near 0.36); with 2 of 3 before it was 25%. §1
    says a passthrough records that the path ran once, not that the fix worked.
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
  status: accepted
  disposition_reason: The candidate id is now random (retention_key is an unsalted
    sha256 of the text, so its prefix is query-derived). from_user_query label files
    are part of the raw layer and are covered by expiry.json; only record.json survives
    expiry. Keeping a label past retain_days requires the owner's promotion review
    (§7-5).
- issue_id: I-011
  category: untestable-requirement
  severity: medium
  description: 'The expiry rule (§3.3 and the ''U3 만료'' test row) says the raw layer
    is deleted and abandoned: expired is written when expires_at passes before after-3,
    but no component or schedule is named to do it. Files under tests/eval/local are
    gitignored local files, not DB rows that purge_schedule covers. Without a named
    enforcer the test row has nothing to test, and expiry depends on someone remembering.'
  status: accepted
  disposition_reason: 'Named the enforcer: scripts/improvement_loop.py (built in U2)
    reads expiry.json and deletes expired files at the start of every command, and
    task up calls its expire command. The U3 expiry test row moves the clock and checks
    deletion and the abandoned marker.'
- issue_id: I-012
  category: unverifiable-claim
  severity: low
  description: The canary check for search-side fixes (§3.4) runs nexus canary run
    over the ko_eval_packa 45-question label set. §0.4-3 dismissed the answer harness
    because it 'looks at a different corpus'. If Pack A's corpus is not tenant T,
    the canary has the same blind spot for T. State which tenant/corpus the canary
    covers relative to T, or narrow the claim that it shows 'what changed outside
    the fixed question'.
  status: accepted
  disposition_reason: §3.4 now says the canary covers ko_eval_packa's 45 fixed questions,
    not T, and calls hybrid_search directly like the harness. It is kept as a side
    record of whether a search fix moved results on the fixed evaluation corpus and
    whether a version value explains it. It is not a passthrough condition and says
    nothing about the fixed question.
- issue_id: I-013
  category: adr-contradiction
  severity: low
  description: §1 says U1 'creates no new surface' and therefore needs no demand signal
    under ADR-0002's demand-pull discipline. U1 still adds a new principal R and a
    new tenant T-replay (with cross-tenant read_tenants), and turns on text retention
    for T, which carries a privacy cost. Under ADR-0002 that is a capability gated
    on a signal. Either name the signal U1 is justified by, or reword the justification
    instead of calling it 'one line of config'.
  status: accepted
  disposition_reason: '§1 now says U1 starts without a signal and has a privacy cost:
    it adds two principals and the T-replay tenant and turns on retention for T. Its
    justification is that U1 is how the intake signal is observed, and the 14-day
    stop rule bounds it.'
- issue_id: I-014
  category: undefined
  severity: low
  description: 'The 14-day decision (§3.2) gives continuation and stop rules only
    for outcome ③ (no candidate: re-review after 3 rounds, stop after 6). Outcomes
    ① (no intake) and ② (retention failure) say only to diagnose, with no repeat count
    and no stop rule, so the SPEC can stay in U1 indefinitely. Give ①/② the same bounded
    escalation.'
  status: accepted
  disposition_reason: §3.2 now stops the SPEC and returns it to the owner when outcome
    ① or ② repeats in two consecutive 14-day windows.
- issue_id: I-015
  category: risky-assumption
  severity: low
  description: search_fingerprint is 'a function of runtime config' (§2.1). The SPEC
    assumes a search-config fix shows up in it during the window, but does not say
    whether config.yaml edits are picked up by --reload (which usually watches .py
    files) or need task up. If they are not reloaded, the after runs execute the old
    config and ③ sees no change. State the restart procedure for each fix kind.
  status: accepted
  disposition_reason: 'Same change as I-007: every non-corpus fix, including config.yaml
    edits, is committed and brought up with task up instead of relying on --reload.
    The fix-kind table in §3.4 gives the procedure for each kind.'
approved_by: LivingLikeKrillin
approved_at: '2026-12-08T19:21:16Z'
---

