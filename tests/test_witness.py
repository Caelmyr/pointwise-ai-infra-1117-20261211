import unittest

from crosslight.exercises.samples import observation
from crosslight.witness import (InputError, Survey, compare_coverage, coverage, decode_document, range_check, trace_tile)


class TestWitness(unittest.TestCase):
    def test_complete_case_mask_keeps_heads_on_same_tiles(self):
        raw = observation()
        first = raw['readings'][0]
        raw['readings'] = [dict(first,clear=False), {'tile':'partial','heads':{'A':30,'D':41},'clear':True}, *raw['readings'][1:]]
        evidence = coverage(Survey.load(raw))
        self.assertEqual(evidence['masked'], [first['tile']])
        self.assertEqual(evidence['missing'], {'B':['partial'],'C':['partial']})
        self.assertEqual(evidence['complete'], [row['tile'] for row in raw['readings'][2:]])
        self.assertEqual((evidence['received'],evidence['unique']), (9,9))

    def test_retry_deduplicates_exact_tile_and_keeps_order(self):
        raw = observation()
        expected = Survey.load(raw)
        raw['readings'] = [*reversed(raw['readings']),raw['readings'][2]]
        actual = Survey.load(raw)
        self.assertEqual((expected.tiles,actual.received), (actual.tiles,9))
        self.assertEqual(expected.as_document(),actual.as_document())

    def test_conflicting_duplicate_has_source_name(self):
        raw = observation()
        row = raw['readings'][0]
        raw['readings'].append({**row,'clear':False})
        with self.assertRaisesRegex(InputError,row['tile']+' has conflicting'):
            Survey.load(raw)

    def test_json_and_types_protect_calibration_inputs(self):
        for raw in (b'{"g":1,"g":2}',b'{"g":NaN}',b'\xff'):
            with self.subTest(raw=raw), self.assertRaises(InputError):
                decode_document(raw)
        for bad in (True,0,-1,'2',8193):
            scene = observation()
            scene['gains']['A'] = bad
            with self.subTest(bad=bad), self.assertRaisesRegex(InputError,'A must be'):
                Survey.load(scene)

    def test_coverage_diff_tracks_removed_and_joint_complete(self):
        before=observation(name='before')
        after=observation(name='after')
        removed=after['readings'].pop()['tile']
        first=after['readings'][0]
        first['clear']=False
        after['readings'].append({'tile':'new','heads':{},'clear':True})
        result=compare_coverage(Survey.load(before),Survey.load(after))
        self.assertEqual(result['removed'],[removed])
        self.assertEqual(result['added'],['new'])
        self.assertEqual(result['changed'],[first['tile']])
        self.assertEqual(len(result['joint_complete']),6)

    def test_witness_trace_and_exact_raw_range(self):
        scene=observation()
        scene['readings'].append({'tile':'partial','clear':True,'heads':{'C':9999}})
        survey=Survey.load(scene)
        self.assertEqual(trace_tile(survey,'partial')['missing'],['A','B','D'])
        ranges={row['head']:row for row in range_check(survey)}
        self.assertEqual((ranges['C']['max'],ranges['C']['count']), (9999,9))
        with self.assertRaisesRegex(InputError,'not observed'):
            trace_tile(survey,'missing')
