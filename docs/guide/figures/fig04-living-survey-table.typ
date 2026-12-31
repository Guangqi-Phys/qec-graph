// Figure 4.1 — Anatomy of a Living Survey Table with Comparability Guards
// Restrained monochrome/duotone annotated schematic.

#import "../template/theme.typ": palette, fonts, small-kicker
#import "../template/components.typ": figure-frame

#let tag-sm(body, col: palette.slate, bg: palette.wash) = box(
  fill: bg,
  stroke: 0.45pt + col,
  inset: (x: 3.5pt, y: 1.4pt),
  text(font: fonts.mono, size: 6.7pt, fill: col, body),
)

#let fig04-living-survey-table() = figure-frame(
  "4.1",
  "Anatomy of a Living Survey Table with Equivalence Links and Comparability Guards",
  [
    A proposed table combining DataGraph entities, AlgebraGraph methods, full research records, and the proposed equivalence ledger. Unlike static manuscript tables, every cell carries its provenance tier, bound direction, and validity state; a comparability guard explicitly separates incompatible noise and metric regimes rather than producing a false ranking; and empty or invalidated cells surface typed diagnostic reasons.
  ],
  {
    set par(justify: false, leading: 0.48em)
    set text(hyphenate: false)
    stack(
      dir: ttb,
      spacing: 5.5pt,
      // THE ANNOTATED SURVEY TABLE
      {
        set text(font: fonts.serif, size: 7.9pt, fill: palette.ink)
        table(
          columns: (20%, 16%, 15%, 23%, 26%),
          inset: (x: 4.5pt, y: 3.8pt),
          align: left + top,
          fill: (x, y) => if y == 0 { palette.wash-deep } else if y == 3 { palette.oxblood-wash } else { palette.white },
          stroke: (x, y) => (
            top: if y == 0 { 1pt + palette.rule-heavy } else if y == 1 { 0.6pt + palette.rule-heavy } else if y == 3 { 0.9pt + palette.oxblood } else { 0.35pt + palette.rule-light },
            bottom: if y == 3 { 0.9pt + palette.oxblood } else { 0.8pt + palette.rule-heavy },
            left: none,
            right: none,
          ),
          table.header(
            text(font: fonts.sans, size: 7.5pt, weight: "semibold")[Code / Alias Ledger [1]],
            text(font: fonts.sans, size: 7.5pt, weight: "semibold")[Tier [2]],
            text(font: fonts.sans, size: 7.5pt, weight: "semibold")[Distance [3]],
            text(font: fonts.sans, size: 7.5pt, weight: "semibold")[Regime & Decoder],
            text(font: fonts.sans, size: 7.5pt, weight: "semibold")[Reported LER / State [5]],
          ),
          // Row 1
          [
            *Toric ($L = 5$)* \
            #text(font: fonts.mono, size: 6.6pt, fill: palette.muted)[periodic square lattice]
          ],
          [#tag-sm("Tier 1 · Gold")],
          [
            $d_"code" = 5$ \
            #text(font: fonts.mono, size: 6.6pt, fill: palette.slate)[exact · proved]
          ],
          [Code-capacity depol.; MWPM],
          [
            $p_"th" approx 10.9%$ \
            #tag-sm("reviewed · R14")
          ],
          // Row 2
          [
            *Gross `[[144,12,12]]`* \
            #text(font: fonts.mono, size: 6.6pt, fill: palette.slate)[≡ BB-144 (same H_X,H_Z)]
          ],
          [#tag-sm("Tier 1 · Gold")],
          [
            $d_"circ" <= 12$ \
            #text(font: fonts.mono, size: 6.6pt, fill: palette.oxblood)[upper_bound]
          ],
          [Circuit-level depol.; BP+OSD (w=6)],
          [
            $P_L (12) approx 2 times 10^(-6)$ at $p=10^(-3)$ \
            #tag-sm("reviewed · R14")
          ],
          // COMPARABILITY GUARD BANNER ROW (Row 3)
          table.cell(colspan: 5)[
            #text(font: fonts.sans, size: 7.3pt, weight: "semibold", fill: palette.oxblood)[
              COMPARABILITY GUARD [4] — Cross-row ranking blocked below:
            ]
            #h(4pt)
            #text(font: fonts.serif, size: 7.5pt, fill: palette.ink)[
              Rows above report simulated depolarizing models; rows below introduce erasure bias / physical hardware noise or carry invalidated upstream bounds.
            ]
          ],
          // Row 4
          [
            *Gross `[[144,12,12]]`* \
            #text(font: fonts.mono, size: 6.6pt, fill: palette.muted)[same check matrix]
          ],
          [#tag-sm("Tier 1 · Gold")],
          [
            $d_"circ" <= 12$ \
            #text(font: fonts.mono, size: 6.6pt, fill: palette.oxblood)[stale: v2 err.]
          ],
          [Circuit-level erasure + idle; BP+OSD],
          [
            `null (unreported)` \
            #text(font: fonts.serif, style: "italic", size: 7pt, fill: palette.muted)[Open empirical gap]
          ],
          // Row 5
          [
            *Rotated Surface ($d=5$)* \
            #text(font: fonts.mono, size: 6.6pt, fill: palette.muted)[hardware device exp.]
          ],
          [#tag-sm("Tier 2 · Silver", col: palette.muted)],
          [
            $d_"code" = 5$ \
            #text(font: fonts.mono, size: 6.6pt, fill: palette.muted)[d_circ: unknown]
          ],
          [Physical hardware; leakage + crosstalk],
          [
            $epsilon_L approx 2.9 times 10^(-3)$/rd \
            #tag-sm("digitized_from_figure", col: palette.muted)
          ],
        )
      },
      // CALLOUT LEGEND (5 NUMBERED MECHANISMS)
      block(
        width: 100%,
        fill: palette.wash,
        stroke: 0.45pt + palette.rule,
        inset: (x: 8pt, y: 6pt),
      )[
        #grid(
          columns: (1fr, 1fr),
          column-gutter: 12pt,
          row-gutter: 4pt,
          text(font: fonts.serif, size: 7.7pt, fill: palette.secondary)[
            *[1] Alias Ledger:* Typed equivalence (`same_check_matrix`) links names across papers without erasing provenance.
          ],
          text(font: fonts.serif, size: 7.7pt, fill: palette.secondary)[
            *[2] Provenance Tier:* Native TeX tables (*Tier 1*) and digitized hardware plots (*Tier 2*) remain visibly distinct.
          ],
          text(font: fonts.serif, size: 7.7pt, fill: palette.secondary)[
            *[3] Bound Direction:* Equality ($= 5$) and existential witnesses ($<= 12$) never merge in `d >= d_0` filters.
          ],
          text(font: fonts.serif, size: 7.7pt, fill: palette.secondary)[
            *[4] Comparability Guard & [5] Typed Gaps:* Blocks apples-to-oranges ranking and flags `unreported` or `stale` cells explicitly.
          ],
        )
      ],
    )
  }
)
