# Rewrite acceptance — handoff runbook (2026-12-03)

> **Closed 2026-12-08 after U3.** No candidate survived selection step 1, so `R0` stays and nothing
> changes in product code ([records/audit/2026-12-08-rewrite-acceptance-selection.md](../audit/2026-12-08-rewrite-acceptance-selection.md)).
> U4 and U5 are not started; §3.5 is open as `OPEN.md` A98. The sections below are the record of how the
> work ran.

## Where things stand

- This work implements `records/specs/SPEC-nexus-rewrite-acceptance.md` (approved and stamped; on branch `docs/spec-rewrite-acceptance` until PR #88 merges).
- It replaces the query rewriter's length rule in `nexus/search/rewrite.py` (`_acceptable`, `MAX_GROWTH = 3.0`, which drops any rewrite longer than `max(3 × query length, 60)` characters).
- The cause was measured first in `records/audit/2026-12-03-followup-rewrite-length.md` (PR #87). Verdict: `cause`.

| Arm | Follow-up recovery |
| --- | --- |
| Today's rule | 0.622 |
| Rule lifted | 0.825 |
| Standalone question | 0.974 |

SPEC units (§7):

| Unit | Scope |
| --- | --- |
| U1 | Recording launcher, set builds, adversarial fixtures |
| U2 | Label draft frozen, optional owner screen, labels frozen |
| U3 | Offline selection (§3.4), report with a winner or none |
| U4 | Code PR with the adopted rule, the widened one-line rule and §3.5 |
| U5 | Steps B–D of §6, report |

- If U3 yields no winner, U4 carries only §3.5 and the widened one-line rule, and today's rule stays.
- U1 is in PR #89. Sets are built in `nexus/tests/eval/local/rewrite-acceptance/`:

| File | Contents | sha256 |
| --- | --- | --- |
| `set-f34.json` | 34 threads | `456eaf5122ad1c97a76bd9620d6810bc5829c30b9a6c694d699f22d68a62ca6d` |
| `set-h1.json` | 67 threads, 10 distinct first questions | `e195af1fd32bca9b49240ab5c53f0c63c28a32431a1b21f62a6b376b72f4c308` |
| `set-h2.json` | 34 threads | `89be4fa0ed07bc0dc5bf46c3a2cb410d7f47a10d8d5a0c9819efc9ac15630a1c` |

- The owner confirmed H1 and H2 on 2026-12-08 with the referent rule `any_named_part` (`sets-confirmation.json`).
- Rewrites are recorded for all three sets, 5 runs each, with no failed calls: f34 170, h1 335, h2 170. An earlier f34 recording failed on an expired CLI login; it is kept in `nexus/tests/eval/local/rewrite-acceptance-failed-2026-12-08/` and is not used.
- U2 labels one unit per distinct (set, thread, rewrite string): 591 units (f34 149, h1 283, h2 159). The LLM drafts the four axes through the keyless bridge, and the draft is frozen by sha256 in `label-draft-meta.json` before the screen opens. On 2026-12-08 the owner chose not to review the labels, so `freeze-draft` froze the draft unchanged as the labels; `labels-confirmation.json` records `decision: frozen_unreviewed` and `owner_reviewed: 0`. This departs from SPEC §3.4 ("the owner confirms"); the approved SPEC text is unchanged because changing it needs the owner's re-approval. The U3 report must say its result rests on unreviewed labels.
- The recorder requires a confirmation whose hashes match all three sets. It binds each row to the approved sets, referent decision, model, prompt and bridge settings. A rerun fills missing rows under the same settings. Keep records from an earlier configuration in a separate local folder before starting a new recording.

## Pull request stack

None of the PRs below are merged.

| PR | Branch | Based on | Contents |
| --- | --- | --- | --- |
| #87 | `docs/followup-rewrite-length` | — | Cause measurement (plan, audit, `nexus/scripts/followup_measure.py` `relaxed` arm) |
| #88 | `docs/spec-rewrite-acceptance` | #87 | The SPEC |
| #89 | `feat/rewrite-acceptance-u1` | #88 | U1 plus this runbook and the helper scripts |

- Merge in that order, and only when the owner says to merge.
- Never push to `master` directly.
- Remote branches of closed PRs #83, #84, #85 (the removed follow-up token feature) are kept on purpose.

## Next steps

1. Start the set screen. The owner confirms H1/H2, including the referent choice for the ambiguous sentence (see Known issues). The sha256 values in `sets-confirmation.json` freeze the sets.
2. Record rewrites, 5 runs per set (`f34`, `h1`, `h2`), with the keyless bridge running.
3. U2: draft labels on four axes and freeze the draft by sha256. Either the owner confirms them on the label screen, which hides candidate verdicts, or `freeze-draft` freezes the draft unchanged and records that no one reviewed it.
4. U3: offline selection over candidates `R0`, `R1`, `R3(k, n)`, `R4(r, n)` per SPEC §3.3–§3.4; `D1` is diagnostic only. Write a report. **Done 2026-12-08: no winner** (plan `records/plans/2026-12-08-rewrite-acceptance-u3.md`; run `scripts/rewrite_acceptance_select.py` in `nexus-app:local`, where mecab-ko is installed).
5. U4: code PR with tests for I1–I6 and I8 in SPEC §5. **Not started; the SPEC was closed after U3.**
6. U5: steps B–D of SPEC §6 at a 120-second rewrite timeout. A paid backend needs the owner's consent first. **Not started.**

- Before each measurement, write and commit its plan under `records/plans/` first (pre-registration); numbers are not changed after results are seen.

## Commands

Run from the repo root unless the line says `cd`.

Start the database, model and embedding containers:

```bash
cd nexus && docker compose --profile embed start nexus-db nexus-ollama nexus-embed
```

Start the keyless LLM bridge on the host (run in the background):

```bash
cd nexus && NEXUS_LLM_BRIDGE_TIMEOUT=900 PYTHONIOENCODING=utf-8 python -m nexus.tools.claude_llm_bridge
```

Scripts that read local data or call the LLM run inside the measurement server's container, which mounts `nexus/` at `/app` (start it first, see below).

Build the sets (already done; deterministic):

```bash
docker exec nexus-measure-app sh -c 'cd /app && python scripts/rewrite_acceptance.py build'
```

Record rewrites (not yet run; the provider variable is needed because the recorder stops on a paid backend, and the container's default provider is the paid one):

```bash
docker exec -e NEXUS_LLM_PROVIDER=claude-code nexus-measure-app sh -c 'cd /app && python scripts/rewrite_acceptance.py record --set f34 --runs 5'
```

Start the set confirmation screen (`http://127.0.0.1:18771`):

```bash
cd nexus && PYTHONIOENCODING=utf-8 python scripts/rewrite_acceptance_sets_screen.py
```

Draft the labels (inside the measurement server's container, with the keyless bridge running; a rerun fills only missing drafts):

```bash
docker exec -e NEXUS_LLM_PROVIDER=claude-code nexus-measure-app sh -c 'cd /app && python scripts/rewrite_acceptance_labels.py draft'
```

Start the label screen (`http://127.0.0.1:18772`):

```bash
cd nexus && PYTHONIOENCODING=utf-8 python scripts/rewrite_acceptance_labels_screen.py
```

Or, without owner review, freeze the draft unchanged as the labels (refused if any owner label is saved):

```bash
cd nexus && PYTHONIOENCODING=utf-8 python scripts/rewrite_acceptance_labels.py freeze-draft
```

Start the measurement server for end-to-end runs (mode `today` or `relaxed`; the second argument is the recording folder under `nexus/tests/eval/local/`):

```bash
cd nexus && bash scripts/measure_server.sh today followup-rewrite-length
```

The server publishes on localhost, selects the keyless bridge for `local-dev` and checks the database, embedding backend, Pack A corpus and bridge before reporting readiness. Set `NEXUS_DEV_CLEARANCE_VERIFIED` in `nexus/.env` to the date the two tenants' clearance schemes were compared, as described in `nexus/.env.example`.

Clients inside the container pass the token as `"$NEXUS_DEV_TOKEN"`, for example:

```bash
docker exec nexus-measure-app sh -c 'cd /app && python scripts/followup_measure.py record --arm full --runs 5 --base http://localhost:8000 --token "$NEXUS_DEV_TOKEN"'
```

After all three arms have five complete runs, score the length experiment:

```bash
docker exec nexus-measure-app sh -c 'cd /app && python scripts/followup_measure.py judge --experiment rewrite-length'
```

Stop the measurement server:

```bash
docker stop nexus-measure-app
```

SPEC review and approval (the `arbiter` checkout sits next to this repo, at `../arbiter`):

```bash
PYTHONPATH=../arbiter/src python -X utf8 scripts/critique.py <artifact-id>
```

Write `records/.reviews/dispositions-<artifact-id>.json`, then run:

```bash
PYTHONPATH=../arbiter/src python -X utf8 scripts/approve.py <artifact-id>
```

Run tests (Docker image; mount the repo root when a test reads root files):

```bash
MSYS_NO_PATHCONV=1 docker run --rm -v "$(pwd -W):/repo" -w /repo/nexus --entrypoint python nexus-app:local -m pytest tests/test_rewrite_acceptance_script.py tests/test_rewrite_acceptance_labels.py tests/test_rewrite_acceptance_select.py tests/test_followup_measure_validation.py -q
```

Checks before a commit:

```bash
python scripts/check_terms.py
python scripts/check_open_counts.py
python scripts/check_readme_counts.py
```

After `git add`:

```bash
python scripts/fingerprint_scan.py
```

Stop containers after work (from `nexus/`), and stop the bridge and any screen server:

```bash
docker compose --profile embed stop
```

## Rules that apply

- No spending: the LLM runs through the keyless bridge only. The recorder stops if a paid backend is used.
- Never print token values. The measurement server makes a fresh dev token on each start and keeps it inside the container.
- Do not edit approved and stamped SPECs or frozen files without the owner. Corrections go in a new record.
- Owner judgements go through a dedicated local screen, not through a document or a chat question.
- Commit messages and PR bodies are in English, with no names; follow `CONVENTIONS.md`.
- Korean prose follows `GLOSSARY.md`; `scripts/check_terms.py` and a Stop hook enforce the banned terms.

Related `OPEN.md` items:

| Item | Summary |
| --- | --- |
| H32 | Slack multi-author rewrite steering, before multi-turn answers are enabled in Slack threads with several authors |
| A96 | Unresolved reference is not visible to the answer step; separate SPEC after U5 |
| A97 | Server-side referent verification; trigger: U5 done and standalone minus new rule above floor |

## Known issues

- SPEC §3.2 says H2 has 33 questions. Its own rule (every Pack A question of 30 characters or fewer, with its run-0 first answer) gives 34. The rule governs; the built set has 34.
- One H1 follow-up sentence, "그 부분을 더 자세히 설명해 주세요.", does not say which of three parts it means. The set screen asks the owner how the referent axis is labelled for it: any named part, not applicable, or the target part only.
- SPEC step D runs at a 120-second rewrite timeout because the keyless backend misses the 6-second production budget. A result shows the rule helps when the rewrite completes, not that it completes in production.

## Local data

All folders below are git-ignored under `nexus/tests/eval/local/`. Never commit them.

| Folder | Contents |
| --- | --- |
| `rewrite-acceptance/` | The three sets; later the confirmation file, recordings (`rewrites-{set}.jsonl`) and labels |
| `followup-rewrite-length/` | Recordings behind audit `2026-12-03-followup-rewrite-length` (`record-full/relaxed/standalone.jsonl`, `report.json`, rewrite logs) |
| `followup-2026-12-03/` | Recordings behind the follow-up baseline audit |
| `followup-u4/` | Recordings behind the follow-up token audit (the feature was removed; kept for that audit) |
