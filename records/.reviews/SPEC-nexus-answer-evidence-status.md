---
target: SPEC-nexus-answer-evidence-status
critiqued_hash: sha256:7c92224646e4c0c5cf2c436cc5c7ec67176d9434e1834bb0c66cd061b3940121
critiqued_at: '2026-11-29T04:51:03Z'
issues:
- issue_id: I-001
  category: adr-contradiction
  severity: high
  description: ADR-0012 requires 'a new SPEC with a named consumer first and a column
    second'. None of the three consumers in §4.3 meets that. (1) 'API clients' names
    no actual client that will read the field. (2) `search_log` is the column being
    added, so it cannot also be its consumer; this is circular. (3) `v_image_gap_signal`
    is explicitly deferred to the owner (§8 Q3), so it is not yet a consumer. The
    §0 claim that 'This SPEC names three consumers' therefore does not satisfy the
    successor condition.
  status: accepted
  disposition_reason: Consumers are now the web chat label, the response fields and
    the offline probe scorer; the search_log column is removed.
- issue_id: I-002
  category: adr-contradiction
  severity: high
  description: '`evidence_status` is, in substance, a live-path measure of evidence
    sufficiency. The only difference is that it comes from the answering LLM instead
    of a separate judge. ADR-0012 reversed migration 012 because a sufficiency observation
    was recorded with no consumer, which ADR-0002''s ''taste = subtraction'' forbids.
    The SPEC does not explain why a self-reported sufficiency column in `search_log`
    will not become the same unconsumed maintenance surface, with no review date and
    no reversal arm like the old §2.2h.'
  status: accepted
  disposition_reason: No search_log column is added; a column needs its own successor
    SPEC with a named reader.
- issue_id: I-003
  category: adr-contradiction
  severity: medium
  description: §2.2 says 'Nothing in the system is gated on the field'. But the first
    consumer in §4.3 is a client that shows a 'not found in the documents' state instead
    of treating the text as an answer. That is branching on the LLM's own verdict
    at a Nexus-controlled surface (the web client, ADR-0010 hop 5). It conflicts with
    ADR-0002's 'system decides, LLM narrates'. Under that reading the LLM, not the
    system, decides whether the answer is presented as found.
  status: accepted
  disposition_reason: null
- issue_id: I-004
  category: risky-assumption
  severity: medium
  description: §2.1 cites ADR-0010 as precedent for treating the LLM self-report as
    a 'lower tier'. ADR-0010 is still Draft. It also governs the provenance of chunk
    text extracted from images, not model self-assessments. It defines the tier as
    a stored enum that must survive six named hops, each with a test. This SPEC defines
    no tier field, no tier values and no per-hop test for `evidence_status`, so 'recorded
    and shown as that, a lower tier' is a label with no mechanism behind it.
  status: accepted
  disposition_reason: 'The ADR-0010 precedent is dropped. The remark that ADR-0010
    is Draft is false (front matter: status accepted) and was not acted on.'
- issue_id: I-005
  category: missing-invariant
  severity: medium
  description: ADR-0010 §3.1 states that 'a value produced by a model is unreadable
    without the model's name'. The new `search_log.evidence_status` column is not
    required to be stored with the model identity and `prompt_version` that produced
    it. Once the prompt or backend changes, older values cannot be told apart or audited.
  status: accepted
  disposition_reason: null
- issue_id: I-006
  category: adr-contradiction
  severity: medium
  description: §2.3 rejects overloading `abstained` because 'it would mix a code fact
    with the LLM's report'. Yet §2.1 sets `evidence_status = not_in_evidence` whenever
    `abstained` is true. That puts a code fact into the field defined as the LLM's
    report, the same mixing in the other direction. A reader of `evidence_status`
    cannot tell an LLM statement from a code short-circuit.
  status: accepted
  disposition_reason: null
- issue_id: I-007
  category: untestable-requirement
  severity: medium
  description: The streaming hold-back in §4.2 cannot be exercised in Unit 1. §4.2
    says the keyless bridge returns the whole answer at once, and §6 rules out paid
    runs. Its latency cost and its parse parity with the non-streaming path therefore
    can never be measured under this SPEC, yet Unit 2 ships it. The 'fixed character
    budget' is also never given a value or chosen by any criterion.
  status: accepted
  disposition_reason: null
- issue_id: I-008
  category: undefined
  severity: medium
  description: The 'fixed pattern' for the status line is not specified. It is unclear
    whether case, leading whitespace, markdown emphasis, a prefix like 'Status:',
    or Korean text are tolerated. On `unparseable` the text is returned unchanged,
    so a near-miss status line reaches the reader verbatim. Nothing requires the streaming
    and JSON parsers to give identical results on the same output.
  status: accepted
  disposition_reason: null
- issue_id: I-009
  category: missing-invariant
  severity: medium
  description: §3.2 does not bound `partial` on the positive arm. §1 shows that answers
    routinely state the scope of their evidence (`refuses` fired on 32-39 of 39 full-packet
    answers). The LLM could therefore label most full-packet answers `partial` and
    still pass every criterion, which makes the field uninformative. On the negative
    arm, `partial` counts as success even though the answer was removed entirely.
  status: accepted
  disposition_reason: null
- issue_id: I-010
  category: undefined
  severity: medium
  description: The Unit 1 gating logic contradicts itself. §0 says Unit 2 opens only
    after Unit 1 'passes criteria written before its runs'. §3.3 step 5 makes it an
    owner decision. §3.2 says 'A failure ends the attempt' but also allows 'one revision
    of the prompt wording'. It is unclear whether the revision resets the six runs,
    and whether it changes which pre-registered criteria apply.
  status: accepted
  disposition_reason: null
- issue_id: I-011
  category: risky-assumption
  severity: medium
  description: §3.2 calls the criteria 'proposed values for the owner, committed before
    any run'. But owner acceptance (§8 Q2) is not a step in §3.3, which goes from
    committing the criteria straight to running. Criteria could be committed and the
    runs made before the owner accepts them, which weakens the pre-registration.
  status: accepted
  disposition_reason: null
- issue_id: I-012
  category: unverifiable-claim
  severity: medium
  description: §2.2 states flatly that the change 'does not withhold, shorten or change
    any answer'. Yet §7 concedes it is not known 'whether the line changes how the
    answering LLM answers'. Requiring a self-classification first can change what
    the model generates. The claim is only bounded by the 'within 1' delivery criterion,
    which allows a regression from 39 to 37 or 38.
  status: accepted
  disposition_reason: null
- issue_id: I-013
  category: undefined
  severity: low
  description: 'The scoring of ''rows that deliver every required fact'' (baseline
    38-39 of 39) is not stated: blind human reading, the existing harness scorer,
    or something else. Nor is it stated which prompt, placement or run the baseline
    comes from. Given the run-to-run variance, ''within 1 of the current prompt''s
    count'' is ambiguous.'
  status: accepted
  disposition_reason: null
- issue_id: I-014
  category: undefined
  severity: low
  description: The negative-arm population is '33 labels at last count', so it is
    not fixed. With 33 rows, '95% of rows' means at least 32, which allows only one
    miss, but this is not stated. If the label count drifts between runs, the threshold
    changes after registration.
  status: accepted
  disposition_reason: null
- issue_id: I-015
  category: missing-invariant
  severity: low
  description: 'The `search_log` migration does not define `evidence_status` for older
    rows (NULL?), for search-only rows with no answer, or for rows written by `cli.py`
    and `a2a/server.py`. ADR-0012 shows the cost of exactly this ambiguity: 012''s
    ''NULL means older'' invariant broke during the apply window.'
  status: accepted
  disposition_reason: null
- issue_id: I-016
  category: scope-creep
  severity: low
  description: It is not stated whether the A2A answer path emits `evidence_status`.
    ADR-0004 and ADR-0010 §4 forbid extending the A2A payload without a pulling consumer,
    so the SPEC should exclude A2A explicitly.
  status: accepted
  disposition_reason: null
- issue_id: I-017
  category: undefined
  severity: low
  description: '`partial` is defined as ''some asked parts are not in the evidence'',
    but the SPEC does not say what counts as an asked part in a single-fact question.
    §8 Q4 leaves two versus three values open, yet the §3.2 criteria and the parser
    depend on the three-value set being fixed before the runs.'
  status: accepted
  disposition_reason: null
- issue_id: I-018
  category: risky-assumption
  severity: low
  description: Changing the answer prompt changes `prompt_version`. That breaks comparability
    with existing answer-quality harness baselines (Pack B, the 2026-11-29 probes).
    The SPEC does not say whether those baselines are re-run or whether the change
    is recorded as a boundary.
  status: accepted
  disposition_reason: null
- issue_id: I-019
  category: risky-assumption
  severity: low
  description: '§0 treats ADR-0012''s successor condition as binding, but ADR-0012
    is still Proposed (status: Proposed). The gate declaration rests on an unapproved
    record and does not say what happens if ADR-0012''s wording changes on approval.'
  status: rejected
  disposition_reason: 'ADR-0012 front matter is status: accepted, not Proposed.'
approved_by: LivingLikeKrillin
approved_at: '2026-11-29T05:51:24Z'
---

