// Chapter 5: Thought Lineages & Counterfactual Assumption Stress-Testing (Frontier ②)

#import "../template/theme.typ": palette, fonts, small-kicker
#import "../template/layout.typ": chapter-opener
#import "../template/components.typ": invariant-box, case-study, counterexample-box, booktabs-table, appendix-note
#import "../figures/fig05-blast-radius.typ": fig05-blast-radius

#chapter-opener(
  part-label: "Part II · Knowledge Architecture",
  number: "5",
  title: "Thought Lineages & Counterfactual Assumption Stress-Testing",
  deck: "Single-paper summaries help a researcher read faster; longitudinal problem lineages and counterfactual dependency queries help a researcher ask questions worth spending a year solving.",
  id: "ch-discovery-engine",
)

== 5.1  From Passive Lookup to Structured Scientific Discovery

An indexing system that stops at per-paper summaries delivers only half its value. Experienced researchers rarely read papers solely to retrieve isolated facts; they read to map *where an entire subfield is stuck*, to test *whether an insight invented for one architecture transfers to another*, and to determine *which cherished theorems collapse when an idealized hardware assumption is removed*.

The current release provides source-grounded thoughts, explicit mathematical declarations, entities, and methods for manual comparison. This chapter proposes three cross-paper workflows: open-question lineages, cross-family analogy mining, and counterfactual assumption analysis.

== 5.2  Open-Question Lineages

In the proposed lineage workflow, a paper with a ThoughtsGraph record can contribute its authors' explicit open questions (Category 7) and its structured verdict relative to prior work (Category 6: `extends`, `strengthens`, `partially_resolves`, `contradicts`). Linked longitudinally across publication years through versioned `addresses_refs` and `extends_refs` edges, isolated per-paper remarks crystallize into a directed *Open-Question Lineage*.

Instead of guessing whether a famous bottleneck from 2022 remains open, a researcher queries its entire forward lineage: which subsequent manuscripts claimed to resolve it, what new auxiliary assumptions those resolutions introduced (such as additional routing ancillas or higher decoding latency), and what narrower residual open question survives today. Every link in the lineage retains its attribution (`author_explicit` vs. `editorial_inference`) and exact source coordinates, preventing retrospective rewriting of scientific history.

== 5.3  Cross-Family Method–Problem Analogy Discovery

Breakthroughs in quantum error correction frequently arise when a structural intuition from one family crosses into another—for instance, transplanting erasure-conversion decoding insights developed for dual-rail or neutral-atom surface codes onto high-rate qLDPC constructions, or adapting flag-qubit scheduling tricks from color codes to bivariate bicycle parity checks.

A proposed search could index Category 1 (*Problem*), Category 2 (*Motivation*), and Category 4 (*Core Intuition*) alongside DataGraph identities and AlgebraGraph methods to surface candidate cross-family pairings: techniques that overcame a specific structural obstacle in Family A paired against unresolved Category 7 bottlenecks in Family B. Crucially, to preserve epistemic hygiene, every system-surfaced analogy enters a strictly isolated *Research Question Card*—never a factual record:

#case-study(
  anchor: "Anchor B",
  title: "Anatomy of a Group-Meeting Research Question Card",
  [
    *1. Authorial Grounding:* Paper P4 (`Tier 1 Gold`, `sec3.tex:L94–112`) demonstrates that heralded erasure flags suppress short-cycle trapping sets in BP decoding on surface-code patches (`author_explicit`). Paper P1 (`sec6.tex:L218–230`) identifies weight-6 trapping sets as the dominant error-floor mechanism for BP+OSD on the `[[144, 12, 12]]` Gross code (`author_explicit`).

    *2. Candidate Cross-Paper Hypothesis (`speculation · unverified`):* Introducing partial erasure heralding ($R_e >= 0.4$) on data qubits participating in weight-6 check cycles of the Gross code may reduce BP+OSD post-processing order without sacrificing rate.

    *3. Explicit Falsification Criterion:* Simulate the registered Gross `.stim` circuit under matched circuit-level erasure + idle leakage; hypothesis is refuted if the logical error floor fails to improve by at least $3 times$ at $p = 10^(-3)$ or if ancilla overhead negates net qubit savings.

    *4. Next Primary Reads:* Exact spans for P4's erasure-channel calibration and P1's depth-6 schedule proof.
  ],
)

Separating *authorial grounding*, *speculative hypothesis*, and *falsification criteria* allows AI-assisted brainstorming to become genuinely creative without ever blurring speculation into literature fact.

== 5.4  Counterfactual Assumption Blast Radius

In mathematical physics and fault-tolerant architecture design, the most decisive scientific question is often counterfactual: _"If realistic hardware forces me to drop Assumption $A_0$—say, noiseless ancilla reset or arbitrary long-range qubit couplers—what exactly breaks across the literature?"_

#invariant-box(
  label-tag: "Invariant 5.1",
  title: "Soundness of Assumption Blast-Radius Traversal",
  [
    A proposed counterfactual workflow would start with a relaxed assumption $A_0$ and traverse reviewed dependencies and experimental records in the full graph at a pinned release $R_t$. It would distinguish four cases: (1) *Directly Invalidated* via active `depends_on_reviewed` edges; (2) *Experimentally Inapplicable* via bound noise or hardware conditions in the full experiment records; (3) *Audit Queue* reachable solely through `depends_on_declared` or `depends_on_candidate` edges; and (4) *Unaffected* results whose reviewed premise closure excludes $A_0$. Stale or unresolved edges are never silently omitted—they are reported explicitly as unverified blind spots.
  ],
)

#fig05-blast-radius()

Notice how Figure 5.1 Panel (b) prevents both over-rejection and over-confidence. Relaxing noiseless ancilla reset invalidates a specific depth-6 fault-tolerance theorem (Theorem 3.2) and marks a zero-reset-noise simulation curve (Experiment E14) inapplicable, while leaving purely algebraic code-distance bounds (Theorem 2.1) and realistic noisy-reset simulations (Experiment E22) visibly intact—and flagging unreviewed candidate dependencies (Corollary 4.1) for targeted human audit.

#appendix-note[
  *Appendix B.3* (constructing open-question lineages and assumption blast-radius queries) · *Appendix F* (ThoughtsGraph attribution and reviewed dependency semantics).
]
