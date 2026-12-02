# Follow-up answer reference — U4 measurement plan

**The rule is SPEC-nexus-followup-answer-reference §6.** This plan only fixes how that rule is run. It is
committed **before** any run. Its numbers are not changed after results are seen.

## 1. Material

- **Items.** The 34 items of the baseline, `items.json` sha256
  `af3890ddb4ed1b4818d4454d5eece442c45505ca927890347665055aae5fae5b`, copied unchanged to
  `nexus/tests/eval/local/followup-u4/`.
- **Tokens.** `scripts/followup_measure.py mint` makes one token per item inside the measurement server
  container. It uses the server's own code for every step:
  - the principal, from the dev token through the app's auth config;
  - the read scope, through `_resolve_read_scope` with tenant `ko_eval_packa`;
  - refs, through `followup_token.refs_from` over the first answer's recorded citations and its frozen
    packet;
  - the token itself, through `followup_token.issue`.

  The token's `question` is the item's first question.
- **Refs check.** `followup_measure.py refs` runs before any answer is recorded. If any ref chunk is
  missing or fails the policy filter, nothing is run.

## 2. Arms

All arms run through `POST /search/answer` on a server built from the implementation branch, with tenant
`ko_eval_packa`, `answer_profile=brief` and the keyless backend. As in the baseline (§5 of its plan), the
rewrite timeout is 120 seconds through a launcher. 5 runs per arm.

| Arm | Request |
|---|---|
| `full` | As in the baseline |
| `token` | As `full`, plus the item's token |
| `standalone` | As in the baseline |
| `unrelated` | The part's original question with no history, plus the token of another item |

**Which token `unrelated` uses.** Item ids are sorted. Each item takes the next id in that order whose
composite question differs, wrapping around.

**Failed runs.** A run with any failed request or `llm_failed` answer is re-run whole.

## 3. Decision

The rule is the SPEC's §6 rule, unchanged.

- **Floor:** max(range of the `full` run means, range of the `token` run means, 1/34).
- **Keep:** `token` − `full` > max(floor, 0.10), and `standalone` and `unrelated` are each within the
  floor of 0.982.
- **Remove:** `token` − `full` ≤ floor.
- **Otherwise:** inconclusive. Report it and keep the feature off by default.

**Reported, not decided on:**

- zero-citation answers per arm;
- token statuses per arm;
- refs dropped;
- abstentions;
- answers over the cap;
- unverified citations;
- the remaining gap, `standalone` − `token`.

## 4. Outputs

- **Recordings:** `nexus/tests/eval/local/followup-u4/` (local, not committed).
- **Report:** `records/audit/2026-12-03-followup-token-measure.md`.
