---
target: SPEC-nexus-retrieval-canary
critiqued_hash: sha256:b1022c3e5e71bf08cfdb5f2396c856e867ff038736a8454d28b45949b812a525
critiqued_at: '2026-12-08T14:52:22Z'
issues:
- issue_id: I-001
  category: risky-assumption
  severity: high
  description: I8 says a run writes no `search_log` row, but §3.2 step 2 says the
    run calls `hybrid_search` exactly as the evaluation runner does. The doc never
    says whether `hybrid_search` logs to `search_log` by itself. If it does, the run
    needs a flag or a separate path to skip logging, and then it is no longer 'the
    same call'. Either I8 breaks or the comparability claim does. The doc should say
    which path writes `search_log` and how the canary avoids it.
  status: accepted
  disposition_reason: '§2 now states who writes search_log: hybrid_search does not;
    the API handlers and the CLI query command call record_search after it, and the
    evaluation runner calls hybrid_search directly. So the canary makes the same call
    and still writes no row (I8).'
- issue_id: I-002
  category: undefined
  severity: high
  description: 'No exit code is defined for a run that crashes: an unhandled exception,
    the database being unreachable, the label file failing to parse, or `resolve_tenant`
    refusing. Python exits 1 on an unhandled exception, and §3.6 gives 1 to `unexplained_change`.
    A crash would therefore look like the alarm to `task up` and to the reingest loop
    log. The doc should reserve a separate code for errors and say whether a failed
    run is stored.'
  status: accepted
  disposition_reason: §3.6 reserves exit code 4 for errors (missing config, unparseable
    labels, refused tenant, unreachable database, any unhandled exception); the command
    maps every exception to 4, and 4 stores no run (I10). U1 tests a parse failure
    and an exception inside a search.
- issue_id: I-003
  category: missing-invariant
  severity: high
  description: Nothing says the corpus stays still while a run is in progress. `corpus_version`
    is taken once (§3.2 step 4), but the 45 searches take tens of seconds. The canary
    also runs from inside the `nexus-reingest` loop, which re-ingests some tenant.
    If an ingest or soft-delete touches the canary tenant mid-run, the results and
    the recorded `corpus_version` can disagree. That produces wrong `same`, `explained_change`
    or `unexplained_change` verdicts. The doc should compute `corpus_version` before
    and after the searches and refuse or flag the run when they differ, or state that
    the canary tenant is never re-ingested.
  status: accepted
  disposition_reason: corpus_version is taken before the first and after the last
    search. If they differ or either is empty, the verdict is the new unsettled, which
    is never compared or accepted (I3). The re-ingest loop also skips the canary when
    its tenant is the canary tenant.
- issue_id: I-004
  category: missing-invariant
  severity: medium
  description: '`accept --run` defaults to the tenant''s latest run, and runs start
    from two triggers (`task up` and the hourly reingest loop) with no lock between
    them. An operator who looked at one run can accept a newer, different one from
    the loop without seeing it. Two runs can also overlap. The doc needs an invariant:
    either `accept` must name the run it accepts, or it must show the run''s verdict
    and refuse when that verdict is not the one the operator reviewed. Concurrent
    runs should be serialized.'
  status: accepted
  disposition_reason: accept now requires --run with no default and prints the run's
    verdict line before recording. Runs are serialised by a Postgres advisory lock;
    a second run exits 5 and stores nothing (I9).
- issue_id: I-005
  category: undefined
  severity: medium
  description: The doc says `nexus canary run` must run 'inside the container, where
    the embedding generation is configured', and that the `nexus-reingest` loop runs
    it after each pass. It does not say whether the reingest service has the same
    config.yaml, the `canary:` block, sidecar access and database credentials as the
    app container. It also does not say whether the loop's re-ingest tenant can be
    `ko_eval_packa` itself, which would contradict the 'frozen corpus' premise.
  status: accepted
  disposition_reason: §2 records that nexus-reingest uses the app's image, environment
    and .:/app mount, so it reads the same config.yaml, database and sidecar. §3.6
    says the loop does not run the canary when REINGEST_TENANT equals canary.tenant.
- issue_id: I-006
  category: unverifiable-claim
  severity: medium
  description: §2.1 promises the operator can see the state 'after any change to the
    dev box (restart, image rebuild, re-ingest, config edit, code reload)'. But §3.6
    only triggers on `task up` and after reingest passes. A code reload under `--reload`,
    a config edit, or a `docker compose up` run outside `task up` starts no run. The
    status line keeps showing the old verdict until `stale_after_days` (7) passes.
    Either narrow the goal or add those triggers.
  status: accepted
  disposition_reason: §2.1 is narrowed to the triggers that exist (task up, the opt-in
    re-ingest trigger, a manual run) and says a reload, config edit or compose up
    outside task up is not seen until the next run; the status line shows the run's
    age and stale.
- issue_id: I-007
  category: risky-assumption
  severity: medium
  description: The exact comparison rests on one measurement on `idx_chunk_vector_1024`
    (ivfflat, lists=1, effectively a full scan). The `ivfflat.probes` session setting
    and the index's build are not in `search_fingerprint`. Moving to the lists=100
    column, or a REINDEX, can then change results with no version change. §7 admits
    this but still frames the result as 'unexplained_change = alarm'. The doc should
    record probes and the index definition per run, or say plainly that the first
    version is only valid on lists=1.
  status: accepted
  disposition_reason: 'Each run records vector_index: the configured column''s indexdef
    from pg_indexes and the session''s ivfflat.probes. A difference there explains
    a change (explained_change). §7 states that a rebuild with the same definition
    and probes still shows as unexplained.'
- issue_id: I-008
  category: risky-assumption
  severity: medium
  description: Readiness is defined as one successful embed of a fixed string through
    `EmbeddingService`. §2 shows the health route can say 200 before the model is
    ready; one successful call could likewise come from a cache, or from a fallback
    that is not the vector leg `hybrid_search` uses. Acceptance step 4 also asserts
    the result is 'never unexplained_change' without saying what happens if readiness
    passes but some vector legs still degrade partway through the run.
  status: accepted
  disposition_reason: §2 records that EmbeddingService keeps no cache, and §3.2 says
    the readiness check uses the same instance the searches use. A later loss of readiness
    degrades searches, which rule 1 reports. Acceptance step 4 now reads same or degraded,
    and a change verdict there is a finding, not a pass.
- issue_id: I-009
  category: risky-assumption
  severity: low
  description: 'Float equality ''as stored'' assumes `top_distance` and `top_bm25`
    round-trip through jsonb in `observations` bit for bit. jsonb stores numbers as
    numeric decimal text, and Python''s serializer or psycopg''s decoder may not hand
    back the identical float64. That would turn I2''s ''differs in the last bit''
    into false `scores` changes against a stored baseline. U1 checks read-back equality
    only once and should cover edge values: subnormals, many-digit values, NaN, and
    None.'
  status: accepted
  disposition_reason: Scores are stored as float.hex() strings, not JSON numbers,
    so read-back is bit for bit. U1's read-back test covers many-digit, subnormal,
    NaN and null values.
- issue_id: I-010
  category: undefined
  severity: low
  description: Exit code 3 covers both `baseline_mismatch` and missing configuration,
    so a caller cannot tell the two apart. The `nexus status` line format includes
    'baseline <accepted_at> by <accepted_by>', but no format is given for the `no_baseline`
    case or for a stored run without a baseline.
  status: accepted
  disposition_reason: 'Exit codes are now distinct: 3 baseline_mismatch, 4 error (including
    missing config), 5 lock held. The status line reads ''baseline none'' when there
    is no baseline.'
- issue_id: I-011
  category: undefined
  severity: low
  description: '`clearance: INTERNAL` defaults in the canary config, but the doc does
    not confirm this matches the clearance the evaluation runner uses for `labels.yaml`.
    It also does not say whether changing clearance in config would hit `baseline_mismatch`.
    It would, since clearance is compared, but that is never stated as intended.'
  status: accepted
  disposition_reason: §3.1 notes INTERNAL is the evaluation runner's default (ko_eval_answer_run
    --clearance) and states that changing clearance or top_k is meant to give baseline_mismatch.
- issue_id: I-012
  category: scope-creep
  severity: low
  description: Running the canary from `task up` adds up to `ready_timeout_seconds`
    (300s) plus around 45 searches to every startup, and §2.2 already defers schedules.
    With runs kept forever and no retention rule, the hourly reingest trigger plus
    `task up` adds an unbounded scheduled workload beyond the 'one line in status'
    the roadmap asked for. Consider making the triggers opt-in.
  status: accepted
  disposition_reason: The re-ingest trigger is opt-in (canary.on_reingest, default
    false). task up keeps its run, because that is the start path the goal names;
    §7 states the added time, and §3.5 notes runs come only from task up and by hand
    unless the trigger is turned on.
- issue_id: I-013
  category: risky-assumption
  severity: low
  description: Migration number 055 is fixed in the spec with no check that it is
    free on master. If another branch claims 055, numbering collides, and the 'pending_migrations
    empty' acceptance check could pass against the wrong migration.
  status: accepted
  disposition_reason: '§3.5 no longer fixes the number: the migration takes the next
    free number when it lands, and notes 054 is held by the open llm-call-record implementation.'
approved_by: LivingLikeKrillin
approved_at: '2026-12-08T15:51:43Z'
---

