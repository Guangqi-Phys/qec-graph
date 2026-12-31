# QEC Graph — System Design

> **Status: Current authoritative design (0.6.x).** This is the only active design document.

> **English** · [中文](DESIGN.zh-CN.md)

| | |
|---|---|
| **Status** | Current authoritative design (0.6.x) |
| **Reviewed** | 2026-11-13 |
| **Supersedes** | The earlier architecture, graph-contract, data-formats, incremental, MCP and CodeGraph design pages. Lean integration was removed; see §10. |
| **Implementation** | `qecgraph/`, `tests/`, `tools/`, `validation/` |

This document is the single source of truth for the system's architecture, data contracts, evidence semantics, publication protocol, query/MCP surface, human view, and the product boundary. If code, tests, and this document disagree, the executable behavior and its verification are the current state; update this document in the same change that alters the design. Do not create a second design page for a new idea: extend this document or record a superseding decision here.

| Status | Meaning |
|---|---|
| **Implemented** | Present in the package and covered by tests or recorded verification. |
| **Usable** | Meets the real-paper and independent human acceptance contract in §16.8; never inferred from tests alone. |
| **Partial** | The mechanism exists but a documented part is missing or limited. |
| **Not implemented** | A design goal with no executable implementation. Never describe it as available. |
| **Historical** | Superseded material is available in Git history only, not in the current documentation tree. |

---

## On this page

- [1. Scope and non-goals](#1-scope-and-non-goals)
- [2. System overview](#2-system-overview)
- [3. Authority, storage, and publication](#3-authority-storage-and-publication)
- [4. Data contracts](#4-data-contracts)
- [5. Source extraction](#5-source-extraction)
- [6. Review, evidence, and query eligibility](#6-review-evidence-and-query-eligibility)
- [7. Workspace transaction and publication protocol](#7-workspace-transaction-and-publication-protocol)
- [8. Query, CLI, and MCP contract](#8-query-cli-and-mcp-contract)
- [9. Human view](#9-human-view)
- [10. Lean integration removed](#10-lean-integration-removed)
- [11. CodeGraph reference and third-party attribution](#11-codegraph-reference-and-third-party-attribution)
- [12. Invariants and failure cases](#12-invariants-and-failure-cases)
- [13. Current limits and non-goals](#13-current-limits-and-non-goals)
- [14. Verification and change rules](#14-verification-and-change-rules)
- [15. AI integration](#15-ai-integration)
- [16. Searchable knowledge and implementation roadmap](#16-searchable-knowledge-and-implementation-roadmap)
- [Appendix A — Decision record (supersedes the standalone ADRs for current behavior)](#appendix-a--decision-record-supersedes-the-standalone-adrs-for-current-behavior)
- [Appendix B — Primary references](#appendix-b--primary-references)

## 1. Scope and non-goals

QEC Graph turns LaTeX papers and explicit QEC research records into a provenance-preserving local workspace. It is designed for five questions:

1. Where exactly was a statement, definition, proof, table, or parameter written?
2. What does the source claim, what is explicitly recorded, what was reviewed, and what was computed?
3. Which codes, check-matrix representations, circuits, noise models, decoders, experiments, and software versions are connected to a result?
4. What can be handed to a read-only agent without silently turning candidates, upper bounds, or author claims into facts?
5. Which problems, motivations, approaches and open questions does a paper express, and how do they connect to its results and prior work?

**It is not:**

- a TeX engine, PDF/OCR pipeline, or a replacement for reading the paper;
- a mathematical proof assistant or a distance solver for large codes;
- a claim that a paper's theorem is true, that a Lean declaration matches the prose, or that a reported LER is reproducible;
- a multi-writer or distributed database; or
- a service that executes source code, TeX, or Lean on read.

The executable scope is the Python package, CLI, local MCP server, Obsidian renderer, and the store/corpus surfaces.

---

## 2. System overview

### 2.1 Primary flow: workspace

```mermaid
flowchart LR
    Inputs["inputs/ source packages"] --> Archive["archive/ bytes + receipts"]
    Archive --> Extract["LaTeX extraction + source registry"]
    Extract --> Records["paper_version + parameter mentions"]
    Extract --> Proposals["optional AI proposals"]
    Manual["explicit research import"] --> Validate["candidate release validation"]
    Records --> Validate
    Proposals --> Validate
    Validate --> Machine["machine/ immutable release"]
    Machine --> CLI["CLI query"]
    Machine --> MCP["read-only MCP"]
    Machine --> Human["human/YYYY/MM/*_thoughts.md"]
```

A workspace is a local directory with a single writer. `init` creates the layout; `sync` archives and processes inbox packages; `rebuild` rechecks the complete archive; `status`, `validate`, and `doctor` are read-mostly inspection commands. A successful transaction publishes an immutable machine release and then renders a separate human view. Query and MCP sessions pin a release and never read a moving `CURRENT` mid-session.

### 2.2 From one paper to one answer

1. Put `paper.tar.gz` in `inputs/`; run `qec-graph workspace sync --workspace /path/to/workspace`. The writer claims a copy, archives the exact package under `archive/blobs/sha256/`, and records its receipt.
2. Verified extraction creates `sources/<tree-hash>/` and a managed store under `machine/source_snapshots/`. It registers the paper version and literal parameter mentions. It does **not** resolve code/decoder/noise/experiment identities automatically.
3. With explicit `[ai].allow_source_upload = true`, enabled skills and credentials, optional extraction writes four kinds of proposed artifacts under `machine/ai/proposals/`. Validated outputs also publish directly as `ai_extraction` research records marked `ai_extracted`. The recorded items retain their paper version, line references and model provenance. Reported labels remain paper-local, and unbound mentions do not enter exact code or performance filters.
4. Validation binds sources, records and registered review hashes in `machine/states/<release>.json`; atomic replacement of `CURRENT.json` publishes it. Only then may the claimed input be consumed. A failed required step retains the prior release; an unavailable optional retrieval projection may publish as `stale` with keyword fallback.
5. Human rendering reads that fixed release. A research MCP client calls `qec_list_papers`, `qec_search`, then `qec_fetch` or `qec_get_context` with returned handles. It receives source locations, proposed/reviewed status and explicit missing components. An answer cites those locations; a search hit is not mathematical verification.

The writer first publishes the structure and completes eligible claims. Optional semantic extraction runs outside the writer locks. Pending work is derived from the published source bindings and can be retried by sync. Publication reacquires the locks and checks the pinned release and configuration before publishing AI results. AI needed to resolve an entry point or recover source structure runs during the structural transaction.

### 2.3 Workspace interface

The knowledge base reads workspace releases. The standalone splitter exports LaTeX fragments.

### 2.4 Runtime and deployment

- Python 3.11+ on a POSIX filesystem; SQLite with FTS5.
- `pylatexenc==2.10` and `jsonschema==4.26.0` are runtime dependencies.
- Installation: standalone executable from GitHub Releases, local wheel/sdist, or `pip install -e .` from a checkout.
- The research Compose profile and the macOS read-only MCP isolation profile are release checks; re-run them with the commands in `validation/README.md`. The Linux profile uses an alternate local Ubuntu base because the default Docker Hub lookup timed out. Do not claim a generic Docker Hub build or Windows support without a new verification.
- The package is versioned independently from graph/record schemas. `qec-graph --version` is authoritative for the installed package version.

### 2.5 Module boundaries

```mermaid
flowchart TB
    CLI["CLI / splitter entry points"] --> APP["workspace, store, corpus, review, research"]
    MCP["read-only MCP"] --> APP
    APP --> CORE["parser, graph, query, validators, coordinates"]
    APP --> OUTPUT["human renderer, SQLite/FTS5, machine release"]
```

| Layer | Modules | Rule |
|---|---|---|
| Entry points | `qecgraph/cli`, `qecgraph/mcp/server.py`, `qecgraph/source/splitter.py` | May import application modules; package import must not load the CLI |
| Application | `store.py`, `workspace.py`, `workspace_*.py`, `registry.py`, `query.py`, `domain/*` | Own transactions and policy; do not import development layers |
| Kernel | `core/graph.py`, `core/transactions.py`, `core/coordinates.py`, `source/*`, `validators/*` | Pure or local side effects; no tests/tools/validation imports |
| Output | `render/human.py`, `domain/status.py`, `domain/software.py`, `mcp/*` | Render/read from a pinned release; never write back through `human/` |

The architecture test in `tests/contracts/tooling/test_architecture.py` enforces the import boundary.
Implementation now lives under `core/`, `source/`, `domain/`, `render/`, and `mcp/`;
`store.py` and `workspace.py` own snapshot and workspace publication. The splitter
and MCP executable modules are `qecgraph.source.splitter` and `qecgraph.mcp.server`.

---

## 3. Authority, storage, and publication

### 3.1 One editable owner per field

| Layer | Authoritative content | May be edited? | Rebuildable? |
|---|---|---|---|
| Raw assets | Original paper/TeX packages, PDFs, matrices, certificates, Lean source at a fixed commit | No (append a new version) | No |
| Human records | `research` JSON, review bindings, explicit relations, assets manifest | Yes, through explicit records/transactions | No |
| Execution evidence | Build logs, exports, computed checks, run outputs | No after publication | No |
| Query projections | `graph.json`, views, SQLite/FTS5, human pages | No | Yes |

Markdown explains decisions; it does not own QEC facts. YAML is an import/template format, not a second editable truth. SQLite and generated graph views are rebuildable and must never be patched to change a fact.

The machine release is the only authoritative state a query or MCP session may consume. The human view is a rendering of a pinned release, not a new knowledge source. A reviewer or agent must not write back through the human view.

### 3.2 Workspace layout

```text
workspace/
├── qecgraph.toml                 # workspace id, limits, explicit source metadata
├── inputs/                       # claimed inbox; successful packages are consumed
│   └── .processing/              # durable claims for crash recovery
├── archive/
│   ├── blobs/sha256/<hash>       # original package bytes
│   └── receipts/<job>.json       # claim/archive receipt
├── sources/<tree-hash>/          # verified expanded source tree
├── machine/
│   ├── CURRENT.json              # published release pointer
│   ├── states/<release>.json     # immutable registry state
│   ├── operational/status.json   # sanitized operational projection
│   ├── source_snapshots/         # managed stores: sources, graph, views, SQLite
│   ├── research/                 # revisioned research JSON
│   ├── ai/proposals/             # four skill outputs, proposed only
│   ├── derived/normalizations/   # original-byte projections and source maps
│   ├── retrieval/        # optional JSON vector/chunk projections
│   ├── assets/                   # registered data and evidence assets
│   └── .writer.lock              # single-writer lock
├── human/
│   └── YYYY/MM/
│       └── Surname_First_Two_thoughts.md
└── .qecgraph/                    # claim/rotation/staging internals
```

Queries and MCP accept current workspace releases. Replay archived packages in a fresh workspace when replacing an older release format. Keep the original archive in place.

### 3.3 Identity is not a hash, title, or parameter tuple

| Concept | Meaning | Not interchangeable with |
|---|---|---|
| `work_id` | A paper/work identity | source version, file, title |
| `source_version_id` | A specific version of a work | package archive hash |
| source occurrence | A parser block at an exact span in a source version | normalized claim |
| entity `id` | Stable domain object identity | `[[n,k,d]]`, label, file name |
| `revision` | A content state of an entity | package release |
| `content_sha256` | Exact serialized content | object identity |
| `snapshot_id` / `release_id` | One extraction or publication state | paper version |
| asset ID | Content-addressed managed bytes | source file path |

Duplicate labels are ambiguous and must be resolved with an exact ID. Missing records do not prove that an object does not exist. `[n,k,d]` equality does not prove code identity; construction, check-matrix representation, logical basis, and evidence stay separate.

---

## 4. Data contracts

### 4.1 Schema families

| Schema | Use | Location |
|---|---|---|
| `qecgraph.research` | Workspace research records, including the derived `ai_extraction` kind | `qecgraph/validators/schemas/research.schema.json` |
| `qecgraph.graph` | Extraction graph and SourceGraph/LemmaGraph/DataGraph projections | `qecgraph/validators/schemas/graph.schema.json` |
| `qecgraph.annotations` | Human/AI additions to an extraction store | packaged schema |

Unknown schemas are rejected; no older format is reinterpreted with the current fields. Package version and data format move independently. The canonical schemas are packaged resources; do not create a second editable copy at the repository root.

### 4.2 Research record envelope

A `research` record carries:

- `schema`, `id`, `revision`, `kind`, `is_synthetic`;
- `data` with kind-specific fields;
- `field_evidence` mapping each field pointer (`/data/<field>`) to evidence status and provenance;
- optional review/envelope fields as defined by the schema.

Rules:

- A missing value is `null` with an explicit unknown status/reason; it is not `false`, `0`, or an empty list.
- A known value must not silently replace a conflicting source claim. Preserve the conflict and its conditions.
- `source_reported`, `computed_exact`, `certificate_checked`, and `lean_build` are distinct evidence kinds.
- A field-level source locator must resolve to a registered version and a verbatim span.
- Structural/schema validation is not mathematical verification, and neither is a passing test or a Lean build.
- Schema- and source-checked semantic outputs publish as research records with `origin: ai_extracted`.

### 4.3 Domain objects and required distinctions

The domain model is intentionally split; these are not interchangeable:

| Concept | Distinction |
|---|---|
| `code_family` / `construction` / `quantum_code` | A family or construction rule is not a concrete `[n,k,d]` instance |
| `classical_code` | A classical code/seed is not the quantum code derived from it |
| `check_matrix` | A stabilizer space and a particular check matrix/generator set are different objects |
| `distance_estimate` | Subject, check-matrix representation, metric, sector, direction, assumptions, method, conditions, evidence |
| `syndrome_measurement_circuit` | Circuit distance and code distance are different; depth must state its counting definition |
| `noise_model` / `noise_model_instance` | A channel model template is not a resolved probability point |
| `decoder` | Algorithm, software/release, parameters, and version are distinct |
| `experiment` | A paper-reported result is not an `execution_run` performed locally |
| `performance_curve` / `performance_data_point` | A point belongs to one experiment/curve/metric revision; no cross-experiment ranking |
| `hardware_model` / `execution_environment` | Hardware claims and simulation CPU/GPU environments are separate |
| `software_usage` | Mention, citation, source-reported use, and locally observed use are different evidence levels |
| `catalog_source` | A software catalog entry is not an installed/tested release |
| `research_thought` | A quoted author statement or attributed interpretation is not a verified result or inferred proof dependency |

Required minimums include:

- `quantum_code`: code type and `n`/`k` (or explicit unknown reason), construction reference, check-matrix representations.
- `check_matrix`: parent code, check matrices/assets, index/bit-order conventions, reconstruction status.
- `distance_estimate`: exact subject/metric/sector, relation (`exact`/`lower_bound`/`upper_bound`/`interval`), bounds, assumptions, method, evidence.
- `syndrome_measurement_circuit`: representation, scheduling, ancillas, rounds, boundaries, observables; depth metrics with explicit units/definitions.
- `noise_model`: channels, locations, probability parameters, temporal/spatial correlations, boundaries; idle/loss/erasure/leakage are separate and `unknown` when unevidenced.
- `experiment`: exact code/check-matrix representation/circuit/noise-model instance/decoder/metric/source revisions.
- `performance_data_point`: experiment, noise-model instance, metric, value, coordinates, shots/discards/uncertainty, selection policy; no interpolation across curves.
- `software_usage`: usage kind, project, release (or explicit unknown), and source/experiment binding.
- `research_thought`: category, statement, attribution, exact source quotation and paper-version reference; real records bind statement and quotation to the same source span.

Check weight always binds to the actual check-matrix representation and check set, including sector (`X`/`Z`/`mixed`), scope (`stabilizer`/`gauge`/`measured`), and min/max/mean/histogram. In a symplectic representation, a `Y` contributes one support position.

### 4.4 Relations and edge states

Source-graph kinds and edge contracts live in `qecgraph/core/relations.py` and are enforced by `qecgraph/validators/__init__.py`. Research relation fields are declared in the research schema, with target kinds mapped by `qecgraph.domain.research.RELATIONS`. Common edges:

- structural: `contains`, `defined_in`, `includes`, `uses_resource`;
- textual: `references`, `cites`, `describes`;
- mathematical: `depends_on_declared`, `depends_on_candidate`, `depends_on_reviewed`, `proof_of`, `proof_of_candidate`, `normalizes_to`;
- data: `has_check_matrix`, `has_matrix`, `instance_of`, `generated_by`;
- experiments: `uses_circuit`, `uses_noise`, `uses_decoder`, `reports`, `supports`, `contradicts`;
- catalogs: `catalog:*` preserve imported meaning; they do not become proof edges.
- thoughts: `addresses_refs`, `motivated_by_refs`, `extends_refs`, `contradicts_refs` link thoughts; `related_refs` links research objects. Each target includes its exact revision.

Each edge keeps `source`, `target`, `relation`, `status`, and `evidence`.

- `observed` — syntax/parse observation.
- `declared` — author or metadata claim.
- `candidate` — a hypothesis; not a confirmed dependency.
- `reviewed` — bound to an explicit review and exact inputs.
- `stale`, `unbound_review`, `unresolved` — not eligible for default dependency/context answers.

`references` is not a proof dependency. A proof's `uses` may be promoted only when the proof target is explicit; if the target is a candidate, the promoted edge is candidate too. Default traversal filters inactive states; explicit audit `show` may display them. Citation cycles are legal; only active reviewed logical-dependency SCCs are reported for judgment. Include cycles are a parser diagnostic, not a mathematical cycle.

### 4.5 Source coordinates and hashes

- File identity and asset identity use SHA-256 of the original bytes.
- Text spans use decoded Unicode code points, half-open `[char_start, char_end)`; lines are 1-based and inclusive at the end.
- Byte offsets, character offsets, PDF page numbers, and source line numbers are never mixed.
- Parent and child fragments may overlap; do not concatenate fragments to reconstruct the source.
- JSON canonicalization keeps an explicit protocol label. Existing protocols are not silently relabeled as RFC 8785/JCS. Array order is semantic unless the schema declares a set.
- A changed source or asset invalidates a bound review; `stale` evidence is retained, not refreshed to hide the change.

---

### 4.6 File formats and validators

Paths below are relative to `machine/`. The linked packaged schemas are authoritative; this table is an entry point, not a second schema.

| Artifact | Required identity and principal fields | Validator / boundary |
|---|---|---|
| `states/<release>.json` | `schema`, `format_version=2`, `workspace_id`, `works`, `versions` | [Registry schema](../../qecgraph/validators/schemas/registry.schema.json); accepts the current workspace format |
| `materials[archive_sha256]` | `archive_sha256`, `status`, `processing_completed`; completed entries additionally bind source version, snapshot, tree, entrypoint and work; `original_names`, config fingerprint and diagnostics retain provenance | Registry schema plus workspace validation; nested AI/diagnostic envelopes still use their own validators |
| `research/` | `id`, `revision`, `kind`, `data`, evidence; state holds registered revision hashes | [Research schema](../../qecgraph/validators/schemas/research.schema.json) |
| `datagraph/` | A per-version projection of source mentions, code links, observations and implementation sources | The registry pins the processor, source snapshot and content hash |
| `implementations/` | Proposed Python, tests and limitations or an abstention | Method, model, skill, quotation and snapshot bindings, with execution status recorded separately |
| `ai/proposals/` | Skill and version, source snapshot, output and request provenance | Skill schema and quotation validation |
| `retrieval/` | JSON binds chunk models and ranges to content-addressed float32 files | BM25 searches source independently. An unavailable optional index is marked `stale` |
| `source_snapshots/` | Store manifest, original source bytes, graph and derived views | [Graph schema](../../qecgraph/validators/schemas/graph.schema.json) plus store integrity checks; full stores and monolithic JSON remain a scale limitation |

New snapshot identity uses source/configuration and explicit `PARSER_VERSION` / `RULE_VERSION`; package-byte identity remains provenance. Dependency upgrades that can change parsing require a semantic version bump and source replay. Review bindings are never refreshed merely to remove staleness. Per-material fingerprints exclude unrelated paper and AI credential/model settings.

## 5. Source extraction

### 5.1 Parser

`qecgraph/source/parser.py` uses `pylatexenc==2.10` to recognize structural declarations without running TeX. It records:

- file bytes/hash and exact source spans;
- sections, definitions, lemmas, theorems, propositions, corollaries, conjectures, proofs, equations, tables, figures, remarks, examples;
- labels/references, literal includes/resources, macro/environment declarations;
- diagnostics for missing/ambiguous includes, unsupported syntax, path escapes, dynamic paths, and parse failures.

Braced `\href`, `\url`, and `\nolinkurl` targets preserve literal percent escapes. The visible text of a link still uses ordinary TeX parsing.

It does not expand arbitrary macros, evaluate conditionals, execute TeX, or infer mathematical truth. A partial extraction is a valid, explicitly marked snapshot; `--strict` keeps it in staging without advancing `CURRENT`.

`\uses` outside a mathematical block is preserved as a reference with a diagnostic. Formalization markup remains in original source bytes. `\def` and `\let` mark a name as defined for a later statically decidable `\ifdefined`, while their replacement text stays opaque.

Parsed kinds also include abstract, algorithm, assumption, claim, notation, acknowledgments, statement_other, title, author_block and literal bib_entry. Unique local bibliography keys resolve to exact entries; duplicates remain ambiguous. Literal BibTeX entries and explicitly included traditional .bbl files are read. Cross-paper edges require an exact match to a unique registered DOI or arXiv identifier. Fragment reads attach bounded literal macro definitions and reference previews, without macro expansion or inferred proof dependencies. Non-UTF-8 input produces an explicit unsupported-encoding diagnostic; original bytes remain archived.

### 5.2 Source block vs normalized claim

A parser theorem/lemma is a **source block**: what the document says at a fixed span. A normalized `claim` is a separate revisioned domain object with explicit statement, quantifiers, hypotheses, definitions, subject, and evidence. The two may be many-to-many; similar text or parameters never merge identities. `proof_of` points at the intended target and does not assert that the proof is valid.

### 5.3 Rules and provider proposals

The offline extractor performs two passes: locate notation/structures, then apply local wording/column rules. It produces `code_parameters_mention` proposals with exact locators and a rule version; it does not promote a table parameter into a verified quantum code, infer a distance bound, or guess code class from bracket shape.

The workspace AI pipeline (§15) can call a configured provider during sync when source upload is explicitly enabled. Validated outputs enter research as AI-extracted records with exact source bindings.

### 5.4 Offline source preparation

**Status: Compile-first preparation runs offline. Workspace sync can consume its verified material bundles.**

The material contract follows [Human.md](Human.md): retain the full paper, mathematics,
author structure, tables/figures and their conditions, references, assets and exact
original-source access. Preparation produces no QEC records, theorem judgments,
proof dependencies, nine-question answers or model requests.

The workflow is `tools/prepare_compiled.py`: archive verification and safe
unpacking → entry/build configuration → isolated native compilation → optional
verified byte projection → optional native guard observation → source syntax and
citation adaptation → normalized source export → isolated recompilation and
material validation → journaled publication. Entry sniffing can recognize ASCII
TeX boundaries in non-UTF-8 input and literal Harvmac entries; the compiler always
receives original bytes. No static body preparation or AI runs before compilation.
Entry ambiguity requires an explicit `--entry`; a package name is not a paper identity.

| Module | Responsibility |
| --- | --- |
| `preparation/artifacts.py`, `reference_syntax.py` | Own shared hashes/JSON/path checks, source coordinate indexes, literal reference readers and source-bound bibliography records; no compilation or material validation |
| `preparation/execution.py` | Own native command execution, derived-build engine/support wiring and PDF-text comparison; preserve the injectable compiler and sandbox |
| `preparation/material.py` | Own one attempt's stage results, diagnostics, capability/status calculation and serialized handoff; no I/O or compilation |
| `preparation/build.py` | Build the unchanged engineering copy; choose an allowlisted engine, preserve the same job's supplied BBL, run BibTeX/Biber when needed, collect actual FLS inputs/outputs and dependency hashes |
| `preparation/tex_passes.py` | Compare bounded recorder-listed auxiliary output and final rerun messages to choose two or three TeX passes |
| `preparation/entries.py` | Select a native build entry using a disposable recognition view; never rewrite the compiler input or resolve ambiguous roots by filename |
| `preparation/projection.py` | After original compilation, spell consumed invalid UTF-8 bytes as TeX hexadecimal input, record reversible segments and original byte locators, and require matching native inputs/PDF text |
| `preparation/harvmac.py`, `harvmac_refs.py` | Adapt a pinned, consumed native Harvmac grammar, original structure and compiled bibliography without changing the engine or replacing the class |
| `preparation/capabilities.py` | Derive body, bibliography, prepared reference candidates and unique reference bindings separately |
| `preparation/compatibility.py` | Retry only an exact known class hash and native failure with a recorded build preamble; retain the failed log and preserve source bytes/job name |
| `preparation/sandbox.py` | Credential-free child environment, bounded tools/process groups, restricted files and network; macOS sandbox-exec or Linux bubblewrap; no unsandboxed fallback |
| `preparation/references.py` | Classic AUX and Biblatex BCF/BBL bindings; retain literal BIB entries and BBL variants, refsections, sorting contexts, display labels and exact provenance; duplicate/missing keys remain explicit |
| `preparation/bibliography_runtime.py` | Read citation failures and BBL format rejection from the final log and bind the finding to its log hash |
| `preparation/scopes.py`, `citations.py`, `crossrefs.py` | Keep document/bibliography namespaces distinct; locate literal calls, AUX-confirmed wrappers and exact generated-note payloads; imported AUX targets remain metadata |
| `preparation/conditions.py`, `branches.py`, `guard_syntax.py` | Classify guards, project verified branch observations and narrow lexical inactive ranges without altering original source |
| `preparation/build_view.py`, `view_contract.py` | Instrument a separate copy after compilation; require stable native branch logs and equal PDF text, then independently validate instrumentation and source-view projection |
| `preparation/environments.py`, `options.py` | Check consumed literal environment declarations and top-level option fields before binding environment labels |
| `preparation/convert.py`, `source/syntax.py` | Preserve author syntax, paragraph reading ranges, heading hierarchy, math TeX, environments, footnotes, table cells/spans, asset links and textual cross-references; keep declaration bodies opaque |
| `preparation/normalized.py` | Export a derived single-entry LaTeX view; normalize supported math delimiters, expand runtime-bound literal citation wrappers and inline consumed classic BBL only for supported standard classes; verify every copy/edit mapping |
| `preparation/roundtrip.py` | Recompile the derived engineering copy using the original engine/support files; compare per-page non-whitespace PDF text when pdftotext is available; retain both build outcomes |
| `preparation/contract.py` | Independent byte/codepoint/line, hash, hierarchy and full source-tiling checks; read a verified material handoff without compilation |
| `preparation/pipeline.py` | Compile first, then convert, bind originals, validate and publish; failed/partial attempts retain a prior ready material |
| `preparation/inputs.py`, `entries.py` | Read source packages and select a native entry with original bytes preserved |
| `preparation/publication.py` | Atomically publish current material directories and handle journaled recovery |
| `preparation/acceptance.py`, `tools/report_preparation.py` | Generate/check mechanical acceptance by reopening all frozen-corpus bundles and independently recalculating counts, source probes and the baseline comparison |

Preparation imports form an acyclic graph, including deferred imports. Shared
primitives do not import the handoff validator; only orchestration and acceptance
import `contract`. `pipeline` wires the compiler, archive, conversion and publication;
`Material` owns attempt state, including partially completed stages after failure.
Native projection, guard observation and normalization use the same derived-build
adapter with the original engine/support settings. The contract independently checks
retained evidence and never invokes a native tool or a model. Architecture tests
protect these boundaries.

Each read verifies the current artifact bytes and reuses decoded JSON, parsed
projection evidence and source indexes for that read. Every label checks its full
locator and copied text. Acceptance checks row claims and source probes one paper
at a time. The replay binds each row to the output directory, status and manifest
hash returned by that invocation, including a partial retry written to `<out>.attempt`.
Stage diagnostics preserve the originals and compiled evidence available from the
attempt. Publication and integrity checks remain responsible for validating the bundle.

The original and derived native builds each have a three-pass cap. A LaTeX build
can finish after two passes when recorder-listed auxiliary output including the main
AUX has identical bytes across passes and the current log has no known rerun request.
Builds with limited feedback, changing outputs or rerun messages use all three passes.
The build report records observed convergence, the pass limit or unavailable feedback.
The normalized view is still compiled independently and receives its own evidence.

The main representation is source-mapped TeX syntax JSON, with the original TeX
available throughout. It does not depend on HTML/MathML or attempt to recover author
structure from a PDF. Native TeX supplies runtime reference observations; arbitrary
macro expansion into readable semantic text is **not implemented**. A unique literal
one-argument cite wrapper can bind to an emitted AUX key with an exact invocation span;
unknown wrappers, unresolved cross-references and unmapped body conditionals stay partial.
The converter preserves unparsed tails as opaque source, never silently discards them.
Conditional checks use the shared declaration-aware scanner: math commands such as
`\iff`, declared `\ifff` and conditionals inside opaque macro definitions do not
count as active body branches.

The primary AUX scope follows the root's actual `\@input` closure. Declared
`externaldocument` AUX files supply separately named imported-label metadata; their
citations are not merged into the primary paper. `bibunits` and `multibib` keep
separate key namespaces. ACM BBL argument comments, RevTeX `onlinecite`/`citenum`
and runtime-confirmed merged-key prefixes are supported. Generated `NoteN` entries
bind only to a unique matching literal footnote payload, with TeX protection/spacing
normalization recorded by the adapter. Unlocated or unbound calls remain partial.
A literal label wrapper binds its actual argument to an emitted AUX label, retaining
both its call and definition; the AUX is not a substitute for missing source prose.
Reference and label keys follow TeX argument tokenization: runs of whitespace collapse,
so `\label{eq:a  b}` and `\ref{eq:a b}` address the same key. A literal environment
option `label={key}` becomes a label only when a consumed original `.tex`/`.sty`/`.cls`
contains a unique supported `newtcolorbox` declaration forwarding
its first optional argument as a standalone `#1` option, and AUX uniquely emitted
`\newlabel{key}`. Literal argument counts 1–4 with a default are supported; dynamic,
conditional or shadowed declarations remain unsupported. Declaration source spans,
raw TeX and hashes are retained. Nested or duplicate `label` fields do not bind.
An unguarded literal package load in the same source allows a later no-op
`\providecommand` for an already defined command.
An unconfirmed option stays unresolved. A case-only
`\includegraphics` match is accepted only when the build FLS consumed that path, and
`asset_case_mismatch` records that the package is not portable to case-sensitive
filesystems.

A literal `\nocite{*}` expands to actual emitted BBL/AUX entries within its bibliography
scope, with an exact source call span. Missing emitted evidence is an explicit
`wildcard_bibliography_unobserved` limitation, not an empty-list success. An inline
`\bibitem` may bind to a non-primary scope only when the emitted scope is unique;
repeated keys across scopes remain ambiguous.

The preparation grammar learns argument counts from literal top-level declarations
and document-level declaration aliases, at the declaration's source position.
Later renewals cannot change earlier calls. Declaration replacement text remains
opaque; the braket package has an explicit one-argument grammar adapter. This does
not execute user macros or infer their mathematical meaning.

Byte projection is limited to consumed textual inputs and byte-oriented engines
(`pdflatex`, `pdftex`, `latex`, `etex`). Valid UTF-8 is copied; each undecodable
byte gets an explicit `^^hh` spelling, with a bounded copy/escape segment map. No
Unicode glyph or Latin-1 encoding is guessed. Explicit source catcode changes
are unsupported. The projected copy must compile, consume the same original input
set and match original per-page PDF text; unavailable or failed evidence leaves
partial material. Original bytes remain under `sources/` and in the input package.

For changed files, `source_spans.layer=projected` and their UTF-8 characters,
bytes, lines and hash address `projected-sources/`. Each locator also carries an
`original_source` hash and enclosing **original byte range**, not invented original
Unicode coordinates. `source-projection.json` records the complete transformation
and native comparison; reopening recomputes allowed transformations and locators.
Compose normalized → entry → working source → original bytes for quotations;
projected strings are not verbatim source quotations. Unchanged files retain their
original locators. `read_material` returns both source projection and assembly map.

Native Harvmac support requires the consumed dependency SHA-256
`65ff913ce13af190558fc07d161e90cf74f50ccd693ca95bb00dee2920535f1f`, a byte-oriented
plain engine, literal Harvmac input/title/terminator, and unshadowed core grammar.
Unknown versions or core redefinitions remain partial. The adapter preserves all
TeX bytes and exports native syntax unchanged, with ordinary outline fields,
explicit `harvmac_eqn` display-math payloads and source-bound label candidates.
Generated controls such as `\ifa` are label macros rather than assumed conditions.
Literal bibliography definitions bind only to uniquely matching consumed `refs.tmp`
entries; TeX control-word spacing is normalized without merging words or tokens.
Citation ranges expand only against an unambiguous complete sequence of compiled
bibliography numbers; their original expression and endpoints remain explicit.
Duplicate referenced labels remain ambiguous. This adapter follows Harvmac by
Paul Ginsparg (CC BY 3.0); it copies no TeX implementation.

`content.json.conditional_views` retains the guard range, category and whether a
branch was selected. Preamble guards remain opaque syntax with observations;
unknown body guards remain blockers, except the narrow categories below. The exact
captions-off/newpage guard and
bibliography-local DOI/name helper declarations are retained as formatting setup,
without choosing a branch. A narrow literal-false guard (`\if 0` followed by
whitespace and a known unequal literal token) has a length-preserving parse view;
`\if00` and expanded operands are not generalized. The unexecuted tail after a
recognized `\end{document}` is likewise preserved. `inactive_ranges` address the
original `entry.tex`; inactive nodes/reading units are explicitly marked and must
not become body prose. The raw TeX and normalized view retain these bytes, including
malformed syntax that TeX never executes. Consumers must honor the prepared syntax
and inactive metadata rather than treat every raw-source token as active content.

Current `compile-prepare-v20` output requires strict document boundaries. Supported literal,
line-bounded `\ifdefined\control` and `\ifx\control\control` guards in consumed
sources can instead be observed by compiling a separately instrumented copy after
the unchanged original succeeds. A guard is selected only if its markers consistently
report one branch, the probe compiles and its per-page non-whitespace PDF text
matches the original. Inline/dynamic guards, unexecuted guards, context-dependent
results or failed/missing comparisons provide no branch selection. The probe is
bounded to 128 guards; it is not a general TeX interpreter.

Assembly scans an offset-preserving active view but copies original bytes and only
expands original files present in the native FLS input set. A resolved path absent
from that set remains a `not_consumed` directive; unresolved active directives block
ready. `inactive_ranges`, observed header/branch ranges and source maps identify
which bytes are inactive. The normalized copy rewrites only an observed conditional
header to `\iftrue`/`\iffalse`, with a checked edit mapping; both branch bodies remain
archived. `build-view.json` binds the original and instrumented trees, retained
markers, build outcome and PDF-text hashes. Reading a bundle revalidates those
observations and the original-source projection without executing TeX. Refreshing
artifact hashes alone cannot make a forged branch choice valid.

A conditional wholly inside preserved `tikzpicture`, `picture`, `circuitikz`,
`quantikz`, `forest` or `tikzcd` payload is recorded as `drawing_payload`; a drawing
loop does not select one global branch. Other unmapped body guards remain blockers.

Native compatibility is deliberately narrow: the pinned Quantumarticle 4.2 class
hash may retry its observed undefined `\@afterenddocumenthook` failure with the old
empty default hook in the build command. `build.json` and `normalization.json`
record the profile, hash, preamble and both build outcomes. The class and paper are
not edited. Other failures do not trigger generic source repair or a silent kernel
rollback; they need a verified compatible dependency set.

`normalized.tex` is a bounded source conversion assisted by compilation, not PDF
inversion or a universal replacement of author classes. It preserves packages,
definitions, unknown macros, comments, tables and assets. Dollar math delimiters
are normalized only outside macro/group arguments; those arguments can have
class-specific expansion behavior. A uniquely declared preamble `\newcommand`
citation wrapper is expanded only with a resolved runtime key, retaining its
complete replacement body. Classic BBL inlining is restricted to `article`,
`report` and `book`; deferred RevTeX bibliography/notes and Biblatex remain external
with their compiled payloads retained. Multibib calls are also retained. If source
syntax is incomplete, the normalized view is copied without format rewrites.
Any remaining include/dependency limitation
stays explicit. There is no AI rewriting, scientific classification or theorem inference.

| Artifact | Retained data |
| --- | --- |
| `original.package`, `sources/` | Exact input package when supplied as a file, and every original member/asset; original hashes and versions remain distinct from derived artifacts |
| `build/`, `build.json` | Relevant PDF/AUX/BBL/BCF/FLS/SyncTeX and logs when produced; exact commands, exits, tool version output, actual inputs/outputs, support and dependency hashes |
| `build-view.json`, `build-view/` | Optional native guard probe: original/instrumented identities, precise markers, retained source instrumentation and native build/PDF-text evidence |
| `source-projection.json`, `projected-sources/`, `projection-build/` | Optional reversible byte spelling, full maps/hashes, isolated native build and required PDF-text evidence; originals remain separate |
| `entry.tex`, `content.json` | A byte-copy assembly of verified working sources created after native compilation and compact `qecgraph.prepared_syntax/1` JSON with ordered syntax parents/children, outline, paragraph ranges, math, authored environments, tables, assets and reference occurrences |
| `normalized.tex`, `normalized-map.json` | Derived LaTeX and a full Unicode-codepoint mapping to `entry.tex`; distinguish copied text, explicit format rewrites and compiled bibliography insertions; exact quotations still use original source |
| `normalization.json`, `normalized-build/` | Independent syntax/recompilation/PDF-text outcomes, exact commands and dependency bindings, transformation counts, derived build logs/PDF and comparison text when available |
| `references.json` | `qecgraph.prepared_references/1` with emitted keys, scoped bindings, original BIB and consumed BBL text, contexts, literal identifiers, conflicts, missing data and final-log observations |
| `source-map.json` | Assembly-to-original mapping when conversion succeeds; nodes separately retain exact original spans and their hashes |
| `coverage.json`, `diagnostics.json` | Conversion limits, inactive/uncompiled file inventory, opaque content, missing/ambiguous references with keys, duplicate-label observations, guarded-boundary and case-only-asset observations, and stage failures |
| `manifest.json` | `qecgraph.prepare/3`, `compile-prepare-v20`, source/package hashes, artifact hashes, capabilities, independent stages, non-blocking `warnings`, independently checked `preparation_capabilities` and strict `ready`/`partial` state |

A ready handoff requires successful native compilation, complete supported syntax
conversion, bound applicable bibliography citations, preserved cross-reference candidates, and independently verified
source fidelity, including unambiguous asset links and no blocking diagnostics.
For classic and Biblatex bibliographies, `structure_complete` records the source
adapter's verdict. `runtime` records the final TeX log hash, rejected BBL filenames
and undefined citation keys when observed. A rejected BBL or undefined citation
blocks readiness while retaining the author bibliography. Normalization also checks
the final log from its own build.
The normalized view must also pass syntax and native recompilation;
an observed PDF-text mismatch blocks ready. A missing pdftotext is explicitly recorded
as an unperformed optional comparison, never as text equality. PDF text equality
does not establish pixel or mathematical equivalence. Exit 0 means ready; exit 2 means explicit partial material; exit 1 means
an input/configuration/publication error. A partial retry of a ready output goes to
`<out>.attempt`. Publication uses a writer lock and the existing backup/journal recovery.
Source quotation coordinates are UTF-8 Unicode codepoint half-open ranges and 1-based
lines, with separate byte ranges. Rendered text, PDF positions and SyncTeX hints never
become exact original quotations. Non-UTF-8 source stays archived; it is partial unless its bounded byte projection and all other gates pass.
Non-blocking observations such as a case-only asset match, a verified native guard
observation, a drawing-only conditional or a duplicate label are listed in
`manifest.warnings`; they do not turn readiness into a portability or scientific claim.
Under `cross_reference_policy=preserve_ambiguity/1`, repeated referenced labels are
prepared when all known candidates are retained: `status=ambiguous`, every candidate
node/external target, key and source location remain available.
`cross_reference_ambiguous` is a non-blocking observation/warning. Missing targets
(`unresolved`) still block ready. No author-intended target is selected.
`preparation_capabilities` separately reports `body_syntax`, `bibliography_bindings`,
`cross_reference_preparation` and `cross_reference_bindings`, plus unresolved references
and candidate IDs. A ready paper may have complete reference preparation while unique
bindings remain partial. Reading reconstructs supported label/reference candidates
and rejects removed candidates or forged resolution even if artifact hashes are updated.
The contract records reference evidence and explicit ambiguity. Scientific correctness requires separate evidence.
`content.json` ranges continue to address `entry.tex`; they must not be applied to
`normalized.tex`. `read_material` exposes both texts, the normalization report and
the verified mapping for `compile-prepare-v20` materials. A ready bundle requires normalized artifacts and their round-trip checks.

```sh
python tools/prepare_compiled.py /path/to/source-tree \
  --entry main.tex --out build/prepared/paper
python tools/prepare_compiled.py --out build/prepared/paper --check
python tools/prepare_compiled.py --out build/prepared/paper --recover
python tools/reproduce_preparation.py \
  --manifest test-sources/arxiv-sources/manifest.json --out build/preparation-replay
```

Generate the acceptance report after a complete frozen-corpus replay, then check it
without recompiling. Use a pinned Git commit for the baseline report:

```sh
python tools/report_preparation.py \
  --manifest test-sources/arxiv-sources/manifest.json --replay build/preparation-replay \
  --cases validation/preparation_cases.json --baseline-revision d5b2576 \
  --out validation/preparation_acceptance.json
# Repeat the same arguments with --check to verify the saved report.
```

For architecture refactors, compare retained stable payloads as well as counts:

```sh
python tools/compare_preparation.py --baseline build/material-baseline \
  --current build/preparation-refactor/final-verified --out build/preparation-comparison.json
```

This reopens both sets of bundles and compares originals, syntax, references,
source/normalization maps, coverage, diagnostics, capabilities and preparation outcomes.
Native PDF/log bytes and verified build/projection report hashes are volatile and
excluded; the scope is explicit in the report. Exit 2 reports differences.

The generator rejects changed corpus bytes, missing/duplicate input rows, stale
executable-source hashes, material/summary mismatches and false probe claims. The
report records exact replay arguments, code/config hashes, remaining partials and
baseline provenance. It does not run native tools, infer scientific gold or claim
that the separate unit/static/machine evaluations passed.

Optional `--engine` and repeatable `--support-dir` make engine/dependency choices
explicit; support files are copied and hashed in the isolated build. Author package
files take precedence, followed by explicit support and system files. Program-owned
`TEXINPUTS`/`BIBINPUTS`/`BSTINPUTS` enforce this order; FLS records actual consumption.
The build rejects a supplied dependency changed by compilation. There is no
automatic dependency download, system TeX modification, source upload or AI repair.
Linux isolation and scientific gold-label acceptance require their own executed checks;
engineering replay results do not establish Usable (§16.8).

### 5.5 Extraction from frozen preparation

`tools/extract_prepared.py` implements the offline handoff for `compile-prepare-v20`.
It opens a verified `qecgraph.prepare/3` bundle and writes one
`qecgraph.prepared_extraction/1` JSON file. The authoritative output schema is
[prepared-extraction.schema.json](../../qecgraph/validators/schemas/prepared-extraction.schema.json).

```sh
python tools/extract_prepared.py build/prepared/paper --out build/extracted/paper.json
python tools/extract_prepared.py build/prepared/paper --out build/extracted/paper.json --check
```

| Field | Authority and use |
| --- | --- |
| `input` | Material manifest SHA-256, rule version, source tree, entry and mapping hashes, original preparation status and capabilities. Package hash is null when the preparation input was a directory. |
| `source` | Literal metadata candidates, outline, ordered source units, file and asset inventory, references, coverage and diagnostics. The program copies usable evidence from partial materials and preserves that status. |
| `source.units` | Prepared entry ranges, stable node or range IDs and exact `entry.tex` slices. Formulas, environments, captions and literal table cells preserve author structure. Parameter tuples carry typed literal values and candidate status. |
| `semantic` | Explicitly requested skill results. An absent key means the skill was unrequested. A completed skill contains a proposed artifact and verified prepared-text locations. Missing evidence, budget limits and provider or validation failures have explicit task statuses. |

The verified `entry.tex` and `content.json` are the downstream source of truth.
Source spans address `entry.tex` in Unicode codepoints. Preparation keeps
original-file mappings and reversible byte projections as audit evidence. Table
cell ranges and literal reference targets retain their prepared meaning.
Reopening the extraction checks its input binding and recalculates the source
data and saved proposal citations. The current extraction rule is
`prepared-extract-v2`. Recreate older extraction JSON from the verified bundle.

The default path uses local deterministic extraction. An explicit `--skill`
uses the existing `extract_theorems`, `extract_assumptions`, `extract_data` or
`extract_thoughts` contract with `--workspace` supplying enabled proposal and source
upload settings. `--section` accepts an outline node ID to bound the request to a
particular section. The adapter builds numbered evidence from active prepared
text and binds citations to the prepared entry. The skill schemas, budgets,
source checks and correction behavior from §15 apply. Each accepted result is
proposed and available for subsequent evidence review.

Workspace publication consumes the same verified bundle through `sync --prepared DIRECTORY`
or through a preparation directory in `inputs/`. The bundle is captured in
`archive/prepared/<manifest-sha256>/`. Sync uses the deterministic extraction to
build the source snapshot with `entry.tex` and its prepared bibliography. It
stores extraction and source maps as audit artifacts. It retains original
package bytes as archive evidence. Every published
prepared source binds its exact material manifest. Raw import is available in a
raw-only inbox. Rebuild keeps using preparation for a registered prepared input.
Ready material publishes a complete source. Partial material retains its status
and can publish available evidence. A failed replacement retains previous source
bindings. CLI, MCP and rendering read the fixed machine release. Scientific
acceptance follows §16.8.

### 5.6 Automatic DataGraph and AlgebraGraph construction

During publication, both raw and prepared imports create the same additional
projection. The writer reads registered source files, checks their UTF-8 hashes
and retains exact codepoint and line ranges. Prepared sources use `entry.tex`.
Supported English prose and literal notation yield code families, parameter
mentions, threshold and logical error observations, distance methods,
decoders and circuit optimization methods. Each occurrence has its own ID.
Distinct occurrences can share an English label. A parameter tuple alone cannot identify a code across papers.

The writer links explicit experiment qualifiers and code spans. It distinguishes
reported use (`used_with`) from stated applicability (`applies_to`). A method
with insufficient context has unknown applicability. A listed method can be
heuristic. Its presence confers no guarantee on a distance estimate. Tables,
implicit relationships, unsupported macros and uncommon names can be missed.
The projection is proposed. Exact code and performance queries still require
explicit record revisions and their evidence. DataGraph's workspace entity view
covers only code instances, error models and hardware.
Explicit identities and conservatively normalized names can group source
mentions across papers; parameter-only codes and general code families are
omitted from that view. AlgebraGraph exposes distance, decoder and circuit
optimization methods. The underlying `datagraph` artifacts retain evidence
and keep AI extractions, explicit records and independent reproductions distinct.

On an existing format-2 workspace, `sync` backfills the `datagraph-v5`
projection and preserves archived sources, previous releases and review
evidence. Readers check the published binding and never extract or call a model.
DataGraph routes old method and implementation queries to AlgebraGraph.
Queries for performance and requests for the legacy view expose historical evidence.
An invalid projection prevents publication. The release stays pinned until the
reader reconnects.

An implementation belongs to a name, method kind and source snapshot. An
attributed literal listing takes precedence over an external reference. A
reference records a URL or a unique bibliography target and does not establish
the availability or validity of the code. Ambiguous sources require attribution.
The two independent examples are explicitly scoped to the cited source versions
and inputs in [their manifests](../../qecgraph/reproductions/README.md).

The explicit writer command `ai implement` uses the versioned `implement_qec`
skill only for missing implementations. It requires enabled AI and explicit
source upload. Its bounded input consists of untrusted source windows from the
registered snapshot. The client checks JSON, exact quotations and Python syntax,
and requires a callable definition and a test assertion. Insufficient detail
produces a reasoned abstention. Code and tests remain untrusted text with
`execution=not_run`. The writer rechecks configuration and release under lock
before publication. Neither reading nor importing a paper executes its code.

## 6. Review, evidence, and query eligibility

Review evidence is carried by explicit research revisions and source annotation
sidecars. Research imports validate and publish explicit records under the writer
lock. Eligibility uses the recorded bindings to the source and referenced
revisions, and retains stale or unbound evidence for audit. AI extraction
remains proposed. Scientific acceptance requires the separate checks in §16.8.

A `claim.subject_id` must resolve to a registered subject. A dangling subject is a validation error; a wrong subject kind (for a distance estimate, not a quantum code, check-matrix representation, circuit, family, construction or classical code) is a warning rather than silent disappearance.

Evidence policy:

- Hard distance filters require an exact subject/check-matrix representation/metric/sector, a qualifying relation (`exact`, `lower_bound`, `interval`), sufficient lower bound, and current evidence bound to the claim's exact revisions.
- An upper bound alone never satisfies `distance >= d`.
- Source-reported results are selected only in an explicit policy; they are not silently treated as mathematically verified.
- An `execution_run` may support a locally performed result; it does not overwrite a paper-reported value.
- Missing/no-result means no match in the fixed scope; it is not proof of nonexistence.

Default query behavior excludes inactive edges (`stale`, `unbound_review`, `unresolved`) and candidate/proposed/`needs_review` edge or annotation information unless explicitly requested. Research record rows are not hidden merely because they are proposed; each row carries `review_status`, and hard filters use the evidence policy rather than silently promoting a draft. `show` is the audit view and keeps all states. Any truncation is explicit; source statements/hypotheses are not silently shortened.

---

## 7. Workspace transaction and publication protocol

### 7.1 Claim → archive → stage → validate → publish → consume

1. **Claim** an inbox file under `inputs/.processing/<job>` with a durable job record.
2. **Archive** original bytes under `archive/blobs/sha256/`; write an immutable receipt with size/hash/name.
3. **Unpack** by content (TeX, gzip, tar, tar.gz, ZIP), with path/link/special-file/member/size/depth limits. Reject traversal, links, case collisions, forged ZIP counts, encrypted/unsupported members and oversized inputs. Preserve original bytes and a hashed expanded tree.
4. **Select the entry point** only from evidence: explicit config override, a unique TeX file with `\documentclass` and `\begin{document}`, or the conservative literal title/author rule in §5.4. Ambiguity stays `needs_entrypoint`; do not guess by longest filename.
5. **Extract** into a store, then stage source/research records and proposals. A structural partial is not published as complete; the source remains visible with `semantic_pending`/`parse_failed` state.
6. **Build a candidate machine release** from all active state. Reused projections are reverified before publication.
7. **Validate** the candidate (source hashes/spans, record references, review bindings, assets, graph endpoints, SQLite, project identity). A failed candidate leaves `CURRENT` unchanged.
8. **Publish** by atomically replacing the pointer under the writer lock.
9. **Consume** only the claimed input copies of the successful transaction; retain failed packages and receipts. A restored name must not overwrite a newer file. `--keep-inputs` preserves copies.

Any failure must leave the old release readable, the original package recoverable, and no duplicate facts. A successful batch may contain failures; the result is `partial_batch`. `rebuild` inspects the complete archive and receipts, including previously failed/unresolved packages; it does not treat a manifest as a paper allowlist. `inputs quarantine` moves a persistently bad package aside without deleting bytes; `inputs restore` refuses to overwrite a replacement. A successful claim directory is removed after its commit receipt; failed or retained claims remain recoverable, and empty claim directories are cleaned under the writer lock.

### 7.2 Locking, atomicity, and recovery

- One workspace writer; `transactions.writer_lock` uses a POSIX advisory lock and rejects linked/special lock files.
- Immutable objects may remain after a crash; only the pointer publication makes a release current.
- The store/workspace publications are crash-recoverable: a pointer switch followed by claim cleanup is replayed from the exact claim; a SIGKILL test covers this window.
- The lock protects local processes, not NFS or distributed writers. Do not claim power-loss durability or multi-writer support.
- `human_stale` is a derived-view failure, not a machine-release rollback. Re-render from the pinned release.

### 7.3 Incremental extraction

- Per-file pylatexenc AST caching is content-addressed and validated; no pickle/arbitrary loading. Parse errors are not cached.
- Every run re-discovers includes/resources and rebuilds semantic projections, graph views, review status, and SQLite. A cache hit never revives a stale review.
- Macro/environment/include-set/config/processor changes conservatively fall back to full parsing; mtime is not trusted.
- `sync` processes the inbox and resumes recoverable jobs. `rebuild` also reconciles the archive inventory.
- Incremental and full runs must produce identical semantic output for the same final input. Performance claims are measurements, not guarantees.

### 7.4 Exit behavior

- `0` — requested work completed (or no change).
- `1` — fatal failure; no new release.
- `2` — partial batch/unresolved input/derived view stale, with a readable report.
- `4` — a required file or exact query target is missing.
- `5` — the writer lock or an input destination is held by another owner.
- `64` — command usage error.
- `130` — interrupted.
- Machine JSON errors carry a stable error code/message/details; human errors go to stderr. Automation should read the structured status, not infer semantics from `2` alone.

---

## 8. Query, CLI, and MCP contract

### 8.1 Scopes

Every read is fixed to one scope:

- `--workspace` + optional `--release` (workspace machine release);
- `--machine` (strict read-only machine mount, no workspace/human access);

Returned results include the scope identity, source/evidence status, and truncation/absence notes. A session pins its release/snapshot at startup; changing `CURRENT` does not change an existing session. Reconnect/re-pin to read a new release.

### 8.2 CLI

The CLI groups workspace, query, MCP, human rendering, software and maintenance actions.
Common actions such as `sync`, `status` and `search` also have documented shortcuts.
Global options include `--json`, `--quiet`, `--verbose`, `--debug`, `--color`, `--progress`, and `--version`.

Human output is concise and stateful: workspace/release, indexed/pending/failed/quarantined counts, human-view state, and a next action. `--json` is the only machine-output switch; TTY detection affects styling, not the data model. Errors are actionable and never raw Python/OS/TOML tracebacks unless `--debug` is requested.

Progress events are independent of stdout data and exit status. The CLI renders them on stderr; unknown totals never become invented percentages. They describe local activity, not model progress or scientific evidence. See [progress presentation](../user/advanced-usage.md#progress-presentation) for the visual contract.

### 8.3 MCP

- Local stdio, protocol `2025-06-18`; stdout carries only JSON-RPC, logs go to stderr.
- Research resources enumerate compact paper cards; stable source URIs bind version, file hash, range and kind. Short handles are scoped to the pinned release. Search/list default to concise output; `detail="full"` requests the complete envelope.
- A session is pinned to one fixed release; tool arguments cannot pass arbitrary paths/SQL/shell or change scope.
- Budgets: depth/nodes/results/characters; truncated results state omitted content; a too-small budget returns an explicit error rather than a partial root statement.
- Read tools never write, run TeX/paper code, or trigger Lean builds.
- Strict deployment mounts only the machine directory. `human/`, `inputs/`, and personal notes must not be readable. MCP roots are not an access-control mechanism.

The typed JSON envelope (`ok/data` or `error/code/message/details/scope`) is shared by Python, CLI, and MCP where applicable. MCP protocol errors and business-query errors remain distinguishable.

### 8.4 Local browser console

`python -m qecgraph.console` starts a loopback HTTP server. Its pages check
the local host and request origin, and API calls require a per-process
session token. Mutation requests accept bounded JSON and enter a single
import worker. The console's browser API accepts registered IDs and named
datasets for queries, and explicit import plans for collection.

The writable main workspace uses the standard writer lock, raw archive
and publish transaction. A separately configured comparison machine is
read-only. The test manifest is a catalog of source packages with byte
counts and SHA-256 hashes. Importing a selected test package verifies
those bytes and archives a copy in the main workspace. Both libraries use
the same release-pinned `WorkspaceSession` read path. The console caches a
session per dataset and replaces it when the selected release changes.
Search and detail views retain source provenance and review states.

The SQLite task ledger under `.qecgraph/console/` records UTC submission
windows, page positions, per-package outcomes and version IDs. The arXiv
client checks page order and completeness. The worker splits large date
windows and fails explicitly if a single minute exceeds the API's result
limit. Each confirmed run has a 1–100-paper processing cap. A paused task
resumes from its recorded progress, including after a restart. The
incremental checkpoint advances only after its scope completes without
failed or partial packages. A package can be archived with an unresolved
parse outcome. The ledger distinguishes that state from readable published
source. Collection and import make no model calls.
[Console workflow](../user/advanced-usage.md#use-the-local-browser-console)

---

## 9. Human view

`human/` contains only one generated ThoughtsGraph Markdown note per registered
paper (`work_id`), under `human/YYYY/MM/Surname_First_Two_thoughts.md`.

- Each note contains the nine questions from [Human.md](Human.md), AI answers,
  verbatim supporting quotations and source-version/line references. Missing
  answers are explicitly unavailable. Matching `research_thought` records are
  also shown with their actual review status. AI proposals remain `proposed`.
- YAML front matter is the very first content, in this order: `tags`, `link`,
  `title`, `author`. Tags are the paper's main topics; spaces become hyphens.
  `author` is an ordered list, `link` is a public HTTP(S) URL or null, and missing
  lists are empty. These follow [Obsidian properties](https://obsidian.md/help/properties)
  and [tags](https://obsidian.md/help/tags). No graph/release/status tags are added.
- Registered title and canonical URL take precedence. Literal TeX title-block commands (including RevTeX metadata after `\begin{document}`) take precedence over source-bound AI `paper` metadata; neither evaluates macros. Shared metadata extraction supplies both paper cards and human rendering. Without topic
  metadata, recognized QEC phrases in the title supply tags. Missing information
  stays unknown; dates are never taken from the import time or `\today`.
- Folder year/month comes first from the modern arXiv identifier in the original
  package name: `arXiv-2611.12971v2.tar.gz` gives `2026/11/`. The `YYMM` prefix
  identifies the initial submission month, including for later versions; see
  [arXiv identifier format](https://info.arxiv.org/help/arxiv_identifier.html).
  Filename parsing is local and does not establish a paper identity or version.
  Non-arXiv names fall back to the source date. Conflicting package months stay
  unknown instead of choosing a filename arbitrarily.
- Sync/rebuild copies receipt filenames into `materials[*].original_names` in
  the machine release. An empty sync backfills older workspaces without needing
  source re-extraction. Rendering reads only this fixed snapshot, not live receipts.
- The first author's surname and the title's first two whitespace-delimited
  words form the filename; `author` in YAML keeps the full ordered author list.
  Comma-separated surname-first names retain their first component; otherwise
  use the final word with common family-name particles (e.g. `van Loock`),
  preserving hyphens and excluding `Jr.`/`Sr.`/generational suffixes. Unsegmented
  single-word names stay intact. Unsafe characters become underscores. Unknown author
  and title use `UnknownAuthor` and `Untitled_Paper`; missing year/month use
  `unknown`, including `YYYY/unknown/` when only a year is known. Collisions add a
  short work-ID hash before `_thoughts.md`.
- Multiple versions of one work share one file, with answers labeled by source
  version. Bibliographic metadata uses the lowest explicit numeric `vN`; when
  none exists, a deterministic source-ID order applies, without claiming recency.
- No index, entity pages, source previews, manifest, tombstones or private-notes
  directory are generated in `human/`. Renderer state and pending publication
  journals live in `.qecgraph/human-{published,pending}.json`. Keep personal notes
  outside `human/`; generated notes are replaced on rebuild.
- Builds remove obsolete notes registered in the current renderer history and
  their empty year/month directories. An unsupported history, unregistered vault
  or unowned destination collision stops the operation before it changes notes.
- Publication remains per-file atomic, not a vault-wide transaction. A failure
  reports `human_stale`; rerunning `qec-graph human build` completes publication
  and cleanup without rolling back the machine release. Rendering does not call AI.
  `status` reports the renderer's recorded release. Use `human build` to restore a
  generated note removed from the vault.
- Notes are a one-way reading view, never query/MCP/embedding input or an
  authority. Corrections belong in explicit structured machine revisions.

---

## 10. Lean integration removed

The workspace focuses on paper sources and knowledge queries. Lean commands, build integration, the experimental project and its execution fixtures were removed. Formalization markers in paper sources remain in the original text.

---

## 11. CodeGraph reference and third-party attribution

This project independently implements its Python architecture. It references [colbymchenry/codegraph](https://github.com/colbymchenry/codegraph) at commit `f72c9d2efb14454ff4f9fd7b8460abd82f19a287` (MIT, Copyright (c) 2026 Colby Mchenry) for extraction/storage/resolution/query/watch boundaries. No upstream code is copied and no upstream performance number applies. The decision record below summarizes the reference; the detailed check, including `6560052a6f856855d3f71eee838fd66ccfa4285d`, remains in Git history.

Mapping summary:

- code symbol graph → source spans, claims, entities, evidence and typed relations;
- tree-sitter/AST → `pylatexenc` structural extraction (not a TeX engine);
- reference resolution → labels/includes/citations plus explicit typed edges;
- graph query/context → bounded, evidence-filtered traversal;
- AI tools → one read-only query layer exposed through CLI, Python and MCP.

[leanblueprint](https://github.com/PatrickMassot/leanblueprint) annotations (`uses`, `proves`, `lean`, `leanok`) are preserved as author observations/claims; they are not proof-term dependencies, build evidence or semantic equivalence.

---

## 12. Invariants and failure cases

### 12.1 Testable invariants

| ID | Invariant |
|---|---|
| G01 | Every source block is exactly the archived source slice for its span. |
| G02 | Comments/verbatim labels and commented includes never enter the real index. |
| G03 | Nested labels remain distinct; duplicate labels are ambiguous and never silently resolved. |
| G04 | `references`, declared dependencies, candidates and reviewed dependencies stay distinct. |
| G05 | An inactive input edge cannot be revived by promotion or query. |
| G06 | Resource hashes are fixed before review matching; content changes stale the review. |
| G07 | `\leanok`/`formalizes` never produce Lean-verified or semantic-equivalence status. |
| G08 | A table parameter is not promoted to a verified quantum code by extraction. |
| G09 | Rebuilding the same input/tool state is idempotent and does not modify source bytes. |
| G10 | Graph, views and SQLite point to the same snapshot; all edges have valid endpoints. |
| G11 | Explicit data relations can expand matrix, check-matrix, metric and evidence context. |
| G12 | Partial extraction, truncation, unresolved targets and stale reviews are observable. |
| G13 | A failed publication leaves the previous release readable and inputs recoverable. |
| G14 | Human and private notes are outside the knowledge inputs. The renderer owns only its registered note paths (§9). |
| G15 | A workspace/MCP session cannot mix two releases. |

### 12.2 Required failure cases

- A proof mentions a background theorem without a declared dependency: keep `references`; only candidate edges.
- A duplicate label: return ambiguity; require an exact ID.
- A distance estimate has only an upper bound: it must not satisfy a lower-bound filter.
- A source/asset/review input changes: mark stale, preserve old evidence, exclude from default answers.
- An archive contains traversal, links, special files, a forged ZIP count or an unsupported member: reject before materialization.
- A package is permanently unsupported: retain it, report it, and allow quarantine; never delete it or fake an extraction.
- `CURRENT` is corrupt or the writer lock is held: report the exact path/owner state and do not write.
- A renderer fails after publication: keep the machine release, report `human_stale`, re-render.
- An MCP request asks for a path/SQL/shell or a different scope: reject; do not reinterpret as a query.
- A query has no result: state the fixed scope and absence semantics; do not say the theorem does not exist.

---

## 13. Current limits and non-goals

| Area | Status |
|---|---|
| Real-paper corpus | Six versioned arXiv sources in the pinned replay; not a comprehensive literature corpus |
| LLM extraction | Configured providers for normalization, eligible structure recovery and default-enabled proposals; requires credentials, schema/evidence validation, no quality claim |
| Chart/curve digitization | Not implemented; values require explicit evidence |
| PDF/OCR | Not implemented; LaTeX source is the supported input |
| Vector/semantic retrieval | Optional local lexical vectors or OpenAI-compatible embeddings; BM25/cosine hybrid retrieval; quality requires corpus-specific evaluation |
| Distance algorithms | Small-code enumeration/validation; no general large-code solver or certificate bridge |
| Lean formalization | Removed |
| Platforms | POSIX (macOS/Linux verified); Windows not supported/verified |
| Distribution | Standalone GitHub Releases and local wheel/sdist; public PyPI publication is gated/manual and not assumed |
| Concurrency | Single writer, local POSIX filesystem; no multi-writer/distributed transactions |
| Docker | Linux Compose and macOS isolation verified with recorded caveats; no claim of a universal image build |

These are limits of the current release, not permission to fill gaps with plausible values.

---

## 14. Verification and change rules

- The test suite and `tools/reproduce*.py` are the executable checks; `validation/README.md` lists the current checks.
- `python -m unittest discover -s tests -v`, `python tools/reproduce.py --out build/reproduce`, and the CLI/MCP checks are the standard local gates.
- CI runs Ruff, complexity checks, mypy, advisory Pyright, unittest discovery with branch coverage, and end-to-end reproduction. Dedicated jobs run native TeX under bubblewrap and smoke-test the research Compose profile. Distribution checks also run in the release workflow.
- Any change to identity, source coordinates, evidence semantics, review binding, publication order, or MCP scope requires a new invariant test and a migration note when compatibility is affected.
- A design change is complete only when this document, the implementation, the tests and the validation claim agree. Do not leave a second contradictory design page in the active tree.

---

## 15. AI integration

Source upload defaults to **false**, even with credentials. Set `[ai].allow_source_upload = true` explicitly to enable provider requests; existing explicit choices are preserved. The shared client limits actual requests including retries (`max_batch_requests`, default 128) and accumulated reported cost (`max_batch_cost_usd`, default 20). Unknown prices and in-flight requests prevent a guaranteed dollar ceiling. Dry-run reports these limits and unknown cost without network calls. AI reviews are registered under the writer lock and visible only in a newly pinned release; reviewer identity remains self-asserted.

AI is an optional, local orchestration layer under `qecgraph/llm/`. `init` writes
provider templates, and the local parser handles ordinary packages during
`sync`. A configured provider can help resolve a multi-root package or recover
an eligible structural parser failure. Routine semantic proposals default to
enabled, with OpenRouter and `deepseek/deepseek-v4.1-flash-1017` selected. The
template leaves API keys empty for the user; a missing key leaves local imports
available without AI requests. Explicit existing settings are preserved, while
omitted provider/model/proposal fields use the same defaults as new configurations.

The normalizer receives a bounded inventory and source excerpts, returns a
normalization plan, and the assembler copies the selected original bytes into a
derived `main.tex`. The original archive and source tree remain authoritative;
a plan that needs review leaves the package archived pending an entry point.
The release binds the normalized TeX and its source map by hash. Source reads
identify projection coordinates and return original paths and ranges separately.
AI extraction writes
reviewable `qecgraph.ai.proposal` artifacts; it never promotes them to verified
records.

Providers are selected in `qecgraph.toml` (OpenAI, Anthropic, OpenRouter or a
local CLI adapter). Requests are schema-bound, retried only on transient errors,
budgeted, cached by content hash and logged with model/prompt/run provenance.
`[ai].max_parallel_packages` bounds concurrent extraction of structurally registered packages; registry staging,
publication and input consumption remain serial.
API keys are redacted and the configuration file is created mode `0600`.

| Component | Status |
|---|---|
| Init and provider configuration | Implemented; no network call in `init` |
| Provider/client retries, schema and cache | Implemented |
| Versioned skill packs | Implemented |
| Source-mapped normalization | Implemented for ambiguous packages |
| Parser-first structure recovery | Implemented for eligible original TeX entries, with proposed block kinds |
| Theorem/assumption/data/thought proposals | With upload permission and credentials, the workspace writes `machine/ai/proposals` and projects the items into queryable `ai_extraction` rows with AI origin. Authoritative domain records and review decisions use their own evidence and review contracts. |

The four semantic extraction skills use v7: a shared safety system message, numbered plain-text evidence with file mappings, and the skill task after that evidence. Provider prefix-cache savings have not been measured. Requests
contain the main projection plus the selected entry's registered TeX file
closure, including nested body and appendix inputs. Each file is checked against
both the archive and source snapshot, then supplied as numbered exact lines
with its own path, hash and original-byte segment map. Unrelated files in an
archive are excluded. The model uses supplied line numbers; citations resolve
against the matching file and quotations still require an exact contiguous
original substring. Generated wrappers and stitched quotations are rejected.
With explicit source-upload permission and `extract_proposals = true`, multi-file papers use this path without manual concatenation. Input budgets apply
to the complete request. When it exceeds the input limit, extraction retries at authored TeX heading boundaries, including the deepest subsections. Each slice retains global file and line coordinates. Successful slices publish with coverage and failures; a later sync retries failed slices. A slice that still exceeds the input limit remains pending.
After schema or source validation rejects a response, extraction may make
one corrective request with the same evidence and the rejected output marked
as untrusted data. The full request budget and all validators apply again.
Both request IDs, prompt hashes and usages are retained in successful proposal
provenance. A second rejection remains pending; invalid responses are not cached
as successes or published. Transport retries retain their separate existing limit.

### 15.1 Parser-first body extraction rollout

**Status: Implemented.** The table records the implementation and acceptance sequence.

| Step | Change | Acceptance |
|---|---|---|
| 1 | Record eligibility, evidence, publication and migration rules | Preserve archive authority, fixed release reads and existing raw query behavior |
| 2 | Add the shared reading projection | Both extraction methods use the existing source-block graph; derived text hides recognized formatting and citations, preserves math, and separates bibliography while the raw view retains every original slice |
| 3 | Add the versioned structure fallback skill and local verifier | A fake provider can classify exact, numbered body ranges; reject gaps, overlaps, fabricated fields, bad anchors, and uncertain plans |
| 4 | Integrate the fallback with strict workspace publication | Call the provider only after an eligible parser failure. Bind accepted plans to source bytes and snapshot identity, preserve proposed classification, and reuse verified plans on rebuild |
| 5 | Expose reading search, source status and operator controls | CLI and MCP agree on the fixed release. Existing raw search stays available; ordinary imports have zero provider calls when semantic proposals are disabled |
| 6 | Run full, installed-CLI and real-archive checks, then integrate | Keep each step reviewable in Git, push the branch, and merge into `main` after checks |

The fallback starts after archive verification and entry selection. The first
supported scope is an original UTF-8 entry with unambiguous, standalone
document delimiters and no external TeX body inputs. Structural tokenization or
parse failures can trigger recovery. Unresolved entry points, archive and path
violations, missing dependencies, ambiguous boundaries, or evidence beyond the
configured budget remain recoverable workspace failures. Multi-root
normalization keeps its existing independent approval and source-map rules.

The provider sees a bounded, numbered body and returns ordered ranges and block
kinds. The program requires complete body coverage, validates literal section
and bibliography anchors, and copies each slice from the archived source.
The fallback recovers literal citation keys and section titles. Label commands
and other unsupported metadata remain available in the verbatim source.
Unknown classifications remain visible as source text.
The snapshot binds the validated plan, source digest, skill version, model and
prompt hash. A proposed block classification carries its origin in reads and
cannot create a reviewed claim or logical dependency.

The structural retry runs under the existing writer and publish protocol.
A missing provider, refusal, invalid plan or failed validation retains the
archive, prior projection and claim for retry. A committed plan can be reused
offline against its exact source. A parser or input change re-runs the local
parser first, so parser improvements can replace a fallback. Single-paper
store commands continue to use the local parser.

`[ai].structure_fallback` governs new fallback calls and respects the existing
enabled, provider, credentials and source-upload settings. Routine semantic
extraction is controlled by `[ai].extract_proposals`, which defaults to `true`.
An explicit `false` skips these skills. Model output remains proposed. The implementation must cover
successful, declined, disabled, malformed, tampered and rebuilt cases with
offline fixtures.

## 16. Searchable knowledge and implementation roadmap

This section integrates the 2026-11-11 `QEC_KNOWLEDGE_MCP_SUMMARY.md` and
[Guangqi's retained requirements](Human.md). The original summary is preserved
in Git history. It is engineering input, not evidence that a feature exists.
The existing workspace, IDs, schemas, review flow and CLI remain the foundation.

### 16.1 Research questions and five graph views

The service must preserve all registered source content while organizing QEC
assumptions, definitions, theorems, constructions, matrices, distance claims,
syndrome circuits, noise (including idle/loss), decoders, hardware fidelities,
and experimental performance. The existing research kinds cover these objects;
missing values and unextracted fields remain explicit.

| View | Contents | Boundary |
|---|---|---|
| SourceGraph | Original text including definitions, equations and proofs, with document structure, spans, citations and versions | A citation is not proof or support for a specific claim |
| LemmaGraph | Explicit Theorem, Lemma, Corollary and Conjecture declarations, with source text and line numbers | Source extraction and mathematical verification have separate evidence |
| DataGraph | Code instances, error models and hardware, with source mentions grouped across papers by identity | A parameter tuple is insufficient to establish code identity |
| AlgebraGraph | Distance, decoding and circuit optimization methods, applicability and implementation evidence | Reported methods and implementations retain their evidence status |
| ThoughtsGraph | Problem, motivation, approach/outcome, intuition, assumptions, conclusion, open questions, surprises, side results | Author statements and interpretations remain distinct, with exact source evidence |

The five views share source versions and object identities.
The extraction snapshot retains its three named source/lemma/data projections.

ThoughtsGraph is implemented through revisioned `research_thought` records,
typed queries and generated pages; no separate `thoughtsgraph.json` snapshot
is currently emitted. Source spans connect these records to the original paper.

#### LemmaGraph contract

The console and new `lemmagraph.json` exports use the same declaration
projection. Each entry requires an explicit Theorem, Lemma, Corollary or
Conjecture declaration in a supported TeX environment or hand-set form. The
entry links to its original statement and source line numbers. Numbered
search matches explicit headings. Coverage depends on the source syntax.

Declarations qualify without a proof or verification. Ordinary mentions and
AI-only proposals do not qualify. Definitions, assumptions, proof text and
equations remain in SourceGraph for context. The full extraction graph and
research records can still describe proof relationships and dependencies, with
their declared, candidate, reviewed and formal statuses. Historical snapshots
remain immutable.

#### ThoughtsGraph contract

ThoughtsGraph preserves source-grounded research intent and interpretation.
The nine categories and reading workflow are described in the
[research thoughts reference](../user/data-and-search.md#research-thoughts--thoughtsgraph).
One record captures one thought; multiple categories or different source claims
remain separate records so their evidence and revisions can evolve independently.

| Field or relation | Contract |
|---|---|
| `category` | One of the nine supported research-thought categories |
| `statement`, `source_quote` | Nonempty statement and verbatim quotation; `author_explicit` requires them to be identical |
| `attribution` | `author_explicit` or `editorial_inference`; attribution does not establish review or mathematical validity |
| `source_ref`, `field_evidence` | Exact `paper_version` revision; real statements and quotations bind the same registered source span, whose text is checked at publication |
| `relation_to_prior` | `extends`, `strengthens`, `contradicts`, `unrelated` or null; a recorded interpretation, not an automatically established scientific result |
| `addresses_refs`, `motivated_by_refs`, `extends_refs`, `contradicts_refs` | Exact revisions of other `research_thought` records, with field-level evidence |
| `related_refs` | Exact revisions of allowed research kinds, such as a construction, experiment or decoder; parser occurrences remain accessible through source evidence |

`extract_thoughts` v7 produces `qecgraph.ai.proposal` packages, exposed by default
in search as `research_thought_proposal` items (`include_proposals=false` opts out). These are distinct from published
research records. Explicit review and record import remain separate steps; no
AI result or approval automatically creates a canonical record. Both records
and proposals retain their actual review status. Candidate interpretation links
require opt-in traversal; citations and thought links do not become proof edges.

The [skill](../../qecgraph/llm/skills/extract_thoughts/SKILL.md) defines category
boundaries, source-reading steps, attribution and exact line references with a
worked example. Conditions stay with outcomes and missing categories go in
`unresolved`. Optional `paper` metadata covers title, ordered authors, date,
public link and main topics. Each value carries an exact quotation and source
lines. Dates and URLs receive additional checks. Cross-record relations require
separate curation.

The skill reads numbered multi-file evidence. A proposal may contain up to 18
thoughts and each quotation up to 480 characters. Explanations and qualifications
belong in the answers with their source references. Generated answers, metadata,
topics and unresolved explanations pass the English output guard. These checks
establish structural conformance and citation integrity. Scientific assessment
requires review of the evidence.

An opted-in sync retries proposals that fail current validation. After a tool-only snapshot upgrade,
reuse requires an identical entry, source tree and complete evidence-file hash
set, plus citation validation against the new snapshot. The copied proposal
retains its original model, prompt, skill version and proposed status, and records
its prior proposal hash/path in `provenance.source_rebindings`. Reviews are not rebound. Replacements get new immutable paths and
hashes, and historical releases remain intact unless explicitly retired. Failed
replacement skills remain pending, without publishing their rejected content.
Original source evidence is preserved verbatim; it is never silently translated
to satisfy the output policy. Human rendering rejects non-English metadata or
answers instead of producing a mixed-language note.

There is no separate AI extraction for the human folder. ThoughtsGraph's proposal
view and the human renderer consume the same hash-bound `extract_thoughts`
package from a fixed machine release. Sync publishes that release before the
program renders Markdown; rebuilding `human/` is offline and leaves the proposal
unchanged. `[ai].max_parallel_packages` enables concurrency across papers, while
skills within a paper, release publication and human generation retain their order.

Current, source-bound proposals and registered records render together in one
paper note at `human/YYYY/MM/*_thoughts.md` (see §9), showing answers, quotations,
attribution and provenance. The generator and all
query paths never read private notes. An absent category means coverage is
missing; it does not establish that the paper lacks such a thought. Do not
manufacture authors' unreported reasoning.

### 16.2 Storage, retrieval and reading units

Store immutable papers/records/assets; retrieve small evidence units; read the
unit together with its definitions, assumptions, caption and methods. A paper
entry exposes a document outline and source files; a section exposes continuous
text with its children. Retain parent IDs, ordering, source-version/snapshot
identity and codepoint ranges. Do not rebuild full text by concatenating
potentially overlapping fragments. Raw TeX remains available alongside derived
reading text, including for sources without semantic records.

Exact version requests never silently fall back. Missing versions report the
available bindings. Internal `qec://` resource IDs and public citation URLs are
separate; only registered public URLs may be returned as canonical citations.
A local paper without a public URL remains available through research tools.

### 16.3 Retrieval, enumeration and coverage

Default keyword discovery uses a cached BM25 index of passage text, QEC term normalization, source-bound snippets and overlap suppression. Headers are a fallback only when no passage matches. Whole-file/section/metadata/bibliography hits are excluded unless their kind is requested; results retain relevance order across papers. This is lexical relevance, not semantic verification.

Keyword retrieval, optional vector candidates and typed field/relationship
queries share one pinned release. Hybrid ranking merges candidates and avoids
duplicate IDs; hard kind/source filters run before ranking. Similarity cannot
satisfy a parameter or distance bound. Structured queries enumerate all matches
through explicit pagination; top-k discovery is never called exhaustive.
Empty structured results retain a source-search route and report missing field
coverage, failed parsing, unavailable versions and unknown evidence.

Use exact/lower/interval evidence for distance lower thresholds; an upper bound
alone does not qualify. Keep code and circuit distance separate. Performance
comparisons bind code, presentation, circuit, noise instance, decoder, metric,
source, selection method and uncertainty. Missing target points stay missing;
reported, digitized, interpolated and simulated values are separate records.
Unknown, unreported, unextracted, excluded, failed and inapplicable stay distinct.
Software version means the reported version, never today's latest version.

Vector projections are rebuildable, optional and bound to source text hashes,
release, model identity/revision, dimension and normalization configuration.
Equal dimensions do not make models interchangeable. Index construction is an
offline writer operation; reads never rebuild or extract papers. A local lexical
vector baseline can run offline; external embeddings require explicit provider
configuration and must disclose their identity and coverage. No semantic quality
claim follows merely from computing vectors.

### 16.4 Small stable interfaces and task context

The MCP server and `query-tool` default to the research tool profile. The local CLI
also provides graph navigation and software queries against the same fixed release.
The generic MCP profile shares the read core.

| Research tool | Responsibility |
|---|---|
| `qec_list_papers` | Compact paper cards with metadata provenance and source versions |
| `qec_search` | BM25 keyword/vector/hybrid discovery with kind and exact source filters |
| `qec_fetch` | Read a paper outline, source file, section, occurrence or record |
| `qec_get_context` | Assemble bounded context for theorem, performance, construction, or thought |
| `qec_query_codes` | Enumerate exact code/parameter/distance conditions |
| `qec_query_performance` | Enumerate experiment-bound reported points |
| `qec_query_datagraph` | Query code, noise model and hardware entities and their source mentions |
| `qec_query_algebragraph` | Query distance, decoding and circuit optimization methods and their source or implementation evidence |
| `qec_trace` | Bounded typed relationships with evidence/state filters |
| `qec_status` | Registered sources, processing states, record/field/search coverage |

The generic profile provides `search(query)` → `{results:[{id,title,url}]}` and
`fetch(id)` → `{id,title,text,url,metadata}` in MCP text JSON. It exposes complete
registered evidence units with real public citation URLs. A result exceeding the
budget fails explicitly; it is never labeled full text after truncation.
Research tools additionally expose source/revision/snapshot identity, evidence,
unknowns, conflicts, scope, pagination and truncation. Declare output schemas
and validate successful tool results. Keep the deployed stdio protocol pinned to
`2025-06-18`; a newer reference link is not permission to change the protocol.

Context purposes identify missing components: theorem → definitions, assumptions,
proof and dependencies; performance → metric and experiment bindings;
construction → parameters, conventions, matrices/assets; thought → author
statements and linked evidence. Context selection is structural and explicit,
not a claim that all mathematical prerequisites have been inferred.

### 16.5 Maintenance, isolation and scale

Register all materials without publication/quality admission gates. Parse failures
retain their archive identity and searchable metadata; coverage must say that
full text is unavailable. `init` remains configuration-only; `sync` imports and
`rebuild` reconciles the archive. Publish before consuming claimed inputs.
Hash-bound caches include parser/schema/skill/model/index configuration; changes
invalidate the affected projections without overwriting older releases.

All indexing and context paths consume registered machine content only.
`human/YYYY/MM/*_thoughts.md` is a one-way view; personal notes live outside `human/`. A strict
service mounts only machine data; shell access to the whole workspace defeats
that operating-system boundary.

Keep Python/files/SQLite/FTS5 as the local starting point. PostgreSQL/pgvector,
shared HTTP transport and separate workers are future deployment choices, not
current requirements. At 10,000 papers and an assumed 25–100 units per paper,
768–1536-dimensional float32 vectors alone occupy about 0.77–6.14 GB (decimal),
excluding text, indexes, assets, versions and backups. This is a planning
calculation, not a capacity/latency result. Measure unit/asset distributions,
filtered recall, p50/p95 latency, concurrency, incremental/rebuild cost and peak
disk before choosing another backend. Do not emit a Markdown file per search unit.

### 16.6 Incremental delivery and acceptance

| Stage | Current status | Delivery |
|---|---|---|
| 1. Design integration | Complete | Retained Human.md, integrated summary and committed implementation contract |
| 2. Source reading | Implemented | Outline/full-file/section reads, strict versions, coverage and generic search/fetch |
| 3. ThoughtsGraph | Implemented | Nine categories, typed evidence, validated AI proposals, retrieval and human rendering |
| 4. Retrieval | Implemented; semantic quality unmeasured | Offline versioned vector projection, hybrid ranking and source fallback |
| 5. Task contexts | Implemented; structural selection | Purpose-aware context, typed trace, exact query aliases and missing-component reports |
| 6. Evaluation | Mechanics checked; scientific QA pending | Reproducible retrieval/context baselines, available real-source checks and documented limits |

Each stage is tested and committed separately; update its actual status with the
implementation. Do not treat a roadmap or generated fixture as a finished
scientific result. PDF/OCR, chart digitization, automatic theorem proving and
thousand/ten-thousand-paper production validation remain outside this iteration.

Stage 2 is implemented: document/file/section reads, strict version selection, field/source coverage and selectable MCP profiles. Full source files are read from registered snapshots with hash verification, including text outside parsed blocks.

Stage 3 covers nine thought categories, quotation-bound research records and
relations, `extract_thoughts` proposals and generated notes. With explicit
source-upload permission and `[ai].extract_proposals = true`, sync runs the four
extraction skills for missing or invalid proposals. Conforming proposals retain
their recorded skill version. `qec_search` can discover
`research_thought_proposal` items and `qec_fetch` reads them with their proposed status.

Stage 4 is implemented: `[retrieval].enabled = true` builds a hash-bound projection during sync/rebuild before publication. The local model is an offline lexical baseline; `openai_compatible` supports explicit remote embeddings with environment credentials and upload permission. Model revision, dimension, tokenizer and chunk configuration bind caches. New source text reuses unchanged chunk vectors; optional index construction failure publishes a stale binding with keyword fallback, while invalid source/record integrity still preserves the previous release. Research search supports keyword/vector/hybrid modes, pre-ranking filters, pagination, visible fallback and integrity-checked rebuild. Vector offsets refer to derived search text; authoritative citation coordinates come from fetch.

Stage 5 is implemented: purpose-aware context and typed directional tracing, current-evidence classification/check-weight/noise filters, comparison-condition grouping, missing/unknown/conflict reporting and separate source candidates. Record enumeration retains pagination; source candidates cannot satisfy hard conditions.

Stage 6 has executable mechanics checks in `tools/reproduce_knowledge.py` and a source-bound real-paper retrieval smoke runner in `tools/eval_retrieval.py`. Run commands and limitations are recorded in the [validation index](../../validation/README.md). These are not independently labeled scientific QA. Current-run results belong in dated validation evidence, not permanent capability claims.

### 16.7 Evidence of benefit

Compare A (direct reading where it fits), B (source search plus reading) and C
(B plus domain fields, relationships and task context) with the same corpus,
model and cost budget. Record the actual tool inputs/outputs, evidence locations,
correctness, filtered recall, context completeness, unknown/conflict handling,
returned characters/tokens, latency, failures and maintenance cost. Synthetic
offline regressions establish mechanics only; they cannot establish model answer
quality. A future curated set of 50–100 real QEC questions is a useful starting
point, not an industry standard or an already completed benchmark.

### 16.8 Usability acceptance and release discipline

**Implemented** means executable mechanics exist. **Usable** additionally requires a pinned evaluation on at least five real papers, independent human labels for 50–100 natural questions, and the checks below. Current stages are **not yet Usable**: the eight-question smoke set is engineering evidence with post-retrieval anchor selection, and automatic canonical entity resolution is absent. A paper without an applicable code or experiment must remain explicitly inapplicable/unknown; do not manufacture records to meet a quota.

| Stage | Repeatable real-data check | Human acceptance still needed |
|---|---|---|
| 1. Design | Documentation commands, links and bilingual contracts pass; each capability names its implementation and limits | Confirm transaction/migration decisions before retiring compatibility |
| 2. Source reading | Run `reproduce_knowledge.py --machine` on a copied pinned release; every returned quotation resolves to the expected file/hash/range; zero wrong-version substitutions | Check title/author identity and section/abstract/algorithm/assumption coverage against each original paper |
| 3. ThoughtsGraph / domain data | Enumerate all four proposal types and exact fetch; schema/source checks pass; generated human pages remain byte-stable under unrelated releases | Blind review at least 30 outputs per skill; label missing prerequisites, entity/experiment bindings and abstentions; assess precision by skill, not aggregate count |
| 4. Retrieval | Run `eval_retrieval.py` with frozen independently labeled cases; report recall@5/10, MRR@10, response size and latency for literal/BM25 on the same release | Release target: recall@5 ≥ 0.80 on at least 50 questions over ≥5 papers, plus manual review of misses; smoke results do not satisfy this gate |
| 5. Task context | Replay source-reading/search/context cases with exact evidence locators and expected missing components; no stale, wrong-version or unrequested candidate dependency | For applicable code/performance questions, compare explicit records and conditions with human labels; no automatic record availability claim until evidence-bound entity resolution is accepted |
| 6. Evaluation | Retain commit, interpreter/dependency versions, release/data hashes, commands, metrics, failures and omitted checks; compare identical inputs | An independent reviewer signs scientific answer and per-skill judgments; source fidelity must be 100%, zero private-note leakage or promotion of proposals |

Before claiming Usable, freeze precision/completeness targets for each skill and task category with the reviewer **before** tuning against the evaluation set. Pending targets or missing judgments mean acceptance is pending, even when engineering tests pass. Record human identity/approval separately from the local AI-review self-assertion.

Copy only the registered machine tree from the real workspace for read-only evaluation. Do not copy/read `human/`, personal notes or credentials; keep reports outside the copy. Use the repository's verified Python environment:

```sh
python tools/reproduce_knowledge.py --machine /path/to/copied-machine --out build/knowledge-real.json
python tools/eval_retrieval.py --machine /path/to/copied-machine --cases validation/retrieval_qa.json --out build/retrieval-eval.json
```

The bundled cases exercise the smoke gate only; independently labeled cases must use their own frozen path and release. Do not silently rebuild the original workspace or refresh review hashes to obtain a pass. Report pre/post metrics only for genuinely comparable methods; a literal-versus-BM25 comparison on current code is not a replay of historical code.

Routine changes may merge to main independently of release tags. Use authoritative
sources and exact research records to rebuild derived artifacts in a new workspace
when an older machine or snapshot contract is unsupported.

## Appendix A — Decision record (supersedes the standalone ADRs for current behavior)

| Decision | Current resolution | Context | Alternative considered now | Reason / tradeoff |
|---|---|---|---|---|
| **D1 — One workspace, one writer** | Immutable release + POSIX lock + atomic pointer; no distributed writer. | Local recovery must remain auditable. | Distributed writers or in-place mutable state. | Retain lock + immutable publish; concurrency waits for a tested CAS/recovery protocol. |
| **D2 — Evidence is layered, not a score** | Source/claim/review/computation/build states remain separate; default filtering excludes inactive states. | Claims and evidence have different meanings. | One confidence/verified score. | A scalar hides unsupported assumptions and stale evidence. |
| **D3 — Read-only agents** | Fixed-scope, budgeted CLI/Python/MCP reads; no path/SQL/shell access; stdout protocol only. | Agents need bounded, repeatable reads. | Arbitrary filesystem/SQL tools. | Fixed resources reduce scope errors; machine-only mounts enforce access. |
| **D4 — Human view isolation** | One thoughts note per paper from a pinned release with per-file atomic publication and `human_stale` recovery. | Private notes must stay outside machine evidence. | Bidirectional vault ingestion. | The history limits file ownership to generated notes. |
| **D5 — Lean integration removed** | The workspace focuses on the paper knowledge base. | Original paper sources remain intact. | Keep experimental execution. | Remove build and toolchain dependencies. |
| **D6 — CodeGraph is reference only** | Architecture comparison, no copied code, no imported performance claims; attribution retained. | Code intelligence offers architectural ideas. | Vendor the engine or adopt performance claims. | Its workload differs; preserve attribution and measure this project separately. |
| **D7 — Current derived formats** | Standalone snapshots, workspace releases, preparation material and renderer history use their current contracts. | Each format has one reader and one publisher. | Multiple active format versions. | Rebuild derived outputs from authoritative input when a contract is unsupported. |
| **D8 — Schema ownership is singular** | Packaged schemas are canonical; unknown schemas are rejected, not reinterpreted. | Editable duplicate schemas can diverge. | Maintain root and packaged copies. | Packaged resources own validation; reject unknown versions. |

## Appendix B — Primary references

1. [SQLite: appropriate uses](https://www.sqlite.org/whentouse.html)
2. [SQLite FTS5](https://www.sqlite.org/fts5.html)
3. [DuckDB Parquet](https://duckdb.org/docs/stable/data/parquet/overview)
4. [Docker storage](https://docs.docker.com/engine/storage/)
5. [pylatexenc 2.10 LatexWalker](https://pylatexenc.readthedocs.io/en/v2.10/latexwalker/)
6. [CodeGraph](https://github.com/colbymchenry/codegraph)
7. [leanblueprint](https://github.com/PatrickMassot/leanblueprint)
8. [Error Correction Zoo data](https://github.com/errorcorrectionzoo/eczoo_data)
9. [OpenAI MCP search/fetch](https://developers.openai.com/api/docs/mcp)
10. [MCP tools (deployed protocol)](https://modelcontextprotocol.io/specification/2025-06-18/server/tools)
11. [Microsoft Learn MCP](https://learn.microsoft.com/en-us/training/support/mcp-developer-reference)
12. [Context7 clients](https://context7.com/docs/resources/all-clients)
13. [DeepWiki MCP](https://docs.devin.ai/work-with-devin/deepwiki-mcp)
14. [Anthropic tool design](https://www.anthropic.com/research/writing-tools-for-agents)
15. [PostgreSQL text search](https://www.postgresql.org/docs/current/textsearch-controls.html)
16. [pgvector](https://github.com/pgvector/pgvector)

Historical rationale and superseded pages are available in Git history only; they are not part of the current documentation tree.
