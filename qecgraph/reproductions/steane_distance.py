"""Recompute the code distance of Terhal's fixed seven-qubit CSS presentation."""

import json

from qecgraph.validators.qec import check_css


CHECK_ROWS = ('0001111', '0110011', '1010101')


def compute_distance() -> dict:
    """Exhaust both Pauli sectors for the seven-qubit Steane code."""
    checks = {
        'field': 'GF(2)',
        'format': 'coordinate-ones-v1',
        'index_base': 0,
        'shape': [3, 7],
        'ones': [[row, qubit] for row, bits in enumerate(CHECK_ROWS)
                 for qubit, bit in enumerate(bits) if bit == '1'],
    }
    return check_css(checks, checks, enumerate_distance=True, max_n=7)


if __name__ == '__main__':
    print(json.dumps(compute_distance(), indent=2))
