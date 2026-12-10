# Public evidence plan for the trust layer on Onyx

Date: 2026-12-11
Status: Draft. Depends on ADR-0013 and ADR-0014, both proposed and not yet approved.

## 1. Purpose

Khala is moving its trust layer onto Onyx under ADR-0013 and ADR-0014. The trust layer consists of governance (tenant and clearance isolation, quarantine, supersession, active-documents-only), answer verification, and evaluation.

The goal of this plan is to produce evidence inside this repository that an outside reviewer can rerun and check. The evidence shows whether the trust layer holds on a pinned Onyx build.

The claim stops at "checkable before transplant". This plan does not claim that the layer is ready for an organisation's production use.

## 2. What is published and where

Everything lives in this repository:

- This plan in `records/plans/`.
- Each result as a record in `records/audit/`.
- The contract test code in a directory fixed by the SPEC for stage 3.

No separate repository is created now. Splitting the contract tests into their own repository is reconsidered only after they pass against a second adapter.

## 3. The centre: policy contract and contract tests

The central artefact is a policy contract plus contract tests that run outside Onyx over HTTP, together with the measurement records.

Onyx-specific code sits in one adapter only. Onyx is the first adapter. A Nexus adapter is deferred until the owner decides Nexus's future under ADR-0013. Adding it earlier would decide that question by default.

Two mechanisms are verified separately because ADR-0014 assigns them to different places:

- Instance routing handles tenant and clearance isolation through one Onyx instance per tenant and cumulative clearance instances. Contract: a request routed to the wrong instance is rejected.
- Wrapper policies handle active, quarantine, and supersession through the wrapper on `get_default_document_index`. Each policy gets its own negative control: with the wrapper disabled, the test must fail.

## 4. Stages, in order

### Stage 0: publishable now

- Keyword analyser comparison on the ko-k8s pack (CC-BY-4.0, 265 documents, 45 queries of which 40 are answerable, 5 morphology strata).
- Scope: keyword path only, document-level MRR@5, against OpenSearch 3.10.1 with the `analysis-nori` plugin.
- Results: english 0.518, cjk 0.677, nori 0.719.
- Comparison of nori against english: 19 wins, 4 losses, sign test p = 0.0026.
- The spacing stratum rose from 0.237 to 0.854.
- The loanword stratum is not fixed by any analyser.
- The measurement script and result file are currently outside this repository. Stage 0 adds them with an audit record.
- Scope is stated narrowly: Korean technical documents, keyword path only.

### Stage 1: early checks (1 to 2 days)

Each item is checked on the machine and recorded:

- Actual memory use per Onyx stack.
- LLM connection (a local model server or an OpenAI-compatible endpoint, with no paid spend).
- Loading the KURE embedding model with `trust_remote_code=False`.
- Scope of the EE-stripped build, including whether `web/src/app/ee` is needed (ADR-0014 notes its licence status is unverified).
- Read-path map (ADR-0014 measurement 3).
- Evidence parity (ADR-0014 measurement 2).
- BM25 statistics invariance: whether quarantined or superseded documents that remain in the index change scores for other documents. This is the item most likely to reopen ADR-0014.

### Stage 2: first public case

- One case on a pinned Onyx build through `/search/raw`, with no LLM: a withdrawn document is blocked and a normal document is returned.
- Includes a negative control: with the wrapper disabled, the withdrawn document is returned.
- Publishes the list of read paths checked, each marked verified, closed, or unverified.
- An outside reviewer can repeat it with the same steps.

### Stage 3: contract tests in full

- Pass the contract tests including: a state change immediately before a query, reindexing, the state database being unavailable (must fail closed), and concurrent supersession.
- Run the full retrieval baseline with english, cjk, and nori analysers pre-registered.

### Stage 4: answer verification

- The metric is the share of wrong answers caught, the share missed, and the share of correct answers blocked. How often the verifier fires is not the metric.
- Reason: the largest remaining risk measured so far is an answer that applies another document's content as the answer. This occurred in 3 to 6 of 33 negative cases per run in `records/audit/2026-11-29-answerer-probe-placement.md`. Citation and number checks do not catch this kind.

### Stage 5: one upstream update

- Advance the pinned Onyx version once.
- Record the time it took and which contracts broke.

### Optional, later

- Expanding the evaluation set.

## 5. Corpora and how claims are split

Retrieval quality claims cover Korean technical documents only.

Public corpora:

- The ko-k8s pack described in stage 0.
- A frontend guide corpus (MIT, 122 documents). Only the documents are public. Its 240 queries and judgements are not committed and sit in a git-ignored local folder. Results on it are reported only as a private aggregate.

Both public corpora are edited technical documents. They have no supersession, effective dates, permissions, or exceptions, so they cannot stand for organisational documents.

Governance claims use seeded metadata or synthetic organisation scenarios. The synthetic SOP set in `nexus/synthetic/picasso-sop` is extended into public scenarios with supersession, effective dates, and exceptions.

Every results table has two columns of reproducibility: "anyone can reproduce" and "private aggregate".

## 6. Format of each result row

Each result row states:

- Scope
- Decision rule registered before the run
- Control
- Failures
- Reproducibility grade
- Pinned versions
- Model id

Reproducibility grades:

- R1: rerun from scratch.
- R2: re-score from recorded outputs.
- R3: private aggregate only.

## 7. Limits (shown first in every public record)

- Single PC, no load testing, no real users.
- The claim is "checkable before transplant", not "transplantable".

## 8. Memory constraint

The PC has 31.8 GB of memory. Onyx default memory caps sum to 29 GB per stack. Two tenants times three cumulative clearance instances (six instances) cannot run at once.

Verification therefore starts two instances at a time and alternates between tenant boundaries and clearance boundaries through a common router. Sharing the model server across stacks is considered (`backend/shared_configs/configs.py:35-37` in Onyx).

No concurrent-load figures are claimed. This constraint alone does not reopen ADR-0014.

## 9. Open decisions (owner)

- Approval of ADR-0013 and ADR-0014. Before approval, ADR-0014's measurement section gains one line: verification uses pairwise start-up and reduced samples, and claims no concurrent-load figures.
- Nexus's future: frozen, kept for reference, or retired.
- The memory threshold that would reopen ADR-0014. A candidate is "one stack with a shared model server exceeds about 12 GB, so two cannot run at once". This figure is an estimate and is not fixed.
