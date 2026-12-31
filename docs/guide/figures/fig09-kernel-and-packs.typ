// Figure 9.1 — The 80/20 Modular Architecture: Universal Epistemic Kernel & Pluggable Domain Packs
// Clean hardware-chassis architectural schematic.

#import "../template/theme.typ": palette, fonts, small-kicker
#import "../template/components.typ": figure-frame

#let cartridge(name, active: false, slot1, slot2, slot3) = block(
  width: 100%,
  fill: if active { palette.wash-deep } else { palette.white },
  stroke: (
    top: 1.6pt + if active { palette.slate } else { palette.rule-heavy },
    rest: 0.5pt + if active { palette.slate } else { palette.rule },
  ),
  inset: (x: 6pt, y: 5.5pt),
)[
  #set par(justify: false, leading: 0.45em)
  #set text(hyphenate: false)
  #text(font: fonts.sans, size: 7.6pt, weight: "semibold", fill: if active { palette.slate } else { palette.ink })[#name]
  #v(3pt)
  #text(font: fonts.serif, size: 7.2pt, fill: palette.secondary)[
    • #slot1 \
    • #slot2 \
    • #slot3
  ]
]

#let kernel-cell(code, title, desc) = block(
  width: 100%,
  fill: palette.white,
  stroke: 0.45pt + palette.slate-muted,
  inset: (x: 6pt, y: 4.5pt),
)[
  #set par(justify: false, leading: 0.44em)
  #set text(hyphenate: false)
  #text(font: fonts.mono, size: 6.7pt, weight: "semibold", fill: palette.slate)[#code] #h(3pt)
  #text(font: fonts.sans, size: 7.4pt, weight: "semibold", fill: palette.ink)[#title]
  #v(2pt)
  #text(font: fonts.serif, size: 7.1pt, fill: palette.muted)[#desc]
]

#let fig09-kernel-and-packs() = figure-frame(
  "9.1",
  "The 80/20 Separation Between the Universal Epistemic Kernel and Pluggable Domain Packs",
  [
    Approximately four-fifths of the system (bottom chassis) is completely domain-agnostic and reusable across any rigorous scientific discipline. A new field plugs in a compact Domain Pack (top cartridges) across a stable interface bus specifying its entity ontology, equivalence transport rules, bound/comparability guards, and offline verification runners.
  ],
  {
    set par(justify: false, leading: 0.45em)
    set text(hyphenate: false)
    stack(
      dir: ttb,
      spacing: 6pt,
      // TOP ROW: PLUGGABLE DOMAIN PACK CARTRIDGES (~20%) — equal-height styled table cells
      block(width: 100%)[
        #small-kicker("Pluggable Domain Packs  (~20% Domain-Specific Semantics)", color: palette.slate)
        #v(4pt)
        #table(
          columns: (1fr, 5pt, 1fr, 5pt, 1fr, 5pt, 1fr),
          inset: (x, y) => if calc.rem(x, 2) == 1 { 0pt } else { (x: 6pt, y: 5.5pt) },
          align: left + top,
          fill: (x, y) => if x == 0 { palette.wash-deep } else if calc.rem(x, 2) == 0 { palette.white } else { none },
          stroke: (x, y) => if x == 0 {
            (top: 1.6pt + palette.slate, rest: 0.5pt + palette.slate)
          } else if calc.rem(x, 2) == 0 {
            (top: 1.6pt + palette.rule-heavy, rest: 0.5pt + palette.rule)
          } else {
            none
          },
          [
            #text(font: fonts.sans, size: 7.6pt, weight: "semibold", fill: palette.slate)[QEC Pack (Reference)]
            #v(3pt)
            #text(font: fonts.serif, size: 7.2pt, fill: palette.secondary)[
              • Code / Matrix / Circuit / Noise \
              • d_code vs d_circ & LER guards \
              • .alist / .stim / Lean audit
            ]
          ],
          [],
          [
            #text(font: fonts.sans, size: 7.6pt, weight: "semibold", fill: palette.ink)[Optimization Pack]
            #v(3pt)
            #text(font: fonts.serif, size: 7.2pt, fill: palette.secondary)[
              • Problem / Formulation / Solver \
              • Primal ≥ p\* vs Dual ≤ p\* \
              • Feasibility & gap certificates
            ]
          ],
          [],
          [
            #text(font: fonts.sans, size: 7.6pt, weight: "semibold", fill: palette.ink)[Cryptography Pack]
            #v(3pt)
            #text(font: fonts.serif, size: 7.2pt, fill: palette.secondary)[
              • Assumption / Model / Scheme \
              • Reduction DAG & concrete bits \
              • Tightness & proof-term checks
            ]
          ],
          [],
          [
            #text(font: fonts.sans, size: 7.6pt, weight: "semibold", fill: palette.ink)[ML & Materials Packs]
            #v(3pt)
            #text(font: fonts.serif, size: 7.2pt, fill: palette.secondary)[
              • Model / Dataset / Functional \
              • Compute / prompt / temp axes \
              • Seeded eval & DFT convergence
            ]
          ],
        )
      ],
      // INTERFACE BUS
      block(
        width: 100%,
        fill: palette.slate,
        inset: (x: 8pt, y: 4.5pt),
      )[
        #align(center)[
          #text(font: fonts.mono, size: 7pt, weight: "semibold", fill: palette.white, tracking: 0.04em)[
            DOMAIN PACK INTERFACE BUS  ·  Ontology Schema  |  Equivalence Transport  |  Bound & Comparability Guards  |  Verification Runners
          ]
        ]
      ],
      // BOTTOM CHASSIS: UNIVERSAL EPISTEMIC KERNEL (~80%)
      block(
        width: 100%,
        fill: palette.wash,
        stroke: (bottom: 1.5pt + palette.slate, rest: 0.6pt + palette.slate-muted),
        inset: 7.5pt,
      )[
        #small-kicker("Universal Epistemic Kernel  (~80% Reusable Infrastructure Across Disciplines)", color: palette.slate)
        #v(5pt)
        #grid(
          columns: (1fr, 1fr, 1fr, 1fr),
          gutter: 5pt,
          kernel-cell("K1", "Immutable Archive", "SHA-256 blobs, receipts & graded Gold/Silver/Bronze tiers"),
          kernel-cell("K2", "Coordinate Engine", "Compile-first TeX oracle & Unicode spans [s, e)"),
          kernel-cell("K3", "Five Graph Views", "Source / Lemma / Data / Algebra / Thoughts over shared IDs"),
          kernel-cell("K4", "Epistemic Algebra", "Orthogonal layers, typed absence & staleness cascades"),
          kernel-cell("K5", "Atomic Releases", "Single-writer lock, validation & immutable R_t switch"),
          kernel-cell("K6", "Bounded MCP", "Release-pinned read-only tools & explicit budgets"),
          kernel-cell("K7", "Human Firewall", "Unidirectional π_human view; Vault ∩ Inputs = ∅"),
          kernel-cell("K8", "Federated Bundles", "Copyright-safe .qecbundle patches & living dissent"),
        )
      ],
    )
  }
)
