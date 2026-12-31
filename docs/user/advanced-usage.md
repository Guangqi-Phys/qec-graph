# Advanced usage

> **Status: Current (0.6.x).** Install, workspace, query and release instructions.

> **English** · [中文](advanced-usage.zh-CN.md)

For the install command, daily workflow, and MCP setup, start with the [README](../../README.md).

## On this page

- [Installation options](#installation-options)
- [Try the bundled paper](#try-the-bundled-paper)
- [Use the local browser console](#use-the-local-browser-console)
- [Maintain a workspace](#maintain-a-workspace)
- [Exit codes and script output](#exit-codes-and-script-output)
- [Manage the Obsidian vault and research records](#manage-the-obsidian-vault-and-research-records)
- [Query a workspace from the CLI](#query-a-workspace-from-the-cli)
- [Reproduce the checks](#reproduce-the-checks)
- [Progress presentation](#progress-presentation)

> [!TIP]
> Run commands from the workspace root unless a section says otherwise.
> `--workspace PATH` overrides the current directory; `--json` is the
> machine-readable mode for scripts.

## Installation options

The installer selects an executable for your operating system and CPU from
GitHub's latest stable release, or the newest published prerelease when no
stable release exists. It verifies the executable's SHA-256 and version before replacing
`~/.local/bin/qec-graph`. Open a new terminal if it added that directory to
your `PATH`. Linux builds are tested on Ubuntu 22.04 (glibc 2.35) by the release workflow.
[Release assets](https://github.com/Guangqi-Phys/qec-graph/releases/latest)

To install from a checkout, use Python 3.11 or newer, SQLite with FTS5, and a
local POSIX filesystem.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
```

For a local wheel, pass its path to `python -m pip install` instead. Local
ingestion and queries run without an API key.

To build a single-file executable, run this on the target operating system
and CPU. On Linux, install `binutils` and build on the oldest glibc-based
distribution you intend to support.

```sh
python3.13 -m venv build/standalone-venv
build/standalone-venv/bin/python -m pip install . 'PyInstaller==6.22.3'
PYINSTALLER_CONFIG_DIR="$PWD/build/standalone-cache" \
  build/standalone-venv/bin/python -m PyInstaller --noconfirm \
  --distpath dist/standalone --workpath build/standalone tools/qec-graph.spec
```

Run `dist/standalone/qec-graph` directly or install it in a user directory on
`PATH`.

> [!NOTE]
> The experimental Lean commands and fixtures have been removed. See
> [the design note](../design/DESIGN.md#10-lean-integration-removed).

## Try the bundled paper

Run this from a checkout with `qec-graph` on `PATH`. The example creates a new
workspace under `build/` for each run.

```sh
mkdir -p build
workspace="$(mktemp -d "$PWD/build/qec-workspace.XXXXXX")"
mkdir -p "$workspace/inputs"
COPYFILE_DISABLE=1 tar -czf "$workspace/inputs/qec-demo.tar.gz" -C examples/paper .

qec-graph init --workspace "$workspace"
qec-graph sync --workspace "$workspace"
qec-graph status --workspace "$workspace"
qec-graph validate --workspace "$workspace"
qec-graph query search HGP --workspace "$workspace" --limit 2
```

Example outcome lines for the bundled paper (elapsed times vary):

```text
✓ sync: OK  00:02 | 1/1 packages indexed
✓ status: OK  00:00 | 1/1 packages indexed
✓ validate: OK  00:01
```

The first two search results were the equations `eq:hgp-checks` and
`eq:hgp-commutation`. Their `source` spans locate them in the LaTeX. The
response also identifies the fixed release and reports that more matches
are available. [How to read and reproduce a query](data-and-search.md#read-and-reproduce-a-query-result)

Set `[ai].max_parallel_packages` to a small value (for example `2`) to let `sync` prepare multiple packages concurrently. Only AI calls overlap; registry publication and input consumption remain serial.

## Use the local browser console

With the Python package installed, run the console and open
[http://127.0.0.1:8765/](http://127.0.0.1:8765/). Use `--port` to choose a
different loopback port.

```sh
python -m qecgraph.console --workspace "$HOME/Workspace/QEC-database"
```

The workspace supplies the writable main library. From the checkout, the
console picks up `test-sources/arxiv-sources/manifest.json` if it exists.
`--manifest PATH` selects another catalog. The test catalog is listed
separately, and selecting packages for import copies their original bytes
into the main library through the regular archive and publication workflow.
The library and test catalog are available without contacting arXiv.

Open the paper library or any of the five graphs from the overview or the
sidebar shortcuts. Press `⌘K` or `Ctrl+K` to search across the selected
library. The top bar refreshes local data. Use **增量更新** to review an
arXiv update before starting it. The browser remembers the theme, grid or
list layout, and desktop sidebar preference. On phones, use the top left
button to open navigation.

Use the following command to browse a separate read-only machine release.
Replace `RELEASE_ID` with the release hash. Omit `--reference-release` to
use that machine directory's current release.

```sh
python -m qecgraph.console --workspace "$HOME/Workspace/QEC-database" \
  --reference path/to/machine --reference-release RELEASE_ID
```

Select the main library or the reference in graph search. Search titles and
registered source text, filter graph entries by kind, and open the cited
source range. In LemmaGraph, search an explicit source heading such as
`Conjecture 2` and open the original declaration and line numbers.
AlgebraGraph accepts method aliases such as `MWPM` and supports
filters for distance, decoding and circuit optimization methods. The comparison view groups matches
by name and kind, with evidence and paper version counts, stated applicability,
observed use and implementation provenance. Open a name for example evidence.
These counts do not rank performance. The console reads
published records, source snapshots and evidence for the selected release.

Start collection manually from the overview or the arXiv page. Collection
writes to the main library even when viewing the read-only reference.
The default QEC scope searches
titles and abstracts across categories. The `quant-ph` scope covers Quantum
Physics submissions including cross-lists, and the all-category scope covers
the selected time window across arXiv. Choose an update, a UTC calendar year
from 1991 through the current year, or an inclusive UTC date range. Windows
are capped at the current UTC minute. A first update
looks back seven days. Later updates overlap the last completed checkpoint
for that scope by three days to pick up late metadata.

Each run can process 1–100 papers. The default for arXiv tasks is 10. When
the limit is reached with work pending, the task pauses. Resume from task
history to continue its saved window and skip versions already imported.
If arXiv returns incomplete or unstable pages, or a source package is
unavailable or cannot be parsed, task history exposes the failure or partial
result. Only a completed incremental update advances its scope checkpoint.
Cancelling a task preserves archived originals and published releases.
The archive and local parser handle imports without calling AI.

The console retains arXiv titles, authors and submission times for matching
versioned packages. An unambiguous submission can supply a missing title or
author list. The original arXiv author list is searchable alongside the names
read from TeX. The first submission time is separate from the publication date.
After a source download returns HTTP 404 the console checks the exact version
for a withdrawal notice in arXiv metadata. Unconfirmed failures remain
download errors. Earlier versions are never silently substituted.
The task explains when only a PDF, PostScript or a package without a readable
TeX entry could be archived.

After a yearly import, run `python tools/audit_console_import.py --workspace ~/Workspace/QEC-database --first 1991 --last 2000`
to check pagination, registration, archive hashes and graphs. For rows with
saved Atom metadata, it also checks the submission dates, title and author
list against the ledger, registered package and visible arXiv fields.
The yearly `submission_records` count excludes legacy rows without Atom data. Use `--release`
to pin the machine revision. Exit code 2 indicates findings, including archived
but unparsed papers. Coverage depends on the search terms selected.

For [Codex GPT-6.2 Sol](workspace.md#codex-cli), open a processed paper in the main
library and choose **运行 AI 提取**. Confirming sends evidence from that one paper.
The job tracks theorems, assumptions, data and research thoughts. Check task
history for incomplete steps. Reopen the paper to retry missing steps after
an interruption or release change. The reference snapshot stays read-only.

By default the console writes to `~/Workspace/QEC-database`. The overview
shows the resolved path. Original packages live in `archive/blobs/sha256/`,
with filenames and timestamps in `archive/receipts/`. The release pointer
is `machine/CURRENT.json`. Task history is in `.qecgraph/console/tasks.sqlite3`.
A comparison release under `.qecgraph/reference/` is read-only. A previous
checkout-local database is never silently overwritten or merged at startup.

Open a reason in task history to filter affected papers, inspect source locations
and view diagnostics. Retry uses existing archives within the batch cap and
downloads missing originals again. A preview may show original TeX or approximate
dvips PostScript text, without publishing a graph or executing document code.

The console spaces arXiv requests by at least three seconds and uses one
connection at a time within the process. Use the selected date ranges and
batch controls within arXiv's access limits.
[arXiv API User's Manual](https://info.arxiv.org/help/api/user-manual.html) ·
[arXiv API Terms of Use](https://info.arxiv.org/help/api/tou.html)

## Maintain a workspace

Except for `init`, commands find the workspace from the current directory or
its parents. Pass `--workspace /path/to/workspace` to select one explicitly.
`init` uses only the current directory unless `--workspace` is explicit. For the
daily commands `sync`, `status`, and `validate`, `QECGRAPH_WORKSPACE` can serve
as a fallback when the current directory is outside an initialized workspace.

Workspace maintenance commands keep one final outcome line. All business
commands share a live activity panel on stderr when it is a terminal, including
when stdout is redirected. Help and version commands return immediately. Pass
`--json` for the full report in scripts, including when using `--workspace`
or redirecting output. A partial status exits with code 2 in either mode.
Invalid command syntax exits with code 64. Run `qec-graph help <command>`
for command options or `qec-graph --version` for the installed version.

The panel uses a restrained amber accent, a named current phase, and total/phase
elapsed time. A compact matrix fits four microscopic dot rows inside one text
row, up to 12 characters wide. Measured work fills the dots; a subtle amber
shimmer changes brightness without advancing the count. Known totals show an exact completed/total count
and a one-decimal percentage. Each matrix measures its named
phase (packages, bytes, files, notes, or vectors); it is not an estimate of the
whole command's running time. A new phase starts its own count. Unknown work,
including AI/network waits and the isolated human renderer, has no percentage
or invented ETA. Only major-stage results remain in terminal scrollback: package
archiving, source extraction, AI source checks when needed, AI content extraction,
publication and note rendering. Each result keeps its outcome, real counts and
elapsed time. Small steps and their matrices disappear when done; failures and
interruption remain summarized at the major-stage level.

A separate breathing light sits directly beside **AI**. Its small bullet stays
fixed and vertically aligned with the text; only brightness changes. It indicates an active
local request/wait, not knowledge of the provider's internal reasoning or token
progress. Each paper shows its completed task count and current task from
Theorems, Assumptions, Data and Research thoughts. Finished and queued task rows
are hidden. The batch counts successful or reused tasks across all scheduled
papers, including those still queued: two completed tasks in one paper and one
in another show **3/8, 37.5%** immediately. Failed tasks do not increment the count;
finishing a paper does not reset the batch. These counts measure extraction, with
publication reported separately. Tasks run sequentially within each paper;
different papers may run concurrently. Provider/model, attempt, timeout, retry
backoff, reported token counts, validation and cache reuse appear while active.
Use `--verbose` to keep detailed diagnostics. Completed extraction still produces
proposed content, not scientific verification.

| Display option | Behavior |
| --- | --- |
| `--progress auto` | Live panel on terminal stderr; silent redirected stderr (default) |
| `--progress plain` | Append-only major stages and counts, with no animation or ANSI codes |
| `--progress off` | Hide activity, retaining reports and errors |
| `--verbose` | Diagnostic activity log without animation |
| `--quiet` | Hide progress and successful human reports; explicit JSON and errors remain |
| `--color never` / `NO_COLOR=1` | Keep the terminal layout without color |

```sh
qec-graph sync --json --progress plain
qec-graph validate --progress off
qec-graph help progress
```

Narrow terminals shorten labels before dropping the count. Non-Unicode
terminals use ASCII; `TERM=dumb` disables automatic animation. MCP uses plain
service activity rather than an animated panel; its stdout remains JSON-RPC.
The design draws on [Rich progress](https://rich.readthedocs.io/en/latest/progress.html)
and the [Command Line Interface Guidelines](https://clig.dev/#robustness).
The renderer adds no runtime dependency and preserves existing JSON reports.

| Task | Command from the workspace root |
| --- | --- |
| Create the workspace and AI configuration without extracting | `qec-graph init` |
| Inspect the selected AI provider without network access | `qec-graph ai status` |
| Test the configured AI endpoint with one probe | `qec-graph ai test` |
| List AI proposals waiting for review | `qec-graph ai proposals --json` |
| Preview pending inputs | `qec-graph sync --dry-run` |
| Import and keep the inbox copies | `qec-graph sync --keep-inputs` |
| Inspect package and failure details | `qec-graph status --json` |
| List pending and quarantined files | `qec-graph inputs list` |
| Set aside a failed package | `qec-graph inputs quarantine broken.zip` |
| Return a package to the inbox | `qec-graph inputs restore broken.zip` |
| Recheck the entire archive and regenerate the derived workspace | `qec-graph rebuild` |
| Import the inbox first, then rebuild from the archive | `qec-graph rebuild --include-inputs` |
| Import or rebuild without generating Obsidian pages | `qec-graph sync --no-human` or `qec-graph rebuild --no-human` |

Successful imports clear the inbox copy after archiving, validation, and
publication. Failed packages remain available for retry, and a partial batch
returns exit code `2`. Use `status --json` to find an ambiguous source tree
and its entry-point candidates. The workspace guide shows how to pin the
entry point and record an explicit upstream version. [Workspace configuration](workspace.md#create-and-operate-a-workspace)

Quarantine preserves the file, archive blob, and any receipt. Status identifies
the archived content by its hash and lists quarantined inputs separately.
`sync` reads the inbox, while an explicit `rebuild` still checks the entire archive.

Use `qec-graph doctor --json` to diagnose configuration, CURRENT, and inbox
problems without making changes. It reports workspace metadata and counts.
Use `validate` to verify archive and snapshot hashes.
`qec-graph snapshot list` shows the current workspace release and locally stored
registry states, including candidates that may never have been published.

## Exit codes and script output

Pass `--json` before or after a command to request a detailed workspace
report and versioned CLI errors. Successful JSON reports keep their command
specific fields. Partial workspace operations still return their full report,
including counts and individual failures, and exit with code 2.
`status --json` includes inventory counts and the Obsidian view status for the
selected release. The view is `unknown` if no matching observation is available.
View freshness is reported separately from the package status and exit code.
Use `qec-graph version --json` to read the installed version as JSON.

| Exit code | Meaning |
| --- | --- |
| `0` | Completed successfully |
| `1` | Input, storage, validation, or internal error |
| `2` | A partial operation or a validation report with failures |
| `4` | A required file or an exact query target could not be found |
| `5` | A writer holds the lock or an inbox move would overwrite a file |
| `64` | Invalid command syntax |
| `130` | Interrupted |

For example, `qec-graph --json check-css --hx missing.json --hz hz.json`
reports `envelope_version: 1` and `ok: false`. Its `error` contains `code`,
`message`, `hint`, `details`, `command`, and `scope`. Optional fields can
be `null`. These errors go to stdout so scripts can parse the same stream
on success and failure. `mcp serve` reserves stdout for MCP frames; startup
errors go to stderr. Without `--json`, `query-tool` retains the response from
the read tool. With `--json`, query errors also include the command, hint, and
envelope version; the fixed release or snapshot scope remains attached.
Use `--verbose` to log workspace phases on stderr or `--debug` to see a
traceback for an unexpected CLI failure.
For a damaged workspace configuration or CURRENT pointer, the error gives
its path. Run `qec-graph doctor` for a read-only inspection.

Pass `--verbose` to `mcp serve` or set `QECGRAPH_LOG_LEVEL=DEBUG` in the MCP
server environment to log request frame sizes on stderr. Internal error
diagnostics include a numeric request ID or a short hash of a string ID.
Request text, tool arguments, and source passages stay out of those diagnostics.

`workspace sync` and `query search` share handlers with the shortcuts `sync`
and `search`. Run `qec-graph help mcp serve` to see options and an example
for the MCP server. `qec-graph help errors` and `qec-graph help json`
describe script output.

`--quiet` hides progress and successful reports while keeping failures and
explicit `--json` reports. Use `--color never` to disable color in the summary
or `--color always` to force it. In the default `auto` mode, a nonempty
`NO_COLOR` disables color, and `FORCE_COLOR=1` enables it even in redirected
output. Animation requires an interactive terminal.

## Manage the Obsidian vault and research records

Open the workspace's `human/` directory in Obsidian and browse
`YYYY/MM/Surname_First_Two_thoughts.md`. Each paper has one note containing
nine ThoughtsGraph questions, AI answers and quotations. YAML starts with `tags`,
`link`, `title`, `author`; tags describe the main topics. Filenames use only the
first author's surname; the original arXiv package's `YYMM` sets the folder
(e.g. `2611.12971v2.tar.gz` → `2026/11/`). Run `qec-graph human build`
to regenerate notes from the current machine release without calling AI.

Keep personal notes outside the generated vault. Publication and recovery state
live in `.qecgraph/`. The renderer uses the current history to replace and retire
generated notes. [Layout and file ownership](workspace.md#obsidian-and-machine-isolation)

Use `qec-graph software import-seed` to load the bundled software catalog and `qec-graph software coverage` to inspect it. [Research queries](workspace.md#research-queries-and-review)

## Query a workspace from the CLI

```sh
qec-graph search 'hypergraph product' --workspace "$workspace" --limit 10
qec-graph show "$identifier" --workspace "$workspace"
qec-graph context "$identifier" --workspace "$workspace" --depth 2
```

Use an exact result ID for `show` and `context`. `deps` and `impact` traverse
registered graph dependencies. Pass `--release` to pin the query to a particular
workspace release. These commands return the same JSON envelope and evidence
scope as the research tools in the workspace MCP profile.

### Inspect method implementations

Find paper-specific method IDs and compare exact labels with `query algebragraph`.
The same read views are available through `qec_query_algebragraph` in MCP.
[AlgebraGraph views and filters](data-and-search.md#explore-algebragraph)

```sh
qec-graph query algebragraph --workspace . --kind decoder --query MWPM --code 'Surface codes'
qec-graph query algebragraph --workspace . --kind decoder --view compare \
  --name 'Minimum-weight perfect matching' --name 'Union-find'
qec-graph query algebragraph --workspace . --view implementation --identifier "$method_id"
```

Set `method_id` to the exact method ID from the listing. `author_reference`
reports a link cited by the paper. `author_listing` returns the registered code
text. `needs_attribution` means that the evidence has yet to be matched to a
method. `not_found` means the search of registered sources found no implementation
evidence. Queries leave external links unopened and code unexecuted.
`independent_reproduction` identifies bundled code linked to exact paper versions
and source spans. [Runnable reproductions](../../qecgraph/reproductions/README.md)

Use `ai implement` in a writable workspace to check available evidence first
and draft code and tests when the paper provides enough detail.

```sh
qec-graph ai implement --workspace . --all --dry-run
qec-graph ai implement --workspace . --method-id "$method_id"
```

`--dry-run` reports the decisions without writes or model requests. `--all`
processes pending methods within the configured AI budget. Model requests require
an enabled and configured provider and explicit `[ai].allow_source_upload = true`.
The workflow keeps available author evidence, leaves uncertain attribution for
review, and can report `insufficient_evidence`. An `agent_proposed` result
contains unexecuted code and tests and carries no `verified` status.

## Reproduce the checks

For maintainers, a version tag builds standalone executables and checks the
Python wheel and source distribution before publishing GitHub Release assets.
The workflow runs the installer regression on each target and retains the
installed executable and wheel check reports as workflow artifacts.
The separate PyPI workflow accepts an already published tag and checks its
distribution hashes before upload. To enable it, configure the repository's
`pypi` environment with reviewers and register the same environment and
`pypi-publish.yml` with PyPI Trusted Publishing.
[PyPI Trusted Publishing](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/)

From the repository root, with the Python environment installed, run
`python tools/reproduce.py --out build/reproduce` to run the regression suite
and bundled end-to-end examples. The release report covers installed-package,
migration, real-source, MCP, and macOS isolation checks.
[Release verification](../../validation/README.md)

## Progress presentation

Activity events live in `core/progress.py`, independent of terminal output. A
context-local subscriber in `cli/progress.py` renders an amber activity panel on
stderr; each AI worker receives its own copied context and nested task identity.
Known phase totals use compact Braille micro-dot cells (four dot rows in one
text row, at most 12 characters wide), completed units and one decimal
of percentage, capped below 100% until every unit finishes. Unknown totals use animation and elapsed
time, never a synthetic percentage or ETA. Separate stages have separate counters;
publication, network waits and the isolated human renderer stay indeterminate.
Only explicitly retained major-stage outcomes are appended above the live region,
with counts and elapsed time. Helpers update transient detail without renaming or
resetting a major stage. Finished/queued subtasks and final matrices are hidden;
failures and interruption remain in the stage summary. Typed step events identify
the currently running AI task. The AI batch denominator covers four tasks per
scheduled paper, including queued packages; successful or reused tasks advance it
once, failures never do. Locked updates keep concurrent counts monotonic, and
completed package contributions survive removal from the live panel.
Each provider request has a separate breathing light next to `AI`, independent
of the dot matrix; a fixed middle bullet keeps its vertical position while
luminance breathes. The light signals local liveness, not model-internal progress.
Provider/model, timeout, attempts, backoff, reported token counts and response
validation remain inspectable. Overflow activity cycles within the viewport;
history retains only major results. Detailed diagnostics are opt-in via `--verbose`.
The CLI starts activity before dispatch for every business command. Reports
clear only the live region before output; completion, errors and interruption
retain final records and stop the refresh worker. Help/version are immediate, and MCP uses plain service
activity. Non-TTY stderr is quiet by default; `--progress plain` provides an
append-only major-stage log. `--progress off` and `--quiet` suppress activity,
including with `--json`. Terminal width, Unicode support and color settings
change presentation only; stdout payloads and exit codes retain their contracts.

Visual reference: [CodeGraph v1.6.2, `shimmer-worker.ts`](https://github.com/colbymchenry/codegraph/blob/6560052a6f856855d3f71eee838fd66ccfa4285d/src/ui/shimmer-worker.ts),
commit `6560052a6f856855d3f71eee838fd66ccfa4285d`,
[MIT, copyright 2026 Colby Mchenry](https://github.com/colbymchenry/codegraph/blob/6560052a6f856855d3f71eee838fd66ccfa4285d/LICENSE).
The installed v1.6.2 glyph and shimmer modules informed the compact density,
amber range (`#a06409`–`#fbbf24`), muted rails and green completion marks. QEC
Graph implements its own Braille fill, brightness animation and persistent
history in Python; the referenced implementation is not vendored.
