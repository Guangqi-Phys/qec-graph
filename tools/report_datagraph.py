"""Write a standalone HTML directory from a pinned machine release."""
from __future__ import annotations

import argparse
from base64 import b64encode
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import sys

from jsonschema import Draft202012Validator

# Support direct execution from a source checkout.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from qecgraph.core.graph import strict_json_loads  # noqa: E402
from qecgraph.core.transactions import atomic_bytes  # noqa: E402
from qecgraph.domain.data_query import ALGEBRA_KINDS, DATA_KINDS  # noqa: E402
from qecgraph.workspace_query import WorkspaceSession  # noqa: E402


MARKER = b'<!doctype html>\n<!-- qecgraph.datagraph-report/1 -->\n'
KINDS = (*sorted(ALGEBRA_KINDS), *sorted(DATA_KINDS))
MAX_CHARS = 500_000
ASSESSMENT = Draft202012Validator({
    'type': 'object', 'additionalProperties': False,
    'required': ['method_id', 'evidence_id', 'status', 'reason', 'artifact'],
    'properties': {
        'method_id': {'type': 'string'}, 'evidence_id': {'type': 'string'},
        'status': {'enum': ['insufficient_evidence', 'needs_review', 'reference_found', 'independent_reproduction']},
        'reason': {'type': 'string', 'pattern': r'\S', 'maxLength': 3000},
        'artifact': {'type': ['string', 'null'], 'maxLength': 500},
    },
})


def pages(session, tool, **filters):
    """Follow server continuations, including response-budget pagination."""
    offset, expected = 0, None
    while True:
        response = session.invoke(tool, {**filters, 'release_id': session.release, 'limit': 100, 'offset': offset})
        if not response['ok']:
            raise ValueError(f"{tool} failed: {response['error']['code']}")
        page = response['data']
        if page['knowledge_snapshot'] != session.release or (
            expected is not None and expected != page['total_matches']
        ):
            raise ValueError(f'{tool} changed scope while reading a pinned release')
        expected = page['total_matches']
        results = page['results']
        yield page
        next_offset = offset + len(results)
        continuation = page['continuation']
        if continuation is None:
            if page['truncated'] or next_offset != expected:
                raise ValueError(f'{tool} returned an incomplete result')
            return
        if not results or continuation != next_offset or next_offset >= expected:
            raise ValueError(f'{tool} returned an invalid continuation')
        offset = next_offset


def _versions(row):
    if source := row.get('source'):
        return [source['source_version_id']]
    return row.get('source_versions', [])


def _group(kind, name, rows, entity_id=None):
    versions = {version for row in rows for version in _versions(row)}
    implementations = {
        row['method_id']: row.get('implementation', {}).get('status', 'unknown')
        for row in rows if row.get('method_id')
    }
    code_relations = {
        relation: sorted({code for row in rows if row.get('relation') == relation for code in row['codes']})
        for relation in ('applies_to', 'used_with')
    }
    return {
        'kind': kind, 'name': name, 'mentions': sum(row['origin'] == 'source_rules' for row in rows),
        'records': sum(row['origin'] != 'source_rules' for row in rows),
        'versions': len(versions), 'codes': sorted({code for row in rows for code in row['codes']}),
        **code_relations, 'statuses': dict(Counter(row.get('status', 'unknown') for row in rows)),
        **({'entity_id': entity_id} if entity_id else {}),
        'implementations': dict(Counter(implementations.values())), 'evidence': rows,
    }


def collect(session):
    papers = {}
    for page in pages(session, 'qec_list_papers', detail='full'):
        papers.update({row['source_version_id']: row.get('title') for row in page['results']})
    groups = defaultdict(list)
    unindexed = outdated = 0
    for kind in KINDS:
        tool = 'qec_query_algebragraph' if kind in ALGEBRA_KINDS else 'qec_query_datagraph'
        for page in pages(session, tool, kind=kind, view='evidence'):
            unindexed = max(unindexed, page.get('unindexed_versions', 0))
            outdated = max(outdated, page.get('outdated_versions', 0))
            for row in page['results']:
                entity_id = row['id'] if kind in DATA_KINDS else None
                evidence = list(_entity_mentions(session, row)) if entity_id else [row]
                groups[kind, row['name'], entity_id].extend(evidence)
    return {
        'release': session.release, 'unindexed_versions': unindexed, 'outdated_versions': outdated, 'papers': papers,
        'groups': [_group(kind, name, groups[kind, name, entity_id], entity_id) for kind, name, entity_id in sorted(
            groups, key=lambda key: (KINDS.index(key[0]), key[1].casefold(), key[1], key[2] or '')
        )],
    }


def _entity_mentions(session, row):
    identifier, total = row['id'], row['occurrences']
    offset = 0
    while True:
        mentions = row['mentions']
        yield from mentions
        offset += len(mentions)
        continuation = row['mention_continuation']
        if continuation is None and offset == total:
            return
        if not mentions or offset >= total or continuation != offset:
            raise ValueError('DataGraph returned an incomplete mention page')
        results = [item for page in pages(
            session, 'qec_query_datagraph', identifier=identifier, view='evidence', mention_offset=offset
        ) for item in page['results']]
        if len(results) != 1 or results[0]['id'] != identifier or results[0]['occurrences'] != total:
            raise ValueError('DataGraph changed entity while reading a pinned release')
        row = results[0]


def attach_assessments(report, sidecar):
    """Display provisional notes separately from machine evidence. Never resolve artifact paths."""
    if (not isinstance(sidecar, dict) or sidecar.get('release') != report['release']
            or sidecar.get('format') != 'qecgraph.method-assessments/1' or not isinstance(sidecar.get('items'), list)):
        raise ValueError('Expected method assessments for this exact release')
    targets = {(r['method_id'], r['id']): r for g in report['groups'] for r in g['evidence']
               if r.get('implementation', {}).get('status') in ('not_found', 'needs_attribution')}
    notes = {}
    for note in sidecar['items']:
        if not ASSESSMENT.is_valid(note):
            raise ValueError('Invalid method assessment')
        key = note['method_id']
        if key in notes or (key, note['evidence_id']) not in targets:
            raise ValueError('Duplicate or unbound method assessment')
        notes[key] = note
    for note in notes.values():
        targets[note['method_id'], note['evidence_id']]['assessment'] = note
    for group in report['groups']:
        group['assessments'] = dict(Counter(r['assessment']['status'] for r in group['evidence'] if 'assessment' in r))
    report['assessment_count'] = len(notes)


def output_path(path, machine):
    if path.suffix.lower() != '.html' or path.is_symlink():
        raise ValueError('Output must be an ordinary .html file')
    requested = path.absolute()
    target = requested.resolve()
    protected_names = {'machine', 'human'}
    if (
        machine.resolve() in target.parents
        or protected_names.intersection(part.casefold() for part in requested.parts[:-1])
        or protected_names.intersection(part.casefold() for part in target.parts[:-1])
    ):
        raise ValueError('Output must be outside machine and human directories')
    if target.exists():
        if not target.is_file():
            raise ValueError('Output must be an ordinary .html file')
        with target.open('rb') as handle:
            if handle.read(len(MARKER)) != MARKER:
                raise ValueError('Output already exists and is not a DataGraph report')
    return target


def _csp_digest(text):
    return 'sha256-' + b64encode(sha256(text.encode('utf-8')).digest()).decode('ascii')


def render(report):
    data = json.dumps(report, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    # A non-executable script element still uses the HTML raw-text parser.
    data = data.translate(str.maketrans({'<': r'\u003c', '>': r'\u003e', '&': r'\u0026'}))
    policy = (
        f"default-src 'none'; script-src '{_csp_digest(SCRIPT)}'; style-src '{_csp_digest(STYLE)}'; "
        "base-uri 'none'; form-action 'none'"
    )
    document = (
        '<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
        f'<meta http-equiv="Content-Security-Policy" content="{policy}">'
        f'<title>QEC DataGraph and AlgebraGraph directory</title><style>{STYLE}</style>'
        f'{BODY}<script id="report-data" type="application/json">{data}</script>'
        f'<script>{SCRIPT}</script></html>\n'
    )
    return MARKER + document.encode('utf-8')


BODY = """
<main>
  <header>
    <h1>QEC DataGraph and AlgebraGraph directory</h1>
    <p>Source mentions and research records grouped by label. Applicability and implementation evidence are source-specific.</p>
    <details><summary>Release details</summary><dl id="release-details"></dl></details>
  </header>
  <section aria-labelledby="directory-heading">
    <h2 id="directory-heading">Directory</h2>
    <div class="controls">
      <label>Search <input id="search" type="search" placeholder="Method, code or paper title"></label>
      <label>Kind <select id="kind">
        <option value="all">All entries</option>
        <option value="methods">AlgebraGraph methods</option>
        <option value="distance">Distance methods</option>
        <option value="decoder">Decoders</option>
        <option value="code">Codes</option>
        <option value="noise_model">Noise models</option>
        <option value="hardware">Hardware</option>
        <option value="circuit_optimization">Circuit optimization</option>
      </select></label>
      <label>Implementation <select id="implementation"><option value="">Any status</option></select></label>
    </div>
    <div class="toolbar">
      <p id="results" role="status"></p>
      <button id="compare" type="button" disabled>Compare selected</button>
      <button id="clear" type="button" disabled>Clear selection</button>
    </div>
    <p id="selection" class="muted" role="status">Select 2–4 entries to compare.</p>
    <div class="scroll">
      <table aria-label="DataGraph and AlgebraGraph directory">
        <thead><tr><th scope="col">Compare</th><th scope="col">Entry</th><th scope="col">Kind</th>
        <th scope="col">Associated codes</th><th scope="col">Mentions</th><th scope="col">Paper versions</th>
        <th scope="col">Implementation</th><th scope="col">Evidence</th></tr></thead>
        <tbody id="entries"></tbody>
      </table>
    </div>
    <nav aria-label="Directory pages" class="toolbar">
      <button id="prev" type="button">Previous</button>
      <span id="page"></span>
      <button id="next" type="button">Next</button>
    </nav>
  </section>
  <section id="comparison" aria-labelledby="compare-heading" hidden>
    <h2 id="compare-heading" tabindex="-1">Comparison</h2>
    <p class="muted">Counts summarize this release. Follow the evidence for conditions and review status.</p>
    <div id="compare-content" class="scroll"></div>
  </section>
  <section id="evidence" aria-labelledby="evidence-heading" hidden>
    <h2 id="evidence-heading" tabindex="-1">Evidence</h2>
    <div id="evidence-content"></div>
  </section>
  <noscript><p>The directory needs JavaScript to filter entries, compare selections and display evidence.</p></noscript>
</main>
"""

STYLE = """
:root{color-scheme:light;--ink:#202a2d;--muted:#4b5d62;--line:#cbd5d4;--paper:#fff;--wash:#edf2ef;--accent:#075c4e}
*{box-sizing:border-box}
body{margin:0;color:var(--ink);background:var(--wash);font:1rem/1.48 system-ui,sans-serif}
main{max-width:95rem;margin:auto;padding:clamp(.8rem,3vw,3rem)}
header,section{margin:0 0 1rem;padding:clamp(1rem,2vw,2rem);background:var(--paper);border:1px solid var(--line);border-radius:.55rem}
header{border-top:4px solid var(--accent)}
h1,h2{margin:0 0 .65rem;line-height:1.15} h1{font-size:clamp(1.8rem,4vw,3.1rem)} h2{font-size:1.45rem}
p{margin:0 0 .8rem}.muted{color:var(--muted)} .controls,.toolbar{display:flex;flex-wrap:wrap;gap:.65rem;align-items:center;margin:.85rem 0}
.controls label{display:grid;gap:.2rem;font-weight:600}.controls label:first-child{flex:1;min-width:min(16rem,100%)}
input,select,button{font:inherit;color:inherit} input[type=search],select,button{padding:.45rem .65rem;border:1px solid #829492;background:var(--paper);border-radius:.3rem}
button{cursor:pointer;color:var(--accent);font-weight:600} button:disabled{opacity:.5;cursor:default} #compare:enabled{color:white;background:var(--accent);border-color:var(--accent)}
:focus-visible{outline:3px solid #267ca1;outline-offset:2px} .toolbar p{margin:0 auto 0 0}
.scroll{overflow:auto} table{width:100%;border-collapse:collapse;text-align:left;font-size:.94rem}
th,td{padding:.65rem;vertical-align:top;border-bottom:1px solid var(--line);overflow-wrap:break-word} th{background:#e7eeea}
th,td:nth-child(3),td button{white-space:nowrap}
td{max-width:30rem}.comparison td{white-space:normal;overflow-wrap:anywhere}
.controls label,select,input[type=search]{min-width:0;max-width:100%}
td:first-child,th:first-child{white-space:nowrap} tbody tr:nth-child(even){background:#f6f8f7}
td:nth-child(5),td:nth-child(6){font-variant-numeric:tabular-nums}.comparison td{min-width:11rem;max-width:29rem}
nav{justify-content:flex-end} details{padding:.35rem 0} summary{cursor:pointer;font-weight:600}
#evidence-content>details{border-top:1px solid var(--line);padding:.7rem 0}
blockquote,pre{margin:.55rem 0;padding:.7rem;background:#f1f4f2;border-left:.2rem solid #91aaa2;white-space:pre-wrap;overflow-wrap:anywhere}
dl{display:grid;grid-template-columns:max-content minmax(0,1fr);gap:.25rem .75rem;margin:.7rem 0;overflow-wrap:anywhere}
dt{font-weight:600}dd{margin:0}
"""

SCRIPT = """
(() => {
'use strict';
const data = JSON.parse(document.getElementById('report-data').textContent);
const $ = id => document.getElementById(id);
const selected = new Set();
const pageSize = 25;
let page = 0;
let activeComparison = false;
const labels = {distance:'Distance method',decoder:'Decoder',circuit_optimization:'Circuit optimization',
  code:'Code',noise_model:'Noise model',hardware:'Hardware'};
const kinds = new Set(['distance','decoder','circuit_optimization']);
const unknown = 'Unknown';
const human = value => value ? value.replaceAll('_', ' ') : unknown;
const listed = values => values?.length ? values.join('; ') : unknown;
const counters = values => Object.entries(values).map(([name,count]) => human(name) + ' (' + count + ')').join('; ') || unknown;
const groupTitles = group => [...new Set(group.evidence.flatMap(row => versions(row).map(id => data.papers[id])).filter(Boolean))];
function versions(row){
  return row.source ? [row.source.source_version_id] : (row.source_versions || []);
}
function element(tag,parent,text){
  const node = document.createElement(tag);
  if(text !== undefined) node.textContent = text;
  if(parent) parent.append(node);
  return node;
}
function button(parent,text,action){
  const node = element('button',parent,text);
  node.type = 'button';
  node.addEventListener('click',action);
  return node;
}
function pair(list,key,value){
  element('dt',list,key);
  element('dd',list,value ?? unknown);
}
function matches(group){
  const kind = $('kind').value;
  if(kind === 'methods' ? !kinds.has(group.kind) : kind !== 'all' && kind !== group.kind) return false;
  const status = $('implementation').value;
  if(status.startsWith('assessment:') && !Object.hasOwn(group.assessments || {},status.slice(11))) return false;
  if(status === 'unknown' && Object.keys(group.implementations).length && !group.implementations.unknown) return false;
  if(status && !status.startsWith('assessment:') && status !== 'unknown' && !Object.hasOwn(group.implementations,status)) return false;
  const haystack = [group.name, labels[group.kind], ...group.codes, ...groupTitles(group),
    ...group.evidence.flatMap(row => [row.literal,row.assessment?.reason])].join(' ').toLowerCase();
  return $('search').value.trim().toLowerCase().split(/\\s+/).every(term => haystack.includes(term));
}
function draw(){
  const filtered = data.groups.map((group,id) => ({group,id})).filter(({group}) => matches(group));
  const pages = Math.max(1, Math.ceil(filtered.length / pageSize));
  page = Math.min(page, pages - 1);
  $('entries').replaceChildren();
  for(const {group,id} of filtered.slice(page * pageSize, (page + 1) * pageSize)){
    const tr = element('tr',$('entries'));
    const check = element('input',element('td',tr));
    check.type = 'checkbox';
    check.checked = selected.has(id);
    check.disabled = selected.size >= 4 && !check.checked;
    check.setAttribute('aria-label','Compare ' + group.name + ' (' + labels[group.kind] + ')');
    check.addEventListener('change',() => {
      if(check.checked && selected.size < 4) selected.add(id);
      else selected.delete(id);
      draw();
      const controls = $('entries').querySelectorAll('input');
      const index = filtered.findIndex(item => item.id === id) - page * pageSize;
      controls[index]?.focus({preventScroll:true});
    });
    for(const value of [group.name,labels[group.kind],listed(group.codes),group.mentions,group.versions,counters(group.implementations)]){
      element('td',tr,value);
    }
    if(Object.keys(group.assessments || {}).length) element('div',tr.lastChild,'Proposed review · ' + counters(group.assessments)).className = 'muted';
    button(element('td',tr),'View ' + group.evidence.length,() => showEvidence(group))
      .setAttribute('aria-label','View evidence for ' + group.name);
  }
  if(!filtered.length) element('td',element('tr',$('entries')),'No matching entries').colSpan = 8;
  $('results').textContent = filtered.length + (filtered.length === 1 ? ' matching entry' : ' matching entries');
  $('page').textContent = 'Page ' + (page + 1) + ' of ' + pages;
  $('prev').disabled = page === 0;
  $('next').disabled = page + 1 >= pages;
  $('compare').disabled = selected.size < 2;
  $('clear').disabled = !selected.size;
  $('selection').textContent = selected.size + ' of 4 selected. Select at least 2 to compare.';
  if(activeComparison) showComparison(false);
}
function showComparison(focus){
  $('comparison').hidden = selected.size < 2;
  $('compare-content').replaceChildren();
  if(selected.size < 2) return;
  const groups = [...selected].map(id => data.groups[id]);
  const table = element('table',$('compare-content'));
  table.className = 'comparison';
  table.setAttribute('aria-label','Selected entry comparison');
  const header = element('tr',element('thead',table));
  element('th',header,'Field').scope = 'col';
  for(const group of groups) element('th',header,group.name).scope = 'col';
  const body = element('tbody',table);
  const fields = [
    ['Kind',g => labels[g.kind]],['Mentions',g => g.mentions],['Other records',g => g.records],
    ['Paper versions',g => g.versions],['Associated codes',g => listed(g.codes)],
    ['Applies to',g => listed(g.applies_to)],['Used with',g => listed(g.used_with)],
    ['Review status',g => counters(g.statuses)],['Implementation',g => counters(g.implementations)],
    ['Implementation sources',g => listed([...new Set(g.evidence.flatMap(row => implementationSources(row)))])],
    ['Reported observations',g => listed(g.evidence.flatMap(row => observations(row)))],
  ];
  if(data.assessment_count) fields.push(['Proposed review',g => counters(g.assessments)]);
  for(const [label,value] of fields){
    const row = element('tr',body);
    element('th',row,label).scope = 'row';
    for(const group of groups) element('td',row,value(group));
  }
  const evidence = element('tr',body);
  element('th',evidence,'Evidence').scope = 'row';
  for(const group of groups) button(element('td',evidence),'View evidence',() => showEvidence(group));
  if(focus) $('compare-heading').focus();
}
function implementationSources(row){
  const info = row.implementation;
  if(!info) return [];
  if(info.path) return [info.path];
  return (info.sources || []).map(item => item.url || sourceLocation(item.source));
}
function observations(row){
  const points = row.observations || [];
  return points.map(p => {
    const conditions = Object.entries(p.conditions || {}).filter(([,v]) => v != null)
      .map(([k,v]) => human(k) + ' = ' + (typeof v === 'string' ? v : JSON.stringify(v)));
    const value = p.reported_value ?? [p.value_relation, p.value, p.value_unit].filter(v => v != null).join(' ');
    return [p.metric || row.name, value, ...(p.codes || []), ...conditions].join(' · ');
  });
}
function sourceLocation(source){
  if(!source?.path) return unknown;
  if(source.line_start == null) return source.path + ', line unknown';
  const end = source.line_end && source.line_end !== source.line_start ? '–' + source.line_end : '';
  return source.path + ', line ' + source.line_start + end;
}
function showEvidence(group){
  $('evidence').hidden = false;
  $('evidence-heading').textContent = 'Evidence for ' + group.name;
  const container = $('evidence-content');
  container.replaceChildren();
  if(group.entity_id) element('p',container,'Entity ID: ' + group.entity_id).className = 'muted';
  for(const row of [...group.evidence].sort((a,b) => Number(!!b.assessment) - Number(!!a.assessment))){
    const details = element('details',container);
    const ids = versions(row);
    const source = row.evidence || row.source;
    const titles = ids.map(id => data.papers[id] || unknown);
    const assessment = row.assessment;
    element('summary',details,listed(titles) + ' · ' + sourceLocation(source) + ' · ' + human(row.status)
      + (assessment ? ' · ' + human(assessment.status) : ''));
    if(assessment){
      element('p',details,'Proposed review · ' + assessment.reason);
      if(assessment.artifact) element('p',details,'Local artifact · ' + assessment.artifact);
    }
    const fields = element('dl',details);
    pair(fields,'Paper title',listed(titles));
    pair(fields,'Source version',listed(ids));
    pair(fields,'Evidence location',sourceLocation(source));
    pair(fields,'Review status',human(row.status));
    pair(fields,'Origin',human(row.origin));
    pair(fields,'Associated codes',listed(row.codes));
    pair(fields,'Relationship',human(row.relation));
    pair(fields,'Implementation',human(row.implementation?.status));
    if(row.kind === 'code') pair(fields,'Reported n, k, d',[row.n,row.k,row.d].map(x => x ?? unknown).join(', '));
    if(row.kind === 'hardware'){
      pair(fields,'Metric',row.metric);
      pair(fields,'Reported value',[row.value,row.value_unit].filter(x => x != null).join(' ') || unknown);
    }
    if(row.implementation) pair(fields,'Implementation sources',listed(implementationSources(row)));
    if(row.observations?.length) pair(fields,'Reported observations',listed(observations(row)));
    element('blockquote',details,row.quote || 'Source quotation unknown');
    const provenance = element('details',details);
    element('summary',provenance,'Full provenance');
    element('pre',provenance,JSON.stringify({
      id: row.id, method_id: row.method_id, record: row.record, source: row.source,
      evidence: row.evidence, edges: row.edges, implementation: row.implementation,
      observations: row.observations, conditions: row.conditions, value_relation: row.value_relation,
      value_unit: row.value_unit, data: row.data, proposed_assessment: assessment
    },null,2));
  }
  $('evidence-heading').focus();
}
const states = new Set(['unknown']);
for(const group of data.groups) for(const status of Object.keys(group.implementations)) states.add(status);
for(const status of [...states].sort()) element('option',$('implementation'),human(status)).value = status;
pair($('release-details'),'Release',data.release);
pair($('release-details'),'Unindexed paper versions',data.unindexed_versions);
pair($('release-details'),'Outdated paper versions',data.outdated_versions);
if(data.assessment_count){
  const reviews = new Set(data.groups.flatMap(g => Object.keys(g.assessments)));
  for(const status of [...reviews].sort()) element('option',$('implementation'),'Proposed review · ' + human(status)).value = 'assessment:' + status;
  pair($('release-details'),'Proposed method reviews',data.assessment_count);
}
for(const id of ['search','kind','implementation']){
  $(id).addEventListener(id === 'search' ? 'input' : 'change',() => {page = 0; draw();});
}
$('prev').addEventListener('click',() => {page--; draw();});
$('next').addEventListener('click',() => {page++; draw();});
$('compare').addEventListener('click',() => {activeComparison = true; showComparison(true);});
$('clear').addEventListener('click',() => {selected.clear(); activeComparison = false; $('comparison').hidden = true; draw();});
draw();
})();
"""


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--machine', type=Path, required=True)
    parser.add_argument('--release', required=True)
    parser.add_argument('--assessments', type=Path, help='Optional release-bound, proposed implementation notes (JSON)')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        target = output_path(args.out, args.machine)
        session = WorkspaceSession(args.machine, release_id=args.release, profile='research',
                                   max_results=100, max_chars=MAX_CHARS)
        report = collect(session)
        if args.assessments:
            attach_assessments(report, strict_json_loads(args.assessments.read_text(encoding='utf-8')))
        raw = render(report)
        target = output_path(args.out, args.machine)
        target.parent.mkdir(parents=True, exist_ok=True)
        atomic_bytes(target, raw)
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(1, f'{parser.prog}: {exc}\n')
    print(f'{target} ({len(report["groups"])} entries)')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
