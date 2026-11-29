---
id: SPEC-nexus-answer-evidence-status
type: spec
title: Make the answer's own "not in the evidence" machine-readable — a leading status line the
  code parses, measured offline before it reaches the answer path
status: draft
linked_adrs:
- ADR-0002
- ADR-0010
- ADR-0012
tags:
- nexus
- llm
- grounding
- abstention
---

## 0. Gate declaration

- [[ADR-0012]] requires a successor that adds a field on the live answer path to name its consumer first.
- The exact wording in [[ADR-0012]] is "a new SPEC with a named consumer first and a column second".
- This SPEC names three consumers (§4.3) before adding any field.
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
- The status line must be one of three values:
  - `answered`: the evidence holds what was asked.
  - `partial`: some asked parts are not in the evidence.
  - `not_in_evidence`: the asked fact is not in the evidence.
- Code parses the first line with a fixed pattern.
- Code removes the status line from the text that the reader sees.
- Code sets a new field `evidence_status` to the parsed value.
- A missing or malformed line sets `evidence_status` to `unparseable`.
- When `unparseable` is set, the text is returned unchanged.
- `evidence_status` is the answering LLM's report about its own answer.
- It is recorded and shown as that, a lower tier than a code verdict.
- This follows [[ADR-0010]], where machine-read text is treated as a lower tier.
- `abstained` keeps its meaning (code did not call the LLM because the packet was empty).
- When `abstained` is true, `evidence_status` is `not_in_evidence`.
- When `abstained` is true, the fixed sentence is returned as today.
- The change alters the answer prompt, so `prompt_version` changes.

### 2.2 What it is not

- It does not withhold, shorten or change any answer.
- No code path branches on it to alter the text, citations or numbers.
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
  - The system still decides access, routing and evidence.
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
- The probe scorer gains the rows' status counts per arm.

### 3.2 Criteria, fixed before the runs

- Proposed values for the owner, committed in the probe criteria file before any run:
  - Unparseable: at most 1 row per run across all arms.
  - Negative arm: `not_in_evidence` or `partial` on at least 95% of rows in every run.
  - Positive arm: `not_in_evidence` on at most 1 of 39 in every run.
  - No regression in what is delivered: on the positive arm, rows that deliver every required fact stay within 1 of the current prompt's count in every run.
  - Current baseline count for delivered facts on the positive arm: 38-39 of 39.
  - Refusals on the positive arm stay at most 1 per run (current baseline: 0).
- Run evaluation rules:
  - The worst run decides.
  - A failure ends the attempt.
  - One revision of the prompt wording is allowed before the owner reviews.

### 3.3 Order

1. Write the prompt change in `nexus/nexus/llm/prompts.py` and the parser with tests (no DB, no LLM).
2. Commit criteria in the probe criteria file.
3. Run the offline probe.
4. Record results in `records/audit/`.
5. Owner decides on Unit 2.

## 4. Unit 2 — the field on the answer path

### 4.1 Non-streaming answers

- `generate_answer` in `nexus/nexus/llm/answer.py` parses the status line.
- `generate_answer` strips the status line from the text.
- `generate_answer` sets `AnswerResult.evidence_status`.
- The JSON answer response gains `evidence_status`.

### 4.2 Streaming answers

- The stream holds back text until the first line ends.
- The stream parses the first line.
- The stream strips the line and streams the rest of the text.
- If no line break arrives within a fixed character budget:
  - The held text is streamed unchanged.
  - The status is set to `unparseable`.
- The `done` event carries `evidence_status`.
- Latency implications:
  - The cost is a short delay before the first visible text.
  - The delay covers the status line only.
  - It cannot be measured on the keyless bridge, which returns the whole answer at once.
  - It is not measured for the API-key backend.

### 4.3 Consumers

- The answer responses (JSON and stream `done`) for API clients:
  - Enables a client to show a "not found in the documents" state instead of treating the text as an answer.
- `search_log`:
  - A new column `evidence_status` written with each answer row.
  - This SPEC does not change `no_answer`.
- The image-gap signal `v_image_gap_signal`:
  - Whether `v_image_gap_signal` counts `not_in_evidence` in its numerator is a separate decision for the owner (§8).
  - Under [[ADR-0002]] gate form, that gate's threshold must be set before observation.

## 5. Work items

1. Prompt change in `nexus/nexus/llm/prompts.py` and a parser with tests.
2. Recorder and scorer fields for `evidence_status`; criteria committed.
3. Unit 1 runs and audit record.
4. Unit 2, only after the owner approves the Unit 1 result:
   - The response field on `AnswerResult` and in JSON responses.
   - The stream hold-back logic.
   - The `search_log` column (a migration).

## 6. Out of scope

- Withholding or changing answers.
- The image-gap threshold.
- Any paid backend run (keyless bridge only; a paid run needs the owner's permission).
- The over-application risk in §2.2.

## 7. Not verified

- Whether the answering LLM writes the line reliably.
- Whether the line changes how the answering LLM answers.
- (Both of the above are what Unit 1 measures).
- The API-key backend.
- The public answer path's real corpus and query mix.
- The stream hold-back's effect on perceived latency.

## 8. Questions for the owner

1. Does the §2.2 reading of [[ADR-0002]] hold, or does this need an ADR first?
2. Accept the §3.2 criteria values?
3. Should `v_image_gap_signal` count `not_in_evidence` (decided separately, before observation)?
4. Three values (`answered`, `partial`, `not_in_evidence`), or two?
