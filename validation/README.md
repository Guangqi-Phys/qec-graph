# Validation evidence

> **Status: Current (0.6.x).** This is an index of executable checks, not a
> historical run archive.

> **English** · [中文](README.zh-CN.md)

Historical run artifacts are not shipped. Earlier release evidence remains in
Git history; this tree keeps current checks and explicitly scoped acceptance
results so stale reports cannot be mistaken for a claim about the current code.

## Current checks

| Check | Command |
|---|---|
| Unit, integration and contract tests | `python -m unittest discover -s tests` |
| Compile-first preparation, zero AI | `python tools/reproduce_preparation.py --manifest test-sources/arxiv-sources/manifest.json --out build/preparation-replay --entries validation/preparation_entries.json --cases validation/preparation_cases.json` |
| Recalculate/check preparation acceptance | `python tools/report_preparation.py --manifest test-sources/arxiv-sources/manifest.json --replay build/preparation-replay --cases validation/preparation_cases.json --out build/preparation-acceptance.json --check` |
| Stable preparation material preservation | `python tools/compare_preparation.py --baseline /path/to/baseline-replay --current /path/to/current-replay --out build/preparation-comparison.json` |
| Extract from a frozen v20 material | `python tools/extract_prepared.py build/prepared/paper --out build/extracted/paper.json` |
| Replay the frozen corpus across pipeline stages | `python tools/reproduce_pipeline.py all --manifest test-sources/arxiv-sources/manifest.json --out build/pipeline-replay` |
| End-to-end extraction and query reproduction | `python tools/reproduce.py --out build/reproduce` |
| Direct reading / search / task context evidence | `python tools/reproduce_knowledge.py --out build/knowledge-synthetic.json --include-payloads` |
| Registered real-source reading (read-only) | `python tools/reproduce_knowledge.py --machine /path/to/machine --out build/knowledge-real.json --include-payloads` |
| Workspace, MCP and isolation checks | `python tools/reproduce_workspace.py` and `python tools/reproduce_mcp.py` |
| Release distributions | `python -m build` then `python tools/check_distribution.py dist/` |
| Release binaries | The `Standalone Release` GitHub workflow |
| AI configuration and provider probe | `qec-graph ai status` and `qec-graph ai test` |
| AI proposals | `qec-graph ai proposals --json` |

A check is evidence only for the exact source revision and environment in which
it ran. A passing test does not make a paper's theorem true, a distance bound
mathematically verified, or a Lean declaration semantically matched.

The historical [preparation acceptance report for cb37129](preparation_acceptance.json) is generated
from the full `compile-prepare-v20` replay, with every material bundle reopened,
counts and source-bound syntax probes recalculated, and corpus/code snapshots
checked. Use `report_preparation.py` without `--check` to create a report first;
repeat the same arguments with `--check` to detect drift without compilation or
model calls. The committed report's `replay.argv` records the support paths, entry
hints and probe configuration. The comparison pins v19 at `9bd6e73`. Replay rows
record the attempted output directory and manifest hash independently of a prior
ready publication.
The saved acceptance report binds the entire execution-source inventory at its
recorded revision. Use that revision for the historical report check and
`prepare_compiled.py --check` for individual material verification.

Prepared extraction reuses the retained v20 materials. Run the extraction command
again with `--check` to verify the source units and any saved proposal citations
offline. The [handoff review](../docs/reviews/review-2026-11-18-prepared-extraction/01-contract-gap-and-rollout.zh-CN.md)
records the real-corpus comparison and the scientific acceptance status.

For a full 48-input replay, use the same pinned support directories as the
historical preparation command:

```sh
python tools/reproduce_pipeline.py all --manifest test-sources/arxiv-sources/manifest.json \
  --out build/pipeline-replay --entries validation/preparation_entries.json \
  --cases validation/preparation_cases.json --jobs 4 \
  --support-dir build/compile-first/dependencies \
  --support-dir build/compile-first/historical-revtex
```

Replace `all` with a stage name to run it in its own process.

| Stage | Reads | Writes |
|---|---|---|
| `prepare` | Original packages, entry hints and pinned support files | `prepared/results.json` and material bundles |
| `extract` | Preparation receipt and verified material bundles | `extraction.json` and checked per-paper JSON |
| `publish` | Preparation receipt and verified material bundles | Scratch workspace and `publication.json` from `sync --prepared --no-human` |
| `validate` | Publication receipt and its pinned workspace | `validation.json` |
| `read` | Publication receipt and its fixed machine release | `reading.json` and `knowledge.json` |
| `render` | Publication receipt and its fixed machine release | Generated notes and `rendering.json` |
| `summary` | Stage reports | `summary.json` with per-paper outcomes and checked release bindings |

The summary checks the SHA-256 of the extraction embedded in each published
snapshot against the independent extraction receipt and requires prepared entry
coordinates with only prepared reading files. The expected PDF control
and partial materials retain their status. Exit 2 on `all` or `summary` indicates
an unmet acceptance check. Exit 1 indicates a stage execution or report error. The
replay makes no model calls. Reading checks are mechanical probes, with full-text
budget limits reported separately.

The full replay requires the external manifest and packages under
`test-sources/arxiv-sources/`, plus the pinned support assets listed in the
historical report. A clean checkout provides the entry and probe configuration.
The regression corpus contains 47 TeX inputs and one PDF negative case. The report
includes source fidelity, bibliography structure, final TeX diagnostics, verified
projections, normalized recompilation and pass counts. These are mechanical
preparation checks. The fixed machine-copy research evaluation remains blocked by
its registry schema.

The full-pipeline remediation review records the new preparation replay and a
source-only rebuild of the five-paper retrieval evaluation on a current release.
[Full-pipeline remediation evidence](../docs/reviews/review-2026-11-18-full-pipeline-evaluation/03-remediation-plan.zh-CN.md)

[The holdout manifest](preparation_holdout.json) freezes eight additional public
inputs from the arXiv June 2024 Quantum Physics index. Put the manifest beside a
`packages/` directory containing the downloads from its recorded URLs and verify
each hash before replay. The [follow-up review](../docs/reviews/review-2026-11-17-compile-prepare-testing/10-preparation-follow-up.zh-CN.md)
records the holdout outcomes, regression comparison, measurements and outstanding work.

`validation/retrieval_qa.json` contains eight source-bound engineering questions for the
review's five-paper release. Anchors were selected after viewing retrieved passages;
this is a navigation smoke set, not independent relevance gold. Run
`python tools/eval_retrieval.py --machine /path/to/copied-machine --cases validation/retrieval_qa.json --out build/retrieval-eval.json`.
It reports recall@5/10, reciprocal rank@10, concise response characters, latency and
failures for literal and BM25 modes on the same current implementation. It makes no
model calls and excludes AI proposals. Fifty human-reviewed scientific questions
and per-skill precision samples remain outstanding.

The complexity regression gate is `python tools/check_complexity.py`. Changes to
`validation/complexity_baseline.json` require explicit review; it records legacy
debt and does not mean the existing functions are simple.
The gate prints the current count of legacy functions over complexity 10
and any changes beyond the frozen ceilings. The earlier explicit review of 16 omitted ceilings is retained at
`59a0b9f:validation/preparation_acceptance.json`; it is not a new validation claim.
New compilation/preparation functions remain at complexity 10 or below.

## Adding evidence

Attach new logs or reports to the release/CI run that produced them, or add a
new versioned directory only while that version is current. Do not copy old
reports forward or edit a recorded result to match newer code.
