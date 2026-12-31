// Figure 7.1 — Parallel Evidence Pillars: Authorial Prose, Computed Asset Certificates, and Formal Proof Audits
// Auto-equalized 3-column architectural schematic.

#import "../template/theme.typ": palette, fonts, small-kicker
#import "../template/components.typ": figure-frame

#let fig07-evidence-ladder() = figure-frame(
  "7.1",
  "Parallel Evidence Pillars Converging on One Claim Without Overwriting Prior Layers",
  [
    The proposed evidence model records source, computation, and formal proof separately. Three independent, content-addressed evidence pillars—authorial source provenance (left), deterministic offline verification over registered matrix and circuit assets (center), and the four-track formal proof-assistant audit (right)—coexist side by side so discrepancies remain immediately inspectable.
  ],
  {
    set par(justify: false, leading: 0.46em)
    set text(hyphenate: false)
    stack(
      dir: ttb,
      spacing: 7pt,
      // CENTRAL CLAIM HEADER
      block(
        width: 100%,
        fill: palette.wash-deep,
        stroke: 0.8pt + palette.slate,
        inset: (x: 9pt, y: 5.5pt),
      )[
        #align(center)[
          #text(font: fonts.sans, size: 8.2pt, weight: "semibold", fill: palette.ink)[
            Subject Claim: Gross `[[144, 12, 12]]` Check Matrix & Fault-Distance Properties
          ] \
          #text(font: fonts.mono, size: 7pt, fill: palette.slate)[
            entity_id: qec:code:bb_144_12_12  ·  check_matrix_rev: sha256:8f4a…c2  ·  read path strictly non-executing
          ]
        ]
      ],
      // THREE PARALLEL PILLARS
      table(
        columns: (1fr, 8pt, 1.05fr, 8pt, 1.1fr),
        inset: (x, y) => if x == 1 or x == 3 { 0pt } else { 7.5pt },
        align: left + top,
        fill: (x, y) => if x == 1 or x == 3 { none } else { palette.white },
        stroke: (x, y) => if x == 1 or x == 3 { none } else { (top: 1.5pt + palette.slate, rest: 0.45pt + palette.rule) },
        // PILLAR 1: SOURCE PROSE
        [
          #small-kicker("Pillar I · Authorial Prose", color: palette.slate)
          #v(4pt)
          #text(font: fonts.mono, size: 7pt, fill: palette.slate)[status: source_reported]
          #v(4pt)
          #block(width: 100%, fill: palette.wash, stroke: 0.4pt + palette.rule, inset: 5pt)[
            #text(font: fonts.serif, size: 7.6pt, fill: palette.ink)[
              Verbatim TeX quotation at `paper@v1:tab1.tex:L42–55`: _"All stabilizers have weight 6; circuit distance $d_"circ" <= 12$."_
            ]
          ]
          #v(5pt)
          #text(font: fonts.serif, style: "italic", size: 7.4pt, fill: palette.muted)[
            Immutable record of what the authors wrote; never edited when a computation disagrees.
          ]
        ],
        [],
        // PILLAR 2: OFFLINE ASSET RUNNER
        [
          #small-kicker("Pillar II · Offline Assets", color: palette.slate)
          #v(4pt)
          #text(font: fonts.mono, size: 7pt, fill: palette.slate)[status: computed_exact]
          #v(4pt)
          #block(width: 100%, fill: palette.wash, stroke: 0.4pt + palette.rule, inset: 5pt)[
            #text(font: fonts.mono, size: 6.8pt, fill: palette.ink)[
              Assets: `bb144.alist`, `bb144.stim` \
              1. $H_X H_Z^T = 0 mod 2$ : PASS \
              2. Weight hist: `{6: 144}` : PASS \
              3. DEM witness wt=12 : $d_"circ" <= 12$
            ]
          ]
          #v(5pt)
          #text(font: fonts.serif, style: "italic", size: 7.4pt, fill: palette.muted)[
            Executed offline on write side; discrepancies against Pillar I emit an explicit audit flag.
          ]
        ],
        [],
        // PILLAR 3: FORMAL PROOF-ASSISTANT HORIZON
        [
          #small-kicker("Pillar III · Formal Audit", color: palette.slate)
          #v(4pt)
          #text(font: fonts.mono, size: 7pt, fill: palette.slate)[status: formalized (4 tracks)]
          #v(4pt)
          #block(width: 100%, fill: palette.wash, stroke: 0.4pt + palette.rule, inset: 5pt)[
            #text(font: fonts.serif, size: 7.5pt, fill: palette.ink)[
              *1. Semantic Alignment:* prose $arrow.l.r$ formal type \
              *2. Build Evidence:* toolchain & commit hash \
              *3. Proof Completeness:* zero `sorry` \
              *4. Transitive Axiom Audit:* no custom axioms
            ]
          ]
          #v(5pt)
          #text(font: fonts.serif, style: "italic", size: 7.4pt, fill: palette.oxblood)[
            `\leanok` or `lake build` alone never collapses all four tracks into truth.
          ]
        ],
      ),
    )
  }
)
