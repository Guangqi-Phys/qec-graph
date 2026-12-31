// Chapter 7: Executable Verification Contracts & Formal Horizons (Frontier ④)

#import "../template/theme.typ": palette, fonts, small-kicker
#import "../template/layout.typ": chapter-opener
#import "../template/components.typ": invariant-box, case-study, counterexample-box, booktabs-table, appendix-note
#import "../figures/fig07-evidence-ladder.typ": fig07-evidence-ladder

#chapter-opener(
  part-label: "Part III · Craft & Community",
  number: "7",
  title: "Executable Verification Contracts & Formal Horizons",
  short-title: "Executable Contracts & Formal Horizons",
  deck: "Textual provenance proves what an author claimed; independent computation and machine-checked proof determine whether the claimed object satisfies its algebraic and logical invariants. This chapter describes a proposed offline verification workflow over registered assets.",
  id: "ch-executable-and-formal",
)

== 7.1  Non-Executing Reads, Verifiable Offline Writes

A cardinal security rule of QEC Graph is that *read interfaces never execute untrusted code*: neither CLI queries nor MCP servers invoke TeX, Python scripts from supplementary archives, circuit simulators, or theorem provers at query time. Yet stopping permanently at `source_reported` prose leaves a decisive gap in a discipline as computational and mathematical as quantum error correction, where manuscripts routinely distribute parity-check matrices (`.alist`, `.mtx`), Stim syndrome circuits (`.stim`), Sinter CSV logs, and formal proof repositories.

The proposed *Asset-Backed Verification Contracts* would run on the offline write side. Registered assets in `machine/assets/` carry content hashes and may be bound to research records such as `check_matrix`, `syndrome_measurement_circuit`, and `experiment`. A dedicated verifier would read registered assets and publish its evidence with exact input and runner versions. The checks in Table 7.1 describe the workflow design.

== 7.2  Computed Certificates Alongside Author Claims

Offline verification obeys a strict non-destructive rule: *computed evidence augments authorial provenance; it never edits or erases what the original paper reported.* When an independent runner evaluates a registered asset, both envelopes persist side by side in the same release.

#booktabs-table(
  (26%, 35%, 39%),
  ("Asset Class", "Deterministic Offline Checks", "Emitted Evidence Envelope"),
  caption: "Table 7.1 — Representative offline verification contracts for registered QEC assets.",
  [Parity-check matrices (`.alist`, `.mtx`)],
  [Symplectic / CSS orthogonality ($H_X H_Z^T = 0 mod 2$), exact rank $n - k$, sector check-weight histograms (with Pauli $Y$ contributing weight 1), and Tanner-graph girth.],
  [`computed_exact` bound to exact matrix SHA-256, runner version, and execution environment metadata.],
  [Syndrome circuits (`.stim`)],
  [Detector determinism check under noiseless execution, detector error model (DEM) generation, exact circuit depth under explicit counting definition, and distance upper-bound witnesses.],
  [`computed_exact` (structural) and `certificate_checked` (when paired with an independently verifiable distance or SAT/ILP proof certificate).],
  [Simulation datasets (Sinter / CSV)],
  [Shot-count consistency, binomial/Wilson uncertainty verification, discard-rate audit, and schema binding to noise instance and decoder release.],
  [`computed_exact` statistical audit envelope alongside paper-reported `performance_data_point` rows.],
)

#case-study(
  anchor: "Anchor B",
  title: "Catching a Prose-versus-Matrix Discrepancy Without Rewriting History",
  [
    Suppose an arXiv manuscript's summary table describes a truncated qLDPC variant as having _"uniform check weight 6,"_ while its companion `.alist` matrix file contains boundary stabilizers of weight 3 alongside bulk stabilizers of weight 6. Running the offline matrix verifier records the exact histogram `{3: 12, 6: 132}` under `computed_exact` while retaining the authors' verbatim table sentence under `source_reported`—and automatically flags an explicit `prose_asset_discrepancy` diagnostic so downstream hardware-scheduling studies do not inherit an erroneous uniformity assumption.
  ],
)

#fig07-evidence-ladder()

== 7.3  The Formalization Horizon: Preparing the Bridge to Proof Assistants

Looking further ahead, interactive theorem provers such as Lean offer the ultimate evidentiary tier for mathematical results in quantum error correction—certifying homological distance lower bounds, stabilizer algebra lemmas, and fault-tolerance threshold theorems against a minimal trusted kernel. Yet early attempts to link literature databases with proof assistants fail whenever they collapse formalization into a single binary badge (`\leanok` or "builds cleanly").

#invariant-box(
  label-tag: "Invariant 7.1",
  title: "Four Orthogonal Tracks for Formal Proof Evidence",
  [
    Neither a `\leanok` macro in LaTeX, nor a passing `lake build`, nor the absence of `sorry` individually establishes that a paper's theorem has been machine-proved. The proposed formalization audit is factored into four independently audited tracks:
    1. *Semantic Statement Alignment:* an explicit human-audited mapping connecting the verbatim TeX source block, the normalized research claim (preserving all quantifiers and hypotheses), and the exact formal type signature—preventing silent theorem weakening;
    2. *Build & Toolchain Provenance:* exact proof-assistant version, library commit hash (e.g., `mathlib`), container digest, and reproducible build log;
    3. *Proof Completeness:* verified absence of `sorry`, `admit`, or incomplete proof obligations in the target declaration and its dependencies;
    4. *Transitive Axiom & Native-Computation Audit:* mechanical inspection of the target declaration's full transitive axiom closure (verifying that no custom axiom, unverified oracle, or unchecked native computation entered the trust base).
  ],
)

LemmaGraph locates verbatim declarations for a future formalization. Normalizing hypotheses and quantifiers, reviewing proof dependencies, and auditing alignment with the formal type require separate evidence. A revision to the source calls for re-auditing any formal alignment bound to changed evidence.

#appendix-note[
  *Appendix H* (offline verification runner specification, asset hash contracts, and the four-track formalization handoff schema) · *Appendix F* (layered epistemic status taxonomy).
]
