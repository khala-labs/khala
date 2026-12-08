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
  status: open
  disposition_reason: null
- issue_id: I-002
  category: undefined
  severity: high
  description: 'No exit code is defined for a run that crashes: an unhandled exception,
    the database being unreachable, the label file failing to parse, or `resolve_tenant`
    refusing. Python exits 1 on an unhandled exception, and §3.6 gives 1 to `unexplained_change`.
    A crash would therefore look like the alarm to `task up` and to the reingest loop
    log. The doc should reserve a separate code for errors and say whether a failed
    run is stored.'
  status: open
  disposition_reason: null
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
  status: open
  disposition_reason: null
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
  status: open
  disposition_reason: null
- issue_id: I-005
  category: undefined
  severity: medium
  description: The doc says `nexus canary run` must run 'inside the container, where
    the embedding generation is configured', and that the `nexus-reingest` loop runs
    it after each pass. It does not say whether the reingest service has the same
    config.yaml, the `canary:` block, sidecar access and database credentials as the
    app container. It also does not say whether the loop's re-ingest tenant can be
    `ko_eval_packa` itself, which would contradict the 'frozen corpus' premise.
  status: open
  disposition_reason: null
- issue_id: I-006
  category: unverifiable-claim
  severity: medium
  description: §2.1 promises the operator can see the state 'after any change to the
    dev box (restart, image rebuild, re-ingest, config edit, code reload)'. But §3.6
    only triggers on `task up` and after reingest passes. A code reload under `--reload`,
    a config edit, or a `docker compose up` run outside `task up` starts no run. The
    status line keeps showing the old verdict until `stale_after_days` (7) passes.
    Either narrow the goal or add those triggers.
  status: open
  disposition_reason: null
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
  status: open
  disposition_reason: null
- issue_id: I-008
  category: risky-assumption
  severity: medium
  description: Readiness is defined as one successful embed of a fixed string through
    `EmbeddingService`. §2 shows the health route can say 200 before the model is
    ready; one successful call could likewise come from a cache, or from a fallback
    that is not the vector leg `hybrid_search` uses. Acceptance step 4 also asserts
    the result is 'never unexplained_change' without saying what happens if readiness
    passes but some vector legs still degrade partway through the run.
  status: open
  disposition_reason: null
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
  status: open
  disposition_reason: null
- issue_id: I-010
  category: undefined
  severity: low
  description: Exit code 3 covers both `baseline_mismatch` and missing configuration,
    so a caller cannot tell the two apart. The `nexus status` line format includes
    'baseline <accepted_at> by <accepted_by>', but no format is given for the `no_baseline`
    case or for a stored run without a baseline.
  status: open
  disposition_reason: null
- issue_id: I-011
  category: undefined
  severity: low
  description: '`clearance: INTERNAL` defaults in the canary config, but the doc does
    not confirm this matches the clearance the evaluation runner uses for `labels.yaml`.
    It also does not say whether changing clearance in config would hit `baseline_mismatch`.
    It would, since clearance is compared, but that is never stated as intended.'
  status: open
  disposition_reason: null
- issue_id: I-012
  category: scope-creep
  severity: low
  description: Running the canary from `task up` adds up to `ready_timeout_seconds`
    (300s) plus around 45 searches to every startup, and §2.2 already defers schedules.
    With runs kept forever and no retention rule, the hourly reingest trigger plus
    `task up` adds an unbounded scheduled workload beyond the 'one line in status'
    the roadmap asked for. Consider making the triggers opt-in.
  status: open
  disposition_reason: null
- issue_id: I-013
  category: risky-assumption
  severity: low
  description: Migration number 055 is fixed in the spec with no check that it is
    free on master. If another branch claims 055, numbering collides, and the 'pending_migrations
    empty' acceptance check could pass against the wrong migration.
  status: open
  disposition_reason: null
approved_by: null
approved_at: null
---

