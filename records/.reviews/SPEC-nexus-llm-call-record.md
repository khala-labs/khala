---
target: SPEC-nexus-llm-call-record
critiqued_hash: sha256:7bd3c95588a42f325a7e8ef67d72bfe31f08766bc0c1dd65457c44e3adbd28cc
critiqued_at: '2026-12-08T12:44:22Z'
issues:
- issue_id: I-001
  category: risky-assumption
  severity: high
  description: '§3.2 records a served model only when `modelUsage` has exactly one
    key, and §5 U1 passes only if all five live rows have a served model. That rests
    on three calls that made no tool use. A real answer can have more than one `modelUsage`
    key: the CLI may fall back to another model when overloaded, or make its own helper
    calls on a small model. Either case gives `not_reported`. That fails U1 and forces
    a new SPEC revision, so the design may fail its own acceptance by construction.'
  status: accepted
  disposition_reason: '§3.2 now passes the raw modelUsage keys and Nexus decides:
    several names are recorded as llm_served_missing = several_models, a finding reported
    with its share, not a failure. U1 passes when each of the five rows has a served
    model or several_models, and at least one has a served model.'
- issue_id: I-002
  category: missing-invariant
  severity: medium
  description: The `llm_served_missing` values overlap. §3.2 makes the bridge drop
    `model` when the key fails the name rule, so Nexus sees that call as `not_reported`,
    not `rejected_name`. `rejected_name` is then reachable only for the Anthropic
    backend. The definition of `not_reported` (zero or several keys, or an older bridge)
    leaves out a name rejected by the bridge. A reader cannot tell a bridge-side rejection
    from a missing key. Either the bridge should pass the raw key through and leave
    the check to Nexus, or the reason should be stated.
  status: accepted
  disposition_reason: The bridge no longer applies the name rule; Nexus checks it
    for both backends, so rejected_name and not_reported no longer overlap, and §3.3
    defines four reasons that do not overlap.
- issue_id: I-003
  category: unverifiable-claim
  severity: medium
  description: I1 says `served_model` holds only what a backend said. For the Anthropic
    backend, §7 says the API mostly echoes the requested name. When `llm_model_served
    == llm_model`, nothing tells a real report from an echo, and no test checks that
    the value came from the response rather than the request. The U1 Anthropic test
    only checks that a field is present or absent on a fake message.
  status: accepted
  disposition_reason: The U1 Anthropic test now uses a fake message whose model differs
    from the configured model and checks that served_model takes the message's value.
- issue_id: I-004
  category: risky-assumption
  severity: medium
  description: §6 says to apply the migration to the local database before the PR
    merges, and to check that `/status` `pending_migrations` is empty. Before the
    merge, the migration file exists only in the worktree, not in the main checkout
    the live app reads. The SPEC does not say how the migration gets applied and recorded
    from the worktree. It also does not say whether the main checkout's runner will
    see it as applied after the merge, or show it as pending or re-run it.
  status: accepted
  disposition_reason: §6 says the branch is checked out in the main checkout the app
    mounts, names the migrate command, and says the runner records the file name so
    it is skipped after the merge.
- issue_id: I-005
  category: undefined
  severity: medium
  description: '§3.3 says a client disconnect on the stream writes whatever that surface
    writes today. It does not say what the five new columns hold in such a row: is
    the provider set, and which `llm_served_missing` value applies? No U1 test covers
    a disconnect. The claim that `llm_provider` `NULL` always means no call was attempted
    is not shown for this path.'
  status: accepted
  disposition_reason: §3.3 says a disconnect writes a row only where the stream surface
    does today, and such a row after the first call has provider and model set and
    call_failed when no usage completed.
- issue_id: I-006
  category: risky-assumption
  severity: medium
  description: I2 and §3.3 add `provider` and `served_model` to `AnswerResult.usage`.
    They also say A2A, CLI and MCP surfaces 'do not gain one'. All surfaces share
    the seam (`test_answer_surfaces_share_the_seam`). If any of them serializes `AnswerResult.usage`
    today, it will gain the keys silently. No test pins that these surfaces' outputs
    are unchanged.
  status: accepted
  disposition_reason: §3.3 records that only nexus/api.py serializes usage (checked
    2026-12-08) and U1 adds a test that the A2A answer's keys are unchanged.
- issue_id: I-007
  category: undefined
  severity: low
  description: I6 says `/version` returns 200 when 'the LLM config is malformed'.
    Only a non-dict `llm.pricing` is defined and tested. The SPEC does not say what
    other malformed LLM config means (a bad `llm.model` type, a bad provider in the
    auth config), or which fields go null in those cases.
  status: accepted
  disposition_reason: 'I6 now names the cases: llm.pricing present and not a dict,
    or any single field raising; a bad provider already refuses startup, so /version
    never runs with one.'
- issue_id: I-008
  category: undefined
  severity: low
  description: The U1 live run asks questions in file order until five answer calls
    have been made. It does not say what happens if the label file runs out first,
    or if a bridge timeout or error happens (is that row counted, retried or skipped?).
    A `call_failed` row is neither a pass nor the `not_reported` failure the SPEC
    describes.
  status: accepted
  disposition_reason: §5 counts abstentions and call_failed rows separately without
    retrying, asks the next question, and stops after 15 questions.
- issue_id: I-009
  category: undefined
  severity: low
  description: U2's test 'with `NEXUS_DEV_LLM_PROVIDER=claude-code` and a dev token
    set' does not say which variable sets the dev token. It also does not say whether
    the `local-dev` principal exists only in permissive mode. Enforced-mode and permissive-mode
    `providers_in_use` may differ, and that is not specified.
  status: accepted
  disposition_reason: U2 names NEXUS_DEV_TOKEN as what creates the local-dev principal
    and tests providers_in_use with and without it.
- issue_id: I-010
  category: scope-creep
  severity: low
  description: The title promises to 'report what the keyless bridge can and cannot
    say about usage'. The design records only the served model and makes bridge usage
    a non-goal. Nothing reports the bridge's token or cost limits beyond this SPEC's
    prose. The title should be narrowed, or the report should be defined.
  status: accepted
  disposition_reason: The title is narrowed to recording the backend and model and
    the authenticated version endpoint; the bridge usage finding stays in §2 as evidence.
- issue_id: I-011
  category: untestable-requirement
  severity: low
  description: §3.3 'Which call' says a retry inside one call records the served model
    of 'the attempt whose result the answer uses'. Neither backend exposes its internal
    retries (the SDK's own retries, a CLI fallback), and no U1 test builds a retry
    case. As written, this cannot be checked.
  status: accepted
  disposition_reason: 'The retry sentence is replaced: retries inside a backend are
    not visible to Nexus and are not recorded; the served model is the one on the
    Usage the call returns.'
approved_by: LivingLikeKrillin
approved_at: '2026-12-08T13:36:04Z'
---

