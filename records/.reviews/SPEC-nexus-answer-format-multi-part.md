---
target: SPEC-nexus-answer-format-multi-part
critiqued_hash: sha256:9c7a92e9616f1cb34012e72c4d4da2042b83239481564f57fd307ab2749979fc
critiqued_at: '2026-12-02T03:11:32Z'
issues:
- issue_id: I-001
  category: missing-invariant
  severity: high
  description: I4 says every existing test of SPEC-nexus-answer-format-profile still
    passes, yet I1 requires removing the phrase '주된 판단 하나에 먼저' ('answer the main judgement
    first'). Any existing test that checks the old item 5 or item 2 wording must fail
    or be edited. That means I4 is either false or depends on silently rewriting the
    approved SPEC's tests. The doc should list which existing tests are changed or
    replaced, and say how the stamped SPEC body (which still shows the old items)
    relates to those tests.
  status: accepted
  disposition_reason: I4 now states that no existing test checks the wording of items
    2 or 5 (they check sources, cap and versions), so all pass unchanged; the stamped
    body stays the record of 2026-12-01 and this amendment is the current text (§4).
- issue_id: I-002
  category: risky-assumption
  severity: high
  description: 'The goal is that the brief answer covers each part, but the measurement
    shows only 48/130 answers covering all three parts, against 72/130 with no profile.
    Only 31/130 have an ''ask next'' line. So roughly 51 answers neither cover every
    part nor defer the missing ones: parts are dropped without notice. The design
    treats the per-part text as success without addressing that silent omission. No
    invariant or threshold bounds it.'
  status: accepted
  disposition_reason: §2 now defines 'all three parts covered' as every required fact
    group present; an answer can address a part and miss one detail, so parts outside
    that column are not necessarily dropped silently.
- issue_id: I-003
  category: untestable-requirement
  severity: medium
  description: 'Deferral is allowed ''only if writing every part this way would exceed
    the cap''. That depends on the model predicting its own output length in characters
    before it writes, which nothing in the system enforces or checks. I1 and I2 only
    check that the prompt contains certain text. No invariant or test checks the behavior:
    that deferral happens only when the cap would be exceeded, or that every part
    is answered when it fits.'
  status: accepted
  disposition_reason: §4 states that the deferral condition depends on the model's
    own length and cannot be unit-tested; §6 now holds a behavioural check with bounds.
- issue_id: I-004
  category: unverifiable-claim
  severity: medium
  description: The facts-share threshold is said to pass (0.840 vs 0.912, floor 0.078),
    while the doc also says the result is 'within the noise range' and the old text
    missed by 0.003. The doc gives no noise estimate (no repeat runs, variance or
    interval). A pass inside the noise band is used as evidence the change is safe.
  status: accepted
  disposition_reason: §2 now gives the pre-registered floor and how it was derived
    (range of ten runs or one answer), and says the pass is not evidence of safety
    on facts.
- issue_id: I-005
  category: unverifiable-claim
  severity: medium
  description: '''That remaining loss comes from writing short. The cap is not the
    cause'' is a causal claim backed only by median length (~1,180 vs 1,800). No arm
    varied the cap or the length instruction to isolate the cause. It is stated as
    a finding rather than a hypothesis.'
  status: accepted
  disposition_reason: The cause of the remaining loss is now stated as a hypothesis
    that no arm isolated (§2).
- issue_id: I-006
  category: undefined
  severity: medium
  description: The counts are not explained. 130 answers from 13 composite questions
    implies 10 runs per question, but run count is never stated. '529 of 530 answers
    were within the cap' does not match any arm total given (130 composite + 40 single
    = 170 per arm, 390 composite across three arms). The denominators can't be reproduced
    from the doc.
  status: accepted
  disposition_reason: §2 now states ten runs per arm (130 answers) and that 529/530
    counts 130 composite and 400 Pack A answers of the per-part run.
- issue_id: I-007
  category: undefined
  severity: medium
  description: I1 covers 'the brief and brief-detail profile texts', but the brief-detail
    profile appears nowhere else in the doc, and the title, goal and design only mention
    the brief profile. The doc doesn't say whether brief-detail was measured or why
    it gets the same change.
  status: accepted
  disposition_reason: 'New §3.4: brief and brief-detail share one profile text, so
    both change; only brief was measured, and brief-detail''s larger cap meets the
    deferral condition less often.'
- issue_id: I-008
  category: undefined
  severity: medium
  description: 'How item 1 (lead with the conclusion) and item 5 interact for multi-part
    questions is not defined. Item 2 says item 5 ''applies instead'', but it is unclear
    whether a single overall conclusion still comes first or whether each part''s
    one-sentence answer replaces it. Also undefined: what counts as a question that
    ''asks several things'' outside the artificial numbered-list composites.'
  status: accepted
  disposition_reason: Item 2 now says item 1 still applies and the per-part answers
    follow the opening; 'asks several things' is the model's reading, as under the
    current item 5 (§3.1).
- issue_id: I-009
  category: risky-assumption
  severity: medium
  description: All multi-part evidence comes from synthetic composites, each made
    of three independent Pack A questions in a numbered list. Real multi-part questions
    (clauses in prose, dependent sub-questions, two parts or more than three) may
    behave differently. The design assumes the result generalises with no check.
  status: accepted
  disposition_reason: Synthetic composites are named as a limit in §5; prose and dependent
    multi-part questions are not checked.
- issue_id: I-010
  category: scope-creep
  severity: low
  description: New item 5 adds a rule that parts the evidence does not answer 'are
    said to be absent, never offered as a next question'. The old item 5 only covered
    parts the evidence answers. This new rule about unanswered parts may overlap with
    or change abstention behavior defined elsewhere in profile §3.3, which contradicts
    the claim that only items 2 and 5 change.
  status: rejected
  disposition_reason: The sentence about parts the evidence does not answer is already
    in profile §3.3 item 5 ('Parts the evidence does not answer are said to be absent,
    never offered as a next question'); the amendment keeps it unchanged and now says
    so (§3.1).
- issue_id: I-011
  category: missing-invariant
  severity: medium
  description: §3.3 says prompt_version changes because it covers the assembly module,
    while default prompt hashes stay the same. Answers without a profile will then
    be recorded under a new prompt_version even though their prompt is byte-identical.
    No invariant keeps those records comparable across the version change, which can
    split before/after aggregation for requests that never changed.
  status: accepted
  disposition_reason: §3.3 now notes that unprofiled rows get a new prompt_version
    as with every prompts.py change, and that comparisons across it use the frozen
    default prompt hash.
- issue_id: I-012
  category: untestable-requirement
  severity: medium
  description: §6 requires no run after merge and only asks a future measurement to
    'report' the 'ask next' rate and the all-parts coverage rate. It sets no threshold,
    regression bound or rollback condition for either number. There is no stated outcome
    that would show the amendment failed.
  status: accepted
  disposition_reason: §6 now sets bounds for the next composite measurement ('ask
    next' at most 45/130, all parts covered at least 38/130) and the reopen rule if
    either is missed.
- issue_id: I-013
  category: undefined
  severity: low
  description: T1–T5 are referenced ('T1–T4 held', 'T5, meaning after deletion') but
    not defined in this doc. Whether the amendment is accepted depends on criteria
    found only in the linked audit plan.
  status: accepted
  disposition_reason: §2 now lists T1-T5 as fixed in the plan.
- issue_id: I-014
  category: undefined
  severity: low
  description: '''Missing fact groups (of 790)'' is not defined: what a fact group
    is, why 790, and whether the total is per arm or shared across arms.'
  status: accepted
  disposition_reason: §2 now defines a fact group and derives 790 as 79 groups over
    ten runs, per arm.
approved_by: LivingLikeKrillin
approved_at: '2026-12-02T03:56:58Z'
---

