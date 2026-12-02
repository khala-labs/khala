---
target: SPEC-nexus-citation-shape-tolerance
critiqued_hash: sha256:b7a26ab5422ab036c28cc01f9805ddddef3e6bbfbaccee68d4026b1819cd7021
critiqued_at: '2026-12-01T19:07:41Z'
issues:
- issue_id: I-001
  category: risky-assumption
  severity: high
  description: '§3.2 counts a line as the sources block by its shape alone (the label
    `출처:` followed by unprefixed or round brackets), and nothing checks that those
    citations resolve. The validator, under the unprefixed rule in §0/§3.1, does not
    count an unresolved bare bracket as unverified. So a made-up `출처: [없는 문서]` tail
    line is now moved out of the body and out of `visible_chars`, sets `sources_line=true`,
    and still adds nothing to the unverified count. The change gives fabricated sources
    lines a passing format signal while staying blind to them. No invariant or §6
    check catches this.'
  status: accepted
  disposition_reason: Every span on a labelled sources line is classified per line
    by pass 3, even where passes 1 and 2 stopped early; unresolved ones are appended
    as unverified, so a fabricated tail line that joins the block also raises the
    unverified count (§3.3, §3.4, I4).
- issue_id: I-002
  category: missing-invariant
  severity: high
  description: 'Nothing defines what happens when spans overlap. A square-bracket
    citation can contain `(출처: …)` in its title or section, for example `[출처: 배포 런북
    (출처: 내부), 2절]`. A round-bracket citation can also contain square brackets. If
    the round-bracket finder scans text already covered by a square-bracket span,
    it can add a second, different (title, section) that de-duplication will not catch.
    That breaks the ''only gains resolving entries'' claim and could change counts.
    An invariant is needed: spans found by one finder are excluded from the other.'
  status: accepted
  disposition_reason: Round-bracket citations are removed from this amendment (§2,
    §5), so no second finder overlaps the square-bracket spans; the later amendment
    rule is fixed in §5.
- issue_id: I-003
  category: undefined
  severity: medium
  description: 'The round-bracket example measured in §2, `(출처: 파드 및 컨테이너 리소스 관리)`,
    has no section. Yet §3.1, I3 and de-duplication are all written in terms of (title,
    section). The doc does not say how `_classify` resolves a title-only round-bracket
    citation, what section value it gets, or whether a title-only round citation counts
    as a duplicate of `[출처: 제목, 섹션]` with a section. The shape that actually shows
    up in production is the one the rule leaves unspecified.'
  status: accepted
  disposition_reason: With round brackets out of scope, title-only citations follow
    the existing _classify whole-title match with section empty; pass-3 entries carry
    the inner text as title and empty section (§3.3).
- issue_id: I-004
  category: risky-assumption
  severity: medium
  description: Resolving title-only round-bracket citations assumes a title picks
    out one evidence document. ADR-0006 says coexisting versions under different filenames,
    and title-stem collisions (signal ③), are a known residual that supersession does
    not prevent. A title-only citation can therefore resolve to whichever version
    is in the packet. It is then counted as verified without telling the versions
    apart, which hides the coexistence ADR-0006 wants made visible. The doc should
    say how ambiguous title matches are handled, or reject them.
  status: accepted
  disposition_reason: Resolution keeps today's title map, unique-prefix rule and title-presence
    meaning; no new ambiguity is added (§3.3).
- issue_id: I-005
  category: untestable-requirement
  severity: medium
  description: §6 item 2 says the count of answers without a verified citation 'falls
    by exactly the number of those answers whose only citations were round-bracket
    forms that resolve'. That number is computed by the same new code, so the check
    is true by construction and cannot fail on its own terms. It needs an independently
    fixed expected number, for example a hand-labelled count from the §2 recordings.
  status: accepted
  disposition_reason: Expected values are fixed per row by an independent script run
    before any code change, and the re-judgement must match every row (§6).
- issue_id: I-006
  category: unverifiable-claim
  severity: medium
  description: §6 says the thresholds are fixed before the re-judgement, but item
    4 (≥98%) is 'set knowing the counts of §2'. That is a post-hoc threshold. The
    doc gives no derivation showing that 98% follows from the 118/580 and 7/400 counts,
    or that the remaining answers without a block fit in a 2% budget. The 98% cannot
    be checked as a pre-registered value.
  status: accepted
  disposition_reason: 'The share threshold is replaced by per-row expected values:
    exactly 125 new blocks with their body ends, and no other change (§6 items 3-4).'
- issue_id: I-007
  category: undefined
  severity: medium
  description: 'The label and markup rules are not specified. §3.2 says ''after markup
    is stripped'' without naming which markup (bold, list bullets, blockquote, headings).
    It also does not say whether label variants count: `**출처**:`, `출처 :`, fullwidth
    `출처：`, `출처 -`, `참고:`. The doc already found one model variant the old grammar
    missed, so the new grammar''s accepted label set needs to be pinned and tested.'
  status: accepted
  disposition_reason: The label is the existing _SOURCES_LABEL with its exact behaviour,
    after the markup _only_citations strips; variants are pinned in I3 (§3.2).
- issue_id: I-008
  category: missing-invariant
  severity: medium
  description: I1 is a superset check on the set of verified citations. It does not
    protect the order or position of entries in the citations list. If round-bracket
    entries are inserted in text order, existing entries can shift. Anything that
    numbers or indexes citations (the web citation strip, streamed citation events)
    could then change even though 'no web code changes'. Add an ordering invariant,
    or say new entries are appended.
  status: accepted
  disposition_reason: Passes 1 and 2 are unchanged and pass 3 appends; I1 requires
    the old list to be a prefix of the new one (§3.3, I1).
- issue_id: I-009
  category: risky-assumption
  severity: low
  description: The design gives no rule for the streaming path. The recordings include
    40 streamed answers, but nothing covers a `(출처:` span that arrives split across
    chunks, or whether the incremental citation emission handles depth-counted round
    brackets the same way the final validation does. I4 covers only an unclosed opener
    in the final text.
  status: accepted
  disposition_reason: Validation runs once on the accumulated text for the done event;
    I7 pins the stream path with chunks that split a labelled line (§3.3, I7).
- issue_id: I-010
  category: undefined
  severity: low
  description: I5 says `(출처` inside inline code is not read as a citation. Neither
    the existing square-bracket behaviour nor §3.1 defines how inline code (or fenced
    code blocks) is excluded. It is unclear whether this is an existing rule being
    extended or a new rule this amendment brings in.
  status: accepted
  disposition_reason: No code-span rule is claimed or added; the spans are those of
    the existing square-bracket finder (§3.1).
- issue_id: I-011
  category: unverifiable-claim
  severity: low
  description: The sample counts do not line up. §2 uses 400 and 580 profiled answers.
    §5 says 1,020 recorded profiled answers. §6 lists 400+400+40 rows from 12-01 and
    1,160 rows from 12-02. The doc never says how 1,020 is made up, so the denominators
    behind the shares in §2 and §5 cannot be checked.
  status: accepted
  disposition_reason: §6 gives the make-up of the 1,600 unique recorded answers, the
    1,560 re-judged and why the 40 streamed answers are excluded.
- issue_id: I-012
  category: scope-creep
  severity: low
  description: Besides widening two rules, §0 adds retroactive SPEC coverage for an
    unspecced code rule (`_bare_inner_citations`, 2026-08-17). The stamped SPECs will
    keep describing the old grammar with no link forward, so readers of the approved
    SPEC will not find this amendment. Say how the amendment is linked from, or registered
    against, the two stamped SPECs in the ledger.
  status: accepted
  disposition_reason: 'The forward record is stated: §0, and the specs README row
    and INDEX.md added at approval, following the earlier amendment; no new README
    note kind (§5).'
approved_by: LivingLikeKrillin
approved_at: '2026-12-01T20:12:21Z'
---

