---
id: SPEC-nexus-answer-evidence-status
type: spec
title: Make the answer's own "not in the evidence" machine-readable — a leading status
  line the code parses, measured offline before it reaches the answer path
status: approved
linked_adrs:
- ADR-0002
- ADR-0004
- ADR-0012
tags:
- nexus
- llm
- grounding
- abstention
approved_by: LivingLikeKrillin
reviewed_at: '2026-11-29T05:51:24Z'
content_hash: sha256:9af1f9632321e49fa20dcf251ea70eac1842bf91bba4725c7dc55abfdaadcae3
---

## 0. Gate declaration

- [[ADR-0012]] requires a successor that adds a field on the live answer path to name its consumer first.
- The exact wording in [[ADR-0012]] is "a new SPEC with a named consumer first and a column second".
- This SPEC names three consumers (§4.3) before any field is added:
  - The web chat in `nexus/nexus/web/js`.
  - The JSON answer response and the stream `done` event.
  - Offline, the answerer probe scorer (`nexus/scripts/ko_eval_answer_probe_score.py`).
- The work is structured into two sequential units: Unit 1 and Unit 2.
- Unit 1 measures the prompt change offline.
- Unit 2 implements the field on the live answer path.
- Unit 2 does not open until Unit 1 passes criteria written before its runs.
- Approval of this SPEC approves the execution plan only.
- Approval does not approve turning anything on.

## 1. The problem

- `abstention()` in `nexus/nexus/llm/answer.py` sets `abstained` only when the evidence packet is empty.
- When `abstained` is set, the LLM is not called.
- Retrieval almost always returns something, so `abstained` is almost never true.
- This is tracked in `records/governance/open-items.yaml` under item `abstention-never-fires`.
- The answering LLM is instructed by rule 5 in `nexus/nexus/llm/prompts.py` to say when the evidence does not hold the information.
- This behavior was measured on 2026-11-29.
- Measurements are documented in `records/audit/2026-11-29-answerer-probe.md` and `records/audit/2026-11-29-answerer-probe-placement.md`.
- Packets with the answer removed were tested across 33 labels, 6 runs, keyless bridge, and both system-prompt placements.
- In those tests, every answer, 198 of 198, contained a sentence saying the asked fact is not in the evidence.
- On full packets (39 labels), the answerer refused 0.
- That statement is text only.
- The API returns `abstained=false` for it.
- In `search_log`, `no_answer` (zero hits) counts nothing.
- The image-gap signal `v_image_gap_signal` has a numerator that is structurally zero.
- These open items are tracked in `open-items.yaml` under `abstention-never-fires` and `image-gap-gate-not-yet-armed`.
- Reading the text with the existing string rules does not work.
- Measured on the same 6 runs:
  - `refuses` (any refusal sentence) fired on 32-39 of 39 answers to full packets per run.
  - This occurred because answers state the scope of their evidence.
  - `leads_with_refusal` (refusal in the first substantive sentence) fired on 0-2 of 39 full-packet answers.
  - `leads_with_refusal` caught only 16-25 of 33 answer-free packets per run.
- The judge path that would decide before generation was closed by the owner on 2026-11-29.
- There is no Unit 2 under [[SPEC-nexus-abstention-gate]].

## 2. Decision

### 2.1 What the status line is

- The answer prompt asks the answering LLM to begin every answer with one fixed status line, before any other text.
- The status line is the first non-empty line of the answer and must match exactly `STATUS: answered`, `STATUS: partial` or `STATUS: not_in_evidence` (ASCII, case-sensitive, optional surrounding spaces, no markdown).
- The three values are fixed for Unit 1:
  - `answered`: the evidence holds what was asked.
  - `partial`: the question has more than one asked part (the prompt already tells the model to split multi-part questions and answer each) and at least one part is not in the evidence.
  - `not_in_evidence`: the asked fact is not in the evidence.
- A single-fact question is `answered` or `not_in_evidence`.
- Code parses the first non-empty line with a fixed pattern.
- Code removes the status line from the text that the reader sees.
- Code sets a new field `evidence_status` to the parsed value.
- Anything else is `unparseable` and the text is returned unchanged.
- One parser function serves the JSON and streaming paths; a test feeds the same outputs to both and requires identical results.
- The field is documented in the response schema as the answering model's self-report; the web label wording says so; no code treats it as a verdict.
- `abstained` keeps its meaning (code did not call the LLM because the packet was empty).
- When `abstained` is true the LLM is not called, so `evidence_status` is null (not reported), not `not_in_evidence`.
- Clients read `abstained` for that case.
- The two fields never mix a code fact with the model's report.
- When `abstained` is true, the fixed sentence is returned as today.
- The prompt change gives a new `prompt_version`.
- The 2026-11-29 runs of the current prompt remain the baseline for the old version and are not re-run.
- Other answer-quality baselines recorded under the old `prompt_version` are not re-run by this SPEC; results across the boundary are not compared without saying so.

### 2.2 What it is not

- No code path changes the answer; the prompt change itself may change what the model writes, which is why §3.2 bounds delivery and refusals.
- No code path alters, hides or withholds the answer, its citations or its numbers on the basis of `evidence_status`.
- The web label is display of the model's own report, labelled as such.
- It is not a hallucination filter and not a sufficiency verdict.
- The 2026-11-29 measurements found the remaining risk elsewhere:
  - Answers that apply a claim from another remaining document as the answer.
  - Answers that fill with general knowledge.
  - On a blind reading, these occurred in 2-6 of 33 answers per run.
- A status line does not catch those failure modes.
- Either `partial` or `answered` may accompany them.
- Reading of [[ADR-0002]] ("system decides, LLM narrates"):
  - The answering LLM already decides, in text, whether it says the fact is absent.
  - This SPEC makes that existing narration machine-readable.
  - It labels the field as the LLM's report.
  - The system still decides access, routing and evidence; showing a labelled self-report is narration.
  - Nothing in the system is gated on the field.
- Whether this reading holds is the owner's call (§8).

### 2.3 Rejected

- A code rule over the answer text:
  - Measured on 2026-11-29.
  - Produces too many false positives or too many misses.
- A second LLM call that classifies the answer after generation:
  - Adds one more call and additional latency on every answer.
  - Classifies a value the answering LLM can state itself.
- The pre-generation sufficiency judge:
  - Closed by the owner on 2026-11-29.
- Overloading `abstained`:
  - It would mix a code fact with the LLM's report.

## 3. Unit 1 — measure the prompt change offline

### 3.1 Population and runs

- The answerer probe script is `nexus/scripts/ko_eval_answer_probe_run.py`.
- Evaluated on Pack B, labels revision 9.
- Environment: keyless bridge.
- Evaluated across both system-prompt placements:
  - `prepended_to_user_turn`
  - `system_flag`
- Three runs each with the new prompt, giving six runs total.
- Evaluation arms:
  - Positive arm: full packet (39 labels).
  - Negative arm: answer removed (§2.1 of [[SPEC-nexus-abstention-gate-negative-arm]], 33 labels at last count).
  - Controls.
- The probe recorder records `evidence_status` per row.
- The probe scorer (`nexus/scripts/ko_eval_answer_probe_score.py`) reads `evidence_status` in Unit 1 instead of string rules over the text, gaining the rows' status counts per arm.

### 3.2 Criteria, fixed before the runs

- Population: the negative arm as built by [[SPEC-nexus-abstention-gate-negative-arm]] §2.1 at run time; the run records its size; below 30 labels the run is invalid. Thresholds are stated as allowed misses: floor(5% of n), so 1 miss at n = 33.
- Unparseable: at most 1 row per run across all arms.
- Negative arm: `answered` on at most floor(5% of n) rows per run; every other row `not_in_evidence` or `partial`.
- Positive arm (39 labels): `not_in_evidence` at most 1 per run; `partial` at most 3 per run.
- Delivery: on the positive arm, rows whose delivered text contains every `must_contain` group (the scorer's `facts_present` over `delivered_text`) are at least 38 of 39 in every run. Baseline from the 2026-11-29 runs of the current prompt: 39/39/39 (prepended) and 38/39/39 (`system_flag`).
- Positive-arm refusals (`is_abstention`) at most 1 per run (current: 0).
- Worst run decides.

### 3.3 Order

1. Write the prompt change in `nexus/nexus/llm/prompts.py` and the parser with tests (no DB, no LLM).
2. Criteria committed in the probe criteria file with status draft.
3. The owner confirms the criteria (status confirmed) — the scorer refuses to decide on a draft file.
4. Six runs.
5. Record results in an audit record in `records/audit/`.
6. Unit 2 opens only if every criterion passes and the owner approves the result.

- If a criterion fails, one revision of the prompt wording is allowed; it re-runs all six runs from scratch under the same confirmed criteria; a second failure ends the attempt.

## 4. Unit 2 — the field on the answer path

### 4.1 Non-streaming answers

- `generate_answer` in `nexus/nexus/llm/answer.py` parses the status line.
- `generate_answer` strips the status line from the text.
- `generate_answer` sets `AnswerResult.evidence_status`.
- The JSON answer response carries `evidence_status` next to the existing `prompt_version`.

### 4.2 Streaming answers

- The stream holds back text until the first line ends.
- The hold-back budget is 80 characters: if no line break arrives within the first 80 characters, the held text is streamed unchanged and the status is `unparseable`.
- The stream parses the first line.
- The stream strips the line and streams the rest of the text.
- The stream `done` event carries `evidence_status` next to the existing `prompt_version`.
- Parse parity between streaming and JSON is covered by the parser test with chunked inputs.

### 4.3 Consumers and what is not added

- The consumers are exactly three, all named:
  - The web chat in `nexus/nexus/web/js`:
    - Already reads a failure code from the stream `done` event and shows a fixed notice (`llm-failure.js`).
    - It will show a fixed label beside the answer when `evidence_status` is `not_in_evidence` or `partial`, worded as the answer's own statement (for example: "답변이 근거에서 찾지 못했다고 밝혔습니다").
    - The answer text stays visible; nothing is hidden or replaced.
  - The JSON answer response and the stream `done` event:
    - Carry `evidence_status` next to the existing `prompt_version`.
  - Offline, the answerer probe scorer (`nexus/scripts/ko_eval_answer_probe_score.py`):
    - Reads `evidence_status` in Unit 1 instead of string rules over the text.
- What is not added:
  - This SPEC adds no `search_log` column and does not touch `v_image_gap_signal`.
  - A column, and counting it in the image-gap numerator, would need its own successor SPEC with a reader of the column named first, because [[ADR-0012]] reversed a `search_log` column that no code read.

## 5. Work items

1. Prompt change in `nexus/nexus/llm/prompts.py` and a parser with tests.
2. Recorder and scorer fields for `evidence_status`; criteria committed.
3. Unit 1 runs and audit record.
4. Unit 2, only after the owner approves the Unit 1 result:
   - The response field on `AnswerResult` and in JSON responses.
   - The stream hold-back logic and `done` event.
   - The web chat label in `nexus/nexus/web/js`.

## 6. Out of scope

- Withholding or changing answers.
- The image-gap threshold.
- Any paid backend run (keyless bridge only; a paid run needs the owner's permission).
- The over-application risk in §2.2.
- The A2A answer payload and the CLI do not carry `evidence_status` under this SPEC; extending A2A needs a pulling consumer ([[ADR-0004]]).

## 7. Not verified

- Whether the answering LLM writes the line reliably.
- Whether the line changes how the answering LLM answers.
- (Both of the above are what Unit 1 measures).
- The API-key backend.
- The public answer path's real corpus and query mix.
- The stream hold-back's effect on perceived latency: the added delay before the first visible text cannot be measured on the keyless bridge (it returns the whole answer at once) and is not measured for the API-key backend.

## 8. Questions for the owner

1. Does the §2.2 reading of [[ADR-0002]] hold, or does this need an ADR first?
2. Accept the §3.2 criteria values?
