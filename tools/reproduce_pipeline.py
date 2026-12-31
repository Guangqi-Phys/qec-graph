#!/usr/bin/env python3
"""Replay the same corpus through independently runnable pipeline stages."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from functools import partial
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import mkdtemp
import tomllib
from types import SimpleNamespace

from qecgraph.core.graph import read_json
from qecgraph.core.transactions import atomic_json
from qecgraph.preparation.acceptance import replay_material_root
from qecgraph.registry import Registry

from reproduce_mcp import StdioClient


ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
CLI = ("-m", "qecgraph")


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def run(args, log=None, *, accepted=(0,)):
    command = [sys.executable, *map(str, args)]
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True,
                            timeout=1800, check=False)
    if log is not None:
        log.write_text(result.stdout + result.stderr, encoding="utf-8")
    if result.returncode not in accepted:
        detail = result.stderr.strip()[-1000:]
        raise ValueError(f"{args[0]} returned {result.returncode}: {detail}")
    return result.stdout


def prepare(ctx):
    command = [TOOLS / "reproduce_preparation.py", "--manifest", ctx.manifest,
               "--out", ctx.out / "prepared", "--jobs", ctx.jobs]
    for name in ("entries", "cases"):
        if path := getattr(ctx, name):
            command.extend((f"--{name}", path))
    for path in ctx.support_dir:
        command.extend(("--support-dir", path))
    run(command, ctx.out / "preparation.log")


def preparation_rows(ctx):
    report = read_json(ctx.out / "prepared/results.json")
    bindings = {row["paper"]: row["package_sha256"] for row in report["rows"]}
    if report["manifest_sha256"] != ctx.digest or bindings != ctx.bindings:
        raise ValueError("Preparation replay differs from the frozen cohort")
    if len(bindings) != len(report["rows"]):
        raise ValueError("Preparation replay contains duplicate papers")
    return report


def extract_one(row, ctx):
    result = {"paper": row["paper"], "package_sha256": row["package_sha256"]}
    try:
        material = replay_material_root(ctx.out / "prepared", row)
        if material is None:
            return {**result, "status": "no_material", "reason": row.get("error")}
        digest = row["material_manifest_sha256"]
        if sha256(material / "manifest.json") != digest:
            raise ValueError("Published material differs from the preparation receipt")
        target = ctx.out / "extracted" / (row["paper"].replace("/", "_") + ".json")
        command = [TOOLS / "extract_prepared.py", material, "--out", target]
        accepted = (row["exit"],)
        summary = json.loads(run(command, accepted=accepted))
        checked = json.loads(run([*command, "--check"], accepted=accepted))
        if {**summary, "checked": True} != checked:
            raise ValueError("Extraction receipt differs from the independent check")
        if sha256(material / "manifest.json") != digest:
            raise ValueError("Preparation manifest changed during extraction")
        return {**result, **checked, "material_sha256": digest, "sha256": sha256(target)}
    except (OSError, ValueError, KeyError, subprocess.TimeoutExpired) as exc:
        return {**result, "status": "failed", "reason": str(exc)}


def extract(ctx):
    receipt = ctx.out / "prepared/results.json"
    digest = sha256(receipt)
    preparation = preparation_rows(ctx)
    (ctx.out / "extracted").mkdir(exist_ok=True)
    with ThreadPoolExecutor(max_workers=ctx.jobs) as pool:
        rows = list(pool.map(partial(extract_one, ctx=ctx), preparation["rows"]))
    if sha256(receipt) != digest:
        raise ValueError("Preparation replay changed during extraction")
    counts = Counter(row["status"] for row in rows)
    save(ctx, "extraction", rows=rows, counts=counts,
         units=sum(row.get("units", 0) for row in rows),
         preparation_sha256=digest)
    return 2 if counts["failed"] else 0


def publish(ctx):
    workspace = Path(mkdtemp(prefix="workspace-", dir=ctx.out))
    scope = ("--workspace", workspace, "--json", "--progress", "off")
    run([*CLI, "init", *scope])
    config = tomllib.loads((workspace / "qecgraph.toml").read_text(encoding="utf-8"))
    if config.get("ai", {}).get("allow_source_upload") or config.get("retrieval", {}).get("enabled"):
        raise ValueError("Replay requires source upload and optional embeddings to be disabled")
    preparation = preparation_rows(ctx)
    prepared = {}
    rows = []
    for row in preparation['rows']:
        bundle = replay_material_root(ctx.out / 'prepared', row)
        checksum = row['package_sha256']
        if bundle is None:
            rows.append({'paper': row['paper'], 'archive_sha256': checksum,
                         'status': 'no_material', 'reason': row.get('error')})
            continue
        if sha256(bundle / 'manifest.json') != row['material_manifest_sha256']:
            raise ValueError('Published material differs from the preparation receipt')
        prepared[checksum] = (row, bundle)
    if not prepared:
        raise ValueError('No verified preparation bundles to publish')
    inputs = [arg for _, bundle in prepared.values() for arg in ('--prepared', bundle)]
    output = json.loads(run([*CLI, 'sync', *scope, '--no-human', *inputs],
                            ctx.out / 'workspace-sync.log', accepted=(0, 2)))
    state, release = Registry(workspace / 'machine').read(output['release_id'])
    if state['materials'].keys() != prepared.keys():
        raise ValueError('Published material inventory differs from the prepared cohort')
    for checksum, (row, _) in prepared.items():
        material = state['materials'][checksum]
        if material.get('preparation', {}).get('material_sha256') != row['material_manifest_sha256']:
            raise ValueError('Workspace published a different preparation input')
        rows.append({**material, 'paper': row['paper']})
    save(ctx, 'publication', workspace=str(workspace), release_id=release,
         input='prepared_materials', counts=Counter(row['status'] for row in rows),
         source_versions=len(state['versions']), rows=rows)


def published(ctx):
    receipt = read_json(ctx.out / "publication.json")
    if receipt["manifest_sha256"] != ctx.digest:
        raise ValueError("Published workspace differs from the frozen cohort")
    workspace = Path(receipt["workspace"])
    if workspace.resolve().parent != ctx.out or not workspace.name.startswith("workspace-"):
        raise ValueError("Publication receipt points outside this replay")
    return workspace, receipt["release_id"]


def mcp_papers(machine, release):
    transcript = []
    client = StdioClient(["--machine", str(machine), "--release", release], transcript)
    try:
        results = []
        offset = 0
        while True:
            page = client.call("qec_list_papers", {"offset": offset, "detail": "full"})
            if not page.get("ok") or page["data"]["knowledge_snapshot"] != release:
                raise ValueError("MCP paper enumeration failed on the pinned release")
            results.extend(item["source_version_id"] for item in page["data"]["results"])
            following = page["data"]["continuation"]
            if following is None:
                return results
            if following <= offset:
                raise ValueError("MCP paper enumeration returned a nonadvancing offset")
            offset = following
    finally:
        client.close()


def read(ctx):
    workspace, release = published(ctx)
    machine = workspace / "machine"
    path = ctx.out / "knowledge.json"
    json.loads(run([TOOLS / "reproduce_knowledge.py", "--machine", machine, "--release", release,
                    "--out", path], ctx.out / "knowledge.log", accepted=(0, 1)))
    knowledge = read_json(path)
    if knowledge["scope"]["registry_revision"] != release:
        raise ValueError("Knowledge probes used a different workspace release")
    state, _ = Registry(machine).read(release)
    papers = mcp_papers(machine, release)
    probed = {result["case"]["source_version_id"] for result in knowledge["cases"]}
    covers_release = sorted(papers) == sorted(state["versions"])
    unprobed = sorted(state["versions"].keys() - probed)
    save(ctx, "reading", release_id=release,
         mcp_papers=len(papers), mcp_covers_release=covers_release,
         source_versions_probed=len(probed), versions_without_probes=unprobed,
         **{name: knowledge[name] for name in ("query_count", "tool_errors", "baseline_errors",
                                               "budget_limited_baselines")})
    return 2 if unprobed or not covers_release or knowledge["baseline_errors"] else 0


def validate(ctx):
    workspace, release = published(ctx)
    result = json.loads(run([*CLI, "validate", "--workspace", workspace,
                             "--json", "--progress", "off"], accepted=(0, 2)))
    if result["release_id"] != release:
        raise ValueError("Validation used a different workspace release")
    save(ctx, "validation", **result)
    return 0 if result["valid"] else 2


def render(ctx):
    workspace, release = published(ctx)
    state, _ = Registry(workspace / "machine").read(release)
    output = json.loads(run([*CLI, "human", "build", "--workspace", workspace,
                             "--release", release, "--json", "--progress", "off"]))
    ledger = read_json(workspace / ".qecgraph/human-published.json")
    works = {item["work_id"] for item in state["versions"].values()}
    expected = [str(n) for n in range(1, 10)]
    pages = workspace / "human"
    malformed = [name for name in ledger["pages"] if
                 re.findall(r"^## (\d+)\.", (pages / name).read_text(encoding="utf-8"), re.M) != expected]
    covers_release = (ledger["release_id"] == release == output["release_id"]
                      and works == ledger["work_pages"].keys() and len(works) == output["generated_pages"])
    save(ctx, "rendering", **output, malformed_notes=malformed, covers_release=covers_release)
    return 2 if malformed or not covers_release else 0


def save(ctx, name, **report):
    atomic_json(ctx.out / (name + ".json"), {"manifest_sha256": ctx.digest, **report})


def summarize(ctx):
    preparation = preparation_rows(ctx)
    results = {name: read_json(ctx.out / (name + ".json"))
               for name in ("extraction", "publication", "validation", "reading", "rendering")}
    release = results["publication"]["release_id"]
    if any(r["manifest_sha256"] != ctx.digest for r in results.values()):
        raise ValueError("Stage reports describe different cohorts")
    if any(results[name]["release_id"] != release for name in ("validation", "reading", "rendering")):
        raise ValueError("Stage reports describe different releases")
    if results["extraction"]["preparation_sha256"] != sha256(ctx.out / "prepared/results.json"):
        raise ValueError("Extraction did not consume the reported preparation replay")
    statuses = {name: stage_statuses(ctx, report)
                for name, report in (("preparation", preparation),
                                     ("extraction", results["extraction"]),
                                     ("publication", results["publication"]))}
    papers = [{"paper": paper, **{name: by_paper[paper] for name, by_paper in statuses.items()}}
              for paper in ctx.bindings]
    handoff = check_published_extractions(ctx, results)
    checks = results['reading'], results['rendering'], results['validation']
    ready_missing = [row['paper'] for row in papers if
                     row['preparation'] == 'ready' and row['publication'] != 'processing_completed']
    passed = (not ready_missing and checks[0]['mcp_covers_release'] and not checks[0]['baseline_errors']
              and not checks[0]['versions_without_probes'] and checks[1]['covers_release']
              and not checks[1]['malformed_notes'] and checks[2]['valid'])
    save(ctx, 'summary', preparation=preparation['counts'], **results, papers=papers,
         prepared_to_workspace=handoff, ready_missing=ready_missing,
         status='passed' if passed else 'incomplete')
    print(f"{'Passed' if passed else 'Incomplete'} prepared workspace replay. See {ctx.out / 'summary.json'}")
    return 0 if passed else 2


def check_published_extractions(ctx, results):
    from qecgraph.core.fs import regular_managed_path

    workspace, release = published(ctx)
    if results['publication']['input'] != 'prepared_materials':
        raise ValueError('Workspace publication did not use prepared materials')
    extracted = {row['paper']: row for row in results['extraction']['rows']}
    registry = Registry(workspace / 'machine')
    state, _ = registry.read(release)
    checked = sections = 0
    for row in results['publication']['rows']:
        version_id = row.get('source_version_id')
        if not version_id:
            continue
        graph, snapshot, _ = registry.source_graph_from_state(state, version_id, release)
        binding = graph['prepared']
        verify_prepared_authority(graph, snapshot)
        expected = extracted[row['paper']]
        path = regular_managed_path(snapshot, 'assets/' + binding['extraction_path'])
        if binding['material_sha256'] != expected['material_sha256'] or sha256(path) != expected['sha256']:
            raise ValueError('Published extraction differs from independently checked evidence')
        sections += verify_prepared_outline(graph, read_json(path))
        checked += 1
    return {'status': 'verified', 'matching_extractions': checked, 'source_authority': 'prepared_entry',
            'matching_sections': sections}


def verify_prepared_authority(graph, snapshot):
    binding = graph['prepared']
    entry = graph['entry']
    files = {node['data']['path']: node['data']['sha256'] for node in graph['nodes']
             if node['kind'] == 'source_file'}
    if (binding['authority'] != 'prepared_entry' or entry != 'entry.tex'
            or files != binding['published_sources'] or not files.keys() <= {entry, 'bibliography.tex'}
            or sha256(snapshot / 'sources' / entry) != binding['entry_sha256']):
        raise ValueError('Published reading scope differs from the prepared article')


def verify_prepared_outline(graph, extraction):
    outline = {unit['id']: unit for unit in extraction['source']['units'] if unit['kind'] == 'section'}
    sections = {(node['source']['char_start'], node['source']['char_end']): node
                for node in graph['nodes'] if node['kind'] == 'section'}
    if len(sections) != len(outline):
        raise ValueError('Published outline has a different number of sections')
    nodes = {key: sections[tuple(unit['entry_range'])] for key, unit in outline.items()}
    entry_id = next(node['id'] for node in graph['nodes'] if node['kind'] == 'source_file'
                    and node['data']['path'] == graph['entry'])
    parents = {edge['target']: edge['source'] for edge in graph['edges'] if edge['relation'] == 'contains'}
    for key, unit in outline.items():
        node = nodes[key]
        parent = nodes.get(unit['data']['parent'])
        title = (unit['data']['title_tex'] or '').removeprefix('{').removesuffix('}')
        if (node['source']['path'] != graph['entry'] or node['latex'] != unit['latex']
                or node['title'] != (title or next(iter(node['labels']), 'section'))
                or node['data']['level'] != unit['data']['level']
                or parents.get(node['id']) != (parent['id'] if parent else entry_id)):
            raise ValueError('Published section differs from the prepared outline')
    return len(outline)


def stage_statuses(ctx, report):
    rows = report["rows"]
    bindings = {row["paper"]: row.get("package_sha256", row.get("archive_sha256")) for row in rows}
    if len(rows) != len(ctx.bindings) or bindings != ctx.bindings:
        raise ValueError("Stage report has missing or mismatched paper bindings")
    return {row["paper"]: row["status"] for row in rows}


STAGES = {"prepare": prepare, "extract": extract, "publish": publish, "validate": validate,
          "read": read, "render": render, "summary": summarize}
PREREQUISITES = {"extract": ("prepare",), "validate": ("publish",), "read": ("publish",),
                 "render": ("publish",), "summary": tuple(STAGES)[:-1], "publish": ("prepare",)}
STAGE_ERRORS = (OSError, ValueError, KeyError, RuntimeError, subprocess.TimeoutExpired)


def run_all(ctx):
    results = {}
    for name, stage in STAGES.items():
        if any(results[dependency] == 1 for dependency in PREREQUISITES.get(name, ())):
            results[name] = 1
            print(f"Skipped {name} after an upstream stage error", file=sys.stderr)
            continue
        try:
            print(f"Running {name}", flush=True)
            results[name] = stage(ctx) or 0
        except STAGE_ERRORS as exc:
            results[name] = 1
            print(f"{name}: {exc}", file=sys.stderr)
    return 1 if 1 in results.values() else results["summary"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["all", *STAGES])
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--entries", type=Path)
    parser.add_argument("--cases", type=Path)
    parser.add_argument("--support-dir", type=Path, action="append", default=[])
    parser.add_argument("--jobs", type=int, choices=range(1, 5), default=2)
    args = parser.parse_args()
    args.entries = args.entries.resolve() if args.entries else None
    args.cases = args.cases.resolve() if args.cases else None
    args.support_dir = [path.resolve() for path in args.support_dir]
    manifest, out = args.manifest.resolve(), args.out.resolve()
    try:
        raw = manifest.read_bytes()
        samples = json.loads(raw)["samples"]
        bindings = {s["arxiv_id"]: s["sha256"] for s in samples}
        if not samples or len(bindings) != len(samples) or len(set(bindings.values())) != len(samples):
            raise ValueError("Corpus requires unique nonempty paper IDs and package hashes")
        out.mkdir(parents=True, exist_ok=True)
        ctx = SimpleNamespace(**{**vars(args), "manifest": manifest, "out": out},
                              digest=hashlib.sha256(raw).hexdigest(), samples=samples, bindings=bindings)
        if args.stage != "all":
            return STAGES[args.stage](ctx) or 0
        return run_all(ctx)
    except STAGE_ERRORS as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
