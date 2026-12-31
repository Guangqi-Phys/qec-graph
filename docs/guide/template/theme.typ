// Monograph Visual Design System — Low-Saturation Academic & Engineering Press Aesthetic
// Inspired by Cambridge/MIT Press monographs and classic LaTeX booktabs typography.

#let palette = (
  // Neutral ink scale (90%+ of the page)
  ink: rgb("#181B1E"),        // Deep charcoal primary text
  secondary: rgb("#3E454C"),  // Secondary prose / subtitles
  muted: rgb("#5C646B"),      // Captions, metadata, labels
  subtle: rgb("#7B828A"),     // Running headers, light annotations
  rule-heavy: rgb("#2C343B"), // Booktabs top/bottom rules
  rule: rgb("#C8CDD2"),       // Midrules and hairlines
  rule-light: rgb("#E2E5E8"), // Subtle internal dividers
  wash: rgb("#F6F7F8"),       // Barely-there neutral stone surface
  wash-deep: rgb("#ECEFF2"),  // Slightly deeper neutral for schematic headers
  white: rgb("#FFFFFF"),

  // Single restrained primary accent: Deep Prussian Slate (low saturation, low lightness)
  slate: rgb("#253746"),
  slate-muted: rgb("#4A5D6C"),
  slate-wash: rgb("#F3F5F7"),

  // Single restrained secondary accent: Muted Oxblood Umber (hairlines & counterexamples only)
  oxblood: rgb("#6E3232"),
  oxblood-wash: rgb("#FAF8F8"),
)

#let fonts = (
  serif: ("STIX Two Text", "Libertinus Serif", "Georgia"),
  math: ("STIX Two Math", "New Computer Modern Math"),
  sans: ("Avenir Next", "Helvetica Neue", "Arial"),
  mono: ("JetBrains Mono", "Menlo", "DejaVu Sans Mono"),
)

#let sizes = (
  body: 11pt,
  small: 9.6pt,
  table: 9.3pt,
  caption: 9.2pt,
  footnote: 8.6pt,
  mono: 9.1pt,
)

#let small-kicker(body, color: palette.muted) = text(
  font: fonts.sans,
  size: 8.2pt,
  weight: "medium",
  fill: color,
  tracking: 0.1em,
  upper(body),
)

#let term(body) = text(
  font: fonts.mono,
  size: 8.8pt,
  fill: palette.slate,
  body,
)
