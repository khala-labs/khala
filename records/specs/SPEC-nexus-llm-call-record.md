---
id: SPEC-nexus-llm-call-record
type: spec
title: LLM call record — store which backend and model answered, and add an authenticated
  version endpoint that lists unpriced models
status: approved
linked_adrs: []
tags:
- nexus
- llm
- llmops
date: '2026-12-08'
approved_by: LivingLikeKrillin
reviewed_at: '2026-12-08T13:36:04Z'
content_hash: sha256:78d54710d95fc03326e37493c0ec7af5697f0dfa26981b48259e04047c4c78ef
---

# LLM call record — store which backend and model answered, and add an authenticated version endpoint that lists unpriced models

No ADR is linked, so no backstop record is needed. This change records facts about calls that already
happen. It adds no search channel, index backend, model call or dependency, and it changes no answer.

## 1. What called for this

`nexus/ROADMAP.md` lists this as next experiment 2. The improvement loop (experiment 1) is meant to show
an answer before and after a change, split by version. Today a `search_log` row says which prompt, corpus
and search stack produced an answer (`prompt_version`, `corpus_version`, `search_fingerprint`), but not
which backend or model wrote it. Two rows with the same versions can come from different models, and
nothing in the record tells them apart.

## 2. What exists

- **Backends on the answer path.** `LLMService` (`nexus/providers/llm.py`) has two answer backends:
  `anthropic` (paid key) and `claude-code` (the keyless bridge, `nexus/tools/claude_llm_bridge.py`). The
  backend is chosen per principal (`SPEC-nexus-per-principal-answer-backend`). The third backend in that
  file is for machine reading (vision) only and is out of scope here.
- **The configured model.** `LLMService.model` is `NEXUS_LLM_MODEL` or `DEFAULT_MODEL =
  "claude-sonnet-4-6"`. Each backend passes it on: the Anthropic SDK as `model`, the bridge as
  `claude -p --model`.
- **Usage.** `Usage(input_tokens, output_tokens, cost_usd, model)` (`SPEC-nexus-llm-usage-capture`).
  `model` is the **configured** name, used as the pricing key. `search_log` stores `prompt_tokens`,
  `completion_tokens` and `cost_usd` (`SPEC-nexus-llm-usage-persistence`), and keeps no model name. The
  bridge backend always returns `Usage(None, None, None, model)`: its response body is `{"text": …}`
  only. Both SPECs left real bridge usage as "Unit C", not done.
- **Pricing.** `config.yaml` `llm.pricing` has one entry, `claude-sonnet-4-6`. `compute_cost` returns
  `None` for a model not in the table, so an unpriced paid model writes `cost_usd NULL` with no warning.
- **Status.** `GET /status` (no authentication) reports the database, embedding backend, coverage and
  counts. It reports nothing about the LLM. There is no `/version` endpoint.
- **What the bridge already receives.** The bridge runs `claude -p --output-format json` and reads only
  `result` and the error fields. One keyless call on 2026-12-08 with the bridge's own flags and
  `--model haiku` returned, besides `result`:
  - `modelUsage`: one key, `claude-haiku-5-5`, the model that served the call. The requested name was the
    alias `haiku`. Its value is an object with integer `inputTokens` 2 and `outputTokens` 4, `costUSD`,
    `costBasis: "list"` and other fields.
  - `usage`: `input_tokens` 2, `output_tokens` 4, `cache_creation_input_tokens` 8,342,
    `cache_read_input_tokens` 29,583.
  - `total_cost_usd` 0.00197, with `modelUsage[…].costBasis: "list"`.

  Two more calls the same day, with a Korean system prompt and a one-sentence summary task, also gave one
  `modelUsage` key each: `--model claude-sonnet-4-6` → `claude-sonnet-4-6`; no `--model` →
  `claude-opus-5-5`. Three calls is a small sample, so §3.1 and §3.3 also define what happens with several keys.

  So the bridge **can** say which model served a call. Its token counts are not comparable with the
  Anthropic backend's: almost all of the 37,927 input tokens are the CLI's own prompt, cached, not Nexus's
  prompt. Its cost is a list-price estimate for a call that is not billed to a key.

## 2.1 Goal

Every answer row in `search_log` says which backend answered, which model was asked for, and which model
the backend says served it. The bridge passes on the model names it saw and nothing it cannot back. A running
instance can tell an authenticated caller which code and versions it is on, and names any configured paid
model that has no price.

## 2.2 Non-goals

- **Bridge token counts and cost in `search_log`.** Not recorded (§2: not comparable, not billed). Writing
  them into `prompt_tokens`/`cost_usd` would bias `llm/budget.py`'s `measured_averages`, which averages
  those columns over every row. They stay `NULL` for bridge rows, as today.
- **The vision path** (`/vision`, its own backend, the bridge's stream-json path) and the format and shortening
  calls. Only the answer call and the query rewrite call are recorded.
- **Changing `/status`.** It stays unauthenticated and unchanged; the LLM facts go to `/version`.
- **A model allowlist or alerting** on a served model that differs from the configured one. This SPEC
  records the difference; acting on it is later work.
- **Backfill.** Existing rows keep `NULL` (unmeasured).
- **Changing `DEFAULT_MODEL` or the pricing table.** §5 U1's live run will show what the bridge serves
  for `claude-sonnet-4-6`; any change to the default follows from that in a separate change.

## 3. Design

### 3.1 Usage carries the served model

- `Usage` gains `served_model: str | None = None`, as the last field so existing positional calls keep
  working. `model` keeps its meaning (configured, pricing key).
- `_AnthropicBackend`: `served_model` is the response's `model` field: `Message.model`, and when
  streaming `stream.get_final_message().model` (the SDK fills it from `message_start`; the code already
  reads `final.usage` from that object). Missing or empty → `None`. The API may echo the requested name or
  give a dated snapshot name; either way it is what the backend says, which is all I1 asks. A difference
  from the configured model is visible by comparing `llm_model` and `llm_model_served` in the row; this
  SPEC adds no separate report of it.
- `_ClaudeCodeBackend`: reads the bridge response's `"models"` (§3.2). Exactly one name → that name is
  `served_model`. Several names → `served_model` `None` and `Usage.served_models_seen` = the count. No
  `"models"` or an empty list → `None`. (`served_models_seen: int | None = None` is a second new field on
  `Usage`, after `served_model`.)
- `served_model` is **never copied from `model`**. When a backend does not report it, it is `None`.

### 3.2 The bridge returns the model names it saw

`generate_outcome` adds `"models"` to the 200 body when `modelUsage` is a dict: the sorted list of its
keys that are strings, at most 8 (more are cut, sorted order). With no `modelUsage`, or a non-dict, the
body has no `"models"`. The bridge does not judge the names; Nexus does (§3.1, §3.3). The 200 body is
otherwise unchanged (`{"text": …}`); a client that reads only `text` is not affected. Error bodies are
unchanged. The bridge does not return `usage` or `total_cost_usd`.

### 3.3 What is stored

A new migration, numbered as the next free number in `nexus/migrations/` when U1 lands (`054` today),
adds five nullable `TEXT` columns to `search_log`:

| Column | Value | `NULL` when |
|---|---|---|
| `llm_provider` | provider of the request's `LLMService` (`anthropic` or `claude-code` today) | no LLM call was attempted |
| `llm_model` | that service's configured model (`LLMService.model`) | no LLM call was attempted, or the name failed the name rule (then `llm_provider` is set) |
| `llm_model_served` | `Usage.served_model` of the answer call | see `llm_served_missing` |
| `llm_served_missing` | why `llm_model_served` is `NULL` when an answer call was attempted: `call_failed` (no usage came back), `several_models` (the bridge saw more than one model name, `served_models_seen` > 1), `not_reported` (usage came back with no model name at all: an Anthropic response without `model`, a bridge result without `modelUsage`, or an older bridge), `rejected_name` (the one name failed the rule, checked in Nexus for both backends) | no answer call was attempted, or `llm_model_served` is set |
| `rewrite_model_served` | `Usage.served_model` of the query rewrite call (`Rewrite.usage`, which `search/rewrite.py` already carries) | no rewrite call, or not reported |

So a reader can always tell an unmeasured row (`llm_provider` `NULL`) from a measured row with a missing
served model (`llm_served_missing` set).

- **One service per request.** The query rewrite and the answer call use the same `LLMService`: the
  handler resolves one `llm_svc` per request and passes it to `rewrite_query(req.query, history, llm_svc)`
  and to the answer (`nexus/api.py`). `Rewrite.usage` (`nexus/search/rewrite.py`) already carries the
  rewrite call's `Usage`. A U1 test pins that both calls get the same service object. `llm_provider` and `llm_model`
  describe that service, so a row whose only LLM call was the rewrite (the no-evidence abstention after a
  rewrite) still says which backend made it.
- **Which call.** A request makes at most one rewrite call and one answer call. The served model is
  the one on the `Usage` that call returns. Retries inside a backend (the SDK's, the CLI's) are not visible
  to Nexus and are not recorded separately.
- **"An LLM call was attempted"** means the request reached the point of calling the service for the
  rewrite or the answer, whatever happened next (success, backend error, bridge queue wait, timeout).
  Search-only requests and single-turn no-evidence abstentions, which never call the LLM, leave both
  `NULL`. A request that fails before a service exists (the principal's backend does not resolve) writes
  no row today and is unchanged.
- Provider and model come from the service, not from `Usage`, because a failed call returns no `Usage`.
  The handler records `llm_svc.provider` and `llm_svc.model` for the signals before its first call to
  the service, on both the plain and the streaming surface. When the stream ends in a backend error, the
  row it writes carries them. A client disconnect writes a row only when the stream surface writes one
  today; this SPEC does not change when. If such a row is written after the first call, provider and
  model are set and the answer columns follow the same rules (no completed usage → `call_failed`); `extract_signals` (`search/signals.py`) takes them with the two served models. All three answer
  surfaces already reach the log through `extract_signals`; no surface gets its own branch.
- **A streamed answer that fails** after `message_start` is `llm_failed` and has no usage (usage is kept
  only on a complete stream, `SPEC-nexus-llm-usage-capture` I-004), so `llm_model_served` is `NULL` even
  if the model name had arrived.
- **Provider values.** `llm_provider` is always one of `ANSWER_BACKENDS` (`anthropic`, `claude-code`):
  `providers/backend_choice.py` refuses any other provider at startup, so an attempted call always has a
  provider and `llm_provider` `NULL` always means no LLM call was attempted.
- **Name rule.** Every model name written (`llm_model`, `llm_model_served`, `rewrite_model_served`) must
  match `^[A-Za-z0-9._:@/\[\]-]{1,100}$` (square brackets allowed, for suffixes such as `[1m]`); otherwise
  that column is `NULL`. This holds for served models from a backend and for the configured model from
  Nexus's own configuration.
- **Order on the local stack.** The migration is applied before the new writer runs. The dev app reloads
  on file change, so U1's run applies the migration first, then checks `/status`
  `pending_migrations` is empty. If the columns were missing, the insert would fail inside `_persist`,
  which already swallows and logs it (`search.signal.persist_failed`); answers are not affected, but the
  row is lost.
- `AnswerResult.usage` gains `provider` (from `llm_svc.provider`, the same value as `llm_provider`) and
  `served_model` when it is a dict. When `usage` is `None` (no completed answer call), it stays `None` on
  purpose: no object is created for it, so a client sees no backend for a failed answer. The backend of a
  failed call is in the `search_log` row, not the response. The two surfaces that already return `usage`, the `/search/answer` response
  and the final event of `/search/answer/stream`, carry the two keys inside it. A surface that returns no
  `usage` today (A2A, CLI, MCP) does not gain one: on 2026-12-08 only `nexus/api.py` serializes `usage`
  (the two places above). A U1 test pins that the A2A answer's keys are unchanged.
- `v_search_health` is not changed.

### 3.4 `GET /version`

**Authenticated**: the same `get_principal` dependency as `/search`, so in enforced mode it needs a valid
token. In permissive (dev) mode `get_principal` lets every caller through, as it does for `/search`, so
`/version` is open there too; it is exactly as protected as the answers. `/status` stays unauthenticated and does not change. `/version` shows the configured model and which
backends are in use, including whether a paid key is in use; that is deployment configuration, and the
repository is public, so it is not left open. It shows no tenant data and no principal names.

The body is built by a pure function of the loaded config and the environment, so tests call it
directly with any config. It returns these fields. Each is computed on its own; a field whose computation
raises is `null`, and its name is added to `errors` (a list, empty when nothing failed):

- `started_at_commit`: the environment variable `NEXUS_BUILD_COMMIT`, or `null` when unset. Nothing is
  guessed. The compose file passes it through from the host, and `task up` sets it from
  `git rev-parse --short=12 HEAD`. **It is the commit when the container started, not the code running
  now**: the dev app mounts `nexus/` and runs `uvicorn --reload`, so code can move without a restart, and
  the repository's `.git` is not mounted. The name says so.
- `prompt_version` and `rewrite_prompt_sha`: computed at request time from the loaded code
  (`nexus/llm/prompt_version.py`), so they follow a reload. These, not the start commit, are what split
  answers in `search_log`.
- `search_fingerprint`: `search/versions.py`, from the loaded config.
- `embedding_model` and `embedding_column`: as `/status` reports them.
- `llm`: `model` (the process-wide configured model; it does not vary by principal), `default_provider`
  (the process default) and `providers_in_use`: the sorted set of the process default and of every
  provider that principals in the auth config resolve to (`providers/backend_choice.py`). Principals are
  defined only in the loaded config (`AuthConfig.principals`); a principal with no provider of its own
  resolves to the process default, which is always in the set. The dev box's `NEXUS_DEV_LLM_PROVIDER`
  shows up through the principal it applies to: `nexus/auth/config.py` builds the `local-dev`
  principal entry and sets its `llm_provider` from that variable, so it is in `AuthConfig.principals`.
  Cloudflare Access identities have no entry and resolve to the process default.
- `llm_pricing`: `priced`, the model names in `llm.pricing` whose entry is well-formed; and `unpriced`,
  the configured model, listed once, if a paid provider (`anthropic`) is in `providers_in_use` and its
  entry is not well-formed. **Well-formed** is `compute_cost`'s rule, used as is: `compute_cost(1, 1,
  model, pricing)` is not `None` (the entry is a dict whose `input_per_mtok` and `output_per_mtok` convert
  to float; `compute_cost` never raises). A missing `llm.pricing` is an empty table (so a configured `anthropic` model
  is unpriced); one that is present but not a dict makes the field fail (→ `null`, named in `errors`);
  keys that are not strings are left out of `priced`. `claude-code` is not billed and never makes a model unpriced.

`corpus_version` is per tenant and needs a database query, so it stays in each answer and is not here.
`/version` reads no database.

## 4. Invariants

1. **I1 — nothing invented.** `llm_model_served` and `served_model` hold only what a backend response
   said. A missing value is `NULL`/`None`, never the configured name.
2. **I2 — answers unchanged.** With a fixed fake LLM (live answers are not deterministic), the answer
   response's text, citations and abstention are byte-identical before and after this change, every
   existing key keeps its value, and the only new keys in it are `usage.provider` and
   `usage.served_model`. Other responses: `/status` is unchanged; `/version` is new.
3. **I3 — bridge usage stays out of the billed columns.** A bridge call writes `NULL` to
   `prompt_tokens`, `completion_tokens` and `cost_usd`, as today.
4. **I4 — the bridge's text contract holds.** A 200 bridge body still has `text`; an error body is
   unchanged; `"models"` appears only under §3.2's rule.
5. **I5 — names only.** `llm_provider` holds only an `ANSWER_BACKENDS` value; the model columns hold
   only names that pass §3.3's name rule; `llm_served_missing` holds only its four values.
6. **I6 — diagnostics do not break.** `/version` returns 200 when `llm.pricing` is malformed (present and
   not a dict) or when any single field's computation raises; the failing fields are `null` and named in
   `errors`. A bad provider in the auth config already refuses startup (`backend_choice.py`), so
   `/version` never runs with one. `/status` is untouched.

## 5. Units

All tests are deterministic and call no LLM; backends and answers are fakes.

- **U1 — record.** §3.1–§3.3 and the migration. Tests:
  - Anthropic backend: a fake message whose `model` differs from the configured model → `served_model`
    is the message's value, not the configured one; without `model` → `None`. The same
    two cases for the streaming path, through a fake stream whose final message has or lacks `model`.
  - Bridge `generate_outcome`: `modelUsage` with one key → `"models"` with it; two keys → both,
    sorted; more than 8 → the first 8; zero keys → empty list; no `modelUsage` or a non-dict → no
    `"models"`; error results unchanged.
  - Bridge backend: one name → `served_model`; two names → `served_model` `None`,
    `served_models_seen` 2; empty list or no `"models"` → `None`; a name failing the rule →
    `rejected_name` in the row.
  - Bridge backend: token fields and `cost_usd` stay `None` (I3).
  - `extract_signals`: successful answer and rewrite → provider, model and both served models,
    `llm_served_missing` `NULL`; failed answer (`llm_failed`, no
    usage, including a stream that fails after `message_start`) → provider and model set,
    `llm_model_served` `NULL`, `llm_served_missing = call_failed`; usage without a served model →
    `not_reported`; a served model failing the rule → `rejected_name`; search-only and single-turn no-evidence abstention → all `NULL`; a rewrite
    followed by a no-evidence abstention → provider, model and `rewrite_model_served` set,
    `llm_model_served` and `llm_served_missing` `NULL`; a configured model failing the name rule →
    `llm_model` `NULL`, `llm_provider` set; `usage` `None` stays `None`.
  - I2: for a fixed fake LLM, `/search/answer` and the final event of `/search/answer/stream` keep every
    existing key and value; `usage` gains exactly `provider` and `served_model`.
  - The existing surface-sharing test (`tests/test_answer_surfaces_share_the_seam.py`) still passes.

  Then, on the local stack: the migration is applied (`/status` `pending_migrations` empty), the bridge
  is restarted so it runs §3.2 (it is a separate host process and does not reload with the app), and
  **live keyless answers** are asked, questions of `nexus/tests/eval/ko/answer-labels.yaml` in file
  order on the tenant that file declares, until **five answer calls have returned a usage**. A question
  that ends in the no-evidence abstention makes no answer call; a call that fails (timeout, bridge error)
  is `call_failed`. Both are reported and counted separately, and the next question is asked, without
  retrying. If 15 questions are used up first, the run stops and reports what it has. Every row has
  `llm_provider = claude-code`. The report gives, per row, `llm_model`, `llm_model_served` and
  `llm_served_missing`, and the count of each reason. **Pass: each of the five rows with a usage has a
  served model or `several_models`, and at least one has a served model.** A `not_reported` or
  `rejected_name` row on the bridge fails U1. A `several_models` row is a finding: its share goes into
  the report and `OPEN.md`.
- **U2 — `/version`.** §3.4, the compose pass-through of `NEXUS_BUILD_COMMIT` (app service) and `task up`
  setting it. Tests: enforced mode without a token → 401, with one → 200; with and without
  `NEXUS_BUILD_COMMIT`; the compose file's app service lists `NEXUS_BUILD_COMMIT` in its environment, and
  the Taskfile's `up` task sets it (static checks of the two files); `prompt_version` equals `prompt_version()` and the value a fake-LLM answer
  writes into its signals; `llm_pricing` with a priced model, an unpriced anthropic model, and
  `claude-code` only (empty `unpriced`); a principal without its own provider puts the process default in
  `providers_in_use`; with `NEXUS_DEV_LLM_PROVIDER=claude-code` and `NEXUS_DEV_TOKEN` set (which is what creates the
  `local-dev` principal, `nexus/auth/config.py`), `claude-code` is in `providers_in_use`, and without
  `NEXUS_DEV_TOKEN` it is not; `llm.pricing` not a dict → `llm_pricing` `null` and `"llm_pricing"` in `errors`,
  status 200 (I6); an entry missing `output_per_mtok` → that model unpriced; `/status`'s body has the same
  keys as before; every principal's resolved service has the same `model` (pins §7's one-model
  assumption).

U2 does not depend on U1. They may land in separate PRs, U1 first: U1 is what the improvement loop
needs, and U2 is the rest of roadmap experiment 2.

## 6. Acceptance

- All tests in §5 pass, with the full suite and ruff, in `nexus-app:local`.
- U1's live run passes as §5 states it.
- The migration is applied to the local database **before** the PR merges. The work is done on a
  branch checked out in the main checkout, which is what the dev app mounts, so the migration file is
  visible to the app: `docker compose exec -T nexus-app python -m scripts.migrate` applies it and records
  its file name in `schema_migrations`. After the merge the same file name is already recorded, so the
  runner skips it. Merging first would make every `search_log` insert fail inside `_persist`, where the
  failure is logged and swallowed. The PR description states that `/status` `pending_migrations` was
  empty after applying it.
- `README` and `nexus/docs` mention `/version` (and that it needs a token) where `/status` is described; `OPEN.md` and
  `nexus/ROADMAP.md` record what U1's live run found for the configured default.

No owner review of items is needed: every check is a test or one row read from the database.

## 7. Limits

- The served model is what the backend **says**. For the bridge, that is the CLI's report of its own
  call; for the Anthropic API, the API's resolved name, which mostly echoes the request. Nexus cannot
  verify either.
- `rewrite_model_served` has no reason column. Its `NULL` can mean no rewrite call, a failed rewrite, an
  unreported model or a rejected name; the rewrite's own existing fields (`rewrite_applied`,
  `rewrite_prompt_tokens`) tell some of these apart, not all.
- `unpriced` assumes one process-wide model; that holds because principals choose a backend, not a
  model. If a per-principal model is added, `/version` must list every configured model, and U2's
  same-model test will fail first.
- `started_at_commit` is only as good as whoever sets it, and it does not follow a reload or show a dirty
  tree. A container started by hand without it reports `null`.
- Only the rewrite call's served model is stored, not its provider or configured model. The rewrite uses
  the `LLMService` its caller passes (`search/rewrite.py`); if that ever differs from the answer's,
  `rewrite_model_served` alone will not show which backend the rewrite used.
