// Figure 5.1 — Open-Question Lineage and Counterfactual Assumption Blast Radius
// Two-panel technical schematic (Panel A: temporal lineage; Panel B: counterfactual shockwave).

#import "../template/theme.typ": palette, fonts, small-kicker
#import "../template/components.typ": figure-frame

#let h-arr(color: palette.slate, len: 12pt) = box(baseline: -1.2pt)[
  #stack(
    dir: ltr,
    spacing: 0pt,
    align(horizon, line(start: (0pt, 0pt), end: (len, 0pt), stroke: 0.75pt + color)),
    polygon(fill: color, (0pt, 0pt), (0pt, 4pt), (4pt, 2pt)),
  )
]

#let fig05-blast-radius() = figure-frame(
  "5.1",
  "Open-Question Lineages (Top) and Counterfactual Assumption Blast Radius (Bottom)",
  [
    Two proposed workflows. Above, linking open questions with later works would trace a problem lineage. Below, reviewed dependencies and experimental records in the full graph would guide an assessment of what changes when an assumption is relaxed.
  ],
  {
    set par(justify: false, leading: 0.46em)
    set text(hyphenate: false)
    stack(
      dir: ttb,
      spacing: 10pt,
      // PANEL (a): OPEN-QUESTION LINEAGE
      block(
        width: 100%,
        fill: palette.wash,
        stroke: (top: 1.4pt + palette.slate, rest: 0.45pt + palette.rule),
        inset: 8pt,
      )[
        #small-kicker("(a) Cross-Paper Open-Question Lineage  (ThoughtsGraph · Q7 → Q1 / Q6)", color: palette.slate)
        #v(6pt)
        #grid(
          columns: (1fr, 40pt, 1fr, 40pt, 1fr),
          align: horizon,
          block(width: 100%, fill: palette.white, stroke: 0.55pt + palette.slate, inset: (x: 6pt, y: 5pt))[
            #text(font: fonts.mono, size: 7pt, fill: palette.slate)[2022 · Paper P1 (Q7)] \
            #text(font: fonts.sans, size: 7.7pt, weight: "semibold")[Posed Bottleneck] \
            #text(font: fonts.serif, size: 7.5pt, fill: palette.secondary)[Can high-rate qLDPC codes perform low-overhead logical gates without long-range swaps?]
          ],
          align(center)[
            #h-arr(color: palette.slate, len: 10pt) \
            #text(font: fonts.mono, size: 6.3pt, fill: palette.muted)[addresses]
          ],
          block(width: 100%, fill: palette.white, stroke: 0.55pt + palette.slate, inset: (x: 6pt, y: 5pt))[
            #text(font: fonts.mono, size: 7pt, fill: palette.slate)[2024 · Paper P2 (Q6)] \
            #text(font: fonts.sans, size: 7.7pt, weight: "semibold")[Partial Resolution] \
            #text(font: fonts.serif, size: 7.5pt, fill: palette.secondary)[Lattice-surgery ancilla bus enables Clifford gates; assumes extra routing qubits.]
          ],
          align(center)[
            #h-arr(color: palette.slate, len: 10pt) \
            #text(font: fonts.mono, size: 6.3pt, fill: palette.muted)[narrows]
          ],
          block(width: 100%, fill: palette.white, stroke: (paint: palette.slate, thickness: 0.7pt, dash: "dashed"), inset: (x: 6pt, y: 5pt))[
            #text(font: fonts.mono, size: 7pt, fill: palette.oxblood)[2025 · Paper P3 (Q7)] \
            #text(font: fonts.sans, size: 7.7pt, weight: "semibold")[Residual Open Question] \
            #text(font: fonts.serif, size: 7.5pt, fill: palette.secondary)[What is the minimum spacetime overhead for non-Clifford magic-state injection?]
          ],
        )
      ],
      // PANEL (b): COUNTERFACTUAL ASSUMPTION BLAST RADIUS
      block(
        width: 100%,
        fill: palette.white,
        stroke: (top: 1.4pt + palette.oxblood, rest: 0.45pt + palette.rule),
        inset: 8pt,
      )[
        #small-kicker("(b) Counterfactual Assumption Blast Radius  (full graph)", color: palette.oxblood)
        #v(6pt)
        #grid(
          columns: (126pt, 34pt, 1fr),
          align: horizon,
          // ROOT ASSUMPTION NODE
          block(
            width: 100%,
            fill: palette.oxblood-wash,
            stroke: 0.9pt + palette.oxblood,
            inset: (x: 7pt, y: 7pt),
          )[
            #text(font: fonts.mono, size: 7pt, weight: "semibold", fill: palette.oxblood)[ASSUMPTION A0 · RELAXED]
            #v(3pt)
            #text(font: fonts.sans, size: 8pt, weight: "semibold", fill: palette.ink)[Noiseless Ancilla Reset & All-to-All Connectivity]
            #v(3pt)
            #text(font: fonts.serif, size: 7.5pt, fill: palette.secondary)[Counterfactual test: replace with noisy reset ($p_r = p$) and planar 2-layer routing.]
          ],
          align(center)[
            #h-arr(color: palette.oxblood, len: 12pt) \
            #text(font: fonts.mono, size: 6.2pt, fill: palette.oxblood)[closure]
          ],
          // IMPACT PARTITION MATRIX (2x2)
          grid(
            columns: (1fr, 1fr),
            gutter: 5pt,
            block(width: 100%, fill: palette.oxblood-wash, stroke: (left: 2pt + palette.oxblood, rest: 0.45pt + palette.rule), inset: (x: 6pt, y: 4.5pt))[
              #text(font: fonts.mono, size: 6.8pt, weight: "semibold", fill: palette.oxblood)[1. AFFECTED REVIEWED CLAIMS] \
              #text(font: fonts.serif, size: 7.6pt, fill: palette.ink)[Thm 3.2 (depth-6 syndrome schedule proof relies via `depends_on_reviewed` on A0).]
            ],
            block(width: 100%, fill: palette.oxblood-wash, stroke: (left: 2pt + palette.oxblood, rest: 0.45pt + palette.rule), inset: (x: 6pt, y: 4.5pt))[
              #text(font: fonts.mono, size: 6.8pt, weight: "semibold", fill: palette.oxblood)[2. INAPPLICABLE EXPERIMENTS] \
              #text(font: fonts.serif, size: 7.6pt, fill: palette.ink)[Exp E14 LER curve (simulated under $p_r = 0$); excluded from hardware comparison.]
            ],
            block(width: 100%, fill: palette.wash, stroke: (left: 2pt + palette.muted, rest: 0.45pt + palette.rule), inset: (x: 6pt, y: 4.5pt))[
              #text(font: fonts.mono, size: 6.8pt, weight: "semibold", fill: palette.muted)[3. AUDIT REQUIRED (Candidate Edges)] \
              #text(font: fonts.serif, size: 7.6pt, fill: palette.ink)[Cor 4.1 (`depends_on_candidate`); queued for human check before reuse.]
            ],
            block(width: 100%, fill: palette.wash, stroke: (left: 2pt + palette.slate, rest: 0.45pt + palette.rule), inset: (x: 6pt, y: 4.5pt))[
              #text(font: fonts.mono, size: 6.8pt, weight: "semibold", fill: palette.slate)[4. PROVABLY UNAFFECTED] \
              #text(font: fonts.serif, size: 7.6pt, fill: palette.ink)[Thm 2.1 (algebraic $d_"code"$ bound) & Exp E22 (already models $p_r = p$, planar swaps).]
            ],
          ),
        )
      ],
    )
  }
)
