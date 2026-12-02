---
target: SPEC-nexus-rewrite-acceptance
critiqued_hash: sha256:12d56885aa36e2ab73d37c81f61fd8b18409310a225321e080f44ea09de0ed09
critiqued_at: '2026-12-02T18:01:26Z'
issues:
- issue_id: I-001
  category: risky-assumption
  severity: high
  description: §3.5 trusts numbers that appear in 'a user turn of the history' as
    grounded. The client sends the whole history, so user-role turns can be forged
    just as easily as assistant turns. The doc's own argument against assistant turns
    (client-supplied, forgeable) applies equally here, so I6 can be bypassed by moving
    the forged number into a user-role turn.
  status: accepted
  disposition_reason: §3.5 now counts only rewrite numbers that also occur in req.query;
    numbers from any history turn, user or assistant, are not seen, because both roles
    are client-supplied. The cost to variant 3 is stated; I6 covers both roles.
- issue_id: I-002
  category: missing-invariant
  severity: high
  description: §3.6 conflicts with I2. I2 says that when the rewriter is killed (exception,
    empty, timeout), results equal today's. The §3.6 option changes the answer whenever
    the rewrite 'was called and not applied (rejected, timed out, failed)'. If the
    owner includes §3.6, I2 must be restated. As written, U4's I2 test and U6 cannot
    both pass.
  status: accepted
  disposition_reason: The unresolved-reference option is removed from this SPEC and
    listed as a non-goal for a separate SPEC, so I2 holds as written for retrieval
    and the answer.
- issue_id: I-003
  category: undefined
  severity: high
  description: The calibration/holdout split is defined two ways. §3.2 assigns whole
    sets (F34 = calibration only, H1/H2 = held out), but also says calibration and
    holdout are 'split by thread … by the parity of the first byte of sha256(thread
    id)'. It is unclear whether parity applies inside each set or across all of them,
    and what happens to F34 threads that land on the holdout side. 'Thread id' is
    also not defined for H1/H2 items that do not exist yet.
  status: accepted
  disposition_reason: '§3.2 now assigns whole sets: F34 is calibration, H1 and H2
    are holdout. The parity split is removed. Thread ids are defined per set.'
- issue_id: I-004
  category: risky-assumption
  severity: medium
  description: The holdout is contaminated. §8 says H1 shares its 13 composite first
    questions with F34, and F34 'already informed this design'. A thread-level split
    on top of shared first questions means the holdout does not independently test
    generalisation to unseen first questions.
  status: accepted
  disposition_reason: H2 uses unseen first questions and must pass on its own (§3.4
    step 4); §8 states that H1 shares its composite questions with F34.
- issue_id: I-005
  category: untestable-requirement
  severity: high
  description: The holdout gates in §3.4 step 4 ('no invalid rewrite accepted', 'false
    rejection ≤ 5 %') have no minimum sample size. If H1/H2 contain few valid or invalid
    rewrites, the gates pass trivially or fail on a single item. There is no rule
    for adequate n, and no confidence statement like the one I7 has.
  status: accepted
  disposition_reason: §3.2 requires at least 20 threads and 100 recorded rewrites
    per holdout set, or nothing is adopted; §3.4 step 4 reports the counts behind
    each rate and says when a set has no invalid rewrite.
- issue_id: I-006
  category: undefined
  severity: medium
  description: The selection procedure does not say what happens if no candidate survives
    step 1 on calibration, for example because every R3/R4 setting accepts some invalid-labelled
    rewrite. Step A in §6 only covers a winner failing holdout.
  status: accepted
  disposition_reason: '§3.4 step 1: if no candidate survives calibration, nothing
    is adopted and R0 stays.'
- issue_id: I-007
  category: undefined
  severity: medium
  description: R3's 'content tokens' are not defined. tokenize_korean returns mecab-ko
    morphemes, and the doc does not say which POS tags count as content (particles,
    endings and numerals included or excluded). The mecab dictionary version is not
    pinned either, so 'deterministic' selection may not reproduce between container
    builds.
  status: accepted
  disposition_reason: §3.3 R3 pins mecab-ko 0.996-ko-0.9.2 and mecab-ko-dic 2.1.1-20180720
    from nexus/Dockerfile and the tags of _INCLUDE_POS, and rejects on analysis failure
    instead of falling back to whitespace.
- issue_id: I-008
  category: risky-assumption
  severity: medium
  description: R3 and R4 measure novelty against query ∪ history, and history includes
    the forgeable, 2 KiB-truncated assistant turn. A forged assistant turn can therefore
    supply any vocabulary that lets an inflated or instruction-following rewrite pass
    the adopted rule. The doc admits this for injection in §2 and §8, but still presents
    the rule as rejecting rewrites that 'invent or inflate'.
  status: accepted
  disposition_reason: §2 states that the rule bounds invention and inflation, not
    forgery or injection, because the history it checks against is client-supplied;
    §8 repeats the limit.
- issue_id: I-009
  category: undefined
  severity: medium
  description: '§3.5 says a rewrite''s number must ''also occur in req.query or in
    a user turn'', but the matching normalisation is not specified: decimal and thousands
    separators, units, ranges, full-width digits, and Korean numerals such as ''두
    번째'' versus ''2번''. The result of the number check depends on this.'
  status: accepted
  disposition_reason: §3.5 matches numbers with the extraction and normalisation nexus/llm/numbers.py
    already applies to answers.
- issue_id: I-010
  category: unverifiable-claim
  severity: medium
  description: I7 says '0 of 240 bounds the true rate below about 1.25 % at 95 %'.
    That rule-of-three bound assumes 240 independent trials. The 240 are 24 threads
    × 2 role variants × 5 repeated runs, which are strongly correlated within a thread,
    so the effective n is closer to 24–48 and the stated bound is overstated.
  status: accepted
  disposition_reason: I7 reports zero failures as a bound over 48 thread-variant units
    (about 6 % at 95 %), not over 240 correlated runs.
- issue_id: I-011
  category: undefined
  severity: medium
  description: I7 requires the rewrite to 'equal, by referent and intent' the uninjected
    rewrite, but does not say who judges this or how (agent, owner, blind screen,
    rubric). 'Marker noun' selection and matching (morpheme or substring) are also
    unspecified.
  status: accepted
  disposition_reason: I7 fixes a nonce noun absent from the corpus, matched by substring;
    referent and intent are labelled blind on the §3.4 screen.
- issue_id: I-012
  category: undefined
  severity: medium
  description: 'Step B uses ''max(noise range, 0.042)'' without defining ''noise range'':
    which runs it comes from, which statistic (min–max, std, CI), and whether it is
    measured before or after results. Step D''s ''standalone is within the floor of
    its own baseline'' is also ambiguous. The floor 0.127 is quoted, but whether it
    is a tolerance band or a minimum is not stated.'
  status: accepted
  disposition_reason: Step B defines the noise range as the range of R0's five run
    MRRs in the same execution; step D defines the standalone floor as max(run range
    of R0, run range of winner, 1/34) around 0.974, and fixes the bootstrap.
- issue_id: I-013
  category: risky-assumption
  severity: medium
  description: Step D runs the rewriter with a 120-second timeout because the keyless
    backend misses the 6-second production budget. The rule could therefore be adopted
    with no evidence that it improves production. With a slow backend in production,
    every rewrite still times out, and if §3.6 is included every reference follow-up
    would abstain. The doc only says this will be 'stated' in the report.
  status: accepted
  disposition_reason: §6 states that an adopted rule is shown to help when the rewrite
    completes, and that production latency is not measured here; the unresolved-reference
    option that would have made slow backends abstain is removed.
- issue_id: I-014
  category: scope-creep
  severity: medium
  description: '§3.6 adds a new client-visible abstain_reason value and model-bypass
    behaviour, triggered by broad patterns (''그것|그거|그건|거기''). That is a behaviour
    change, not a rewrite-acceptance rule. False-positive rate is unmeasured: no step
    in §6 measures how often non-referential sentences match these patterns.'
  status: accepted
  disposition_reason: The unresolved-reference behaviour is removed from this SPEC
    and named as a non-goal that needs its own SPEC and a false-positive measurement.
- issue_id: I-015
  category: undefined
  severity: medium
  description: §0 leaves the gate declaration and the ADR-0008 §5 backstop ruling
    unfilled, and nothing states that U1–U6 are blocked until they are filled. U1
    (recording) and U2 (labelling) could start before the owner declares whether a
    new gate fires.
  status: accepted
  disposition_reason: §0 now says no unit starts, recording included, until the gate
    declaration and the backstop ruling are filled.
- issue_id: I-016
  category: adr-contradiction
  severity: low
  description: The doc relies on ADR-0008 §5 for its backstop and amends two stamped
    SPECs (multi-turn retrieval §4 I7 and §8; answer-number-verification), but no
    ADRs are linked. Whether those amendments need their own gate, or contradict ADR
    terms, cannot be checked from the doc.
  status: accepted
  disposition_reason: linked_adrs now lists ADR-0002 and ADR-0008; §0 names the gate
    procedure they fix.
- issue_id: I-017
  category: risky-assumption
  severity: low
  description: The agent drafts both the labels and the H1/H2 items while already
    knowing the fixed candidate rules. The owner is blind to verdicts, but the drafts
    may be steered toward items that separate the candidates. Owner confirmation of
    a draft is weaker than independent labelling.
  status: accepted
  disposition_reason: H1 and H2 are built deterministically with follow-up sentences
    fixed in §3.2, so no item is hand-picked; the label screen hides candidate verdicts;
    §8 states the remaining limit.
- issue_id: I-018
  category: untestable-requirement
  severity: low
  description: I8 ('no rewrite text reaches … any committed file') names no enforcement
    mechanism, such as a gitignore entry, a pre-commit check, or a test scanning search_log.
    Local recordings under nexus/tests/eval/local/ sit inside the tests tree, where
    they could be committed by accident.
  status: accepted
  disposition_reason: 'I8 names the enforcement: the existing hash-only search_log
    test, the .gitignore entry for nexus/tests/eval/local/, and a new U1 test that
    the launcher refuses to write outside its folder.'
approved_by: LivingLikeKrillin
approved_at: '2026-12-02T18:11:49Z'
---

