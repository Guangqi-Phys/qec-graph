# Data and search

> **Status: Current (0.6.x).** Research records, evidence policy and query contracts.

> **English** · [中文](data-and-search.zh-CN.md)

QEC Graph keeps the original sources, the graph extracted from them, and
versioned research records. Search results refer to the machine release that
served the query, so you can trace a result back to the same data later.

## On this page

- [What the workspace stores](#what-the-workspace-stores)
- [How the five graphs work together](#how-the-five-graphs-work-together)
- [Research record types](#research-record-types)
- [Search by keyword, source, or structured fields](#search-by-keyword-source-or-structured-fields)
- [Explore DataGraph](#explore-datagraph)
- [Explore AlgebraGraph](#explore-algebragraph)
- [AI proposals](#ai-proposals)
- [Read and reproduce a query result](#read-and-reproduce-a-query-result)

> [!IMPORTANT]
> A field marked `known` means evidence is attached; it does not mean the
> paper's theorem is mathematically verified. Distance bounds, review states
> and Lean (deferred) remain separate evidence dimensions.

## What the workspace stores

| Layer | Contents |
| --- | --- |
| Original sources | `archive/` keeps submitted package bytes by SHA-256 and receipts with the original filename and claim time. The registry tracks the source tree, selected entry point, processing outcome, and upstream work and version when known. A failed extraction can still have a registered `source_artifact`. |
| Source graph | Parsed LaTeX files and blocks such as definitions, theorems, proofs, equations, tables, and figures. Nodes carry source paths, line and character spans, and content hashes. Edges capture structure, references, and explicitly qualified proof or dependency relations. |
| Research records and assets | Typed records for QEC objects, experiments, and software, plus exact revision links and field-level evidence. Registered assets such as matrices, circuits, or data files have byte lengths and content hashes. Queries expose assets bound to eligible records. |
| Releases and status | `machine/` stores immutable releases, source snapshots, records, and query indexes. Operational status reports package counts and whether the generated views are current. |
| Human views | `human/YYYY/MM/*_thoughts.md` contains one derived question-and-answer note per paper. Personal notes live outside `human/`. Workspace MCP reads from `machine/`. |

Importing a paper creates the source graph for supported TeX and can generate
`code_parameters_mention` proposals for recognized parameter notation. A proposal carries
its source location and any unresolved fields. Structured code parameters,
distance bounds, experimental conditions, and performance data points depend on
explicit records and evidence. Source links preserve what the paper reports.
Mathematical checks and semantic review carry separate evidence. Lean is
deferred in 0.6.x; any experimental Lean fixture is not a verification claim.
[Graph semantics and data contracts](../design/DESIGN.md#4-data-contracts)

## How the five graphs work together

SourceGraph provides document structure, original text and exact source locations,
including definitions, assumptions, proofs, equations and ordinary prose mentions.
LemmaGraph lists only explicit Theorem, Lemma, Corollary and Conjecture
declarations in supported TeX forms. A declaration qualifies without a proof
or verification. Ordinary mentions and AI-only proposals do not qualify.
LemmaGraph entries contain the declaration, with proof text available separately
in SourceGraph.

The console reads the selected release and recognizes theorem environments,
aliases declared with `\newtheorem`, `\proclaim` blocks and some hand-set headings.
Open the source evidence to inspect the original declaration and its line numbers.
Hand-set declarations carry the `proposed` extraction status.
Select Conjecture (猜想) in the type menu to bookmark the filtered console
view at `#search/lemma/conjecture`.
Searching for `Theorem 12` or `Conjecture 2` matches the corresponding explicit heading and preserves
distinct occurrences. Numbers assigned only during TeX typesetting are unavailable
for numbered searches. New `lemmagraph.json` exports use the same rules.
Historical snapshots remain unchanged.

DataGraph lists code instances, error models and hardware, with source mentions
grouped across papers when identity can be established. AlgebraGraph indexes
reported distance, decoding and circuit optimization methods and their
implementation evidence.
ThoughtsGraph records why a problem matters, how the paper approaches it and
what questions remain. All five views share source versions and object identities.

```mermaid
flowchart LR
    T["ThoughtsGraph: questions and ideas"] -->|"related records"| D["DataGraph: codes, noise and hardware"]
    A["AlgebraGraph: algorithms"] -->|"source evidence"| S
    T -->|"quoted source"| S["SourceGraph: text and versions"]
    D -->|"source evidence"| S
    L["LemmaGraph: theorems, lemmas, corollaries and conjectures"] -->|"declaration spans and context"| S
```

For example, understanding a decoder improvement may start with its motivation
and approach in ThoughtsGraph, continue with the method in AlgebraGraph and the
reported code and noise in DataGraph, and look up explicitly declared results in LemmaGraph. SourceGraph
provides the original text throughout. The arrows show reading paths; only
explicit, evidence-bound relationships establish a recorded dependency or link.

## Research record types

The code examples use the bundled 13-qubit hypergraph-product (HGP) example
to illustrate `qecgraph.research` records. The experiment below uses
hypothetical settings and counts. [Bundled HGP example](../../examples/paper/sections/hgp.tex)

### Papers and codes

Paper lists and cards expose an offline `arxiv_id` and its origin. A registered arXiv abstract URL takes precedence over a unique ID in an archive filename. Ambiguous filenames leave the ID unset and list the candidates. A filename does not change the registered paper identity or citation URL.

| Record kind | Example |
| --- | --- |
| `paper_version` | Stores `work_id`, `upstream_version`, and `source_snapshot_id`. An arXiv paper's `v2` and `v3` can have distinct source snapshots under the same work ID. |
| `code_parameters_mention` | In a supported paragraph such as “A CSS quantum code has parameters `[[13,1,3]]`”, import can propose `n: 13` and `k: 1`, preserve the full notation and its source span, and leave `code_ref` and `distance_interpretation` unresolved. |
| `classical_code` | Describes a classical input, such as the binary length-three repetition code with a `2 × 3` parity-check matrix. |
| `code_family` | Describes the class of ordinary hypergraph-product codes. A family can contain many instances with different seed choices. |
| `construction` | Specifies the recipe for building HGP checks from two repetition seeds. A reconstructable `matrix_recipe` includes the field, shape, indexing, bit order, formula, recipe version, and exact seed revisions. |
| `quantum_code` | Identifies the particular quantum code constructed from those seeds, with `n: 13`, `k: 1`, and links to its construction, check-matrix representations, and distance estimates. |
| `check_matrix` | Records a concrete representation of the instance, such as its `H_X` and `H_Z` check-matrix assets and qubit order. Check-weight statistics specify the check set, sector, and scope, such as X stabilizers. |
| `distance_estimate` | Binds a subject and a metric. For a joint CSS distance of 3, `relation: "exact"` has `lower_bound: 3` and `upper_bound: 3`. A weight-3 logical witness supports `relation: "upper_bound"` with `lower_bound: null`. |

These records let you follow a paper's notation to a specific instance once
`code_ref` is resolved, then inspect the matrices and the evidence for its
distance. The historical HGP example includes a finite enumeration check.

### Circuits, experiments, and results

Suppose a paper describes a simulation of that code with three syndrome
rounds and reports a logical error rate at `p = 0.005`.

| Record kind | Example |
| --- | --- |
| `syndrome_measurement_circuit` | Links the check-matrix representation to the three-round syndrome circuit, with its circuit asset and boundary conditions when supplied. A depth measurement gives its counting rule and unit, such as `two_qubit_layers` in `layers`. |
| `noise_model` | Describes where errors occur, such as two-qubit depolarizing noise after each CNOT. It records whether idle errors, loss, erasure, and leakage are included or excluded when the source establishes this. An unresolved channel field stays `null`. |
| `noise_model_instance` | Binds the model to the circuit and stores `reported_coordinates`, such as `{"p": 0.005}`. Fill `resolved_channel_parameters` when the source establishes what that axis value means for the gates or other channels. |
| `decoder` | Binds the decoding algorithm and the settings used for this experiment, such as minimum-weight perfect matching with a specified weighting rule. |
| `hardware_model` | Records assumptions such as which qubits can interact and whether all CNOTs have the same duration, when the paper specifies them. |
| `experiment` | Links the paper revision, code, check-matrix representation, circuit, noise model, and decoder. An exact link identifies which circuit and decoder the reported result belongs to. |
| `metric` | Defines the event, denominator, and unit, such as a wrong final logical parity per accepted shot, expressed as a fraction. A per-round rate has its own metric. |
| `performance_curve` | Groups performance data points on the same curve, such as logical error rate versus `p` for the three-round experiment. It links the exact experiment and metric revisions. |
| `performance_data_point` | Links the experiment, noise-model instance, metric, and optionally the performance curve. For 20 failures in 10,000 shots with zero discards, the value is `0.002`. In real records, the reported value, counts, and confidence interval each need an exact source locator when supplied. |
| `execution_environment` | Describes the environment of an actual run, such as the operating system, CPU architecture, interpreter, and dependency versions. |
| `execution_run` | Ties a specific execution to its environment and execution evidence, such as a saved log and output hash. A local reproduction can link back to the reported experiment through `experiment_ref`. |

The synthetic fixture shows how partial data is stored. `demo:noise-point`
has the axis coordinate but leaves the channel mapping unresolved. The
linked `demo:point` has `value: null` because the fixture supplies no logical
failure rate. [Linked synthetic fixture](../../tests/fixtures/performance_context.synthetic.json)

### Software and algorithms

| Record kind | Example |
| --- | --- |
| `algorithm` | Minimum-weight perfect matching (`MWPM`) identifies the method that a `decoder` can reference. |
| `software_project` | `software:stim` identifies the Stim project and its repository. |
| `software_distribution` | The `stim` package in the `pypi` ecosystem links back to the project through `project_ref`. |
| `software_release` | Stores an exact package version, for example `version: "1.2.3"` when a manifest pins that version. Its `distribution_ref` identifies which package it belongs to. |
| `software_usage` | A citation can use `usage_kind: "citation"`. If the methods section explicitly says Stim simulated a particular experiment, `source_reported_use` binds that paper and experiment. `locally_observed_use` binds a real run. Keep `release_ref: null` when the version is unknown. |
| `software_catalog_observation` | Captures a dated observation such as the repository's `archived` and `disabled` flags from a metadata refresh. The field evidence links the catalog source that recorded the API URL and response hash. |
| `catalog_source` | Identifies the catalog or upstream metadata source and its checked scope. For example, the bundled seed records that its coverage is non-exhaustive. |

Importing the bundled catalog creates catalog, project, distribution, and
algorithm records. A usage record needs evidence of what the paper or run
actually used, including the version when available. [Bundled software catalog](../../qecgraph/catalog/software_catalog.seed.json)

### Research thoughts — ThoughtsGraph

The `research_thought` kind preserves one source-grounded thought per record.
Its nine categories correspond to the questions retained in
[Human.md](../design/Human.md):

| `category` | What to retain |
|---|---|
| `problem` | The question or limitation the paper addresses |
| `motivation` | Why that question matters |
| `approach` | The proposed method or route to a solution |
| `intuition` | An intuition or guiding idea stated in the paper |
| `assumption` | A premise or restriction important to the argument |
| `conclusion` | The reported outcome and its scope |
| `open_question` | An unresolved issue or suggested next question |
| `surprising_result` | A surprising or counterintuitive finding identified in the source |
| `side_result` | A result outside the main line of the paper |

Read `approach` together with `conclusion` to assess what was accomplished.
`relation_to_prior` can record an extension, strengthening or contradiction of
prior work; it remains unknown when the source does not establish the relation.

Each record includes `statement`, the verbatim `source_quote`, `attribution`
and a `source_ref` to an exact `paper_version` revision. For `author_explicit`,
the statement must equal the quotation. `editorial_inference` identifies a
human or AI interpretation supported by that quotation. Real records bind both
fields to the same source span; successful quotation checks do not verify the
paper's conclusion or turn an interpretation into the author's words.

`addresses_refs`, `motivated_by_refs`, `extends_refs` and `contradicts_refs`
link exact revisions of other thoughts. `related_refs` can connect a thought to
research records such as a construction, decoder or experiment. An `assumption`
thought captures the paper's premise; it does not automatically create a
reviewed theorem dependency. Current source-bound AI proposals and registered
thoughts render together in `human/YYYY/MM/*_thoughts.md`, one file per paper.
AI answers remain proposed; missing answers are explicit. Since v3, the skill also extracts
quoted bibliographic metadata and main topics for the note's Obsidian properties.
Skill v4 reads numbered body/appendix files and quotes short key sentences
(preferably under 240 characters, at most 480 for new extraction), keeping
explanations in the answer. Existing proposals remain readable.
Search reads the pinned machine release. [Layout and file ownership](workspace.md#obsidian-and-machine-isolation)

### Fields, revisions, and evidence

Each `qecgraph.research` record has a `schema`, stable `id`, exact
`revision`, `kind`, `data`, `field_evidence`, and `is_synthetic` flag. A
reference such as `{"id": "demo:source", "revision": "r1"}` names the exact
source revision. Evidence can also specify the source location and the limits
of the extraction or check. In this excerpt from the synthetic code example,
the fixture supplies the qubit count, and the construction is still unknown.

```json
{
  "data": {"n": 13, "construction_ref": null},
  "field_evidence": {
    "/data/n": {
      "status": "known",
      "source_ref": {"id": "demo:source", "revision": "r1"},
      "method": "synthetic_fixture"
    },
    "/data/construction_ref": {"status": "not_extracted"}
  }
}
```

Use `null` for unknown fields. `not_extracted` indicates unfinished
extraction. `unresolved` can indicate an ambiguous link. `not_reported`
requires a dated check of a specified part of the source. `not_applicable`
and `conflicting` record why the field has no single value. Default workspace
queries filter synthetic records and stale provider approvals. Proposed or draft
records remain visible with their `review_status`; they are never treated as verified.
The research schema lists the supported kinds, the fields that must be present
for each kind, and the shape of nullable `{id, revision}` links. Its
`x-qec-target-kinds` annotations describe the allowed target kinds. A JSON
Schema validator also checks evidence metadata, managed asset IDs, and
portable value constraints such as matrix recipes, code parameters, bound
direction, measurement units, and rates.
QEC Graph checks consistency between related values, that the exact target
revision is present, that the pointer resolves to the value, and that the
records agree.

[Research record schema](../../qecgraph/validators/schemas/research.schema.json)

## Search by keyword, source, or structured fields

The MCP research profile and `qec-graph query-tool` expose the same read-only tools.
Pass JSON arguments to select a view or narrow the results.

| Goal | Tools | How to start |
| --- | --- | --- |
| Find a paper by title, author, topic or year | `qec_list_papers` | Pass a title or author in `query`, or filter by `topic` and `year`. |
| Find a term, label, source, or record | `qec_search` | Pass `query` and optionally `kind`, `limit`, and `offset`. Use `kind: "code_parameters_mention"` to focus on notation proposals. |
| Read a passage or a record | `qec_fetch` | Pass a result's `id` as `identifier`. Use `view: "raw"` for source text or `view: "reading"` for display text. Source ranges use half-open Unicode code point offsets. |
| Read context or trace graph relations | `qec_get_context`, `qec_trace` | Supply an exact ID and an optional record `revision`. Set a traversal depth or choose the relations to follow. |
| Filter quantum codes | `qec_query_codes` | Use `n_min` or `n_max` to filter code size. For a hard distance bound, specify the metric ID and choose a sector (`joint` by default). The default `verified` policy requires current bound evidence and accepts an exact `metric_revision`. For a workspace hard filter with `source_reported`, specify `metric_revision`. The distance estimate must name a check-matrix representation linked to the code and cite a span in the current source projection. |
| Find performance data points | `qec_query_performance` | Filter by `code_id`, `decoder_id`, `noise_model_id`, or `metric_id`. Use `complete_only: true` for points with the required context bound. Coordinate selection supports exact or nearest reported points and returns the actual reported coordinate. |
| Explore codes, noise models and hardware | `qec_query_datagraph` | Inspect entities and page through their source mentions. |
| Explore reported methods | `qec_query_algebragraph` | Filter by kind, name, code or source version and inspect implementation evidence. |
| Inspect workspace status | `qec_status` | Pass `{}` to read the latest recorded operational status alongside the connection's fixed knowledge release. If the operational report is missing or malformed, `operational_status` is `null`; the fixed release and its coverage are still returned. |

For example, after importing the bundled paper, search for HGP.

```sh
qec-graph query-tool qec_search --workspace . --arguments /dev/stdin <<'JSON'
{"query":"HGP","limit":5}
JSON
```

Copy a result's `id` into `qec_fetch` to retrieve the exact source or record.
MCP clients can list paper resources and read the `qec://source/` resource
URI of an exact passage returned by a tool. In the local CLI, `query show` and
`query context` accept `--revision` to select an exact research record.
Use `search TERM --view reading` for display excerpts, and `deps` or `impact`
to follow dependencies or their reverse. `query software` searches software
catalog entries and links their reported usage records.

```sh
qec-graph query codes --workspace . --n-min 10 --n-max 100 --limit 5
qec-graph query performance --workspace . --coordinate-name p --coordinate 0.01 --selection exact
qec-graph query software --workspace . --query Stim --limit 5
```

Pass `--release RELEASE_ID` to repeat a query against the same workspace release.
Use `--machine` to query a mounted machine directory directly.

A workspace populated only by paper imports can contain notation proposals
and source passages while the structured instance or performance query comes
back empty. For distance filtering, check the metric, sector, direction of
the bound, and evidence policy. For performance, compare the returned metric
definition, experiment and curve revisions, noise, decoder, and unresolved
conditions before comparing values. [Import and review records](advanced-usage.md#manage-the-obsidian-vault-and-research-records)

## Explore DataGraph

Use `qec-graph query datagraph` or the MCP tool `qec_query_datagraph` on a
fixed release. The default entity view covers only code instances, error models
and hardware, exposed as `code`, `noise_model` and `hardware`.
Explicit code identities and conservatively normalized names can group mentions
across papers. Parameter-only mentions such as `[[n,k,d]]` and broad code-family
labels are omitted from the entity list. Each entity retains the original source
spans for its matching mentions.

Use `--mention-limit` (1–100, default 5) and `--mention-offset` (default 0) to
page through an entity’s evidence. The corresponding MCP fields are
`mention_limit` and `mention_offset`. For the next page, select the entity by
ID and use its `mention_continuation`. The regular `limit` and `offset` page
through results.

The default view uses the published `datagraph-v5` projection. A normal
`qec-graph sync` backfills it in a writable workspace. Reconnect to the new
release to read the updated index. Reads use published artifacts and never
rerun extraction. Archived sources, prior releases, AI extractions and curated
research records remain available through their existing access paths. The
historical evidence view is available with `query datagraph --legacy` or
`graph: "legacy"` in MCP. Existing queries with `kind=performance` also use it.
Verified distance bounds and experiment-bound performance records remain
available through `qec_query_codes` and `qec_query_performance`.

## Explore AlgebraGraph

Use `qec-graph query algebragraph` or `qec_query_algebragraph` for reported
`distance`, `decoder` and `circuit_optimization` methods. Search by name or
reported abbreviation with `query`, filter by exact code label with `code`,
and select exact labels for comparison with MCP `names` or repeated CLI
`--name` options.

| View | What it returns |
| --- | --- |
| `list` | Method mentions and research records with IDs. |
| `stats` | Counts by label, origin and source version, with applicability and implementation status. |
| `compare` | Label groups with example IDs and reported conditions. |
| `evidence` | Source spans, quotations and research record revisions. |
| `implementation` | Implementation evidence for each matching paper-specific method. |

`applies_to` reports stated applicability. `used_with` reports a specific use.
Missing applicability stays unknown. A circuit optimization entry requires
evidence of an optimization method. Existing DataGraph queries for decoder
or distance methods, or for the implementation view, continue through the
AlgebraGraph route.
[CLI examples and implementation workflow](advanced-usage.md#inspect-method-implementations)

To export a self-contained HTML directory from the source checkout, set
`$release_id` to the machine release to inspect.

```sh
python tools/report_datagraph.py --machine ./machine --release "$release_id" --out build/datagraph.html
```

Search by name, abbreviation in the text, code, or paper title. Select two to
four rows and click **Compare selected**. Selections persist across filters.
Use **View** to inspect source locations, quotations and implementation evidence.
The directory includes source excerpts. Keep it outside machine and personal
note directories and export again to reflect a newer release.

An optional `--assessments FILE` adds proposed reproduction notes only to
the HTML report. Use a JSON object with `format` set to
`qecgraph.method-assessments/1`, the exact `release` ID, and an `items`
array. Each item supplies a `method_id`, its `evidence_id`, an English `reason`,
an `artifact` label or null, and a `status` of `reference_found`,
`insufficient_evidence`, `needs_review`, or `independent_reproduction`.
Only unresolved methods accept a note. The exporter checks IDs and shows the
artifact label as text. Notes cannot replace machine evidence or authorize execution.

## AI proposals

AI extraction artifacts are listed by `qec-graph ai proposals`. Validated items publish as research records with `origin: ai_extracted`. Source references identify the projection file and 1-based inclusive line range.

### Extract and read research thoughts

With a provider configured and `[ai].extract_proposals = true`, `sync` runs
`extract_thoughts` alongside the other extraction skills. AI must be enabled,
credentials available and source upload allowed. New configurations enable
proposal extraction by default and select OpenRouter with
`deepseek/deepseek-v4.1-flash-1017`, leaving the API key for the user.
With `extract_proposals = false`,
this semantic extraction does not run; AI normalization/structure fallback has
separate controls. The output keeps
exact quotations and source references and remains a proposal, including when
`attribution` is `author_explicit`. A review decision does not automatically
convert it to a `research_thought` record.

The current [skill v7](../../qecgraph/llm/skills/extract_thoughts/SKILL.md) specifies
the extraction procedure, all nine category boundaries and a complete JSON
example. It directs the model to distinguish the initial problem, its motivation,
the method and the outcome, then check intuition, assumptions, open questions,
surprising and side results. Conditions such as noise, idle/loss treatment,
decoder and simulated range stay with the claim. Missing categories and context
go in `unresolved`; the model must not invent them. Exact author quotations use
`author_explicit`; paraphrases and interpretations use `editorial_inference`.

The skill produces thought items, not relationships between them. Links such as
`addresses_refs`, `extends_refs` and `contradicts_refs` belong to separately
curated, evidence-bound research records. Program checks enforce the schema,
valid source ranges and verbatim quotations; they do not establish that a
category or interpretation is scientifically correct.

The output contract requires English answers, metadata, topic tags and
`unresolved` entries. An opted-in `sync` retries invalid or missing proposals.
Conforming proposals retain their recorded skill version and source binding.
Human notes read the same machine results without another AI call.

Search bound thought proposals through the research profile:

```sh
qec-graph query-tool qec_search --workspace . --profile research --arguments /dev/stdin <<'JSON'
{"query":"decoder","kind":"research_thought_proposal","include_proposals":true,"limit":5}
JSON
```

Use a returned ID with `qec_fetch` to inspect the proposal and its quotation.
Check the original passage and record an explicit review decision. To publish
a research record, prepare the source-bound JSON and use the
[research import workflow](advanced-usage.md#manage-the-obsidian-vault-and-research-records);
its evidence and review status remain explicit.

Search registered thought records separately:

```sh
qec-graph query-tool qec_search --workspace . --profile research --arguments /dev/stdin <<'JSON'
{"query":"decoder","kind":"research_thought","limit":5}
JSON
```

Pass a record's `id` and `revision` to `qec_get_context` with `purpose: "thought"`
for linked records and evidence, or to `qec_trace` for typed relationships.
Editorial-inference relations are candidates and require `include_candidates`
to follow. Missing components stay explicit. An empty result does not mean
the paper contains no such idea; search its source text and check extraction
coverage. Proposal search requires opt-in; registered records may still have
draft/proposed review status.

## Read and reproduce a query result

Use `scope` and `knowledge_snapshot` to identify the release, and `coverage`
to see what is registered or indexed. If a result is `truncated`, use its
`continuation` as the next `offset` when the tool supports paging. A response
budget can shorten a page, and the continuation starts at the next complete
result. For a source passage that exceeds the response budget, request a smaller character
range. An empty result describes the search and release you queried.

An MCP connection fixes the knowledge release at startup. Reconnect after
`sync` to read the newly published release. If the client configuration came
from `mcp-config`, regenerate it to update its explicit release ID. The CLI
also accepts `--release` to repeat a query against a particular release.
[MCP setup](../../README.md#mcp)

### Document reading profiles

Workspace MCP defaults to the `research` profile. `qec_fetch` accepts an exact `identifier` and
`view: "outline"`, `"raw"` or `"reading"`. Outlines use `limit`/`offset`;
source ranges use original Unicode `char_start`/`char_end`. A document returns
its registered source files separately, preserving include boundaries. A section
returns continuous text through the next section boundary, including subsections.
Exact `source_version_id` requests never fall back to a different version.

Pass `view: "graph"` to `qec_fetch` with a paper identifier. The paginated results give source nodes in paper order, their parent IDs, registered research record references, and explicit within-paper edges. Use returned IDs to fetch exact source and record evidence. Edge status retains the distinction between a textual reference and a declared dependency. The graph also shows outgoing `cites_paper` edges when a TeX citation key has one local BibTeX or TeX bibliography entry and its explicit DOI or arXiv identifier matches one registered version. Matching is offline. Duplicate keys and competing identities remain unresolved.

`--profile compatible` exposes just `search(query)` and `fetch(id)`, returning
citable evidence units. Register a version-specific public `canonical_url` in
`[sources."<source-tree-hash>"]` alongside `work_id`, then rebuild. No URL is
invented for local sources; they remain available in the research profile.
Large generic fetches fail with `BUDGET_TOO_SMALL`; use research ranges or a
larger session budget. `qec_status` reports full-text and metadata-only coverage.

Pass `unit: "section"` to `qec_search` to group source hits under their nearest authored section or subsection. Unsectioned text uses the paper as its group. Each group retains its strongest evidence hit and the exact occurrence ID. The default evidence search continues to return individual source blocks and records.

### Optional hybrid retrieval

Enable the local projection in `qecgraph.toml`, then run sync or rebuild. The
local model hashes lexical features; it is an offline retrieval baseline, not a
pretrained semantic model. The optional index stores chunk vectors as content-addressed float32 files. Unchanged
chunks reuse their vectors across releases. BM25 reads registered text and stays
available independently of the optional index. Private notes are excluded.

```toml
[retrieval]
enabled = true
provider = "local"
model = "qecgraph-word-char-hash"
model_revision = "1"
dimensions = 512
chunk_chars = 2048
allow_source_upload = false
```

For semantic embeddings, use an OpenAI-compatible endpoint. Set `provider` to
`"openai_compatible"`, the actual `model`, an operator-pinned `model_revision`,
`base_url`, supported `dimensions`, `api_key_env`, and `allow_source_upload = true`.
Never put a key in this table. The model/revision must identify the same embedding
space during ingestion and queries; dimensions alone are insufficient.

`qec_search` accepts `mode: "keyword"` (the BM25 default), `"vector"` or `"hybrid"`.
`kind` and exact `source_version_id` restrict candidates before ranking. Results
include index identity and coverage. Keyword ranks all-term matches before partial
matches, then uses BM25 score across papers. Workspace CLI `search` uses the graph
text index for direct graph lookup. Use `query-tool qec_search` or MCP for passage
discovery with the ranking described here. Hybrid mode reports keyword fallback when
embeddings are unavailable; vector-only mode returns an explicit error. Source
and record results are discovery candidates, never proof of a hard condition.
After explicit research-record imports, refresh the projection with sync.
The writer checks `max_chunks` and `max_total_chars` before publishing; failures
leave source publication available. Run rebuild to regenerate an older-format or damaged index.

### Research context and exact conditions

In the research profile, `qec_get_context` adds `purpose`:
`theorem`, `performance`, `construction` or `thought`. It returns whole
source blocks/records, typed evidence links, `missing_components`, `unknown_fields`
and `conflicts`. Local definitions are labeled context, not inferred dependencies.
The root is never silently shortened.

`qec_trace` accepts an exact identifier/revision, `relations`, `direction`
(`outgoing`, `incoming`, `both`), `depth`, `max_nodes` and `include_candidates`.
Stale/unbound/unresolved edges remain excluded; candidate relations require opt-in.

`qec_query_codes` retains the distance policy and adds `k_min`/`k_max`,
`classification` (such as `css`), and the complete triplet `check_weight_max`,
`check_weight_sector`, `check_weight_scope`. Classification and weight need current
source evidence. Distance and weight must qualify on the same check-matrix revision.
`qec_query_performance` adds exact `circuit_id`, `source_version_id`, `idle` and
`loss` (`included`/`excluded`). Unknown noise conditions never satisfy those filters.
Reported points are not interpolated. `comparison_group` groups identical bound
conditions; missing conditions leave it null and mathematical validity is not asserted.

These exact queries enumerate records with pagination and field coverage. Pass
`source_query` to obtain a separately labeled, bounded set of raw-source candidates;
those candidates do not count as confirmed parameter matches. Empty field results
always retain a source-search route.
