// Chapter 1: The Epistemic Crisis of AI-Era Literature
// Natural book flow (no artificial mid-chapter slide breaks), genuine QEC mathematical & systems depth.

#import "../template/theme.typ": palette, fonts, small-kicker
#import "../template/layout.typ": chapter-opener
#import "../template/components.typ": invariant-box, case-study, counterexample-box, booktabs-table, appendix-note
#import "../figures/fig01-flattening-vs-stack.typ": fig01-flattening-vs-stack

#chapter-opener(
  part-label: "Part I · Foundations",
  number: "1",
  title: "The Epistemic Crisis of AI-Era Literature",
  deck: "Handing a colleague a PDF transfers a file, not a defensible judgment. When scientific papers are flattened into unanchored text chunks, the quantifiers, experimental regimes, and revision boundaries that sustain truth are the first artifacts destroyed.",
  id: "ch-epistemic-crisis",
)

== 1.1  The Evidentiary Asymmetry of a Single Parameter

Halfway through drafting a review of fault-tolerant quantum memory architectures, a collaborator points to one cell of a comparison table and asks: _"Why does this row say distance 5?"_

Forwarding the source PDF takes seconds. Handing over a scientific judgment that another researcher can safely cite, challenge, or extend requires far more. Behind a single integer in a QEC table sit five coupled commitments: the exact identity of the stabilizer code, the specific parity-check matrix presentation and boundary geometry, the metric being measured (algebraic code distance versus circuit-level fault distance), the logical direction of the supporting evidence (exact equality, lower bound, or upper bound), and the exact manuscript revision in which the argument appeared.

Formally, let $cal(P)_n$ denote the $n$-qubit Pauli group and let $cal(S) subset.eq cal(P)_n$ be an abelian stabilizer subgroup with $-I in.not cal(S)$, encoding $k = n - "rank"(cal(S))$ logical qubits in the simultaneous $+1$ eigenspace of $cal(S)$. Writing $N(cal(S))$ for the normalizer of $cal(S)$ in $cal(P)_n$, the _code distance_ is defined by

$ d_"code" = min { "wt"(P) : P in N(cal(S)) without cal(S) }, $

where $"wt"(P)$ counts the qubits on which $P$ acts nontrivially.#footnote[For CSS codes specified by binary parity-check matrices $H_X, H_Z$ satisfying $H_X H_Z^T = 0 mod 2$, distance decomposes into sector-specific bounds $d_X = min {"wt"(v) : v in ker(H_Z) without "rowspan"(H_X)}$ and $d_Z = min {"wt"(v) : v in ker(H_X) without "rowspan"(H_Z)}$, with $d_"code" = min(d_X, d_Z)$. In biased-noise studies, reporting $d_X$ and $d_Z$ separately is essential.]

This definition conceals a severe computational and logical asymmetry:

1. *Upper bounds are existential ($exists$).* Exhibiting a single operator $P in N(cal(S)) without cal(S)$ with $"wt"(P) = w$ suffices to prove $d_"code" <= w$. Checking membership in $N(cal(S)) without cal(S)$ reduces to linear algebra over $FF_2$ in polynomial time.
2. *Lower bounds are universal ($forall$).* Certifying $d_"code" >= w$ requires ruling out _every_ nontrivial logical operator of weight strictly less than $w$—a problem that is NP-hard (and coNP-complete in its decision form) for general stabilizer and classical linear codes. It demands either an analytical proof (e.g., via homology or algebraic geometry), an exhaustive branch-and-bound / integer-linear-program certificate, or an exact enumeration on small block lengths.
3. *Circuit distance is strictly schedule-dependent.* In fault-tolerant operation, the relevant quantity is the _circuit-level fault distance_ $d_"circ"$: the minimum number of elementary circuit faults in the detector error model (DEM) that trigger a trivial detector syndrome while flipping a logical observable. Because mid-circuit hook errors propagate across multi-qubit gates, poorly ordered syndrome extraction schedules routinely satisfy $d_"circ" < d_"code"$.

#case-study(
  anchor: "Anchor A",
  title: "Proved Topological Equality vs. Existential Witness",
  [
    Consider two rows sitting side by side in a draft survey table:

    *Row 1 — Exact Theorem.* On a periodic $L times L$ square lattice embedded on a torus, nontrivial logical operators correspond to homologically nontrivial cycles of length at least $L$, establishing $d_"code" = L$ (Dennis, Kitaev, Landahl, and Preskill, _J. Math. Phys._ *43*, 4452 (2002), p. 4458). Instantiating that exact construction at $L = 5$ justifies writing $d_"code" = 5$, _provided_ the periodic boundary condition remains bound to the row. Omit the word _"torus"_—or silently substitute an open planar patch without specifying rough and smooth boundaries—and the cited theorem no longer covers the table entry.

    *Row 2 — Heuristic Upper Bound.* For a candidate high-rate qLDPC instance, a randomized BP+OSD or integer-programming search discovers a weight-5 nontrivial logical operator. That witness proves $d_"code" <= 5$, and nothing stronger. Transcribing the cell as `d = 5` fabricates a universal lower bound $d_"code" >= 5$ that has never been proved. An epistemically sound record stores `relation = upper_bound`, `value = 5`, `metric = code_distance`, and leaves `lower_bound = null (unreported)`.
  ],
)

An experienced theorist respects this asymmetry effortlessly when reading a single manuscript carefully. Yet once a literature review spans dozens of papers—or once a language model is tasked with indexing, querying, and comparing that corpus—this boundary is the very first casualty.

== 1.2  Five Structural Failure Modes of Flattened Retrieval

Current AI literature tools follow a uniform pipeline: ingest PDFs, extract linear text via OCR or layout heuristics, partition the stream into fixed-length token windows, embed each window into a dense vector space, and prompt a language model with the top-$k$ cosine neighbors. Designed for corporate documentation and general question answering, this _flattened RAG_ paradigm does not merely suffer from occasional stochastic hallucinations on scientific literature; it induces five systematic failure modes.

#booktabs-table(
  (21%, 34%, 45%),
  ("Failure Mode", "Mechanism in Flattened RAG", "Consequence for QEC Research"),
  caption: "Table 1.1 — Five structural epistemic failures of chunk-and-embed retrieval over scientific literature.",
  [*1. Bound & Quantifier Inversion*],
  [Top-$k$ retrieval isolates a sentence containing _"distance 5"_ while detaching the methods caveat or table footnote qualifying it as an upper bound.],
  [An existential witness ($d <= 5$) is reported as equality ($d = 5$). Hard filters for $d >= 5$ subsequently admit codes whose true distance may be smaller.],
  [*2. Entity & Presentation Conflation*],
  [Parameter tuples (`[[n, k, d]]`) or colloquial nicknames act as implicit join keys across chunks and across papers.],
  [Distinct constructions sharing `[[144, 12, 12]]`—or alternate parity-check matrices $(H_X, H_Z)$ spanning the same stabilizer group with different check weights and Tanner girths—collapse into a single fictitious entity.],
  [*3. Experimental Axis Erasure*],
  [Scalar performance metrics (thresholds, logical error rates) are extracted without binding the full simulation or hardware protocol.],
  [Code-capacity thresholds under depolarizing noise with MWPM are ranked directly against circuit-level thresholds under biased erasure noise with idle dephasing and BP+OSD, or per-round $epsilon_L$ is mixed with $d$-round $P_L (d)$.],
  [*4. Revision & Erratum Drift*],
  [Multiple arXiv submissions (`v1`, `v2`) or published errata coexist in the same unversioned index.],
  [A stronger claim narrowed or retracted in `v2` retains high lexical similarity and leaks into synthesized answers without disclosing version mismatch.],
  [*5. Private-Note Contamination*],
  [Personal Obsidian vaults, seminar drafts, and tentative critiques are indexed alongside published manuscripts to boost recall.],
  [An unverified personal hypothesis (_"hook errors may reduce $d_"circ"$ by two"_) is retrieved months later and attributed back to the source authors.],
)

#counterexample-box(
  label-tag: "Architectural Diagnosis",
  title: "Why Larger Context Windows and Better Embeddings Cannot Repair Flattening",
  [
    These five failures are not temporary artifacts of today's model weights. Even a model with an unbounded context window and flawless reasoning cannot determine from flattened prose whether an unmentioned idle-qubit error probability was set to $p_"idle" = 0$ or merely omitted from a table; cannot verify from nickname similarity whether two papers' check matrices are local-Clifford equivalent; and cannot enforce a provenance firewall that the storage substrate discarded prior to ingestion. *Scientific reliability in AI-assisted research is fundamentally a systems architecture and data-modeling problem, not a prompt-engineering problem.*
  ],
)

The same structural breakdown recurs whenever researchers attempt to move downstream from reading: compiling comparative survey tables, auditing whether a theorem's hypotheses survive hardware connectivity limits, verifying published parity-check matrices computationally, or preparing a theorem for formalization in a proof assistant. In each case, flat retrieval returns _fluent text_ where scientific work requires _typed, falsifiable structure_.

== 1.3  From Retrieval Chatbots to Epistemic Infrastructure

_QEC Graph_ rests on an opposing architectural thesis: *a scientific manuscript is not an undifferentiated stream of tokens; it is a versioned source artifact encoding layered claims whose validity is conditioned on explicit definitions, hypotheses, representations, and experimental regimes.*

Accordingly, QEC Graph replaces the chat-over-chunks abstraction with *epistemic infrastructure*—a local-first, provenance-preserving knowledge system in which the smallest shareable unit of scientific discourse is neither a PDF attachment nor an unanchored summary, but a *provenance-bound, revisioned, condition-scoped judgment*:

- *Exact Source Anchoring:* Every claim traces to immutable raw archive bytes via content hashes and half-open Unicode codepoint spans—or carries an explicit, non-erasable lower provenance tier when native LaTeX source is unavailable.
- *Orthogonal Evidence Layering:* Syntactic observation, author assertion, heuristic or AI proposal, hash-bound human review, deterministic computation over assets, and formal proof auditing occupy distinct layers rather than a single confidence score.
- *Strict Ontological Separation:* Algebraic code families, concrete instances, parity-check presentations, syndrome circuits, noise model instances, decoders, hardware specifications, and experimental runs retain separate identities and explicit revision bindings.
- *Visible Absence and Conflict:* Unknown parameters, unextracted fields, incomparable experimental axes, stale reviews, and rival interpretations remain explicitly represented and queryable rather than silently smoothed away.

#fig01-flattening-vs-stack()

The chapters that follow develop this instrument in full. Chapter 2 formalizes the seven architectural invariants that govern storage, provenance, evidence, and human–AI isolation. Part II unfolds the five graph views (Chapter 3), cross-paper entity alignment and living survey tables (Chapter 4), and cross-paper discovery via open-question lineages and assumption blast radius (Chapter 5). Part III addresses human curation craft, bounded MCP research sessions, executable verification certificates, formal proof-assistant handoffs, and copyright-safe federated collaboration (Chapters 6–8). Part IV extracts the domain-agnostic epistemic kernel so builders in optimization, cryptography, machine learning, and computational physical sciences can construct analogous systems (Chapters 9–10).

#appendix-note[
  *Appendix A* (offline walkthrough reproducing Anchor A's exact vs. upper-bound contrast) · *Appendix F* (formal entity ontology and bound-direction query semantics) · *Appendix M* (scientific acceptance methodology and evaluation harness).
]
