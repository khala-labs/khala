# Follow-up questions — is the rewrite length rule a cause of the gap? Measurement plan

**Context.** The follow-up baseline
([records/audit/2026-12-03-followup-baseline.md](../audit/2026-12-03-followup-baseline.md)) found a gap:
a follow-up "{n}번 부분을 더 자세히 알려 주세요." recovers about 0.61 of the facts the first answer left out,
against 0.98 when the part is asked on its own. Its §4 names two causes. The first (the answerer cannot see
what "n번" points to) was addressed by the signed answer reference, which was measured and removed
([records/audit/2026-12-03-followup-token-measure.md](../audit/2026-12-03-followup-token-measure.md)).

This plan measures the second cause: the query rewriter's length rule.

- `nexus/search/rewrite.py` `_acceptable` drops a rewrite longer than `max(3 × query length, 60)`
  characters (`MAX_GROWTH = 3.0`). It also drops one longer than 400 characters (`MAX_CHARS`) and one with
  more than one line.
- The follow-up sentence is about 20 characters, so any rewrite over 60 characters is dropped and the
  search runs with the sentence as typed.
- In the baseline, 81 of 341 rewrite calls were rejected. The two rejections checked were 67 and 105
  characters long.

The question is only whether lifting the growth rule changes recovery. It is not a proposal for a new
rule. If it is a cause, the rule's replacement is designed afterwards, with its own safety checks.

It is committed **before** any run. Its numbers are not changed after results are seen.

## 1. Material

- **Items.** The 34 items of the baseline, `items.json` sha256
  `af3890ddb4ed1b4818d4454d5eece442c45505ca927890347665055aae5fae5b`, copied unchanged to
  `nexus/tests/eval/local/followup-rewrite-length/`.
- **Path.** The real `POST /search/answer` on a server built from master (after #81, #82, #86), tenant
  `ko_eval_packa`, `answer_profile=brief`, keyless backend. As in the baseline (§5 of its plan), the
  launcher raises the rewrite timeout to 120 seconds.

## 2. Arms

| Arm | Request | Server |
|---|---|---|
| `full` | As in the baseline: history `[first question, first answer verbatim]`, question "{n}번 부분을 더 자세히 알려 주세요." | Today's rule |
| `relaxed` | The same as `full` | The launcher also sets `rewrite.MAX_GROWTH` so high that the growth rule never applies. `MAX_CHARS` (400) and the one-line rule stay |
| `standalone` (control) | As in the baseline: no history, the part's original question | Today's rule |

- 5 runs per arm, 34 × 5 = 170 answers per arm.
- `full` is run again rather than reused, so that both history arms come from the same day and backend.
- The two servers run one after the other on the same port. Product code is not changed; the setting
  exists only in the launcher.
- **Failed runs.** A run with any failed request or `llm_failed` answer is re-run whole.

## 3. Decision rule (pre-registered)

**Primary measure:** recovery, as in the baseline (share of the first answer's missing fact groups present
in the follow-up answer, judged by `facts_present`).

- **Floor:** max(range of the `full` arm's five run means, range of the `relaxed` arm's, 1/34).

| Outcome | Reading | Next step |
|---|---|---|
| `relaxed` − `full` > max(floor, 0.10), and `standalone` within the floor of 0.982 | The length rule is a cause | Design a replacement rule as a SPEC, with its own safety checks |
| `relaxed` − `full` ≤ floor | The length rule is not a cause | Record it; the rule stays |
| Otherwise | Inconclusive | Report it; the rule stays |

**Reported, not decided on:**

- rewrite calls, applied rewrites and rejected rewrites per server, from the server log, with the lengths
  of rejected and applied rewrites;
- zero-citation answers per arm;
- abstentions, answers over the cap, unverified citations;
- the remaining gap, `standalone` − `relaxed`.

## 4. Outputs

- **Recordings:** `nexus/tests/eval/local/followup-rewrite-length/` (local, not committed).
- **Server logs** of the rewrite lines, kept with the recordings.
- **Report:** `records/audit/2026-12-03-followup-rewrite-length.md`.
