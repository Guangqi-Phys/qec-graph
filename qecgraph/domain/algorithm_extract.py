"""Find source-reported QEC algorithm mentions in literal English LaTeX prose."""

import re

from ..preparation.reference_syntax import group
from ..source.assembly import LITERAL_ENVIRONMENTS, condition_regions, mask_comments_and_definitions


# Spaces in the spelling patterns also accept hard spaces and hyphenated variants.
_SEPARATOR = r"[\s\-‐‑–]+"
_DISTANCE_NAMES = {
    'Mixed-integer linear programming': r'mixed integer linear programm(?:ing|e|es)|(?-i:MILP)',
    'Mixed-integer programming': r'mixed integer programm(?:ing|e|es)|(?-i:MIP)',
    'Integer linear programming': r'integer linear programm(?:ing|e|es)|(?-i:ILP)',
    'Integer programming': r'integer programm(?:ing|e|es)',
    'Linear programming': r'linear programm(?:ing|e|es)|(?-i:LP)',
    'Maximum satisfiability': r'max(?:imum)?[\s\-‐‑–]*sat(?:isfiability)?',
    'Boolean satisfiability': r'Boolean satisfiability|(?-i:SAT)',
    'Satisfiability modulo theories': r'satisfiability modulo theories|(?-i:SMT)',
    'Constraint programming': r'constraint programming',
    'CP-SAT': r'(?-i:CP[\-‐‑–]SAT)',
    'Brouwer–Zimmermann algorithm': r'Brouwer[\s\-‐‑–]+Zimmermann(?: algorithm)?',
    'Randomized window algorithm': r'randomi[sz]ed window(?: algorithm)?',
    'Information-set decoding': r'information set decoding|(?-i:ISD)',
    'Meet-in-the-middle search': r'meet in the middle(?: search)?',
    'Branch-and-bound': r'branch and bound',
    'Branch-and-cut': r'branch and cut',
    'Exhaustive enumeration': r'(?:exhaustive|brute force) enumeration',
    'Exhaustive search': r'(?:exhaustive|brute force)(?: search)?',
    'Randomized search': r'(?:randomi[sz]ed|random) search',
    'Monte Carlo search': r'Monte Carlo search',
    'Shortest-path search': r'shortest path search',
    "Dijkstra's algorithm": r"Dijkstra(?:['’]s)? algorithm",
    'Graphlike error search': r'(?:shortest graphlike error|shortest_graphlike_error)',
    'QDistRnd': r'QDistRnd',
    'CSSDistance': r'CSSDistance',
    'DistRand': r'DistRand',
}
_DECODER_NAMES = {
    'Belief propagation with ordered statistics decoding': (
        r'belief propagation (?:combined with |with (?:an? )?)ordered statistics(?: decod(?:er|ing))?'
        r'|(?-i:BP)[\s\-‐‑–+/]*?(?-i:OSD)'
    ),
    'Belief propagation with localized statistics decoding': (
        r'belief propagation (?:combined with |with )locali[sz]ed statistics(?: decod(?:er|ing))?'
        r'|(?-i:BP)[\s\-‐‑–+/]*?(?-i:LSD)'
    ),
    'Belief propagation with ordered Tanner forest': r'belief propagation with ordered Tanner forest|(?-i:BP)[\s\-‐‑–+/]*?(?-i:OTF)',
    'Belief propagation with union-find': r'belief propagation (?:with |and )union find|(?-i:BP)[\s\-‐‑–+/]*?(?-i:UF)',
    'Ordered statistics decoding': r'ordered statistics decod(?:er|ing)|(?-i:OSD)',
    'Localized statistics decoding': r'locali[sz]ed statistics decod(?:er|ing)|(?-i:LSD)',
    'Normalized min-sum': r'normalized min sum',
    'Offset min-sum': r'offset min sum',
    'Min-sum': r'min sum',
    'Sum-product': r'sum product',
    'Belief propagation': r'belief propagation|(?-i:BP)',
    'Belief matching': r'belief matching',
    'Belief find': r'belief find',
    'Correlated minimum-weight perfect matching': r'correlated (?:minimum weight perfect matching|(?-i:MWPM))',
    'Uncorrelated minimum-weight perfect matching': r'uncorrelated (?:minimum weight perfect matching|(?-i:MWPM))',
    'Minimum-weight perfect matching': r'minimum weight perfect matching|(?-i:MWPM)',
    'Minimum-weight matching': r'minimum weight matching',
    'Minimum-weight decoding': r'minimum weight decod(?:er|ing)',
    'Sparse blossom': r'sparse blossom',
    'Fusion blossom': r'fusion blossom|FusionBlossom',
    'Ensembled matching synthesis': r'ensemble[ds]? matching synthesis',
    'Matching synthesis': r'matching synthesis',
    'Union-find': r'union find|(?-i:UF)',
    'Small-set-flip': r'small set flip|(?-i:SSF)',
    'Renormalization group': r'renormali[sz]ation group|(?-i:RG)',
    'Tensor network': r'tensor network(?: based)?|(?-i:TN)',
    'Maximum-likelihood error decoding': r'maximum likelihood error(?: decod(?:er|ing))?|(?-i:MLE)',
    'Maximum-likelihood decoding': r'maximum likelihood(?: decod(?:er|ing))?|(?-i:MLD|ML)',
    'Maximum a posteriori decoding': r'maximum a posteriori(?: decod(?:er|ing))?|(?-i:MAP)',
    'Neural network': r'neural network|neural(?=\s+decod)|(?-i:NN)',
    'Machine learning': r'machine learning(?: based)?',
    'Decision-tree': r'decision tree',
    'Syndrome lookup': r'(?:syndrome )?look[\s\-‐‑–]*up(?: table| rule| decod(?:er|ing))?',
    'Majority vote': r'majority vot(?:e|ing)',
    'Viterbi decoding': r'Viterbi(?: decod(?:er|ing))?',
    'Sweep decoder': r'sweep decod(?:er|ing)',
    'Restriction decoder': r'restriction decod(?:er|ing)',
    'Projection decoder': r'projection decod(?:er|ing)',
    'Delfosse–Hastings decoder': r'Delfosse[\s\-‐‑–]+Hastings(?=\s+decod)',
    'Möbius decoder': r'M[öo]bius(?=\s+decod)',
    'Chromobius': r'Chromobius',
    'PyMatching': r'PyMatching',
    'Tesseract': r'Tesseract',
    'Libra': r'Libra',
    'AQ2': r'(?-i:AQ2)',
    'AlphaQubit': r'AlphaQubit',
    **{name: _DISTANCE_NAMES[name] for name in (
        'Mixed-integer linear programming', 'Mixed-integer programming', 'Integer linear programming',
        'Integer programming', 'Linear programming', 'Maximum satisfiability', 'Boolean satisfiability',
        'Exhaustive search',
    )},
}
_CIRCUIT_NAMES = {
    'ZX-calculus simplification': r'ZX calculus (?:simplification|rewriting|optimization|optimisation)|ZX calculus',
    'Peephole optimization': r'peephole optimi[sz]ation',
    'Template matching': r'template matching',
    'Gate cancellation': r'gate cancellation',
    'Phase polynomial optimization': r'phase polynomial optimi[sz]ation',
    'Simulated annealing': r'simulated annealing',
    'Graph coloring': r'graph colou?ring',
    'Computer search': r'computer search',
    **{name: _DISTANCE_NAMES[name] for name in (
        'Mixed-integer linear programming', 'Mixed-integer programming', 'Integer linear programming',
        'Integer programming', 'Boolean satisfiability', 'Satisfiability modulo theories',
        'Constraint programming', 'CP-SAT', 'Exhaustive search',
    )},
}
_CODE_NAMES = {
    'XZZX surface codes': r'XZZX(?: surface)?',
    'Hyperbolic surface codes': r'hyperbolic surface',
    'Four-dimensional hyperbolic codes': r'(?:four dimensional|4D) hyperbolic',
    'Rotated surface codes': r'rotated(?: planar)? surface',
    'Unrotated surface codes': r'unrotated(?: planar)? surface',
    'Planar surface codes': r'planar surface',
    'Surface codes': r'surface',
    'Toric codes': r'toric',
    'Color codes': r'colou?r',
    'Qudit bivariate bicycle codes': r'qudit (?:bivariate bicycle|(?-i:BB))',
    'Bivariate bicycle LDPC codes': r'(?:bivariate bicycle|(?-i:BB)) (?-i:LDPC)',
    'Quasi-cyclic LDPC codes': r'quasi cyclic (?-i:LDPC)',
    'Quasi-cyclic codes': r'quasi cyclic',
    'Qudit La-cross codes': r'qudit La cross',
    'Bivariate bicycle codes': r'bivariate bicycle|(?-i:BB)',
    'Generalized bicycle codes': r'generali[sz]ed bicycle|(?-i:GB)',
    'Bicycle codes': r'bicycle',
    'Hypergraph product codes': r'hypergraph product|(?-i:HGP)',
    'Lifted product codes': r'lifted product|(?-i:LP)',
    'Balanced product codes': r'balanced product',
    'Homological product codes': r'homological product',
    'Tensor products of classical expander codes': r'tensor products? of classical expander',
    'Tensor products of classical codes': r'tensor products? of classical',
    'Tensor product codes': r'tensor product',
    'Hyperbicycle codes': r'hyperbicycle',
    'Quantum Tanner codes': r'quantum Tanner',
    'Quantum expander codes': r'quantum expander',
    'Classical expander codes': r'classical expander',
    'Expander codes': r'expander',
    'Qudit CSS codes': r'qudit (?-i:CSS)',
    'CSS codes': r'Calderbank[\s\-‐‑–]+Shor[\s\-‐‑–]+Steane|(?-i:CSS)',
    'Quantum LDPC codes': r'quantum (?-i:LDPC)|q(?-i:LDPC)|(?-i:LDPC) quantum|quantum low density parity check',
    'Classical LDPC codes': r'classical (?-i:LDPC)|(?-i:LDPC) classical',
    'LDPC codes': r'(?-i:LDPC)|low density parity check',
    'Stabilizer codes': r'stabili[sz]er',
    'Subsystem codes': r'subsystem',
    'Bacon–Shor codes': r'Bacon[\s\-‐‑–]+Shor',
    'Shor codes': r'Shor|nine qubit Shor',
    'Steane codes': r'Steane|seven qubit Steane',
    'Five-qubit codes': r'five qubit|5 qubit',
    'Three-qubit repetition codes': r'three qubit repetition|3 qubit repetition',
    'Classical repetition codes': r'classical repetition',
    'Quantum repetition codes': r'quantum repetition',
    'Repetition codes': r'repetition',
    'Hamming codes': r'Hamming',
    'Reed–Muller codes': r'Reed[\s\-‐‑–]+Muller',
    'Classical codes': r'classical',
    'Quantum codes': r'quantum|quantum error correction|(?-i:QEC)',
}


def _alternatives(names, *, suffix=''):
    pattern = '|'.join(
        f'(?P<n{index}>(?:{spelling.replace(" ", _SEPARATOR)}){suffix})'
        for index, spelling in enumerate(names.values())
    )
    return re.compile(r'(?<![\w@])(?:' + pattern + r')(?![\w@])', re.I)


_SPELLINGS = {'distance': _DISTANCE_NAMES, 'decoder': _DECODER_NAMES,
              'circuit_optimization': _CIRCUIT_NAMES}
_METHODS = {kind: _alternatives(names) for kind, names in _SPELLINGS.items()}
_NAMES = {kind: tuple(names) for kind, names in _SPELLINGS.items()}
_FAMILY = _alternatives(_CODE_NAMES, suffix=r'\s+codes?\b')
_FAMILY_PREFIX = _alternatives(_CODE_NAMES, suffix=r'(?=\s+(?:and|or)\s+)')
_FAMILIES = tuple(_CODE_NAMES)
_PARAMETER = r'(?:[0-9]+|[nkdKr](?:\s*_\s*[A-Za-z0-9]+)?)'
_PARAMETERS = re.compile(
    r'(\[\s*\[|\[|⟦|\\llbracket)\s*(' + _PARAMETER
    + r'(?:\s*,\s*' + _PARAMETER + r'){2,3})\s*(\]\s*\]|\]|⟧|\\rrbracket)'
)
_BRACKETS = {'[[': ']]', '[': ']', '⟦': '⟧', r'\llbracket': r'\rrbracket'}
_CODE_PREFIX = re.compile(r'(?:distance\s*[-‐‑–]\s*(\d+)\s+)?', re.I)
_CODE_LIST = re.compile(r'\s*(?:(?:,\s*)?(?:and|or)\s+(?:(?:to|for|on)\s+)?|,\s*)', re.I)
_ARTICLE = re.compile(r'\s*(?:\b(?:a|an|the|any|arbitrary|all|both|each|several|small|large|general)\s+)*', re.I)

_BOUNDARY = '\x00'
_ENVIRONMENTS = re.compile(r'\\(begin|end)\s*\{([^{}]+)\}')
_BIBLIOGRAPHY = re.compile(r'(?:thebibliography\*?|bibunit|references)', re.I)
_HIDDEN_COMMANDS = re.compile(
    r'\\(?:[a-zA-Z]*cite[a-zA-Z]*|autoref|[cCvV]?ref|pageref|eqref|label|bibitem|'
    r'url|nolinkurl|include|input|bibliography|addbibresource|bibliographystyle|'
    r'includegraphics|usepackage|documentclass|newacronym|href)\*?(?![A-Za-z@])'
)
_FORMAT = re.compile(
    r'\\(?:text(?:bf|it|sf|sc|tt|rm|up|normal)|emph|mbox|text|upshape|itshape|em|bf|rm)\b'
)
_HEAD = re.compile(r'\\(?:sub)*section\*?|\\(?:title|caption|paragraph|subparagraph)\*?')
_LITERAL = re.compile(r'\\(?:verb\*?|lstinline)([^A-Za-z\s])[^\n]*?\1')
_SENTENCE_END = re.compile(r'\x00|\n[ \t\r]*\n|[.!?](?=\s|$|[}\]])')
_SENTENCE_ABBREVIATIONS = re.compile(r'\b(?:e\.g|i\.e|et al|Fig|Figs|Eq|Eqs|Sec|Secs|Ref|Refs|Dr|vs)\.$', re.I)


def _environment_ranges(view):
    cursor = 0
    while match := _ENVIRONMENTS.search(view, cursor):
        command, name = match.groups()
        stop = match.end()
        if command == 'begin' and (name in LITERAL_ENVIRONMENTS or _BIBLIOGRAPHY.fullmatch(name)):
            closing = re.compile(r'\\end\s*\{' + re.escape(name) + r'\}').search(view, stop)
            stop = closing.end() if closing else len(view)
        if command == 'end' and name == 'document':
            stop = len(view)
        yield match.start(), stop
        cursor = stop


def _command_ranges(view):
    for match in _HIDDEN_COMMANDS.finditer(view):
        end = match.end()
        while option := group(view, end, '['):
            end = option[1]
        for _ in range(3 if match[0] == r'\newacronym' else 1):
            if not (value := group(view, end)):
                break
            end = value[1]
        yield match.start(), end


def _heading_ranges(view):
    for match in _HEAD.finditer(view):
        end = match.end()
        if option := group(view, end, '['):
            end = option[1]
        if value := group(view, end):
            if value[0].strip().rstrip('.').casefold() in {'references', 'bibliography'}:
                end = next((h.start() for h in _HEAD.finditer(view, value[1])), len(view))
                yield match.start(), end
                continue
            yield value[1] - 1, value[1]
        yield match.start(), end


def _format_ranges(view):
    for match in _FORMAT.finditer(view):
        if value := group(view, match.end()):
            yield match.start(), value[2] + 1
            yield value[1] - 1, value[1]
        else:
            yield match.span()


def _masked(text):
    """Keep match coordinates aligned to the original Unicode source."""
    view = mask_comments_and_definitions(text)
    chars = list(view)

    def blank(ranges, *, boundary=False):
        for start, end in ranges:
            if start < end:
                chars[start:end] = ' ' * (end - start)
                if boundary:
                    chars[start] = _BOUNDARY

    excluded, _ = condition_regions(text)
    blank(excluded, boundary=True)
    blank((match.span() for match in _LITERAL.finditer(view)))
    blank(_environment_ranges(''.join(chars)), boundary=True)
    blank(_command_ranges(''.join(chars)))
    blank(_heading_ranges(''.join(chars)), boundary=True)
    blank(_format_ranges(''.join(chars)))
    return ''.join(chars).replace('~', ' ')


def _sentences(view):
    start = 0
    for match in _SENTENCE_END.finditer(view):
        end = match.end() if match[0] in '.!?' else match.start()
        if match[0] == '.' and _SENTENCE_ABBREVIATIONS.search(view[max(start, end - 12):end]):
            continue
        if trimmed := view[start:end].lstrip():
            yield end - len(trimmed), trimmed.rstrip()
        start = match.end()
    if trimmed := view[start:].lstrip():
        yield len(view) - len(trimmed), trimmed.rstrip()


_DISTANCE_ACTION = r'(?:comput\w*|calculat\w*|estimat\w*|find\w*|determin\w*|bound\w*|evaluat\w*|obtain\w*)'
_DISTANCE_TERM = r'(?:(?:minimum|code|quantum|logical|circuit[\s\-]level|CSS|X|Z)[\s\-]+)*distances?\b(?![\-\s]*\d)'
_DISTANCE_INTENT = re.compile(
    rf'\b{_DISTANCE_ACTION}\s+(?:(?:a|an|the|exact|their|its)\s+|(?:an?\s+)?(?:upper|lower)\s+bound\s+on\s+)*{_DISTANCE_TERM}'
    rf'|\b{_DISTANCE_TERM}\s+(?:(?:was|were|is|are|can|be|been|thus|then|directly|numerically|exactly)\s+)*{_DISTANCE_ACTION}\b'
    rf'|\b{_DISTANCE_TERM}\s+(?:of|for|in)\s+[^,;.!?]{{1,100}}\s+(?:was|were|is|are)\s+{_DISTANCE_ACTION}\b'
    rf'|\b{_DISTANCE_TERM}[\s\-]+(?:comput\w*|calculat\w*|estimat\w*|find\w*|determin\w*)\b',
    re.I,
)
_DISTANCE_BOUND_TARGET = re.compile(
    r'\bproblems?\b[\s\S]{0,200}?\b(?:upper|lower)\s+bounds?\s+on\s+(?:the\s+)?'
    r'(?:(?:minimum\s+)?(?:code|logical)\s+distance|minimum\s+distance\s+of\s+'
    r'(?:(?:an?|the)\s+)?(?:QECCs?|quantum(?:\s+error[\s\-]+correcting)?\s+codes?))\b', re.I,
)
_DISTANCE_BOUND_CONTINUATION = re.compile(
    r'^The\s+(?:\w+\s+){0,3}(?:technique|method)(?:\s+to\s+date)?\s+'
    r'for\s+this\s+problem\s+is\s+(?:the\s+)?(?=linear[\s\-]+programming\s+bound\b)', re.I,
)
_DECODING = re.compile(r'\bdecod(?:e[sd]?|er[s]?|ing)\b', re.I)
_DIRECT_DECODER = re.compile(r'[\s\-‐‑–]*(?:based\s+)?decod(?:ers?|ing)\b', re.I)
_DECODER_BEFORE = re.compile(
    r'\bdecod\w*\s+(?:(?:using|with|by|via|based\s+on|called|named|dubbed)\s+|:\s*)$', re.I,
)
_DECODER_ACRONYMS = frozenset({'BP', 'OSD', 'LSD', 'ISD', 'UF', 'SSF', 'RG', 'TN', 'ML', 'MLD', 'MLE', 'MAP', 'NN', 'LP', 'MIP', 'MILP', 'ILP', 'SAT'})
_UNAMBIGUOUS_DECODERS = frozenset({
    'Belief propagation with ordered statistics decoding', 'Belief propagation with localized statistics decoding',
    'Belief propagation with ordered Tanner forest', 'Belief propagation with union-find', 'Belief matching',
    'Correlated minimum-weight perfect matching', 'Uncorrelated minimum-weight perfect matching',
    'Minimum-weight perfect matching', 'Small-set-flip', 'Chromobius', 'AlphaQubit',
    'Sparse blossom', 'Fusion blossom', 'PyMatching',
})
_REQUIRE_DECODER_CONTEXT = frozenset(_DISTANCE_NAMES.keys() & _DECODER_NAMES.keys())
_NOVEL_WORD = (
    r'(?:[A-Z][a-z]{0,24}(?:[A-Z0-9]|[\-‐‑–][A-Z0-9])[A-Za-z0-9]{0,32}'
    r'|[a-z]{1,20}[A-Z][A-Za-z0-9]{0,32})'
)
_NAMED_DECODER = re.compile(
    r'\b(?:[Dd]ecod(?:er|ing (?:method|algorithm))\s+(?:called|named|dubbed)\s+(?:the\s+)?'
    r'|(?:[Ww]e call|[Dd]ecoder\s+(?:is called|is named))\s+(?:it\s+|the\s+)?)'
    r'[\s{"`“]*([A-Z][A-Za-z0-9]*(?:[\-‐‑–][A-Za-z0-9]+)*)\b'
)
_NOVEL_DECODER = re.compile(rf'\b({_NOVEL_WORD})\s+decod(?:ers?|ing)\b')
_DISTANCE_LABEL = rf'{_DISTANCE_TERM}[\s\-]+(?:(?:computation|estimation|finding|search)\s+)?(?:algorithm|method)\b'
_NOVEL_DISTANCE = re.compile(
    rf'\b({_NOVEL_WORD})\s+(?i:{_DISTANCE_LABEL}|(?:algorithm|method)\s+(?:for|to)\s+{_DISTANCE_ACTION}'
    rf'\s+(?:the\s+)?{_DISTANCE_TERM})'
)
_NAMED_DISTANCE = re.compile(
    rf'\b(?i:{_DISTANCE_LABEL}\s+(?:called|named|dubbed)\s+(?:the\s+)?)'
    r'[\s{"\x60“]*([A-Z][A-Za-z0-9]*(?:[\-‐‑–][A-Za-z0-9]+)*)\b'
)
_CIRCUIT_LABEL = r'circuits?[\s\-]+(?:optimi[sz]ation(?:\s+(?:algorithms?|methods?|passes?))?|optimi[sz]ers?)\b'
_CIRCUIT_TARGET = r'(?:(?:syndrome[\s\-]+extraction|fault[\s\-]+tolerant|quantum|Clifford|QEC|measurement)\s+)*circuits?\b'
_CIRCUIT_ARTICLE = r'(?:(?:a|an|the|our|its|their)\s+)?'
_CIRCUIT_GOAL = (
    rf'(?:(?:optimi[sz](?:e[sd]?|ing)|simplif(?:y|ies|ied|ying)|reschedul(?:e[sd]?|ing))\s+'
    rf'{_CIRCUIT_ARTICLE}{_CIRCUIT_TARGET}'
    rf'|(?:reduc(?:e[sd]?|ing)|minimi[sz](?:e[sd]?|ing))\s+{_CIRCUIT_ARTICLE}'
    rf'(?:depth|gate counts?|number of gates)\s+(?:of|in)\s+{_CIRCUIT_ARTICLE}{_CIRCUIT_TARGET})'
)
_CIRCUIT_DIRECT = re.compile(
    rf'[\s\-‐‑–]*(?:based\s+)?(?:{_CIRCUIT_LABEL}|(?:(?:algorithms?|methods?)\s+)?'
    rf'(?:for|to)\s+(?:{_CIRCUIT_GOAL}|{_CIRCUIT_LABEL}))', re.I,
)
_CIRCUIT_BEFORE = re.compile(
    rf'\b(?:{_CIRCUIT_GOAL}(?:\s+(?:of|for)\s+[^,;.!?]{{1,80}})?|{_CIRCUIT_LABEL})\s+'
    rf'(?:using|with|by|via|based\s+on)\s+{_CIRCUIT_ARTICLE}$', re.I,
)
_CIRCUIT_SEARCH_BEFORE = re.compile(
    rf'\b(?:more\s+efficient|lower[\s\-]+depth)\s+{_CIRCUIT_TARGET}\s+'
    r'(?:than[\s\S]{1,100}?\s+)?(?:can\s+be|are|were)\s+found\s+(?:by|using|via)\s+$', re.I,
)
_NOVEL_CIRCUIT = re.compile(rf'\b({_NOVEL_WORD})[\s\-]+(?i:{_CIRCUIT_LABEL})')
_NAMED_CIRCUIT = re.compile(
    rf'\b(?i:{_CIRCUIT_LABEL}\s+(?:called|named|dubbed)\s+{_CIRCUIT_ARTICLE})'
    r'[\s{"`“]*([A-Z][A-Za-z0-9]*(?:[\-‐‑–][A-Za-z0-9]+)*)\b'
)
_NOT_NAMES = frozenset({
    'a', 'an', 'the', 'this', 'our', 'it', 'new', 'qec', 'qldpc', 'ldpc', 'css', 'cpu', 'gpu', 'fpga',
    'novel', 'fast', 'efficient', 'quantum', 'classical', 'generic', 'surface', 'color', 'colour',
    'cross', 'xzzx', 'bb', 'hgp', 'qtc', 'mle', 'ml', 'nn', 'bp', 'tn', 'si1000',
    'cc', 'hz', 'khz', 'mhz', 'ghz',
})
_ALIAS_AFTER = re.compile(r'\s*\(\s*([A-Za-z0-9+\-‐‑–]+)\s*\)')


def _name_for(kind, match):
    return _NAMES[kind][int(match.lastgroup[1:])]


def normalize_algorithm_name(value: str, kind: str) -> str:
    """Resolve a literal English name or known alias, keeping unknown names intact."""
    if kind not in _METHODS:
        return value
    trimmed = value.strip()
    if match := _METHODS[kind].fullmatch(trimmed):
        return _name_for(kind, match)
    if match := _METHODS[kind].fullmatch(trimmed.upper()):
        return _name_for(kind, match)
    for name in _NAMES[kind]:
        if name.casefold() == trimmed.casefold():
            return name
    return value


def _decoder_context(sentence, match, name, alias_end, has_decoding):
    left = sentence[max(0, match.start() - 110):match.start()]
    if match[0] == 'ML' and re.search(r'machine[\s\-]+learning\s*\($', left, re.I):
        return False
    if (_DIRECT_DECODER.match(sentence, alias_end) or _DECODER_BEFORE.search(left)
            or _DECODING.search(match[0])):
        return True
    if name in _REQUIRE_DECODER_CONTEXT or match[0] in _DECODER_ACRONYMS:
        context = sentence[:match.start()]
        return bool(_preceding_arguments(context, _LEFT_CODE_START, _LEFT_CODE_END) or _passive_application(context))
    return has_decoding or name in _UNAMBIGUOUS_DECODERS


def _known_methods(sentence, kind, has_decoding):
    pattern = _METHODS[kind]
    aliases = set()
    for match in pattern.finditer(sentence):
        if match.start() in aliases:
            continue
        start, end = match.span()
        name = _name_for(kind, match)
        alias_end = end
        if alias := _ALIAS_AFTER.match(sentence, end):
            if normalize_algorithm_name(alias[1], kind) == name:
                alias_end = alias.end()
        if kind == 'decoder' and not _decoder_context(sentence, match, name, alias_end, has_decoding):
            continue
        if kind == 'circuit_optimization' and not (
            _CIRCUIT_DIRECT.match(sentence, alias_end) or _CIRCUIT_BEFORE.search(sentence[:start])
            or (name == 'Computer search' and _CIRCUIT_SEARCH_BEFORE.search(sentence[:start]))
        ):
            continue
        if alias_end != end:
            aliases.add(alias.start(1))
        yield start, end, kind, name, alias_end


def _novel_methods(sentence, rules, known):
    for kind, regex in rules:
        for match in regex.finditer(sentence):
            start, end = match.span(1)
            name = match[1]
            if name.casefold() not in _NOT_NAMES and not any(
                a < end and start < b and kind == k for a, b, k, *_ in known
            ):
                if kind == 'circuit_optimization':
                    name = normalize_algorithm_name(name, kind)
                yield start, end, kind, name, end


def _method_candidates(sentence, *, bound_method_start=None):
    has_distance = bool(_DISTANCE_INTENT.search(sentence))
    has_decoding = bool(_DECODING.search(sentence))
    methods = list(_known_methods(sentence, 'decoder', has_decoding))
    if has_distance:
        methods.extend(_known_methods(sentence, 'distance', has_decoding))
    elif bound_method_start is not None:
        methods.extend(method for method in _known_methods(sentence, 'distance', has_decoding)
                       if method[0] == bound_method_start)
    methods.extend(_known_methods(sentence, 'circuit_optimization', False))
    novel_rules = [('circuit_optimization', _NAMED_CIRCUIT), ('circuit_optimization', _NOVEL_CIRCUIT)]
    if has_decoding:
        novel_rules.extend((('decoder', _NAMED_DECODER), ('decoder', _NOVEL_DECODER)))
    if has_distance:
        novel_rules.extend((('distance', _NAMED_DISTANCE), ('distance', _NOVEL_DISTANCE)))
    for novel in _novel_methods(sentence, novel_rules, methods):
        methods.append(novel)
    return sorted(methods)


_USE_WORD = r'(?:us(?:e[sd]?|ing)|employ\w*|apply\w*|appl(?:ies|ied|ication)|run|runs|ran|tested|test|evaluat\w*|benchmark\w*|implement\w*|simulat\w*)'
_LEFT_USE = re.compile(
    rf'(?:\b{_USE_WORD}|\b(?:with|using|via|under))\s+(?:(?:a|an|the|our|same|an?\s+algorithm\s+based\s+on)\s+)*$', re.I
)
_LEFT_NEGATION = re.compile(
    rf'\b(?:cannot|can\s+not|never|not|instead\s+of|other\s+than)\s+(?:\w+\s+){{0,3}}{_USE_WORD}'
    r'\s+(?:(?:a|an|the|our)\s+)*$|\b(?:unlike|without|not)\s+(?:(?:a|an|the|our)\s+)*$', re.I,
)
_METHOD_LABEL = re.compile(
    r'^[\s\-‐‑–]*[}"”\']*\s*(?:[\s\-‐‑–]*based\s+)?(?:(?:distance[\s\-]+(?:finding|computation|estimation)\s+)?'
    r'(?:decoders?|decoding|algorithms?(?:\s+and\s+decoder)?|approach(?:es)?|methods?|solvers?)\b)?\s*', re.I,
)
_CIRCUIT_METHOD_LABEL = re.compile(rf'^[\s\-‐‑–]*[}}"”\']*\s*(?:(?:based\s+)?{_CIRCUIT_LABEL}\s*)?', re.I)
_CIRCUIT_RIGHT = re.compile(rf'(?:to|for)\s+(?:{_CIRCUIT_GOAL}|{_CIRCUIT_LABEL})\s+(?:of|for|in)\s+', re.I)
_CIRCUIT_FOR = re.compile(rf'for\s+(?:{_CIRCUIT_ARTICLE}{_CIRCUIT_TARGET}\s+of\s+)?', re.I)
_CIRCUIT_LEFT_START = re.compile(rf'\b{_CIRCUIT_GOAL}\s+(?:of|for|in)\s+', re.I)
_RIGHT_APPLIES = re.compile(
    r'(?:,\s*which\s+)?'
    r'(?:appl(?:ies|y)\s+to|(?:is|are)\s+(?:applicable\s+to|compatible\s+with|suitable\s+for|designed\s+for|tailored\s+to)'
    r'|(?:works?|generali[sz]es?|extends?)\s+(?:on|for|to)'
    r'|can\s+(?:in\s+principle\s+)?(?:be\s+(?:used|applied)\s+(?:on|for|to)|decode))\s+', re.I,
)
_RIGHT_USED = re.compile(
    rf'(?:(?:is|are|was|were|has\s+been|have\s+been|that\s+we)\s+)?{_USE_WORD}\s+'
    r'(?:(?:successfully\s+)?(?:to\s+decode|on|for|with|to))\s+'
    r'|(?:was|were)\s+analy[sz]ed\s+in\s+(?:numerical\s+)?simulations\s+(?:for|on)\s+', re.I,
)
_RIGHT_FOR = re.compile(r'for\s+|(?:to\s+)?decod(?:e[sd]?|ing)\s+', re.I)
_RIGHT_ON = re.compile(r'\s*,?\s*(?:for|on|with|across)\s+', re.I)
_RIGHT_DISTANCE = re.compile(rf'(?:to|for)\s+{_DISTANCE_ACTION}\s+(?:the\s+)?{_DISTANCE_TERM}\s+(?:of|for|in)\s+', re.I)
_LEFT_LINK = re.compile(r'\s+(?:(?:were|was|are|is)\s+)?decod(?:e[sd]?|ing)\s+(?:with|using|by|via)\s+', re.I)
_LEFT_CODE_START = re.compile(
    r'\bdecod(?:e[sd]?|ing)\s+'
    r'|\b(?:evaluat\w*|benchmark\w*|simulat\w*)\s+(?:the\s+)?'
    r'(?:(?:threshold|logical)\s+error\s+rates?|(?:decoding\s+)?(?:performance|accuracy))\s+(?:of|for|on)\s+',
    re.I,
)
_CODE_CONDITION = (
    r'(?:(?:\s+with\s+(?:open|periodic|rotated|rough|smooth|rectangular|planar|mixed)\s+boundaries)'
    r'|(?:\s+at\s+distance\s+\d+))*'
)
_LEFT_CODE_END = re.compile(
    rf'{_CODE_CONDITION}\s+(?:with|using|by|via)\s+(?:(?:a|an|the)\s+)?$', re.I,
)
_LEFT_DISTANCE_START = re.compile(rf'\b(?:{_DISTANCE_ACTION}\s+(?:the\s+)?)?{_DISTANCE_TERM}\s+(?:of|for|in)\s+', re.I)
_LEFT_DISTANCE_END = re.compile(
    rf'(?:\s*,\s*(?:we|the authors)\s+{_USE_WORD}'
    rf'|\s+(?:(?:is|are|was|were)\s+{_DISTANCE_ACTION}\s+)?(?:with|using|by|via))'
    r'\s+(?:(?:a|an|the)\s+)?$', re.I,
)
_NEGATED_ACTION = re.compile(r'\b(?:cannot|not|no|never|neither|without|avoid(?:s|ed)?)\s+(?:\w+\s+){0,3}$', re.I)
_EQUIVALENT_TO = re.compile(r'\bequivalent\s+to\s*$', re.I)
_LIST_USE = re.compile(
    rf'\b{_USE_WORD}\s+(?:\w+[\w\-]*\s+){{0,4}}(?:decoders|algorithms|methods)\s*:\s*$', re.I,
)
_METHOD_JOIN = re.compile(r'\s*(?:,\s*(?:(?:and|or)\s+)?|(?:and|or)\s+)\s*(?:(?:a|an|the)\s+)?', re.I)
_EXAMPLE_APPLIES = re.compile(r'\b(?:can\s+be\s+used\s+(?:directly\s+)?(?:on|for)|appl(?:y|ies)\s+to)\s+', re.I)
_EXAMPLE_INTRO = re.compile(r'\s*,?\s*such\s+as\s+(?:(?:a|an|the)\s+)?', re.I)
_DESCRIBED_DECODER = re.compile(r'\b(?:introduc\w*|propos\w*|design\w*|decod\w*|such as)\b', re.I)
_COMPARISON = re.compile(r'\b(?:comparison|compared|compare|difference|between|versus)\b', re.I)


def _code_at(sentence, start):
    """Read an explicit code family or a parameter tuple in a code argument."""
    start = _ARTICLE.match(sentence, start).end()
    prefix = _CODE_PREFIX.match(sentence, start)
    if family := _FAMILY.match(sentence, prefix.end()):
        name = _FAMILIES[int(family.lastgroup[1:])]
        if prefix[1]:
            name = f'Distance-{prefix[1]} {name}'
        return name, start, family.end()
    math_start = re.match(r'(?:\$|\\\()?\s*', sentence[start:]).end() + start
    if parameters := _PARAMETERS.match(sentence, math_start):
        opener = re.sub(r'\s+', '', parameters[1])
        closer = re.sub(r'\s+', '', parameters[3])
        suffix = re.match(r'(?:\s*(?:\$|\\\)))?(?:\s+codes?\b)?', sentence[parameters.end():], re.I)
        end = parameters.end() + len(suffix[0].rstrip())
        if _BRACKETS[opener] == closer and (opener != '[' or suffix[0].lower().endswith(('code', 'codes'))):
            values = re.sub(r'\s+', '', parameters[2])
            return (f'[{values}]' if opener == '[' else f'[[{values}]]'), start, end
    return None


def _code_arguments(sentence, start):
    codes = []
    while True:
        start = _ARTICLE.match(sentence, start).end()
        shared = _FAMILY_PREFIX.match(sentence, start)
        if shared:
            next_arg = _CODE_LIST.match(sentence, shared.end())
            code = _code_at(sentence, next_arg.end())
            if code and _FAMILY.fullmatch(sentence, code[1], code[2]):
                codes.append((_FAMILIES[int(shared.lastgroup[1:])], shared.start(), shared.end()))
            else:
                code = None
        else:
            code = _code_at(sentence, start)
        if not code:
            break
        codes.append(code)
        next_arg = _CODE_LIST.match(sentence, code[2])
        if not next_arg:
            break
        start = next_arg.end()
    return codes


def _right_relation(sentence, left, kind, label_end):
    applied = bool(_LEFT_USE.search(left))
    offset = _METHOD_LABEL.match(sentence[label_end:]).end() + label_end
    patterns = [(_RIGHT_APPLIES, 'applies_to'), (_RIGHT_USED, 'used_with')]
    label = sentence[label_end:offset]
    if kind == 'distance':
        patterns.append((_RIGHT_DISTANCE, 'used_with' if applied else 'applies_to'))
    elif kind == 'circuit_optimization':
        circuit_end = _CIRCUIT_METHOD_LABEL.match(sentence[label_end:]).end() + label_end
        offset = max(offset, circuit_end)
        patterns.extend(((_CIRCUIT_RIGHT, 'used_with' if applied else 'applies_to'),
                         (_CIRCUIT_FOR, 'used_with' if applied else 'applies_to')))
    elif applied or (_DESCRIBED_DECODER.search(left[-130:] + ' ' + label) and not _COMPARISON.search(left[-130:])):
        patterns.append((_RIGHT_FOR, 'used_with' if applied else 'applies_to'))
    if applied:
        patterns.append((_RIGHT_ON, 'used_with'))
    for pattern, relation in patterns:
        if verb := pattern.match(sentence, offset):
            if codes := _code_arguments(sentence, verb.end()):
                return relation, codes
    return None


def _preceding_arguments(left, opening, closing):
    for verb in opening.finditer(left):
        before = left[:verb.start()]
        if _NEGATED_ACTION.search(before):
            continue
        codes = _code_arguments(left, verb.end())
        if codes and closing.fullmatch(left, codes[-1][2]):
            return ('applies_to' if _EQUIVALENT_TO.search(before) else 'used_with'), codes
    return None


def _passive_application(left):
    for verb in _LEFT_LINK.finditer(left):
        if not re.fullmatch(r'\s*(?:(?:a|an|the)\s+)?', left[verb.end():], re.I):
            continue
        for family in _FAMILY.finditer(left, 0, verb.start()):
            if family.end() == verb.start():
                prefix = re.search(r'\bdistance[\s\-‐‑–]+\d+\s+$', left[:family.start()], re.I)
                code = _code_at(left, prefix.start() if prefix else family.start())
                return 'used_with', [code]
    return None


def _applicability(sentence, method):
    start, _, kind, _, label_end = method
    left = sentence[:start]
    if _LEFT_NEGATION.search(left):
        return None, []
    if kind == 'distance':
        preceding = _preceding_arguments(left, _LEFT_DISTANCE_START, _LEFT_DISTANCE_END)
    elif kind == 'circuit_optimization':
        preceding = _preceding_arguments(left, _CIRCUIT_LEFT_START, _LEFT_CODE_END)
    else:
        preceding = _preceding_arguments(left, _LEFT_CODE_START, _LEFT_CODE_END) or _passive_application(left)
    return preceding or _right_relation(sentence, left, kind, label_end) or (None, [])


def _coordinated_methods(sentence, methods, index):
    first = methods[index]
    members = [first]
    for following in methods[index + 1:]:
        last = members[-1]
        label = _CIRCUIT_METHOD_LABEL if last[2] == 'circuit_optimization' else _METHOD_LABEL
        end = label.match(sentence[last[4]:]).end() + last[4]
        if following[2] != first[2] or not _METHOD_JOIN.fullmatch(sentence, end, following[0]):
            break
        members.append(following)
    return members


def _example_applications(sentence, methods):
    relations = {}
    for clause in _EXAMPLE_APPLIES.finditer(sentence):
        if _NEGATED_ACTION.search(sentence[:clause.start()]):
            continue
        if not (codes := _code_arguments(sentence, clause.end())):
            continue
        if not (intro := _EXAMPLE_INTRO.match(sentence, codes[-1][2])):
            continue
        start = intro.end()
        for index, method in enumerate(methods):
            if method[0] == start and method[2] == 'decoder':
                members = _coordinated_methods(sentence, methods, index)
                relations.update((member, ('applies_to', codes)) for member in members)
                break
    return relations


def _shared_use(sentence, methods):
    """Recognize a single explicit application of a coordinated list of methods."""
    relations = {}
    for index, method in enumerate(methods[:-1]):
        if not (_LEFT_USE.search(sentence[:method[0]]) or _LIST_USE.search(sentence[:method[0]])):
            continue
        if _LEFT_NEGATION.search(sentence[:method[0]]):
            continue
        members = _coordinated_methods(sentence, methods, index)
        if len(members) > 1:
            tail = members[-1][4]
            label = _CIRCUIT_METHOD_LABEL if method[2] == 'circuit_optimization' else _METHOD_LABEL
            offset = label.match(sentence[tail:]).end() + tail
            if match := _RIGHT_ON.match(sentence, offset):
                if codes := _code_arguments(sentence, match.end()):
                    relations.update((member, ('used_with', codes)) for member in members)
    return relations


def _distance_context(view, offset, sentence):
    """Resolve a repeated subject in one short caption or candidate-code paragraph."""
    if not re.match(r'(?:The (?:actual )?distance of each\s+candidate code|Code distance)\s+was\s+computed\s+(?:by|using)\b',
                    sentence, re.I):
        return None
    prefix = re.split(r'\x00|\n[ \t\r]*\n', view[max(0, offset - 900):offset])[-1]
    families = list(_FAMILY.finditer(prefix))
    if len(families) != 1 or re.search(r'\b(?:other|different|not|instead|another)\b', prefix + sentence, re.I):
        return None
    family, = families
    before = prefix[:family.start()]
    if sentence.lower().startswith('code distance'):
        if not re.fullmatch(r'\s*\{\s*(?:small\s+)?examples\s+of\s+', before, re.I):
            return None
    elif not re.search(r'\bcandidate\s+$', before, re.I):
        return None
    return _FAMILIES[int(family.lastgroup[1:])], family.start() - len(prefix), family.end() - len(prefix)


_ML_DEFINITION = re.compile(r'\b(machine[\s-]+learning|maximum[\s-]+likelihood)\s*\(\s*ML\s*\)', re.I)


def _resolve_ml(view, rows):
    """Use the most recent explicit local expansion for a standalone ML abbreviation."""
    definitions = iter(_ML_DEFINITION.finditer(view))
    upcoming = next(definitions, None)
    name = None
    for row in rows:
        if row['kind'] != 'decoder' or view[row['start']:row['end']] != 'ML':
            continue
        while upcoming and upcoming.end() <= row['start']:
            name = 'Machine learning' if upcoming[1].lower().startswith('machine') else 'Maximum-likelihood decoding'
            upcoming = next(definitions, None)
        if name:
            row['name'] = name


def extract_algorithms(text: str) -> list[dict]:
    """Extract ordered, unverified mentions with exact half-open source coordinates.

    ``used_with`` records a textual use and ``applies_to`` an applicability claim.
    A match without a sufficiently explicit connection reports ``unknown``.
    Names and code labels are retrieval metadata. The original slice is evidence.
    """
    results = []
    view = _masked(text)
    previous_offset, previous = 0, ''
    for offset, sentence in _sentences(view):
        bound_method_start = None
        if ((continuation := _DISTANCE_BOUND_CONTINUATION.match(sentence))
                and _DISTANCE_BOUND_TARGET.search(previous)
                and not re.search(r'\x00|\n[ \t\r]*\n', view[previous_offset + len(previous):offset])):
            bound_method_start = continuation.end()
        methods = _method_candidates(sentence, bound_method_start=bound_method_start)
        shared_use = _shared_use(sentence, methods)
        examples = _example_applications(sentence, methods)
        for method in methods:
            start, end, kind, name, _ = method
            relation, codes = shared_use.get(method) or _applicability(sentence, method)
            if not relation and method in examples:
                relation, codes = examples[method]
            evidence_start = previous_offset if kind == 'distance' and start == bound_method_start else offset
            if kind == 'distance' and not relation and len(methods) == 1:
                if subject := _distance_context(view, offset, sentence):
                    relation, codes = 'used_with', [subject]
                    evidence_start = offset + subject[1]
            unique = {code: (a, b) for code, a, b in reversed(codes)}
            results.append({
                'kind': kind, 'name': name, 'start': offset + start, 'end': offset + end,
                'codes': list(reversed(unique)), 'applicability': 'stated' if relation else 'unknown',
                'code_spans': [[offset + a, offset + b] for a, b in reversed(unique.values())],
                'relation': relation, 'evidence_start': evidence_start, 'evidence_end': offset + len(sentence),
            })
        previous_offset, previous = offset, sentence
    _resolve_ml(view, results)
    return results
