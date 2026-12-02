---
target: SPEC-nexus-followup-answer-reference
critiqued_hash: sha256:a9aeed60c8f9bdb3235c43edff90c39a3dca3d633af5aa694dab663087b10331
critiqued_at: '2026-12-02T11:51:49Z'
issues:
- issue_id: I-001
  category: risky-assumption
  severity: high
  description: '§3.6: the web client sends the last token with every next question,
    not just follow-ups. Once a token is accepted, up to 10 old ref chunks join the
    packet as fill, and the previous-question block is added to the prompt. That happens
    even when the new question has nothing to do with the old one. Nothing detects
    whether a question is a follow-up, and §6 measures follow-up items only. Any regression
    on ordinary questions asked after an answer is never measured.'
  status: accepted
  disposition_reason: §3.4 step 5 applies a token only when the query matches a deterministic
    part reference; otherwise not_referenced and today's path (I8). §6 adds an unrelated
    control arm.
- issue_id: I-002
  category: undefined
  severity: high
  description: Chained follow-ups are not defined. `question` is the issuing request's
    `query` byte for byte. After a follow-up such as '2번 부분을 더 자세히', the next token
    carries that follow-up text, not the original multi-part question. A second follow-up
    ('3번은?') then has no parts to point at, and its refs come only from the follow-up
    answer. The SPEC needs to say whether the original question is carried forward,
    or that chaining is not supported, and test it.
  status: accepted
  disposition_reason: '§3.2 chained follow-ups: a token issued from an answer made
    with an accepted token keeps the incoming question, refs and exp (I9).'
- issue_id: I-003
  category: untestable-requirement
  severity: medium
  description: The adoption rule does not test the goal. §2 says a follow-up should
    be 'as good as asking that part on its own' (standalone ≈ 0.982). §6 keeps the
    feature when `token` − `full` > max(floor, 0.10), so a token arm of about 0.71
    still passes while leaving a gap of about 27 points. Either the goal should be
    restated as 'narrows the gap by ≥ X', or the rule should compare `token` to `standalone`.
  status: accepted
  disposition_reason: §2 restates the goal as narrowing the gap by the §6 bar; the
    adoption row reports standalone − token as the remaining gap.
- issue_id: I-004
  category: adr-contradiction
  severity: medium
  description: §2 says there is no change to retrieval, but §3.4 adds chunks fetched
    by id to the answer packet outside hybrid_search. That is a new path for evidence
    to enter the packet. §0 cites ADR-0008 §3 item 3 and the §5 backstop and leaves
    the 'new search channel' question to the owner, yet no ADR is linked. The non-goal
    claim is made before that ruling exists, and the ADR-0008 clauses cannot be checked
    from this document.
  status: accepted
  disposition_reason: §2 no longer claims no change to retrieval; it names the rewriter
    and hybrid_search as unchanged and points the chunk-by-id path to the owner's
    §0 ruling.
- issue_id: I-005
  category: risky-assumption
  severity: medium
  description: §4 says condition (d) of SPEC-nexus-multi-turn-narration §3.2 is met
    by the deterministic invariant I3 instead of the trial-count rule that condition
    asked for. A SPEC waiving a gate condition of a stamped SPEC is a decision for
    the owner, not one the SPEC can make for itself. The text should present it as
    a proposal for the owner to rule on.
  status: accepted
  disposition_reason: §4 presents meeting (d) by I3 as a proposal for the owner; if
    not accepted, (d) stands and a trial-count rule is needed before approval.
- issue_id: I-006
  category: risky-assumption
  severity: medium
  description: The design assumes chunk ids stay stable for the 24-hour token life
    and across the §6 measurement. Periodic re-ingestion can replace chunk ids. Refs
    would then drop silently and only show up in refs_dropped. In §6, tokens built
    from frozen first answers depend on ko_eval_packa chunk ids matching the frozen
    packets. There is no check that they still match, and no rule that sets a run
    aside when refs_dropped is above zero.
  status: accepted
  disposition_reason: §6 checks every ref chunk exists and passes policy before any
    run and stops otherwise; runs with refs_dropped above zero are reported. Production
    drops are counted in followup.refs_dropped.
- issue_id: I-007
  category: missing-invariant
  severity: medium
  description: The ref fetch applies the 'full policy filter' as a list of four predicates
    written out again. No invariant says it must use the same policy predicate or
    function that hybrid_search uses. If the two copies drift, for example when a
    new quarantine or status rule is added to one only, the ref path could let in
    chunks that search would filter out. I4 tests only the four listed cases.
  status: accepted
  disposition_reason: §3.4 requires the policy helpers the existing fills use (tenant_predicate,
    auth/clearance.py, doc-type exclusion); I4 adds a test that fails on a private
    predicate.
- issue_id: I-008
  category: risky-assumption
  severity: medium
  description: Binding is by principal name (§3.4 step 4). If the web surface authenticates
    many users as one shared principal, or a service principal, every user holding
    the same scope and clearance can replay another user's token. That would put their
    previous question into the prompt. The SPEC does not state that web principals
    are per person, though Slack is excluded for exactly this reason.
  status: accepted
  disposition_reason: §8 states binding is to a principal, not a person, and what
    a shared principal exposes; §3.2 makes the token a bearer value that is never
    logged (I7).
- issue_id: I-009
  category: risky-assumption
  severity: medium
  description: The refs cap is filled in order of first citation, and every chunk
    sharing a cited title goes in. One heavily chunked document cited first can use
    up all 10 slots, leaving the later parts with no refs. A follow-up on part 3 or
    later then gets nothing from the token. Chunks from another document that only
    shares the title also qualify. A per-part or per-title allotment is not considered.
  status: accepted
  disposition_reason: §3.3 caps refs at 3 per cited title before taking the next title.
- issue_id: I-010
  category: undefined
  severity: medium
  description: '''Canonical JSON'' for the HMAC is not defined: key order, whitespace,
    unicode escaping of the Korean `question`, or number formats. It is also not stated
    whether the MAC is checked over the received bytes or over a re-encoding. Constant-time
    comparison is not required. There is no key id or rotation path for NEXUS_ANSWER_TOKEN_KEY.'
  status: accepted
  disposition_reason: §3.2 defines payload bytes (sorted keys, compact separators,
    ensure_ascii off, integer times), MAC over received bytes with hmac.compare_digest,
    and a kid; rotation ends old tokens within 24 hours.
- issue_id: I-011
  category: undefined
  severity: low
  description: Binding requires the read scope (`tenants`) to be 'equal', but it is
    not said whether that means an ordered list or a set. The same is unstated for
    how clearance is compared. A list compared in a different order would reject a
    valid token as other_principal.
  status: accepted
  disposition_reason: §3.4 step 4 compares read scope as a set and clearance as an
    exact string.
- issue_id: I-012
  category: undefined
  severity: low
  description: 'Adding up to 10 ref chunks on top of the existing fills raises prompt
    size. The SPEC says nothing about context or packet budget limits, or what happens
    when they are exceeded. The interaction with over_cap reporting from #80 is not
    addressed either.'
  status: accepted
  disposition_reason: §3.4 states the packet grows by at most 10 chunks and the existing
    per-snippet limits apply. over_cap concerns answer length, not prompt size, so
    it is unaffected.
- issue_id: I-013
  category: unverifiable-claim
  severity: low
  description: §1 and §6 rest on the 2026-12-03 baseline audit and plan, which are
    dated after today (2026-12-02). The numbers (0.612, 0.982, 37 of 170, 81 of 341)
    and the items.json sha256 cannot be checked until those records exist. §1 also
    gives the gap as '37 points' but the floor as '9.8', so the units are mixed.
  status: accepted
  disposition_reason: '§1 now says 9.8 points and names PR #82 as where the baseline
    plan and audit are; they are not on master until it merges.'
- issue_id: I-014
  category: undefined
  severity: low
  description: 'The prompt rule that ''n번 refers to the parts of the previous question
    in the order asked'' assumes two things: the previous question has numbered parts,
    and the answer''s parts follow the question''s order. Neither SPEC-nexus-answer-format-multi-part''s
    ordering nor the case of an unnumbered question is covered. There is no test for
    a question with no parts.'
  status: accepted
  disposition_reason: §3.4 prompt rule ties part order to SPEC-nexus-answer-format-multi-part
    and says a question without separate parts is context as a whole.
- issue_id: I-015
  category: risky-assumption
  severity: low
  description: §6's floor uses only the full arm's run-to-run range, while the token
    arm adds its own variance, because prompt and packet both change. A single-arm
    floor may understate noise in the `token` − `full` difference that the decision
    depends on.
  status: accepted
  disposition_reason: §6 floor is now max(range of full, range of token, 1/34).
- issue_id: I-016
  category: risky-assumption
  severity: low
  description: There is no revocation, and binding is by name. If a principal is deleted
    and later re-created with the same name, scope and clearance, it inherits the
    old tokens within the 24-hour window.
  status: rejected
  disposition_reason: A principal re-created with the same name, scope and clearance
    can already read every ref chunk, and refs are fetched under current policy. What
    remains is the previous question, which requires holding the token; §8 records
    binding to a principal and the 24-hour window.
approved_by: LivingLikeKrillin
approved_at: '2026-12-02T12:44:17Z'
---

