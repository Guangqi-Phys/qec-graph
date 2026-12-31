// Chapter 10: Architectural Boundaries, Scientific Usability & Companion Appendices

#import "../template/theme.typ": palette, fonts, small-kicker
#import "../template/layout.typ": chapter-opener
#import "../template/components.typ": invariant-box, case-study, counterexample-box, booktabs-table

#chapter-opener(
  part-label: "Part IV · Beyond QEC",
  number: "10",
  title: "Architectural Boundaries, Scientific Usability & Companion Appendices",
  short-title: "Boundaries, Usability & Appendices",
  deck: "Trustworthy scientific software earns credibility as much through what it refuses to claim as through what it computes. This closing chapter fixes the system's anti-scope, defines the empirical bar separating implementation from usability, and opens the gateway to the operational and technical Appendices.",
  id: "ch-boundaries-and-gateway",
)

== 10.1  The Anti-Scope Manifesto

Clear negative boundaries protect a knowledge system from feature creep that quietly erodes epistemic integrity. QEC Graph explicitly refuses to become any of the following six instruments:

1. *Not a General TeX Engine or Universal Source Repairer:* Native TeX runs strictly as an isolated observational oracle; malformed manuscripts remain transparently marked `partial` rather than silently patched by heuristics or AI rewrites.
2. *Not an Autonomous Theorem Prover or Large-Code Distance Solver:* Offline verification runners emit scoped certificates over registered assets; they do not claim to decide general NP-hard distance lower bounds or replace mathematical proof.
3. *Not a Substitute for Reading Primary Papers:* Every Reading Unit, nine-question note, and Living Survey Table is engineered to accelerate critical reading and return the researcher straight to exact original passages—never to insulate the reader from primary sources.
4. *Not an Unguarded Benchmark Leaderboard:* Any cross-paper ranking that hides differing noise channels, idle/loss assumptions, decoder releases, or metric denominators violates the core ontology and is rejected by Comparability Guards.
5. *Not a Distributed Mutable Wiki:* Local single-writer immutability and copyright-safe federated claim patches preserve accountability; anonymous unversioned edits over shared mutable state are out of scope.
6. *Not a Silent Auto-Promoter of AI Output:* No improvement in language-model capability removes the boundary between quarantined `proposed` extractions and hash-bound human or computational verification.

== 10.2  Implemented Is Not Usable

In scientific tooling, passing unit tests and synthetic regressions establishes only that software mechanics execute without crashing (*Implemented*). It never establishes that the tool improves real research accuracy (*Usable*).

#invariant-box(
  label-tag: "Invariant 10.1",
  title: "Empirical Scientific Acceptance Discipline",
  [
    Scientific usability is evaluated exclusively on fixed, immutable releases over real manuscripts and independently authored natural research questions—comparing (A) direct paper reading, (B) verbatim source search plus reading, and (C) full QEC Graph structured queries, task contexts, and Living Survey Tables under identical corpora and budgets. Acceptance demands 100% verbatim source fidelity, zero private-note leakage, zero silent promotion of AI proposals, explicit rejection of bound inversions, and blind expert precision/recall audits whose targets are frozen *prior* to evaluation tuning.
  ],
)

Returning full circle to the opening question of Chapter 1: when a collaborator points to a row in your review table and asks _"Why does this row say distance 5?"_, QEC Graph replaces an informal file attachment with a complete, inspectable artifact—naming the exact code and check-matrix presentation, binding the periodic boundary condition, certifying the exact bound direction (`=` versus `<=`), verifying the exact manuscript revision and provenance tier, exposing any computed matrix certificate or formal proof audit, and carrying a reproducible anchor another laboratory can verify offline.

== 10.3  Gateway to the Companion Appendices

The preceding ten chapters establish the conceptual and architectural foundation. Every concrete command, file format, formal schema, verification runner protocol, and release evaluation ledger lives in the four-volume Appendices summarized below.

#booktabs-table(
  (14%, 34%, 52%),
  ("Appendix", "Title", "Operational & Technical Scope"),
  caption: "Table 10.1 — Master navigation from Main chapters to Companion Appendices A–N.",
  [*Vol. I · A*], [Offline Five-Minute Quickstart], [End-to-end walkthrough from archive ingestion to guarded Anchor A citation without API keys.],
  [*Vol. I · B*], [Researcher Task Playbooks], [Recipes for theorem verification, living comparison tables, nine-question reviews, triage, and MCP clients.],
  [*Vol. I · C*], [Workspace Operations & Recovery], [Installation, `qecgraph.toml`, AI budgets, strict read-only isolation, and symptom-indexed troubleshooting.],
  [*Vol. II · D*], [Transactions & Immutable Releases], [Claim–archive–stage–validate–publish–consume protocol, POSIX locks, crash recovery, and scale planning.],
  [*Vol. II · E*], [Source Prep & Graded Provenance], [UTF-8 spans, sandboxed native TeX observation, conditional guards, Harvmac, and Silver/Bronze specs.],
  [*Vol. II · F*], [QEC Ontology & Evidence Algebra], [Confusable-pair glossary, edge state machine, comparability axioms, and equivalence transport contracts.],
  [*Vol. II · G*], [AI Orchestration & Security], [Versioned extraction skills, multi-file slicing, quotation checks, and untrusted-data isolation.],
  [*Vol. II · H*], [Runners, Formal Handoff & Bundles], [Offline `.alist`/`.stim` verifier spec, four-track Lean handoff schema, and `.qecbundle` wire format.],
  [*Vol. III · I*], [Canonical JSON Schemas], [Authoritative packaged schemas (`research`, `graph`, `registry`, `prepared`, `ai.proposal`, `.qecbundle`).],
  [*Vol. III · J*], [Complete CLI & Exit-Code Reference], [Command tree, global options, machine JSON envelopes, progress events, and error codes.],
  [*Vol. III · K*], [MCP Protocol & Tool Reference], [Pinned stdio JSON-RPC `2025-06-18`, eight research tools, compatible `search`/`fetch`, budgets, and URIs.],
  [*Vol. IV · L*], [Domain Pack Developer Guide], [Kernel interface bus, step-by-step *Build Your Own X-Graph* guide, and Optimization reference pack.],
  [*Vol. IV · M*], [Verification & Release Matrix], [Controlled A/B/C evaluation protocol, blind human QA criteria, and release-by-release capability ledger.],
  [*Vol. IV · N*], [ADRs, Attributions & Indexes], [Architecture decision records, third-party attributions, master glossary, error index, and subject index.],
)
