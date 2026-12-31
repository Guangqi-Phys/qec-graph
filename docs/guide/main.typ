// QEC Graph — Complete Main Volume Assembly (Front Matter + Chapters 1–10)
// Compile from repository root:
//   typst compile --root . docs/guide/main.typ build/guide/qec-graph-user-guide.pdf

#import "template/layout.typ": book-doc

#show: book-doc.with()

#include "main/00-front-matter.typ"
#include "main/01-epistemic-crisis.typ"
#include "main/02-first-principles.typ"
#include "main/03-four-graphs.typ"
#include "main/04-living-surveys.typ"
#include "main/05-discovery-engine.typ"
#include "main/06-curation-and-mcp.typ"
#include "main/07-executable-and-formal.typ"
#include "main/08-evolution-and-federation.typ"
#include "main/09-epistemic-kernel.typ"
#include "main/10-boundaries-and-gateway.typ"
