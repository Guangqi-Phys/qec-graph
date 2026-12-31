// Chapter 6: Human Curation Craft, Guarded Citations & Agentic Research (Frontier ⑤ + MCP Craft)

#import "../template/theme.typ": palette, fonts, small-kicker
#import "../template/layout.typ": chapter-opener
#import "../template/components.typ": invariant-box, case-study, counterexample-box, booktabs-table, appendix-note
#import "../figures/fig06-triage-and-mcp.typ": fig06-triage-and-mcp

#chapter-opener(
  part-label: "Part III · Craft & Community",
  number: "6",
  title: "Human Curation Craft, Guarded Citations & Agentic Research",
  short-title: "Human Curation & Agentic Research",
  deck: "Epistemic rigor collapses whenever adjudication feels like filling out tax forms. QEC Graph compresses human curation into high-leverage scientific judgment, pays it back directly during manuscript drafting, and exposes the identical pinned release to bounded research agents.",
  id: "ch-curation-and-mcp",
)

== 6.1  The Ergonomic Paradox of Scientific Rigor

Strict data models routinely fail in practice for a mundane reason: the overhead of populating them manually exceeds the attention budget of working physicists. If promoting an AI-extracted theorem or parameter mention from `proposed` to `reviewed` requires editing nested JSON files by hand, checking SHA-256 digests, and transcribing Unicode offsets, the review queue stagnates indefinitely and every record remains perpetually unverified.

QEC Graph treats *ergonomic leverage* as a first-class architectural requirement. Mechanical work—unpacking archives, running compile-first TeX observation, computing file digests, verifying verbatim substring spans, and staging schema-compliant envelopes—is delegated completely to deterministic tooling and quarantined extraction skills. Human attention is reserved strictly for *scientific adjudication*: confirming whether a proof establishes equality or only an upper bound, narrowing an overbroad hypothesis, or recording a principled disagreement.

== 6.2  The Zero-Friction Triage Loop & Guarded Citation Export

Following a workspace sync, pending AI proposals enter a local *Split-Pane Triage Loop* backed directly by the pinned release $R_t$. On the left pane, the exact archived LaTeX source span is highlighted alongside its rendered mathematics and surrounding section context; on the right pane sits the structured `proposed` claim together with its bound entity references and missing-field diagnostics.

A researcher adjudicates an item with one explicit decision:

- *Verify (`reviewed`):* Confirms the claim and automatically binds cryptographic digests of the source file, span, and referenced entity revisions.
- *Narrow Condition:* Tightens a bound direction (e.g., changing an authorial or AI-proposed `exact` to `upper_bound`) or appends a missing hypothesis (such as periodic boundary conditions) while preserving the original verbatim quotation intact.
- *Reject with Rationale:* Discards an erroneous extraction and persists the rejection reason so subsequent syncs do not silently regenerate the same defect.
- *Record Dissent / Defer:* Attaches a signed competing interpretation or defers adjudication to a domain specialist without blocking publication of other papers.

Crucially, curation yields immediate *manuscript-drafting dividends* through *Guarded Citation Export*. Selecting any verified claim or Living Survey Table row emits a publication-ready LaTeX fragment whose phrasing automatically respects bound direction and epistemic state—rendering $d_"circ" <= 12$ with an explicit upper-bound caveat rather than $d_"circ" = 12$—paired with normalized BibTeX and an offline-verifiable release anchor. Reviewing a paper once permanently eliminates repetitive re-verification during writing.

== 6.3  High-Trust Agentic Research Over a Compact MCP Surface

A recurring anti-pattern in LLM tooling is exposing an unbounded proliferation of ad-hoc scripts, raw filesystem access, or one custom tool per document. Scaling to ten thousand manuscripts requires the opposite design: *corpus volume belongs in the indexed release, while the Model Context Protocol (MCP) tool surface remains small, stable, read-only, and strongly typed.*

QEC Graph serves every local AI research client (such as Claude Code, Codex, or OpenCode) over a pinned stdio JSON-RPC interface exposing eight purpose-built research tools alongside a generic two-tool (`search`/`fetch`) compatibility profile:

#booktabs-table(
  (28%, 72%),
  ("MCP Tool Group", "Role in the Agentic Research Loop"),
  caption: "Table 6.1 — The compact, stable read-only MCP surface pinned to one immutable release.",
  [`qec_list_papers`, `qec_status`],
  [Enumerate compact paper cards, registered versions, provenance tiers, extraction coverage, and parse diagnostics before issuing deep queries.],
  [`qec_query_codes`, `qec_query_performance`],
  [Execute exact hard filters over algebraic parameters, bound directions, check weights, circuits, noise instances, and decoders—enumerating all qualifying matches via pagination rather than approximate top-$k$.],
  [`qec_search`],
  [Hybrid BM25 lexical and optional hash-bound vector discovery with hard pre-ranking filters, overlap suppression, and transparent fallback to raw source when structured coverage is absent.],
  [`qec_fetch`, `qec_get_context`, `qec_trace`],
  [Read exact outlines, full source files, sections, or records; assemble purpose-aware Reading Units (`theorem`, `performance`, `construction`, `thought`); and traverse bounded typed relations excluding stale and unrequested candidate edges by default.],
)

#fig06-triage-and-mcp()

== 6.4  Budgets, Truncation Honesty & Absence Semantics

Unconstrained tool outputs overwhelm agent context windows; silent truncation quietly amputates the final hypothesis of a theorem or the footnote qualifying a table. Every QEC Graph read call therefore enforces explicit *depth, node, result, and character budgets* under a strict honesty invariant:

#invariant-box(
  label-tag: "Invariant 6.1",
  title: "Refusal to Disguise Truncation as Completeness",
  [
    Every query and MCP response reports its pinned release identifier, provenance scope, active filter policy, and exact omission counts. If a caller's character budget is too small to return the complete root statement and its attached hypotheses without mutilation, the server returns an explicit budget-exhaustion error rather than silently clipping the text. An empty result always reports field coverage gaps and source-search fallback handles—never asserting nonexistence in the literature.
  ],
)

#case-study(
  anchor: "Anchor B",
  title: "An Honest Agentic Answer Under Incomplete Coverage",
  [
    Asked _"Which archived qLDPC papers certify $d_"circ" >= 12$ under circuit-level erasure noise?"_, an MCP agent pins release $R_(42)$, invokes `qec_query_codes` and `qec_query_performance` with hard filters, and returns an answer that distinguishes absence from proof: _"Zero reviewed records in release $R_(42)$ certify $d_"circ" >= 12$ under erasure noise. One Gross-code record (`paper@v1:tab1.tex:L42`) establishes only an upper bound ($d_"circ" <= 12$) under depolarizing noise; two unreviewed AI proposals and three raw source candidates match the keyword 'erasure' and are attached via fetch handles for direct inspection."_
  ],
)

#appendix-note[
  *Appendix B.4 & B.5* (triage workflows, guarded LaTeX export, and MCP client integration) · *Appendix K* (pinned stdio JSON-RPC `2025-06-18` protocol, output schemas, budgets, and `qec://` resource URIs).
]
