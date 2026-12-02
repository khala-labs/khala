---
target: SPEC-nexus-answer-format-no-shortening
critiqued_hash: sha256:4cc10e7b32ec04efaee9e97917fb8fe3c20ceaa0c2bd6f1b88608d8a8003a4e4
critiqued_at: '2026-12-02T08:44:40Z'
issues:
- issue_id: I-001
  category: unverifiable-claim
  severity: medium
  description: '§2 says ''9 of 2,210 profiled answers were over the cap'' and then
    ''This count includes 40 streamed answers.'' Nine cannot include forty, so the
    sentence must mean the 2,210 includes them. It also leaves open whether any of
    the 9 over-cap answers were streamed. The doc should split over-cap counts into
    streamed and non-streamed, and say which denominator the ''about 0.4%'' figure
    uses: 9/2,210 or 9/2,170.'
  status: accepted
  disposition_reason: §2 now says the 2,210 includes 40 streamed answers, none over
    the cap, and gives the rate as 9/2,170 non-streamed.
- issue_id: I-002
  category: unverifiable-claim
  severity: low
  description: §2 says shortening ran only in the last run, with 7 cuts and 1 rejection
    (8 over cap). The total across all five runs is 9 over cap. The doc never says
    where the ninth answer was or why shortening did not run on it, so readers cannot
    check the 0.4% rate against the shortening outcomes.
  status: accepted
  disposition_reason: '§2 now places the nine: one rejected in the per-part run, eight
    in the last run (seven cut, one rejected).'
- issue_id: I-003
  category: risky-assumption
  severity: medium
  description: §3.2 reuses shorten_outcome='still_over' for every over-cap answer
    and says profile §3.7 already gives this value to answers that were never cut.
    The doc does not quote §3.7 to prove it. Recorded rows from before the change
    used 'still_over' when shortening was tried and failed, and after the change it
    means shortening never existed. Old and new rows will mix in analysis without
    any marker. Consider a new value such as 'not_attempted', or state that prompt_version
    is the column that tells the two eras apart.
  status: accepted
  disposition_reason: §3.2 now notes that the streamed path already used not_needed/still_over
    for uncut answers, and that shorten_outcome is not a recorded column, so old and
    new rows do not mix there; old rows are told apart by shortened=true or shortening
    costs.
- issue_id: I-004
  category: undefined
  severity: medium
  description: The 'four format_shorten_* columns' of migration 053 are never named
    (§3.2, I4), so I4 cannot be checked from the doc alone. The doc also does not
    say what is written to `shortened` and these columns for rows without a profile,
    or for streamed rows.
  status: accepted
  disposition_reason: §3.2 now names the four format_shorten_* columns and states
    the values for profiled rows (streamed or not) and for rows without a profile.
- issue_id: I-005
  category: undefined
  severity: medium
  description: §3.3 says prompt_version changes, while I5 says the default prompt
    hashes are unchanged and the text without a profile is byte-identical. The doc
    never says how prompt_version is computed or how it relates to the frozen hashes.
    Readers cannot tell whether a prompt_version bump with identical prompt text is
    intended, or whether it breaks before/after comparisons keyed on prompt_version.
  status: accepted
  disposition_reason: §3.3 now explains that prompt_version fingerprints the assembly
    modules' source, why it moves without a prompt change, and that the frozen default
    prompt hashes are separate.
- issue_id: I-006
  category: missing-invariant
  severity: medium
  description: Removing the `answer:` section and its loader (§3.1, I6) has no stated
    behaviour for configs that still carry `answer.shorten_enabled` or `shorten_timeout_s`.
    That includes the live deployment checkout and any override files. There is no
    invariant on whether unknown keys are ignored silently, warned about, or treated
    as a startup error.
  status: accepted
  disposition_reason: 'New §3.4: load_config rejects no keys, so a config still carrying
    the old keys loads and the keys have no effect.'
- issue_id: I-007
  category: missing-invariant
  severity: low
  description: AnswerResult.shorten_usage and shorten_ms are removed, but no invariant
    says that nothing reads them live. Only the measurement scripts are mentioned
    in §5, and those read recordings. Add a check that no code path touches the removed
    attributes, for example a grep, or a test that builds the response and the search_log
    row.
  status: accepted
  disposition_reason: 'New I7: nothing reads the removed attributes; the recorder
    uses a None default and a test builds a profiled answer and its signals.'
- issue_id: I-008
  category: risky-assumption
  severity: medium
  description: §1 and §5 accept that over-cap answers are sent as generated, with
    no upper bound. If a delivery surface has a hard message limit, such as Slack
    message or block size, an over-cap answer could now fail or be truncated by the
    platform, possibly mid-markup. That would recreate the unpaired-`**` defect §2
    cites against shortening. The doc should state the worst-case length or confirm
    that every surface can carry it.
  status: accepted
  disposition_reason: §5 now states that no surface sends a profile today, that Slack,
    MCP, A2A and the CLI were never shortened, the longest recorded unprofiled answer
    (4,393), and that hard limits are the surface's job as for unprofiled answers.
- issue_id: I-009
  category: undefined
  severity: low
  description: 'In the §3.2 table, the over_cap row says only ''reports the generated
    answer''. It does not say how over_cap is computed: the visible-char count against
    the profile cap, and whether the sources block is included. I2 and I3 depend on
    that definition.'
  status: accepted
  disposition_reason: The §3.2 table now defines over_cap as visible characters of
    the body against the cap, sources block excluded.
- issue_id: I-010
  category: scope-creep
  severity: low
  description: §0 says this amendment changes only the shortening sections of the
    two SPECs. §3.1 also removes the full-text citation check that SPEC-nexus-citation-shape-tolerance
    §3.5 added. The doc does not confirm that this check ran only inside shortening
    and is not shared with the normal validation path. If it is shared, removing it
    changes citation validation for every answer.
  status: accepted
  disposition_reason: New §3.5 confirms the full-text check was defined in answer_format.py
    and called only by shorten; ordinary validation in citations.py does not use it.
- issue_id: I-011
  category: untestable-requirement
  severity: low
  description: I7 says 'every other test of the two amended SPECs still passes', but
    it does not list which tests belong to those SPECs and which count as 'tests of
    shortening'. A test that covers shortening and validation together could be deleted
    under this rule and lose coverage. List the tests removed and the tests kept.
  status: accepted
  disposition_reason: I8 now lists which tests are removed (those whose subject is
    shortening) and which are kept.
- issue_id: I-012
  category: unverifiable-claim
  severity: low
  description: §2 says 20 fresh cut answers 'would take thousands of generations',
    and that is the main cost argument. The doc never says why 20 is the right sample
    size under §6 item 8. It also does not consider a cheaper check, such as running
    a fixed splitter on recorded over-cap answers.
  status: accepted
  disposition_reason: §2 now gives the sample rule (20, or all if fewer), the resulting
    roughly 5,000 generations, and why re-running a fixed splitter on recordings cannot
    test meaning.
approved_by: LivingLikeKrillin
approved_at: '2026-12-02T08:54:15Z'
---

