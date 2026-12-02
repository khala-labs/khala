# Answer format profile — per-part details wording, measurement plan

**Spec:** [`specs/SPEC-nexus-answer-format-multi-part.md`](../specs/SPEC-nexus-answer-format-multi-part.md).
**Previous run:** [2026-12-02 cap test](../audit/2026-12-02-answer-format-cap-test.md).

The cap test showed that the cap is not the cause of the detail loss on multi-part questions. With a cap
of 3,000 the profile still missed 122 of 790 required fact groups, against 71 without a profile. That plan
fixed the next step: change the per-part wording and measure it.

This plan is committed **before** the run. Its numbers are not changed after results are seen. The
changed text stays on this branch unless it passes and a SPEC amendment is approved.

## 1. The change

In item 5 of the profile text, the per-part instruction changes.

| | Text |
|---|---|
| **Before** | "one sentence of answer and one or two concrete points (commands, setting names, values)" |
| **After** | "one sentence of answer, then every concrete fact the question asks for in that part (commands, flags, setting names, values, mode names), as the evidence gives it. The number of points is not fixed." |

Everything else in item 5 is unchanged: answer each part in the order asked, defer a part only when the
answer would exceed the cap, and say an unanswered part is absent. The rest of the profile text, the cap,
the shortening and the prompt without a profile are also unchanged.

## 2. Material and arms

The evidence is the stored packets of 2026-12-02. The backend is the keyless bridge, so there is no cost.

| Set | Baselines (reused) | New `brief` arm |
|---|---|---|
| `composite` (13 three-part questions) | No profile, 2026-12-02. `brief` per-part (#77), 2026-12-02 | 10 × 13 |
| `packa` (40 single questions) | No profile, 2026-12-01 | 10 × 40 |

- **Script.** `scripts/answer_format_remeasure.py`, with `ANSWER_FORMAT_OUT=answer-format-2026-12-02-details`.
- **Failed runs.** A run with any `llm_failed` answer is re-run whole.

## 3. Thresholds (pre-registered)

| # | Measure | Threshold |
|---|---|---|
| D1 | Missing fact groups on `composite`, out of 790 | ≤ 100. This recovers at least half of the 58-group gap between `brief` (129) and no profile (71) |
| D2 | Within the cap after shortening, both sets pooled | ≥ 95% |
| D3 | Facts share on `packa` | Not below the no-profile mean of 0.980 by more than 0.025 |
| D4 | Cited share on `packa` | Pooled ≥ 0.99, and not below the no-profile mean by more than 0.025 |
| D5 | SPEC-nexus-answer-format-multi-part §6 bounds on `composite` | Answers with an "ask next" line ≤ 45 of 130, and answers covering every part ≥ 38 of 130 |
| D6 | Meaning after deletion | If any answer is shortened, 20 are read (all of them if fewer), and one changed meaning blocks |

- **D5 binds the merged SPEC.** It is that SPEC's own check for the next composite measurement with `brief`,
  and this is that measurement. If D5 fails, that amendment is reopened, whatever happens to D1.
- **If D1–D4 and D6 hold,** a SPEC amendment for the new wording is drafted for approval.
- **If D1 fails,** the wording does not recover the details. That result is reported, and the text goes no
  further.

**Reported, not gated:**

- the facts share on `composite`;
- the median of visible characters;
- shortening outcomes;
- median generation time.

**Read in full:** every answer with zero verified citations.

## 4. Outputs

- **Recordings.** `nexus/tests/eval/local/answer-format-2026-12-02-details/` (local, not committed).
- **Report.** `records/audit/2026-12-02-answer-format-part-details.md`.
