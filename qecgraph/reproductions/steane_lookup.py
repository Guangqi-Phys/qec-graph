"""Fixed Steane-code Pauli recovery with ideal syndromes and at most one fault.

Spencer et al., 2605.29137v1, Examples 1–3 of the decoding discussion.
Registered entry.tex lines 6210–6258 and 6292–6342. SHA-256
ffffc210d4b8b8b2c809e73f10517b6965bdc2056dbfa31fc54c10970da74937.
"""

CHECK_ROWS = ('1110100', '1101010', '1011001')
SYNDROME_TO_QUBIT = {
    ''.join(column): index
    for index, column in enumerate(zip(*CHECK_ROWS, strict=True))
}


def recover(x_syndrome: str, z_syndrome: str) -> str:
    """Return the recovery Pauli in qubit order, ignoring global phase."""
    paulis = ['I'] * 7
    for syndrome, pauli in ((x_syndrome, 'X'), (z_syndrome, 'Z')):
        if syndrome == '000':
            continue
        if not isinstance(syndrome, str) or syndrome not in SYNDROME_TO_QUBIT:
            raise ValueError('Syndrome must be a three-character binary string')
        qubit = SYNDROME_TO_QUBIT[syndrome]
        paulis[qubit] = pauli if paulis[qubit] == 'I' else 'Y'
    return ''.join(paulis)
