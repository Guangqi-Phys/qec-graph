// Chapter 8: Temporal Evolution, Staleness Cascades & Federated Claim Bundles (Frontier ③)

#import "../template/theme.typ": palette, fonts, small-kicker
#import "../template/layout.typ": chapter-opener
#import "../template/components.typ": invariant-box, case-study, counterexample-box, booktabs-table, appendix-note
#import "../figures/fig08-federated-bundles.typ": fig08-federated-bundles

#chapter-opener(
  part-label: "Part III · Craft & Community",
  number: "8",
  title: "Temporal Evolution, Staleness Cascades & Federated Claim Bundles",
  short-title: "Evolution & Federated Claim Bundles",
  deck: "Scientific knowledge is never finished: preprints revise, errata invalidate earlier tables, and laboratories disagree. QEC Graph tracks change through immutable releases and hash-bound review invalidation. This chapter also proposes a protocol for multi-lab collaboration.",
  id: "ch-evolution-and-federation",
)

== 8.1  Immutable Time: Revisions, Errata, and Staleness Cascades

A literature database that edits records in place destroys scientific memory. When a collaborator asks six months after submitting a review paper why an earlier draft cited a different bound, mutable rows offer no answer. Conversely, a database that never propagates upstream corrections turns an old erratum into a silent trap for every downstream reader.

QEC Graph handles time through *append-only immutable releases* ($R_1, R_2, dots, R_t$) combined with *cryptographic hash-bound review invalidation*. Reviews bind to exact evidence hashes. The equivalence ledger and Living Survey Table designs would use the same principle for their edges and cells.

#invariant-box(
  label-tag: "Invariant 8.1",
  title: "Automatic Staleness Propagation and Prohibition of Silent Hash Refresh",
  [
    Whenever an upstream source revision (`v1 -> v2`), erratum, or modified asset alters any hash bound by a prior review, the publication validator transitions that review and every dependent downstream judgment to `stale`. Historical releases and old review rationales remain permanently inspectable, yet `stale` items are excluded automatically from default dependency closures and verified survey filters. Refreshing bound hashes merely to silence a `stale` warning without re-auditing the mathematical content is strictly forbidden.
  ],
)

#case-study(
  anchor: "Anchor B",
  title: "Tracing an Erratum Without Collateral Damage",
  [
    Suppose an arXiv `v2` update narrows a syndrome-scheduling lemma for a high-rate qLDPC construction—or a group audit discovers that one benchmarked instance was inadvertently transcribed as having periodic rather than open boundaries. Publishing the correction under release $R_(16)$ automatically flags the affected distance claim and its corresponding Living Survey Table cell as `stale`, while leaving independent Monte Carlo simulations whose explicit circuit assets were unaffected fully valid. Readers opening the erratum notice see three explicit lists: claims retracted or narrowed, downstream conclusions requiring re-audit, and unaffected evidence that remains independently citable—alongside a permanent pointer back to release $R_(14)$.
  ],
)

== 8.2  Federated Collaboration Without Becoming a Chaotic Wiki

Local single-writer workspaces guarantee clean crash recovery, deterministic builds, and unambiguous accountability—yet scientific fields advance as communities, not isolated individuals. Scaling curation across an entire research group or international subfield poses a classic architectural dilemma: isolated personal workspaces duplicate enormous effort, whereas open mutable wikis suffer from silent edit wars, mixed rigor standards, and unverified anonymous edits.

This chapter proposes a third model inspired by distributed version control, *Federated Claim Collaboration* ("Git for scientific claims"). Each individual researcher, laboratory, or community consortium retains sovereign control over its own single-writer workspace and editorial acceptance bar, while exchanging cryptographically verifiable *Claim Patches* across workspaces.

== 8.3  Copyright-Safe Portable Evidence Bundles (`.qecbundle`)

Sharing literature knowledge graphs across institutions encounters an immediate legal and practical barrier: most journal-published papers (and even some arXiv licenses) prohibit third parties from redistributing full manuscript PDFs or complete TeX archives. If a collaboration protocol requires bundling full paper text, laboratories cannot legally share curated databases.

The proposed portable evidence bundle (`.qecbundle`) would exchange structured records and source locators:

- Typed research records, normalized claims, equivalence ledger links, and nine-question thoughts;
- Signed review rationales, attribution metadata, and explicit dissent records;
- Exact *cryptographic source locators*—raw file SHA-256 digests, paper version identifiers, and Unicode codepoint spans $[s, e)$—*never* redistributed copyrighted full text.

Under the proposal, when Laboratory B imports a `.qecbundle` authored by Laboratory A, its local validator would resolve each SHA-256 digest against Laboratory B's own lawful copy of the paper archive, independently verifies every quotation and coordinate boundary offline, and stages the accepted patch into Laboratory B's next release $R_(21)$. Even if a restricted journal article is absent locally, its structured metadata and provenance pointers remain intact and explicitly flagged `source_unverified_locally` until the recipient supplies the matching file.

#fig08-federated-bundles()

== 8.4  Tiered Micro-Contributions & Living Scientific Dissent

Healthy scholarly ecosystems welcome small, precise contributions without forcing every contributor to own an entire monograph. The proposed revision and signing model supports three contributor roles:

#booktabs-table(
  (24%, 38%, 38%),
  ("Contribution Tier", "Minimal Entry Requirement", "Editorial Accountability"),
  caption: "Table 8.1 — Low-friction tiered curation roles supported by portable claim bundles.",
  [*1. Coordinate Locator*],
  [Pinning one missing source span, bibliography binding, or label disambiguation.],
  [Verified mechanically by byte-hash and span checks; immediately improves provenance coverage.],
  [*2. Condition Auditor*],
  [Supplying missing noise parameters, narrowing an upper-bound relation, or auditing an equivalence edge.],
  [Signed human judgment bound to exact source and asset digests; triggers downstream staleness updates.],
  [*3. Independent Verifier*],
  [Publishing an offline computed asset certificate, formal proof audit, or signed parallel dissent.],
  [Coexists non-destructively alongside prior reviews; downstream groups select their own trust policy.],
)

Crucially, when two laboratories reach incompatible interpretations of the same evidence—such as whether a hardware error floor is dominated by qubit leakage or correlated crosstalk—federated merging never forces one lab to erase the other. Both survive as signed, parallel review records on the identical experiment identifier, leaving the active scientific debate directly inspectable.

#appendix-note[
  *Appendix B.4* (submitting claim patches, auditing errata, and recording parallel dissent) · *Appendix H* (`.qecbundle` wire format, offline hash-verification protocol, and conflict-preserving merge rules).
]
