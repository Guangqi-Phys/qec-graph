// Figure 2.1 — Trust Zones, Single-Writer Immutability, and the Epistemic Firewall
// Sharp monochrome/duotone architectural schematic.

#import "../template/theme.typ": palette, fonts, small-kicker
#import "../template/components.typ": figure-frame

#let h-arrow(color: palette.slate, len: 14pt) = box(baseline: -1.2pt)[
  #stack(
    dir: ltr,
    spacing: 0pt,
    align(horizon, line(start: (0pt, 0pt), end: (len, 0pt), stroke: 0.85pt + color)),
    polygon(fill: color, (0pt, 0pt), (0pt, 4.4pt), (4.4pt, 2.2pt)),
  )
]

#let v-arrow-sm(color: palette.slate) = align(center)[
  #stack(
    dir: ttb,
    spacing: 0pt,
    line(start: (0pt, 0pt), end: (0pt, 7pt), stroke: 0.75pt + color),
    polygon(fill: color, (0pt, 0pt), (4pt, 0pt), (2pt, 4pt)),
  )
]

#let node(title, sub, bg: palette.white, border: palette.rule-heavy) = block(
  width: 100%,
  fill: bg,
  stroke: 0.55pt + border,
  inset: (x: 6pt, y: 4.8pt),
)[
  #set par(justify: false, leading: 0.46em)
  #set text(hyphenate: false)
  #text(font: fonts.sans, size: 7.9pt, weight: "semibold", fill: palette.ink)[#title]
  #if sub != "" [
    #linebreak()
    #text(font: fonts.serif, size: 7.6pt, fill: palette.secondary)[#sub]
  ]
]

#let fig02-epistemic-firewall() = figure-frame(
  "2.1",
  "Single-Writer Immutability, Bounded Consumers, and the Epistemic Firewall",
  [
    Architectural isolation of write authority, read sessions, human reading space, and AI extraction. Only the single-writer transaction advances the atomic pointer `machine/CURRENT` to a validated immutable release $R_t$. Consumers pin $R_t$ for the lifetime of a session. The projection $pi_"human": R_t -> "human/"$ is strictly unidirectional; personal notes remain outside the machine boundary with zero ingestion path. Model outputs pass through a schema- and quotation-checked quarantine gate (`proposed`) and require explicit human review to enter verified state.
  ],
  {
    set par(justify: false, leading: 0.48em)
    set text(hyphenate: false)
    stack(
      dir: ttb,
      spacing: 8pt,
      // TOP ROW: THREE EQUAL-HEIGHT ISOLATED ZONES (generous 216pt height prevents any overflow)
      grid(
        columns: (1.24fr, 28pt, 0.94fr, 34pt, 1.04fr),
        align: top,
        // ZONE I
        block(
          width: 100%,
          height: 216pt,
          fill: palette.wash,
          stroke: (top: 1.5pt + palette.slate, rest: 0.55pt + palette.slate-muted),
          inset: 7.5pt,
        )[
          #small-kicker("Zone I · Machine Core", color: palette.slate)
          #v(6pt)
          #node("inputs/  →  archive/", "Claimed inbox; immutable SHA-256 blobs & receipts", border: palette.rule)
          #v(3pt)
          #v-arrow-sm(color: palette.slate)
          #v(3pt)
          #node("Preparation & Record Stage", "Compile-first spans, typed records & assets", border: palette.rule)
          #v(3pt)
          #v-arrow-sm(color: palette.slate)
          #v(1fr)
          #node("machine/CURRENT  (R_t)", "Atomic pointer switch; hash-bound review registry", bg: palette.wash-deep, border: palette.slate)
        ],
        // CONNECTOR I -> II
        align(center + horizon)[
          #v(88pt)
          #h-arrow(color: palette.slate, len: 12pt)
          #v(3pt)
          #text(font: fonts.mono, size: 6.8pt, fill: palette.slate)[pin $R_t$]
        ],
        // ZONE II
        block(
          width: 100%,
          height: 216pt,
          fill: palette.white,
          stroke: (top: 1.5pt + palette.slate, rest: 0.55pt + palette.rule-heavy),
          inset: 7.5pt,
        )[
          #small-kicker("Zone II · Read Plane", color: palette.slate)
          #v(8pt)
          #node("CLI & Query API", "Release-pinned reads; hard predicates before ranking", bg: palette.wash, border: palette.rule)
          #v(10pt)
          #node("Read-Only MCP Server", "Fixed tool surface; depth, node & char budgets; no path, SQL, or shell", bg: palette.wash, border: palette.rule)
          #v(1fr)
          #block(width: 100%, stroke: (top: 0.45pt + palette.rule), inset: (top: 5pt))[
            #align(center)[
              #text(font: fonts.mono, size: 6.9pt, fill: palette.slate)[NON-MUTATING · NO EXEC]
            ]
          ]
        ],
        // FIREWALL BARRIER II -> III
        align(center + horizon)[
          #v(78pt)
          #h-arrow(color: palette.oxblood, len: 12pt)
          #v(3pt)
          #text(font: fonts.serif, size: 7.4pt, fill: palette.oxblood)[$pi_"human"$]
          #v(2pt)
          #text(font: fonts.sans, size: 6.4pt, fill: palette.oxblood)[1-way]
        ],
        // ZONE III
        block(
          width: 100%,
          height: 216pt,
          fill: palette.white,
          stroke: (paint: palette.oxblood, thickness: 0.8pt, dash: "dashed"),
          inset: 7.5pt,
        )[
          #small-kicker("Zone III · Human Space", color: palette.oxblood)
          #v(8pt)
          #node("human/  (Derived View)", "Deterministic 9-question Markdown; rebuilt offline; never indexed", bg: palette.wash, border: palette.rule)
          #v(10pt)
          #line(length: 100%, stroke: (paint: palette.oxblood, thickness: 0.6pt, dash: "dotted"))
          #v(10pt)
          #node("Personal Notes (External)", "Outside human/: draft proofs, seminar notes, hypotheses", bg: palette.oxblood-wash, border: palette.oxblood)
          #v(1fr)
          #block(width: 100%, stroke: (top: 0.45pt + palette.oxblood), inset: (top: 5pt))[
            #align(center)[
              #text(font: fonts.mono, size: 6.9pt, fill: palette.oxblood)[VAULT ∩ INPUTS = ∅]
            ]
          ]
        ],
      ),
      // BOTTOM QUARANTINE BAR: AI PROPOSER GATE
      block(
        width: 100%,
        fill: palette.wash,
        stroke: (left: 2pt + palette.slate, rest: 0.55pt + palette.rule),
        inset: (x: 9pt, y: 6.5pt),
      )[
        #grid(
          columns: (auto, 1fr, auto, auto),
          column-gutter: 8pt,
          align: horizon,
          text(font: fonts.mono, size: 7.4pt, weight: "semibold", fill: palette.slate)[PROPOSAL GATE],
          text(font: fonts.serif, size: 8.2pt, fill: palette.ink)[
            Untrusted source bytes → schema- & quote-verified skills → quarantined state `proposed` (no self-promotion).
          ],
          h-arrow(color: palette.slate, len: 12pt),
          block(
            fill: palette.white,
            stroke: 0.6pt + palette.slate,
            inset: (x: 7pt, y: 3pt),
            text(font: fonts.sans, size: 7.5pt, weight: "semibold", fill: palette.slate)[Human Triage → Hash-Bound Review],
          ),
        )
      ],
    )
  }
)
