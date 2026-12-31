"""Conservative, source-bound identities for the public DataGraph view."""
from __future__ import annotations

from collections import defaultdict
import re

from ..core.graph import canonical, hash_text
from .auto_data import _candidate


# Stable names denote particular constructions. The tuples below are consistency
# checks only. Parameters are never added to a claim or used as a lookup key.
_QUBIT = r'[-\s‐‑–]+(?:qu)?bit'
_SUFFIX = r'(?:(?:quantum )?error[- ]correct(?:ion|ing) )?code'
_CODE_NAMES = {
    'Steane code': ((7, 1, 3), rf"(?:Steane(?:['’]s)? (?:(?:seven|7){_QUBIT} )?|(?:seven|7){_QUBIT} Steane ){_SUFFIX}"),
    'Shor code': ((9, 1, 3), rf"(?:Shor(?:['’]?s)? (?:original )?(?:(?:nine|9){_QUBIT} )?|(?:nine|9){_QUBIT} Shor ){_SUFFIX}"),
    'Five-qubit perfect code': ((5, 1, 3), rf'(?:perfect (?:five|5){_QUBIT}|(?:five|5){_QUBIT} perfect) code'),
    'Three-qubit bit-flip code': ((3, 1, None), rf'(?:three|3){_QUBIT} bit[- ]flip(?: repetition)? code'),
    'Three-qubit phase-flip code': ((3, 1, None), rf'(?:three|3){_QUBIT} phase[- ]flip(?: repetition)? code'),
    'Gross code': ((144, 12, 12), r'gross code'),
    'Two-gross code': ((288, 12, 18), r'two[- ]gross code'),
    'Surface-17 code': ((None, None, None), r'surface[- ]17 code'),
}
_CODE = re.compile(r'(?<![\w–‐‑-])(?:' + '|'.join(f'(?P<c{i}>' + pattern.replace(' ', r'\s+') + ')'
                   for i, (_, pattern) in enumerate(_CODE_NAMES.values())) + r')\b', re.I)
_NAMES = tuple(_CODE_NAMES)
_TUPLE = re.compile(r'\[\[\s*(\d{1,9})\s*,\s*(\d{1,9})\s*,\s*(\d{1,9})\s*\]\]')
# Keep qualifiers that distinguish channels. A template is shared, while error
# probabilities, fitted parameters and experimental conditions stay on evidence.
_CHANNELS = (
    r'depolari[sz](?:ing|ation)|dephasing|phase[- ]damping|amplitude[- ]damping|'
    r'bit[- ]flip|phase[- ]flip|erasure|Pauli|phenomenological|circuit[- ]level|code[- ]capacity|'
    r'spontaneous emission|leakage|loss|coherent over[- ]rotation'
)
_QUALIFIERS = (
    r'i\.?i\.?d\.?|independent(?: and identically distributed)?|correlated|uncorrelated|'
    r'(?:spatially|temporally)[- ]correlated|(?:non[- ]?)?Markovian|Pauli[- ]twirled|'
    r'local|non[- ]local|biased|unbiased|uniform|'
    r'circuit[- ](?:level|based)|code[- ]capacity|phenomenological|stochastic|'
    r'single[- ]qubit|two[- ]qubit|bosonic|generalized|pure|asymmetric|symmetric'
)
_NOISE = re.compile(
    rf'(?<![\w-])(?:(?:{_QUALIFIERS})\s+){{0,4}}(?:{_CHANNELS})'
    r'(?:\s+(?:gate|measurement|readout|memory|Pauli))?\s+'
    r'(?:(?:noise|errors?|channel)(?:\s+model)?|model)\b|'
    r'\b(?:SI1000|SD6)(?:\s+extended\s+with\s+leakage\s+and\s+relaxation)?\b', re.I)
_NOISE_SHORT = re.compile(rf'(?:(?:{_QUALIFIERS}) ){{0,4}}(?:{_CHANNELS})', re.I)
_DEVICE = re.compile(r'\b(?:FPGA|ASIC|Xilinx|Altera|XCVU\w+|IBM(?:Q)?|Sycamore|Willow|'
                     r'processor|chip|device|hardware|transmon|ion trap|trapped[- ]ion)\b', re.I)
_HW_METRIC = re.compile(
    r'\b(?:T[_ ]?[12]|(?:de)?coherence time|relaxation time|(?:gate|readout|measurement|reset|pulse)'
    r' (?:duration|time|fidelity|latency|error rate)|(?:operating|clock|Rabi|vibrational) frequency|'
    r'LUTs?|LUTRAM|SRLs?|flip[- ]flops?|BRAM|DSPs?|power consumption)\b', re.I)
_DEVICE_METRIC = re.compile(r'\b(?:decoding time|latency|throughput|frequency|cycle time|physical qubit count|'
                            r'qubit count|utili[sz]ation|power|gate speed)\b', re.I)
_HW_LITERAL = re.compile(
    r'(?P<metric>\b(?:T_?[12]|(?:de)?coherence time|relaxation time|(?:single[- ]qubit |two[- ]qubit )?'
    r'(?:gate|readout|measurement|reset) (?:duration|time|fidelity|latency|error rate)|'
    r'(?:operating|clock|Rabi) frequency|power consumption))'
    r'\s*\$?\s*(?:(?:is|was|of|=|:)\s*)?\$?\s*(?P<value>\d{1,9}(?:\.\d{1,9})?)'
    r'[\s~$]*(?:\\[,;!])?\s*(?P<unit>\\%|(?:[kMG]?Hz|[pnuµμm]?s|\\mu\s*s|[mk]?W)\b)', re.I)
_REJECT = re.compile(r'\b(?:threshold|scaling|bound|requirement|logical|simulat\w*|'
                     r'no|not|without|hypothetical|assum(?:ed|ption)|target|theoretical)\b', re.I)
_BREAK = re.compile(r'[!?;\0]|\.(?!\d)|\n\s*\n')


def _clean(value):
    return ' '.join(value.replace('~', ' ').split()).strip(' .')


def code_name(value):
    value = _clean(value)
    match = _CODE.fullmatch(_TUPLE.sub('', value, count=1).strip())
    if match:
        name = _NAMES[int(match.lastgroup[1:])]
        stated = _TUPLE.search(value)
        if not stated or all(expected is None or expected == int(number)
                             for expected, number in zip(_CODE_NAMES[name][0], stated.groups())):
            return name
    return None


def reported_parameters(item):
    """Copy direct parameter statements only, never a bound or a lookup-table value."""
    value = item['value']
    metric = _clean(item['metric']).casefold()
    stated = _TUPLE.search(item['code'])
    if 'code parameters' in metric:
        stated = _TUPLE.fullmatch(str(value).strip()) or stated
    if stated:
        return dict(zip(('n', 'k', 'd'), map(int, stated.groups())))
    field = {'physical qubit count': 'n', 'logical qubit count': 'k',
             'encoded logical qubit count': 'k', 'code distance': 'd',
             'minimum code distance': 'd'}.get(metric)
    if field and re.fullmatch(r'\d{1,9}', str(value)) and (field == 'k' or int(value) > 0):
        return {field: int(value)}
    return {}


def noise_name(value):
    """Resolve spelling aliases, never strip correlation or channel qualifiers."""
    value = _clean(value)
    if not (_NOISE.fullmatch(value) or _NOISE_SHORT.fullmatch(value)):
        return None
    text = value.lower().replace('depolaris', 'depolariz').replace('depolarization', 'depolarizing')
    if text.startswith(('sd6', 'si1000')):
        model, _, extension = text.partition(' ')
        return (model.upper() + ' ' + extension).rstrip()
    text = re.sub(r'\b(bit|phase|amplitude|circuit|code|single|two|pauli)[ -](flip|damping|level|capacity|qubit|twirled)\b',
                  r'\1-\2', text)
    text = re.sub(r'\b(spatially|temporally)-correlated\b', r'\1 correlated', text)
    text = re.sub(r'\bnon[ -]?markovian\b', 'non-markovian', text)
    text = re.sub(r' (?:noise|errors?|channel)(?: model)?$| model$', '', text)
    text = re.sub(r'^i\.?i\.?d\.? ', 'independent and identically distributed ', text)
    text = text.replace('pauli', 'Pauli')
    return text[0].upper() + text[1:] + ' noise'


def hardware_metric(item):
    metric = item['metric']
    context = item.get('conditions') or {}
    platform = next((context.get(k) for k in ('platform', 'device', 'hardware', 'apparatus', 'processor')
                     if isinstance(context.get(k), str) and context[k].strip()), '')
    unit = item.get('unit') or ''
    if (not re.search(r'[0-9]', str(item.get('value', ''))) or
            re.search(r'\b(?:time steps?|rounds?|gates?|cycles?)\b', unit, re.I) and not platform):
        return False
    if _REJECT.search(metric) or _REJECT.search(platform) or _REJECT.search(str(context.get('context', ''))):
        return False
    return bool(_HW_METRIC.search(metric) or
                (_DEVICE_METRIC.search(metric) and (_DEVICE.search(metric) or platform)))


def object_candidates(view, codes):
    """Additional literal mentions. Input is offset-preserving, masked active TeX."""
    for match in _CODE.finditer(view):
        if re.search(r'(?:bacon|calderbank|concatenated|generalized|modified|two)[ ~–-]+$',
                     view[max(0, match.start()-24):match.start()], re.I):
            continue
        if any(r['evidence_start'] <= match.start() and match.end() <= r['evidence_end'] for r in codes):
            continue
        nested = next((r for r in codes if r['code_kind'] == 'named_family'
                       and match.start() <= r['start'] and r['end'] <= match.end()), None)
        if nested:
            nested['evidence_start'], nested['evidence_end'] = match.span()
            continue
        yield _candidate('code', _NAMES[int(match.lastgroup[1:])], *match.span(), *match.span(),
                         code_kind='named_instance')
    for match in _NOISE.finditer(view):
        # Do not silently drop an unrecognized hyphenated qualifier.
        if re.search(r'\b\w+-\w+\s+$', view[max(0, match.start()-48):match.start()]):
            continue
        if name := noise_name(match[0]):
            yield _candidate('noise_model', name, *match.span(), *match.span())
    for match in _HW_LITERAL.finditer(view):
        start = max(0, match.start() - 180)
        for boundary in _BREAK.finditer(view, start, match.start()):
            start = boundary.end()
        stop = min(len(view), match.end() + 180)
        boundary = _BREAK.search(view, match.end(), stop)
        if boundary:
            stop = boundary.start()
        sentence = view[start:stop]
        device = _DEVICE.search(sentence)
        if _REJECT.search(sentence) or not device:
            continue
        yield _candidate('hardware', _clean(match['metric']), *match.span(), start, stop,
                         metric=match['metric'], value=match['value'], value_unit=match['unit'],
                         conditions={'platform': device[0]} if device[0].lower() not in
                         ('processor', 'chip', 'device', 'hardware') else {})


def _subject(row):
    if row['kind'] == 'noise_model':
        return noise_name(row['name'])
    if row['kind'] == 'code':
        name = code_name(row.get('family') or row['name'])
        if name and all(expected is None or row.get(field) in (None, expected)
                        for field, expected in zip(('n', 'k', 'd'), _CODE_NAMES[name][0])):
            return name
    return None


def _versions(row):
    if 'source' in row:
        return [row['source']['source_version_id']]
    return row.get('source_versions', [])


def entities(rows, version=None):
    """Bind exact record references first. Never resolve a name to multiple owners."""
    owners = defaultdict(set)
    labels = {}
    for row in rows:
        if row['origin'] == 'research_record' and 'entity_ref' not in row:
            key = (row['kind'], 'record', row['record']['id'])
            labels[key] = row['name']
            if name := _subject(row):
                owners[row['kind'], name].add(key)

    groups = defaultdict(list)
    for row in rows:
        kind = row['kind']
        if version and version not in _versions(row):
            continue
        if row['origin'] == 'research_record':
            key = (kind, 'record', row.get('entity_ref', row['record'])['id'])
        elif kind == 'hardware':
            # Never combine conflicting observations by metric or platform.
            key = (kind, 'observation', row['id'])
            labels[key] = row['name']
        else:
            name = _subject(row)
            if not name:
                continue
            candidates = owners[kind, name]
            if len(candidates) > 1:
                # No attribution by guesswork. The occurrence stays in the raw evidence.
                continue
            key = next(iter(candidates), (kind, 'named', name))
            labels.setdefault(key, name)
        groups[key].append(row)

    for key, mentions in sorted(groups.items()):
        kind, basis, identity = key
        versions = sorted({v for m in mentions for v in _versions(m)})
        origins = {m['origin'] for m in mentions}
        statuses = {m['status'] for m in mentions}
        identifier = 'entity:' + hash_text(canonical([kind, basis, identity]))
        entity = {'kind': kind, 'id': identifier, 'name': labels[key], 'mentions': mentions,
                  'identity_basis': basis, 'occurrences': len(mentions), 'source_versions': versions,
                  'origin': next(iter(origins)) if len(origins) == 1 else 'mixed',
                  'status': next(iter(statuses)) if len(statuses) == 1 else 'mixed',
                  'codes': sorted({c for m in mentions for c in m['codes']})}
        if kind == 'code':
            for field in ('n', 'k', 'd'):
                values = {m[field] for m in mentions if m.get(field) is not None}
                entity[field] = next(iter(values)) if len(values) == 1 else None
        if kind == 'hardware':
            entity.update({k: mentions[0][k] for k in ('metric', 'value', 'value_unit', 'conditions')
                           if k in mentions[0]})
        yield entity
