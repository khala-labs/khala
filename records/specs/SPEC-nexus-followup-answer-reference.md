---
id: SPEC-nexus-followup-answer-reference
type: spec
title: Follow-up answer reference — a signed token lets a follow-up reach the previous
  question and its evidence, never the previous answer text
status: approved
linked_adrs:
- ADR-0008
tags:
- nexus
- answer
- multi-turn
- amendment
date: '2026-12-03'
approved_by: LivingLikeKrillin
reviewed_at: '2026-12-02T12:44:17Z'
content_hash: sha256:7d2fbe1a400ef33a18d710de7111c322403708e7a4748fbe1ce776deaf3f77f8
---

# Follow-up answer reference — a signed token lets a follow-up reach the previous question and its evidence, never the previous answer text

## Backstop record

```yaml
backstop:
- row: adr-0008-retrieval-stack
  reread: performed 2026-12-02 — no new search channel, second index backend, tokenizer or
    embedding change, or connector. The query rewriter and hybrid_search are unchanged. Chunks
    named by an accepted token join the answer packet as fill in packet_for_answer, the seam that
    already adds corrections, pairs and cross-references, under the same policy helpers.
  clause: none
  ruling: does-not-fire
  declared_by: LivingLikeKrillin
  declared_at: '2026-12-02'
  reason: >-
    The owner's ruling of §0.1, in the record's form.
```

## 0. Gate and backstop

`SPEC-nexus-multi-turn-narration` §0 scoped its gate to its U1–U2. It left "using the previous answer"
to a separate SPEC that meets the resume conditions (a)–(d) of its §3.2. That SPEC is this one. Its gate
is the owner's to declare, as ADR-0008 §3 item 3 requires.

> **Declaration:** the follow-up answer reference gate is fired.
>
> - **Gate fired:** a follow-up that points at a part of a short answer recovers 0.61 of the facts the
>   answer left out, against 0.98 for the part asked alone (§1).
> - **Declared by, date:** LivingLikeKrillin · 2026-12-02
> - **Scope:** U1–U4 of this SPEC, the HTTP answer endpoints and the web client only.

### 0.1 ADR-0008 §5 backstop — the owner rules

**Material.** This SPEC adds no search channel, index backend, tokenizer or embedding change, or
connector. The query rewriter and `hybrid_search` are unchanged. It does add chunks to the answer packet
by chunk id (§3.4), through the same seam that already adds corrections, pairs and cross-references
(`search/reconcile.py` `packet_for_answer`), under the same policy helpers.

> **Ruling:** the backstop does **not** fire. Fetching cited chunks by id into the packet is not a new
> search channel.
>
> - **Ruled by, date:** LivingLikeKrillin · 2026-12-02 (ADR-0008 §5 owner)

## 1. What called for this

The [2026-12-03 follow-up baseline](../audit/2026-12-03-followup-baseline.md) measured today's path. In
today's path the history feeds only the query rewriter, and the answerer never sees the previous turn.

| Arm | Recovery of facts the first answer left out |
|---|---|
| Full history + "{n}번 부분을 더 자세히 알려 주세요." | 0.612 |
| The same with the answer cut to 2 KiB | 0.610 |
| The part's original question alone (upper bound) | 0.982 |

The gap is 37 points; the floor was 9.8 points. The baseline plan and audit are in PR #82. Under the
[pre-registered plan](../plans/2026-12-03-followup-baseline.md) §3 this calls for this SPEC.

Two causes were read after the verdict. They are inputs here, not proven effects.

1. **The answerer cannot tell what "n번 부분" means.** 37 of 170 full-history answers cite nothing. The
   three read all say they cannot tell which part is meant and ask the user to name it. Their recovery is
   0.08. They are not counted as abstentions.
2. **Cited answers also recover less**: 0.76 against 0.99 for the standalone question.

`SPEC-nexus-answer-format-multi-part` §2 accepted the detail loss of short answers on the premise that a
follow-up recovers it. The baseline says that premise does not hold today.

## 2. Goal and non-goals

**Goal.** A follow-up that points at a part of the previous answer closes the gap to asking that part on
its own. The bar is §6: at least 10 points and more than the noise. The remaining gap to the standalone
arm is reported, not hidden.

**Non-goals.**

- **The previous answer text never reaches the answer prompt or the packet.** This is the design, not a
  limit (§3.1).
- No server-side conversation store. The token is the only state, and the client holds it.
- No change to the query rewriter, its length rule or `hybrid_search`. The packet does gain chunks by id
  (§3.4); whether that is a new search channel is the owner's ruling in §0. The rewriter's length rule
  dropped 81 of 341 rewrites in the baseline. That is a separate retrieval question.
- No Slack or A2A support in this SPEC (§3.6).
- No summarising or restating of the previous answer ("그거 세 줄로"). That needs the answer text, which
  this design does not carry.

## 3. Design

### 3.1 Why no answer text crosses turns

`SPEC-nexus-multi-turn-narration` §3.2 named three dangers of using the previous answer.

- A forged assistant turn is repeated with badges.
- Clearance is not applied.
- Citation checks against the previous answer promote unverified citations, pass titles only mentioned in
  the body, and skip whether the document is still active and readable.

All three come from treating **generated text** as material. This design carries two things only.

- **The previous question.** It is text the user typed. Forging it gains nothing: the user could type the
  same text now.
- **Ids of chunks the previous answer cited.** They are fetched again under the current request's policy
  filter. A forged id gains nothing either: the fetch returns only chunks the requester could already
  retrieve.

The answer prompt therefore never holds text the model produced earlier. Citations are checked against
the current packet only, as today.

### 3.2 The token

A completed answer gets an optional `answer_token`. It is signed, not encrypted, so the client can read its
content.

| Field | Value |
|---|---|
| `v` | Format version, `1` |
| `kid` | Key id, so a key can be rotated |
| `use` | `followup` |
| `iat`, `exp` | Issue and expiry times. `exp` = `iat` + 24 hours |
| `principal` | The issuing principal's name |
| `tenants` | The resolved read scope of the issuing request |
| `clearance` | The issuing principal's clearance |
| `question` | The issuing request's `query`, byte for byte |
| `refs` | Chunk ids, at most 10 (§3.3) |

- **Payload bytes.** UTF-8 JSON with sorted keys, separators `,` and `:`, and `ensure_ascii` off. Times
  are integer seconds.
- **Signature.** HMAC-SHA256 over the payload bytes, with the key `NEXUS_ANSWER_TOKEN_KEY` named by
  `NEXUS_ANSWER_TOKEN_KID`.
- **Checking.** The MAC is checked over the received payload bytes, not over a re-encoding, with a
  constant-time compare (`hmac.compare_digest`). Only then is the payload parsed. A token whose `kid` is
  not the current one is rejected as `bad_signature`. Rotating the key therefore ends old tokens, which
  live at most 24 hours.
- **Wire form.** `base64url(payload) + "." + base64url(mac)`.
- **No key, no token.** If the key is unset, no token is issued and none is accepted. The feature is off,
  and every response is as today.
- **No token is issued** for abstentions, `llm_failed` answers, `evidence_only` responses, or streams that
  did not reach `done`.
- **Size.** `query` is already under the server's limit, and `refs` is capped, so the token is bounded.
- **Chained follow-ups.** An answer made with an accepted token gets a token that keeps the incoming
  token's `question`, `refs` and `exp`. Only `iat` changes. So "3번은?" after "2번 부분을 더 자세히" still
  points at the first question, and the chain ends 24 hours after the first answer.
- **A bearer value.** The token is as sensitive as the previous question. It is not written to logs or to
  `search_log`.

### 3.3 Which chunks go in `refs`

The chunks of the issuing packet whose document title the answer cited with a **verified** citation, in
the order the answer first cites them, capped at 10.

- Unverified citations contribute nothing.
- A verified citation may match several packet chunks with the same title, from one document or from
  several. They go in in packet order, at most 3 per cited title. Then the next cited title is taken, so
  one long document cannot take every slot from the later parts.
- Titles mentioned in the answer body without a citation contribute nothing.

### 3.4 Using a token

A request may send `previous_answer_token`. The server checks it in this order. Any failure ignores the
token: the request runs as today, and the response records why in `followup.token_status`.

1. **Signature.** It verifies, otherwise `bad_signature`.
2. **Version and use.** `v` = 1 and `use` = `followup`, otherwise `bad_format`.
3. **Expiry.** Now < `exp`, otherwise `expired`.
4. **Binding.** The current principal's name equals the token's, its read scope equals the token's as a
   set, and its clearance string equals the token's. Otherwise `other_principal`.
5. **Reference.** The current `query` points at a part: it matches `[0-9]+ *번` or
   `(첫|두|세|네|다섯) *번째`. Otherwise `not_referenced`.

Step 5 is deterministic, so the system decides, not the model. A web client sends its last token with
every question (§3.6). Without step 5 an unrelated new question would carry the old refs and question.

When the token is accepted:

- **Packet.** The `refs` chunks are fetched with the same policy helpers the existing fills use, not a
  new copy of them:
  - `search/scope_sql.py` `tenant_predicate` for the read scope;
  - the clearance check of `auth/clearance.py`;
  - not quarantined, document and chunk `status = 'active'`;
  - the request's document-type exclusion (`doc_type_exclusion_predicate`).

  Missing chunks are dropped and counted in `followup.refs_dropped`. The rest join the packet in
  `packet_for_answer` as fill, after the existing fills, without duplicates. They are capped at 10
  separately from the search budget, so the packet grows by at most 10 chunks. The existing per-snippet
  limits apply to them.
- **Prompt.** The answer prompt gets one more block: the previous question, labelled as the question the
  user asked in the previous turn. The prompt says three things about it:
  - "n번" and similar references point at the parts of that question in the order asked, which is the
    order `SPEC-nexus-answer-format-multi-part` makes the answer follow;
  - if that question has no separate parts, it is context for the current question as a whole;
  - it is not evidence;
  - the evidence rules are unchanged.
- **Retrieval** is unchanged. The rewriter still gets the history the client sent, as today.

### 3.5 Response

- `/search/answer` `data` and the `done` event of `/search/answer/stream` gain `answer_token` (string or
  null).
- Both gain `followup`, which is null when no token was sent. Otherwise it is
  `{token_status, refs_sent, refs_used, refs_dropped}`, where `token_status` is `accepted` or one of the
  §3.4 reasons.
- `search_log` records `followup.token_status` and the three counts. It does not record the token.

### 3.6 Clients

- **Web.** It keeps the token of the last completed answer and sends it with the next question. An
  aborted or failed answer clears it, so a later question never points at an older answer.
- **Slack and A2A** get no support here. Slack calls with a channel service token. A thread may hold
  answers to several people, and Slack cannot yet bind a token to the person who asked. The A2A server
  parses history and drops it. Each needs its own design, which is out of scope.

## 4. Amendments to stamped SPECs

`SPEC-nexus-multi-turn-narration` and `SPEC-nexus-multi-turn-retrieval` are stamped. This SPEC amends them
as follows and changes nothing else.

- **Narration I2 and retrieval I3** ("history does not enter the answer prompt") gain one exception: the
  previous question carried by an accepted token. Their test still holds for the `history` argument. A
  new test checks that the only extra text is the token's `question`.
- **Narration §3.2.** Conditions (a)–(c) are met as follows:
  - (a) Server-side identity: the HMAC.
  - (b) Binding: §3.4 step 4.
  - (c) The citation contract is unchanged, because no answer text is used.
- **Condition (d), ruled by the owner.** (d) asked for a trial-count rule to show laundering is zero
  statistically. It was written for generated text crossing turns. None crosses here.

  > **Ruling:** (d) is met by the deterministic invariant I3 below instead of sampled trials.
  >
  > - **Ruled by, date:** LivingLikeKrillin · 2026-12-02

## 5. Invariants

- **I1 — No token, no change.** Without a token, or with the key unset, the packet, prompt and response
  fields other than `answer_token` and `followup` are byte-identical to today. Test: the existing answer
  tests pass unchanged, and a test compares prompts with and without the feature off.
- **I2 — A rejected token is today's path.** Each §3.4 failure produces the same packet and prompt as no
  token, plus the reason. Tests: tampered payload, tampered MAC, expired, other principal, other scope,
  other clearance, wrong version.
- **I3 — No generated text crosses turns.** The answer prompt holds no text from `history` assistant turns
  and no text from any previous answer. Test: build the prompt from a request whose history and token
  carry marker strings in the assistant turn. The assistant marker never appears; the question marker
  appears only in the previous-question block.
- **I4 — Refs obey current policy.** A ref chunk that is now quarantined, inactive, above the clearance,
  outside the scope, or of an excluded document type is dropped and counted. Tests: one per case. The ref
  fetch imports the policy helpers listed in §3.4; a test fails if it builds its own predicate for scope
  or clearance.
- **I5 — Citations check the final packet.** The validator receives the packet the model saw, ref chunks
  included, and nothing else.
- **I6 — Issue rules.** No token for abstentions, `llm_failed`, `evidence_only`, or an unfinished stream.
  `refs` holds only chunks of verified citations, capped at 10.
- **I7 — The token holds no answer.** It carries no answer text and no chunk text, only the fields of
  §3.2. It is never logged.
- **I8 — No reference, no effect.** A valid token with a query that fails §3.4 step 5 gives the same packet
  and prompt as no token. Test: a valid token with an unrelated question.
- **I9 — Chains keep the first question.** A token issued from an answer made with an accepted token
  carries the incoming `question`, `refs` and `exp`. Test: two follow-ups in a row.

## 6. Pre-registered measurement

This is fixed before any run. Its numbers are not changed after results are seen.

- **Material.** The 34 items of the baseline, `items.json` sha256
  `af3890ddb4ed1b4818d4454d5eece442c45505ca927890347665055aae5fae5b`.
- **Tokens for frozen first answers.** The measurement script makes them with the server's own issue
  function, from each first answer and its frozen packet.
- **Arms**, 5 runs each, through `POST /search/answer` on the implementation branch, tenant `ko_eval_packa`,
  `answer_profile=brief`, keyless backend, rewrite timeout 120 seconds as in the baseline:
  - `full`: as in the baseline;
  - `token`: as `full`, plus the token;
  - `standalone`: as in the baseline (control);
  - `unrelated` (control): each item's standalone question, sent with the token of an item from a
    different composite question. Step 5 should reject the token, so the arm should match `standalone`.
- **Refs check before any run.** Every ref chunk of the 34 tokens must exist and pass the policy filter on
  `ko_eval_packa`. If any is missing, nothing is run and the material is rebuilt first. A run with
  `refs_dropped` above zero is reported as such.
- **Floor** = max(range of the `full` arm's five run means, range of the `token` arm's, 1/34).

**Adoption rule**

| Outcome | Reading | Action |
|---|---|---|
| `token` − `full` > max(floor, 0.10), and `standalone` and `unrelated` within floor of 0.982 | The token narrows the gap | Keep it on; report `standalone` − `token` as the remaining gap |
| `token` − `full` ≤ floor | No effect | Remove the feature |
| Otherwise | Inconclusive | Report, keep it off by default |

**Reported, not decided on:**

- zero-citation answers per arm;
- refs dropped;
- abstentions;
- answers over the cap;
- unverified citations.

## 7. Units

| Unit | Content | Risk |
|---|---|---|
| U1 | Token issue and check (`nexus/llm/followup_token.py`), response fields, `search_log` columns, tests for I2, I6, I7 | Low: no change without the key |
| U2 | Ref chunks into `packet_for_answer`, previous-question block in the prompt, tests for I1, I3, I4, I5 | Medium: changes the prompt when a token is accepted |
| U3 | Web client keeps and sends the token | Low |
| U4 | §6 measurement and report | None: measurement only |

## 8. Limits

- **Missing facts may not be in `refs`.** The first answer left them out, so the chunks it cited may not
  hold them. Retrieval still runs on the rewritten query, and that is the other source. §6 measures the
  sum.
- **References other than part order** ("방금 말한 두 번째 요점") are not resolved. The design carries the
  question's parts, not the answer's.
- **The keyless backend** writes both turns. Another backend may behave differently.
- **Signed, not encrypted.** The client can read the previous question and the chunk ids. It sent the
  question itself. The chunk ids are new to it: today's response carries citation titles, not ids. An id
  reveals no content, and fetching by id is bound by the current policy (§3.4).
- **Binding is to a principal, not a person.** If several people share one principal, one person holding
  another's token could replay it and put that person's previous question in a prompt. The refs give
  nothing beyond what the shared principal can already read. A token is a bearer value, like the auth
  token, and is not logged (§3.2).
- **No revocation before `exp`.** A token stays valid for 24 hours. Policy is applied at use, so a revoked
  permission still takes effect on the chunks.
