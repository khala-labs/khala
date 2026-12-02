# Answer format profile — per-part rule for multi-part questions, measurement plan

**Spec:** [`specs/SPEC-nexus-answer-format-profile.md`](../specs/SPEC-nexus-answer-format-profile.md) §3.3,
items 2 and 5.
**Previous run:** [2026-12-02 remeasurement](../audit/2026-12-02-answer-format-profile-remeasurement.md),
T3 missed. On 13 composite three-part questions, the facts share was 0.912 without a profile and 0.831
with `brief`.

This plan is committed **before** any arm runs. Its numbers are not changed after results are seen. If the
change passes, it goes to the owner as a SPEC amendment. Until then the changed text lives only on this
branch.

## 1. What changed and why

Reading the 2026-12-02 composite recordings separated the causes.

- **Missing facts.** Out of 790 required fact groups, 70 were missing without a profile and 127 with
  `brief`. Spacing variants account for only 10 of the `brief` gaps. The missing facts are concrete
  details: mode names, command flags, approval commands.
- **Answers that cover all three parts.** 72 of 130 without a profile, 38 of 130 with `brief`.
- **Deferred parts.** 104 of 130 `brief` answers named parts in the "ask next" line, although the median
  body was 1,177 visible characters against a cap of 1,800.
- **Absence statements.** Statements that a part is absent from the evidence were about equally frequent
  in both arms: 135 without a profile, 144 with `brief`. They are not specific to the profile.

The profile text asks for two to four points in total (item 2). It also asks to answer the main
judgement first and to defer the rest (item 5).

**The change, in the profile text only:**

- **Item 2** now refers multi-part questions to item 5.
- **Item 5** now asks for an answer per part, in the order asked. Each part gets one sentence and one or
  two concrete points: commands, setting names, values. Parts go to the "ask next" line only when writing
  every part this way would exceed the cap. Parts the evidence does not answer are still said to be
  absent.

**Unchanged:** the cap, the shortening, the sources rule and every other item. The text without a profile
is unchanged.

## 2. Material and arms

The evidence is the stored packets of 2026-12-02. The backend is the keyless bridge only.

| Set | `none` (baseline, reused) | `brief` with the new rule |
|---|---|---|
| `composite` (13 three-part questions) | the ten 2026-12-02 runs | 10 × 13 |
| `packa` (40 single questions) | the ten 2026-12-01 runs | 10 × 40 |

- **Why the baselines are reused.** The prompt text without a profile is unchanged, and so are the
  evidence and the backend.
- **What the `packa` set is for.** It checks that single questions do not lose anything.
- **Failed runs.** A run with any `llm_failed` answer is re-run whole.
- **Script.** `scripts/answer_format_remeasure.py` records into `ANSWER_FORMAT_OUT=answer-format-2026-12-02-multipart`.

## 3. Thresholds (pre-registered)

| # | Measure | Threshold |
|---|---|---|
| T1 | Within-cap share after shortening, `brief`, both sets pooled | ≥ 95% |
| T2 | Facts share on `composite` | The `brief` mean is not below the `none` mean (0.912) by more than the floor of 0.078. That floor is the larger of the ten-run range and one answer in one run, as on 2026-12-02 |
| T3 | Facts share on `packa` | The `brief` mean is not below the `none` mean (0.980) by more than 0.025 |
| T4 | Cited share on `packa` | Pooled ≥ 0.99, and the `brief` mean is not below the `none` mean by more than 0.025 |
| T5 | Meaning after deletion | If any answer is shortened, 20 are read (all of them if fewer) and one changed meaning blocks. With none shortened it is reported as not exercised |

**Reported, not gated:**

- composite answers covering all three parts;
- answers with an "ask next" line;
- missing fact groups out of 790;
- the median of visible characters;
- shortening outcomes;
- median generation time.

**Read in full:** every answer with zero verified citations.

## 4. Outputs

- **Recordings.** `nexus/tests/eval/local/answer-format-2026-12-02-multipart/` (local, not committed).
- **Report.** `records/audit/2026-12-02-answer-format-multi-part-rule.md`.
- **If T1–T5 hold,** a SPEC amendment to profile §3.3 items 2 and 5 is drafted for approval, with this
  report as its evidence.
