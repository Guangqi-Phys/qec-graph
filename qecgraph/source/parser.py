"""Conservative, source-preserving LaTeX structure extraction.

This module uses pylatexenc 2.10's AST and recognizes a limited set of
structural declarations without running TeX or expanding arbitrary macros.
Offsets are half-open Python Unicode character offsets in UTF-8-decoded
source.  File digests are SHA-256 of the original bytes, including CRLF/BOM.
"""
from __future__ import annotations

from .assembly import TWO_ARG as _IMPORT_DIRECTIVES
from .syntax import (
    _next_token, _opaque_group, _OpaqueDeclarationParser, _PrimitiveDefinitionParser,
)

from ..core.progress import phase

from hashlib import sha256
from pathlib import Path
import re
from typing import Any

from .. import PARSER_VERSION
from ..core.coordinates import SourceLines
from .reading import CITATION_COMMANDS as _CITATIONS
from .contracts import MacroDefinition, SourceRange

try:
    from pylatexenc import __version__ as PYLATEXENC_VERSION
    from pylatexenc.latexwalker import (
        LatexWalker, LatexWalkerEndOfStream, LatexWalkerParseError, LatexToken,
        LatexCharsNode, LatexCommentNode,
        LatexEnvironmentNode, LatexGroupNode, LatexMacroNode, LatexMathNode,
        get_default_latex_context_db,
    )
    from pylatexenc.macrospec import (
        EnvironmentSpec, LatexContextDb, MacroSpec, MacroStandardArgsParser, ParsedMacroArgs,
        ParsedVerbatimArgs,
    )
except ImportError as exc:
    raise ImportError("qecgraph's LaTeX parser requires pylatexenc==2.10") from exc


_KINDS = {
    "definition", "lemma", "theorem", "proposition", "corollary", "conjecture",
    "proof", "equation", "table", "figure", "remark", "example",
    "abstract", "algorithm", "assumption", "claim", "notation", "acknowledgments", "statement_other",
    "title", "author_block", "bib_entry",
}
_ENVIRONMENTS = {
    "definition": "definition", "defn": "definition", "dfn": "definition",
    "lemma": "lemma", "lem": "lemma", "theorem": "theorem", "thm": "theorem",
    "proposition": "proposition", "prop": "proposition", "corollary": "corollary",
    "cor": "corollary", "conjecture": "conjecture", "conj": "conjecture",
    "proof": "proof", "remark": "remark", "rem": "remark", "example": "example",
    "exmp": "example", "table": "table", "figure": "figure",
    "equation": "equation", "align": "equation", "alignat": "equation",
    "gather": "equation", "multline": "equation", "flalign": "equation",
    "displaymath": "equation",
}
_ENVIRONMENTS.update({
    'abstract': 'abstract', 'algorithm': 'algorithm', 'algorithmic': 'algorithm', 'algobox': 'algorithm',
    'assumption': 'assumption', 'claim': 'claim', 'fact': 'claim', 'observation': 'claim',
    'notation': 'notation', 'acknowledgments': 'acknowledgments', 'acknowledgements': 'acknowledgments',
})
_SECTIONS = {"part": -1, "chapter": 0, "section": 1, "subsection": 2,
             "subsubsection": 3, "paragraph": 4, "subparagraph": 5}
_COMMAND_DECLARATIONS = {"newcommand", "renewcommand", "providecommand", "DeclareRobustCommand"}
_PRIMITIVE_DEFINITIONS = {"def", "gdef", "edef", "xdef"}
_INCLUDE_DIRECTIVES = {"input", "include"} | _IMPORT_DIRECTIVES
_LEGACY_TEX_LIBRARIES = {"amssym.tex", "amstex.tex", "docstrip.tex", "epsf.tex", "psfig.tex", "tcilatex.tex"}
# A library may locally set percent to "other" to store the PostScript magic bytes.
_LITERAL_PS_MAGIC = re.compile(
    r"(?m)^\{\\catcode`\\%=12(?P<body>(?:\\global\\let\\[A-Za-z@]+=%)?"
    r"\\global\\g?def\\[A-Za-z@]+\{%[!A-Za-z]+\})\}[ \t]*$"
)
_LEGACY_LATEX_STYLE = re.compile(r"(?m)^[ \t]*\\documentstyle\b")
_ACCENT_REDEFINITION = re.compile(r"\\(?:def|gdef)\s*\\(b|c|d|H|k|r|u|v)\s*\{")
_DELIMITER_REDEFINITION = re.compile(r"\\(?:def|gdef)\s*\\(bra|ket)\s*\{\s*\\[lr]angle\s*\}")
_LEGACY_EMPTY_DASHBOX = re.compile(
    r"\\dashbox\s*\{[-.0-9]+\}\s*\([-.,0-9\s]+\)\s*(?:\[[^\]\r\n]*\]\s*)?\{(\$\$)(?=\})"
)
_LEGACY_UNCLOSED_REFERENCE_GROUP = re.compile(r"\{\\(?:ref|eqref|pageref)\{[^{}\\%\s]+\}\)")
_BIBLIOGRAPHY_PUBLICATION_GROUP = re.compile(r"\{[^\W\d_][\w .,'-]{1,100}, [12]\d{3}\)\.")
_DECLARATIONS = _COMMAND_DECLARATIONS | _PRIMITIVE_DEFINITIONS | {
    "DeclareMathOperator", "newcolumntype", "newenvironment", "renewenvironment", "newtheorem",
}
_LITERAL_ENVIRONMENTS = {
    "verbatim", "verbatim*", "Verbatim", "BVerbatim", "LVerbatim",
    "lstlisting", "minted", "comment", "filecontents", "filecontents*",
}
_LITERAL_MACROS = {"verb", "lstinline", "mintinline"}
_LINK_MACROS = {"href", "url", "nolinkurl"}
_METADATA_MACROS = {"label", "uses", "proves", "lean", "leanok", "mathlibok", "notready"}
_REFERENCE_KINDS = {
    "ref": "ref", "eqref": "eqref", "cref": "cref", "Cref": "cref",
    "autoref": "autoref", "Autoref": "autoref", "vref": "ref", "Vref": "ref",
    "pageref": "ref", "nameref": "ref", "uses": "uses", "proves": "proves",
}
_CONDITIONALS = {
    "if", "ifx", "ifnum", "ifdim", "ifcase", "ifdefined", "ifcsname",
    "iftrue", "iffalse", "ifmmode", "ifhmode", "ifvmode", "ifodd", "ifcat",
    "ifeof", "ifvoid", "ifhbox", "ifvbox", "ifinner", "ifthenelse", "ifboolexpr",
}
_CONDITIONAL_MACROS = {"ifthenelse", "ifboolexpr"}
_CONTROL_WORD = re.compile(r"\\([A-Za-z@]+)")
_END_DOCUMENT_MARKER = re.compile(r"\\end\s*\{document\}")
_ENVIRONMENT_ALIAS = re.compile(r"\\(begin|end)\s*\{([A-Za-z0-9* ._-]+)\}")
# A literal end token can follow a typeset end-of-statement symbol. Only
# recognize known decorative tokens, never skip arbitrary TeX instructions.
_DECORATED_END_ALIAS = re.compile(
    r"\\hfill\s*\$\s*\\(?:Diamond|triangle|square|Box)\s*\$\s*(?:\\vspace\*?\{\d+ex\}\s*)?\\(end)\s*\{([A-Za-z0-9* ._-]+)\}"
)
_LABELLED_ENVIRONMENT_ALIAS = re.compile(
    r"\\(begin)\s*\{([A-Za-z0-9* ._-]+)\}\s*\\label\s*\{\s*#1\s*\}"
)
_STRUCTURAL_TOKEN = re.compile(r"[\\%{}]")


_LINK_TARGET_TOKEN = re.compile(r"\\[\\{}]|[{}]")


class _CitationKeyParser(MacroStandardArgsParser):
    """Keep citation keys opaque while parsing optional notes as TeX."""

    def __init__(self, options):
        super().__init__(argspec=options)
        self.key = _OpaqueDeclarationParser("{")

    def parse_args(self, w, pos, parsing_state=None):
        options, start, length = super().parse_args(w, pos, parsing_state=parsing_state)
        key, key_start, key_length = self.key.parse_args(w, start + length, parsing_state=parsing_state)
        parsed = ParsedMacroArgs(argspec=self.argspec + "{", argnlist=options.argnlist + key.argnlist)
        return parsed, start, key_start + key_length - start


class _LinkArgsParser(MacroStandardArgsParser):
    """Read braced URLs with literal percent signs, then parse link text as TeX."""

    def __init__(self, *, with_text=False):
        super().__init__(argspec="[{{" if with_text else "{")
        self.with_text = with_text

    def parse_target(self, w, pos, parsing_state):
        args = []
        if self.with_text:
            token = _next_token(w, pos, parsing_state)
            option = None
            if token is not None and token.tok == "char" and token.arg == "[":
                option, start, length = w.get_latex_braced_group(token.pos, brace_type="[",
                                                                 parsing_state=parsing_state)
                pos = start + length
            args.append(option)

        token = _next_token(w, pos, parsing_state)
        if token is None:
            raise LatexWalkerParseError(s=w.s, pos=pos, msg="Missing link target")
        if token.tok != "brace_open":
            target, start, length = w.get_latex_expression(token.pos, strict_braces=True,
                                                           parsing_state=parsing_state)
            return [*args, target], start + length

        start = token.pos
        depth = 1
        for delimiter in _LINK_TARGET_TOKEN.finditer(w.s, start + 1):
            if delimiter[0] == "{":
                depth += 1
            elif delimiter[0] == "}":
                depth -= 1
                if depth == 0:
                    end = delimiter.end()
                    raw = w.s[start + 1:end - 1]
                    chars = w.make_node(LatexCharsNode, parsing_state=parsing_state,
                                        pos=start + 1, len=len(raw), chars=raw)
                    target = w.make_node(LatexGroupNode, parsing_state=parsing_state, pos=start,
                                         len=end - start, nodelist=[chars], delimiters=("{", "}"))
                    return [*args, target], end
        raise LatexWalkerParseError(s=w.s, pos=start, msg="Unclosed link target")

    def parse_args(self, w, pos, parsing_state=None):
        original = pos
        args, pos = self.parse_target(w, pos, parsing_state)
        if self.with_text:
            text, start, length = w.get_latex_expression(pos, strict_braces=True, parsing_state=parsing_state)
            args.append(text)
            pos = start + length
        return ParsedMacroArgs(argspec=self.argspec, argnlist=args), original, pos - original


class _InlineLiteralParser(MacroStandardArgsParser):
    def __init__(self, name):
        super().__init__(argspec="{")
        self.name = name

    def parse_args(self, w, pos, parsing_state=None):
        original = pos
        if pos < len(w.s) and w.s[pos] == "*":
            pos += 1
        if self.name == "lstinline":
            token = _next_token(w, pos, parsing_state)
            if token is not None and token.tok == "char" and token.arg == "[":
                _, pos = _opaque_group(w, token.pos, "[", "]", parsing_state)
        while pos < len(w.s) and w.s[pos] in " \t":
            pos += 1
        if pos >= len(w.s) or w.s[pos] in "\r\n":
            raise LatexWalkerParseError(s=w.s, pos=pos, msg="Missing inline verbatim delimiter")
        opening = w.s[pos]
        closing = "}" if self.name == "lstinline" and opening == "{" else opening
        end = w.s.find(closing, pos + 1)
        if end < 0 or "\n" in w.s[pos + 1:end]:
            raise LatexWalkerParseError(s=w.s, pos=pos, msg="Unclosed inline verbatim text")
        chars = w.make_node(LatexCharsNode, parsing_state=parsing_state,
                            pos=pos + 1, len=end - pos - 1, chars=w.s[pos + 1:end])
        return ParsedVerbatimArgs(chars, verbatim_delimiters=(opening, closing)), original, end + 1 - original


class _LiteralEnvironmentParser(MacroStandardArgsParser):
    """Consume an opaque environment exactly as a verbatim environment does."""

    def __init__(self, name: str):
        super().__init__(argspec="{")
        self.name = name

    def parse_args(self, w, pos, parsing_state=None):
        closing = "\\end{" + self.name + "}"
        end = w.s.find(closing, pos)
        if end < 0:
            raise LatexWalkerParseError(s=w.s, pos=pos, msg=f"Missing {closing}")
        chars = w.make_node(LatexCharsNode, parsing_state=parsing_state,
                            pos=pos, len=end - pos, chars=w.s[pos:end])
        return ParsedVerbatimArgs(chars), pos, end - pos


class _InputParser(MacroStandardArgsParser):
    """Accept both \\input{file} and the conventional \\input file.tex form."""

    def __init__(self):
        super().__init__(argspec="{")

    def parse_args(self, w, pos, parsing_state=None):
        original = pos
        while pos < len(w.s):
            if w.s[pos].isspace():
                pos += 1
            elif w.s[pos] == "%":
                newline = w.s.find("\n", pos)
                pos = len(w.s) if newline < 0 else newline + 1
            else:
                break
        if pos >= len(w.s):
            raise LatexWalkerParseError(s=w.s, pos=pos, msg="Missing input filename")
        if w.s[pos] in "{\\":
            node, start, length = w.get_latex_expression(pos, parsing_state=parsing_state,
                                                        strict_braces=True)
            return ParsedMacroArgs(argspec="{", argnlist=[node]), original, start + length - original
        end = pos
        while end < len(w.s) and not w.s[end].isspace() and w.s[end] not in "%{}\\":
            end += 1
        if end == pos:
            raise LatexWalkerParseError(s=w.s, pos=pos, msg="Invalid input filename")
        node = w.make_node(LatexCharsNode, parsing_state=parsing_state,
                           pos=pos, len=end - pos, chars=w.s[pos:end])
        return ParsedMacroArgs(argspec="{", argnlist=[node]), original, end - original


def _args(node):
    return list(getattr(getattr(node, "nodeargd", None), "argnlist", []) or [])


def _raw_arg(node, text: str) -> str:
    if node is None:
        return ""
    value = text[node.pos:node.pos + node.len]
    if isinstance(node, LatexGroupNode):
        return value[len(node.delimiters[0]):len(value) - len(node.delimiters[1])]
    return value


def _last_arg(node, text: str) -> str:
    values = [a for a in _args(node) if a is not None]
    return _raw_arg(values[-1], text) if values else ""


def _children(node):
    if isinstance(node, LatexEnvironmentNode) and node.environmentname in _LITERAL_ENVIRONMENTS:
        return []
    if isinstance(node, LatexMacroNode) and node.macroname in _DECLARATIONS | _LITERAL_MACROS:
        return []
    values = []
    values.extend(a for a in _args(node) if a is not None)
    values.extend(getattr(node, "nodelist", None) or [])
    return values


class _StructuralWalker(LatexWalker):
    """Use environment tokens at the original control word's source coordinates."""

    def __init__(self, text, aliases, **kwargs):
        super().__init__(text, **kwargs)
        self.aliases = aliases

    def get_token(self, pos, include_brace_chars=None, environments=True,
                  keep_inline_math=None, parsing_state=None, **kwargs):
        token = super().get_token(pos, include_brace_chars, environments,
                                  keep_inline_math, parsing_state, **kwargs)
        if token.tok == "mathmode_inline" and token.pos in self.aliases:
            # A primitive declaration may redefine the control symbol \(.
            return LatexToken("macro", token.arg[1:], token.pos, token.len, token.pre_space)
        if environments and token.tok == "macro" and token.pos in self.aliases:
            operation, name = self.aliases[token.pos][:2]
            if operation == "declaration":
                return LatexToken("macro", name, token.pos, token.len, token.pre_space)
            return LatexToken(operation + "_environment", name, token.pos,
                              1 + len(token.arg), token.pre_space)
        return token


class _ProjectLatexContext(LatexContextDb):
    """Avoid probing every special sequence for ordinary text characters."""

    def __init__(self):
        super().__init__()
        default = get_default_latex_context_db()
        for name in default.categories():
            self.add_context_category(name, macros=default.iter_macro_specs([name]),
                                      environments=default.iter_environment_specs([name]),
                                      specials=default.iter_specials_specs([name]))
        # Project-specific context additions supply macros and environments only.
        self._special_starts = frozenset(spec.specials_chars[0] for spec in self.iter_specials_specs()
                                         if spec.specials_chars)

    def test_for_specials(self, s, pos, parsing_state=None):
        if 0 <= pos < len(s) and s[pos] not in self._special_starts:
            return None
        return super().test_for_specials(s, pos, parsing_state)


class _StructuralConditionals:
    def __init__(self):
        self.stack = []
        self.masked = []
        self.selected = []
        self.inactive_start = None

    def uncertain(self):
        return any(value is None for value, _ in self.stack)

    def scan(self, token, pos, walker, state, bindings, *, opens):
        name = token.arg
        was_inactive = self.inactive_start is not None
        if opens:
            decidable = not was_inactive and not self.uncertain()
            decision = {"iftrue": True, "iffalse": False}.get(name) if decidable else None
            if name == "ifdefined" and not was_inactive:
                operand = _next_token(walker, pos, state)
                if operand is not None:
                    pos = operand.pos + operand.len
                    if decidable and operand.tok == "macro" and operand.arg in bindings:
                        decision = True
            elif name == "ifx" and not was_inactive:
                # The compared control tokens are read without expanding them.
                for _ in range(2):
                    operand = _next_token(walker, pos, state)
                    if operand is None:
                        break
                    pos = operand.pos + operand.len
            self.stack.append((decision, False))
            if decision is not None and not was_inactive:
                self.selected.append((token.pos, pos))
        else:
            decision, in_else = self.stack.pop()
            if name == "else":
                if in_else and decision is not None:
                    raise LatexWalkerParseError(s=walker.s, pos=token.pos, msg="Repeated conditional else")
                self.stack.append((None if decision is None else not decision, True))
        inactive = any(value is False for value, _ in self.stack)
        if was_inactive and not inactive:
            self.masked.append((self.inactive_start, pos))
            self.inactive_start = None
        elif inactive and not was_inactive:
            self.inactive_start = token.pos
        elif not inactive and decision is not None:
            self.masked.append((token.pos, pos))
        return pos


def _structural_alias(args, text):
    replacement = _raw_arg(args[4], text).strip()
    count = _raw_arg(args[2], text).strip() if args[2] is not None else "0"
    if count == "0":
        control = _CONTROL_WORD.fullmatch(replacement)
        if control and control[1] in _COMMAND_DECLARATIONS:
            return "declaration", control[1]
        if alias := _ENVIRONMENT_ALIAS.fullmatch(replacement) or _DECORATED_END_ALIAS.fullmatch(replacement):
            return alias.groups()
    if count == "1" and args[3] is None:
        if not replacement:
            return "discard", ""
        if alias := _LABELLED_ENVIRONMENT_ALIAS.fullmatch(replacement):
            return (*alias.groups(), "label")
    return None


def _scan_structure(text, inherited, context, known_conditionals, omitted, *, imports=None, exports=None):
    """Find literal environment aliases and statically decidable branch ranges."""
    walker = LatexWalker(text, latex_context=context, tolerant_parsing=False)
    state = walker.make_parsing_state()
    scopes = [(None, dict(inherited))]
    conditionals = _StructuralConditionals()
    conditional_names = known_conditionals - _CONDITIONAL_MACROS
    aliases, include_bindings = {}, {}
    pos = 0
    # Only control sequences, comments and grouping can affect this scan.
    # Argument readers still consume the original token stream.
    while (structural := _STRUCTURAL_TOKEN.search(text, pos)) is not None:
        token = _next_token(walker, structural.start(), state)
        if token is None:
            break
        pos = token.pos + token.len
        bindings = scopes[-1][1]
        name = token.arg if token.tok == "macro" else None
        opens = name in conditional_names
        if opens or (conditionals.stack and name in {"else", "fi"}):
            pos = conditionals.scan(token, pos, walker, state, bindings, opens=opens)
            continue
        if conditionals.inactive_start is not None:
            continue

        uncertain = conditionals.uncertain()
        if name in _LINK_MACROS:
            parser = context.get_macro_spec(name).args_parser
            if isinstance(parser, _LinkArgsParser):
                # Keep the visible link text in the structural token stream.
                _, pos = parser.parse_target(walker, pos, state)
                continue
        if name == "let":
            target = _next_token(walker, pos, state)
            if target is not None and target.tok == "macro":
                bindings[target.arg] = None
                value = _next_token(walker, target.pos + target.len, state)
                if value is not None and value.tok == "char" and value.arg == "=":
                    value = _next_token(walker, value.pos + value.len, state)
                pos = value.pos + value.len if value is not None else len(text)
                continue
        if (not uncertain and token.tok == "mathmode_inline" and token.arg == r"\("
                and bindings.get(token.arg) == ("control_symbol", "(")):
            aliases[token.pos] = bindings[token.arg]
            continue
        if not uncertain and (binding := bindings.get(name)):
            if binding[0] == "declaration":
                aliases[token.pos] = binding
                name = binding[1]
            elif binding[0] == "discard":
                arg = _next_token(walker, pos, state)
                if arg and arg.tok == "brace_open":
                    _, pos = _opaque_group(walker, arg.pos, "{", "}", state)
                    conditionals.masked.append((token.pos, pos))
                    omitted.append((token.pos, pos))
                continue
        if name in _DECLARATIONS | _LITERAL_MACROS | _INCLUDE_DIRECTIVES | {"newif"}:
            parser = context.get_macro_spec(name).args_parser
            arguments, start, length = parser.parse_args(walker, pos, parsing_state=state)
            args = arguments.argnlist
            if name in _COMMAND_DECLARATIONS:
                control = _CONTROL_WORD.fullmatch(_raw_arg(args[1], text).strip())
                if control:
                    target = control[1]
                    if uncertain or any(scope == ("brace_close", "{") for scope, _ in scopes):
                        bindings.pop(target, None)
                    elif name != "providecommand" or target not in bindings:
                        bindings[target] = _structural_alias(args, text) if name != "providecommand" else None
            elif name in _PRIMITIVE_DEFINITIONS:
                # A primitive definition can shadow a previously seen declaration.
                target = _next_token(walker, pos, state)
                if target is not None and target.tok == "mathmode_inline" and target.arg == r"\(":
                    # Restrict this to a delimited, two-parameter control symbol.
                    # Its arguments are scanned as source; no definition is executed.
                    params = text[target.pos + target.len:args[0].pos]
                    bindings[target.arg] = (("control_symbol", "(") if name == "def" and not uncertain
                                            and re.fullmatch(r"#1\|#2\)[A-Za-z]", params) else None)
                elif target is not None and target.tok == "macro":
                    affected = scopes if name in {"gdef", "xdef"} else scopes[-1:]
                    # Learn only a literal, parameter-free \def in a known scope.
                    # Other definitions can still shadow a previously known alias.
                    alias = None
                    if (name == "def" and not uncertain
                            and not any(scope == ("brace_close", "{") for scope, _ in scopes)
                            and not text[target.pos + target.len:args[0].pos].strip()):
                        match = _ENVIRONMENT_ALIAS.fullmatch(_raw_arg(args[0], text).strip())
                        if match:
                            alias = match.groups()
                    for _, definitions in affected:
                        definitions[target.arg] = alias
            elif name in _INCLUDE_DIRECTIVES:
                include_bindings[token.pos] = dict(bindings)
                if imports and not uncertain and len(scopes) == 1:
                    bindings.update(imports.get(token.pos, {}))
            elif name == "newif":
                custom = _CONTROL_WORD.fullmatch(_raw_arg(args[0], text).strip())
                if custom:
                    conditional_names.add(custom[1])
            pos = start + length
            continue

        operation = None
        if name in {"begin", "end"}:
            environment = walker.get_token(token.pos, parsing_state=state)
            operation, environment_name = name, environment.arg
            pos = environment.pos + environment.len
            if operation == "begin" and environment_name in _LITERAL_ENVIRONMENTS:
                parser = context.get_environment_spec(environment_name).args_parser
                _, start, length = parser.parse_args(walker, pos, parsing_state=state)
                pos = start + length
                continue
        elif not uncertain and name in bindings and bindings[name] is not None:
            aliases[token.pos] = bindings[name]
            operation, environment_name = bindings[name][:2]
        if operation == "begin":
            scopes.append((("end", environment_name), dict(bindings)))
        elif token.tok == "brace_open":
            scopes.append((("brace_close", token.arg), dict(bindings)))
        elif ((operation == "end" and scopes[-1][0] == ("end", environment_name))
              or (token.tok == "brace_close" and scopes[-1][0] == ("brace_close", "{"))):
            scopes.pop()

    if any(value is not None for value, _ in conditionals.stack):
        raise LatexWalkerParseError(s=text, pos=len(text), msg="Unclosed statically recognized conditional")
    if exports is not None and len(scopes) == 1 and not conditionals.stack:
        # Only literal structural declarations leave an included definitions file.
        # A local group, uncertain conditional or later redefinition can invalidate one.
        defined = {name: value for name, value in scopes[0][1].items()
                   if value and value != inherited.get(name)}
        opened = {v[1] for v in defined.values() if v[0] == "begin"}
        closed = {v[1] for v in defined.values() if v[0] == "end"}
        # A standalone end alias can be paired with a dynamic opener we cannot see.
        paired = opened & closed
        exports.update({k: v for k, v in defined.items() if v[0] == "control_symbol"
                        or (v[0] in {"begin", "end"} and v[1] in paired)})
    if not conditionals.masked:
        return text, aliases, include_bindings, conditionals.selected
    parts = []
    pos = 0
    for start, end in conditionals.masked:
        parts.extend((text[pos:start], re.sub(r"[^\r\n]", " ", text[start:end])))
        pos = end
    return "".join(parts) + text[pos:], aliases, include_bindings, conditionals.selected


class _ProjectParser:
    def __init__(self, entry: Path, project_root: Path, config: dict[str, Any], node_cache=None, *,
                 recover_parse_errors: bool = False, transparent_containers: bool = False,
                 allow_non_tex_entry: bool = False):
        self.node_cache = node_cache
        self.root = project_root.resolve()
        self.entry = entry.resolve()
        self.recover_parse_errors = recover_parse_errors
        self.transparent_containers = transparent_containers
        self.allow_non_tex_entry = allow_non_tex_entry
        if not self.entry.is_relative_to(self.root):
            raise ValueError("Entry file must be inside project_root")
        if self.entry.suffix.lower() != ".tex" and not self.allow_non_tex_entry:
            raise ValueError("Entry file must have a .tex suffix")
        self.config = config
        self.environment_map = dict(_ENVIRONMENTS)
        self.environment_headings: dict[str, str] = {}
        explicit = config.get("environment_map", {})
        if not isinstance(explicit, dict) or any(k not in _KINDS for k in explicit.values()):
            raise ValueError("environment_map must map environment names to supported block kinds")
        self.explicit_environments = explicit
        self.environment_map.update(explicit)
        self.macro_specs: dict[str, str] = {}
        self.packages: set[str] = set()
        self.macro_definitions: list[MacroDefinition] = []
        self.files: dict[str, dict] = {}
        self.structures: dict[str, tuple] = {}
        self.source_lines: dict[str, SourceLines] = {}
        self.discovered: set[str] = set()
        self.discovery_stack: list[str] = []
        self.emitted: set[str] = set()
        self.blocks: list[dict] = []
        self.by_key: dict[str, dict] = {}
        self.includes: list[dict] = []
        self.resources: list[dict] = []
        self.include_targets: dict[tuple[str, int], str | None] = {}
        self.diagnostics: list[dict] = []
        self.diagnostic_keys: set[tuple] = set()
        self.context = self._context()
        self._conditional_names = set(_CONDITIONALS)
        self._discovery_diagnostics: dict[str, list[tuple]] = {}
        self._final_parsed: set[str] = set()

    def relative(self, path: Path) -> str:
        return path.relative_to(self.root).as_posix()

    def span(self, path: str, start: int, end: int) -> SourceRange:
        lines = self.source_lines[path]
        return {"path": path, "char_start": start, "char_end": end,
                "line_start": lines.line_at(start),
                "line_end": lines.line_at(max(start, end - 1))}

    def node_span(self, path: str, node) -> SourceRange:
        return self.span(path, node.pos, node.pos + node.len)

    def diagnostic(self, severity: str, code: str, message: str, source=None):
        key = (code, message, source.get("path") if source else None,
               source.get("char_start") if source else None)
        if key not in self.diagnostic_keys:
            self.diagnostic_keys.add(key)
            self.diagnostics.append({"severity": severity, "code": code,
                                     "message": message, "source": source})

    def _context(self):
        context = _ProjectLatexContext()
        # braket.sty takes one braced argument (unlike physics.sty's two).
        # Source declarations override these literal package signatures.
        package_specs = ({'braket': '{', 'Braket': '{'}
                         if 'braket' in self.packages and 'physics' not in self.packages else {})
        specs = {name: MacroSpec(name, args_parser=signature)
                 for name, signature in {**package_specs, **self.macro_specs}.items()}
        for name in _SECTIONS:
            specs[name] = MacroSpec(name, args_parser="*[{" )
        for name in _REFERENCE_KINDS:
            specs[name] = MacroSpec(name, args_parser="*{")
        for name in _CITATIONS:
            specs[name] = MacroSpec(name, args_parser=_CitationKeyParser("*[["))
        for name in ("title", "author", "date", "keywords"):
            specs[name] = MacroSpec(name, args_parser="[{")
        specs['bibitem'] = MacroSpec('bibitem', args_parser=_CitationKeyParser("["))
        specs['thebibliography'] = MacroSpec('thebibliography', args_parser='{')
        for name in ("label", "lean"):
            specs[name] = MacroSpec(name, args_parser="{")
        for name in ("leanok", "mathlibok", "notready"):
            specs[name] = MacroSpec(name, args_parser="")
        for name in ("input", "include"):
            specs[name] = MacroSpec(name, args_parser=_InputParser())
        for name in _IMPORT_DIRECTIVES:
            specs[name] = MacroSpec(name, args_parser="*{{")
        specs["newtheorem"] = MacroSpec("newtheorem", args_parser=_OpaqueDeclarationParser("*{[{["))
        for name in _COMMAND_DECLARATIONS:
            specs[name] = MacroSpec(name, args_parser=_OpaqueDeclarationParser("*{[[{"))
        for name in ("newenvironment", "renewenvironment"):
            specs[name] = MacroSpec(name, args_parser=_OpaqueDeclarationParser("*{[[{{"))
        for name in _PRIMITIVE_DEFINITIONS:
            specs[name] = MacroSpec(name, args_parser=_PrimitiveDefinitionParser())
        specs["DeclareMathOperator"] = MacroSpec("DeclareMathOperator", args_parser=_OpaqueDeclarationParser("*{{"))
        specs["newcolumntype"] = MacroSpec("newcolumntype", args_parser=_OpaqueDeclarationParser("{[{"))
        for name in sorted(_LINK_MACROS):
            specs.setdefault(name, MacroSpec(name, args_parser=_LinkArgsParser(with_text=name == "href")))
        for name in ("verb", "lstinline"):
            specs[name] = MacroSpec(name, args_parser=_InlineLiteralParser(name))
        specs["mintinline"] = MacroSpec("mintinline", args_parser=_OpaqueDeclarationParser("[{{"))
        specs["includegraphics"] = MacroSpec("includegraphics", args_parser="*[{")
        specs["bibliography"] = MacroSpec("bibliography", args_parser="{")
        specs["addbibresource"] = MacroSpec("addbibresource", args_parser="[{")
        specs["includeonly"] = MacroSpec("includeonly", args_parser="{")
        specs["caption"] = MacroSpec("caption", args_parser="*[{")
        specs["graphicspath"] = MacroSpec("graphicspath", args_parser="{")
        specs["newif"] = MacroSpec("newif", args_parser="{")
        envs = []
        for name, kind in self.environment_map.items():
            variants = [name] if name.endswith("*") else [name, name + "*"]
            for variant in variants:
                if kind == "equation":
                    argspec = "{" if variant.rstrip("*") == "alignat" else ""
                    envs.append(EnvironmentSpec(variant, args_parser=argspec, is_math_mode=True))
                else:
                    envs.append(EnvironmentSpec(variant, args_parser="["))
        envs.extend(EnvironmentSpec(name, args_parser=_LiteralEnvironmentParser(name))
                    for name in sorted(_LITERAL_ENVIRONMENTS))
        context.add_context_category("qecgraph", macros=list(specs.values()),
                                     environments=envs, prepend=True)
        self._applied_context = {'environments': dict(self.environment_map),
                                 'macro_specs': dict(self.macro_specs), 'packages': sorted(self.packages)}
        return context

    def parse_nodes(self, path: str, *, final: bool = False):
        """Parse one file with the current context.

        Discovery parses run before later declarations (for example a
        ``\\renewcommand{\\H}{...}`` that removes a built-in argument) are
        known. Their failures are held back; the final parse with every
        learned declaration decides which errors are reported.
        """
        phase('Parsing LaTeX source', detail=path)
        if final:
            self._final_parsed.add(path)
            report = self.diagnostic
        else:
            def report(severity, code, message, source=None):
                self._discovery_diagnostics.setdefault(path, []).append(
                    (severity, code, message, source))
        text, aliases = self.structures[path]
        key = None
        if self.node_cache:
            # Discovery can learn declarations while still using the original walker context.
            key = self.node_cache.key(path, text, {**self._applied_context,
                                                  'conditionals': sorted(self._conditional_names),
                                                  'aliases': sorted(aliases.items())})
            cached = self.node_cache.get(key, text)
            if cached is not None:
                return cached
        def walk(source, *, tolerant=False):
            nodes, _, _ = _StructuralWalker(source, aliases, latex_context=self.context,
                                            tolerant_parsing=tolerant).get_latex_nodes()
            return nodes

        try:
            nodes = walk(text)
            if self.node_cache:
                self.node_cache.put(key, nodes)
            return nodes
        except (LatexWalkerParseError, IndexError) as exc:
            pos = max(0, min(getattr(exc, "pos", 0) or 0, len(text)))
            # An EOF/closing-token error may be caused by an earlier unclosed
            # math/group argument. Include its literal opening in the diagnostic
            # span so a preparation planner sees the actual failure site.
            contexts = getattr(exc, "open_contexts", None) or []
            start = contexts[0][1] if contexts else pos
            start = max(0, min(start, pos))
            if (isinstance(exc, LatexWalkerParseError)
                    and exc.msg == "Unexpected closing environment: 'document'"
                    and len(contexts) == 2 and contexts[0][0] == "open brace"
                    and contexts[1][0] == 'begin environment "document"'):
                if nodes := self._recover_unclosed_group(walk, text, path, start, contexts[1][1], report):
                    return nodes
            if isinstance(exc, LatexWalkerParseError) and contexts:
                if nodes := self._recover_stray_braces(walk, text, path, exc.msg, contexts, report):
                    return nodes
            report("error", "latex_parse_error", str(exc), self.span(path, start, pos))
            if final and not self.recover_parse_errors:
                return []
            try:
                nodes = walk(text, tolerant=True)
            except (LatexWalkerParseError, IndexError):
                return []
            report("warning", "latex_parse_recovered",
                   "Recovered a tolerant structural parse after the strict walker failed.",
                   self.span(path, pos, pos))
            # Only strict parses are cached: a cached tolerant tree would hide
            # the parse error from a later read with the same context.
            return nodes

    def _recover_stray_braces(self, walk, text, path, message, contexts, report):
        """Retry only when every open group at the document boundary is a known typo."""
        if message == "Unexpected closing environment: 'document'" and contexts[-1][0] == 'begin environment "document"':
            contexts = contexts[:-1]
        elif message != "Unexpected end of stream, was expecting '}'":
            return None
        if not contexts or len(contexts) > 8:
            return None
        edits = []
        for kind, start, *_ in contexts:
            if kind != "open brace":
                return None
            prefix = text[max(0, start - 32):start]
            if (_LEGACY_UNCLOSED_REFERENCE_GROUP.match(text, start)
                    and re.search(r"(?:\(see\s+Fig\.~|\bEq\.[~ ]\()\Z", prefix)):
                edits.append((start, "a parenthesized cross-reference"))
            elif (re.match(r"\{\{\\(?:em|it)\s+[A-Za-z-]+\}\s+[a-z-]+\b", text[start:start + 128])
                  and prefix.endswith(" ")):
                edits.append((start, "a complete emphasis group"))
            elif (re.search(r"[.!?]\s*\n\Z", prefix)
                  and re.match(r"\{[A-Z][a-z]+(?: [a-z]+){3,}\b", text[start:start + 128])):
                edits.append((start, "a new sentence at a line boundary"))
            elif (re.search(r"\b[a-z]+ \Z", prefix)
                  and re.match(r"\{\([a-z]+(?:\s+[a-z]+){3,}\)[.,]", text[start:start + 256])):
                edits.append((start, "a parenthesized prose aside"))
            elif (re.search(r"\b[a-z]+ (?:in|of|to|for) \Z", prefix)
                  and re.match(r"\{the(?: [a-z-]+){5,}\b", text[start:start + 128])):
                edits.append((start, "an English noun phrase in running prose"))
            elif (prefix.endswith("\n") and re.match(
                    r"\{\\(?:blue|red|green)\{[a-z]+ [a-z]+ [a-z]+ [^\r\n%]*[.,;:]\}[ \t]*\r?\n"
                    r"\\begin\{(?:eqnarray|equation|align)\*?\}", text[start:start + 1024])):
                edits.append((start, "a colored sentence before a displayed equation"))
            elif (re.match(r"\{\\(?:small|footnotesize)\s*\\begin\{thebibliography\}", text[start:start + 96])
                  and re.search(r"\\end\{thebibliography\}\s*\\end\{document\}", text[start:])):
                edits.append((start, "a terminal bibliography with a font size command"))
            elif (prefix.endswith("\n") and re.match(
                    r"\{\\vbox\{\\hrule\s+height[\d.]+pt\\hbox\{%\s*\\vrule\s+height[\d.]+ex\s+"
                    r"width[\d.]+pt\\hskip[\d.]+ex\s*\\vrule\s+width[\d.]+pt\}\\hrule\s+height[\d.]+pt\s*\}",
                    text[start:start + 256])):
                edits.append((start, "a complete end-of-proof box"))
            elif (text.startswith(r"{\begin{description}", start)
                  and re.search(r"(?m)^\\end\{description\}[ \t]*$", text[start:])):
                edits.append((start, "a complete description list"))
            else:
                return None
        view = list(text)
        for start, _ in edits:
            view[start] = " "
        try:
            nodes = walk("".join(view))
        except (LatexWalkerParseError, IndexError):
            return None
        for start, description in edits:
            report("warning", "unmatched_prose_brace",
                   f"Strict structural scan ignored an unmatched opening brace before {description}. "
                   "The original TeX is unchanged.", self.span(path, start, start + 1))
        return nodes

    def _recover_unclosed_group(self, walk, text, path, start, document_start, report):
        # Fix just the confirmed source brace in the parser's same-length view.
        # Reparse strictly and always report the defect against the original bytes.
        if (start > 0 and text[start - 1] == "("
                and _LEGACY_UNCLOSED_REFERENCE_GROUP.match(text, start)
                and _LEGACY_LATEX_STYLE.search(text, 0, document_start)):
            replacement = " "
            code = "legacy_unclosed_reference_group"
            description = "around a complete parenthesized reference"
        elif _BIBLIOGRAPHY_PUBLICATION_GROUP.match(text, start):
            replacement = "("
            code = "unclosed_bibliography_publication_group"
            description = "before a parenthesized bibliography publication detail"
        else:
            return None
        try:
            nodes = walk(text[:start] + replacement + text[start + 1:])
        except (LatexWalkerParseError, IndexError):
            return None
        if replacement == "(":
            document = next(node for node in nodes if node.pos == document_start)
            markers = [node.macroname for node in document.nodelist if node.pos < start
                       and isinstance(node, LatexMacroNode)
                       and node.macroname in {"thebibliography", "endthebibliography", "bibitem"} | _SECTIONS.keys()]
            if (markers[-1:] != ["bibitem"]
                    or next((name for name in reversed(markers) if name != "bibitem"), None)
                    != "thebibliography"):
                return None
        report("warning", code,
               f"An unclosed group {description} was recovered for structural extraction. "
               "The original TeX retains the unmatched opening brace.",
               self.span(path, start, start + 1))
        return nodes

    def resolve(self, literal: str, current: str, *, kind: str, source, relative_to_file=False):
        literal = literal.strip()
        if not literal or any(x in literal for x in ("\\", "#", "\x00")):
            self.diagnostic("warning", "dynamic_path", f"Unexpanded {kind} path: {literal!r}", source)
            return None
        name = Path(literal)
        if kind == "include" and not name.suffix:
            name = name.with_suffix(".tex")
        if kind == "include" and name.suffix.lower() not in {".tex", ".bbl"}:
            self.diagnostic("warning", "unsupported_include_type", f"Only .tex and .bbl includes are read: {literal}", source)
            return None
        if kind == "bibliography" and not name.suffix:
            name = name.with_suffix(".bib")
        candidates = [self.root / name, (self.root / current).parent / name]
        if relative_to_file or self.config.get("include_resolution") == "file_first":
            candidates.reverse()
        resolved = []
        for candidate in candidates:
            candidate = candidate.resolve()
            if candidate not in resolved:
                resolved.append(candidate)
        if any(not candidate.is_relative_to(self.root) for candidate in resolved):
            self.diagnostic("error" if kind == "include" else "warning", "path_outside_project",
                            f"Rejected {kind} path outside project_root: {literal}", source)
            return None
        expanded = []
        for candidate in resolved:
            expanded.append(candidate)
            if kind == "graphic" and not candidate.suffix:
                expanded.extend(candidate.with_suffix(ext) for ext in
                                (".pdf", ".png", ".jpg", ".jpeg", ".eps", ".svg", ".webp"))
        existing = [p for p in expanded if p.is_file()]
        if not existing:
            self._missing_resource(kind, name, literal, source)
            return None
        chosen = existing[0]
        if kind == "include" and len(existing) > 1:
            self.diagnostic("warning", "ambiguous_include_path",
                            f"Several include paths exist; selected {self.relative(chosen)}", source)
        if kind == "include" and chosen != resolved[0]:
            self.diagnostic("warning", "include_relative_fallback",
                            f"Include resolved relative to its containing file: {self.relative(chosen)}", source)
        return self.relative(chosen)

    def _missing_resource(self, kind, name, literal, source):
        content = self.files.get((source or {}).get("path"), {}).get("text", "")
        library = name.as_posix() in _LEGACY_TEX_LIBRARIES
        if name.as_posix() == "diagrams.tex":
            library = (re.search(r"(?m)^[ \t]*\\diagramstyle\[", content)
                       and re.search(r"(?m)^[ \t]*\\begin\{diagram\}", content))
        elif name.as_posix() == "txdtools.tex":
            library = re.search(r"(?m)^[ \t]*\\usepackage\{texdraw\}", content)
        if kind == "include" and library:
            self.diagnostic("warning", "legacy_tex_library_unavailable",
                            f"External TeX library {name} is absent from the source package and was not loaded.", source)
        else:
            self.diagnostic("error" if kind == "include" else "warning",
                            "missing_include" if kind == "include" else "missing_resource",
                            f"Could not resolve {kind}: {literal}", source)

    def _record_macro_definition(self, node, rel, text):
        if node.macroname not in _COMMAND_DECLARATIONS | _PRIMITIVE_DEFINITIONS | {'DeclareMathOperator'}:
            return
        literal = text[node.pos:node.pos + node.len]
        defined = re.match(r'\\[A-Za-z]+\*?\s*\{?\s*\\([A-Za-z@]+)', literal)
        if defined:
            self.macro_definitions.append({'name': defined[1], 'latex': literal,
                                           'source': self.node_span(rel, node)})

    def discover(self, path: Path, source=None, *, inherited=None):
        rel = self.relative(path)
        if rel in self.discovery_stack:
            self.diagnostic("error", "include_cycle", "Include cycle: " + " -> ".join(self.discovery_stack + [rel]), source)
            return
        if rel in self.discovered:
            self.diagnostic("warning", "duplicate_include", f"Repeated include is not expanded twice: {rel}", source)
            return
        self.discovered.add(rel)
        try:
            raw = path.read_bytes()
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            self.diagnostic("error", "unsupported_source_encoding",
                            f"Non-UTF-8 source {rel}; preserve the archive and provide an explicit encoding migration.", source)
            return
        except OSError as exc:
            self.diagnostic("error", "source_read_error", f"Cannot read UTF-8 source {rel}: {exc}", source)
            return
        self.files[rel] = {"path": rel, "sha256": sha256(raw).hexdigest(), "text": text, "encoding": "utf-8"}
        self.source_lines[rel] = SourceLines(text)
        scan_text = self._legacy_parse_view(path, rel, text)
        if path.resolve() == self.entry:
            scan_text = self._mask_after_document(rel, scan_text)
        imports, exports = {}, {}
        known = self._conditional_names.copy()
        try:
            omitted = []
            projected, aliases, include_bindings, selected = _scan_structure(
                scan_text, inherited or {}, self.context, known, omitted, exports=exports
            )
            for start, end in omitted:
                self.diagnostic("info", "discarded_macro_argument",
                                "A one-argument macro with a literal empty body discards this group.",
                                self.span(rel, start, end))
        except (LatexWalkerParseError, LatexWalkerEndOfStream, IndexError) as exc:
            pos = max(0, min(getattr(exc, "pos", 0) or 0, len(text)))
            self.diagnostic("error", "structural_scan_incomplete",
                            "Static LaTeX structure recognition failed; parsing the original token stream.",
                            self.span(rel, pos, pos))
            projected, aliases, include_bindings, selected = scan_text, {}, {}, []
        self.structures[rel] = projected, aliases
        for start, end in selected:
            self.diagnostic("warning", "conditional_branch_selected",
                            "Selected a branch using literal condition syntax and visible source declarations.",
                            self.span(rel, start, end))
        self.discovery_stack.append(rel)
        nodes = self.parse_nodes(rel)
        self._learn_preamble_arg_overrides(path, text, nodes)

        def visit(values):
            nonlocal include_bindings
            for node in values:
                if (values is nodes and imports and isinstance(node, LatexEnvironmentNode)
                        and node.environmentname == "document"):
                    # Re-scan once, applying each definition only at its include site.
                    # Later declarations still shadow it and chapters inherit it in order.
                    try:
                        view, aliases, include_bindings, _ = _scan_structure(
                            scan_text, inherited or {}, self.context, known, [], imports=imports)
                        self.structures[rel] = view, aliases
                    except (LatexWalkerParseError, LatexWalkerEndOfStream, IndexError):
                        self.diagnostic("error", "structural_scan_incomplete",
                                        "Could not resolve included preamble aliases.", self.node_span(rel, node))
                    imports.clear()
                if isinstance(node, LatexMacroNode):
                    name = node.macroname
                    self._record_macro_definition(node, rel, text)
                    if name == "newtheorem":
                        self.learn_environment(node, rel)
                        continue
                    if name in _COMMAND_DECLARATIONS:
                        self.learn_macro(node, rel)
                        continue
                    if name in {'usepackage', 'RequirePackage'}:
                        self.packages.update(part.strip() for part in _last_arg(node, text).split(','))
                    if name == "newif":
                        custom_if = _last_arg(node, text).strip().lstrip("\\")
                        if custom_if:
                            self._conditional_names.add(custom_if)
                    if name in _CONDITIONALS or name in self._conditional_names:
                        self.diagnostic("warning", "conditionals_not_evaluated",
                                        "Conditional branches are indexed syntactically; the active TeX branch is not evaluated.",
                                        self.node_span(rel, node))
                    if name in {"includeonly", "graphicspath"}:
                        self.diagnostic("warning", "tex_configuration_not_applied",
                                        f"\\{name} is preserved but not applied by this source parser.", self.node_span(rel, node))
                    if name in {"def", "gdef", "edef", "xdef", "newenvironment", "renewenvironment"}:
                        self.diagnostic("warning", "macro_expansion_not_performed",
                                        f"\\{name} is preserved; its expansion is not executed.", self.node_span(rel, node))
                    if name in _INCLUDE_DIRECTIVES:
                        literal = _last_arg(node, text)
                        span = self.node_span(rel, node)
                        if name in _IMPORT_DIRECTIVES:
                            directory, filename = _args(node)[-2:]
                            if not all(isinstance(arg, LatexGroupNode) for arg in (directory, filename)):
                                self.diagnostic("error", "invalid_import", "Expected two braced import arguments.", span)
                                continue
                            folder = _raw_arg(directory, text).strip()
                            literal = literal.strip()
                            if not literal or Path(literal).is_absolute() or Path(folder).is_absolute():
                                self.diagnostic("error", "invalid_import", "Expected a project-relative import path.", span)
                                continue
                            literal = str(Path(folder) / literal)
                        target = self.resolve(literal, rel, kind="include", source=span,
                                              relative_to_file=name.startswith("sub"))
                        self.include_targets[(rel, node.pos)] = target
                        self.includes.append({"from": rel, "to": target, "literal": literal, "source": span})
                        if target is not None:
                            declared = self.discover(self.root / target, span, inherited=include_bindings.get(node.pos))
                            if values is nodes and declared:
                                imports[node.pos] = declared
                        continue
                visit(_children(node))

        visit(nodes)
        self.discovery_stack.pop()
        return exports

    def _learn_preamble_arg_overrides(self, path, text, nodes):
        if path.resolve() != self.entry:
            return
        for node in nodes:
            if isinstance(node, LatexEnvironmentNode) and node.environmentname == "document":
                break
            if isinstance(node, LatexMacroNode) and node.macroname in {"def", "gdef"}:
                declaration = text[node.pos:node.pos + node.len].rstrip()
                match = _DELIMITER_REDEFINITION.fullmatch(declaration)
                if match is None:
                    match = _ACCENT_REDEFINITION.match(declaration)
                if match:
                    self.macro_specs[match[1]] = ""

    def _legacy_parse_view(self, path, rel, text):
        from .entry import legacy_document, literal_entry_view

        if Path(rel).name in {"psfig.tex", "epsf.tex"}:
            for marker in _LITERAL_PS_MAGIC.finditer(text):
                start, end = marker.span("body")
                text = text[:start] + text[start:end].replace("%", "!") + text[end:]
                self.diagnostic("info", "literal_percent_in_graphics_macro",
                                "Scanned percent signs as literal characters under a local graphics catcode.",
                                self.span(rel, start, end))
        if path.resolve() != self.entry:
            return text
        empty_date = re.search(
            r"(?m)^[ \t]*\\maketitle\s+(\\date)\s+\\begin\{abstract\}", text)
        if empty_date:
            start, end = empty_date.span(1)
            text = text[:start] + " " * (end - start) + text[end:]
            self.diagnostic("warning", "missing_date_argument",
                            "An empty date command immediately before the abstract has no argument.",
                            self.span(rel, start, end))
        if _LEGACY_LATEX_STYLE.search(text):
            visible = literal_entry_view(text)
            boxes = list(_LEGACY_EMPTY_DASHBOX.finditer(visible)) if _LEGACY_LATEX_STYLE.search(visible) else []
            for box in reversed(boxes):
                start, end = box.span(1)
                text = text[:start] + "  " + text[end:]
            if boxes:
                self.diagnostic("info", "legacy_empty_picture_label",
                                "Read the empty legacy picture box label as an empty argument.",
                                self.span(rel, *boxes[0].span(1)))
        dialect = legacy_document(text)
        if dialect is None:
            return text
        name, (start, end) = dialect
        self.diagnostic("info", "legacy_tex_document",
                        "Recognized a literal legacy TeX document without executing its definitions.",
                        self.span(rel, start, end))
        if name == "plain_tex":
            self._report_after_terminal(rel, text, end, text[start:end])
            return text[:start]
        return text

    def _mask_after_document(self, rel: str, text: str) -> str:
        """Blank the entry text that TeX never reads after ``\\end{document}``.

        Lengths and line breaks are kept, so every coordinate still points at
        the original bytes. Visible trailing text is reported, not dropped
        silently.
        """
        from .assembly import document_bounds

        _, body_start, end_start = document_bounds(text)
        if body_start is None or end_start is None:
            return text
        marker = _END_DOCUMENT_MARKER.match(text, end_start)
        if marker is None:
            return text
        end = marker.end()
        self._report_after_terminal(rel, text, end, marker[0])
        return text[:end] + re.sub(r"[^\r\n]", " ", text[end:])

    def _report_after_terminal(self, rel: str, text: str, end: int, command: str) -> None:
        if text[end:].strip():
            self.diagnostic("info", "text_after_end_document",
                            f"Text after {command} is not read by TeX and is excluded from the structure.",
                            self.span(rel, end, len(text)))

    def learn_environment(self, node, path):
        args = _args(node)
        if len(args) < 4:
            return
        text = self.files[path]["text"]
        name = _raw_arg(args[1], text).strip()
        heading = _raw_arg(args[3], text).strip()
        if not name or name in self.explicit_environments:
            return
        normalized = re.sub(r"[^a-z]", "", heading.lower())
        mapping = {"definition": "definition", "lemma": "lemma", "theorem": "theorem",
                   "proposition": "proposition", "corollary": "corollary", "conjecture": "conjecture",
                   "remark": "remark", "example": "example", "proof": "proof"}
        kind = mapping.get(normalized) or _ENVIRONMENTS.get(normalized) or _ENVIRONMENTS.get(name.rstrip("*"))
        if kind is None:
            for word, translated in (("定义", "definition"), ("引理", "lemma"), ("定理", "theorem"),
                                     ("命题", "proposition"), ("推论", "corollary"), ("猜想", "conjecture"),
                                     ("注", "remark"), ("例", "example")):
                if heading.startswith(word):
                    kind = translated
                    break
        if kind is None:
            kind = "statement_other"
            self.diagnostic("warning", "unclassified_theorem_environment",
                            f"Environment {name!r}, heading {heading!r}, is kept as statement_other; configure environment_map to classify it.",
                            self.node_span(path, node))
        previous = self.environment_map.get(name)
        if previous is not None and previous != kind:
            self.diagnostic("warning", "environment_redefinition",
                            f"Conflicting environment kind for {name}; using the latest declaration ({kind}).",
                            self.node_span(path, node))
        self.environment_map[name] = kind
        self.environment_headings[name] = heading

    def learn_macro(self, node, path):
        args = _args(node)
        if len(args) < 5:
            return
        text = self.files[path]["text"]
        name = _raw_arg(args[1], text).strip().lstrip("\\")
        if not re.fullmatch(r"[A-Za-z@]+", name):
            return
        # Generated bibliographies often provide zero-argument URL shims
        # that delegate to another command after changing URL catcodes.
        if name in _LINK_MACROS and node.macroname == "providecommand":
            return
        try:
            number = int(_raw_arg(args[2], text)) if args[2] is not None else 0
        except ValueError:
            return
        if not 0 <= number <= 9:
            return
        self.macro_specs[name] = ("[" + "{" * (number - 1)) if args[3] is not None and number else "{" * number

    def make_block(self, kind, path, start, end, parent_key=None, environment=None, title_tex=""):
        key = "block-" + str(len(self.blocks) + 1)
        block = {"key": key, "kind": kind, "environment": environment, "title_tex": title_tex,
                 "source": self.span(path, start, end), "latex": self.files[path]["text"][start:end],
                 "parent_key": parent_key, "labels": [], "references": [], "order": len(self.blocks)}
        self.blocks.append(block)
        self.by_key[key] = block
        return block

    def kind_of_environment(self, name):
        return self.environment_map.get(name) or self.environment_map.get(name.rstrip("*"))

    @staticmethod
    def parent(owner, sections):
        return owner if owner is not None else (sections[-1][1] if sections else None)

    def metadata(self, node, path, owner, sections):
        """Inspect an AST node; nested extracted blocks get their own metadata."""
        text = self.files[path]["text"]
        if isinstance(node, LatexCommentNode):
            return
        if isinstance(node, LatexEnvironmentNode):
            if node.environmentname in _LITERAL_ENVIRONMENTS:
                return
            if self.kind_of_environment(node.environmentname):
                self.emit_environment(node, path, owner, sections)
                return
        if isinstance(node, LatexMathNode) and node.displaytype == "display":
            self.emit_math(node, path, owner, sections)
            return
        if isinstance(node, LatexMacroNode):
            name = node.macroname
            if name in _DECLARATIONS | _LITERAL_MACROS:
                return
            if name in _INCLUDE_DIRECTIVES:
                target = self.include_targets.get((path, node.pos))
                if target in self.files:
                    self.emit_file(target, owner, sections, body=True)
                return
            block = self.by_key.get(owner)
            if name == "label" and block is not None:
                label = _last_arg(node, text).strip()
                if label and label not in block["labels"]:
                    block["labels"].append(label)
                return
            if name in set(_REFERENCE_KINDS) | _CITATIONS:
                targets = [x.strip() for x in _last_arg(node, text).split(",") if x.strip()]
                if block is not None and targets:
                    block["references"].append({"kind": "cite" if name in _CITATIONS else _REFERENCE_KINDS[name],
                                                "targets": targets, "source": self.node_span(path, node), "macro": name})
                return
            if name in {"lean", "leanok", "mathlibok", "notready"}:
                return
            if name in {"includegraphics", "bibliography", "addbibresource"}:
                kind = "graphic" if name == "includegraphics" else "bibliography"
                literals = [_last_arg(node, text)]
                if name == "bibliography":
                    literals = literals[0].split(",")
                for literal in literals:
                    span = self.node_span(path, node)
                    target = self.resolve(literal, path, kind=kind, source=span)
                    self.resources.append({"kind": kind, "literal": literal.strip(), "path": target,
                                           "source": span, "block_key": owner})
                return
            if name == "caption" and block is not None and block["kind"] in {"table", "figure", "algorithm"}:
                if not block["title_tex"]:
                    block["title_tex"] = _last_arg(node, text)
        for child in _children(node):
            self.metadata(child, path, owner, sections)

    def emit_environment(self, node, path, parent, sections):
        kind = self.kind_of_environment(node.environmentname)
        args = _args(node)
        title = ""
        if kind not in {"equation", "table", "figure"} and args and args[0] is not None:
            title = _raw_arg(args[0], self.files[path]["text"])
        block = self.make_block(kind, path, node.pos, node.pos + node.len, parent,
                                node.environmentname, title)
        block["heading"] = self.environment_headings.get(node.environmentname)
        label = self._alias_label(node, path)
        if label:
            block["labels"].append(label)
        for arg in args:
            if arg is not None:
                self.metadata(arg, path, block["key"], sections)
        self.process(node.nodelist or [], path, block["key"], list(sections), body=True)
        return block["key"]

    def _alias_label(self, node, path):
        from .reading import _group

        _, aliases = self.structures[path]
        if len(aliases.get(node.pos, ())) != 3:
            return None
        text = self.files[path]["text"]
        command = _CONTROL_WORD.match(text, node.pos)
        arg = _group(text, command.end(), node.pos + node.len)
        label = text[arg[0]:arg[1]].strip() if arg else ""
        if re.fullmatch(r"[^{}\\%\s]+", label):
            return label
        self.diagnostic("warning", "unresolved_environment_alias_label",
                        "The environment alias's label argument is not literal.", self.node_span(path, node))
        return None

    def emit_math(self, node, path, parent, sections):
        block = self.make_block("equation", path, node.pos, node.pos + node.len,
                                parent, "display_math")
        for child in node.nodelist or []:
            self.metadata(child, path, block["key"], sections)
        return block["key"]

    def emit_bibliography_entries(self, children, path, parent, sections):
        entries = [(i, child) for i, child in enumerate(children)
                   if isinstance(child, LatexMacroNode) and child.macroname == 'bibitem']
        text = self.files[path]['text']
        for index, (offset, item) in enumerate(entries):
            stop = entries[index + 1][1].pos if index + 1 < len(entries) else (
                children[-1].pos + children[-1].len)
            key = _last_arg(item, text).strip()
            block = self.make_block('bib_entry', path, item.pos, stop, parent, title_tex=key)
            block.update(source_role='bibliography', bibliography_key=key)
            last = entries[index + 1][0] if index + 1 < len(entries) else len(children)
            for child in children[offset:last]:
                self.metadata(child, path, block['key'], sections)

    def emit_section(self, node, path, owner, sections, text):
        level = _SECTIONS[node.macroname]
        while sections and sections[-1][0] >= level:
            sections.pop()
        block = self.make_block("section", path, node.pos, node.pos + node.len, self.parent(owner, sections),
                                None, _last_arg(node, text))
        block["section_level"] = level
        sections.append((level, block["key"]))
        for arg in _args(node):
            if arg is not None:
                self.metadata(arg, path, block["key"], sections)
        return block["key"]

    def extend_section_span(self, target, path, stop, text):
        block = self.by_key[target]
        source = block["source"]
        # A label following a heading belongs to that heading. Include its
        # exact source in the heading's span for reliable citation.
        if block["kind"] == "section" and source["path"] == path and source["char_end"] <= stop:
            block["source"] = self.span(path, source["char_start"], stop)
            block["latex"] = text[source["char_start"]:stop]

    def process(self, nodes, path, owner, sections, *, body=True):
        text = self.files[path]["text"]
        buffer = []
        begin = end = None
        meaningful = False
        last_anchor = self.parent(owner, sections)

        def append(node, start, stop):
            nonlocal begin, end, meaningful
            if start >= stop:
                return
            begin = start if begin is None else begin
            end = stop
            if isinstance(node, LatexCharsNode):
                meaningful = meaningful or bool(node.chars[start - node.pos:stop - node.pos].strip())
            else:
                buffer.append(node)
                if not isinstance(node, LatexCommentNode):
                    meaningful = meaningful or not (isinstance(node, LatexMacroNode) and node.macroname in _METADATA_MACROS)

        def flush():
            nonlocal buffer, begin, end, meaningful, last_anchor
            if begin is None:
                return
            target = last_anchor or self.parent(owner, sections)
            if meaningful:
                block = self.make_block("paragraph", path, begin, end, self.parent(owner, sections))
                target = block["key"]
                last_anchor = target
            elif target is not None and buffer:
                self.extend_section_span(target, path, end, text)
            for buffered in buffer:
                self.metadata(buffered, path, target, sections)
            buffer, begin, end, meaningful = [], None, None, False

        for index, node in enumerate(nodes):
            if isinstance(node, LatexMacroNode) and node.macroname in _DECLARATIONS:
                flush()
                continue
            if isinstance(node, LatexEnvironmentNode) and node.environmentname == "document":
                flush()
                self.process(node.nodelist or [], path, owner, sections, body=True)
                continue
            if isinstance(node, LatexMacroNode) and node.macroname in _INCLUDE_DIRECTIVES:
                flush()
                target = self.include_targets.get((path, node.pos))
                if target in self.files:
                    self.emit_file(target, owner, sections, body=body)
                last_anchor = self.parent(owner, sections)
                continue
            if isinstance(node, LatexMacroNode) and node.macroname in {'title', 'author'}:
                flush()
                self.make_block('title' if node.macroname == 'title' else 'author_block',
                                path, node.pos, node.pos + node.len, self.parent(owner, sections),
                                title_tex=_last_arg(node, text))
                continue
            if not body:
                # Preserve preamble in files, but do not turn declarations or
                # package metadata into mathematical paragraphs.
                if isinstance(node, LatexMacroNode) and node.macroname in {"bibliography", "addbibresource"}:
                    self.metadata(node, path, owner, sections)
                continue
            if (owner is None and isinstance(node, LatexMacroNode)
                    and node.macroname in _METADATA_MACROS and not meaningful
                    and last_anchor is not None):
                flush()
                self.metadata(node, path, last_anchor, sections)
                self.extend_section_span(last_anchor, path, node.pos + node.len, text)
                continue
            if isinstance(node, LatexMacroNode) and node.macroname in _SECTIONS:
                flush()
                last_anchor = self.emit_section(node, path, owner, sections, text)
                continue
            if isinstance(node, LatexEnvironmentNode) and node.environmentname == "thebibliography":
                flush()
                if self.kind_of_environment(node.environmentname):
                    last_anchor = self.emit_environment(node, path, self.parent(owner, sections), sections)
                    block = self.by_key[last_anchor]
                else:
                    block = self.make_block("paragraph", path, node.pos, node.pos + node.len,
                                            self.parent(owner, sections), node.environmentname)
                    last_anchor = block["key"]
                    self.metadata(node, path, last_anchor, sections)
                block["source_role"] = "bibliography"
                self.emit_bibliography_entries(node.nodelist or [], path, block['key'], sections)
                continue
            if isinstance(node, LatexMacroNode) and node.macroname == "thebibliography":
                children = nodes[index + 1:]
                markers = [child.macroname for child in children if isinstance(child, LatexMacroNode)]
                if "bibitem" in markers and not ({"endthebibliography"} | _SECTIONS.keys()) & set(markers):
                    flush()
                    stop = children[-1].pos + children[-1].len
                    block = self.make_block("paragraph", path, node.pos, stop,
                                            self.parent(owner, sections), "thebibliography")
                    block["source_role"] = "bibliography"
                    self.emit_bibliography_entries(children, path, block["key"], sections)
                    return
            if isinstance(node, LatexEnvironmentNode) and self.kind_of_environment(node.environmentname):
                flush()
                last_anchor = self.emit_environment(node, path, self.parent(owner, sections), sections)
                continue
            if (self.transparent_containers and isinstance(node, LatexEnvironmentNode)
                    and node.environmentname not in _LITERAL_ENVIRONMENTS
                    and node.environmentname != "comment"):
                flush()
                self.diagnostic("warning", "transparent_environment",
                                f"Environment {node.environmentname!r} is traversed as a transparent container.",
                                self.node_span(path, node))
                self.process(node.nodelist or [], path, owner, sections, body=body)
                last_anchor = self.parent(owner, sections)
                continue
            if isinstance(node, LatexMathNode) and node.displaytype == "display":
                flush()
                last_anchor = self.emit_math(node, path, self.parent(owner, sections), sections)
                continue
            if isinstance(node, LatexEnvironmentNode) and node.environmentname == "comment":
                continue
            if owner is not None:
                self.metadata(node, path, owner, sections)
            elif isinstance(node, LatexCharsNode):
                position = node.pos
                for match in re.finditer(r"\r?\n[\t \r]*\n", node.chars):
                    stop = node.pos + match.end()
                    append(node, position, stop)
                    flush()
                    position = stop
                append(node, position, node.pos + node.len)
            else:
                append(node, node.pos, node.pos + node.len)
        flush()

    def emit_file(self, path, owner, sections, *, body=True):
        if path in self.emitted:
            return
        self.emitted.add(path)
        nodes = self.parse_nodes(path, final=True)
        has_document = any(isinstance(node, LatexEnvironmentNode) and node.environmentname == "document"
                           for node in nodes)
        self.process(nodes, path, owner, sections, body=False if has_document else body)

    def emit_bib_resources(self):
        from .bibliography import bib_entries

        paths = {resource['path'] for resource in self.resources
                 if resource['kind'] == 'bibliography' and resource.get('path')}
        for path in sorted(paths):
            if not path.lower().endswith('.bib'):
                continue
            raw = (self.root / path).read_bytes()
            try:
                text = raw.decode('utf-8')
            except UnicodeDecodeError:
                self.diagnostic('warning', 'bibliography_encoding', f'Expected UTF-8 bibliography: {path}')
                continue
            self.files[path] = {'path': path, 'sha256': sha256(raw).hexdigest(), 'text': text, 'encoding': 'utf-8'}
            self.source_lines[path] = SourceLines(text)
            for key, start, end in bib_entries(text):
                block = self.make_block('bib_entry', path, start, end, title_tex=key)
                block.update(source_role='bibliography', bibliography_key=key)

    def run(self):
        self.discover(self.entry)
        self.context = self._context()
        entry = self.relative(self.entry)
        if entry in self.files:
            self.emit_file(entry, None, [], body=True)
            self.emit_bib_resources()
        # A file that was discovered but never re-read with the final context
        # keeps the errors from its discovery parse.
        for path, items in self._discovery_diagnostics.items():
            if path not in self._final_parsed:
                for item in items:
                    self.diagnostic(*item)
        if self.macro_specs:
            self.diagnostic("warning", "custom_macros_not_expanded",
                            "Literal environment aliases and macro argument shapes are recognized; arbitrary macro bodies are not expanded.")
        return {"entry": entry, "files": [self.files[name] for name in sorted(self.files)],
                "blocks": self.blocks, "includes": self.includes, "resources": self.resources,
                "macro_definitions": self.macro_definitions,
                "diagnostics": self.diagnostics, "parser": "pylatexenc",
                "parser_version": PYLATEXENC_VERSION, "extractor_version": PARSER_VERSION,
                "offset_convention": "UTF-8 decoded Unicode codepoints; half-open [start,end); line numbers 1-based",
                "environment_map": dict(sorted(self.environment_map.items()))}


def parse_project(entry: str | Path, project_root: str | Path | None = None,
                  config: dict | None = None, *, node_cache=None,
                  recover_parse_errors: bool = False,
                  transparent_containers: bool = False,
                  allow_non_tex_entry: bool = False) -> dict:
    """Parse a UTF-8 LaTeX project without executing it.

    ``environment_map`` in config can map custom environment names to supported
    kinds.  Includes resolve relative to ``project_root`` first, then relative
    to the containing file; ``include_resolution='file_first'`` reverses this.
    Repeated included files are represented once and diagnosed.  Unsupported
    Macro expansion and conditional execution beyond static structural cases
    are reported rather than guessed.

    ``recover_parse_errors`` retries a failed strict walk with pylatexenc's
    tolerant walker and records ``latex_parse_recovered``.  ``transparent_containers``
    traverses unrecognized, non-literal environments instead of treating their
    entire body as one opaque fragment.  Both options are opt-in for callers
    that need a partial structural view.
    """
    entry = Path(entry).expanduser().resolve()
    root = Path(project_root).expanduser().resolve() if project_root is not None else entry.parent
    if not entry.is_file():
        raise ValueError(f"LaTeX entry file does not exist: {entry}")
    return _ProjectParser(entry, root, config or {}, node_cache=node_cache,
                          recover_parse_errors=recover_parse_errors,
                          transparent_containers=transparent_containers,
                          allow_non_tex_entry=allow_non_tex_entry).run()
