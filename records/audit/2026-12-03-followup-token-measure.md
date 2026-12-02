# Follow-up answer reference — U4 measurement. Result

**Rule:** SPEC-nexus-followup-answer-reference §6 (PR #83, closed unmerged — see §5). **Plan:**
[records/plans/2026-12-03-followup-token-measure.md](../plans/2026-12-03-followup-token-measure.md), committed
before any run and not changed after.

**Verdict under the rule: `remove`.** The token arm recovers 15.1 points more than the full-history arm. The
floor is 18.6 points. A difference at or below the floor reads as no effect, and the SPEC's action for that
row is to remove the feature.

## 1. What ran

- 34 items, `items.json` sha256 `af3890ddb4ed1b4818d4454d5eece442c45505ca927890347665055aae5fae5b` (as
  pre-registered).
- Four arms × 5 runs × 34 items = 680 answers through `POST /search/answer`, tenant `ko_eval_packa`,
  `answer_profile=brief`, keyless backend, rewrite timeout 120 seconds.
- 34 tokens, minted with the server's own principal resolution, read scope and issue function. 177 refs,
  65 distinct chunks. The refs check passed before any answer was recorded.
- No failed request and no `llm_failed` answer, so no run was re-run.

## 2. Primary result

| Arm | Recovery (mean of 5 runs) | Run range | All groups of the part |
|---|---|---|---|
| `full` | 0.625 | 0.186 | 0.672 |
| `token` | 0.776 | 0.147 | 0.838 |
| `standalone` | 0.971 | 0.088 | 0.987 |
| `unrelated` | 1.000 | 0.000 | 0.988 |

Run means:

| Arm | 0 | 1 | 2 | 3 | 4 |
|---|---|---|---|---|---|
| `full` | 0.618 | 0.706 | 0.520 | 0.676 | 0.608 |
| `token` | 0.765 | 0.706 | 0.735 | 0.853 | 0.824 |
| `standalone` | 0.971 | 0.912 | 1.000 | 0.971 | 1.000 |
| `unrelated` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |

- Floor = max(0.186, 0.147, 1/34) = 0.186. The `full` arm's range sets it.
- `token` − `full` = 0.151 ≤ 0.186 → `remove`.
- Controls: `standalone` (0.971) and `unrelated` (1.000) are each within the floor of 0.982.

## 3. Reported, not decided on

| | `full` | `token` | `standalone` | `unrelated` |
|---|---|---|---|---|
| Token status | — | `accepted` 170 | — | `not_referenced` 170 |
| Refs dropped | — | 0 | — | 0 |
| Abstentions | 0 | 0 | 0 | 0 |
| Over the cap | 0 | 0 | 0 | 0 |
| Zero citations | 34 | 7 | 2 | 2 |
| Unverified citations | 0 | 0 | 0 | 0 |

- Remaining gap, `standalone` − `token`: 0.194.
- Every token was accepted on its follow-up and every token was rejected as `not_referenced` on the
  unrelated question. The binding and the reference pattern behaved as specified.

## 4. Reading

- The rule is applied as written. The `token` arm is above `full` in every run, but the `full` arm's own
  spread across five runs (0.520 to 0.706) is wider than the difference, so this measurement cannot tell
  the token's effect from run-to-run noise.
- The `full` arm's range here (0.186) is larger than in the baseline (0.098). The floor is taken from this
  run, as pre-registered.
- Zero-citation answers fall from 34 to 7 with the token. This is reported only; the rule does not decide on
  it.

## 5. Action taken

The SPEC's action for this outcome is to remove the feature. The owner accepted the verdict:

- The SPEC (PR #83) and the implementation (PR #84) are closed unmerged. Nothing of the feature reaches
  master.
- Only this report and its plan are kept. The SPEC text, the token module and the U4 parts of
  `followup_measure.py` (`mint`, `refs`, the `token` and `unrelated` arms) stay on the branches of those PRs
  and on `docs/followup-token-measure`, which produced the numbers above.
- The rule is not changed and the measurement is not re-run.
- The follow-up gap the baseline found (`full` about 0.6 against `standalone` about 0.97) remains open. Any
  other approach starts from a new pre-registration.
