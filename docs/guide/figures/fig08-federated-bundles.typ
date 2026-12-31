// Figure 8.1 — Federated Claim Patches (.qecbundle), Staleness Cascades, and Parallel Scientific Dissent
// Sharp monochrome/duotone schematic showing Lab A <-> Lab B copyright-safe exchange + v2 staleness.

#import "../template/theme.typ": palette, fonts, small-kicker
#import "../template/components.typ": figure-frame

#let r-arr-sm(color: palette.slate, len: 12pt) = box(baseline: -1pt)[
  #stack(
    dir: ltr,
    spacing: 0pt,
    align(horizon, line(start: (0pt, 0pt), end: (len, 0pt), stroke: 0.75pt + color)),
    polygon(fill: color, (0pt, 0pt), (0pt, 3.8pt), (3.8pt, 1.9pt)),
  )
]

#let fig08-federated-bundles() = figure-frame(
  "8.1",
  "Copyright-Safe Portable Claim Bundles (.qecbundle), Staleness Cascades, and Living Dissent",
  [
    Top: Laboratory A exports a compact `.qecbundle` containing structured claims, equivalence links, review rationales, signatures, and cryptographic source hashes/spans—without redistributing restricted publisher text. Laboratory B verifies every quotation offline against its own local archive, merges into release $R_(21)$, and records an independent dissenting attribution in parallel. Bottom: when arXiv `v2` modifies a bound lemma, hash verification automatically marks downstream reviews `stale` while preserving historical release $R_(14)$ intact.
  ],
  {
    set par(justify: false, leading: 0.46em)
    set text(hyphenate: false)
    stack(
      dir: ttb,
      spacing: 5pt,
      // TOP PANEL: FEDERATED EXCHANGE
      block(
        width: 100%,
        fill: palette.wash,
        stroke: (top: 1.4pt + palette.slate, rest: 0.45pt + palette.rule),
        inset: 5.5pt,
      )[
        #small-kicker("(a) Federated Claim Exchange Without Redistributing Copyrighted Sources", color: palette.slate)
        #v(4pt)
        #grid(
          columns: (0.95fr, 18pt, 1.18fr, 18pt, 1.05fr),
          align: horizon,
          // LAB A
          block(width: 100%, fill: palette.white, stroke: 0.6pt + palette.slate, inset: 4.5pt)[
            #text(font: fonts.sans, size: 7.6pt, weight: "semibold", fill: palette.slate)[Lab A (Theory Group)] \
            #text(font: fonts.mono, size: 6.6pt, fill: palette.muted)[Release R14 → R15]
            #v(2pt)
            #text(font: fonts.serif, size: 7.3pt, fill: palette.ink)[Audits 12 qLDPC records & narrows boundary hypothesis.]
          ],
          align(center)[#r-arr-sm(color: palette.slate, len: 10pt)],
          // PORTABLE BUNDLE ENVELOPE
          block(width: 100%, fill: palette.white, stroke: 0.9pt + palette.rule-heavy, inset: 4.5pt)[
            #text(font: fonts.mono, size: 6.9pt, weight: "semibold", fill: palette.ink)[patch-bb144.qecbundle  (48 KB)]
            #v(2pt)
            #text(font: fonts.mono, size: 6.4pt, fill: palette.slate)[
              \+ source_sha256 + spans \[s, e) \
              \+ typed records & alias edges \
              \+ review rationales & signatures
            ]
            #v(1.5pt)
            #text(font: fonts.mono, size: 6.4pt, fill: palette.oxblood)[
              × NO restricted PDF / TeX body
            ]
          ],
          align(center)[#r-arr-sm(color: palette.slate, len: 10pt)],
          // LAB B + PARALLEL DISSENT
          block(width: 100%, fill: palette.white, stroke: 0.6pt + palette.slate, inset: 4.5pt)[
            #text(font: fonts.sans, size: 7.6pt, weight: "semibold", fill: palette.slate)[Lab B (Hardware Group)] \
            #text(font: fonts.mono, size: 6.6pt, fill: palette.muted)[Offline hash check → R21]
            #v(2pt)
            #text(font: fonts.serif, size: 7.3pt, fill: palette.ink)[Accepts 11 claims; attaches signed parallel *Dissent* on leakage attribution.]
          ],
        )
      ],
      // BOTTOM PANEL: STALENESS CASCADE ON REVISION
      block(
        width: 100%,
        fill: palette.white,
        stroke: (top: 1.4pt + palette.oxblood, rest: 0.45pt + palette.rule),
        inset: 5.5pt,
      )[
        #small-kicker("(b) Hash-Bound Staleness Cascade Upon Upstream Revision or Erratum", color: palette.oxblood)
        #v(4pt)
        #grid(
          columns: (1fr, 18pt, 1fr, 18pt, 1fr),
          align: horizon,
          block(width: 100%, fill: palette.wash, stroke: 0.5pt + palette.rule, inset: 5.5pt)[
            #text(font: fonts.mono, size: 6.9pt, fill: palette.slate)[Prior Release R14 (Retained)] \
            #text(font: fonts.serif, size: 7.5pt, fill: palette.ink)[Review RV-09 bound to `arXiv:2308.07915v1` hash `a1b2…`. Historical rationale remains readable.]
          ],
          align(center)[#r-arr-sm(color: palette.oxblood, len: 10pt)],
          block(width: 100%, fill: palette.oxblood-wash, stroke: 0.7pt + palette.oxblood, inset: 5.5pt)[
            #text(font: fonts.mono, size: 6.9pt, weight: "semibold", fill: palette.oxblood)[Upstream Event: v2 / Erratum] \
            #text(font: fonts.serif, size: 7.5pt, fill: palette.ink)[Boundary condition revised; source digest changes `a1b2… → c9d4…`. Hash mismatch detected.]
          ],
          align(center)[#r-arr-sm(color: palette.oxblood, len: 10pt)],
          block(width: 100%, fill: palette.oxblood-wash, stroke: 0.7pt + palette.oxblood, inset: 5.5pt)[
            #text(font: fonts.mono, size: 6.9pt, weight: "semibold", fill: palette.oxblood)[Release R16: Stale Flagged] \
            #text(font: fonts.serif, size: 7.5pt, fill: palette.ink)[RV-09 & dependent table cells marked `stale` (excluded from defaults); unrelated sims stay valid.]
          ],
        )
      ],
    )
  }
)
