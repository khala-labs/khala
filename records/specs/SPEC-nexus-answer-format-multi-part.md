---
id: SPEC-nexus-answer-format-multi-part
type: spec
title: Answer every part of a multi-part question in the brief profile — defer a part
  only when the answer would not fit, an amendment to the profile text
status: approved
linked_adrs: []
tags:
- nexus
- answer
- format
- amendment
date: '2026-12-02'
approved_by: LivingLikeKrillin
reviewed_at: '2026-12-02T03:56:58Z'
content_hash: sha256:5d90112a23e40f91620da9c4b539ab97da5cb8cb75d57f6c45ea28cb6c0b8940
---

# Answer every part of a multi-part question in the brief profile — defer a part only when the answer would not fit

No ADR is linked, so no backstop record is needed. Like the SPEC it amends, this adds no search channel,
index backend or dependency.

## 0. Why this is a separate document

`SPEC-nexus-answer-format-profile` is approved and stamped. Its §3.3 lists what the profile text says.

- **Item 2:** "Then two to four short points that support it."
- **Item 5:** "If the question asks several things, answer the main judgement first. Parts the evidence
  answers but that do not fit go in the 'ask next' line by name."

The stamp is checked on every push, so a later decision cannot be written into that body. This amendment
changes those two items and nothing else in that SPEC.

## 1. Goal

When a question asks several things and the evidence answers them, the brief answer answers each part, in
the order asked. It moves a part to the "ask next" line only when answering every part would exceed the
cap.

## 2. What was measured

All runs used fixed evidence, the keyless backend and 13 composite questions. Each composite question is
three Pack A questions in one numbered list. Each arm ran ten times, so it has 130 answers.

- [2026-12-02 remeasurement](../audit/2026-12-02-answer-format-profile-remeasurement.md)
- [2026-12-02 per-part rule](../audit/2026-12-02-answer-format-multi-part-rule.md), plan committed before
  the run.

| Arm | All three parts covered | "Ask next" line | Missing fact groups (of 790) | Facts share |
|---|---|---|---|---|
| No profile | 72/130 | 0/130 | 71 | 0.912 |
| `brief`, current text | 38/130 | 104/130 | 137 | 0.831 |
| `brief`, per-part text | 48/130 | 31/130 | 129 | 0.840 |

**How to read the columns.**

- **A fact group** is one `must_contain` group of a Pack A label: a set of alternative strings, one of
  which must appear. The three labels of a composite question have five to seven groups between them, and
  the 13 questions have 79. Over ten runs that is 790 per arm.
- **"All three parts covered"** means every group of all three labels appears. An answer that addresses a
  part but leaves out one detail does not count as covering it, so a part outside this column has not
  necessarily been dropped.

**What the current text does.** It deferred parts in 104 of 130 answers. The median body was 1,175 visible
characters against a cap of 1,800, so it deferred parts that fit. Item 5 itself allows deferral only when
a part does not fit.

**What the per-part text does.**

- **Deferral.** Deferred parts fell to 31 of 130.
- **Coverage.** Answers covering every part rose to 48.
- **Single questions.** On the 40 single Pack A questions nothing fell: facts share 0.983 and cited share
  0.995, against 0.980 and 1.000 without a profile.
- **Cap.** 529 of 530 answers in the per-part run were within the cap: 130 composite and 400 Pack A answers
  (40 questions, ten runs). The one over the cap was an answer whose shortening was rejected.

**What it does not do.** It does not bring the concrete details back. Missing fact groups fell only from
137 to 129, against 71 without a profile.

- **The facts-share threshold passed, but within the noise range.**
  - The plan fixed the threshold before the run: the `brief` mean may not fall more than 0.078 below the
    no-profile mean of 0.912. 0.078 is the larger of the range across the ten no-profile runs and one
    answer in one run.
  - The per-part text gave 0.840, a difference of 0.072. The current text gave 0.831, a difference of
    0.081, a miss by 0.003.
  - The two texts differ by 0.009, far less than 0.078.
- **Where the remaining loss comes from is a hypothesis, not a finding.** The answers stay near 1,180
  characters against a cap of 1,800, so the cap does not force it. That points to the length the model
  chooses. No arm varied the cap or the length instruction, so this is not isolated.
- This amendment does not claim to fix the loss.

**Thresholds of the per-part run.** The plan fixed all five before the run:

- **T1** within the cap ≥ 95%;
- **T2** composite facts share within 0.078 of no profile;
- **T3** Pack A facts share within 0.025;
- **T4** Pack A cited share ≥ 0.99 and within 0.025;
- **T5** one changed meaning after deletion blocks.

## 3. Design

### 3.1 The new items 2 and 5

The profile text in `prompts.py` says, in Korean:

2. Then two to four short points that support the conclusion. If the question has several parts, item 5
   applies instead.
   - Item 1 still applies: the answer opens with a conclusion of one or two sentences, and the per-part
     answers follow it. The text does not prescribe what that opening says for a multi-part question.
5. If the question asks several things, answer **each part** the evidence answers, in the order asked.
   - Each part gets one sentence of answer and one or two concrete points: commands, setting names,
     values.
   - Only if writing every part this way would exceed the cap, the parts that do not fit go in the "ask
     next" line by name.
   - Parts the evidence does not answer are said to be absent, never offered as a next question. This
     sentence is unchanged from profile §3.3 item 5.
   - **"Asks several things" is the model's reading of the question**, as it is under the current item 5.
     Nothing in code decides it.

### 3.2 What stays

- The other items of profile §3.3.
- Item 1's ban on announcing how many parts the question has.
- The cap, counting, shortening, streaming, the response and what is recorded (profile §3.4–3.8).
- The prompt for requests without a profile.

### 3.3 Versions

- `profile_text_version` changes, because the profile text is part of it.
- `prompt_version` changes, because it covers the assembly module.
- Default prompt hashes are unchanged.
- **Records without a profile.** Requests without a profile are recorded under the new `prompt_version`
  although their prompt is byte-identical. This is how every change to `prompts.py` has behaved since
  `prompt_version` was introduced. Comparing those rows across the change uses the default prompt hash,
  which the frozen tests pin, not `prompt_version`.

### 3.4 Both profiles

`brief` and `brief-detail` share one profile text, with only the cap filled in. The change therefore
applies to both. Only `brief` was measured. `brief-detail` has the larger cap of 3,000, so the deferral
condition is met even less often.

## 4. Invariants and tests

- **I1** The brief and brief-detail profile texts contain the new item 5. Item 5 asks for an answer per
  part in the order asked, and allows deferral only when every part would exceed the cap. The text no
  longer contains "answer the main judgement first" (`주된 판단 하나에 먼저`).
- **I2** Item 2 refers multi-part questions to item 5.
- **I3** The prompt for requests without a profile is byte-identical to before (frozen hashes in the
  tests).
- **I4** Every existing test of `SPEC-nexus-answer-format-profile` still passes unchanged. None of them
  checks the wording of items 2 or 5; they check the sources rule, the cap and the versions. The stamped
  SPEC body keeps the old items as the record of what was approved on 2026-12-01. This amendment is the
  current text.
- **Behaviour is measured, not tested.** No unit test can check that the model defers only when every part
  would exceed the cap. The model predicts its own length, and nothing in code enforces it. §6 holds the
  behavioural check.

## 5. Out of scope

- **The detail loss on multi-part questions** that remains with this text (§2). Raising the cap,
  measuring a cap that grows with the number of parts, or a separate profile for multi-part questions would
  each need their own measurement.
- **Synthetic composites.** All multi-part evidence comes from three independent questions in a numbered
  list. Prose questions with dependent sub-questions, or with two or more than three parts, may behave
  differently. This is not checked here.
- **Answers that cite nothing.** Two Pack A answers and one composite answer in the per-part run wrote no
  sources at all. The cited-share threshold held. They are recorded in the audit.
- **Any change to the cap or to shortening.**

## 6. How we will know it works

The per-part run of 2026-12-02 is the measurement. Its plan was committed before the run, and T1–T4 held.
T5, meaning after deletion, was not exercised because no answer was shortened.

After merge, no further run is required for this amendment. The next measurement that records profiled
answers on the composite set checks two numbers:

- answers with an "ask next" line, which must stay at or below 45 of 130;
- answers covering every part, which must stay at or above 38 of 130.

**Why these bounds.** The current text gave 104 and 38. The per-part text gave 31 and 48.

- 45 is 31 plus the per-run step of 13 answers, rounded up. It sits far below 104, so a return to the old
  deferral is caught.
- 38 is the level of the current text, so coverage that falls back to it is caught.

**If either bound is missed,** this amendment is reopened. The text either goes back to the approved
items, or it is revised and measured again.
