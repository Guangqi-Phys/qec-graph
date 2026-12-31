"""Project the current prepared bundle into a source-bound extraction."""

from bisect import bisect_right
from functools import cached_property
from pathlib import Path

from .preparation.artifacts import SourceIndex, digest
from .preparation.contract import read_material
from .preparation.reference_syntax import group
from .source.extraction import notation_matches
from .validators import packaged_validator


SCHEMA = "qecgraph.prepared_extraction/1"
RULE_VERSION = "prepared-extract-v2"
ENTRY = "entry.tex"
METADATA = frozenset({"title", "author", "date"})
_CAPTIONS = frozenset({"caption", "captionof"})
_STATEMENTS = frozenset(
    {
        "theorem",
        "lemma",
        "proposition",
        "corollary",
        "definition",
        "assumption",
        "conjecture",
        "claim",
        "axiom",
        "remark",
        "hypothesis",
        "notation",
    }
)
_FLOATS = {
    "figure": "figure",
    "subfigure": "figure",
    "table": "table",
    "longtable": "table",
    "algorithm": "algorithm",
    "algorithmic": "algorithm",
}
_NOTATION = {
    "sq": "double_square_brackets",
    "round": "double_parentheses",
    "single": "square_brackets",
}


class PreparedSource:
    """Verify the preparation bundle and expose its canonical document."""

    def __init__(self, root: Path, *, expected_manifest_sha256=None, capture_files=False):
        manifest_file = root / "manifest.json"
        if root.is_symlink() or manifest_file.is_symlink():
            raise ValueError("Linked preparation directory or manifest")
        self.manifest_sha256 = expected_manifest_sha256 or digest(manifest_file.read_bytes())
        self.material = read_material(
            root, expected_manifest_sha256=self.manifest_sha256, capture_files=capture_files,
        )
        self.root = root.resolve()
        self.manifest = self.material["manifest"]
        self.document = self.material["document"]
        self.text = self.material["entry_tex"]

    @cached_property
    def entry_index(self):
        return SourceIndex(self.text.encode("utf-8"))

    def span(self, start, end):
        return self.entry_index.span(ENTRY, start, end, layer="prepared")


def extract_source(source: PreparedSource) -> dict:
    """Build the unified handoff using prepared syntax and no provider."""
    manifest, document = source.manifest, source.document
    result = {
        "schema": SCHEMA,
        "rule_version": RULE_VERSION,
        "input": {
            "material_sha256": source.manifest_sha256,
            "package_sha256": manifest.get("package_sha256"),
            "source_tree_sha256": manifest["source_tree_sha256"],
            "entry_sha256": manifest["artifacts"][ENTRY],
            "source_map_sha256": manifest["artifacts"].get("source-map.json"),
            "entry": ENTRY,
            "preparation_version": manifest["rule_version"],
            "status": manifest["status"],
            "stages": manifest["stages"],
            "capabilities": manifest["preparation_capabilities"],
        },
        "source": {
            "files": [{"path": ENTRY, "sha256": manifest["artifacts"][ENTRY],
                       "size_bytes": source.entry_index.byte_at(len(source.text))}],
            "units": _units(source),
            "body_range": document["body_range"],
            **{
                name: document.get(name, [])
                for name in (
                    "outline",
                    "assets",
                    "labels",
                    "citations",
                    "cross_references",
                )
            },
            "bibliography": source.material["references"],
            "coverage": source.material["coverage"],
            "diagnostics": source.material["diagnostics"],
        },
        "semantic": {},
    }
    packaged_validator("prepared-extraction").validate(result)
    return result


def _kind(node, headings):
    name = node["name"]
    if node["id"] in headings:
        return "section"
    if node["kind"] == "math":
        return "formula"
    if node["kind"] == "macro" and name in METADATA | _CAPTIONS:
        return "caption" if name in _CAPTIONS else name
    if node["kind"] != "environment" or name in {"document", "thebibliography"}:
        return None
    name = name.removesuffix("*")
    if name in _STATEMENTS:
        return "statement"
    if name in {"abstract", "proof"}:
        return name
    return "table" if "rows" in node else _FLOATS.get(name, "environment")


def _unit(source, identifier, kind, name, bounds, data):
    a, b = bounds
    return {
        "id": identifier,
        "kind": kind,
        "name": name,
        "entry_range": bounds,
        "latex": source.text[a:b],
        "data": data,
        "source_spans": [source.span(a, b)],
    }


def _node_units(source):
    headings = {row["node"]: row for row in source.document["outline"]}
    nodes = {row["id"]: row for row in source.document["nodes"]}
    for node in source.document["nodes"]:
        kind = _kind(node, headings)
        if kind is None or node["region"] == "bibliography":
            continue
        if node["region"] != "body" and kind not in METADATA:
            continue
        data = {"parent_node": node["parent"], "region": node["region"]}
        data.update({key: node[key] for key in ("arguments", "rows") if key in node})
        if kind == "section":
            data.update(headings[node["id"]])
        parent = nodes.get(node["parent"])
        bounds = _unit_range(source.text, node, parent, kind, data)
        yield _unit(
            source,
            node["id"],
            kind,
            node["name"],
            bounds,
            data,
        )


def _unit_range(text, node, parent, kind, data):
    original = node["range"]
    if kind not in METADATA | {"caption"} or node.get("arguments"):
        return original
    start, end = node["range"]
    limit = parent["range"][1] if parent else len(text)
    args = _literal_arguments(text, end, node["name"])
    if not args or args[-1][1] > limit:
        data["argument_status"] = "unresolved"
        return original
    data["arguments"] = [text[a:b] for _, _, a, b in args]
    return [start, args[-1][1]]


def _literal_arguments(text, end, name):
    """Recover only balanced literal arguments attached to a prepared macro."""
    cursor = end + (text[end : end + 1] == "*")
    args = []
    if name == "captionof":
        category = group(text, cursor)
        if category is None:
            return []
        args.append(category)
        cursor = category[1]
    if optional := group(text, cursor, "["):
        args.append(optional)
        cursor = optional[1]
    primary = group(text, cursor)
    return [*args, primary] if primary else []


def _units(source):
    units = list(_node_units(source))
    for row in source.document.get("reading_units", []):
        a, b = row["range"]
        if row["kind"] == "paragraph":
            units.append(
                _unit(source, f"reading:{a}:{b}", "paragraph", None, [a, b], {})
            )
    units.extend(_notation_units(source, units))
    return sorted(units, key=lambda row: (*row["entry_range"], row["id"]))


def excluded_ranges(document):
    """Ranges to omit from literal candidate detection and semantic evidence."""
    marked = [
        tuple(r)
        for key in ("inactive_ranges", "conditional_ranges")
        for r in document.get(key, [])
    ]
    marked.extend(
        tuple(n["range"])
        for n in document["nodes"]
        if n["kind"] in {"comment", "opaque"} or n["region"] == "bibliography"
    )
    merged: list[tuple[int, int]] = []
    for a, b in sorted(marked):
        if merged and a <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(b, merged[-1][1]))
        else:
            merged.append((a, b))
    return merged


def _notation_units(source, units):
    blocked = excluded_ranges(source.document)
    starts = [a for a, _ in blocked]
    seen = set()
    for unit in units:
        if unit["kind"] not in {"paragraph", "formula", "statement", "table"}:
            continue
        text = unit["latex"]
        if not any(token in text for token in ("[", "((", r"\llbracket")):
            continue
        for match in notation_matches(text):
            a = unit["entry_range"][0] + match.start()
            b = unit["entry_range"][0] + match.end()
            index = bisect_right(starts, b - 1) - 1
            if (a, b) in seen or (index >= 0 and blocked[index][1] > a):
                continue
            seen.add((a, b))
            form = match.lastgroup
            values = [token.strip() for token in match[form].split(",")]
            yield _unit(
                source,
                f"notation:{a}:{b}",
                "code_parameters_mention",
                None,
                [a, b],
                {
                    "status": "candidate",
                    "notation": _NOTATION[form],
                    "values": [
                        int(value) if value.isdecimal() else value for value in values
                    ],
                },
            )
