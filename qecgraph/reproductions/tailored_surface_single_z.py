"""Single-fault check for the tailored surface code under ideal pure dephasing.

Registered 1907.02554v1, source version ending 248b30, entry.tex lines 88–126,
defines face qubits and row/column pairing of defects to bound a Z error.
On a 4-by-4 periodic grid, a single face has exactly two defects per
affected row and column, so each matching step is forced. This test covers
only that regime. It does not reproduce finite-bias or threshold runs.
"""
from collections import defaultdict


SIZE = 4


def vertices(face):
    row, column = face
    return {(row, column), (row, (column + 1) % SIZE),
            ((row + 1) % SIZE, column), ((row + 1) % SIZE, (column + 1) % SIZE)}


def paired_edges(defects, axis):
    groups = defaultdict(list)
    for vertex in sorted(defects):
        groups[vertex[axis]].append(vertex)
    if len(groups) != 2 or any(len(group) != 2 for group in groups.values()):
        raise ValueError("Expected two defects on each of exactly two affected lines")
    return {tuple(group) for group in groups.values()}


def recover_single_z(defects):
    """Return the face on which to apply Z, or None for an empty syndrome."""
    if not isinstance(defects, (set, frozenset)) or any(
        not isinstance(site, tuple) or len(site) != 2 or any(type(v) is not int or not 0 <= v < SIZE for v in site)
        for site in defects
    ):
        raise ValueError('Expected a set of integer vertex coordinates on the 4-by-4 torus')
    if not defects:
        return None
    horizontal = paired_edges(defects, axis=0)
    vertical = paired_edges(defects, axis=1)
    for row in range(SIZE):
        for column in range(SIZE):
            face = row, column
            corners = vertices(face)
            if horizontal == paired_edges(corners, axis=0) and vertical == paired_edges(corners, axis=1):
                return face
    raise ValueError("Matched defects do not bound one face")
