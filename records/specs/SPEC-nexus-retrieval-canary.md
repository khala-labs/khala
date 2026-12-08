---
id: SPEC-nexus-retrieval-canary
type: spec
title: Retrieval canary — ask the fixed label questions against the live index and
  flag result changes no recorded version explains
status: approved
linked_adrs: []
retractions:
- SPEC-nexus-retrieval-canary
tags:
- nexus
- search
- llmops
date: '2026-12-08'
approved_by: LivingLikeKrillin
reviewed_at: '2026-12-08T15:51:43Z'
content_hash: sha256:961e68a78d945d7385a6027f5e5d23b065c0c7a01179b53443513ed738ada006
---
# Retrieval canary — ask the fixed label questions against the live index and flag result changes no recorded version explains

No ADR is linked, so no backstop record is needed. This change adds a check that runs retrieval only. It adds
no search channel, index backend, model call or dependency, and it changes no answer and no search result.

## 1. What called for this

`nexus/ROADMAP.md` lists this as next experiment 3: tell the operator when the search results for fixed
questions change, to watch for embedding and corpus drift. The 2026-11-02 LLMOps reassessment (old
repository, research PR #584, recommendation 8) proposed the shape. It said to ask a fixed question set
(40 golden questions and 5 shown to have no answer) against the live index on a schedule, compare the top-k
ids and `top_distance` with a baseline, and print one line in `nexus status`. The same report found that
drift detection (probe set, score distribution, canary) does not exist. `SPEC-nexus-embed-generation-drift`
§4 left a "canary-distance baseline" out of scope.

What exists today tells the operator **which versions** produced a result, not **whether the result moved**:

- `search_fingerprint` (`nexus/search/versions.py`) covers the embedding column and model name, the
  tokenizer class and the whole `search` config block. It does not cover code, the index's build, the
  embedding model's weights behind the same name, or the tokenizer's dictionary.
- `corpus_version` covers each readable document's `(tenant, rid, content_hash)`. It does not cover
  chunking or vectors (its own docstring says so).
- The generation gate (`index/generation.py`) refuses ingest into the wrong `(column, model)`. It does not
  watch what search returns.

So a change in what search returns, with both versions unchanged, is invisible today. The canary is meant
to make that one case visible.

## 2. What exists

Measured on the dev box on 2026-12-08, inside the app container, `hybrid_search` with `top_k=10`, the live
config, embedding generation `KURE-v1` / `embedding_1024` (the sidecar):

- **Repeatability.** The 45 questions of `nexus/tests/eval/ko/labels.yaml` (revision 2: 40 answerable, 5
  not) were asked on `ko_eval_packa` three times in one process, then once in each of two more processes,
  and once more after `docker compose restart nexus-embed`. Every run returned the same top-10 chunk rids in
  the same order, and the same `top_distance` and `top_bm25` to the last bit (maximum difference 0.0). Two
  processes on `default` gave the same result. Each search took about 0.1 to 1.8 seconds.
- **The vector index is approximate in general.** `idx_chunk_vector` is `ivfflat` with `lists=100`;
  `idx_chunk_vector_1024` is `ivfflat` with `lists=1`. The exactness above was measured on the `lists=1`
  column. A rebuild of either index can change what it returns.
- **Degraded search while the sidecar loads.** Right after the sidecar restart, its health route answered
  200 while the model was still loading. All 45 searches then ran with the vector leg failed
  (`SearchResult.degraded == ["vector"]`, log `vector_leg_degraded`, sidecar detail "모델 적재 중"), and all
  45 top-10 lists differed from the saved run (largest `top_distance` difference 0.566). Search reports this
  in `degraded`; a comparison that ignored it would call a loading sidecar drift.
- **The questions and their corpus.** `labels.yaml` declares no corpus. `answer-labels.yaml` has the same 45
  questions and declares `corpus.tenant: ko_eval_packa` (Pack A, 1,897 active chunks, loaded from the files
  under `nexus/tests/eval/ko/corpus`). `scripts/ko_eval_corpus_reach.py` `resolve_tenant` refuses to run
  labels without a declared or given tenant; that rule came from three runs that measured the wrong corpus.
- **Who writes `search_log`.** `hybrid_search` (`nexus/search/hybrid.py`) does not; the API handlers and
  the CLI `query` command call `record_search` after it. The evaluation runner calls `hybrid_search`
  directly and writes no row.
- **No query cache.** `EmbeddingService` (`nexus/providers/embedding.py`) keeps no cache; each search embeds
  its question through the configured backend.
- **No scheduler.** The only loop is the `nexus-reingest` profile (`docker-compose.yml`): a shell
  `while true` with `REINGEST_INTERVAL_SECONDS` (default 3600) that re-ingests one tenant. It uses the app's image, environment and `.:/app` mount, so it reads the same
  `config.yaml` and reaches the same database and sidecar. `task up` runs
  `docker compose up -d --wait` and then migrations.

## 2.1 Goal

After `task up`, after a re-ingest pass when the operator turns that trigger on, or whenever the operator
runs it, the operator can see in one line whether the fixed questions on the frozen evaluation corpus still
return what they returned when someone last accepted them, and if not, whether a recorded change explains
it. A change made without any of these (a code reload under `--reload`, a config edit, a `docker compose up`
outside `task up`) is not seen until the next run; the status line says how old the last run is, and adds
`stale` after `stale_after_days`.

## 2.2 Non-goals

- **Living corpora** (`default`, `design_docs`, …). Their documents change on purpose, and the labelled
  questions are about Pack A. A canary there needs its own questions.
- **Answers.** The canary asks no LLM: no answer, no rewrite, no sufficiency judge. Which model answered is
  `SPEC-nexus-llm-call-record`'s record.
- **Quality.** It does not score recall. The CI recall job does that on a fresh index; the canary says only
  "same" or "moved".
- **Tolerances and statistics** (PSI, distance distributions). §2 measured exact repeatability, so the first
  version compares exactly. A tolerance is added only if a measured run shows exactness failing without a
  real change (§7).
- **Repair.** It reports. It never re-ingests, re-embeds, rebuilds an index or re-baselines on its own.

## 3. Design

### 3.1 Configuration

A new `canary:` block in `config.yaml`:

```yaml
canary:
  tenant: ko_eval_packa                 # required, no default
  labels: tests/eval/ko/labels.yaml     # required, no default; path relative to nexus/
  clearance: INTERNAL                   # the evaluation runner's default
  top_k: 10
  ready_timeout_seconds: 300
  stale_after_days: 7
  on_reingest: false                    # run after each re-ingest pass (§3.6); off unless turned on
```

`tenant` and `labels` have no defaults. If either is missing, `nexus canary run` exits non-zero with a message
naming the missing key, and `nexus status` prints `canary: not configured`. The tenant is passed to
`resolve_tenant` as the explicit tenant, so the existing refusal rules apply as they are.
Changing `clearance` or `top_k` is meant to make the next run a `baseline_mismatch` (§3.3): the old
baseline asked a different question of the index.

### 3.2 A run

`nexus canary run` (CLI, inside the container, where the embedding generation is configured):

0. **Take the run lock.** A Postgres advisory lock keyed on the canary; if another run holds it, this run
   exits 5 at once and stores nothing. Runs never overlap.
1. **Wait for the embedding backend.** It embeds one fixed string through `EmbeddingService` and retries
   every 10 seconds until it succeeds or `ready_timeout_seconds` passes. This comes from §2: a health 200 is
   not readiness. It uses the same `EmbeddingService` instance the searches use (no cache, §2), so a
   success means the vector leg's backend answered. Readiness can still be lost later; a search that then
   degrades is reported by rule 1 of §3.3. If the timeout passes, the run still goes ahead, and its searches report what they report.
2. **Ask every question** of the label file, in file order, with `hybrid_search(query, tenant, clearance,
   top_k, embedding_svc, config)`, the same call the evaluation runner makes. Nothing else is called: no
   `packet_for_answer`, no `LLMService`, no rewrite.
3. **Keep, per question:** `id`, the top-k chunk rids in order, `top_distance`, `top_bm25`, and `degraded`
   (the list `SearchResult.degraded` returned).
4. **Keep, per run:** `tenant`, `clearance`, `top_k`, `labels_revision`, `queries_sha` (SHA-256 over each
   question's `id` and `query` in file order), `search_fingerprint(config)`, `corpus_version(tenant,
   clearance, pool)`, `embedding_model`, `embedding_column`, `build_commit` (the environment variable
   `NEXUS_BUILD_COMMIT`, null when unset), `started_at`, `finished_at`. Also `vector_index`: the
   `indexdef` of the configured column's vector index (from `pg_indexes`) and the session's
   `ivfflat.probes`. `search_fingerprint` covers neither, and §2 shows the index is approximate in
   general.
   `corpus_version` is taken **twice**, before the first search and after the last. The run keeps both.
5. **Store scores exactly.** `top_distance` and `top_bm25` are stored as `float.hex()` strings (null
   stays null), not as JSON numbers, so a read-back is the same float bit for bit. A NaN is stored as its
   hex form too and compares equal only to itself as a string.
6. **Compare** with the tenant's baseline (§3.3), store the run and the verdict (§3.5), and print the verdict
   line (§3.6).

### 3.3 The verdict

A pure function `compare(baseline_run | None, run) -> Verdict` returns exactly one of these seven, checked in
this order:

1. **`degraded`**: any question's `degraded` is not empty. Listed: the question ids and the failed legs. The
   run is not compared.
2. **`unsettled`**: the run's two `corpus_version` values differ, or either is empty. The corpus moved or
   could not be read while the questions were asked, so no comparison holds. Listed: both values.
3. **`no_baseline`**: the tenant has no accepted baseline.
4. **`baseline_mismatch`**: the baseline's `tenant`, `clearance`, `top_k` or `queries_sha` differs from the
   run's. The questions changed, so the old answers do not apply.
5. **`same`**: every question's rids, `top_distance` and `top_bm25` equal the baseline's exactly (floats as
   stored, `None` equals only `None`).
6. **`explained_change`**: some question differs, and `search_fingerprint`, `corpus_version` or
   `vector_index` differs from the baseline. Listed: which changed.
7. **`unexplained_change`**: some question differs, and none of the three explains it. This is the alarm.

**An empty version explains nothing.** `corpus_version` is the empty string when it could not be computed
(its docstring). A run with an empty value is already `unsettled` (rule 2). A baseline with an empty value
cannot be accepted (§3.4), so this case does not reach rules 6 and 7.

For `explained_change` and `unexplained_change` the verdict also lists, per changed question, the kind of
change, in this order: `top1` (the first rid differs), `set` (the set of rids differs), `order` (same set,
different order), `scores` (same rids in the same order, a score differs). It also gives the count of changed
questions.

### 3.4 The baseline

`nexus canary accept --run <id> --by <who>` makes a stored run the tenant's baseline. Both are required:
`--run` has no default, because the re-ingest loop can store a newer run between the moment the operator
reads one and the moment they accept it. `--by` is required, as for `nexus generation declare --by`. The
command prints the run's verdict line before it records anything. An optional `--note` is stored.

- A run whose verdict is `degraded` or `unsettled` is refused.
- Any other verdict may be accepted. Accepting is how the operator says that a change is expected.
- A run never becomes the baseline on its own, not even the first run and not an `explained_change`.

### 3.5 What is stored

One migration, numbered with the next free number when it lands (054 is taken by the open
`SPEC-nexus-llm-call-record` implementation, so 055 if that merges first), adds two tables. They are derived, operational data, like `search_log`, not CRM resources.

- `retrieval_canary_runs`: `id` (bigserial), `tenant`, `clearance`, `top_k`, `labels_revision`,
  `queries_sha`, `search_fingerprint`, `corpus_version`, `embedding_model`, `embedding_column`,
  `build_commit`, `vector_index` (jsonb), `corpus_version_before`, `corpus_version_after` (in place of a
  single `corpus_version`), `started_at`, `finished_at`, `verdict` (text, one of the seven), `verdict_detail` (jsonb:
  the lists of §3.3), `baseline_run_id` (the run it was compared with, null when none), `observations`
  (jsonb: the per-question records of §3.2 step 3).
- `retrieval_canary_baselines`: `tenant` (primary key), `run_id` (references `retrieval_canary_runs`),
  `accepted_by`, `accepted_at`, `note`.

Runs are not deleted. One run is 45 small records. With the re-ingest trigger off by default, runs come
from `task up` and by hand; there is no retention rule until the table's size is measured to matter.

### 3.6 Where it shows, and when it runs

- **`nexus status`** prints one line: `canary <tenant>: <verdict> · <last run time> · baseline <accepted_at>
  by <accepted_by>`, with the changed-question count for the two change verdicts. If the last run is older
  than `stale_after_days`, the line adds `stale`. If there is no baseline, the baseline part reads `baseline none`. If there is no run, it prints
`canary <tenant>: never run`.
  `/status` and `/version` are unchanged: the canary reads the database and names a tenant, and `/status`
  is unauthenticated.
- **`nexus canary run`** exits 0 for `same`, `explained_change` and `no_baseline`; 1 for
  `unexplained_change`; 2 for `degraded` and `unsettled`; 3 for `baseline_mismatch`; 4 for an error
  (missing configuration, a label file that does not parse, a refused tenant, an unreachable database, any
  unhandled exception); 5 when another run holds the lock. Exit codes 4 and 5 store no run. The
  command catches every exception and maps it to 4, so Python's default exit code 1 never reaches a caller
  as the alarm.
- **`task up`** runs `nexus canary run` after the migrations. Its exit code does not fail `task up`; the
  verdict line is printed.
- **The `nexus-reingest` loop** runs `nexus canary run` after each re-ingest pass only when
  `canary.on_reingest` is true (default false), and logs the verdict line. A non-zero exit does not stop the
  loop. If the loop's `REINGEST_TENANT` equals `canary.tenant`, the loop does not run the canary and logs
  why: that tenant is meant to stay frozen, and the run would compare a corpus the loop itself just
  changed.

## 4. Invariants

- **I1 — Retrieval only.** A run calls `hybrid_search` and the embedding service and nothing that calls an
  LLM. It spends nothing.
- **I2 — Exact comparison.** No tolerance on rids or scores in this version (§2, §2.2).
- **I3 — Degraded or unsettled is never compared and never accepted.**
- **I4 — An empty version explains nothing** (§3.3).
- **I5 — The baseline changes only through `accept --by`.**
- **I6 — No default tenant or question file.** Missing configuration refuses to run.
- **I7 — The questions are read from the label file, never copied** into config, code or the database. The
  stored observations carry the ids, and the run carries `queries_sha`.
- **I8 — Writes only its two tables.** A run writes no `search_log` row and changes no chunk, document or
  vector.
- **I9 — One run at a time.** Runs are serialised by the advisory lock; `accept` names its run.
- **I10 — Errors are not verdicts.** A run that fails exits 4 and stores nothing.

## 5. Units

- **U1 — Run, verdict, baseline.** §3.1–§3.5: config reading, `nexus canary run`, `compare`,
  `nexus canary accept`, migration 055. Tests:
  - `compare` returns each of the seven verdicts, in the §3.3 order when several apply: degraded plus
    changed gives `degraded`, unsettled plus changed gives `unsettled`, and `baseline_mismatch` plus
    changed gives `baseline_mismatch`.
  - An empty `corpus_version` before or after gives `unsettled` (I4); a changed `vector_index` with equal
    versions gives `explained_change` naming the index.
  - Each change kind (`top1`, `set`, `order`, `scores`); a score that differs in the last bit is a change
    (I2); `None` equals only `None`.
  - `queries_sha` changes when a question's text or id changes, or when two questions swap places.
  - Missing `tenant` or `labels` exits 3, names the key and runs no search (I6).
  - A run with `LLMService` and `packet_for_answer` patched to raise completes (I1), and writes no
    `search_log` row (I8).
  - The readiness wait retries until the fake backend succeeds, and gives up after the timeout without
    failing the run.
  - `accept` without `--by` or without `--run` is refused; `accept` of a `degraded` or `unsettled` run is
    refused (I3); a first run stays `no_baseline` until accepted (I5).
  - A second run while the lock is held exits 5 and stores nothing (I9). A label file that does not parse,
    and an exception raised inside a search, each exit 4 and store nothing (I10).
  - The migration applies on the integration database, and a stored run reads back equal, including scores
    that are many-digit, subnormal, NaN and null.
- **U2 — Surfacing and triggers.** §3.6. Tests:
  - The `nexus status` line for each verdict, for `stale`, for `never run`, and for `not configured`.
  - The exit code for each verdict.
  - A static check that the Taskfile's `up` task runs `nexus canary run` without failing on its exit code, and
    that the compose `nexus-reingest` loop runs it only when `canary.on_reingest` is true, skips it when its
    tenant is the canary tenant, and keeps looping.
  - `/status`'s keys are unchanged.

U2 depends on U1. Both may land in one PR.

## 6. Acceptance

- U1 and U2 tests pass in the app image, ruff is clean, and the migration is applied locally before merge
  (`/status` `pending_migrations` empty, stated in the PR).
- A live run on the dev box, in this order, reported in the PR:
  1. `nexus canary run` → `no_baseline`.
  2. `nexus canary accept --by <owner>` (the owner runs it, or names it for the agent to run).
  3. `nexus canary run` → `same`.
  4. Restart `nexus-embed`, then at once `nexus canary run` → `same` or `degraded`, never a change
     verdict. A change verdict here is a finding for `OPEN.md`, not a pass.
  5. `nexus status` shows the line.
- README and `nexus/docs` describe `nexus canary run` / `accept` and the `canary:` block. `OPEN.md` and
  `nexus/ROADMAP.md` record the live run's result.

## 7. Limits

- **Exactness was measured once, on one machine, on one column.** Different hardware, a different float
  library or the `lists=100` column may not repeat to the last bit. If a run reports `unexplained_change` and
  nothing changed, that is a finding: record it, and decide on a tolerance from what was measured, not before.
- **Code changes show as unexplained.** `search_fingerprint` covers config, not code. A commit that changes
  ranking makes the canary say `unexplained_change`. That is intended (results moved and no version says
  why); `build_commit` in the run helps the operator, when it is set.
- **Re-embeds show as unexplained**, for the same reason. An index rebuild with the same definition and
  probes also shows as unexplained: the run records `indexdef` and probes, not the centroids. `chunk_vector_provenance`'s
  `written_at` can tell a re-embed apart; the canary does not read it in this version.
- **It watches one frozen tenant.** A failure that touches only another tenant (for example an ingest into
  the wrong column) is not seen here; the generation gate remains that guard.
- **`task up` takes longer.** By the §2 timings, about 45 searches of 0.1–1.8 seconds each, plus up to
  `ready_timeout_seconds` of readiness wait after a fresh sidecar start.
