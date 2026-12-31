"""Decode one ideal syndrome measurement on a fixed three-qubit repetition code."""

import argparse


# Measurement order is ZZI, ZIZ, IZZ for bit flips and XXI, XIX, IXX for phase flips.
ERROR_QUBITS = {
    (1, 1, 1): None,
    (-1, -1, 1): 0,
    (-1, 1, -1): 1,
    (1, -1, -1): 2,
}
PAULI_BY_MODE = {'bit': 'X', 'phase': 'Z'}


def decode(syndrome: tuple[int, int, int], *, mode: str) -> str:
    """Return the recovery Pauli in qubit order, assuming at most one flip."""
    if not isinstance(mode, str) or mode not in PAULI_BY_MODE:
        raise ValueError('Mode must be bit or phase')
    if not isinstance(syndrome, tuple) or len(syndrome) != 3 or any(
        type(value) is not int or value not in (-1, 1) for value in syndrome
    ):
        raise ValueError('Syndrome must contain three eigenvalues from {-1, +1}')
    if syndrome not in ERROR_QUBITS:
        raise ValueError('Syndrome product must be +1 for ideal measurements')
    qubit = ERROR_QUBITS[syndrome]
    if qubit is None:
        return 'III'
    recovery = ['I', 'I', 'I']
    recovery[qubit] = PAULI_BY_MODE[mode]
    return ''.join(recovery)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=tuple(PAULI_BY_MODE))
    parser.add_argument('syndrome', type=int, nargs=3, metavar='EIGENVALUE')
    args = parser.parse_args()
    try:
        recovery = decode(tuple(args.syndrome), mode=args.mode)
    except ValueError as error:
        parser.error(str(error))
    print(recovery)


if __name__ == '__main__':
    main()
