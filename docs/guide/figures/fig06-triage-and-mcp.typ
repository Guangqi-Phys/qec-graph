// Figure 6.1 — Dual-Loop Research Workbench: Human Triage & Citation Export vs. Bounded MCP Session
// Auto-equalized two-column duotone schematic anchored on one immutable release R_t.

#import "../template/theme.typ": palette, fonts, small-kicker
#import "../template/components.typ": figure-frame

#let r-arr(color: palette.slate, len: 10pt) = box(baseline: -1pt)[
  #stack(
    dir: ltr,
    spacing: 0pt,
    align(horizon, line(start: (0pt, 0pt), end: (len, 0pt), stroke: 0.75pt + color)),
    polygon(fill: color, (0pt, 0pt), (0pt, 3.8pt), (3.8pt, 1.9pt)),
  )
]

#let d-arr(color: palette.slate) = align(center)[
  #stack(
    dir: ttb,
    spacing: 0pt,
    line(start: (0pt, 0pt), end: (0pt, 7pt), stroke: 0.75pt + color),
    polygon(fill: color, (0pt, 0pt), (3.8pt, 0pt), (1.9pt, 3.8pt)),
  )
]

#let fig06-triage-and-mcp() = figure-frame(
  "6.1",
  "Dual-Loop Research Workbench: Zero-Friction Human Triage and Bounded Read-Only MCP",
  [
    Both human curation (left) and agentic research (right) anchor on the same immutable machine release $R_t$. On the left, side-by-side verbatim source comparison compresses expert effort into single-step adjudication, publishing a new hash-bound release $R_(t+1)$ and exporting guarded LaTeX prose. On the right, an external research agent cycles through a compact read-only MCP surface constrained by explicit depth, node, and character budgets.
  ],
  {
    set par(justify: false, leading: 0.46em)
    set text(hyphenate: false)
    stack(
      dir: ttb,
      spacing: 7pt,
      // SHARED ANCHOR BAR
      block(
        width: 100%,
        fill: palette.wash-deep,
        stroke: 0.8pt + palette.slate,
        inset: (x: 9pt, y: 5pt),
      )[
        #align(center)[
          #text(font: fonts.mono, size: 7.5pt, weight: "semibold", fill: palette.slate)[
            PINNED IMMUTABLE MACHINE RELEASE $R_t$  (SourceGraph · LemmaGraph · DataGraph · AlgebraGraph · ThoughtsGraph)
          ]
        ]
      ],
      // TWO AUTO-EQUALIZED WORKBENCH LOOPS
      table(
        columns: (1.06fr, 12pt, 1fr),
        inset: (x, y) => if x == 1 { 0pt } else { 8pt },
        align: (x, y) => if x == 1 { center + horizon } else { left + top },
        fill: (x, y) => if x == 1 { none } else { palette.wash },
        stroke: (x, y) => if x == 1 { none } else { (top: 1.4pt + palette.slate, rest: 0.45pt + palette.rule) },
        // LEFT: HUMAN TRIAGE & WRITING LOOP
        [
          #small-kicker("(a) Human Triage & Guarded Export", color: palette.slate)
          #v(6pt)
          #block(width: 100%, fill: palette.white, stroke: 0.55pt + palette.rule-heavy, inset: 6pt)[
            #text(font: fonts.sans, size: 7.6pt, weight: "semibold", fill: palette.ink)[Split-Pane Adjudication View]
            #v(4pt)
            #grid(
              columns: (1fr, 1fr),
              gutter: 4pt,
              block(width: 100%, fill: palette.wash, stroke: 0.4pt + palette.rule, inset: 4.5pt)[
                #text(font: fonts.mono, size: 6.5pt, fill: palette.slate)[SOURCE · paper\@v1:L412] \
                #text(font: fonts.serif, size: 7.2pt, fill: palette.secondary)[“...heuristic search yields a weight-5 logical Pauli...”]
              ],
              block(width: 100%, fill: palette.wash, stroke: 0.4pt + palette.rule, inset: 4.5pt)[
                #text(font: fonts.mono, size: 6.5pt, fill: palette.oxblood)[PROPOSED · AI skill v7] \
                #text(font: fonts.mono, size: 6.7pt, fill: palette.ink)[relation: exact? \ value: 5]
              ],
            )
            #v(4.5pt)
            #grid(
              columns: (1fr, 1fr, 1fr, 1fr),
              gutter: 3pt,
              ..for act in ("Verify", "Narrow ≤", "Reject", "Dissent") {
                (
                  block(width: 100%, fill: palette.white, stroke: 0.45pt + palette.slate, inset: (y: 2pt))[
                    #align(center)[#text(font: fonts.sans, size: 6.6pt, weight: "semibold", fill: palette.slate)[#act]]
                  ],
                )
              },
            )
          ]
          #v(3pt)
          #d-arr(color: palette.slate)
          #v(3pt)
          #block(width: 100%, fill: palette.white, stroke: 0.55pt + palette.slate, inset: (x: 6.5pt, y: 4.5pt))[
            #text(font: fonts.sans, size: 7.5pt, weight: "semibold", fill: palette.slate)[Output A · Signed Release $R_(t+1)$] \
            #text(font: fonts.serif, size: 7.4pt, fill: palette.secondary)[Hash-bound review committed; `relation` narrowed to `upper_bound`.]
          ]
          #v(3pt)
          #d-arr(color: palette.slate)
          #v(3pt)
          #block(width: 100%, fill: palette.white, stroke: (left: 1.8pt + palette.slate, rest: 0.45pt + palette.rule), inset: (x: 6.5pt, y: 4.5pt))[
            #text(font: fonts.sans, size: 7.5pt, weight: "semibold", fill: palette.ink)[Output B · Guarded LaTeX Citation Export] \
            #text(font: fonts.mono, size: 6.7pt, fill: palette.slate)[`$d \le 5$` (upper bound only) + BibTeX + anchor hash]
          ]
        ],
        // CENTER DIVIDER
        [#line(start: (0pt, 0pt), end: (0pt, 40pt), stroke: 0.45pt + palette.rule)],
        // RIGHT: BOUNDED READ-ONLY MCP LOOP
        [
          #small-kicker("(b) Bounded Read-Only MCP Session", color: palette.slate)
          #v(6pt)
          #block(width: 100%, fill: palette.white, stroke: 0.55pt + palette.rule-heavy, inset: (x: 6.5pt, y: 4.5pt))[
            #text(font: fonts.mono, size: 7pt, weight: "semibold", fill: palette.slate)[Step 1 · Resolve Identity] \
            #text(font: fonts.mono, size: 6.8pt, fill: palette.secondary)[qec_list_papers / qec_query_codes] \
            #text(font: fonts.serif, size: 7.3pt, fill: palette.muted)[Bind exact `entity_id`, `work_id`, and version first.]
          ]
          #v(3pt)
          #d-arr(color: palette.slate)
          #v(3pt)
          #block(width: 100%, fill: palette.white, stroke: 0.55pt + palette.rule-heavy, inset: (x: 6.5pt, y: 4.5pt))[
            #text(font: fonts.mono, size: 7pt, weight: "semibold", fill: palette.slate)[Step 2 · Hard Filter + Hybrid Discovery] \
            #text(font: fonts.mono, size: 6.8pt, fill: palette.secondary)[qec_query_performance / qec_search] \
            #text(font: fonts.serif, size: 7.3pt, fill: palette.muted)[Exact predicates precede ranking; source fallback on gaps.]
          ]
          #v(3pt)
          #d-arr(color: palette.slate)
          #v(3pt)
          #block(width: 100%, fill: palette.white, stroke: 0.55pt + palette.rule-heavy, inset: (x: 6.5pt, y: 4.5pt))[
            #text(font: fonts.mono, size: 7pt, weight: "semibold", fill: palette.slate)[Step 3 · Fetch Reading Unit & Trace] \
            #text(font: fonts.mono, size: 6.8pt, fill: palette.secondary)[qec_fetch / qec_get_context / qec_trace] \
            #text(font: fonts.serif, size: 7.3pt, fill: palette.muted)[Assembles definitions, hypotheses, caveats & spans.]
          ]
          #v(4pt)
          #block(width: 100%, fill: palette.oxblood-wash, stroke: (left: 1.8pt + palette.oxblood, rest: 0.45pt + palette.rule), inset: (x: 6.5pt, y: 4pt))[
            #text(font: fonts.mono, size: 6.8pt, weight: "semibold", fill: palette.oxblood)[EXPLICIT BUDGET GUARD] \
            #text(font: fonts.serif, size: 7.3pt, fill: palette.ink)[Depth, node & char limits enforced; never silently clips a theorem's hypotheses.]
          ]
        ],
      ),
    )
  }
)
