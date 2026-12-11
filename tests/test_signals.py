from fractions import Fraction
import unittest

from crosslight.exercises.samples import observation
from crosslight.signals import (MomentBank, StatsError, compare_signals, diagnose, fit_differences, gains_report,
                                repeatability, scatter_report, signal_review)
from crosslight.witness import Survey


class TestSignals(unittest.TestCase):
    def test_integer_centering_survives_large_baseline_change(self):
        base=observation()
        original=Survey.load(base)
        for row in base['readings']:
            row['heads']={key:value + 10**11 for key,value in row['heads'].items()}
        before=signal_review(original)
        after=signal_review(Survey.load(base))
        for field in ('cross','variances'):
            self.assertEqual(before['stats'][field],after['stats'][field])
        self.assertNotEqual(before['stats']['means'],after['stats']['means'])
        self.assertEqual(after['pair_products'],{'AB*CD':[1,1],'AC*BD':[1,1],'AD*BC':[1,1]})

    def test_gain_correction_retains_mockup_raw_and_normalized_values(self):
        result=gains_report(Survey.load(observation()))
        channels={row['head']:row for row in result['calibration']}
        self.assertEqual(channels['D']['raw_variance'],[32,1])
        self.assertEqual(channels['D']['normalized_variance'],[2,1])
        self.assertEqual(channels['D']['gain'],4)

    def test_all_masked_and_too_few_complete_tiles_are_distinct_errors(self):
        scene=observation()
        for row in scene['readings']:
            row['clear']=False
        with self.assertRaisesRegex(StatsError,'at least six'):
            diagnose(Survey.load(scene))
        with self.assertRaisesRegex(StatsError,'no synchronous'):
            signal_review(Survey.load(scene))
        scene['readings'][3]['clear']=True
        self.assertEqual(signal_review(Survey.load(scene))['stats']['tiles'],1)

    def test_additive_banks_equal_whole_aggregation(self):
        sample=Survey.load(observation(blocks=2))
        a,b=MomentBank.empty(),MomentBank.empty()
        for tile in sample.tiles[:11]:
            a.feed(dict(tile.readings))
        for tile in sample.tiles[11:]:
            b.feed(dict(tile.readings))
        a.absorb(b)
        whole=MomentBank.from_survey(sample)
        self.assertEqual(a,whole)
        self.assertEqual(a.covariance('D','A',dict(sample.heads)),Fraction(1))

    def test_constant_bank_signals_insufficient(self):
        data=observation()
        for row in data['readings']:
            row['heads']={'A':10,'B':20,'C':30,'D':40}
        survey=Survey.load(data)
        self.assertEqual(diagnose(survey)['status'],'insufficient')
        self.assertIsNone(repeatability(survey,'D')['signal_fraction'])
        self.assertEqual(scatter_report(survey)['scatter']['AD'],[0,1])

    def test_difference_is_not_average_of_individual_variances(self):
        data=Survey.load(observation(seed=51))
        diff=fit_differences(data,'A','B')
        self.assertEqual(diff['difference_variance'],[2,1])
        self.assertEqual(diff['cross_moment'],[1,1])
        self.assertEqual(repeatability(data,'B')['signal_fraction'],[1,2])
        with self.assertRaises(StatsError):
            fit_differences(data,'A','A')

    def test_reordered_tiles_keep_comparison_deltas_zero(self):
        raw=observation(blocks=2,name='before'); shuffled={**raw,'survey':'after','readings':raw['readings'][::-1]}
        compared=compare_signals(Survey.load(raw),Survey.load(shuffled))
        self.assertTrue(all(value==[0,1] for values in compared['deltas'].values() for value in values.values()))
        self.assertEqual(set(compared['pair_product_delta']), {'AB*CD','AC*BD','AD*BC'})

    def test_sensor_zero_review_changes_mean_and_preserves_peer_moments(self):
        from crosslight.signals import band_sensitivity, channel_agreement
        sample=Survey.load(observation())
        gains=dict(sample.heads)
        base=MomentBank.from_survey(sample)
        expected=base.mean('B',gains)
        result=band_sensitivity(sample,'B',[1,-2])
        self.assertEqual(result['means'],[
            {'shift':1,'new_mean':[(expected+Fraction(1,2)).numerator,(expected+Fraction(1,2)).denominator]},
            {'shift':-2,'new_mean':[(expected-1).numerator,(expected-1).denominator]}])
        self.assertEqual(result['unchanged_cross']['AB'],[1,1])
        spread=channel_agreement(sample,'CD')
        low,high=(Fraction(*spread[field]) for field in ('min_difference','max_difference'))
        self.assertEqual(high-low,4)
        self.assertEqual(spread['tiles'],8)
