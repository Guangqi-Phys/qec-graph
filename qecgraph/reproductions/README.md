# Paper reproductions

Run the examples from the repository root with the project's Python environment.
The binding files pin the registered source version, machine release, source
spans, original TeX byte ranges, and local implementation digest. The package
names are the labels from the registered release. Inspection of the registered
text and assets surfaced no author implementation for either demonstration.

## Three-qubit repetition decoder

Spencer et al., *Quantum error correction and fault tolerance: A comprehensive
tutorial* (`2605.29137v1`), give the bit-flip syndrome table in `entry.tex` lines
645–665 and conjugate the preparation and checks by Hadamard gates on all three
qubits in lines 689–694. [Source binding](repetition3.binding.json)

```sh
python -m qecgraph.reproductions.repetition3 bit -1 -1 1
# XII
python -m qecgraph.reproductions.repetition3 phase 1 -1 -1
# IIZ
```

Pass the ideal check eigenvalues in the order `ZZI`, `ZIZ`, `IZZ` in `bit` mode,
or `XXI`, `XIX`, `IXX` in `phase` mode. The recovery assumes one ideal round of
syndrome measurement and at most one physical fault of the type associated
with that mode. The decoder returns the inferred Pauli in qubit order. All
three positive outcomes select `III`. A syndrome with product `-1` violates
the check relation and returns an error.

Each mode uses its own encoding. Two physical bit flips can produce the same
syndrome as a single bit flip, in which case applying the inferred recovery
can leave a logical `XXX`. A phase flip is invisible to the bit-flip checks.

## Seven-qubit Steane code distance

Terhal, *Quantum Error Correction for Quantum Memories* (`1302.3428v1`), gives
the binary check matrix and specifies both sets of stabilizers in `entry.tex`
lines 307–314. [Source binding](steane_distance.binding.json)

```sh
python -m qecgraph.reproductions.steane_distance
```

The script supplies the published matrix as both `HX` and `HZ` to QEC Graph's
bounded CSS checker. The checker verifies commutation and ranks over GF(2) and
enumerates the seven-qubit binary Pauli sectors. Each minimum is taken over
vectors that commute with the opposite checks and lie outside the stabilizer
row space of their own sector. The result is `n=7`, `k=1`, `dX=3`, `dZ=3`,
and `d=3`. The enumeration applies to the fixed stabilizer presentation.

## Two bounded recovery examples

The [Steane lookup](steane_lookup.binding.json) uses the ordering in Spencer
et al., `2605.29137v1`, lines 6219–6258 and 6293–6320. The first syndrome
comes from Z checks and identifies the X component. The second comes from X
checks. These conventions are specific to the tutorial's matrix.

The [tailored surface code example](tailored_surface_single_z.binding.json)
uses `1907.02554v1`, lines 88–126. A single Z fault gives exactly two
defects per affected row and column. The pairings are forced. The example
chooses a 4×4 periodic lattice and perfect measurements. It does not estimate
the threshold or implement a general matching decoder.

```python
from qecgraph.reproductions.steane_lookup import recover
from qecgraph.reproductions.tailored_surface_single_z import recover_single_z

assert recover('101', '000') == 'IIXIIII'
assert recover_single_z({(0, 0), (0, 3), (3, 0), (3, 3)}) == (3, 3)
```

Run `python -m unittest tests.unit.test_paper_reproductions -v` to check the
published examples, single faults, scope violations and implementation hashes.

## Tests

```sh
python -m unittest tests.unit.test_paper_reproductions -v
```
