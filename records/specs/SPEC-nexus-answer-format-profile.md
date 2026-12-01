---
id: SPEC-nexus-answer-format-profile
type: spec
title: A caller-chosen answer shape — a named profile replaces the default format
  rules, and the size is counted by code
status: approved
linked_adrs: []
tags:
- nexus
- answer
- format
date: '2026-12-01'
approved_by: LivingLikeKrillin
reviewed_at: '2026-12-01T11:38:03Z'
content_hash: sha256:5c7368697129bd77f302da18e93451c80d61084005bf5328339ac04326bc6318
---

# A caller-chosen answer shape — a named profile replaces the default format rules, and the size is counted by code

No ADR is linked, so no backstop record is needed: this SPEC adds no search channel, index backend,
tokenizer, embedding model or connector, and changes nothing before the evidence packet is built.

## 1. Goal

A caller that shows the answer to a person reading one screen needs a **bounded shape**: a size cap, the
conclusion first, no restated question, and the sources gathered at the end. Nexus has no way to ask for
that. The default format text was written for complete answers to organisational questions:

- The section "질문이 여러 부분이면" (outside the core rules) asks the answer to **state how many parts
  the question has**, answer every part, and says silently dropping a part is worse than a short answer.
- Rule 2 (a core rule) asks for a `[출처: …]` on **every claim**.
- On turns where the retrieval rewrite changed the query, `USER_REQUEST_RULE` adds "answer fully as
  usual; do not shorten on your own when there is no request".
- `answer_context` can carry format instructions and its header tells the model to follow them, but they
  sit beside the sections above and do not replace them. A pilot that put a size and order instruction
  in the system prompt in place of those sections produced answers 4–8 times shorter, yet still
  1.3–1.9 times over the requested size: **the prompt alone does not hold a cap.**

This SPEC adds a **named answer profile**. A request names a profile; the profile's text, which lives in
code, replaces the format sections. The grounding rules are kept. After generation, **code counts the
size**. A non-streaming answer over the cap is shortened by **deleting whole units of the original**,
chosen by the model and assembled by code, so nothing new can be written. The response says what
happened.

What this costs the reader: with sources gathered at the end, a reader can no longer see which source
backs which sentence. Citation verification is unaffected (it checks that a cited source exists in the
evidence, not which claim it backs).

Without a profile, prompts, verification and recorded rows are unchanged (§4 I1 states the exact
boundary).

## 2. What exists

- **Prompt assembly.** `build_prompts` (`nexus/llm/prompts.py`) is the one assembler. The streaming
  handler calls it directly (`api.py`, `/search/answer/stream`). `/search/answer`, A2A, the CLI and the
  evaluation scripts reach it through `generate_answer` (`nexus/llm/answer.py`). Slack and MCP call HTTP
  `/search/answer`.
- **Model calls.** The non-streaming path calls `LLMService.generate_full`; the stream calls
  `LLMService.stream`. `max_tokens` defaults to 4096 as a method argument; the Anthropic backend passes
  it, the keyless bridge does not. The bridge's `stream` buffers: it yields the whole text once.
- **`answer_context`** reaches only the two HTTP answer surfaces and is ignored when `evidence_only`.
- **Shape.** `search/format_compliance.py` measures by string rules, without an LLM judge. Its `CHECKS`
  are `three_sentences`, `table`, `shorter`; there is no conclusion-first or preamble check.
  `shape_if_measured` writes to the spans row only when span capture is on.
- **Citations.** `validate_citations` finds prefixed `[출처: …]` anywhere in the text. Prefixed citations
  are not de-duplicated; bare `[제목]` citations are added only when verified and new. A sources line
  written without brackets yields zero citations and zero unverified ones.
- **Prompt version.** `prompt_version` hashes the full source of the assembly modules. Text that lives in
  config is not covered.
- **Failure paths.** Empty evidence, LLM not configured and generation failure return fixed notices; the
  non-streaming failure appends the evidence dump to the notice.

## 3. Design

### 3.1 Profiles: defined in code, named in the request

- A profile is a constant in `nexus/llm/prompts.py`: its text **and its cap**. Both go into the prompt —
  the cap as a number in the profile text ("본문은 1,800자 안") — so the model can tell the profiles apart,
  and `prompt_version` covers both. Two profiles ship:

  | Name | Cap (visible characters of the body) |
  |---|---|
  | `brief` | 1,800 |
  | `brief-detail` | 3,000 |

  The text is shared; the cap is substituted. Caps are positive integers, checked by a test.
- `config.yaml` holds only operating switches: `answer.shorten_enabled` (default true) turns the
  shortening call off without a deploy, and `answer.shorten_timeout_s` (default 20). Neither changes what
  the model is told.
- The request carries only `answer_profile: str | None` on `AnswerRequest`. It is validated at handler
  entry, before retrieval; an unknown name is **422**, matching how this API rejects other bad input. For
  the stream this happens before the response starts.
- **The caller chooses the cap** by choosing the profile. Nexus does not guess from the question whether
  it is a definition or a request for detail: there is no component that knows the request type, and a
  word-list guess that misfires would shorten a normal answer. (A detector can be measured later in
  shadow; that is a separate SPEC.)
- With `evidence_only`, the profile is not used, like `answer_context`; the response says
  `answer_profile_used: null`.
- A2A and the CLI do not take a profile in this SPEC. Slack, MCP and the web chat do not send one. This
  SPEC changes no existing surface's behaviour; it adds a request field.

### 3.2 What the profile replaces and what it keeps

The system prompt is assembled from named parts so the profile can swap exactly the format parts.

| Part | With a profile |
|---|---|
| Rules 1, 3, 4, 5, 6, 7 | kept verbatim |
| Rule 2, first sentence (a citation on every claim) | replaced: "cite the documents you used in one line at the end, written exactly as `출처: [출처: 제목, 섹션] [출처: 제목, 섹션]` — **one bracket per document**, never two documents in one bracket" (the validator reads `[출처: A, B]` as title A, section B) |
| Rule 2, the sentence on using the bracketed evidence title, and the "do not echo the previous citation" bullet | kept |
| Section "질문이 여러 부분이면" | replaced by the profile text |
| Section "답변 형식" | replaced by the profile text, which keeps "한국어로 답변하세요" and says a design/observed difference is stated in one sentence (no separate section, since there are no headings) |
| `USER_REQUEST_RULE` (two-sentence turns only) | a profile variant of the whole rule: explicit user format requests are followed **inside the cap**; the "answer fully, do not shorten" sentences are absent |
| `WEAK_EVIDENCE_RULE` | kept, and it wins over the profile's shape |
| User prompt, single-sentence turn | unchanged |
| User prompt, two-sentence turn, closing "평소대로 충실히 답하세요" | "프로필의 크기 안에서 답하세요" |

**Precedence**, written into the profile text and pinned by tests: grounding rules (1–7) > the cap >
the user's explicit format request > `answer_context` format instructions > the profile's default shape.
When a grounding rule needs more room than the cap (a conflict that must be stated, a scope that must
be named), the rule wins and the answer is reported `over_cap`.

### 3.3 The profile text

In Korean in `prompts.py`. It says:

1. The first paragraph is the conclusion in one or two sentences. Do not restate the question; do not
   open by announcing how many parts the question has.
2. Then two to four short points that support it.
3. Optionally, one line naming what the reader could ask next — only things the evidence answers.
4. No headings, no tables, unless the user explicitly asks for a table.
5. If the question asks several things, answer the main judgement first. Parts the evidence answers but
   that do not fit go in the "ask next" line by name. Parts the evidence does **not** answer are said to
   be absent, never offered as a next question.
6. Gloss internal names (module names, document numbers, abbreviations) in a phrase the first time.
7. If the evidence does not answer, say so in the first sentence.
8. One line at the end, `출처: [출처: 제목, 섹션] [출처: 제목, 섹션]`, with each document used once and one
   bracket per document.

### 3.4 Counting

- `visible_chars(text)` in `search/format_compliance.py`: the body with markdown syntax removed (heading
  markers, emphasis markers, list markers, table pipes and separator rows, code fence lines), counted in
  Unicode code points after NFC, with runs of whitespace counted as one. A `#` or `|` inside inline code
  or a code block is text and is counted. Inline `[출처: …]` citations left in the body are visible text
  and are counted; the profile asks for none, so a body that still carries them pays for them. The
  citation syntax is parsed with `citation_syntax`, not the simpler regex in `format_compliance`.
- **The sources block is not counted.** Code finds it by walking back from the end of the text: after
  stripping markup (`**`, list markers) and a leading `출처:` label, every consecutive line that consists
  only of prefixed citations belongs to the block. Citations are parsed with `citation_syntax`'s depth
  counting, so titles containing brackets do not break the block. This covers `출처: [출처: A] [출처: B]`,
  `[출처: A] [출처: B]`, `**출처:** …`, `- 출처: …` and one citation per line. The cap applies to the body,
  so long document titles do not push out content.
- `visible_chars` is not added to the shape keys of `shape()` (that would change spans rows of requests
  without a profile); it is reported in the `format` block.

### 3.5 Shortening (non-streaming only)

When the body is over the cap and the answer is a normal answer (not an abstention, not a fixed notice,
not a failure):

1. Code splits the body into numbered units: paragraphs, and inside them list items and sentences. A
   sentence ends at `.` `!` `?` `。` followed by whitespace or the end of the paragraph, or at a newline —
   the same boundary `format_compliance.sentence_count` uses, so `3.5` and `1.` (no space after the dot)
   do not split. A boundary inside a citation bracket, inline code or a quotation does not split. A line
   without final punctuation is one sentence. Each
   unit keeps its own leading separator (newline, list marker), so keeping every unit reproduces the body
   byte for byte. A list item is kept only with the sentence that introduces its list. The splitter and
   the shortening instruction live in `prompts.py`, so `prompt_version` covers them.
2. One model call receives only the numbered units and the cap, and returns the **unit numbers to keep**,
   with the instruction to keep the conclusion, any statement of scope, conflict or absence, and the
   order. It receives no evidence and writes no text.
3. Code builds the new body from the original units in their original order. Some units are **locked**
   and kept whatever the model returns:
   - unit 1 (the first paragraph), and the first sentence when the weak-evidence rule was active;
   - any unit containing a qualifier, exception, conflict or absence marker from a fixed list in
     `prompts.py`. The list is kept short on purpose, so it does not lock most units: `단,` `다만`
     `에만 ` `에 한해` `예외` `제외하고` `반면` `어긋나` `충돌` `확인할 수 없` `근거에 없`. §6 reports how
     often locked units forced the original back, so a list that locks too much is visible.
   The marker list is not a classifier that decides behaviour on its own: a false match only keeps an
   extra unit, which can make the result stay over the cap (then the original is returned). A miss is
   the case §6 item 8 looks for. A kept list item — locked or chosen — brings its introducing sentence
  with it, even if the model dropped that sentence; if that pushes the result over the cap, the original
  is returned. The sources block is re-attached unchanged.
4. Code re-runs `validate_citations` and `validate_numbers` on the final text. Because the final text is
   made of original units, its citations and numbers are a subset of the original's; a test pins that.
5. The sources block cannot lose citations (it is re-attached unchanged). Inline citations can: if a
   verified citation in the original body is missing from the final body and its document is not in the
   sources block, the shortening is rejected.
6. If the new body is within the cap, it is returned (`shortened=true`). Otherwise, or if the call fails,
   times out, returns an invalid list or is rejected by step 5, the original is returned with
   `over_cap=true`, `shortened=false`. A shortening failure is not `llm_failed`.

Never cut mid-unit. The shortening call has a time budget (`answer.shorten_timeout_s`, default 20
seconds). The default is a starting value, not a measured one; §6 reports the latency of the first
generation and of shortening so it can be set from data. `answer.shorten_enabled: false` turns
shortening off; answers are then measured and reported but never shortened.

**What deletion cannot prevent.** Deleting a sentence can still change meaning: removing a scope
sentence ("only in area X") turns a narrow statement into a general one. The instruction asks the model
to keep such sentences, but code cannot see which sentence limits scope. §6 measures facts before and
after shortening and has a person read a sample of shortened answers.

### 3.6 Streaming

The stream sends text as it is generated, so it is not shortened. The final event carries the same
`format` block, built by the same function, with `shortened=false`. Whether this is acceptable is decided
by measurement (§6): the share of answers within the cap **before** shortening is the stream's real
result. `visible_chars` is computed once, on the assembled final text, and must equal what the
non-streaming path computes for the same text, however the deltas were split. If the share is below the
threshold in §6, the next step is a separate SPEC choosing between buffering
profiled streams and a token budget derived from the cap; this SPEC does not set `max_tokens`, because
the text path does not return a stop reason and a cut answer would go unseen.

With the keyless bridge the stream is already one chunk.

### 3.7 What the response says

One function, `format_report(...)`, used by both HTTP handlers, builds:

```
format = {profile, cap, visible_chars, visible_chars_before, over_cap, shortened,
          shorten_outcome, shorten_usage, sources_line, profile_text_version}
```

- `shorten_outcome`: one of `not_needed`, `shortened`, `still_over`, `locked_over` (locked units kept it
  over the cap), `rejected_citation`, `failed`, `disabled`, or `None` when not measured.

- `sources_line`: whether a `출처:` line with at least one prefixed citation was found.
- `profile_text_version`: a short hash of the profile text, so a change of text is visible even where
  only `format` is kept.
- On abstention, fixed notices and failures, the block is present with every value `None` except
  `profile` (measured-nothing, not lost; the same convention as the shape keys).
- Without a profile, the key is absent.

### 3.8 What is recorded

A migration adds nullable columns to `search_log`: `answer_profile`, `format_cap`, `visible_chars`,
`visible_chars_before`, `over_cap`, `shortened`, and the shortening call's usage, cost and time
(`format_shorten_input_tokens`, `format_shorten_output_tokens`, `format_shorten_cost_usd`,
`format_shorten_ms`), like the query rewrite's `rewrite_*` fields. The response's `format` block carries
the same usage as `shorten_usage`, because the answer's `usage` means the first generation only. Unknown usage stays
`None` as today. The existing answer usage and `llm_ms` keep meaning the first generation only; the
query-rewrite fields are untouched. Rows of requests without a profile get `NULL` in the new columns and
are otherwise unchanged.

## 4. Invariants and tests

- **I1** Without a profile: the system prompt (all four variants — plain, user-request rule, weak
  evidence, both) and the user prompt templates hash to sha256 literals frozen from the commit before this
  change; citation and number reports, `format_compliance` shape keys, spans rows and the pre-existing
  `search_log` columns are unchanged, and the response's set of keys is unchanged (`answer_profile_used`
  appears only when the request sent a profile). **Exception:** the value of `prompt_version` changes,
  because the assembly module's source changes; that is its job.
- **I2** With a profile: rules 1 and 3–7, rule 2's title sentence and its bullet appear verbatim; the
  replaced strings — named constants in `prompts.py` — do not appear.
- **I3** Unknown profile → 422 on both HTTP surfaces, before retrieval runs (asserted by a retrieval stub
  that must not be called).
- **I4** `visible_chars`: markup removed; code-span `#` and `|` counted; whitespace runs counted once;
  NFC; the sources block excluded; inline citations in the body counted. Cases at the cap and one over.
  A text sent as stream deltas split at arbitrary points gives the same count as the same text
  non-streamed.
- **I5** Shortening: exactly one call; keeping every unit reproduces the body byte for byte; the result
  is a subsequence of original units; a list item never appears without its introducing sentence, also
  when the item was locked and the model dropped the introduction, and when restoring the introduction
  pushes the result over the cap the original is returned with `over_cap=true`;
  losing every verified citation rejects the shortening; a unit stating a scope ("이 수치는 시험 환경에만
  적용된다"), an exception or a conflict is kept even when the model drops it, while numbers and
  citations alone would not have caught its loss; unit 1 kept; the
  weak-evidence first sentence kept; the sources line identical; final citation and number sets are
  subsets of the original's; on timeout, empty or invalid output, the original is returned with
  `over_cap=true` and `llm_failed` is false.
- **I6** No shortening call and a `None`-valued `format` on empty evidence, LLM not configured, and
  generation failure, on both surfaces.
- **I7** End-gathered citations: the same set of (title, section) and the same verification outcome as
  the same citations inline; a sources line without brackets gives `sources_line=false`; the five block
  shapes of §3.4 are all found and excluded from the count; a line `출처: [출처: A] [출처: B]` gives two
  verified citations for two documents in the evidence.
- **I8** Both HTTP surfaces pass the profile: behavioural tests send real requests and capture the system
  prompt the model received. The profile is a keyword-only argument without a default on
  `build_prompts` and `generate_answer`, so a call site that forgets it fails; every existing caller
  (the streaming handler, `/search/answer`, A2A, the CLI, and the scripts that call either function) is
  updated to pass `profile=None` explicitly. The implementation plan lists them.
- **I9** Precedence: a user sentence asking to ignore the cap does not change the profile text; a user
  request for a table yields the table rule; weak evidence keeps its first-sentence rule.
- **I10** `evidence_only` with a profile: no `format` key, `answer_profile_used: null`.
- **I11** Changing the profile text changes `prompt_version` and `profile_text_version`.
- **I12** The `search_log` columns are written for profiled requests and `NULL` otherwise.
- **I13** The `format` block has exactly the keys in §3.7, on both surfaces.
- **I14** Sentence splitting: `3.5`, `1.`, a dot inside a citation bracket or inline code, and a line
  without final punctuation do not create a boundary; the round trip of I5 holds on these cases.
- **I15** `shorten_enabled: false` → no shortening call; `shorten_outcome="disabled"`.

## 5. Out of scope

- The answer seeing earlier turns. The profile's "ask next" line depends on follow-up questions, which
  today use history only for the retrieval rewrite; a separate SPEC.
- Making a stream fit the cap (§3.6 says when that SPEC is needed).
- A detector that picks the cap from the question.
- Figures in answers.
- Any existing surface sending a profile (web chat, Slack, MCP, A2A, CLI).
- Who may use which profile, and a spending cap on shortening. Any principal may name any profile; the
  shortening call is a second model call, so a paid backend pays for it. The only controls in this SPEC
  are `answer.shorten_enabled` and the recorded `format_shorten_cost_usd`.

## 6. How we will know it works

Offline, on recorded questions with fixed evidence and the same model, with and without `brief`. Running
and judging are separate: answers are recorded first, then judged against the frozen baseline.

1. **Noise floor first.** The no-profile arm is run ten times, as SPEC-nexus-multi-turn-narration §5.1
   requires (five runs underestimated the spread there). The noise floor of each measure below is its
   range (max − min) across the ten runs, recorded before the profile arm runs.
2. **Comparison.** The profile arm is also run ten times. A measure "falls" when the profile arm's mean
   is below the no-profile arm's mean by more than the noise floor.
3. **Size.** Pre-registered thresholds:
   - non-streaming, after shortening: **at least 95% of normal answers within the cap**;
   - stream, measured **on the stream itself** — real `/search/answer/stream` requests, the `format`
     block of the final event, normal answers only, for each backend a caller will use (the Anthropic
     backend streams with a different call than it generates): **at least 90% within the cap**.
   Reported with them: the share within the cap before shortening, and the counts of each
   `shorten_outcome` (a high `locked_over` count means the marker list locks too much).
4. **Citations.** Share of answers with at least one verified citation, and the distribution of citation
   counts. Must not fall (item 2).
5. **Facts.** `facts_present` from `scripts/ko_eval_answer_quality.py`, with and without the profile,
   and before and after shortening. Must not fall (item 2).
6. **Latency.** First-generation time and shortening time, median and 90th percentile, per backend.
   Reported, not gated; it is what the shortening time budget is set from.
7. **Shape.** Headings, tables and the sources block are counted by code. Conclusion-first and
   no-preamble are judged by a person, because no string rule decides "this sentence is the conclusion":
   30 profiled answers drawn at random with a recorded seed, each marked pass or fail on both.
8. **Meaning after deletion.** A person reads 20 shortened answers (all of them if there are fewer),
   drawn at random with a recorded seed, next to their originals, and marks any whose meaning changed
   (§3.5). **One** case of changed meaning — a lost scope, exception, conflict or absence, or any other
   change — is enough to block: the marker list or the shortening is revised and this item is run again
   on a fresh sample before any caller relies on shortening.

If the stream threshold in item 3 fails, the stream follow-up SPEC is needed before any caller depends on
the cap. If item 4 or 5 fails, or the non-streaming threshold in item 3 fails, the profile text or the
shortening is revised and measured again.
