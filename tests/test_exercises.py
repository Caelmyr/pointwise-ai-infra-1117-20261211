from crosslight.exercises import bench, demo, fuzz, inspect_replay, rehearse
from crosslight.exercises.samples import disturbance, observation
from crosslight.signals import StatsError, diagnose
from crosslight.witness import InputError, Survey
from tests.make import LineCase


class TestExercises(LineCase):
    def test_seeded_blocks_repeat_and_alternate_offsets(self):
        run=observation(18,3)
        self.assertEqual(run,observation(18,3))
        self.assertNotEqual(run,observation(19,3))
        self.assertEqual(len({row['tile'] for row in run['readings']}),24)

    def test_demo_signs_two_distinct_groups_and_returns_receipts(self):
        result=demo(self.path)
        self.assertEqual(result['diagnosis']['status'],'normal')
        self.assertEqual(len(result['departures']),2)
        self.assertEqual([item['probe'] for item in result['departures']],['heads-ab','heads-cd'])
        self.assertEqual(result['handoff']['groups']['AB']['departed'][0]['tile'],'A-12')

    def test_benchmark_times_committed_shifts_and_witness_throughput(self):
        results=bench(7,2)
        self.assertEqual((results['tiles'],results['departed']),(16,12))
        for key in ('peak_bytes','tiles_per_second','shift_p95_ms'):
            self.assertGreater(results[key],0)

    def test_fault_replay_retains_valid_surveys(self):
        outcome=fuzz(12,4)
        self.assertEqual(outcome['rejected'],4)
        self.assertEqual(outcome['archive']['surveys'],4)
        self.assertEqual(outcome['archive']['jobs'],0)

    def test_separate_fault_modes_have_appropriate_admission_errors(self):
        spec=observation()
        for seed,error in enumerate((InputError,StatsError,InputError,StatsError)):
            with self.subTest(seed=seed),self.assertRaises(error):
                diagnose(Survey.load(disturbance(seed,spec)))

    def test_handback_reopens_historical_reference_route(self):
        result=rehearse(self.path)
        self.assertEqual(result['original'],result['reopened'])
        self.assertEqual(result['status']['sessions'][0]['route'],'inline')
        self.assertEqual(result['audit']['matched'],['original.job-13'])

    def test_reversed_stable_run_keeps_complete_tile_support(self):
        data=inspect_replay(self.path,seed=11)['comparison']
        self.assertEqual(len(data['coverage']['joint_complete']),16)
        self.assertEqual(data['coverage']['changed'],[])
        self.assertEqual(data['deltas']['cross']['AC'],[0,1])
