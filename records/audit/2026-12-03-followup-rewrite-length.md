# Follow-up questions — is the rewrite length rule a cause of the gap? Result

**Plan:** [records/plans/2026-12-03-followup-rewrite-length.md](../plans/2026-12-03-followup-rewrite-length.md),
committed before any run and not changed after.

**Verdict under the plan's rule: `cause`.** With the growth rule lifted, follow-ups recover 20.3 points
more than with today's rule. The floor is 12.7 points. The plan's next step is to design a replacement
rule as a SPEC, with its own safety checks.

## 1. What ran

- 34 items, `items.json` sha256 `af3890ddb4ed1b4818d4454d5eece442c45505ca927890347665055aae5fae5b` (as
  pre-registered).
- Three arms × 5 runs × 34 items = 510 answers through `POST /search/answer` on a server built from master,
  tenant `ko_eval_packa`, `answer_profile=brief`, keyless backend, rewrite timeout 120 seconds.
- `full` and `standalone` ran on a server with today's rule. `relaxed` ran afterwards on the same port, on a
  server whose launcher set `rewrite.MAX_GROWTH` high enough that the growth rule never applied.
- No failed request and no `llm_failed` answer, so no run was re-run.

## 2. Primary result

| Arm | Recovery (mean of 5 runs) | Run range | All groups of the part |
|---|---|---|---|
| `full` | 0.622 | 0.127 | 0.663 |
| `relaxed` | 0.825 | 0.074 | 0.882 |
| `standalone` | 0.974 | 0.059 | 0.983 |

Run means:

| Arm | 0 | 1 | 2 | 3 | 4 |
|---|---|---|---|---|---|
| `full` | 0.686 | 0.618 | 0.559 | 0.598 | 0.647 |
| `relaxed` | 0.843 | 0.794 | 0.868 | 0.794 | 0.824 |
| `standalone` | 0.941 | 0.971 | 0.971 | 1.000 | 0.985 |

- Floor = max(0.127, 0.074, 1/34) = 0.127.
- `relaxed` − `full` = 0.203 > max(0.127, 0.10) → `cause`.
- Control: `standalone` (0.974) is within the floor of 0.982.
- Every `relaxed` run mean is above every `full` run mean.

## 3. Reported, not decided on

| | `full` | `relaxed` | `standalone` |
|---|---|---|---|
| Abstentions | 0 | 0 | 0 |
| Over the cap | 0 | 0 | 0 |
| Zero citations | 38 | 2 | 2 |
| Unverified citations | 1 | 0 | 0 |

**Rewrites, from the server logs.** The log line carries the rewrite's length, not its text.

| | Today's rule | Growth rule lifted |
|---|---|---|
| Rewrite calls | 171 (170 recorded + 1 smoke request) | 170 |
| Applied | 132, 14 to 60 characters (median 43) | 170, 14 to 137 characters (median 46) |
| Rejected | 39, 61 to 117 characters | 0 |
| Applied over 60 characters | 0 | 30 |

- No rewrite timed out or failed on either server.
- The remaining gap, `standalone` − `relaxed`, is 0.149.

## 4. Reading

- Under today's rule, about one rewrite in four (39 of 171) is longer than 60 characters and is dropped.
  All 39 were between 61 and 117 characters, well under the 400-character cap.
- Zero-citation answers fall from 38 to 2 when the rule is lifted. The baseline had already found that
  zero-citation answers are non-answers (recovery 0.08). This run cannot link a given rejection to a given
  non-answer: the log lines carry no request id, and requests ran three at a time.
- The rewrites' text was not logged, so this run does not show whether the longer rewrites stayed within the
  four allowed changes. A replacement rule has to check that before it is used.

## 5. Limits

- The 120-second rewrite timeout is a measurement setting; production has 6 seconds.
- The `relaxed` arm ran after the other two, on the same backend and items, not interleaved with them.
- Recovery is scored by `facts_present`, which checks that the values are present, not that the answer is
  right.

## 6. Next step

Under the plan, a replacement for the growth rule is designed as a SPEC. It keeps the rule's purpose
(dropping rewrites that explain or follow instructions in the history) without the fixed 60-character
floor, and it comes with its own safety checks and a pre-registered measurement. The rule is not changed
here.
