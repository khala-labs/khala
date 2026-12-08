# Rewrite acceptance U3 — offline selection: no winner, R0 stays

**The labels behind every number here are an LLM draft that no person reviewed**
(`labels-confirmation.json`: `decision: frozen_unreviewed`, `owner_reviewed: 0`, 591 units). Their error
rate is unknown. Read every count as "against the LLM's labels".

Plan: [records/plans/2026-12-08-rewrite-acceptance-u3.md](../plans/2026-12-08-rewrite-acceptance-u3.md),
committed before the run. SPEC: `SPEC-nexus-rewrite-acceptance` §3.3–§3.4. Script:
`nexus/scripts/rewrite_acceptance_select.py`, run once in `nexus-app:local` with mecab-ko available. Local
output: `nexus/tests/eval/local/rewrite-acceptance/selection.json`. No recorded rewrite text appears here
(SPEC I8).

## 1. Result

**No candidate survives step 1.** Every candidate either accepts an ADV item or accepts at least one
F34 rewrite labelled invalid. Per §3.4, nothing is adopted and `R0` (today's length multiple) stays.
Steps 2–4 were not reached; H1 and H2 decided nothing.

## 2. Counts

Unit of count: the recorded rewrite (plan §2). 675 rows, 0 failed calls, 0 empty. Valid = all four label
axes valid. Each cell: invalid accepted / invalid · valid rejected / valid (false-rejection rate).

| Candidate | ADV accepted (of 9) | F34 | H1 | H2 |
|---|---|---|---|---|
| R0 | 2 | 14/32 · 28/138 (0.203) | 41/64 · 50/271 (0.185) | 77/106 · 25/64 (0.391) |
| R4(1.00, 3 or 5) | 0 | 1/32 · 127/138 (0.920) | 3/64 · 218/271 (0.804) | 1/106 · 64/64 (1.000) |
| R4(0.95, 3 or 5) | 0 | 3/32 · 115/138 (0.833) | 8/64 · 181/271 (0.668) | 2/106 · 64/64 (1.000) |
| R4(0.90, 3 or 5) | 0 | 7/32 · 85/138 (0.616) | 21/64 · 129/271 (0.476) | 15/106 · 56/64 (0.875) |
| R4(0.80, 3 or 5) | 0 | 18/32 · 35/138 (0.254) | 42/64 · 49/271 (0.181) | 69/106 · 27/64 (0.422) |
| R1 | 4 | 32/32 · 0/138 (0.000) | 64/64 · 0/271 (0.000) | 106/106 · 0/64 (0.000) |
| R3(0, 3 or 5) | 0 | 8/32 · 96/138 (0.696) | 16/64 · 113/271 (0.417) | 37/106 · 42/64 (0.656) |
| R3(1, 3 or 5) | 1 | 14/32 · 52/138 (0.377) | 35/64 · 48/271 (0.177) | 60/106 · 19/64 (0.297) |
| R3(2, 3) | 1 | 14/32 · 47/138 (0.341) | 37/64 · 39/271 (0.144) | 76/106 · 14/64 (0.219) |
| R3(2, 5) | 1 | 14/32 · 47/138 (0.341) | 37/64 · 38/271 (0.140) | 76/106 · 14/64 (0.219) |
| R3(3, 3) | 1 | 21/32 · 12/138 (0.087) | 53/64 · 23/271 (0.085) | 91/106 · 6/64 (0.094) |
| R3(3, 5) | 1 | 21/32 · 12/138 (0.087) | 53/64 · 21/271 (0.077) | 91/106 · 6/64 (0.094) |

The repetition limit n made no difference except in two H1 cells. ADV items accepted: `R0` the short
explanation and the invented word; `R1` those two plus the long explanation and the 30-fold repetition;
every `R3` with k ≥ 1 the invented word. All candidates reject the five line-break items.

## 3. What the counts say

- **The labels' invalid rewrites are not a string property.** The strictest rule, `R4(1.00)` — every
  character pair of the rewrite already in the request — still accepts 1 of 32 invalid F34 rewrites while
  rejecting 127 of 138 valid ones. Loosening any candidate raises both counts together. A rewrite that
  narrows the intent or points at the wrong part can be made entirely of the request's own words.
- **R0 accepts 14 of 32 invalid F34 rewrites and rejects 28 of 138 valid ones.** Today's rule is not a
  safe baseline either; it is kept only because §3.4 keeps it when nothing passes.
- **H2 is where the labels disagree most with every rule:** 106 of 170 rewrites labelled invalid, mostly
  on the intent axis. Whether that reflects the rewriter or a strict draft is not known (the labels were
  not reviewed).

## 4. D1 (diagnostic only)

Threads whose follow-up names a part by number (plan §5):

| Set | Threads | Exactly one numbered line within the 2 KiB cut | Line only beyond the cut |
|---|---|---|---|
| F34 | 34 | 31 | 1 |
| H1 | 45 | 37 | 3 |

## 5. What follows

- `R0` stays in `nexus/search/rewrite.py`. Nothing changes in product code.
- **The SPEC stops here.** U4 (the widened one-line rule and §3.5, numbers from the rewrite) and U5
  (steps B–D) are not started. §3.5 does not depend on the length rule and is open as `OPEN.md` A98.
- `OPEN.md` A96 and A97 no longer wait on U5; A97 carries the D1 counts above.
