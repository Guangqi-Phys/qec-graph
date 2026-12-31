// Figure 3.1 — The Five-Graph Lattice and Shared Identity Spine
// Monochrome/duotone architectural schematic (auto-sized, zero overflow).

#import "../template/theme.typ": palette, fonts, small-kicker
#import "../template/components.typ": figure-frame

#let stratum(num, sym, name, nodes, boundary, trace-step) = block(
  width: 100%,
  fill: palette.wash,
  stroke: (left: 2pt + palette.slate, rest: 0.5pt + palette.rule),
  inset: (x: 8pt, y: 6pt),
)[
  #set par(justify: false, leading: 0.48em)
  #set text(hyphenate: false)
  #grid(
    columns: (106pt, 1fr, 118pt),
    column-gutter: 8pt,
    align: top,
    [
      #text(font: fonts.mono, size: 7.2pt, fill: palette.subtle)[#num · #sym] \
      #text(font: fonts.sans, size: 8.6pt, weight: "semibold", fill: palette.slate)[#name]
    ],
    [
      #text(font: fonts.serif, size: 8pt, fill: palette.ink)[#nodes] \
      #v(2pt)
      #text(font: fonts.serif, style: "italic", size: 7.5pt, fill: palette.muted)[#boundary]
    ],
    block(
      width: 100%,
      fill: palette.white,
      stroke: 0.45pt + palette.slate-muted,
      inset: (x: 5.5pt, y: 3.5pt),
    )[
      #text(font: fonts.mono, size: 6.9pt, fill: palette.slate)[#trace-step]
    ],
  )
]

#let v-link() = align(center)[
  #stack(
    dir: ttb,
    spacing: 0pt,
    line(start: (0pt, 0pt), end: (0pt, 7pt), stroke: 0.75pt + palette.slate),
    polygon(fill: palette.slate, (0pt, 0pt), (3.8pt, 0pt), (1.9pt, 3.8pt)),
  )
]

#let fig03-four-graph-lattice() = figure-frame(
  "3.1",
  "Five Graph Views over One Shared Release",
  [
    The right-hand trace follows an Anchor B question from scientific intuition to original TeX lines. The views share work and source-version identifiers, domain identities when resolved, and source coordinates.
  ],
  {
    set par(justify: false, leading: 0.48em)
    set text(hyphenate: false)
    table(
      columns: (1fr, 10pt, 34pt),
      inset: 0pt,
      stroke: none,
      align: (x, y) => if x == 2 { center + horizon } else { left + top },
      // FIVE STRATA STACKED
      stack(
        dir: ttb,
        spacing: 0pt,
        stratum(
          "V",
          [$cal(G)_T$],
          "ThoughtsGraph",
          "Nine research questions (problem, intuition, assumptions, verdict, open questions), cross-thought links.",
          "Boundary: author_explicit ≠ editorial_inference; never a proof edge.",
          "1. Locate intuition for erasure-biased gain (Q4, Q8)",
        ),
        v-link(),
        stratum(
          "IV",
          [$cal(G)_A$],
          "AlgebraGraph",
          "Reported distance, decoder, and circuit optimization methods.",
          "Retain source and implementation evidence.",
          "2. Inspect the reported BP+OSD method",
        ),
        v-link(),
        stratum(
          "III",
          [$cal(G)_D$],
          "DataGraph",
          "Code instances, noise models, and hardware with evidence across papers.",
          "Group by resolved entity identity.",
          "3. Read reported noise and hardware",
        ),
        v-link(),
        stratum(
          "II",
          [$cal(G)_L$],
          "LemmaGraph",
          "Explicit Theorem, Lemma, Corollary, and Conjecture declarations.",
          "Source locations are available without proof.",
          "4. Locate the headed distance result",
        ),
        v-link(),
        stratum(
          "I",
          [$cal(G)_S$],
          "SourceGraph",
          "Versioned work, multi-file TeX closure, sections, equations, tables, captions, bibliography, graded spans.",
          "Boundary: strict version pinning; raw SHA-256 bytes remain arbiter.",
          "5. Land on exact span paper@v2:sec4.tex:L188–204",
        ),
      ),
      [],
      // SHARED IDENTITY SPINE
      block(
        width: 34pt,
        height: 270pt,
        fill: palette.slate,
      )[
        #align(center + horizon)[
          #rotate(-90deg, reflow: true)[
            #text(font: fonts.sans, size: 7.4pt, weight: "semibold", fill: palette.white, tracking: 0.12em)[
              SHARED IDENTITY & PROVENANCE SPINE
            ]
          ]
        ]
      ],
    )
  }
)
