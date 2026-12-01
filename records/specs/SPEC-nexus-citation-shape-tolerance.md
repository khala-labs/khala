---
id: SPEC-nexus-citation-shape-tolerance
type: spec
title: Read the sources line the model actually writes — a labelled line of brackets
  is a sources line and its brackets are citations, an amendment to citation validation
  and the sources block
status: approved
linked_adrs:
- ADR-0004
- ADR-0006
tags:
- nexus
- llm
- grounding
- answer
- amendment
date: '2026-12-02'
approved_by: LivingLikeKrillin
reviewed_at: '2026-12-01T20:12:21Z'
content_hash: sha256:9d70809f27aed1ac20269353df6844665724537a59f5cb44f328c2fba7ae979f
---

# Read the sources line the model actually writes — a labelled line of brackets is a sources line and its brackets are citations

## 0. Why this is a separate document

Two approved and stamped SPECs fix the grammar this document changes. Their body hashes are checked on
every push (`scripts/ledger_integrity.py`), so a later decision cannot be written into them without
forging what was approved.

- **`SPEC-nexus-citation-validation` §4.1** reads one citation shape, `[출처: 제목, 섹션]`. A citation that
  does not resolve is reported as unverified.
  - The code later added a second shape without a SPEC: the unprefixed `[제목, 섹션]`. It counts only when
    it resolves (`llm/citations.py` `_bare_inner_citations`, 2026-08-17).
  - This amendment records that rule too, because §3.3 builds on it.
- **`SPEC-nexus-answer-format-profile` §3.4** defines the sources block as the lines at the end of the
  answer that consist only of **prefixed** citations.

This amendment changes those two rules. It also makes shortening enforce the subset guarantee that
profile SPEC §3.5 already states (§3.5 below). Nothing else in either SPEC changes, and no prompt changes.

## 1. Goal

**A labelled sources line.** This is a line such as `출처: [제목] [제목]`: the `출처:` label followed only by
square brackets.

- At the end of the answer it is recognised as the sources block, whether or not each bracket repeats the
  prefix.
- Its brackets are citations by intent. One that does not resolve is reported as unverified.
- The validator and the block rule read that line with one predicate.

**Principle.** The code reads what the model writes. The prompt does not have to force one shape.

## 2. What was measured

Both runs used fixed evidence and the keyless backend:

- [2026-12-01 measurement](../audit/2026-12-01-answer-format-profile-measurement.md);
- [2026-12-02 remeasurement](../audit/2026-12-02-answer-format-profile-remeasurement.md).

**Labelled tail lines.** Some profiled answers ended with `출처: [데몬셋(DaemonSet)에서 롤백 수행]`, a
labelled line whose brackets lack the inner prefix.

- The validator resolves these brackets through the unprefixed rule and counts them as verified.
- The block rule does not count the line, so it stays in the body. It is counted against the cap and
  reported as `sources_line=false`.
- Counted one by one in the 1,560 non-streamed recorded answers, there were 125 such lines: 7 on
  2026-12-01 and 118 on 2026-12-02.
  - Every one had exactly this shape, the label followed only by square brackets and separators.
  - Every bracket on them resolved to a packet title.
- The rule reworded in #73 asked the model to keep the inner prefix. On the same 40 questions the count
  was 91 after that change, against 7 before. This is an observation; the cause was not isolated.
  - The conclusion drawn is only that the prompt does not reliably hold one shape. That is the reason to
    fix the reading side.

**Round brackets.** These are kept out of this amendment (§5).

- Three non-streamed answers wrote a title in round brackets, as in `(출처: 파드 및 컨테이너 리소스 관리)`.
  These were 2026-12-01 run 2 q002 and run 7 q023, and 2026-12-02 run 4 q021.
- Six more wrapped square brackets in them, as in `(출처: [A] / [B])`. Their square brackets are read today.
- Counted this way, by the text `(출처:`, 2026-12-01 had 8 of 400. Its audit described only the q002 answers.
- Only one answer, 2026-12-01 run 2 q002, had no other citation.
- **Why they are deferred.** Reading round brackets brings in problems that this one answer does not
  justify: nesting with square brackets, quoted evidence, and units that shortening rejoins. Both reviews
  of the first draft found them.

## 3. Design

### 3.1 Spans

A citation span in this amendment is a square-bracket span found by `citation_syntax.bracket_spans`. That
is the depth-counting finder the bare pass uses. The prefixed pass has its own depth search, with the same
rule for nesting.

- **Not a span:**
  - An empty bracket (`[]`, `[ ]`). Today's bare pass skips it.
  - A markdown link `[…](…)`. Today's bare pass skips it.
- **Round brackets** are never spans in this amendment.

### 3.2 The labelled sources line

A line is a **labelled sources line** when both conditions hold on its **normalised form**.

**The normalised form** is the line after the steps `_only_citations` already takes, in its order:

1. trim the line;
2. remove one leading list marker;
3. remove every `**` and `__`;
4. trim again.

Blockquote and heading markers are not stripped on this path. The normalised form is used only to decide
the predicate. Inner texts passed to `_classify` come from the original line, so a title containing `__`
resolves as written.

1. **The label.** The normalised form starts with a match of `format_compliance._SOURCES_LABEL`.
   - That regex is `^(?:출처|참고|Sources?)\s*:\s*`. It is case-sensitive, takes an ASCII colon, and allows
     spaces before it.
   - No other variant is added.
2. **The rest.** What follows the label consists of at least one span (§3.1) and otherwise only the
   separators `_only_citations` allows today: spaces, `,`, `·`, `;`.

**What does not qualify.**

- Any other text after the label makes the line not qualify, for example `참고: 이 값은 [선택] 사항입니다`,
  `출처: [A] (2절)` or `출처: [A] / [B]`.
- A label-only line, `출처:` with a list below it, does not qualify, and neither do the list lines under it.

**Evaluated per line.** The predicate and pass 3 (§3.3) run the finder on the text of one line at a time.
An unclosed `[` earlier in the answer, which stops the whole-text finder, therefore does not hide a
labelled line from them.

**Where the predicate is used.**

- **The validator (§3.3)** decides with it whether the brackets on a line are citations by intent. The
  line's position does not matter. A labelled sources line in the middle of the body is still checked, and
  it stays in the body.
- **The sources block (§3.4)** decides with it whether the line belongs to the block.

### 3.3 What the validator counts

Today the list is built in two passes, and both are unchanged:

1. **Prefixed brackets.** Every `[출처: …]`, verified or not, in text order. They are not de-duplicated.
2. **Bare brackets.** Each resolved bare `[…]` whose (title, section) is not already listed, in text order.
   This already includes resolved brackets on labelled sources lines.

This amendment adds one pass after them:

3. **Every span on a labelled sources line.** The finder runs on each labelled sources line by itself
   (§3.2), so a span is reached even when passes 1 and 2 stopped earlier. Pass 1 starts only at `[출처:`
   and stops at the first one that is unclosed. Pass 2 scans every `[` and stops at the first unclosed
   one. Spans are taken in text order, and each is classified in this order:
   - **The key.** Take the inner text, trim it, and remove one leading `출처:` prefix with the spaces
     around it, if present.
   - **First try.** Classify the key with the existing `_classify`, all of its rules unchanged. Titles that
     contain `__` resolve here.
   - **Second try**, only if the first fails. Remove `**` and `__` from the inner text, trim it, remove one
     leading `출처:` prefix again, and classify that. This lets markup such as `[**출처:** A]` not make a
     real source unverified.
   - **Resolved.** Append the entry if its (title, section) is not already listed.
   - **Unresolved.** Append `{title: <key as written>, section: "", verified: false}` if no entry with that
     title is already listed.
   - **Duplicates.** A span that pass 1 or 2 already read is a duplicate by these keys, so it adds nothing.
     Pass 1 gives an unresolved `[출처: X]` the title `X`. Two identical unresolved brackets give one entry.

**Why the label changes the rule.**

- The label states that its brackets are citations. An unresolved one there is the fabricated-source
  signal principle 2 asks for.
- Without a label, an unresolved bare bracket may be a checklist, a footnote or an option list. That is why
  the code counts bare brackets only when they resolve. This amendment keeps that rule outside labelled
  lines.

**Copied evidence.** An answer may copy a labelled line from the evidence body, such as
`참고: [외부 문서]`. `as_quoted_content` does not rewrite it. Pass 3 then reports the unresolved bracket as
the answer's unverified citation. That is intended: the answer presents the line as its own sources.

**Unchanged.**

- Passes 1 and 2.
- `as_quoted_content`.
- The meaning of "verified": a source with that title was shown (citation-validation, I-007).
  - It says nothing about whether the cited document supports the claim.
  - Two packet documents that share a title are not told apart. This amendment adds no ambiguity.
- **Streaming.** Citations are validated once, on the accumulated full text, for the `done` event
  (citation-validation §4.2).

### 3.4 The sources block

`split_sources` walks back from the end of the text. A line joins the block when either condition holds:

1. **As today.** It consists only of prefixed citations `[출처: …]`, with or without the label.
2. **New.** It is a labelled sources line (§3.2).

**Recognition is by shape.** `split_sources` has no evidence to resolve against. A fabricated
`출처: [없는 문서]` tail line joins the block, and by §3.3 pass 3 it also raises the unverified count. The
format signal and the grounding signal therefore cannot disagree in a fabricated source's favour.

**`has_sources_line`.**

- **New definition.** It is true when the block holds a literal `[출처:`, as today, or a labelled sources
  line. Pass 3 checks every labelled sources line, so the new path never makes `sources_line` true on a
  line the validator did not check. The existing literal path is unchanged, including its existing gap: an
  unclosed `[출처:` earlier in the text can stop pass 1 before a literal block line.
- **One existing case changes with it.** A block line such as `출처: [**출처:** A]` is split off today, but
  `has_sources_line` is false for it, because the raw text has no literal `[출처:`. It is a labelled
  sources line, so after the change it is true, and pass 3 checks it.
- **An unlabelled line stays as today.** An unlabelled block line such as `[**출처:** 없는 문서]` is split
  off today and gives `sources_line=false`. It still gives false, because it is not a labelled line.

### 3.5 Effects

**Profiled answers.** Only these carry a `format` block.

- `visible_chars` is computed on the new body. Whitespace normalisation and any preceding line that now
  joins the block move it, so it is not simply "minus the tail line".
- `sources_line` becomes true for a recognised tail line.
- **Streamed answers** report the same `format` values, computed by the same functions on the assembled
  text (profile SPEC §3.6). They are never shortened.

**Shortening.** Shortening rejects a result that loses a verified inline citation that is not in the
sources block (profile SPEC §3.5). The unit of loss stays (title, section).

- **Fewer answers need shortening.** A labelled tail line now leaves the body, so an answer that was over
  the cap only because of that line becomes `not_needed`.
- **More is protected.** The block can now hold verified citations from a labelled tail line, so deleting
  an inline citation to the same (title, section) is no longer a loss.
- **A different section in the block does not protect.** An inline `(A, 2절)` deleted while the block holds
  only `(A, "")` is still rejected, as today.
- **Spans cut by deletion.** The unit splitter tracks square-bracket depth within a line (`prompts.py`).
  It resets at each line and does not count brackets inside inline code. A span that crosses lines, or one
  holding a `[` inside inline code, can therefore be cut. The full-text checks below catch every such cut
  that changes the citation report. Deleting a unit that holds an unclosed `[` can also release the spans
  after it; the same checks catch that.
- **A labelled line in the middle can become the tail.** Deleting the prose after it makes it the last
  line, so the final `format`, computed on the final text, counts it as the block.
  - Shortening's own cap check measures the new body before that split, so it can count the line.
  - The difference only makes shortening stricter than the final `format`. It never lets an answer over
    the cap through.
- **The subset guarantee of profile SPEC §3.5 is restored.** That section says the final citations are a
  subset of the original's.
  - **It fails today.** Deleting a unit that holds an unclosed `[` releases the spans after it, so the
    shortened text can gain a verified citation the original did not have. Example: `Intro.`, then
    `[미완성`, then `Keep [A].`, with the middle unit deleted.
  - This gap exists today and is not caused by this amendment.
  - **Unclosed brackets can also hide citations.** Deleting the unit that holds a closing `]` can leave an
    earlier `[출처:` unclosed. That hides a verified citation in the re-attached block from the full-text
    validator, and it can change the title of an unverified one.
  - **This amendment closes both.** After the existing checks, shortening validates the original and the
    final **full text**, block included, against the same packet. It rejects the result as
    `rejected_citation`, and returns the original, unless all three hold:
    1. the final verified (title, section) set equals the original's, less only the pairs the existing rule
       allowed to go, which are inline citations whose document stays in the block;
    2. no verified pair appears that the original did not have;
    3. every unverified title in the final text was an unverified title in the original.
  - Pairs whose document stays in the block are still present in the full text, so rule 1 in practice
    requires the full-text verified set to be unchanged.

Neither measurement ran shortening, so these effects are pinned by unit tests (I8), not by §6.

**Every answer surface.**

- **Unchanged.** No prompt text, no `prompt_version`, no `profile_text_version`, no response field.
- **The citations list** can gain entries, only from pass 3, always after the existing ones. These are
  spans on labelled lines that passes 1 and 2 did not reach or could not resolve. It never loses or
  reorders an entry, on the same input and packet.
- **The unverified count** can rise only through pass 3.
- **Web.** The citation strip de-duplicates by label and lets unverified win a clash. A fabricated title on
  a labelled line now shows the warning tone and "k of N not found in the evidence". That is the intended
  signal. No web code changes.
- **Recorded metrics.** `search_log.n_citations`, `unverified_citations` and `citation_fabrication_rate`
  change meaning from the deploy, on every surface that records them. That includes the answers A2A and the
  CLI produce, even though those surfaces do not display the fields.
  - Nothing in a row marks the change, because `prompt_version` does not move.
  - A seven-day window that spans the deploy mixes both grammars.
  - The deploy date is written in the implementation PR and in the §6 audit record. Comparisons across it
    are made only by re-judging recordings.

## 4. Invariants and tests

- **I1** On the same input and packet, the old list is a prefix of the new list. Entries are appended only
  by pass 3. This is checked over fixtures and over the recordings in §6.
- **I2** The unverified count never falls. It rises only through pass 3.
- **I3** Labelled sources line predicate.
  - These qualify: `출처: [A] [B]`, `**출처:** [A]`, `- 참고: [A], [B]`, `Source : [A]`.
  - These do not qualify:
    - `참고: 이 값은 [선택] 사항입니다`;
    - `출처: [A] (2절)`;
    - `출처: [A] / [B]`;
    - `source: [A]`;
    - `출처：[A]` (full-width colon);
    - `> 출처: [A]`;
    - `출처: []`;
    - `출처: [A](https://…)`;
    - `출처:` followed by list lines.
- **I4** Validator on labelled lines.
  - `출처: [A]` with A in the packet gives one verified entry.
  - `출처: [없는 문서]` gives exactly one unverified entry, and the same line in the middle of the body gives
    the same.
  - `출처: [출처: 없는 문서]` gives exactly one unverified entry, from pass 1.
  - `출처: [없는 문서] [없는 문서]` gives one.
  - A title containing `__`, cited on a labelled line, resolves.
  - An unlabelled `[없는 문서]` still adds nothing.
  - After an earlier unclosed `[`, a labelled line `출처: [없는 문서]` still gives one unverified entry.
  - After an earlier unclosed `[출처: 미완성`, a final `출처: [출처: 없는 문서]` joins the block and gives one
    unverified entry. The same with A in the packet gives one verified entry.
  - `출처: [ 출처: 없는 문서]` gives one unverified entry.
  - `출처: [**출처:** A]` with A in the packet gives one verified entry, and no unverified one.
  - `출처: [출처: **A**]` with A in the packet keeps pass 1's unverified `**A**`, as I1 requires, and pass 3
    adds a verified A.
  - In one input, a labelled line in the middle stays in the body and gives one unverified entry for
    `[없는 문서 1]`. A line `출처: [없는 문서 2] 설명` stays in the body and adds nothing.
  - An answer that copies `참고: [외부 문서]` from the evidence gives one unverified entry.
  - `출처: [A] 설명` with A in the packet keeps its verified A from pass 2. `출처: [출처: 없는 문서] 설명` keeps
    its unverified entry from pass 1. Neither line is a labelled sources line, and neither joins the block.
- **I5** Sources block.
  - `출처: [A] [B]` as the last line is a block, with `sources_line=true`.
  - `[A] [B]` without the label is not a block.
  - A labelled line followed by a closing sentence is not a block.
  - A final `(출처: A) (출처: B)` line is not a block.
  - A final unlabelled `[**출처:** 없는 문서]` line is a block, as today, with `sources_line=false`, and adds
    no entry.
  - `본문 + 출처 == text` holds for every case.
- **I6** The five block shapes of the profile SPEC §3.4 are still found. A sources line without brackets
  still gives `sources_line=false`. `출처: [**출처:** A]` gives `sources_line=true`.
- **I7** Streaming. The stream path takes fixed evidence and a fixed answer under the cap, delivered in
  chunks that split a labelled tail line. Under the cap, the non-streaming path does not shorten, so the
  two can be compared. Its `done` event carries the same citations, unverified count and `format` values as
  the non-streaming path on the same text.
- **I8** Shortening, with a fixed model response:
  - an answer over the cap only because of its labelled tail line gives `not_needed`;
  - deleting the unit that holds inline `[출처: A]` while the labelled tail line cites `[A]` gives
    `shortened`;
  - deleting inline `[출처: A, 2절]` while the tail line cites only `[A]` gives `rejected_citation`;
  - deleting the prose after a labelled line in the middle returns a text whose final `format` counts that
    line as the block. The test pins the returned text, outcome, citations and `format`;
  - a deletion that would release `[A]` after an unclosed `[`, as in §3.5, gives `rejected_citation`, and
    the original text is returned;
  - `Intro.`, `[출처: X`, `]`, `[출처: B]` with B in the packet, deleting the `]` unit: `rejected_citation`,
    original returned;
  - `Intro.`, `[출처: X`, `Remove this line`, `]`, deleting the middle unit: `rejected_citation`, original
    returned;
  - `출처: [A `[`] X. Y]` cut by the splitter: the final citation report equals the original's, or the
    result is `rejected_citation`.

## 5. Out of scope

- **Round-bracket citations** (`(출처: …)`). The rule for taking them up is fixed now. A later amendment is
  proposed if the next measurement that records answers shows either:
  - two or more answers whose only citations are round brackets naming packet titles; or
  - any round-bracket citation, unlabelled and unresolved, that is not text copied from the evidence.
  - In the present 1,560 non-streamed recordings the counts are one and zero.
- **Rewriting `출처` inside evidence bodies.** Not taken up.
- **Evidence numbers in running text** ("근거 6, 14") outside a bracket. They are not citations in any
  grammar.
- **Fact loss on multi-part questions** (2026-12-02, T3). It is a separate problem with its own next step.
- **Any prompt change.**
- **Past verdicts.** The audit records of 2026-12-01 and 2026-12-02 keep their verdicts. The re-judgement
  here is reported separately.
- **Notes on the two stamped SPECs.** The specs README allows three fixed note kinds, and "amended" is not
  one of them. As with `SPEC-nexus-bm25-length-normalization`, the forward record is this document: its
  §0, and its row in the specs README and `INDEX.md`, which are added at approval.

## 6. How we will know it works

No new generation is needed. Existing recordings are re-judged with the new code against their stored
evidence packets, at no cost.

**What is re-judged: 1,560 of the 1,600 unique recorded answers.**

- **Profiled, 980.**
  - 2026-12-01: `brief` 400.
  - 2026-12-02: `brief` 580, made of `packa` 400, `composite` 130 and `unanswerable` 50.
- **Unprofiled, 580.**
  - 2026-12-01: `none` 400.
  - 2026-12-02: `composite` 130 and `unanswerable` 50.
  - The 2026-12-02 `packa` `none` rows reuse the 2026-12-01 rows.
- **Excluded: the 40 streamed answers of 2026-12-01.** The stream recorder kept the `done` event but not
  the evidence the server retrieved, so they cannot be re-judged against a known packet. The stream path is
  covered by I7.

**Expected values.** They are fixed per row, before any code change, by an independent script. The script
uses only the existing finders, `_classify`, `split_sources` and `visible_chars`, plus its own copy of the
§3.2 predicate.

- **The file.** The script and its output (`citation-shape-expected.json`) are committed with the
  implementation, and both must still have the hashes they had when this SPEC was written:
  - output `sha256:37163937c5caa21a7cfa3953a670ef95adc8f0d71d5f6023191368ae05c1cf65`;
  - script `sha256:2bb8d314d1c4908b92a92cc5c174add9776db90e681f7814626636cb8978acba`.
- **Each row carries:**
  - its key (date, set, arm, run, question);
  - the full old citation list and old unverified count, from the validator at master `ce8566c`;
  - the old and new `sources_line`;
  - the expected pass-3 entries;
  - whether a new block starts, and where the body ends;
  - the old and new `visible_chars`.

**The re-judgement passes only if every row matches its expected values.** Any mismatch blocks, and the
rule is fixed before it runs again.

1. **Lists.** I1 and I2 hold on all 1,560 rows.
2. **Pass-3 entries.** The expected file lists zero across all 1,560 rows. Every bracket on a labelled line
   in the recordings resolves.
3. **New blocks.**
   - Exactly 125 profiled rows gain a block: 2026-12-01 7, `packa` 91, `composite` 24 and `unanswerable` 3.
   - The body end of each matches the file.
   - No unprofiled row and no other profiled row changes its body end.
4. **`visible_chars` and `sources_line`.** Each profiled row matches the file. Only the 125 rows of item 3
   change. `sources_line` is true on 807 profiled rows before and on 932 after.
5. **Citations otherwise.** Every row's citation list and unverified count equal the old values. Pass 3 adds
   nothing on this material, so the lists do not change at all.
