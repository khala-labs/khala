# Follow-up questions — does today's path recover what the first answer left out? Result

**Plan:** [records/plans/2026-12-03-followup-baseline.md](../plans/2026-12-03-followup-baseline.md), committed
before any run and amended once (§5) before any answer was recorded.

**Verdict under the plan's rule: `gap`.** The standalone arm recovers 37 points more than the full-history
arm. The floor is 9.8 points. The plan's next step is to draft the signed-reference design (candidate C)
as a SPEC.

**The 2 KiB cut does not hurt.** `cut` − `full` is −0.2 points, inside the floor. #81's cap stands.

## 1. What ran

- 34 items, `items.json` sha256 `af3890ddb4ed1b4818d4454d5eece442c45505ca927890347665055aae5fae5b` (as
  pre-registered).
- Three arms × 5 runs × 34 items = 510 answers through `POST /search/answer`, tenant `ko_eval_packa`,
  `answer_profile=brief`, keyless backend.
- No failed request and no `llm_failed` answer, so no run was re-run.
- The server ran with the rewrite timeout at 120 seconds (plan §5).

## 2. Primary result

| Arm | Recovery (mean of 5 runs) | Run range | All groups of the part |
|---|---|---|---|
| `full` | 0.612 | 0.098 | 0.641 |
| `cut` | 0.610 | 0.186 | 0.652 |
| `standalone` | 0.982 | 0.059 | 0.983 |

- Floor = max(0.098, 1/34) = 0.098.
- `standalone` − `full` = 0.371 > max(0.098, 0.10) → `gap`.
- `cut` − `full` = −0.002, not below −0.098 → the cut does not hurt.

## 3. Reported, not decided on

| | `full` | `cut` | `standalone` |
|---|---|---|---|
| Abstentions | 0 | 0 | 0 |
| Over the cap | 0 | 0 | 0 |
| Zero citations | 37 | 27 | 3 |
| Unverified citations | 0 | 0 | 0 |

**Rewrites (plan §5).** The server logged 341 rewrite calls: the 340 history requests and one smoke request
made before recording. 260 were applied and 81 were rejected. None timed out. A rejected rewrite searches
with the follow-up sentence as typed. `rewrite.py` rejects a rewrite longer than
`max(3 × query length, 60)` characters. The follow-up sentence is about 20 characters, so any rewrite over
60 characters is dropped. The two rejections checked in the log were 67 and 105 characters long.

## 4. Where the gap comes from (read after the verdict, not part of the rule)

**Zero-citation answers are non-answers.** In the `full` arm, 37 of 170 answers cite nothing. Their
recovery is 0.08. The cited answers recover 0.76.

The three zero-citation answers read all say the same thing. They cannot tell which part "n번 부분" refers
to, because no earlier answer is visible. Then they list the unrelated topics that were retrieved and ask
the user to name the part. The answerer never sees the history (SPEC-nexus-multi-turn-narration §3.2),
so the only way the reference is resolved is the rewrite.

These answers are not counted as abstentions (`abstained` is false). The abstention count does not show
this failure.

**A rough split of the 0.37 gap:**

- about 0.20 comes from the non-answers: 37/170 × (0.99 − 0.08);
- about 0.18 comes from cited answers recovering less: 133/170 × (0.99 − 0.76).

Linking the non-answers to the 81 rejected rewrites is plausible but not shown. The log lines carry no
request id, and requests ran three at a time.

**By part position.** Mean `full` recovery per item is 0.44 for part 1 (5 items), 0.57 for part 2 (14) and
0.71 for part 3 (15). 13 of 34 items recover less than half on average, and 12 recover fully.

## 5. Limits

- Three zero-citation answers were read, not all 37. Recovery is scored by `facts_present`, which
  checks that the values are present, not that the answer is right.
- The 120-second rewrite timeout is a measurement setting. In production the rewrite has 6 seconds. A
  backend slower than that falls back on every follow-up, so this result is the better case for today's
  path.
- The `standalone` arm is an upper bound. It asks the part's own question, which a user who types
  "2번 부분" has not done.

## 6. Next step

Under the plan, the signed-reference design (candidate C) is drafted as a SPEC. The two causes in §4 are
inputs to it:

- the answerer cannot see what "n번" points to;
- the rewrite length rule drops long but correct rewrites.

Neither is changed here.
