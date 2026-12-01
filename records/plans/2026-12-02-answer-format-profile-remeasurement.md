# Answer format profile — remeasurement plan

**Spec:** [`specs/SPEC-nexus-answer-format-profile.md`](../specs/SPEC-nexus-answer-format-profile.md) §6.
**Previous run:** [2026-12-01 measurement](../audit/2026-12-01-answer-format-profile-measurement.md). It missed
the cited-share threshold, and the shortening path never ran. The sources rule was reworded in #73.
§6's last paragraph says a miss on item 4 is followed by a revised profile text and a new measurement.
This plan is committed **before** any arm runs. The numbers it names are not changed after results are seen.

## 1. Material

Three sets. All use tenant `ko_eval_packa` and clearance `INTERNAL`, and all pass the label gate with
corpus binding.

| Set | Questions | Why |
|---|---|---|
| `packa` | The 40 answerable Pack A queries, with the **same stored evidence** as 2026-12-01 | Did the reworded rule fix citation shape on the same material? |
| `composite` | 13 questions, each made of three answerable Pack A queries ("세 가지를 알려 주세요." and a numbered list). Queries are sorted by id, shuffled with seed `20261202` and taken in threes; the 40th is left out. `must_contain` is the union of the three labels' groups | Answers that may exceed the cap, so the shortening path runs |
| `unanswerable` | The 5 Pack A queries labelled unanswerable | Thin-evidence answers, where the 2026-12-01 failures occurred |

- **Evidence.** For `composite` and `unanswerable`, retrieval runs once per question with the deployment's
  search config (`hybrid_search` + `packet_for_answer`). Every generation reuses the stored packet.
- **Backend.** The keyless bridge only (`claude-code`, model from `NEXUS_LLM_MODEL`).

## 2. Arms and runs (recorded first, judged later)

| Set | `none` | `brief` |
|---|---|---|
| `packa` | The ten 2026-12-01 runs, reused | 10 × 40, new rule text |
| `composite` | 10 × 13 | 10 × 13 |
| `unanswerable` | 10 × 5 | 10 × 5 |

- **Why the `packa` `none` runs are reused.** The prompt text for requests without a profile is the same as
  on 2026-12-01: #73 changed only profile text. The evidence and backend are also the same.
- **Generation.** Every arm calls `generate_answer` without streaming. Shortening is on in `brief`.
- **No streamed arm.** The bridge returns the whole answer at once, so a streamed pass would not show
  first-character latency. It would also add nothing to within-cap beyond the non-streaming arm.
- **Failed runs.** A run with any `llm_failed` answer is re-run whole.
- **Script.** `scripts/answer_format_remeasure.py` records. Judging reads only the recorded lines.

## 3. Thresholds (pre-registered)

| # | Measure | Threshold |
|---|---|---|
| T1 | Within-cap share after shortening, `brief`, normal answers, all three sets pooled | ≥ 95% |
| T2 | Cited share on `packa` (answers with at least one verified citation) | Both hold: pooled `brief` ≥ 0.99, **and** the `brief` mean is not below the `none` mean by more than the floor |
| T3 | Facts share on `packa` and on `composite` | The `brief` mean is not below the `none` mean by more than the floor, in each set |
| T4 | Meaning after deletion (§6 item 8) | One changed meaning blocks. With zero shortened answers the item is reported as not exercised, not as passed |

- **Floor.** The floor of a measure is `max(range across the ten none runs, 1 / number of questions)`.
  - On 2026-12-01 a saturated measure had a range of zero, so one answer in 400 counted as a fall.
  - The floor is never smaller than one answer in one run.

**Reported, not gated.** Each item below is reported on its own.

- Within-cap before shortening.
- The shortening outcomes.
- Facts share before and after shortening.
- The distribution of verified citations per answer.
- The sources-line share.
- Latency, as medians.

**Read in full.** Every answer with zero verified citations is read and given one class: round
bracket, evidence number, unresolved bracket, no citation text, or abstained.

**Follow-up rules, fixed now.**

- **Round-bracket citations.** If any `brief` answer in any set writes `(출처: …)`, a change to the citation
  check is proposed. The check would read that form and count it only when it resolves.
- **Bare tails.** A bare tail is a final line `출처: [A] [B]` without the prefix inside the brackets. If more
  than 1% of `brief` answers end this way, a change to the sources-block rule of §3.4 is proposed.
- **Neither case.** If neither happens, both stay as they are.

## 4. Person-read

- **Meaning after deletion.** 20 shortened `brief` answers are drawn with seed `20261202` from all sets.
  If fewer exist, all of them are read. Each is shown next to its original in a local review page, and any
  changed meaning is marked.
- **Shape.** Shape is not read again. It was read on 2026-12-01 (29/30 on both items), and the reworded
  rule does not touch it.

## 5. Outputs

- **Recordings and packets.** `nexus/tests/eval/local/answer-format-2026-12-02/` (local, not committed).
- **Report.** `records/audit/2026-12-02-answer-format-profile-remeasurement.md`, with the marks beside it.
