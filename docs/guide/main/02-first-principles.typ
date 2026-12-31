// Chapter 2: Seven Architectural Invariants
// Formal monograph treatment of QEC Graph's epistemic laws, with natural scholarly flow.

#import "../template/theme.typ": palette, fonts, small-kicker
#import "../template/layout.typ": chapter-opener
#import "../template/components.typ": (
  invariant-box, case-study, counterexample-box, tier-tag, booktabs-table, appendix-note,
)
#import "../figures/fig02-epistemic-firewall.typ": fig02-epistemic-firewall

#chapter-opener(
  part-label: "Part I · Foundations",
  number: "2",
  title: "Seven Architectural Invariants",
  deck: "Every storage contract, query predicate, and trust boundary in QEC Graph derives from seven interlocking invariants. Weakening any single invariant for convenience compromises the guarantees of the remaining six.",
  id: "ch-seven-invariants",
)

== 2.1  Invariant 1 — Source Supremacy & the Graded Provenance Lattice

In any scientific archive, the original source bytes published by the authors constitute the sole terminal ground truth. Whenever LaTeX source packages are distributed—as across the vast majority of theoretical QEC preprints on arXiv—converting the manuscript to PDF and attempting optical or heuristic layout reconstruction destroys the exact structure needed for rigorous indexing: user-defined macros, conditional compilation branches (`\ifdefined`, `\ifx`), multi-file `\input` closures, scoped bibliographies, and exact label–reference targets.

QEC Graph therefore adopts a *compile-first observational paradigm*. Original archive members are hashed with SHA-256 and preserved verbatim. An isolated, credential-free native TeX build serves strictly as an *observational oracle*: its recorder (`fls`), auxiliary (`aux`), and bibliography (`bbl`/`bcf`) traces establish which files, labels, citations, and conditional branches actually participated in the document, while every downstream quotation remains anchored to original UTF-8 bytes via half-open Unicode codepoint intervals $[s, e) subset NN$ and 1-based inclusive line coordinates. Rendered PDF text and SyncTeX hints are never substituted for verbatim source quotations.

At the same time, experimental quantum error correction does not live exclusively in public TeX archives. Landmark superconducting, trapped-ion, and neutral-atom demonstrations frequently appear in journals such as _Nature_ or _Science_ without distributed LaTeX trees, embedding critical logical error rate trajectories solely inside vector plots or supplementary PDF tables. Excluding such papers would sever theory from experiment; disguising OCR scrapes or digitized plot coordinates as raw LaTeX tables would falsify provenance.

#invariant-box(
  label-tag: "Invariant 2.1",
  title: "Graded Provenance and Monotonicity of Derived Fidelity",
  [
    Every source substrate is assigned an explicit fidelity tier drawn from the totally ordered lattice
    $ "Tier 1 (Gold)" succ "Tier 2 (Silver)" succ "Tier 3 (Bronze)". $
    Any derived claim, comparison-table entry, or aggregate judgment synthesized from operands at provenance tiers $tau_1, dots, tau_m$ inherits effective fidelity at most $min_i tau_i$. Lower-tier evidence is admitted openly so experimental literature remains first-class, but *provenance fidelity never upgrades silently under transformation or aggregation*.
  ],
)

#booktabs-table(
  (18%, 29%, 53%),
  ("Tier", "Authoritative Substrate", "Coordinate, Verification & Citation Contract"),
  caption: "Table 2.1 — The three-tier graded provenance contract.",
  [#tier-tag("Gold")],
  [Compile-first native LaTeX source package (`.tex`, `.bib`, `.bbl`)],
  [Content-addressed raw SHA-256 bytes, verified include and bibliography closures, exact Unicode spans $[s, e)$, and cryptographic quotation verification.],
  [#tier-tag("Silver")],
  [Publisher XML/JATS full text or audited digitized figure series],
  [Element-level structural anchors; plot-derived numerical points explicitly tagged `digitized_from_figure` with digitization method, axis calibration, and reading uncertainty.],
  [#tier-tag("Bronze")],
  [Bibliographic metadata + PDF page / bounding-box anchor],
  [Registered work and revision identity with page-level locators; full-span quotation explicitly marked unavailable until upgraded to a higher substrate.],
)

#case-study(
  anchor: "Anchor B",
  title: "Co-Indexing Theory Preprints and Experimental Hardware Reports",
  [
    In the proposed provenance-tier model for Anchor B, theoretical constructions of the `[[144, 12, 12]]` Bivariate Bicycle family (e.g., Bravyi et al., _Nature_ *627*, 778 (2024), via its arXiv TeX source) enter at *Tier 1 (Gold)* with byte-exact theorem and table spans. A companion experimental memory demonstration whose threshold curves exist only in published PDF figures would supply *Tier 2 (Silver)* evidence for calibrated digitized data points and *Tier 3 (Bronze)* prose anchors. A proposed comparison table would show their evidence levels alongside native TeX tables.
  ],
)

== 2.2  Invariant 2 — Orthogonal Epistemic Layering over Scalar Confidence

Conventional extraction pipelines summarize uncertainty with a single floating-point score $c in [0, 1]$. For scientific reasoning, scalar confidence is ill-typed: it collapses orthogonal questions—syntactic extraction fidelity, authorial assertion, human peer audit, deterministic numerical verification, and formal machine proof—into an uninterpretable heuristic number.

#invariant-box(
  label-tag: "Invariant 2.2",
  title: "Orthogonal Epistemic State Space",
  [
    Evidentiary status is never compressed into a scalar confidence score. Every claim, field assignment, and graph edge carries a typed epistemic state paired with explicit provenance; acquiring a stronger layer appends an independent evidence envelope rather than overwriting prior layers. Hard structured filters evaluate typed relational predicates over `(subject, metric, sector, relation, status, validity)`—never thresholds on a floating-point model score.
  ],
)

#booktabs-table(
  (26%, 35%, 39%),
  ("Epistemic State", "What This Layer Establishes", "What This Layer Does NOT Establish"),
  caption: "Table 2.2 — Orthogonal epistemic states maintained across claims, fields, and relations.",
  [`observed`],
  [Syntactic presence at an exact verified coordinate (e.g., a `\label`, theorem environment, or literal citation).],
  [Mathematical validity, logical proof dependency, or canonical cross-paper identity.],
  [`declared`],
  [An explicit statement asserted by the manuscript's authors (e.g., _"Theorem 2 establishes $d = L$"_).],
  [Independent verification, completeness of implicit hypotheses, or numerical reproducibility.],
  [`candidate` / `proposed`],
  [A deterministic heuristic match or schema- and quote-verified AI extraction awaiting human adjudication.],
  [Eligibility for verified comparison tables, hard distance lower-bound filters, or confirmed dependency chains.],
  [`reviewed`],
  [An explicit human judgment bound cryptographically to exact source, asset, and referenced-record hashes.],
  [Permanence under change: modifying any bound input automatically transitions the review to `stale`.],
  [`computed_exact`],
  [A deterministic offline computation over registered assets (e.g., verifying $H_X H_Z^T = 0 mod 2$ and exact check-weight histograms).],
  [Equivalence with an unverified prose statement if the paper's prose describes a different matrix.],
  [`certificate_checked`],
  [An independently checked mathematical or solver certificate (e.g., exact distance lower-bound proof certificate).],
  [Validity of the idealized noise or hardware model outside the certified algebraic/circuit regime.],
  [`formalized`],
  [Four decoupled tracks: semantic statement alignment, proof-assistant build, zero-`sorry` status, and transitive axiom audit.],
  [Automatic correspondence from a bare `\leanok` annotation or a successful build of a weakened theorem.],
)

To see this discipline in action, return to *Anchor A*: an AI extraction skill accurately quotes a paper's sentence _"Our search locates a weight-5 logical operator, giving $d = 5$."_ Verbatim quotation validation confirms the string is `observed` and `declared`, while the structured `distance_estimate` remains quarantined as `proposed`. During triage, a human reviewer recognizes that a single witness establishes only $d <= 5$, creates a hash-bound `reviewed` revision with `relation = upper_bound`, and leaves the authors' original sentence intact as immutable audit provenance.

== 2.3  Invariant 3 — Anti-Conflation Identity & Relational Separation

In quantum error correction, parameter equality does not imply object identity. Two distinct constructions can share the parameters `[[144, 12, 12]]`, and even two parity-check matrices $(H_X, H_Z)$ and $(H'_X, H'_Z)$ spanning the identical stabilizer subgroup $cal(S)$ can differ in generator weight, Tanner-graph girth, and circuit-level fault distance $d_"circ"$ once compiled into a syndrome extraction schedule.

#invariant-box(
  label-tag: "Invariant 2.3",
  title: "Non-Conflation of Identity, Content Hash, and Parameters",
  [
    Entity identity is an immutable, opaque identifier—never a content SHA-256 digest, never a filename, and never a parameter tuple `[[n, k, d]]`. Every scientific dimension that can vary independently occupies its own typed, revisioned entity:
    $ "Code Family" &arrow.l "Construction" arrow.l "Code Instance" \
      &arrow.l "Check Matrix" (H_X, H_Z) arrow.l "Syndrome Circuit" cal(E) arrow.l "Experiment" (cal(E), cal(N)(p), cal(D), mu). $
    Duplicate labels or colliding nicknames never resolve silently by first-match selection; ambiguity is returned explicitly and resolved via exact identifiers or typed cross-paper equivalence relations (Chapter 4).
  ],
)

The same discipline applies to experimental context: a channel template (`noise_model`) is distinct from a parameterized operating point (`noise_model_instance` specifying two-qubit, measurement, reset, idle, erasure, and leakage probabilities); an abstract decoding algorithm (`decoder`) is distinct from a specific software release and parameter tuple; a paper-reported `experiment` is distinct from a locally reproduced `execution_run`; and a physical `hardware_model` is never conflated with the CPU/GPU `execution_environment` of a Monte Carlo simulation.

== 2.4  Invariant 4 — Typed Open-World Absence & Non-Destructive Dissent

Software databases often coerce absent fields into sentinel defaults (`0`, `false`, or `[]`). In experimental physics, that coercion fabricates physical claims: encoding an unmentioned idle-qubit error rate as `0.0` asserts a noiseless idling assumption the authors never stated. Likewise, under the open-world assumption of an evolving corpus, an empty query result proves only that no qualifying record exists within the pinned release—never that no such code or theorem exists in the literature.

#invariant-box(
  label-tag: "Invariant 2.4",
  title: "Typed Absence and Multi-Claim Dissent Preservation",
  [
    Every missing attribute is encoded as `null` paired with an explicit absence taxonomy (`unreported`, `unextracted`, `inapplicable`, `parse_failed`, or `excluded_by_filter`). When two papers—or two independent reviewers—assert conflicting claims over the same domain object, the system forbids destructive last-write-wins overwrites: rival claims coexist explicitly as a condition-indexed, provenance-bound set.
  ],
)

== 2.5  Invariant 5 — Three-Granularity Co-Reading & the Golden Fallback

Flattened RAG fails both humans and language models by forcing archival persistence, pinpoint search, and deep comprehension onto a single text granularity. A short chunk maximizes retrieval precision yet amputates prerequisite definitions and global assumptions; a full-paper dump preserves definitions yet buries a decisive footnote under twenty pages of unrelated prose.

#booktabs-table(
  (20%, 27%, 53%),
  ("Granularity", "System Responsibility", "Canonical Representation"),
  caption: "Table 2.3 — Decoupling storage, retrieval, and reading granularities on one shared identity spine.",
  [*Storage Unit*],
  [Immutability, versioning, archival integrity & audit replay],
  [One versioned source package, one revisioned research record, or one content-addressed asset (matrix, circuit, certificate, or run log).],
  [*Retrieval Unit*],
  [High-precision localization across large corpora],
  [A paragraph, theorem block, table row group, figure caption, typed parameter record, or individual research thought.],
  [*Reading Unit*],
  [Context-complete comprehension for humans and agents],
  [The retrieved hit augmented automatically with prerequisite definitions, global hypotheses, experimental bindings, and caveats—with exact escalation to section or full source.],
)

Consider an Anchor B retrieval hit: _"The scheduled syndrome extraction circuit achieves a fault distance upper bound of 12."_ Before any agent or reviewer acts on that sentence, expanding it into a *Reading Unit* assembles six mandatory companions: (i) the enclosing paragraph and section hierarchy; (ii) the syndrome extraction circuit schedule and ancilla layout; (iii) the exact definition of fault distance and detector error model; (iv) the resolved noise model instance including idle and erasure channels; (v) the search algorithm, cutoff, and shot budget; and (vi) every caption or footnote qualifying the upper bound.

#invariant-box(
  label-tag: "Invariant 2.5",
  title: "The Golden Fallback Rule",
  [
    Structured fields provide exact filtering; verbatim source provides completeness. No schema can anticipate every novel construction in an active research frontier. Consequently, *verbatim source remains an unconditional, first-class query and reading path at all times*: whenever a structured filter returns zero matches or partial field coverage, the query layer discloses the exact coverage gap and routes directly to verbatim source search and section reading within the identical pinned release.
  ],
)

== 2.6  Invariant 6 — Single-Writer Immutability & the Epistemic Firewall

Active researchers rely on personal note environments (such as Obsidian) to record tentative critiques, half-proved ideas, and seminar sketches. Allowing those personal notes to flow bidirectionally into a shared or AI-queried research index destroys both workflows: personal thinking becomes constrained by rigid schemas, while speculative drafts contaminate authoritative literature.

#invariant-box(
  label-tag: "Invariant 2.6",
  title: "Atomic Immutable Releases and Unidirectional Human Projection",
  [
    Write authority belongs to a single-writer transaction that stages, validates, and atomically publishes an immutable release $R_t$ via pointer replacement (`machine/CURRENT`). Every CLI query, comparison view, and MCP session pins one release $R_t$ at startup and cannot observe mixed state from $R_(t+1)$. The human reading vault is strictly a deterministic, unidirectional projection $pi_"human": R_t -> "human/"$ satisfying $"Vault" inter "Inputs" = emptyset$; personal notes reside outside `human/` and remain structurally unreachable by every index and agent.
  ],
)

== 2.7  Invariant 7 — Data/Control Separation & Capability-Bounded Agents

Large language models serve QEC Graph on both sides of the release boundary—accelerating extraction on the write path and literature synthesis on the read path—subject to strict capability confinement:

1. *Strict Data/Control Isolation:* Archived paper bytes, TeX comments, bibliographies, and retrieved excerpts are permanently untrusted data. Neither extraction skills nor MCP responses may inherit instructions from source text.
2. *Quarantined AI Proposals:* Every model-assisted normalization plan, theorem/assumption extraction, parameter mention, or nine-question synthesis must pass schema validation and exact verbatim-quotation verification, yet enters the workspace permanently labeled `proposed`. Automated models cannot self-approve claims, refresh stale review hashes, or overwrite human records.
3. *Capability-Bounded Read-Only Agents:* External research agents operate exclusively through a small, stable read-only MCP surface pinned to one release $R_t$, bounded by explicit depth, node, and character budgets. Arbitrary filesystem paths, raw SQL, shell commands, and write operations are architecturally absent; when a response exceeds its budget, truncation or budget exhaustion is reported explicitly—never disguised as a complete theorem statement.

#fig02-epistemic-firewall()

== 2.8  Interdependence of the Seven Invariants

These seven invariants are mutually dependent rather than modular preferences. Violating Invariant 6 by ingesting personal notes corrupts Invariant 1 (source supremacy); collapsing check-matrix presentations into `[[n, k, d]]` (violating Invariant 3) invalidates offline computation certificates under Invariant 2; coercing missing noise parameters to zero (violating Invariant 4) turns Reading Units under Invariant 5 into authoritative traps.

#booktabs-table(
  (24%, 33%, 43%),
  ("Invariant", "Failure Mode If Relaxed", "Resolution on Anchor A (“d = 5?”)"),
  caption: "Table 2.4 — Interlocking guarantees of the seven architectural invariants.",
  [*1. Source Supremacy & Graded Provenance*],
  [OCR corrupts notation; digitized curves masquerade as native LaTeX tables.],
  [Toric proof binds to Tier 1 Gold span (p. 4458); any digitized hardware curve carries an explicit Tier 2 Silver tag.],
  [*2. Orthogonal Epistemic Layering*],
  [Extraction accuracy, author claim, and proved bound collapse into one scalar score.],
  [Weight-5 witness stays `observed` + `declared` and `reviewed` as `upper_bound`—never confused with `computed_exact` lower bound.],
  [*3. Anti-Conflation Identity*],
  [Distinct constructions or check matrices sharing `[[n,k,d]]` silently cross-inherit bounds.],
  [Periodic torus instance and open-boundary patch hold distinct IDs; dropping _"torus"_ breaks inheritance of $d = L$.],
  [*4. Typed Absence & Dissent*],
  [Omitted lower bounds default to equality; rival analyses erase prior evidence.],
  [Witness row stores `lower_bound = null (unreported)`; competing interpretations remain queryable side by side.],
  [*5. Three-Granularity + Golden Fallback*],
  [Short chunks amputate hypotheses; incomplete schemas yield silent false negatives.],
  [Hit _"distance 5"_ expands into a Reading Unit with boundary conditions and direct escalation to full source.],
  [*6. Immutable Release & Firewall*],
  [Private seminar drafts contaminate MCP citations; mid-session updates mix versions.],
  [Pinned release $R_t$ serves CLI, MCP, and one-way `human/` note; personal scratch notes remain unreachable.],
  [*7. Data/Control & Bounded Agents*],
  [Prompt injections hijack extraction; AI drafts self-promote; silent truncation drops caveats.],
  [AI draft enters quarantined as `proposed`; read-only MCP hard filter `d >= 5` excludes upper-bound-only rows explicitly.],
)

With these seven invariants fixed as non-negotiable foundations, Part II turns to the concrete knowledge architecture built upon them: decomposing scientific literature into five graph views on a shared release (Chapter 3), resolving cross-paper naming chaos into living survey tables (Chapter 4), and transforming archived literature into a discovery instrument for open-question lineages and assumption stress-testing (Chapter 5).

#appendix-note[
  *Appendix D* (single-writer transactions, locking, and atomic releases) · *Appendix E* (compile-first TeX observation and Silver/Bronze provenance specifications) · *Appendix F* (domain ontology and epistemic state machine) · *Appendix G* (AI skill contracts, quotation verification, and prompt-injection defenses).
]
