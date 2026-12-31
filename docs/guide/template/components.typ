// Monograph Editorial Components — Restrained, Academic, Booktabs-Disciplined.

#import "theme.typ": palette, fonts, sizes, small-kicker

// 1. Formal Invariant / Definition Block (hairline rules + subtle neutral wash)
#let invariant-box(label-tag: "Invariant", number: "", title: "", body) = {
  block(
    width: 100%,
    breakable: false,
    fill: palette.wash,
    stroke: (
      left: 2pt + palette.slate,
      top: 0.4pt + palette.rule,
      bottom: 0.4pt + palette.rule,
      right: none,
    ),
    inset: (left: 11pt, right: 10pt, top: 8.5pt, bottom: 8.5pt),
    above: 11pt,
    below: 11pt,
  )[
    #text(font: fonts.sans, size: 9.2pt, weight: "semibold", fill: palette.slate)[
      #label-tag #if number != "" [#number]#if title != "" [ — #title.]
    ]
    #v(4pt)
    #set text(size: sizes.small, fill: palette.ink)
    #set par(leading: 0.76em, spacing: 0.75em)
    #body
  ]
}

// 2. Worked Case Analysis Block (thin slate top/bottom rules, kept intact across pages)
#let case-study(anchor: "Anchor A", title: "", body) = {
  block(
    width: 100%,
    breakable: false,
    fill: palette.white,
    stroke: (
      top: 0.85pt + palette.slate,
      bottom: 0.85pt + palette.slate,
      left: none,
      right: none,
    ),
    inset: (x: 2pt, y: 7.5pt),
    above: 9pt,
    below: 9pt,
  )[
    #small-kicker("Case Analysis · " + anchor, color: palette.slate)
    #if title != "" [
      #h(8pt)
      #text(font: fonts.serif, size: 10.2pt, weight: "bold", fill: palette.ink)[#title]
    ]
    #v(5pt)
    #set text(size: 10pt, fill: palette.ink)
    #set par(leading: 0.78em, spacing: 0.8em)
    #body
  ]
}

// 3. Counterexample / Architectural Failure Analysis (muted oxblood hairline only)
#let counterexample-box(label-tag: "Counterexample", title: "", body) = {
  block(
    width: 100%,
    breakable: false,
    fill: palette.oxblood-wash,
    stroke: (
      left: 2pt + palette.oxblood,
      top: 0.4pt + palette.rule,
      bottom: 0.4pt + palette.rule,
      right: none,
    ),
    inset: (left: 11pt, right: 10pt, top: 8.5pt, bottom: 8.5pt),
    above: 11pt,
    below: 11pt,
  )[
    #text(font: fonts.sans, size: 9.1pt, weight: "semibold", fill: palette.oxblood)[
      #label-tag#if title != "" [ — #title.]
    ]
    #v(4pt)
    #set text(size: sizes.small, fill: palette.ink)
    #set par(leading: 0.76em, spacing: 0.72em)
    #body
  ]
}

// 4. Restrained Provenance Tier Tag (pure hairline typography, no candy fills)
#let tier-tag(tier) = {
  let label = if tier == "Gold" { "Tier 1 · Gold" }
    else if tier == "Silver" { "Tier 2 · Silver" }
    else { "Tier 3 · Bronze" }
  let stroke-col = if tier == "Gold" { palette.slate }
    else if tier == "Silver" { palette.slate-muted }
    else { palette.muted }
  box(
    fill: palette.wash,
    stroke: 0.55pt + stroke-col,
    inset: (x: 5pt, y: 2pt),
    text(font: fonts.sans, size: 7.8pt, weight: "semibold", fill: stroke-col, tracking: 0.04em, label),
  )
}

// 5. Classic LaTeX Booktabs Table (zero colored headers, zero zebra striping, pure typography)
#let booktabs-table(cols, headers, ..rows, caption: none, font-size: sizes.table) = {
  block(width: 100%, above: 9pt, below: 10pt)[
    #if caption != none {
      block(below: 4.5pt, sticky: true)[
        #set par(leading: 0.65em, justify: false)
        #text(font: fonts.sans, size: 8.6pt, weight: "semibold", fill: palette.slate)[#caption]
      ]
    }
    #set text(font: fonts.serif, size: font-size, fill: palette.ink, hyphenate: false)
    #show raw: set text(size: 8.2pt)
    #set par(leading: 0.68em, justify: false)
    #set table.cell(breakable: false)
    #table(
      columns: cols,
      inset: (x: 6pt, y: 5.4pt),
      align: left + top,
      fill: none,
      stroke: (x, y) => (
        top: if y == 0 { 1.05pt + palette.rule-heavy } else if y == 1 { 0.6pt + palette.rule-heavy } else { 0.35pt + palette.rule-light },
        bottom: 0.9pt + palette.rule-heavy,
        left: none,
        right: none,
      ),
      table.header(..headers.map(h => text(font: fonts.sans, size: 8.5pt, weight: "semibold", fill: palette.ink, h))),
      ..rows,
    )
  ]
}

// 6. Quiet Chapter-End Cross-Reference Note to Appendices
#let appendix-note(pointers) = {
  block(
    width: 100%,
    breakable: false,
    stroke: (top: 0.5pt + palette.rule, rest: none),
    inset: (top: 6pt, bottom: 2pt),
    above: 9pt,
    below: 2pt,
  )[
    #set par(leading: 0.68em, justify: false)
    #small-kicker("Companion Appendices", color: palette.slate)
    #h(8pt)
    #text(font: fonts.serif, size: 9.2pt, fill: palette.secondary)[#pointers]
  ]
}

// 7. Monograph Figure Frame (sharp architectural framing, scaled diagram code/math, generous caption)
#let figure-frame(number, title, caption, body) = {
  block(
    width: 100%,
    breakable: false,
    above: 11pt,
    below: 11pt,
  )[
    #block(
      width: 100%,
      fill: palette.white,
      stroke: (top: 0.8pt + palette.rule-heavy, bottom: 0.8pt + palette.rule-heavy, left: none, right: none),
      inset: (x: 4pt, y: 10pt),
    )[
      #show raw: set text(size: 7pt)
      #show math.equation: set text(size: 8.2pt)
      #body
    ]
    #v(6pt)
    #set par(leading: 0.7em, justify: true)
    #text(font: fonts.sans, size: 8.8pt, weight: "semibold", fill: palette.ink)[Figure #number — #title.]
    #h(4pt)
    #text(font: fonts.serif, size: sizes.caption, fill: palette.secondary)[#caption]
  ]
}
