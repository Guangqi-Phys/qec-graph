// Figure 1.1 — Information Loss in Flattened RAG vs. Provenance-Preserving Epistemic Stack
// Restrained duotone technical schematic with auto-equalized column heights (no hardcoded height overflow).

#import "../template/theme.typ": palette, fonts, small-kicker
#import "../template/components.typ": figure-frame

#let v-arrow(color: palette.muted) = align(center)[
  #stack(
    dir: ttb,
    spacing: 0pt,
    line(start: (0pt, 0pt), end: (0pt, 8pt), stroke: 0.75pt + color),
    polygon(fill: color, (0pt, 0pt), (4pt, 0pt), (2pt, 4pt)),
  )
]

#let arch-box(num, title, detail, border: palette.rule-heavy, bg: palette.white, num-color: palette.slate) = block(
  width: 100%,
  fill: bg,
  stroke: 0.6pt + border,
  inset: (x: 7.5pt, y: 5pt),
)[
  #set par(justify: false, leading: 0.48em)
  #set text(hyphenate: false)
  #grid(
    columns: (auto, 1fr),
    column-gutter: 6pt,
    align: top,
    text(font: fonts.mono, size: 7.4pt, weight: "semibold", fill: num-color)[#num],
    [
      #text(font: fonts.sans, size: 8.1pt, weight: "semibold", fill: palette.ink)[#title]
      #if detail != "" [
        #linebreak()
        #text(font: fonts.serif, size: 7.8pt, fill: palette.secondary)[#detail]
      ]
    ],
  )
]

#let fig01-flattening-vs-stack() = figure-frame(
  "1.1",
  "Information Destruction in Flattened RAG versus Provenance-Preserving Epistemic Architecture",
  [
    Left: conventional retrieval pipelines discard TeX structure, quantifiers, boundary conditions, and revision identity before embedding, forcing the language model to synthesize unanchored prose. Right: QEC Graph retains immutable source bytes as the terminal arbiter and separates typed structure, layered epistemic states, and exact source coordinates throughout retrieval.
  ],
  {
    set par(justify: false, leading: 0.48em)
    set text(hyphenate: false)
    // Auto-equalized 2-panel table: Typst matches both panel heights automatically without fixed height overflow
    table(
      columns: (1fr, 14pt, 1.14fr),
      inset: (x, y) => if x == 1 { 0pt } else { 8.5pt },
      align: (x, y) => if x == 1 { center + horizon } else { left + top },
      fill: (x, y) => if x == 2 { palette.wash } else { palette.white },
      stroke: (x, y) => if x == 0 {
        (top: 1.5pt + palette.oxblood, rest: 0.45pt + palette.rule)
      } else if x == 2 {
        (top: 1.5pt + palette.slate, rest: 0.45pt + palette.rule)
      } else {
        none
      },
      // LEFT PANEL: LOSSY FLATTENING PIPELINE
      [
        #small-kicker("(a) Lossy Flattened RAG Pipeline", color: palette.oxblood)
        #v(6pt)
        #arch-box("L1", "PDF Export & OCR Extraction", "Macros, comments, conditionals, and label scopes destroyed", border: palette.rule, num-color: palette.oxblood)
        #v(5pt)
        #v-arrow(color: palette.oxblood)
        #v(5pt)
        #arch-box("L2", "Fixed-Window Text Chunking", "Theorems severed from definitions, captions, and noise tables", border: palette.rule, num-color: palette.oxblood)
        #v(5pt)
        #v-arrow(color: palette.oxblood)
        #v(5pt)
        #arch-box("L3", "Unfiltered Vector Similarity (Top-k)", "v1/v2 conflated; [[n,k,d]] collisions; private drafts mixed", border: palette.rule, num-color: palette.oxblood)
        #v(5pt)
        #v-arrow(color: palette.oxblood)
        #v(5pt)
        #block(
          width: 100%,
          fill: palette.oxblood-wash,
          stroke: (left: 1.8pt + palette.oxblood, rest: 0.5pt + palette.rule),
          inset: (x: 7.5pt, y: 5.5pt),
        )[
          #text(font: fonts.sans, size: 7.4pt, weight: "semibold", fill: palette.oxblood, tracking: 0.06em)[UNANCHORED SYNTHESIS]
          #v(2.5pt)
          #text(font: fonts.serif, style: "italic", size: 8.4pt, fill: palette.ink)[
            “The code achieves distance $d = 5$ and outperforms surface codes.”
          ]
          #v(3pt)
          #text(font: fonts.mono, size: 7pt, fill: palette.oxblood)[
            ERROR: $d <= 5 -> d = 5$ · noise axis dropped · no span
          ]
        ]
      ],
      // CENTER RULE
      [
        #line(start: (0pt, 0pt), end: (0pt, 48pt), stroke: 0.45pt + palette.rule)
      ],
      // RIGHT PANEL: EPISTEMIC STACK
      [
        #small-kicker("(b) QEC Graph Epistemic Stack", color: palette.slate)
        #v(6pt)
        #arch-box("E1", "Immutable Archive & Graded Provenance", "SHA-256 raw bytes; compile-first TeX (Tier 1); explicit Tier 2/3", border: palette.slate-muted, bg: palette.white)
        #v(3pt)
        #v-arrow(color: palette.slate)
        #v(3pt)
        #block(
          width: 100%,
          fill: palette.white,
          stroke: 0.6pt + palette.slate-muted,
          inset: (x: 7.5pt, y: 5pt),
        )[
          #grid(
            columns: (auto, 1fr),
            column-gutter: 6pt,
            text(font: fonts.mono, size: 7.4pt, weight: "semibold", fill: palette.slate)[E2],
            [
              #text(font: fonts.sans, size: 8.1pt, weight: "semibold", fill: palette.ink)[Five Graph Views · One Release]
              #v(3.5pt)
              #grid(
                columns: (1fr, 1fr),
                gutter: 3.5pt,
                block(width: 100%, stroke: 0.45pt + palette.rule, fill: palette.wash, inset: (x: 4.5pt, y: 2.2pt))[
                  #text(font: fonts.mono, size: 7pt, fill: palette.slate)[SourceGraph] #text(size: 7pt, fill: palette.muted)[· spans]
                ],
                block(width: 100%, stroke: 0.45pt + palette.rule, fill: palette.wash, inset: (x: 4.5pt, y: 2.2pt))[
                  #text(font: fonts.mono, size: 7pt, fill: palette.slate)[LemmaGraph] #text(size: 7pt, fill: palette.muted)[· declarations]
                ],
                block(width: 100%, stroke: 0.45pt + palette.rule, fill: palette.wash, inset: (x: 4.5pt, y: 2.2pt))[
                  #text(font: fonts.mono, size: 7pt, fill: palette.slate)[DataGraph] #text(size: 7pt, fill: palette.muted)[· entities]
                ],
                block(width: 100%, stroke: 0.45pt + palette.rule, fill: palette.wash, inset: (x: 4.5pt, y: 2.2pt))[
                  #text(font: fonts.mono, size: 7pt, fill: palette.slate)[AlgebraGraph] #text(size: 7pt, fill: palette.muted)[· methods]
                ],
                block(width: 100%, stroke: 0.45pt + palette.rule, fill: palette.wash, inset: (x: 4.5pt, y: 2.2pt))[
                  #text(font: fonts.mono, size: 7pt, fill: palette.slate)[ThoughtsGraph] #text(size: 7pt, fill: palette.muted)[· 9Q]
                ],
              )
            ],
          )
        ]
        #v(3pt)
        #v-arrow(color: palette.slate)
        #v(3pt)
        #arch-box("E3", "Typed Evidence Filter & Reading Context", "Exact predicates first; stale & upper-bound rows guarded; raw fallback", border: palette.slate-muted, bg: palette.white)
        #v(3pt)
        #v-arrow(color: palette.slate)
        #v(3pt)
        #block(
          width: 100%,
          fill: palette.white,
          stroke: (left: 1.8pt + palette.slate, rest: 0.6pt + palette.slate),
          inset: (x: 7.5pt, y: 5.5pt),
        )[
          #text(font: fonts.sans, size: 7.4pt, weight: "semibold", fill: palette.slate, tracking: 0.06em)[AUDITED JUDGMENT]
          #v(2.5pt)
          #text(font: fonts.serif, size: 8.4pt, fill: palette.ink)[
            “Logical Pauli witness proves $d <= 5$ (upper bound); lower bound `unreported`.”
          ]
          #v(3pt)
          #text(font: fonts.mono, size: 7pt, fill: palette.slate)[
            status=reviewed · kind=upper_bound · paper\@v1:L412–419 · Tier 1
          ]
        ]
      ],
    )
  }
)
