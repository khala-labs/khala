# Answer format profile — does the cap cause the detail loss on multi-part questions? Measurement plan

**Spec:** [`specs/SPEC-nexus-answer-format-multi-part.md`](../specs/SPEC-nexus-answer-format-multi-part.md) §2, §5.
**Previous run:** [2026-12-02 per-part rule](../audit/2026-12-02-answer-format-multi-part-rule.md).

That run left a gap on the 13 composite three-part questions:

- 129 of 790 required fact groups were missing with `brief`;
- 71 were missing without a profile.

The `brief` answers stayed near 1,180 visible characters against a cap of 1,800. The SPEC records the cause
as a hypothesis: it may be the length the model chooses rather than the cap. No arm has varied the cap.

This plan is committed **before** the run. Its numbers are not changed after results are seen.

## 1. Question and design

Does a larger cap bring the missing details back?

- **The arm.** `brief-detail` shares the profile text with `brief`, including the per-part items 2 and 5
  merged in #77. Only the cap differs: 3,000 instead of 1,800. It is the one existing arm that changes
  the cap alone.
- **Material.** The 13 composite questions, with the stored evidence of 2026-12-02.
- **Runs.** `brief-detail` 10 × 13.
- **Script.** It is recorded by `scripts/answer_format_remeasure.py` with
  `ANSWER_FORMAT_PROFILE=brief-detail` and `ANSWER_FORMAT_OUT=answer-format-2026-12-02-cap`.
- **Comparisons.** The run is compared with recordings already made, not re-run.
  - **No profile:** the ten runs of 2026-12-02 (71 missing groups, facts share 0.912).
  - **`brief` with the per-part text:** the ten runs of 2026-12-02 (129 missing, 0.840).
  - The evidence, the backend and the text are the same in all three. Only the cap differs between
    `brief` and `brief-detail`, and only the profile between those and no profile.
- **Backend.** The keyless bridge only, so there is no cost.
- **Failed runs.** A run with any `llm_failed` answer is re-run whole.

## 2. Decision rule (pre-registered)

The measure is missing fact groups out of 790, counted per part as in the SPEC.

| Outcome for `brief-detail` | Reading | Next step |
|---|---|---|
| ≤ 100 missing (recovers at least half of the 58-group gap) | The cap drives the loss | Measure a cap that grows with the number of parts, or send multi-part questions to the larger profile |
| ≥ 115 missing | The cap is not the lever. The loss comes from the shape the text asks for: one sentence and one or two points per part | Change the per-part wording, for example the number of points per part, and measure that |
| 101–114 missing | Inconclusive | Report it and do not act on it |

**Reported, not decided on:**

- facts share;
- the median of visible characters;
- answers within 3,000;
- answers with an "ask next" line;
- answers covering every part;
- shortening outcomes;
- median generation time.

## 3. Outputs

- **Recordings.** `nexus/tests/eval/local/answer-format-2026-12-02-cap/` (local, not committed).
- **Report.** `records/audit/2026-12-02-answer-format-cap-test.md`.
