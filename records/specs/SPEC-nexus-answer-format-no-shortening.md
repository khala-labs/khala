---
id: SPEC-nexus-answer-format-no-shortening
type: spec
title: Remove shortening from the answer format profile — an answer over the cap is
  reported, not cut, an amendment to the profile
status: approved
linked_adrs: []
tags:
- nexus
- answer
- format
- amendment
date: '2026-12-03'
approved_by: LivingLikeKrillin
reviewed_at: '2026-12-02T08:54:15Z'
content_hash: sha256:3e76f1d7678bb8088f369221bf45f282d411e0245c48e51d130bb8f053aef0cd
---

# Remove shortening from the answer format profile — an answer over the cap is reported, not cut

No ADR is linked, so no backstop record is needed. This change removes code and a model call. It adds no
search channel, index backend or dependency.

## 0. Why this is a separate document

`SPEC-nexus-answer-format-profile` is approved and stamped.

- §3.5 defines shortening: a second model call picks units to keep when a non-streamed answer is over the
  cap, and code joins them.
- §3.7 and §3.8 report and record its outcome.
- §6 item 8 states that one case of changed meaning after deletion blocks shortening until it is revised.

`SPEC-nexus-citation-shape-tolerance` §3.5 added a full-text citation check to shortening.

The stamps cannot be edited, so this amendment records the removal. It changes those sections and nothing
else in either SPEC.

## 1. Goal

A profiled answer over the cap is sent as generated and reported as over the cap. No second model call
cuts it.

## 2. What was measured

Five runs on fixed evidence with the keyless backend, from the
[2026-12-01 measurement](../audit/2026-12-01-answer-format-profile-measurement.md) to the
[2026-12-02 per-part details test](../audit/2026-12-02-answer-format-part-details.md).

- **How rarely shortening is needed.** 9 profiled answers were over the cap before shortening, out of
  2,210. That total includes 40 streamed answers, none of which was over the cap and which are never
  shortened.
  - Counted over the 2,170 non-streamed answers, the rate is 9/2,170, about 0.4%.
  - **Where the nine are.** One is in the per-part run of 2026-12-02: its shortening was rejected for a
    changed citation report. The other eight are in the last run: 7 cut and 1 rejected the same way.
- **What happened when it ran.** Shortening ran on real answers in the last run only: 7 answers were cut
  and 1 was rejected. A person read the 7 against their originals and marked 3 as changed in meaning. By
  §6 item 8 of the profile SPEC, that blocks shortening.
- **A structural defect.** One cut answer kept an unpaired `**`. The unit splitter had treated "1." inside a
  bold numbered heading as a sentence end, and shortening removed only the first part, so the user would
  see broken markup.

**Fixing it is not worth its cost.**

- **What a fix involves.** It means revising the splitter and the locked markers, then running §6 item 8
  again on a fresh sample.
- **Why the sample is expensive.** §6 item 8 reads 20 shortened answers, or all of them if fewer. Since
  shortening fires on about 0.4% of answers, 20 fresh cut answers would take about 5,000 generations.
- **Why recordings will not do.** Re-running a fixed splitter on recorded over-cap answers is cheaper. It
  can check the splitter, but not meaning: the model's choice of units, and a person reading the result,
  are what §6 item 8 tests.
- **Ongoing cost.** Each cut also costs a second model call of about 6 seconds.
- **What holds the cap.** Generation alone keeps answers within it almost always.

## 3. Design

### 3.1 What is removed

- **Shortening.** The `shorten` function, its unit splitter, the locked-marker list, the shortening prompt
  and its parser.
- **The call in `generate_answer`.** It also re-ran citation and number validation on the cut text, so that
  goes too.
- **The settings.** The `answer:` section of `config.yaml` (`shorten_enabled`, `shorten_timeout_s`) and its
  loader.
- **The full-text citation check** that `SPEC-nexus-citation-shape-tolerance` §3.5 added to shortening, and
  that amendment's invariant I8 (shortening cases).
- **`AnswerResult.shorten_usage` and `shorten_ms`.**

### 3.2 What stays, so that callers and recorded rows do not change shape

**The `format` block keeps every key**, so the response contract does not change. The values become:

| Key | Value |
|---|---|
| `shortened` | always `false` |
| `shorten_usage` | always `null` |
| `visible_chars_before` | always equal to `visible_chars` |
| `shorten_outcome` | `not_needed` when within the cap, `still_over` when over it. The streamed path already used exactly these values for its answers, which were never cut |
| `over_cap` | `visible_chars > cap`: the visible characters of the body, with the sources block excluded (profile §3.4) |

**The `search_log` columns of migration 053 stay.**

- **Profiled rows, streamed or not.** `shortened` is written `false`, and `format_shorten_input_tokens`,
  `format_shorten_output_tokens`, `format_shorten_cost_usd` and `format_shorten_ms` are written `null`.
- **Rows without a profile** stay as today, with all ten columns `null`.
- **Telling old rows from new.** `shorten_outcome` is not a column, so old and new rows do not mix there.
  Rows written before the change can carry `shortened=true` or shortening costs; rows written after cannot.
- **Why keep them.** Dropping the columns would need a migration and would erase what earlier rows
  recorded.

**Everything else stays:** the cap in the profile text, counting, the sources block, streaming and the
profiles themselves.

### 3.3 Versions

- **`prompt_version` changes.** It is a fingerprint of the source of the assembly modules listed in
  `llm/prompt_version.py`, `nexus.llm.prompts` among them. The shortening prompt lived in that module, so
  removing it changes the fingerprint, although no prompt a model receives changes.
- **Default prompt hashes stay.** They are separate, frozen hashes of the assembled default prompt text in
  the tests, and they pass unchanged.
- **Where to split before and after.** A comparison should split at the deploy date of this change, as
  with any edit of `prompts.py` that does not change prompt text.
- **`profile_text_version` is unchanged,** because the profile text is unchanged.

### 3.4 Old configuration keys

`load_config` parses the YAML and returns it as a dict; it rejects no keys.

- A config that still carries `answer.shorten_enabled` or `answer.shorten_timeout_s` loads as before.
- Nothing reads those keys any more, so they have no effect.
- The repository's `config.yaml` drops them.

### 3.5 What else was only inside shortening

- **The full-text citation check** of `SPEC-nexus-citation-shape-tolerance` §3.5. It was defined in
  `llm/answer_format.py` and called only by `shorten`. Ordinary validation in `llm/citations.py` does not
  use it, so citation validation of every answer is unchanged.
- **The unit splitter and the locked markers** in `llm/prompts.py`. Only shortening used them.

## 4. Invariants and tests

- **I1** `generate_answer` with a profile makes exactly one model call, also when the answer is over the
  cap.
- **I2** For an answer over the cap, the `format` block has every key of `FORMAT_KEYS`, `over_cap=true`,
  `shortened=false`, `shorten_outcome="still_over"`, `shorten_usage=null`, and `visible_chars_before`
  equal to `visible_chars`. The answer text is the generated text, byte for byte.
- **I3** The non-streaming and streaming `format` blocks are equal on the same text, under the cap and over
  it.
- **I4** A recorded profiled row has `shortened=false` and `null` in the four `format_shorten_*` columns.
- **I5** The default prompt hashes are unchanged.
- **I6** `answer.shorten_enabled` and `answer.shorten_timeout_s` no longer exist in `config.yaml`, and no
  code reads them. A grep of `nexus/` for `shorten_enabled`, `shorten_timeout_s`, `answer_settings`,
  `split_units` and `shorten(` finds nothing.
- **I7** No code reads `AnswerResult.shorten_usage` or `shorten_ms`. The recorder reads `shorten_ms` with a
  `None` default, and a test builds a profiled answer and its `search_log` signals.
- **I8** Removed tests are those whose subject is shortening:
  - in `tests/test_answer_format_profile.py`, the unit-splitting, shortening, settings and parse tests;
  - in `tests/test_labelled_sources_line.py`, the shortening cases (I8 of the citation-shape amendment).
  - Tests of counting, the sources block, the profile text, the HTTP surfaces and citation validation are
    kept. The removed `test_a_shortened_answer_is_verified_again` checked validation of cut text only;
    validation of generated text stays covered by the citation validation tests.

## 5. Out of scope

- **What to do about answers over the cap.** They are reported and recorded, and nothing else is done with
  them. A caller that needs a hard limit can read `over_cap`.
  - No surface sends a profile today (profile SPEC §5). Slack, MCP, A2A and the CLI answer without a
    profile, so their answers were never shortened.
  - The longest answer recorded without a profile was 4,393 visible characters. Profiled answers were
    shorter in every run.
  - A surface with a hard message limit has to handle length itself, as it already does for answers
    without a profile.
- **Dropping the migration 053 columns.**
- **The measurement scripts.** They read `shorten_ms` with a default and keep working on old recordings.

## 6. How we will know it works

**No new measurement is needed.** The evidence is in §2, and the change only removes a code path.

**Checks:**

- the unit tests of §4;
- the full suite, with no new failures against master;
- the README test count, recounted after the shortening tests are removed.
