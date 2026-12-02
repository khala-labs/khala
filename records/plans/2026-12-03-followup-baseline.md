# Follow-up questions — does today's path recover what the first answer left out? Measurement plan

**Context:**

- [SPEC-nexus-multi-turn-narration](../specs/SPEC-nexus-multi-turn-narration.md) §3.2 keeps previous
  answers out of the answer prompt.
- [SPEC-nexus-answer-format-multi-part](../specs/SPEC-nexus-answer-format-multi-part.md) §2 accepts the
  detail loss of short answers on multi-part questions, on the premise that a follow-up question recovers
  it.

Nobody has measured whether today's path already does that. Today the history only feeds the query
rewriter, and the answerer never sees the previous answer. This plan measures it before any design for
showing the previous answer to the answerer.

It is committed **before** any run. Its numbers are not changed after results are seen.

## 1. Material

- **First answers, frozen.** The `brief` answers to the 13 composite three-part questions from the
  2026-12-02 per-part run, runs 0–2 (39 answers). They were made with the profile text now on master.
- **Follow-up items.** One per part whose required fact groups were not all present in its first answer.
  `scripts/followup_measure.py build` derives them deterministically.
  - It gives 34 items.
  - `items.json` sha256 `af3890ddb4ed1b4818d4454d5eece442c45505ca927890347665055aae5fae5b`.
- **Path.** The real `POST /search/answer` on a server built from master, with the following settings.
  - Tenant `ko_eval_packa` and `answer_profile=brief`.
  - The keyless backend, so there is no cost.
  - History rewriting, retrieval and answering run as in production.

## 2. Arms

| Arm | History sent | Question |
|---|---|---|
| `full` | `[first question, first answer verbatim]` | "{n}번 부분을 더 자세히 알려 주세요." |
| `cut` | The same, with the first answer cut to its first 2 KiB, as the web and Slack clients send it after #81 | The same |
| `standalone` (upper bound) | None | The part's original question |

**Runs.** 5 runs per arm, which makes 34 × 5 = 170 answers per arm.

**Failed runs.** A run with any failed request or `llm_failed` answer is re-run whole.

## 3. Measures and decision rule (pre-registered)

**The primary measure is recovery.** For each item, it is the share of the fact groups missing from the
first answer that are present in the follow-up answer. Presence is judged by the existing scorer
(`facts_present`).

**The floor** is `max(range of the full arm's five run means, 1/34)`.

| Outcome | Reading | Next step |
|---|---|---|
| `standalone` − `full` ≤ floor | Today's path already recovers as well as a standalone question | Do not build a signed-reference design for this purpose. Record it as the result |
| `standalone` − `full` > max(floor, 0.10) | Resolving the reference costs recovery | Draft the signed-reference design (candidate C of the design review) as a SPEC |
| In between | Inconclusive | Report it and do not act |

**Effect of the 2 KiB cut.** If `cut` − `full` < −floor, the cut in #81 hurts follow-ups. #81's cap is then
revisited before it is merged.

**Reported, not decided on:**

- the recovery of all the part's groups;
- abstentions;
- answers over the cap;
- answers with zero citations;
- unverified citations.

## 4. Outputs

- **Recordings.** `nexus/tests/eval/local/followup-2026-12-03/` (local, not committed).
- **Report.** `records/audit/2026-12-03-followup-baseline.md`.

## 5. Amendment before any recorded answer (2026-12-03)

**What happened.** The first attempt was stopped before any answer was recorded. The query rewriter timed
out on every request.

- `nexus/search/rewrite.py` gives the rewrite call 6 seconds (`TIMEOUT_S`), and the keyless backend takes
  longer than that.
- After a timeout the path searches with the follow-up sentence as typed ("2번 부분을 더 자세히…"). The
  arms with history would then measure the backend's latency, not the design.

**The change.** The measurement server is started with the rewrite timeout raised to 120 seconds. The
launcher sets `rewrite.__kwdefaults__["timeout_s"]`; product code is not changed.

**What it means for the result.** It measures the path as it behaves when the rewrite completes. A backend
whose rewrite takes longer than 6 seconds gets today's fallback instead. The report states how many
rewrites changed the query.
