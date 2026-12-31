from hashlib import sha256
from importlib.resources import files
from itertools import product
import json
import unittest

from qecgraph.reproductions.repetition3 import decode
from qecgraph.reproductions.steane_distance import compute_distance
from qecgraph.reproductions.steane_lookup import recover
from qecgraph.reproductions.tailored_surface_single_z import SIZE, recover_single_z, vertices


class PaperBindingTests(unittest.TestCase):
    def test_bundled_sources_match_their_review_bindings(self):
        root = files('qecgraph.reproductions')
        for binding in root.iterdir():
            if not binding.name.endswith('.binding.json'):
                continue
            with self.subTest(binding=binding.name):
                data = json.loads(binding.read_text(encoding='utf-8'))
                implementation = data['implementation']
                module = implementation['entrypoint'].split(':')[0].split('.')[-1]
                code = root.joinpath(module + '.py').read_bytes()
                self.assertEqual(sha256(code).hexdigest(), implementation['sha256'])


def syndrome_for_error(error, checks):
    return tuple(
        (-1) ** sum(a != 'I' and b != 'I' and a != b for a, b in zip(error, check, strict=True))
        for check in checks
    )


class ThreeQubitRepetitionTests(unittest.TestCase):
    def test_identifies_single_faults_from_pauli_commutation(self):
        for mode, checks, flip in (
            ('bit', ('ZZI', 'ZIZ', 'IZZ'), 'X'),
            ('phase', ('XXI', 'XIX', 'IXX'), 'Z'),
        ):
            for fault in product('I' + flip, repeat=3):
                if fault.count(flip) > 1:
                    continue
                with self.subTest(mode=mode, fault=fault):
                    recovery = decode(syndrome_for_error(fault, checks), mode=mode)
                    self.assertEqual(recovery, ''.join(fault))

    def test_two_bit_flips_can_leave_a_logical_error(self):
        fault = 'XXI'
        recovery = decode(syndrome_for_error(fault, ('ZZI', 'ZIZ', 'IZZ')), mode='bit')
        residual = ''.join('I' if a == b else 'X' for a, b in zip(fault, recovery, strict=True))
        self.assertEqual(residual, 'XXX')

    def test_bit_flip_checks_do_not_distinguish_a_phase_flip(self):
        checks = ('ZZI', 'ZIZ', 'IZZ')
        self.assertEqual(decode(syndrome_for_error('ZII', checks), mode='bit'), 'III')

    def test_rejects_inconsistent_or_invalid_input(self):
        for syndrome in ((1, 1, -1), (1, -1, 1), (-1, 1, 1), (-1, -1, -1)):
            with self.subTest(syndrome=syndrome), self.assertRaisesRegex(ValueError, 'product'):
                decode(syndrome, mode='bit')
        for syndrome in ((1, 1), (0, 1, 1), (True, 1, 1)):
            with self.subTest(syndrome=syndrome), self.assertRaisesRegex(ValueError, 'eigenvalues'):
                decode(syndrome, mode='bit')
        with self.assertRaisesRegex(ValueError, 'Mode'):
            decode((1, 1, 1), mode='unknown')


class SteaneDistanceTests(unittest.TestCase):
    def test_recovers_the_paper_parameters_by_exhaustive_enumeration(self):
        result = compute_distance()
        self.assertTrue(result['commutes'])
        self.assertEqual((result['n'], result['k']), (7, 1))
        self.assertEqual((result['rank_HX_gf2'], result['rank_HZ_gf2']), (3, 3))
        distance = result['distance']
        self.assertEqual((distance['dX'], distance['dZ'], distance['d']), (3, 3, 3))
        self.assertEqual(distance['relation'], 'exact')
        self.assertEqual(distance['vectors'], 128)


Z_CHECKS = ('ZZZIZII', 'ZZIZIZI', 'ZIZZIIZ')
X_CHECKS = tuple(check.replace('Z', 'X') for check in Z_CHECKS)


def syndrome(error, checks):
    return ''.join(
        str(sum(a != 'I' and b != 'I' and a != b
                for a, b in zip(error, check, strict=True)) % 2)
        for check in checks
    )


class SteaneLookupTests(unittest.TestCase):
    def test_published_syndrome_example(self):
        self.assertEqual(recover('101', '000'), 'IIXIIII')

    def test_identity_and_every_single_qubit_pauli(self):
        faults = ['IIIIIII']
        for qubit in range(7):
            faults.extend('I' * qubit + pauli + 'I' * (6 - qubit) for pauli in 'XYZ')
        for fault in faults:
            with self.subTest(fault=fault):
                self.assertEqual(recover(syndrome(fault, Z_CHECKS), syndrome(fault, X_CHECKS)), fault)

    def test_two_faults_can_alias_one_fault(self):
        fault = 'XXIIIII'
        recovery = recover(syndrome(fault, Z_CHECKS), syndrome(fault, X_CHECKS))
        self.assertEqual(recovery, 'IIIIIIX')

    def test_rejects_bad_syndrome(self):
        with self.assertRaisesRegex(ValueError, 'three-character binary'):
            recover('10', '000')


class SingleFaultTests(unittest.TestCase):
    def test_explicit_corner_patterns(self):
        self.assertEqual(recover_single_z({(0, 0), (0, 1), (1, 0), (1, 1)}), (0, 0))
        self.assertEqual(recover_single_z({(0, 0), (0, 3), (3, 0), (3, 3)}), (3, 3))
        self.assertIsNone(recover_single_z(set()))

    def test_restore_every_single_z_fault(self):
        for row in range(SIZE):
            for column in range(SIZE):
                error = row, column
                with self.subTest(error=error):
                    self.assertEqual(recover_single_z(vertices(error)), error)

    def test_rejects_syndrome_outside_example(self):
        for bad in (None, {(True, 0)}, {(0, 4)}, {(0, 0), (0, 2), (1, 0), (1, 2)}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                recover_single_z(bad)
