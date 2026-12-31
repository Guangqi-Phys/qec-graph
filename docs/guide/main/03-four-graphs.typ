// Chapter 3: Five Graph Views on One Identity Backbone

#import "../template/theme.typ": palette, fonts, small-kicker
#import "../template/layout.typ": chapter-opener
#import "../template/components.typ": invariant-box, case-study, counterexample-box, booktabs-table, appendix-note
#import "../figures/fig03-four-graph-lattice.typ": fig03-four-graph-lattice

#chapter-opener(
  part-label: "Part II · Knowledge Architecture",
  number: "3",
  title: "Five Graph Views on One Identity Backbone",
  deck: "A single flat knowledge graph blurs bibliographic citation with logical dependence and textual co-occurrence with experimental binding. QEC Graph separates one immutable archive into five graph views anchored to a shared identity spine.",
  id: "ch-four-graphs",
)

== 3.1  Why One Flat Graph Collapses Scientific Meaning

Conventional knowledge-graph pipelines extract entities and edges into a single homogeneous store of triples. In scientific literature, that homogeneity rapidly induces semantic corruption: a proof paragraph that cites a background paper in passing acquires the same structural relation as a lemma required for deductive soundness; a code name and a threshold number appearing in the same section become linked even when the threshold belongs to a baseline surface code used for comparison.

The five views of a pinned release are *SourceGraph* ($cal(G)_S$), *LemmaGraph* ($cal(G)_L$), *DataGraph* ($cal(G)_D$), *AlgebraGraph* ($cal(G)_A$), and *ThoughtsGraph* ($cal(G)_T$). They share work and source-version identifiers, domain identities where resolved, and exact source locations.

#case-study(
  anchor: "Anchor B",
  title: "Entering the Research-Frontier Thread",
  [
    Across Part II and Part III, our running frontier study examines a research group evaluating high-rate quantum LDPC codes—centered on the `[[144, 12, 12]]` Bivariate Bicycle (_Gross_) code and related hypergraph-product families—against rotated surface codes under circuit-level biased and erasure noise. A researcher can look up the code, noise, and hardware in $cal(G)_D$, inspect decoding and distance methods in $cal(G)_A$, locate an explicitly headed result in $cal(G)_L$, read the surrounding assumptions in $cal(G)_S$, and examine the authors' motivation in $cal(G)_T$.
  ],
)

== 3.2  SourceGraph ($cal(G)_S$) — Version-Locked Structure and Verbatim Provenance

*SourceGraph* answers the foundational provenance question: _Where exactly was this passage written, under what document structure, and in which revision?_ Its nodes represent versioned works, verified multi-file TeX `\input` closures, hierarchical sections, mathematical environments (definitions, theorems, proofs, equations), tables, figures, captions, and scoped bibliography entries.

Three strict contracts govern $cal(G)_S$:

1. *Strict Version Isolation:* Distinct revisions of a paper (such as `arXiv:2308.07915v1` and `v2`) remain separate immutable source trees. Requesting evidence from `v1` never silently substitutes text from `v2`; if the requested version is absent, the query reports the missing binding and lists available revisions explicitly.
2. *Active versus Inactive Source Fidelity:* Under compile-first TeX observation, inactive conditional branches and unexecuted tails after `\end{document}` are preserved in the raw archive yet explicitly flagged as inactive so they cannot contaminate active body prose or search indexes.
3. *Preserved Ambiguity:* Repeated `\label` keys within a manuscript or across scopes are never resolved by guessing an author's intent; all candidate targets remain preserved explicitly as `ambiguous` until disambiguated by exact identifier.

== 3.3  LemmaGraph ($cal(G)_L$) — Explicit Mathematical Declarations

The console's LemmaGraph and the per-snapshot `lemmagraph.json` export list statements explicitly headed *Theorem*, *Lemma*, *Corollary*, or *Conjecture* in the original body. This includes recognized theorem environments and supported hand-set headings. Each entry retains its source version, path, exact span, and line range. A declaration can appear without a proof. Inclusion makes no claim about mathematical validity.

Proofs, assumptions, definitions, equations, AI proposals, and ordinary references do not become LemmaGraph entries. Open the original statement and use SourceGraph or the full extraction graph for surrounding text, proof blocks, and available relationships. A `proof_of` edge identifies the intended statement. References, author-declared dependencies, and reviewed dependencies have distinct meanings.

== 3.4  DataGraph ($cal(G)_D$) — Codes, Noise Models, and Hardware

DataGraph groups code instances, noise models, and hardware across papers where they share a resolved entity identity. The group retains the source evidence for its individual mentions. An unresolved mention can still point to its original text. Shared parameters such as `[[n,k,d]]` alone do not establish code identity.

The full research records retain associated check matrices, circuits, experiments, and performance points. A table parameter extracted from TeX starts as a literal mention. When comparing performance, inspect the source for the metric, decoder, circuit, and noise conditions.

== 3.5  AlgebraGraph ($cal(G)_A$) — Distance, Decoding, and Circuit Optimization

AlgebraGraph organizes reported distance, decoder, and circuit-optimization methods. Each reported method has source evidence, and available implementation evidence distinguishes author listings or references from independent reproductions and agent proposals. Evidence for a method or a witness does not establish a distance lower bound.

== 3.6  ThoughtsGraph ($cal(G)_T$) — Scientific Intent and the Nine Questions

Equations and threshold curves rarely explain _why_ a construction was invented, _what geometric intuition_ unlocked it, or _what stubborn obstacle_ remains unsolved. *ThoughtsGraph* captures structured scientific reasoning through nine canonical questions per paper:

#booktabs-table(
  (26%, 74%),
  ("Category", "Research Question Preserved in " + [$cal(G)_T$]),
  caption: "Table 3.1 — The nine-question taxonomy of ThoughtsGraph.",
  [*1. Problem*], [What specific scientific or engineering obstacle do the authors seek to overcome?],
  [*2. Motivation*], [Why is this obstacle significant relative to prior architectures or scaling bottlenecks?],
  [*3. Approach & Outcome*], [What method did they construct, did it solve the problem, and under what caveats?],
  [*4. Core Intuition*], [What geometric, algebraic, or physical insight makes the solution work?],
  [*5. Key Assumptions*], [Which explicit or structural assumptions (noise, connectivity, decoding latency) are essential?],
  [*6. Verdict vs. Prior Work*], [What is the net conclusion—does it extend, strengthen, narrow, or overturn earlier results?],
  [*7. Open Questions*], [Which problems remain unresolved, and what follow-up questions arise naturally?],
  [*8. Counter-Intuitive Findings*], [What surprising, anomalous, or non-obvious behavior emerged in proof or simulation?],
  [*9. Side Results*], [What secondary techniques, lemmas, or observations lie off the main path yet merit reuse?],
)

Every `research_thought` record enforces strict attribution: `author_explicit` requires the statement and verbatim quotation to match identically at a registered source span, whereas `editorial_inference` marks structured synthesis or AI-assisted distillation (quarantined as `proposed` until reviewed). Cross-thought relations (`addresses`, `motivated_by`, `extends`, `contradicts`) connect ideas across papers without ever impersonating proof dependencies in the full graph.

== 3.7  Following Evidence Across the Five Views

In Anchor B, a finding about erasure-biased gains in ThoughtsGraph can lead to the reported code and noise model in DataGraph, the reported decoder and distance methods in AlgebraGraph, and an explicitly headed distance result in LemmaGraph. Open the original TeX in SourceGraph to read the assumptions and the caption qualifying the plot.

#fig03-four-graph-lattice()

#appendix-note[
  *Appendix B.1 & B.3* (theorem verification and nine-question literature workflows) · *Appendix F* (complete entity schemas, relation edge contracts, and check-weight conventions).
]
