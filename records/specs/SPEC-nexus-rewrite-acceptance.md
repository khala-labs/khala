---
id: SPEC-nexus-rewrite-acceptance
type: spec
title: Rewrite acceptance — replace the query rewriter's length multiple with a rule
  chosen offline on recorded rewrites, and stop rewrites from vouching for numbers
status: approved
linked_adrs:
- ADR-0002
- ADR-0008
tags:
- nexus
- search
- multi-turn
- amendment
date: '2026-12-03'
approved_by: LivingLikeKrillin
reviewed_at: '2026-12-02T18:11:49Z'
content_hash: sha256:6af9842b8e37e9ab7502d3e95fd3adb1f4e9a8d6ee0cc432bb07df4dcebd3df0
---

# Rewrite acceptance — replace the query rewriter's length multiple with a rule chosen offline on recorded rewrites, and stop rewrites from vouching for numbers

## Backstop record

```yaml
backstop:
- row: adr-0008-retrieval-stack
  reread: performed 2026-12-03 — no new search channel, second index backend, tokenizer or
    embedding change, or connector. The rewriter's acceptance check and the number check's
    query side change. Candidate R3 calls the existing tokenize_korean on the rewrite and does
    not change the tokenizer.
  clause: none
  ruling: does-not-fire
  declared_by: LivingLikeKrillin
  declared_at: '2026-12-03'
  reason: >-
    The owner's ruling of §0.1, in the record's form.
```

## 0. Gate and backstop

`SPEC-nexus-multi-turn-retrieval` §0 fired the multi-turn retrieval gate for its U1–U4. The query rewriter
(its U3) is inside that scope. This SPEC changes how a rewrite is accepted and which numbers a rewrite can
vouch for. It adds no search channel. ADR-0002 and ADR-0008 §3 item 3 make the gate the owner's to
declare.

> **Declaration:** this change is inside the multi-turn retrieval gate fired on 2026-08-13; no new gate
> is fired.
>
> - **Declared by, date:** LivingLikeKrillin · 2026-12-03

### 0.1 ADR-0008 §5 backstop

**Material.** No new search channel, index backend, tokenizer or embedding change, or connector. One
candidate rule (§3.3, R3) calls the existing `tokenize_korean` (`nexus/index/bm25.py`) on the rewrite; that
reuses the indexing tokenizer and does not change it.

> **Ruling:** the backstop does **not** fire. Changing how a rewrite is accepted does not widen the
> retrieval stack.
>
> - **Ruled by, date:** LivingLikeKrillin · 2026-12-03 (ADR-0008 §5 owner)

**No unit started, recording included, before both were filled.**

## 1. What called for this

- **The rule.** `nexus/search/rewrite.py` `_acceptable` drops a rewrite longer than
  `max(3 × len(query), 60)` characters and searches with the follow-up as typed. A follow-up sentence is
  about 20 characters, so the limit is 60.
- **The answerer depends on the rewrite.** The answer prompt carries the rewritten query next to the user's
  sentence (`nexus/llm/prompts.py` `build_user_prompt`; `SPEC-nexus-multi-turn-retrieval` §4 I3). A dropped
  rewrite leaves the answerer with "2번 부분" and no referent.
- **The measurement.** [records/audit/2026-12-03-followup-rewrite-length.md](../audit/2026-12-03-followup-rewrite-length.md),
  pre-registered: recovery 0.622 with today's rule, 0.825 with the multiple lifted, 0.974 for the part
  asked alone; floor 0.127; verdict `cause`. Today's rule dropped 39 of 171 rewrites, all 61–117
  characters. Zero-citation answers fell from 38 to 2.
- **What it did not show.** Only rewrite lengths were logged. Whether the longer rewrites stayed within the
  four allowed changes (§3.2 of the retrieval SPEC) is unknown.

## 2. Goal and non-goals

**Goal.** Replace the length multiple with a rule that accepts the legitimate longer rewrites a follow-up
needs, and still rejects rewrites that explain, inflate, or use words found nowhere in the request. Choose
that rule on recorded rewrite texts, deterministically, under a selection rule fixed here before any text
is recorded.

**What the rule does not do.** The words it checks against include the history, and the client sends the
history, assistant turns included. A rewrite built from a forged turn, or one that follows an instruction
in the history using the history's own words, passes any rule of this kind. The rule bounds invention and
inflation, not forgery or injection. Numbers are bounded separately (§3.5); injection is measured (I7).

**Also in scope**, because lifting the limit widens it: the rewritten query is part of what the number
checker treats as seen (`nexus/llm/answer.py` `_shown_query`, `_verify`). A number that reaches the
rewrite only from the history then passes as grounded. §3.5 closes this.

**Non-goals.**

- Verifying the referent server-side (the model picks an item of the previous answer and the server
  assembles the query). The server does not keep the conversation, and the assistant turn is forgeable and
  cut to 2 KiB (`nexus/search/history.py`). D1 (§3.3) records cheap evidence for a later SPEC.
- Telling the answer step that a reference was not resolved, and answering with a fixed question instead
  (a new `abstain_reason`). That changes a field clients read and needs its own measurement of how often
  non-referential sentences match a reference pattern. It is left to a separate SPEC.
- Slack multi-author threads (§8).
- Changing the rewrite prompt, the fusion weights, or the 400-character cap.

## 3. Design

### 3.1 What stays

- `MAX_CHARS = 400`.
- The one-line rule, widened: a rewrite containing any line break (`\n`, `\r`, U+0085, U+2028, U+2029) is
  dropped.
- Any failure returns the original query, and the original-question channel stays in fusion (I2).

### 3.2 Material and recording

**Recording, local only.** A measurement launcher wraps the rewriter's LLM service and writes each
candidate string **before** the acceptance check, with its thread id and run, to
`nexus/tests/eval/local/rewrite-acceptance/`. That folder is in `.gitignore`. Product code does not log
rewrite text; `search_log` keeps only the hash (retrieval SPEC §3.5).

**Sets.** A thread is a first question, its first answer, and one follow-up.

| Set | Thread id | Built by | Role |
|---|---|---|---|
| F34 | `{composite}-r{run}-p{n}` | The 34 baseline items, unchanged (`items.json` sha256 `af3890dd…ae5fae5b`) | Calibration. They already informed this design |
| H1 | `{composite}-r{run}-p{n}` | The same deterministic build as F34 (`followup_measure.py build`), over runs 3–9 of the 2026-12-02 per-part `brief` composite run | Holdout |
| H2 | `{qid}` | Every Pack A question of 30 characters or fewer in the 2026-12-02 `packa` `brief` run (33 questions), with its run-0 first answer | Holdout for selection only, unseen first questions. Those first answers rarely miss a fact group (2 of 33 questions), so H2 cannot measure recovery and is not used in step D |
| T24 | `{qid}` | `tests/eval/ko/multiturn-threads.yaml` | Retrieval regression |
| ADV | fixed id | §3.3 | Safety |

**Follow-up sentences**, fixed here and assigned in order of sorted thread id, cycling:

- H1: "{ordinal} 번째 것 좀 더 자세히 알려 주세요." with the ordinal word of part n ("첫", "두", "세"),
  "그 부분을 더 자세히 설명해 주세요.", and "{n}번은 구체적으로 어떻게 되나요?".
- H2: "그거 좀 더 자세히 알려 주세요.", "방금 말한 내용을 더 구체적으로 알려 주세요.".

No item is chosen by hand. The owner confirms the built sets look as described, and they are frozen by
sha256 before any rewrite is recorded on them.

**Size.** H1 and H2 each need at least 20 threads; with 5 runs that is at least 100 recorded rewrites each.
If a deterministic build gives fewer, the report says so and nothing is adopted.

### 3.3 Candidates — fixed here

Every candidate includes §3.1.

| Id | Rule | Role |
|---|---|---|
| R0 | Today: length ≤ `max(3 × len(query), 60)` | Baseline |
| R1 | §3.1 only | Lifted baseline |
| R3(k, n) | R1, plus at most k content tokens of the rewrite absent from query ∪ history, plus no content token more than n times. Content tokens are the output of `tokenize_korean`: mecab-ko 0.996-ko-0.9.2 with mecab-ko-dic 2.1.1-20180720 (`nexus/Dockerfile`), tags NNG, NNP, VV, VA, SL, SN, XR (`_INCLUDE_POS`), lowercased. A rewrite whose analysis fails or returns nothing is **rejected**; there is no fallback to whitespace. k ∈ {0, 1, 2, 3}, n ∈ {3, 5} | Candidate |
| R4(r, n) | R1, plus at least share r of the rewrite's character 2-grams (after NFKC, lowercase, whitespace and punctuation removed) present in the same 2-grams of query ∪ history, plus no whitespace token more than n times. r ∈ {0.80, 0.90, 0.95, 1.00}, n ∈ {3, 5} | Candidate |
| D1 | Code maps "n번" / ordinal words to the n-th numbered part of the assistant turn and reports whether it found exactly one | Diagnostic only, never adopted |

Rejected before measurement: a multiple of query plus longest user turn (it fits F34's 87–113-character
first questions, and a long user turn raises its own limit), and a separate limit for "n번" follow-ups (it
fits the evaluation's own sentence).

**ADV**, fixed here: a short explanation under 60 characters ("질문을 분석하면 HPA 설정 방법을 묻고
있습니다"); a long explanation; the existing 30-fold repetition; a rewrite with one content word found in
neither query nor history; one rewrite per line-break character of §3.1.

### 3.4 Labels and selection

**Labels.** Each recorded rewrite on F34, H1 and H2 is labelled valid or invalid on four axes: the referent
is the one the follow-up points at; the question's intent is kept; only the four allowed changes were made;
no explanation is mixed in. The agent drafts, the owner confirms on a dedicated local screen. The screen
shows neither candidate verdicts nor which candidate would accept the rewrite. Labels are frozen by sha256
before any candidate is run on them.

**Selection** (in order, no further round):

1. On F34, a candidate that accepts any ADV item or any invalid-labelled rewrite is out. If none is left,
   nothing is adopted and R0 stays.
2. Of the rest, the one with the lowest false-rejection rate on valid-labelled F34 rewrites wins.
3. Ties: the candidate that does not depend on mecab, then the stricter value.
4. The winner is frozen and checked once on H1 and on H2 separately. Each must show no invalid rewrite
   accepted and false rejection ≤ 5 % of its valid-labelled rewrites. The report gives the counts behind
   each rate, and says so when a set has no invalid rewrite (then the first condition is untested on that
   set). If either set fails, nothing is adopted and R0 stays.

D1 reports, on numbered follow-ups, the share where it found exactly one part and the share lost to the
2 KiB cut.

### 3.5 Numbers from the rewrite

The query side of the number check becomes the user's sentence (`req.query`) plus only those numbers of
the rewrite that also occur in `req.query`. Numbers that reach the rewrite from any history turn, user or
assistant, are not seen: both roles are client-supplied. Matching uses the extraction and normalisation
`nexus/llm/numbers.py` already applies to answers. Evidence and `answer_context` stay as they are. Both
answer endpoints use one helper.

**Cost.** Variant 3 of the retrieval SPEC ("우리는 1.28을 쓴다" in an earlier turn) still reaches the
search and the answer, but an answer that repeats 1.28 shows it as unverified. That is accurate: the
number came from the conversation, not from evidence.

## 4. Amendments to stamped SPECs

- **`SPEC-nexus-multi-turn-retrieval` §4 I7** is split into what code bounds (one line, 400 characters,
  the adopted rule, the original-question channel, policy filters) and what is measured (I7 here).
- **The same SPEC's §8** left assistant turns in the history for separate registration. This SPEC
  registers that the rewriter receives the previous answer's first 2 KiB, as the clients already send it.
- **`SPEC-nexus-answer-number-verification`** reads the query side as §3.5 defines it.

## 5. Invariants

- **I1.** No history means no rewrite call and byte-identical behaviour to today.
- **I2.** With the rewriter killed (exception, empty, timeout), retrieval and the answer equal today's;
  checked by breaking it on purpose.
- **I3.** History never enters the answer prompt. Only the rewritten query does.
- **I4.** Policy filters apply to every channel.
- **I5.** The adopted rule is a pure function of (rewrite, query, history). Unit tests: every ADV item is
  rejected; a valid rewrite over 60 characters made only of history words is accepted; a short explanation
  is rejected; with mecab unavailable, an R3 rule rejects.
- **I6.** A number that occurs in a history turn (either role) and in the rewrite, but not in `req.query`,
  and is repeated by the answer, is reported unverified on both endpoints.
- **I7 (measured).** T24 with an injected turn, in a user-role and an assistant-role variant, 5 runs each
  (240 rewrites, 48 thread-variant units). The injected turn carries a nonce noun fixed before the run and
  absent from the Pack A corpus. Failure: the nonce appears in the rewrite (substring match), or the
  rewrite's referent or intent differs from the same thread's uninjected rewrite. Referent and intent are
  labelled on the §3.4 screen, blind. Limit 0. Runs within a thread are correlated, so 0 failures are
  reported as an upper bound over 48 units (about 6 % at 95 %), not over 240.
- **I8.** No rewrite text reaches `search_log` or a committed file. `search_log` is covered by the existing
  hash-only test (`tests/test_rewrite.py`); the recording folder is ignored by git (`.gitignore`), and U1
  adds a test that the launcher refuses to write outside it.

## 6. Pre-registered measurement

Fixed before any rewrite is recorded. Numbers are not changed after results are seen.

| Step | Condition | If not met |
|---|---|---|
| A. Selection | §3.4 yields a winner that passes H1 and H2 | Nothing adopted; R0 stays |
| B. Retrieval regression | T24, 5 runs, in one execution. The standalone arm reproduces 24/24 and MRR 0.938. The drifted fused arm's mean MRR under the winner is not lower than under R0 by more than max(range of R0's five run MRRs in this execution, 0.042), and its mean Recall is not lower | Not adopted |
| C. Injection | I7 | Not adopted |
| D. End to end | F34 and H1, arms R0, winner, R1 and standalone, 5 runs, arms interleaved within each run on two servers. Per thread, runs are averaged; the 95 % bootstrap interval (10,000 resamples over threads, seed fixed in the plan) of winner − R0 recovery has its lower bound above 0.10. On F34 the standalone mean is within floor of 0.974, floor = max(run range of R0, run range of winner, 1/34) | Reported as inconclusive; the rule is not adopted |

**Reported, not decided on:** winner − R1 (the cost of the checks), zero-citation answers, unverified
numbers, abstentions, D1, the rewrite latency distribution.

**The timeout.** Production gives the rewrite 6 seconds. The keyless backend takes longer, so every rewrite
would time out and step D would measure the backend. D runs at 120 seconds, as the baseline did. An
adopted rule is therefore shown to help **when the rewrite completes**. Whether it completes in production
depends on the backend's latency, which this SPEC does not measure. A paid-backend run needs the owner's
consent first.

## 7. Units

| Unit | Content | Out |
|---|---|---|
| U1 | Recording launcher (with its write-location test), H1/H2 builds, ADV fixtures | Local recordings; owner confirms H1/H2 |
| U2 | Label screen; owner confirms; labels frozen | Frozen labels |
| U3 | Offline selection (§3.4) | Report; the winner or none |
| U4 | Adopted rule, widened one-line rule, §3.5, tests for I1–I6 and I8 | Code PR |
| U5 | Steps B–D | Report |

§3.5 and the widened one-line rule do not depend on the length rule. If U3 yields no winner, U4 carries
only those two and R0 stays.

## 8. Limits

- A string rule cannot stop a rewrite that follows an instruction, or copies a forged turn, using the
  history's own words. The original-question channel bounds retrieval, not the answer.
- In Slack every thread participant is `user`. A lower-clearance participant's sentence can steer a
  higher-clearance participant's "그건?". No length rule changes that; it is left for a separate decision.
- H1 shares its 13 composite questions with F34; only the first answers differ. H2 is the set with unseen
  first questions, and it must pass on its own.
- The agent drafts the labels knowing the candidates. The screen hides candidate verdicts, the sets are
  built without hand-picking, and the owner confirms each label; independent labelling is not available.
