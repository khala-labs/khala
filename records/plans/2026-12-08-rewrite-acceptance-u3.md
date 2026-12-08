# Rewrite acceptance U3 — offline selection plan

**Context.** `SPEC-nexus-rewrite-acceptance` §3.4 selects a rewrite acceptance rule offline on recorded
rewrites. U1 recorded the rewrites and U2 froze the labels
([runbook](2026-12-03-rewrite-acceptance-runbook.md)). This plan fixes how U3 counts and decides, where
§3.3–§3.4 leave a choice open.

It is committed **before** any candidate is run on the recordings. Its numbers are not changed after
results are seen.

## 1. Material

- Sets, recordings and labels in `nexus/tests/eval/local/rewrite-acceptance/`, bound by sha256:
  `sets-confirmation.json`, `rewrites-{f34,h1,h2}.jsonl` (675 rows, 0 failed calls, 0 empty), and
  `labels-confirmation.json` (591 units, `decision: frozen_unreviewed`).
- **The labels are an LLM draft no person reviewed.** Every result of this plan rests on them, and the
  report says so in its first paragraph.

## 2. Counting

- **Unit of count: the recorded rewrite** (one row of a `rewrites-*.jsonl`), as §3.4 says "rewrites". A
  row takes the label of its unit (set, thread, rewrite string). The report also gives unit counts.
- **Valid** means all four axes are valid. Any invalid axis makes the rewrite invalid.
- Failed calls and empty rewrites have no label and are left out of the rates; the report gives their
  number (0 of each in these recordings).
- **False rejection** of a candidate on a set: valid rewrites it rejects ÷ valid rewrites.
- A candidate **accepts an invalid rewrite** if it accepts any row labelled invalid.

## 3. Candidates

As fixed in §3.3, each including §3.1 (non-empty, at most 400 characters, no `\n`, `\r`, U+0085, U+2028,
U+2029):

- `R0`: length ≤ `max(3 × len(query), 60)`.
- `R1`: §3.1 only.
- `R3(k, n)`, k ∈ {0, 1, 2, 3}, n ∈ {3, 5}: content tokens are `tokenize_korean`'s POS filter
  (`_INCLUDE_POS`), lowercased, from a direct mecab-ko parse. **No whitespace fallback**: if mecab is
  unavailable the run stops before any candidate is evaluated; a rewrite whose parse fails or yields no
  content token is rejected. Absent tokens are counted as distinct tokens of the rewrite not in the token
  set of query ∪ history. Repetition counts every occurrence of a token in the rewrite.
- `R4(r, n)`, r ∈ {0.80, 0.90, 0.95, 1.00}, n ∈ {3, 5}: text is NFKC, lowercased, with whitespace and
  Unicode punctuation (category `P*`) removed. The share is over the rewrite's 2-gram positions (with
  repetition) found in the set of 2-grams of query ∪ history. A rewrite with no 2-gram is rejected.
  Repetition counts whitespace-split tokens of the lowercased rewrite.
- `D1` is diagnostic (§5).

`query` is the follow-up sentence; `history` is the first question and the first answer cut to 2 KiB,
exactly as recorded (`history_of`). ADV items use the fixed `ADV_QUERY` and `ADV_HISTORY`.

## 4. Selection

Exactly §3.4 steps 1–4, with the tie order fixed here:

1. On F34, a candidate that accepts any ADV item or any invalid F34 rewrite is out. None left: no winner.
2. Lowest F34 false-rejection rate wins.
3. Ties, in this fixed order: candidates that do not use mecab first (`R0`, then `R4` from strictest —
   higher r, then lower n — then `R1`), then `R3` from strictest (lower k, then lower n).
4. The winner is checked once on H1 and once on H2: 0 invalid rewrites accepted, and false rejection
   ≤ 5 % of that set's valid rewrites. If a set has no invalid rewrite, the report says the first
   condition is untested there. If either set fails: no winner.

All candidates are also reported on all three sets, for the record; only the steps above decide.

## 5. D1

Over threads whose follow-up names a part by number or ordinal (all of F34; H1 threads with "n번" or
"n 번째"): a numbered part is a line of the first answer that starts, after optional `#`, `*` and spaces,
with the part number followed by `)` or `.`. D1 reports the share of threads with **exactly one** such line
within the 2 KiB cut, and the share where the line exists in the full first answer but not within the cut.

## 6. Output

- `nexus/scripts/rewrite_acceptance_select.py` writes `selection.json` to the local folder (no rewrite
  text) and prints the tables.
- The report goes to `records/audit/2026-12-08-rewrite-acceptance-selection.md`: counts only, no
  recorded rewrite text (SPEC I8).

## 7. What follows

- **Winner:** U4 would carry it with the widened one-line rule and §3.5.
- **No winner:** R0 stays; per §7 U4 would carry only §3.5 and the one-line rule.

Either way this SPEC stops after U3. U4 and U5 are not started; the report and the runbook record that.
