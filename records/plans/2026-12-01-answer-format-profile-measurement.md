# Answer format profile — the §6 measurement plan

**Spec:** [`specs/SPEC-nexus-answer-format-profile.md`](../specs/SPEC-nexus-answer-format-profile.md) §6
(approved 2026-12-01). This plan fixes what §6 leaves open. It is committed **before** any arm runs; the
numbers it names are not changed after results are seen.

## 1. Material

- **Questions:** Pack A answer labels (`nexus/tests/eval/ko/answer-labels.yaml`), the 40 answerable
  queries, tenant `ko_eval_packa`, clearance `INTERNAL`. The label gate (`scripts/ko_eval_labels.check`
  with corpus binding) must pass; expired labels are not scored. Pack A is public, so the answers and the
  report can be committed.
- **Fixed evidence:** retrieval runs **once** per query with the deployment's search config
  (`hybrid_search` + `packet_for_answer`, as `scripts/ko_eval_answer_run.py` does). The packets are
  stored and every generation in both arms uses the same packet and the same `confidence`.
- **Backend:** the keyless bridge only (`claude-code`, model from `NEXUS_LLM_MODEL`). The API-key
  backend is not measured — that costs money and needs its own permission.

## 2. Arms and runs (recorded first, judged later)

| Arm | Profile | Path | Runs |
|---|---|---|---|
| `none` | — | `generate_answer`, non-streaming | 10 × 40 |
| `brief` | `brief` | `generate_answer`, non-streaming (shortening on) | 10 × 40 |
| `stream` | `brief` | real `POST /search/answer/stream` on a server built from `master`, final `done` event | 1 × 40 |

The `stream` arm re-runs retrieval inside the server (it is the real path); it is reported separately and
is not mixed into the paired comparison.

Recording (`scripts/answer_format_measure.py record`) writes one JSON line per answer: arm, run,
query id, answer text, `format` block, citations, numbers, `llm_failed`, usage and timings. Judging
(`… judge`) reads only those lines. A run with any `llm_failed` answer is re-run whole, not patched.

## 3. Measures and thresholds (SPEC §6, made concrete)

Per run, over the 40 queries:

| # | Measure | How |
|---|---|---|
| m1 | within-cap share | `format.over_cap == false`, normal answers only (`brief` arm: before and after shortening) |
| m2 | cited share | answers with at least one verified citation |
| m3 | facts share | mean over queries of the share of `must_contain` groups present (`facts_present`) |
| m4 | shortening outcomes | counts of each `shorten_outcome` |
| m5 | latency | first-generation and shortening time, median and 90th percentile |

- **Noise floor** of m2 and m3: max − min of the per-run value across the ten `none` runs, recorded in
  the report before the `brief` arm is judged.
- **Falls:** m2 or m3 falls when the `brief` mean is below the `none` mean by more than that range.
- **Thresholds (pre-registered):** `brief` non-streaming m1 after shortening ≥ 95%; `stream` m1 ≥ 90%;
  m2 and m3 do not fall. m4 and m5 are reported, not gated.
- **Facts before and after shortening:** for shortened answers, m3 is also computed on the pre-shortening
  text (recorded) so the loss caused by deletion alone is visible.

## 4. Person-read items

- **Shape (§6 item 7):** 30 `brief` answers drawn with seed `20261201` from all `brief` runs, each marked
  pass/fail on "the first paragraph is the conclusion" and "no restated question or parts preamble".
- **Meaning after deletion (§6 item 8):** 20 shortened answers drawn with the same seed (all of them if
  fewer), shown next to their originals; any changed meaning blocks.
- Both are presented in a local review page; the marks are written to a JSON file next to the report.

## 5. Outputs

- Recordings and packets: `nexus/tests/eval/local/answer-format/` (local, not committed — they are large).
- Report: `records/audit/2026-12-01-answer-format-profile-measurement.md` with the numbers of §3, the
  noise floor, the thresholds met or missed, and the person-read results.
