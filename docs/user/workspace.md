# Workspace guide

> **Status: Current (0.6.x).** Workspace configuration, Obsidian and provider handoff.

> **English** · [中文](workspace.zh-CN.md)

This guide covers `qec-graph`, `qec-latex-split` and `qecgraph-mcp` on the
current checkout. The system design defines the contract and the validation
index lists the executable checks. [System design](../design/DESIGN.md)
· [Validation index](../../validation/README.md)

> [!NOTE]
> Search reads the machine release. Keep personal notes outside the rendered vault.

For non-UTF-8 TeX, QEC Graph supports explicit Latin-1, Latin-2, Latin-9, Windows-1252, Mac Roman, GBK, Big5 and Shift-JIS declarations. Non-UTF-8 text must round-trip to the exact source bytes. For GBK, Big5 and Shift-JIS the registry stores the positions of double-byte characters. A workspace can also set `[encodings]` with the archive SHA-256 as the key and a supported encoding name as the value, then run `rebuild`. The original archive is preserved. Source reads identify the UTF-8 projection and give exact original byte ranges.

## On this page

- [Create and operate a workspace](#create-and-operate-a-workspace)
- [Research queries and review](#research-queries-and-review)
- [Obsidian and machine isolation](#obsidian-and-machine-isolation)

## Create and operate a workspace

Install the actual wheel in a Python 3.11+ POSIX environment. No API key is required.

```bash
python -m pip install /path/to/qec_graph-0.6.3-py3-none-any.whl
mkdir -p ~/qec
cd ~/qec
qec-graph init
# Add downloaded source packages to inputs/ before syncing.
qec-graph sync --dry-run
qec-graph sync
qec-graph status
qec-graph rebuild
qec-graph validate
```

### AI configuration

`init` writes an `[ai]` table and provider blocks for OpenAI, Anthropic,
OpenRouter, Claude Code and Codex. OpenRouter is selected by default with model
`deepseek/deepseek-v4.1-flash-1017`; `api_key` is empty for the user to fill in,
or set `OPENROUTER_API_KEY`. An available provider can help with multi-root
normalization, eligible local parser failures and semantic proposal extraction.
A key placed in `qecgraph.toml` is protected by mode `0600` but should not be committed.

```toml
[ai]
enabled = true
provider = "openrouter"
model = "deepseek/deepseek-v4.1-flash-1017"
max_parallel_packages = 2
structure_fallback = true
extract_proposals = true

[ai.providers.openrouter]
kind = "openai_compatible"
base_url = "https://openrouter.ai/api/v1"
api_key_env = "OPENROUTER_API_KEY"
api_key = ""
```

`qec-graph ai status` reports the selected provider without contacting it;
`qec-graph ai test` makes one schema-bound connectivity probe. `qec-graph init`
never calls either command automatically.

`structure_fallback` defaults to `true` and also requires a ready provider and
`allow_source_upload`. A fallback request contains only the selected entry's
numbered body. The body must have unique standalone delimiters and no external
TeX body inputs. Failed or declined plans leave the archive and inbox copy
available for retry. Status reports show the recovery state. A successful
recovery records `recovered_proposed` on the snapshot. Upgrade machine
readers before pointing them at a release that uses this status. The updated
CLI and MCP continue to read previously published snapshots.

`extract_proposals` defaults to `true`: once credentials are available, `sync`
generates theorem, assumption, data and research-thought proposals. Set it to
`false` to skip this extraction, or set `[ai].enabled = false` to disable AI.
Existing explicit provider, model and flag values are retained; new defaults
apply to generated configurations and omitted selection/flag fields. See the
[thought extraction workflow](data-and-search.md#extract-and-read-research-thoughts)
for the skill, review boundaries and upgrade behavior.
`max_parallel_packages` bounds this optional extraction.
Publication and input consumption remain serial.

For example, set `[ai].max_parallel_packages = 3` to extract up to three papers
concurrently. Skills within one paper still run in order. Once validated thought
proposals are published to the machine release, ThoughtsGraph and `human/` read
that same result. The Markdown generator does not make a second AI request;
`qec-graph human build` can regenerate notes offline from the fixed release.

Multi-file TeX papers use the same default AI extraction: the request includes
the selected entry and all body/appendix files registered through its includes.
Every file has explicit line numbers and a content hash; citations name the
actual file. Unrelated manuscripts in the same archive are excluded. Missing
files and budget failures remain explicit; a request is never silently truncated.
Thought answers use short, searchable key sentences as quotations (preferably
under 240 characters, at most 480); explanations and conditions stay in the AI
answer. The current extraction skill is v7.
Generated knowledge and human notes use English throughout: questions, answers,
topic tags, bibliography, unresolved explanations and catalog descriptions. AI
output containing Chinese is rejected before caching or publication. An enabled
`sync` retries missing or invalid proposals and reuses conforming ones.
Human notes render offline from the same new release. Original evidence is not translated.
An invalid response gets at most one correction request with the same evidence
and checks. A second rejection remains pending for a later sync.

The Claude Code provider uses bare mode with tools, MCP and session persistence
disabled. Configure its credentials through `ANTHROPIC_API_KEY`.

#### Codex CLI

Use `codex login status` to check the local CLI session. The adapter uses a
file-backed login and was tested with Codex CLI 0.180.0. Edit the existing
tables in `qecgraph.toml`, adding the provider table if missing.

```toml
[ai]
provider = "codex"
model = "gpt-6.2-sol"
enabled = true
extract_proposals = true
allow_source_upload = false

[ai.providers.codex]
kind = "cli"
command = "codex"
```

An absolute path to the executable also works. Enable `allow_source_upload`
only when you intend to send source evidence to Codex. Then run `qec-graph ai test`
for a synthetic probe. The adapter runs an ephemeral, read-only
[`codex exec` session](https://developers.openai.com/codex/noninteractive/)
in an empty work directory. It passes the model explicitly, rejects tool events
and reported model mismatches, and applies the usual schema and evidence checks.
If the CLI omits model metadata, the recorded name reflects the requested model.
The adapter never retries through a different provider.

Use the main library's paper details to request the four extraction tasks for
one paper. The CLI `sync` command can also process the inbox and other pending papers.
Already valid proposals retain their original attribution. CLI responses can
omit prices, so use the request budget to bound attempts.

#### Pending work

Failed AI extraction remains pending after the structural release commits. A
later `sync` retries the failed skills from the archive. Rebuild verifies and
reuses hash-bound normalization maps even with AI disabled. Ambiguous source
roots require an explicit entry point or a validated normalization plan.

Daily use is `qec-graph sync`, `qec-graph status` and `qec-graph validate`.
The terminal updates one progress line and ends with success or an error. `sync`
clears copies in `inputs/` only after successful archive and publication;
failed files stay for retry. Add `--json` for the detailed report. Except
`init`, commands prefer an explicit `--workspace`, then the current directory
and its parents, then `QECGRAPH_WORKSPACE`. `init` uses only the current
directory unless `--workspace` names another one.

A second `init` does not overwrite configuration and never extracts; `sync`
performs the import. `--keep-inputs` preserves successful files and `--no-human`
skips the human renderer. `rebuild` checks the complete
archive inventory and receipts, including packages that previously failed to
parse or had an unresolved entry point. When both the archive and the expanded
tree verify, a snapshot is reused only if it matches the current processor,
runtime and configuration. `rebuild --include-inputs` first syncs, then rebuilds
from the archive.

Sources are registered by default; there is no publication or quality gate.
Successful packages are consumed only after hash verification, machine
publication and registration. A partial batch exits 2; failed files stay in the
inbox or in a recoverable claim. Unknown semantics do not prevent keeping the
source, but they never satisfy exact filters as known parameters. Do not use a
repository workspace as a backup of user data.

If a package has multiple entry points, use `status --json` to inspect
`source_tree_hash` and candidates. Fill `[sources]` only when upstream identity
is actually evidenced. For example:

```toml
[entrypoints]
"实际来源树的 SHA-256" = "paper/main.tex"

[sources."实际来源树的 SHA-256"]
work_id = "arxiv:quant-ph/0610153"
upstream_version = "v1"
title = "Subsystem Codes"
```

A package name, paper title or `archive_sha256` does not replace an upstream
version. Keep and flag a conflict when the same declared version has different
source trees. The project parses source only; it does not execute TeX, package
scripts, software installation or Lean builds. TAR extended metadata (such as
PAX and GNU long names) is limited to 256 KiB per entry, 4 MiB per package and
32 consecutive extensions. An over-limit package is archived and reported as
`limit_exceeded`; the original submission is retained.

## Research queries and review

```bash
qec-graph ai proposals
qec-graph software import-seed
qec-graph software coverage
qec-graph software refresh --project-id software:stim  # 显式联网，仅公开元数据
qec-graph mcp config --workspace ~/qec
qec-graph mcp serve --workspace ~/qec
```

`mcp-config` generates a client configuration pinned to one release. See
[MCP setup](../../README.md#mcp) for Codex, Claude Code and OpenCode examples.
Source queries use registered occurrence IDs and half-open Unicode codepoint ranges;
MCP resource URIs are fixed identifiers and cannot be rewritten as file paths.
The CLI can call the same query layer with
`query-tool TOOL --workspace ~/qec --arguments request.json`. Performance queries
return the exact experiment and curve revision, open conditions and actual
coordinates; they never rank across experiments. Research records use
the single current `qecgraph.research` format. `asset-add` registers non-human
assets; only assets bound to visible records can be read by bytes.

Configure a provider in `qecgraph.toml` and run `sync` to publish AI extraction records.

## Obsidian and machine isolation

Open `~/qec/human` in Obsidian and browse the year/month folders. Each paper has
one `Surname_First_Two_thoughts.md` containing the nine ThoughtsGraph questions,
AI answers and source quotations. The first content is Obsidian YAML:

```yaml
---
tags:
  - surface-codes
  - erasure-decoding
link: "https://example.org/paper"
title: "Surface codes under erasure"
author:
  - "Ada Lovelace"
---
```

This is a format example; actual properties come from the registered source and
quoted AI metadata. Tags are the paper's main topics, authors retain source order,
and the first author's surname plus the first two title words form the filename
(e.g. `Ruiz_Entropy_threshold_thoughts.md` for Diego Ruiz). The YAML `author` list
keeps full names. The original arXiv package name determines `YYYY/MM/` first:
`arXiv-2611.12971v2.tar.gz` goes into `2026/11/`, regardless of the manuscript date
or download time. Version suffixes do not change that initial submission month.
Non-arXiv names fall back to the source date; missing or conflicting months use
`unknown`. Sync and rebuild publish receipt filenames in the machine release.
`human build` uses those names from the selected release.
Missing author/title use `UnknownAuthor`/`Untitled_Paper`; filename collisions
receive a short work-ID hash. Multiple versions of one work share one note;
answers retain their own source versions. [Full contract](../design/DESIGN.md#9-human-view)

`qec-graph human build` renders the current fixed machine release without calling
AI. `sync` performs configured AI extraction; existing completed batches are not
automatically re-extracted after a skill upgrade. Missing answers stay explicit.
There are no generated indexes, entity pages, source previews, tombstones or
`notes/` directory. Personal notes belong outside `human/`.

The renderer uses the current history in `.qecgraph/` to replace and retire its
notes. Unsupported history or an unregistered vault stops rendering before any
notes change. For an older workspace, create a fresh workspace and render from
material published by the current workflow. A write interrupted mid-publication
reports `human_stale`. Rerun `qec-graph human build` to complete it from the
pending history.

Grant the machine release directory to agents and MCP only; do not grant the
whole workspace. On Linux, use `compose.mcp-isolated.yaml` from the repository.
From a Python environment with QEC Graph installed, run
`python tools/reproduce_linux_isolation.py --out build/linux-isolation.json` to
re-check the read-only mount, network isolation and a real MCP query in a
temporary workspace. On macOS, use the measured isolation launcher:

```bash
python tools/mcp_isolated_macos.py --python /path/to/installed-venv/bin/python --machine ~/qec/machine
```

The container configuration uses `compose.mcp-isolated.yaml`; set
`QEC_MACHINE_DIR`, `QEC_MCP_UID` and `QEC_MCP_GID` and mount only the machine
directory read-only. The Linux profile was verified with an alternate local
Ubuntu base; the [validation index](../../validation/README.md) lists the current
isolation check commands. That is not a claim of a generic Docker Hub build. Do not treat MCP roots or a
plain `--workspace` argument as operating-system isolation.
