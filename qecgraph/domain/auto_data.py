"""Source-located DataGraph candidates from literal TeX prose."""
from __future__ import annotations

from bisect import bisect_left, bisect_right
import re

from ..source.prose import active_text
from ..source.extraction import NONADDITIVE, notation_matches


RULE_VERSION = 'auto-data-v1'

_SPACE = r'(?:\s|~|\\[,;!])*'
_GAP = r'(?:\s|~|\\[,;!])+'
_OPEN = r'(?:\$|\\\(|\\\[)'
_CLOSE = r'(?:\$|\\\)|\\\])'
_CLOSING = {'$': '$', r'\(': r'\)', r'\[': r'\]'}
_ARTICLE = rf'(?:(?:the|an?|our|this){_GAP})?'
_CODE_WORD = (
    r'(?:(?:qubit|qudit|quantum|CSS|non[- ]CSS|stabili[sz]er|subsystem|'
    r'non[- ]?additive|error[- ]correcting|error correction)\s+)*codes?\b'
)

_FAMILY_NAMES = {
    r'XZZX(?:[ -]+surface)?': None,
    r'(?:(?:unrotated|rotated|planar)[ -]+)?surface': None,
    r'toric': 'Toric',
    r'colou?r': 'Color',
    r'heavy[- ]hex': 'Heavy-hex',
    r'bivariate[ -]+bicycle': 'Bivariate bicycle',
    r'generalized[ -]+bicycle': 'Generalized bicycle',
    r'hypergraph[ -]+product': 'Hypergraph product',
    r'homological[ -]+product': 'Homological product',
    r'lifted[ -]+product': 'Lifted product',
    r'balanced[ -]+product': 'Balanced product',
    r'quantum[ -]+Tanner': 'Quantum Tanner',
    r'Bacon[-– ]Shor': 'Bacon–Shor',
    r'Steane': 'Steane',
    r'Shor': 'Shor',
    r'quantum[ -]+repetition': 'Quantum repetition',
}
_FAMILY = re.compile(
    r'(?<![\w-])(?:' + '|'.join(
        f'(?P<f{index}>{pattern})' for index, pattern in enumerate(_FAMILY_NAMES)
    ) + rf'){_GAP}codes?\b', re.I,
)
_CANONICAL_FAMILIES = tuple(_FAMILY_NAMES.values())
_BARE_CODE = re.compile(rf'{_SPACE}(?:{_CLOSE}{_SPACE})?(?:\((?:qubits?|qudits?)\){_SPACE})?{_CODE_WORD}', re.I)
_CODE_PREFIX = re.compile(r'\b(?:CSS|quantum|stabili[sz]er|subsystem|non[- ]?additive)\s*(?:\$|\\\()?\s*$', re.I)

_CLAUSE = re.compile(
    r'[.!?](?=[ \t\r\n]*(?:[A-Z]|\\|\Z))|(?<!\\);|\r?\n[ \t]*\r?\n|'
    r'\\(?:begin|end|(?:sub){0,2}section|paragraph|caption|item)\b|\\\\|\x00+'
)

_METRIC = re.compile(
    rf'\b(?:(?P<logical>logical{_GAP}(?:error|failure){_GAP}(?:rates?|probabilit(?:y|ies)))'
    rf'|(?P<pseudo>pseudo[- ]?thresholds?)'
    rf'|(?P<threshold>(?:(?:fault[- ]tolerant|noise|error(?:[- ]correction)?)[- ])?thresholds?))\b', re.I,
)
_LOWER = (r'\\(?:geq?|gtrsim)(?![A-Za-z])|>=?|≥|in excess of|no less than|at least|'
          r'exceed(?:s|ing)?|above')
_UPPER = r'\\(?:leq?|lesssim)(?![A-Za-z])|<=?|≤|no (?:higher|more) than|at most|below'
_APPROXIMATE = r'\\(?:sim|approx|simeq)(?![A-Za-z])|≈|around|about|roughly|approximately|close to'
_COMPARATOR = re.compile(rf'(?P<lower>{_LOWER})|(?P<upper>{_UPPER})|(?P<approx>{_APPROXIMATE})|=', re.I)
_CONNECTOR = re.compile(
    rf'{_SPACE}(?:(?:is|was|are|were|of|at(?!\s+(?:least|most)\b)|reaches?|estimated (?:as|at)){_GAP}|:{_SPACE})?', re.I,
)
_SCALAR = r'(?:[0-9]{1,8}(?:\.[0-9]{1,12})?|\.[0-9]{1,12})'
_UNCERTAINTY = rf'(?:\([0-9]{{1,5}}\)|{_SPACE}\\pm{_SPACE}{_SCALAR}|\^\{{\+{_SCALAR}\}}_\{{-{_SCALAR}\}})'
_EXPONENT = r'(?:\{[+-]?[0-9]{1,3}\}|[+-]?[0-9]{1,3})'
_NUMBER = re.compile(
    rf'(?P<mantissa>{_SCALAR})(?P<uncertainty>{_UNCERTAINTY})?'
    rf'(?:(?:[eE]|{_SPACE}(?:\\times|\\cdot|×){_SPACE}10\^{_SPACE})'
    rf'(?P<exponent>{_EXPONENT})|\^(?P<power>{_EXPONENT}))?'
    rf'(?P<percent>{_SPACE}(?:\\%|\$\\%\$))?(?![\w^{{_]|\.[0-9])'
)
_VALUE_OPEN = re.compile(
    rf'{_SPACE}(?P<math>{_OPEN})?{_SPACE}'
    rf'(?:(?:p(?:_\{{?[a-zA-Z]+\}}?)?|e_c|\\(?:overline|bar)\{{p\}}){_SPACE}(?==|[<>≈≥≤]|\\))?'
)
_SKIP_SPACE = re.compile(_SPACE)
_TRAILING_EXPRESSION = re.compile(
    rf'{_SPACE}(?:[–—×/+*^_{{]|-(?![A-Za-z])|\\(?:pm|times|cdot|frac|to|leq?|geq?)\b|'
    rf'(?:to|through|or|and){_GAP}(?:{_OPEN}{_SPACE})?[0-9.])', re.I,
)
_BOUND_PREFIX = re.compile(rf'\b(?P<bound>upper|lower){_GAP}bound{_GAP}on{_GAP}{_ARTICLE}$', re.I)
_SUBJECT_VERB = re.compile(
    rf"{_SPACE}(?:['’]s{_GAP}|(?:has|had|achieves?|attains?|exhibits?|reaches?|shows?){_GAP}{_ARTICLE})", re.I,
)
_RESULT_CLAUSE = re.compile(
    rf'{_SPACE},{_SPACE}(?:we{_GAP}(?:find|observe|obtain|report|measure){_GAP})?{_ARTICLE}', re.I,
)
_COORDINATED = re.compile(rf'{_SPACE}(?:and|or|versus){_GAP}{_ARTICLE}', re.I)
_QUALIFIER = re.compile(rf'{_SPACE}(?:,{_SPACE})?(?:and{_GAP})?(at|with|under|using|for|after){_GAP}{_ARTICLE}', re.I)
_PHYSICAL = re.compile(rf'physical{_GAP}(?:error|failure){_GAP}(?:rate|probability)\b', re.I)
_DECODER = re.compile(
    r'(?P<decoder>minimum[- ]weight perfect matching|MWPM|belief propagation(?:[- +]+OSD)?|BP[- +]+OSD|'
    rf'union[- ]find|PyMatching(?: v[0-9]+)?)(?:{_GAP}(?:decoder|decoding))?\b'
    rf'|(?P<rg>RG){_GAP}(?:decoder|decoding)\b', re.I,
)
_NOISE = re.compile(
    r'(?:phenomenological|circuit[- ](?:level|based)|code[- ]capacity|depolari[sz]ing|biased|dephasing)'
    rf'{_GAP}noise(?:{_GAP}model)?\b|pure{_GAP}dephasing\b', re.I,
)
_MEASUREMENT = re.compile(
    rf'(?:noisy|perfect){_GAP}(?:ancilla measurements?|parity checks?|syndrome measurements?)\b', re.I,
)
_ROUNDS = re.compile(
    rf'(?P<count>[0-9]{{1,8}}|one|two|three|four|five|six|seven|eight|nine|ten)'
    rf'{_GAP}rounds?{_GAP}of{_GAP}(?:error correction|QEC|syndrome measurements?)\b', re.I,
)
_ROUND_NAMES = dict(zip('one two three four five six seven eight nine ten'.split(), range(1, 11)))
_RELATIONS = {'lower': 'lower_bound', 'upper': 'upper_bound', 'approx': 'approximate', None: 'reported'}


def _candidate(kind, name, start, end, evidence_start, evidence_end, **fields):
    return {'kind': kind, 'name': name, 'start': start, 'end': end,
            'evidence_start': evidence_start, 'evidence_end': evidence_end,
            'codes': [], 'code_spans': [], **fields}


def _family_candidates(view):
    for match in _FAMILY.finditer(view):
        family = _CANONICAL_FAMILIES[int(match.lastgroup[1:])]
        if family is None:
            family = ' '.join(match[match.lastgroup].replace('-', ' ').lower().split()).capitalize()
            if family.startswith('Xzzx'):
                family = 'XZZX' + family[4:]
        yield _candidate('code', family + ' code', *match.span(), *match.span(),
                         n=None, k=None, d=None, code_kind='named_family')


def _parameters(match, cue):
    """Apply role and dimension checks to a locally qualified literal tuple."""
    terms = [term.strip() for term in match[match.lastgroup].split(',')]
    subsystem = re.search(r'\bsubsystem\b', cue, re.I)
    nonadditive = NONADDITIVE.search(cue)
    square = match.lastgroup == 'sq'
    if (len(terms) == 4 and not subsystem) or (not square and not (subsystem or nonadditive)):
        return None
    numbers = [int(term) if term.isdecimal() else None for term in terms]
    n, dimension, d = numbers[0], numbers[1], numbers[-1]
    k = dimension if square and not nonadditive else None
    gauge = numbers[2] if len(numbers) == 4 else None
    if n == 0 or (n is not None and k is not None and k + (gauge or 0) > n) or (
        n is not None and d is not None and d > n
    ):
        return None
    fields = {'n': n, 'k': k, 'd': d}
    if d is not None:
        fields['distance_relation'] = 'reported'
    if not square or nonadditive:
        fields['K'] = dimension
    if len(terms) == 4:
        fields['r' if square else 'R'] = gauge
    left, right = ('[[', ']]') if square else ('((', '))')
    return left + ', '.join(terms) + right, fields


def _code_candidates(view, text):
    families = list(_family_candidates(view))
    starts = [row['start'] for row in families]
    attached = set()
    for match in notation_matches(view):
        if match.lastgroup == 'single':
            continue
        begin, end = match.start(), match.end()
        prefix_match = _CODE_PREFIX.search(view, max(begin - 70, 0), begin)
        postfix = _BARE_CODE.match(view, end)
        index = bisect_left(starts, end)
        family = families[index] if index < len(families) else None
        if family and not re.fullmatch(rf'{_SPACE}(?:{_CLOSE}{_SPACE})?', view[end:family['start']]):
            family = None
        if not (postfix or prefix_match or family):
            continue
        cue = (prefix_match[0] if prefix_match else '') + (postfix[0] if postfix else '')
        parameters = _parameters(match, cue)
        if parameters is None:
            continue
        name, fields = parameters
        evidence_start, evidence_end = prefix_match.start() if prefix_match else begin, postfix.end() if postfix else end
        if family:
            evidence_end = max(evidence_end, family['end'])
            name += ' ' + family['name']
            attached.add(index)
            fields['family'] = family['name']
        yield _candidate('code', name, begin, end, evidence_start, evidence_end,
                         code_kind='parameter_mention', reported_notation=text[begin:end], **fields)
    yield from (row for index, row in enumerate(families) if index not in attached)


def _value(view, start, stop):
    start = _SKIP_SPACE.match(view, start, stop).end()
    leading = _COMPARATOR.match(view, start, stop)
    header = _VALUE_OPEN.match(view, leading.end() if leading else start, stop)
    if header is None:
        return None
    comparator = _COMPARATOR.match(view, header.end(), stop)
    if leading and comparator:
        return None
    number_start = _SKIP_SPACE.match(view, comparator.end() if comparator else header.end(), stop).end()
    amount = _NUMBER.match(view, number_start, stop)
    if amount is None:
        return None
    end = amount.end()
    if header['math']:
        closing = _CLOSING[header['math']]
        close_start = _SKIP_SPACE.match(view, end, stop).end()
        if not view.startswith(closing, close_start, stop):
            return None
        end = close_start + len(closing)
    if _TRAILING_EXPRESSION.match(view, end, stop):
        return None
    mantissa = float(amount['mantissa'])
    exponent_text = amount['exponent'] or amount['power']
    exponent = int(exponent_text.strip('{}')) if exponent_text else 0
    if amount['power'] and (mantissa != 10 or amount['uncertainty']):
        return None
    exponent -= 2 if amount['percent'] else 0
    if not -308 <= exponent <= 12:
        return None
    coefficient = '1' if amount['power'] else amount['mantissa']
    value = float(f'{coefficient}e{exponent}')
    if not 0 <= value <= 1 or (not value and mantissa):
        return None
    comparator = leading or comparator
    return amount.start(), amount.end(), end, value, _RELATIONS[comparator.lastgroup if comparator else None]


def _code_at(view, rows, starts, position, stop):
    index = bisect_left(starts, position)
    if index < len(rows):
        row = rows[index]
        end = max(row['end'], row['evidence_end'])
        if end <= stop and re.fullmatch(rf'{_SPACE}(?:{_OPEN}{_SPACE})?', view[position:row['start']]):
            return row, end
    return None


def _condition(view, word, start, stop):
    if word in ('at', 'with') and (physical := _PHYSICAL.match(view, start, stop)):
        parsed = _value(view, _CONNECTOR.match(view, physical.end(), stop).end(), stop)
        if parsed is None:
            return None
        _, _, position, value, relation = parsed
        return 'physical_error_rate', (value, relation), position
    if word in ('with', 'using') and (decoder := _DECODER.match(view, start, stop)):
        return 'decoder', ' '.join((decoder['decoder'] or decoder['rg']).split()), decoder.end()
    if word in ('with', 'under', 'for') and (noise := _NOISE.match(view, start, stop)):
        return 'noise_model', ' '.join(noise[0].split()).lower(), noise.end()
    if word == 'with' and (measurement := _MEASUREMENT.match(view, start, stop)):
        return 'syndrome_measurement', ' '.join(measurement[0].split()).lower(), measurement.end()
    if word == 'after' and (rounds := _ROUNDS.match(view, start, stop)):
        count = rounds['count'].lower()
        return 'rounds', int(count) if count.isdecimal() else _ROUND_NAMES[count], rounds.end()
    return None


def _qualifiers(view, position, stop, rows, starts):
    subjects = []
    conditions = {}
    while qualifier := _QUALIFIER.match(view, position, stop):
        word, start = qualifier[1].lower(), qualifier.end()
        if word == 'for' and (code := _code_at(view, rows, starts, start, stop)):
            subject, position = code
            subjects.append(subject)
            while connection := _COORDINATED.match(view, position, stop):
                code = _code_at(view, rows, starts, connection.end(), stop)
                if code is None:
                    break
                subject, position = code
                subjects.append(subject)
        elif condition := _condition(view, word, start, stop):
            field, value, position = condition
            conditions.setdefault(field, set()).add(value)
        else:
            break
    return subjects, conditions, position


def _subject_before(view, rows, starts, clause_start, predicate_start):
    previous = bisect_right(starts, predicate_start) - 1
    if previous < 0 or rows[previous]['start'] < clause_start:
        return None
    row = rows[previous]
    coordinated = previous > 0 and rows[previous - 1]['start'] >= clause_start and re.fullmatch(
        rf'{_SPACE}(?:and|or|versus){_GAP}{_ARTICLE}(?:{_OPEN}{_SPACE})?',
        view[rows[previous - 1]['evidence_end']:row['start']],
    )
    if not coordinated and _SUBJECT_VERB.fullmatch(view, row['evidence_end'], predicate_start):
        return row
    return None


def _resolved_conditions(*groups):
    combined = {}
    for group in groups:
        for field, values in group.items():
            combined.setdefault(field, set()).update(values)
    resolved = {field: next(iter(values)) for field, values in combined.items() if len(values) == 1}
    if 'physical_error_rate' in resolved:
        rate, rate_relation = resolved['physical_error_rate']
        resolved.update(physical_error_rate=rate, physical_error_rate_relation=rate_relation)
    return resolved


def _performance(view, text, rows, starts, clause_start, clause_end):
    for metric in _METRIC.finditer(view, clause_start, clause_end):
        bound = _BOUND_PREFIX.search(view, clause_start, metric.start())
        predicate_start = bound.start() if bound else metric.start()
        subjects, conditions, position = _qualifiers(view, metric.end(), clause_end, rows, starts)
        connector = _CONNECTOR.match(view, position, clause_end)
        result = _value(view, connector.end(), clause_end)
        if result is None:
            continue
        start, end, evidence_end, value, relation = result
        suffix = _qualifiers(view, evidence_end, clause_end, rows, starts)
        prefix = _qualifiers(view, clause_start, predicate_start, rows, starts)
        evidence_start = predicate_start
        if (prefix[0] or prefix[1]) and _RESULT_CLAUSE.fullmatch(view, prefix[2], predicate_start):
            evidence_start = clause_start
        else:
            prefix = [], {}, clause_start
        subjects.extend([*prefix[0], *suffix[0]])
        resolved = _resolved_conditions(conditions, prefix[1], suffix[1])

        if row := _subject_before(view, rows, starts, clause_start, predicate_start):
            evidence_start = row['start']
            subjects.append(row)
        if bound:
            relation = _RELATIONS[bound['bound'].lower()]

        kind = {'logical': 'logical_error_rate', 'pseudo': 'pseudo_threshold',
                'threshold': 'threshold'}[metric.lastgroup]
        if metric.lastgroup == 'logical':
            quantity = 'error' if re.search(r'\berror\b', metric[0], re.I) else 'failure'
            unit = 'rate' if re.search(r'\brates?\b', metric[0], re.I) else 'probability'
            kind = f'logical_{quantity}_{unit}'
        candidate = _candidate(
            'performance', kind.replace('_', ' ').capitalize(), start, end, evidence_start, suffix[2],
            metric=kind, value=value, reported_value=text[start:end], value_unit='probability',
            value_relation=relation, conditions=resolved,
        )
        if subjects and all(subject == subjects[0] for subject in subjects):
            row = subjects[0]
            candidate.update(codes=[row['name']], code_spans=[[row['start'], row['end']]])
        yield candidate


def extract_data(text: str, *, include_entities=False) -> list[dict]:
    """Produce independent candidates with half-open Unicode offsets into the input."""
    view = active_text(text)
    rows = sorted(_code_candidates(view, text), key=lambda row: row['start'])
    starts = [row['start'] for row in rows]
    performance = []
    previous = 0
    for boundary in _CLAUSE.finditer(view):
        performance.extend(_performance(view, text, rows, starts, previous, boundary.start()))
        previous = boundary.end()
    performance.extend(_performance(view, text, rows, starts, previous, len(view)))
    if include_entities:
        from .entities import object_candidates
        rows.extend(list(object_candidates(view, rows)))
    return sorted([*rows, *performance], key=lambda row: (row['start'], row['kind']))
