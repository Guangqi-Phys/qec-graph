// Front Matter — Monograph Cover, Preface, Reader Routes & Notation

#import "../template/theme.typ": palette, fonts, sizes, small-kicker
#import "../template/layout.typ": meta, part-state, chapter-state
#import "../template/components.typ": booktabs-table

// ============================================================================
// PAGE 1 · COVER
// ============================================================================

#let cover-schematic() = {
  block(
    width: 100%,
    stroke: (top: 0.9pt + palette.rule-heavy, bottom: 0.9pt + palette.rule-heavy, left: none, right: none),
    inset: (y: 14pt, x: 0pt),
  )[
    #set par(justify: false, leading: 0.45em)
    #grid(
      columns: (1fr, 14pt, 28pt),
      align: horizon,
      stack(
        dir: ttb,
        spacing: 6pt,
        ..for item in (
          (idx: "V", name: "ThoughtsGraph", desc: "Nine research questions and source attribution"),
          (idx: "IV", name: "AlgebraGraph", desc: "Distance, decoding, and circuit optimization methods"),
          (idx: "III", name: "DataGraph", desc: "Code instances, noise models, and hardware grouped by entity identity"),
          (idx: "II", name: "LemmaGraph", desc: "Explicit theorems, lemmas, corollaries, and conjectures with source lines"),
          (idx: "I", name: "SourceGraph", desc: "Immutable raw bytes, graded provenance tiers, and version-locked spans"),
        ) {
          (
            block(
              width: 100%,
              fill: palette.wash,
              stroke: (left: 2pt + palette.slate, rest: 0.45pt + palette.rule),
              inset: (x: 9pt, y: 6pt),
            )[
              #grid(
                columns: (20pt, 96pt, 1fr),
                column-gutter: 6pt,
                align: horizon,
                text(font: fonts.mono, size: 8pt, fill: palette.subtle)[#item.idx],
                text(font: fonts.sans, size: 8.4pt, weight: "semibold", fill: palette.slate)[#item.name],
                text(font: fonts.serif, size: 8.8pt, fill: palette.secondary)[#item.desc],
              )
            ],
          )
        },
      ),
      [],
      block(
        width: 28pt,
        height: 138pt,
        fill: palette.slate,
      )[
        #align(center + horizon)[
          #rotate(-90deg, reflow: true)[
            #text(font: fonts.sans, size: 7.2pt, weight: "semibold", fill: palette.white, tracking: 0.14em)[IDENTITY SPINE]
          ]
        ]
      ],
    )
  ]
}

#v(18pt)
#block(width: 100%)[
  #line(length: 52pt, stroke: 2pt + palette.slate)
  #v(14pt)
  #small-kicker("User Guide & Architectural Reference", color: palette.slate)
  #v(16pt)
  #text(font: fonts.serif, size: 36pt, weight: "bold", fill: palette.ink, tracking: -0.015em)[#meta.book.title]
  #v(6pt)
  #text(font: fonts.serif, size: 17pt, fill: palette.slate)[#meta.book.subtitle]
  #v(14pt)
  #set par(justify: false, leading: 0.72em)
  #text(font: fonts.serif, style: "italic", size: 11.4pt, fill: palette.secondary)[#meta.book.tagline]
]

#v(28pt)
#cover-schematic()

#v(26pt)
#block(width: 100%)[
  #set par(justify: false, leading: 0.68em)
  #small-kicker("Contents Overview", color: palette.muted)
  #v(10pt)
  #grid(
    columns: (1fr, 1fr),
    column-gutter: 20pt,
    row-gutter: 12pt,
    [
      #text(font: fonts.sans, size: 9pt, weight: "semibold", fill: palette.ink)[Part I · Foundations (Ch. 1–2)] \
      #text(size: 9.3pt, fill: palette.secondary)[Epistemic failure modes of flattened retrieval and the seven architectural invariants.]
    ],
    [
      #text(font: fonts.sans, size: 9pt, weight: "semibold", fill: palette.ink)[Part II · Knowledge Architecture (Ch. 3–5)] \
      #text(size: 9.3pt, fill: palette.secondary)[Five graph views and designs for equivalence ledgers, living survey tables, and assumption analysis.]
    ],
    [
      #text(font: fonts.sans, size: 9pt, weight: "semibold", fill: palette.ink)[Part III · Craft, Verification & Community (Ch. 6–8)] \
      #text(size: 9.3pt, fill: palette.secondary)[Low-friction triage, bounded MCP agents, offline verification certificates, formal handoffs, and portable claim bundles.]
    ],
    [
      #text(font: fonts.sans, size: 9pt, weight: "semibold", fill: palette.ink)[Part IV · Beyond QEC (Ch. 9–10)] \
      #text(size: 9.3pt, fill: palette.secondary)[The Universal Epistemic Kernel and pluggable Domain Packs, cross-discipline transfer, and scientific acceptance.]
    ],
  )
]

#v(1fr)
#block(
  width: 100%,
  stroke: (top: 1pt + palette.rule-heavy, bottom: 0.5pt + palette.rule, left: none, right: none),
  inset: (y: 10pt),
)[
  #grid(
    columns: (1fr, 1fr, 1fr),
    column-gutter: 12pt,
    [
      #small-kicker("Edition", color: palette.subtle) \
      #v(2pt)
      #text(font: fonts.sans, size: 8.6pt, weight: "medium", fill: palette.ink)[#meta.book.edition]
    ],
    [
      #small-kicker("Date", color: palette.subtle) \
      #v(2pt)
      #text(font: fonts.sans, size: 8.6pt, weight: "medium", fill: palette.slate)[#meta.book.date]
    ],
    [
      #small-kicker("License", color: palette.subtle) \
      #v(2pt)
      #text(font: fonts.sans, size: 8.6pt, weight: "medium", fill: palette.ink)[#meta.book.license]
    ],
  )
  #v(8pt)
  #line(length: 100%, stroke: 0.35pt + palette.rule-light)
  #v(5pt)
  #text(font: fonts.sans, size: 7.8pt, fill: palette.muted)[
    #meta.book.repository #h(1fr) QEC Graph Project
  ]
]

// ============================================================================
// PAGE 2 · PREFACE & READER ORIENTATION
// ============================================================================
#part-state.update("Front Matter")
#chapter-state.update("Preface")
#pagebreak()

#v(6pt)
#small-kicker("Preface", color: palette.slate)
#v(4pt)
#text(font: fonts.serif, size: 20pt, weight: "bold", fill: palette.ink)[How to Read This Guide]
#v(4pt)
#line(length: 100%, stroke: 0.9pt + palette.slate)
#v(10pt)

Scientific literature is authored for human peers, archived largely as LaTeX source or typeset PDF, and increasingly mediated by language models that collapse mathematical quantifiers, experimental parameters, and revision lineage into plausible prose. _QEC Graph_ is an architectural response to that collapse. Rather than treating quantum error correction (QEC) papers as unstructured text corpora, it models literature as a provenance-preserving, versioned, and falsifiable network of sources, formal statements, physical models, numerical regimes, and research questions.

This guide is organized into two complementary volumes:

- *Main (Chapters 1–10)* develops the epistemic philosophy, relational abstractions, verification architecture, and research workflows of QEC Graph. Command-line flags, configuration syntax, and formal JSON schemas are placed in the Appendices so the architectural exposition remains continuous and self-contained.
- *Appendices (A–N)* supply operational playbooks, workspace administration procedures, formal data schemas, compile-first preparation boundaries, offline verification runner protocols, MCP interface specifications, cross-domain developer guides, and release evaluation ledgers.

== Reader Routes

#booktabs-table(
  (24%, 30%, 46%),
  ("Audience", "Recommended Path", "Primary Focus"),
  [*QEC Theorist or Experimentalist*],
  [Chapters 1–6, then Appendices A & B],
  [Moving from raw arXiv packages and hardware plots to guarded citations, living cross-paper comparison tables, open-question lineages, and bounded MCP sessions.],
  [*Research-Group Maintainer*],
  [Chapters 2, 6–8, then Appendices C, D, H & M],
  [Single-writer transactions, review-hash staleness propagation, copyright-safe `.qecbundle` collaboration, offline verification runners, and scientific acceptance gates.],
  [*Systems Builder in Another Discipline*],
  [Chapters 1–3, 9–10, then Appendix L],
  [The separation between the Universal Epistemic Kernel and pluggable Domain Packs, illustrated through optimization, cryptography, ML, and computational materials.],
)

#pagebreak()
== Two Interwoven Case Threads

Throughout Chapters 1–10, abstract invariants are examined through two continuous QEC scenarios:

- *Anchor A (Foundational Entry · Ch. 1, 2, 9):* _"Can we write $d = 5$ in this survey row?"_ Contrasts an exact topological distance proof ($d = L$ for the $L times L$ periodic toric code) against an existential upper-bound witness ($d <= 5$ from a heuristic weight-5 logical Pauli operator), exposing how dropping a single boundary assumption or quantifier invalidates a claim.
- *Anchor B (Research-Frontier Thread · Ch. 3–8):* A comparative study of high-rate qLDPC constructions—anchored by the `[[144, 12, 12]]` Bivariate Bicycle (_Gross_) code family—against rotated surface codes under circuit-level biased and erasure noise, integrating arXiv LaTeX theory papers, a PDF-only hardware paper, runnable parity-check and Stim assets, an arXiv `v1 -> v2` revision, and inter-laboratory review dissent.

== Notation & Architectural Conventions

The following mathematical and architectural symbols appear consistently across all chapters and figures.

#booktabs-table(
  (22%, 78%),
  ("Symbol / Term", "Meaning Throughout This Guide"),
  [$cal(P)_n, cal(S), N(cal(S))$],
  [The $n$-qubit Pauli group, an abelian stabilizer subgroup ($-I in.not cal(S)$), and its normalizer in $cal(P)_n$.],
  [$H_X, H_Z$],
  [Binary CSS parity-check matrices satisfying $H_X H_Z^T = 0 mod 2$; distinct generator presentations spanning the same stabilizer group $cal(S)$ remain separate entities.],
  [$d_"code", d_"circ"$],
  [Algebraic code distance $min {"wt"(P) : P in N(cal(S)) without cal(S)}$ versus schedule-dependent circuit-level fault distance ($d_"circ" <= d_"code"$).],
  [$epsilon_L, P_L (d)$],
  [Logical error rate per syndrome extraction round versus cumulative logical error probability over a $d$-round quantum memory block.],
  [$[s, e) subset NN$],
  [Half-open Unicode codepoint interval over a verified UTF-8 source file, paired with 1-based inclusive line numbers and raw-byte SHA-256 identity.],
  [$tau_1 succ tau_2 succ tau_3$],
  [Ordered graded provenance tiers: Tier 1 (Gold, compile-first LaTeX), Tier 2 (Silver, publisher XML/JATS or calibrated digitized figures), Tier 3 (Bronze, PDF page anchor).],
  [$R_t, pi_"human"$],
  [An atomic immutable machine release $R_t$ pinned for the duration of a read session, and the strictly unidirectional human-view projection $pi_"human": R_t -> "human/"$.],
  [$cal(G)_S, cal(G)_L, cal(G)_D, cal(G)_A, cal(G)_T$],
  [The five graph views share one release: SourceGraph, LemmaGraph, DataGraph, AlgebraGraph, and ThoughtsGraph.],
)
