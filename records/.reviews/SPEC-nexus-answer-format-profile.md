---
target: SPEC-nexus-answer-format-profile
critiqued_hash: sha256:fcd42370e459e849f511bc3547bd66975ff66a9e6c87f4e3a125a32f87006f73
critiqued_at: '2026-12-01T11:28:05Z'
issues:
- issue_id: I-001
  category: undefined
  severity: high
  description: §3.1 says `brief` and `brief-detail` share the same profile text and
    differ only in `max_chars`, and §3.2 replaces the closing line with "프로필의 크기 안에서
    답하세요". The SPEC never says whether or how the numeric cap is put into the prompt.
    If it is not, the model cannot tell the two profiles apart, and the 1800 vs 3000
    cap is enforced only by non-streaming shortening, never in the stream. If it is,
    the prompt depends on a config value that `prompt_version` does not cover (§2),
    and `profile_text_version` does not cover it either.
  status: accepted
  disposition_reason: Profiles are now code constants holding text and cap; the cap
    is written into the prompt, so prompt_version covers it (§3.1).
- issue_id: I-002
  category: missing-invariant
  severity: medium
  description: '§3.5 step 5 rejects a shortening that loses every verified citation.
    But the profile puts all citations in the end sources block, and §3.5 step 3 re-attaches
    that block unchanged. A profiled answer that follows the profile can never lose
    its verified citations, so the check never fires in the main case. Nothing guards
    the case it was meant for: citations the body still needs, such as inline citations
    written despite the profile.'
  status: accepted
  disposition_reason: Step 5 now guards inline citations whose document is not in
    the re-attached sources block (§3.5).
- issue_id: I-003
  category: risky-assumption
  severity: medium
  description: The locked-marker list includes very common Korean endings and particles
    (`없습니다`, `에만`, `경우에`, `다르게`, `제외`). §3.5 says a false match 'only keeps an extra
    unit'. But because these markers are so frequent, many units will be locked, the
    result will often stay over the cap, and the original will be returned. Shortening
    could fail most of the time. No acceptance measure reports how often shortening
    is attempted but returns the original because of locked units.
  status: accepted
  disposition_reason: Marker list narrowed to explicit qualifiers; shorten_outcome
    reports locked_over counts in §6 item 3.
- issue_id: I-004
  category: undefined
  severity: medium
  description: §3.5 step 1 splits paragraphs into 'sentences', but no rule for Korean
    sentence boundaries is given. It does not say how to treat decimals, abbreviations,
    `다.` inside quotes, citations at the end of a sentence, or lines with no terminal
    punctuation. Splitting byte for byte (I5) and the marker locking both depend on
    this boundary.
  status: accepted
  disposition_reason: Sentence boundary defined, aligned with format_compliance.sentence_count;
    I14 added.
- issue_id: I-005
  category: undefined
  severity: medium
  description: '§3.4 removes the sources block from the count and says citation syntax
    is ''handled with `citation_syntax`''. It does not say whether inline `[출처: …]`
    brackets left in the body count toward `visible_chars` or are removed. A model
    that cites inline despite the profile could be pushed over the cap by citation
    text.'
  status: accepted
  disposition_reason: Inline citations in the body are counted as visible text (§3.4,
    I4).
- issue_id: I-006
  category: untestable-requirement
  severity: medium
  description: In §6 item 6, a single changed-meaning case blocks the release, but
    the size and selection of the 'sample of shortened answers' are not defined. Without
    them the gate can be passed by reading a tiny sample. The same applies to the
    'labelled cases' in §6 item 5.
  status: accepted
  disposition_reason: 'Sample sizes fixed: 30 labelled answers for shape, 20 shortened
    answers for meaning, seeded (§6 items 7-8).'
- issue_id: I-007
  category: undefined
  severity: medium
  description: §6 runs the no-profile arm ten times to get a noise floor (range).
    It does not say how many times the profile arm runs, or how its result is compared
    with that range (a single run, a mean, a majority over runs). That leaves the
    comparisons in items 3 and 4 open to interpretation.
  status: accepted
  disposition_reason: Profile arm also runs ten times; comparison of means against
    the noise floor defined (§6 item 2).
- issue_id: I-008
  category: unverifiable-claim
  severity: low
  description: §3.5 justifies the 20-second shortening budget as keeping a profiled
    answer 'within about half a minute after a typical first generation'. No measured
    generation latency is cited, and the keyless bridge (with concurrency and queue
    waits) may be much slower. The claim is not measured, and §6 has no latency check.
  status: accepted
  disposition_reason: Latency claim removed; timeout is a config default and latency
    is reported per backend (§3.5, §6 item 6).
- issue_id: I-009
  category: undefined
  severity: low
  description: §3.8 says the `format` block carries `shorten_usage`, but the field
    list of `format_report` in §3.7 leaves it out. The I-tests do not pin the response
    block's full key set, so the two sections can drift apart.
  status: accepted
  disposition_reason: shorten_usage and shorten_outcome added to the format block;
    I13 pins the key set.
- issue_id: I-010
  category: untestable-requirement
  severity: low
  description: 'I4 asks for a test case of ''a stream split across deltas'', but §3.6
    and §3.7 compute `visible_chars` once, on the final assembled text, for the final
    event. The SPEC does not say what behaviour a split across deltas is supposed
    to show: incremental counting, or only that the reassembled text is counted the
    same.'
  status: accepted
  disposition_reason: Stream counting defined on the assembled final text, equal to
    the non-streaming count (§3.6, I4).
- issue_id: I-011
  category: risky-assumption
  severity: low
  description: §5 leaves out who may use which profile and accepts that any principal
    can trigger a second paid model call. There is no recorded cost cap or switch
    to turn shortening off. The only cost control is the recorded `format_shorten_cost_usd`,
    which is read after the fact.
  status: accepted
  disposition_reason: answer.shorten_enabled switch added (I15); per-principal limits
    stay out of scope and are stated in §5.
- issue_id: I-012
  category: undefined
  severity: low
  description: Only the stream has a pre-registered size threshold (§6 item 2, at
    least 90%). For non-streaming answers, 'share within the cap before and after
    shortening' is measured with no pass/fail threshold, so the size goal for the
    main, shortened path cannot fail.
  status: accepted
  disposition_reason: 'Non-streaming threshold pre-registered: at least 95% within
    the cap after shortening (§6 item 3).'
approved_by: LivingLikeKrillin
approved_at: '2026-12-01T11:38:03Z'
---

