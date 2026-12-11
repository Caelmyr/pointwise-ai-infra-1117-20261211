import unittest
from crosslight.evidence import (EvidenceError, Reading, authorize, canonical_band_envelope, classify_receipts,
                                 inspect, paired_bands, sheet_summary, trace_departure, upcoming_requirements)
from crosslight.exercises.samples import arrival, measure
from crosslight.witness import InputError


class TestEvidence(unittest.TestCase):
    def setUp(self):
        self.job=arrival('day','tile','AB')
        self.session={'session':'day','route':'inline'}
        self.direct=measure(self.job,'inline')
        self.reference=measure(self.job,'reference','alternative')

    def test_measurement_must_match_job_original_and_session(self):
        for change in ({'job':'other'}, {'tile':'other'}, {'session':'other'}):
            scan=Reading.load({**self.direct,**change})
            with self.subTest(change=change), self.assertRaisesRegex(EvidenceError,'reserved item'):
                authorize(self.job,self.session,scan)

    def test_preflight_flags_unqualified_bands_and_probe(self):
        badly={**self.direct,'scan':'badly','values':[20,9000]}
        report=inspect(self.job,self.session,[self.reference,self.direct,badly])
        self.assertEqual([part['applicable'] for part in report['readings']],[False,True,False])
        self.assertEqual(report['expected_probe'],'heads-ab')
        self.assertIn('outside',report['readings'][2]['note'])
        self.assertEqual(report['readings'][1]['spread'],200)

    def test_trace_keeps_unconsumed_reference_record(self):
        receipt={**self.job,'scan':self.direct['scan'],'route':'inline','probe':'heads-ab'}
        review=trace_departure(receipt,[self.direct,self.reference])
        self.assertTrue(review['verified'])
        self.assertEqual(review['unconsumed'],[self.reference['scan']])
        self.assertFalse(trace_departure(receipt,[self.reference])['verified'])

    def test_manual_review_partitions_unexpected_and_duplicate_probes(self):
        a={**self.job,'scan':'head','probe':'heads-ab','route':'inline'}
        b={**self.job,'job':'two','scan':'another','probe':'heads-cd','route':'reference'}
        c={**self.job,'job':'three','scan':'head','probe':'heads-ab','route':'inline'}
        self.assertEqual(classify_receipts([a,b,c]),{'matched':[self.job['job']],
                         'unexpected_probe':['two'],'duplicates':['three']})

    def test_paired_bands_refuse_a_foreign_original(self):
        after={**self.reference,'values':[3030,3100]}
        comparison=paired_bands(self.direct,after)
        self.assertTrue(comparison['distinct_probes'])
        self.assertEqual(comparison['change'],[30,-100])
        with self.assertRaisesRegex(ValueError,'same job'):
            paired_bands(self.direct,{**after,'tile':'substituted'})

    def test_sheet_retains_competing_probes_but_rejects_conflicts(self):
        probes=sheet_summary([self.direct,self.reference,self.direct])
        self.assertEqual(probes['scans'],2)
        self.assertEqual(probes['items'],1)
        self.assertEqual(probes['multiple_probes'][0]['probes'],['heads-ab','reference'])
        with self.assertRaisesRegex(ValueError,'conflicting identity'):
            sheet_summary([self.direct,{**self.direct,'values':[3100,3200]}])
        self.assertEqual(canonical_band_envelope([self.direct])[0]['upper'],[3000,3200])

    def test_input_band_types_and_pending_proof_requirements(self):
        for values in ([],[True,3200],[3000,10001]):
            with self.subTest(values=values), self.assertRaises(InputError):
                Reading.load({**self.direct,'values':values})
        self.assertEqual(upcoming_requirements([self.job],'reference'), {'reference':[{'job':'day.tile','tile':'tile'}]})
