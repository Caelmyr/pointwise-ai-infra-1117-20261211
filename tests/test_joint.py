from fractions import Fraction
import unittest

from crosslight.signals import MomentBank, diagnose
from crosslight.witness import Survey
from crosslight.exercises.samples import joint_witness


def bank(document):
    return MomentBank.from_survey(Survey.load(document))


def variances(document):
    stats = bank(document).summary({'A': 1, 'B': 1, 'C': 1, 'D': 1})
    return {head: Fraction(*value) for head, value in stats['variances'].items()}


class TestGroupDiagnosis(unittest.TestCase):
    def test_shared_amplitude_change_is_a_batch_change_not_a_fault(self):
        # The same witness shape with a much stronger common fluctuation: every
        # head follows the batch, and no group may be held.
        for common in (2, 5, 12, 40):
            report = diagnose(Survey.load(joint_witness(common=common)))
            with self.subTest(common=common):
                self.assertEqual(report['status'], 'normal')
                self.assertEqual(report['scope'], 'batch')
                self.assertEqual(report['heads_on_hold'], [])

    def test_equal_marginals_with_extra_pair_joint_variation_is_isolated(self):
        # AB carries a pair component while every per-head mean and variance
        # stays level with the other heads.  Single-head summaries see nothing.
        fault = joint_witness('AB', 9, noise=10, common=5, compensate=True, rows=32)
        baseline = joint_witness(noise=10, common=5, rows=32)
        # Rounding to integer readings leaves a 1-2 unit gap, far below any
        # review threshold, so the per-head variance still looks ordinary.
        for head, peer in (('A', 'C'), ('B', 'D')):
            self.assertLess(abs(variances(fault)[head] - variances(fault)[peer]), 5)
        self.assertLess(abs(variances(fault)['A'] - variances(baseline)['A']), 7)
        report = diagnose(Survey.load(fault))
        self.assertEqual(report['scope'], 'group')
        self.assertEqual(report['group'], 'AB')
        self.assertEqual(report['heads_on_hold'], ['A', 'B'])
        self.assertGreater(report['contrasts']['AB']['z'], report['evidence']['z_limit'])
        self.assertEqual(diagnose(Survey.load(baseline))['status'], 'normal')

    def test_joint_statistics_separate_a_fault_that_marginals_hide(self):
        baseline = bank(joint_witness(noise=10, common=5, rows=32)).summary(dict.fromkeys('ABCD', 1))
        fault = bank(joint_witness('AB', 9, noise=10, common=5, compensate=True, rows=32)).summary(
            dict.fromkeys('ABCD', 1))
        # Per-head variances move by well under the review threshold the old
        # dispersion check used, yet the pair covariance almost doubles.
        for head in 'ABCD':
            change = abs(Fraction(*fault['variances'][head]) - Fraction(*baseline['variances'][head]))
            self.assertLess(change, Fraction(*baseline['variances'][head]))
        before = Fraction(*baseline['cross']['AB'])
        after = Fraction(*fault['cross']['AB'])
        self.assertGreater(after, 2 * before)
        # The rejecting pair is not the registered isolated pair.
        self.assertEqual(fault['cross']['CD'], baseline['cross']['CD'])

    def test_registered_isolated_pair_carrying_the_fault_is_insufficient(self):
        report = diagnose(Survey.load(joint_witness('CD', 9, noise=10, common=5, compensate=True, rows=32)))
        self.assertEqual(report['status'], 'insufficient')
        self.assertIn('registered isolated pair', report['reason'])
        self.assertEqual(report['heads_on_hold'], list('ABCD'))

    def test_unregistered_isolated_pair_cannot_clear_or_hold_a_group(self):
        report = diagnose(Survey.load(joint_witness('AB', 9, noise=10, common=5, compensate=True,
                                                    rows=32, isolated=('A', 'C'))))
        self.assertEqual(report['status'], 'insufficient')
        self.assertIn('not a registered group', report['reason'])
        self.assertEqual(report['heads_on_hold'], list('ABCD'))

    def test_unexplained_joint_pattern_is_insufficient_not_guessed(self):
        # Both pairs with extra, unequal pair components cannot be explained by
        # "at most one pair" of the hardware assumption.
        both = joint_witness('AB', 9, noise=10, common=5, compensate=True, rows=32)
        for row in both['readings']:
            row['heads']['C'] = row['heads']['C'] + (row['heads']['A'] - row['heads']['B']) * 2
            row['heads']['D'] = row['heads']['D'] + (row['heads']['A'] - row['heads']['B']) * 2
        report = diagnose(Survey.load(both))
        self.assertEqual(report['status'], 'insufficient')
        self.assertEqual(report['heads_on_hold'], list('ABCD'))

    def test_clean_witness_holds_nothing_and_reports_evidence(self):
        report = diagnose(Survey.load(joint_witness()))
        self.assertEqual(report['heads_on_hold'], [])
        self.assertEqual(report['evidence']['tiles'], 16)
        self.assertEqual(report['evidence']['cross_spread'], [0, 1])
        self.assertEqual(report['evidence']['registered_isolated_pair'], ['C', 'D'])

    def test_degenerate_witness_is_insufficient(self):
        flat = joint_witness()
        for row in flat['readings']:
            row['heads'] = {'A': 10, 'B': 20, 'C': 30, 'D': 40}
        report = diagnose(Survey.load(flat))
        self.assertEqual(report['status'], 'insufficient')
        self.assertEqual(report['heads_on_hold'], list('ABCD'))
        self.assertIn('zero', report['detail'])
