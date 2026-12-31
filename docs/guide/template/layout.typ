// Monograph page geometry, breathable typography, running headers/footers, chapter openers.

#import "theme.typ": palette, fonts, sizes, small-kicker

#let meta = toml("../book.toml")

#let part-state = state("current-part", "")
#let chapter-state = state("current-chapter", "")

#let book-doc(title-override: none, body) = {
  set document(
    title: if title-override != none { title-override } else {
      meta.book.title + " — " + meta.book.subtitle
    },
    description: meta.book.tagline,
    author: "QEC Graph Project",
  )

  set text(
    font: fonts.serif,
    size: sizes.body,
    lang: "en",
    fill: palette.ink,
    hyphenate: true,
  )

  show math.equation: set text(font: fonts.math, size: sizes.body)
  show math.equation.where(block: true): set block(above: 11pt, below: 11pt)

  show raw: set text(font: fonts.mono, size: sizes.mono, fill: palette.slate)
  show raw.where(block: false): it => box(
    fill: palette.wash,
    inset: (x: 2.5pt, y: 0.5pt),
    outset: (y: 1pt),
    radius: 1pt,
    it,
  )

  // Generous scholarly book leading and paragraph rhythm
  set par(
    leading: 0.82em,
    spacing: 1.05em,
    justify: true,
  )

  set list(
    indent: 1.2em,
    body-indent: 0.55em,
    spacing: 0.65em,
    marker: text(fill: palette.slate-muted, size: 8.5pt, "–"),
  )
  set enum(
    indent: 1.2em,
    body-indent: 0.55em,
    spacing: 0.65em,
  )

  set footnote.entry(
    separator: line(length: 32%, stroke: 0.5pt + palette.rule),
    gap: 0.5em,
  )
  show footnote.entry: set text(size: sizes.footnote, fill: palette.secondary)
  show footnote.entry: set par(leading: 0.68em)

  show link: set text(fill: palette.slate)

  set page(
    paper: "a4",
    margin: (x: 25mm, top: 25mm, bottom: 25mm),
    header-ascent: 32%,
    footer-descent: 32%,
    header: context {
      let pg = here().page()
      if pg <= 1 { return }
      let has-ch = query(heading.where(level: 1)).any(h => h.location().page() == pg)
      if has-ch { return }
      let ch = chapter-state.get()
      let pt = part-state.get()
      block(width: 100%, below: 6pt)[
        #grid(
          columns: (auto, 1fr),
          column-gutter: 12pt,
          align: (left + bottom, right + bottom),
          text(font: fonts.sans, size: 7.5pt, fill: palette.subtle, tracking: 0.07em)[
            #if pt != "" { upper(pt) } else { upper(meta.book.title) }
          ],
          text(font: fonts.serif, style: "italic", size: 8.6pt, fill: palette.muted)[#ch],
        )
        #v(3pt)
        #line(length: 100%, stroke: 0.4pt + palette.rule)
      ]
    },
    footer: context {
      let pg = here().page()
      if pg <= 1 { return }
      block(width: 100%)[
        #line(length: 100%, stroke: 0.4pt + palette.rule-light)
        #v(4pt)
        #text(font: fonts.sans, size: 7.6pt, fill: palette.subtle, tracking: 0.03em)[
          #meta.book.title · #meta.book.subtitle
        ]
        #h(1fr)
        #text(font: fonts.serif, size: 9.5pt, fill: palette.ink)[#pg]
      ]
    },
  )

  // Classic restrained academic headings
  show heading.where(level: 1): it => {
    set text(font: fonts.serif, size: 22pt, weight: "bold", fill: palette.ink, hyphenate: false)
    set par(justify: false, leading: 0.52em)
    block(above: 0pt, below: 0.55em, sticky: true, it.body)
  }

  show heading.where(level: 2): it => {
    set text(font: fonts.sans, size: 12.2pt, weight: "semibold", fill: palette.slate, hyphenate: false)
    set par(justify: false, leading: 0.55em)
    block(above: 1.55em, below: 0.55em, sticky: true, it.body)
  }

  show heading.where(level: 3): it => {
    set text(font: fonts.serif, size: 11pt, weight: "bold", fill: palette.ink)
    set par(justify: false)
    block(above: 1.05em, below: 0.35em, sticky: true, it.body)
  }

  body
}

// Restrained scholarly chapter opener with dignified top sinkage
#let chapter-opener(
  part-label: none,
  number: "1",
  title: "",
  short-title: none,
  deck: "",
  id: none,
) = {
  if part-label != none {
    part-state.update(part-label)
  }
  let running = if short-title != none { short-title } else { title }
  chapter-state.update("Chapter " + number + " — " + running)
  pagebreak(weak: true)

  v(14pt)
  block(width: 100%, below: 16pt)[
    #if part-label != none {
      small-kicker(part-label, color: palette.subtle)
      v(4pt)
    }
    #text(font: fonts.sans, size: 9pt, weight: "semibold", fill: palette.slate, tracking: 0.12em)[
      CHAPTER #number
    ]
    #v(6pt)
    #let h1 = heading(level: 1, title)
    #if id != none [#h1 #label(id)] else [#h1]
    #v(4pt)
    #line(length: 100%, stroke: 0.9pt + palette.slate)
    #if deck != "" {
      v(9pt)
      set par(leading: 0.72em, justify: false)
      text(font: fonts.serif, style: "italic", size: 10.8pt, fill: palette.secondary)[#deck]
    }
  ]
}
