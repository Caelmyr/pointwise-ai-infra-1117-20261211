import unittest

from crosslight.console import Station
from crosslight.evidence import EvidenceError
from crosslight.exercises.samples import joint_witness
from crosslight.ledger import Conflict
from tests.make import LineCase


CANDIDATES = [{'tile': 'A1', 'group': 'AB'}, {'tile': 'C1', 'group': 'CD'},
              {'tile': 'C2', 'group': 'CD'}, {'tile': 'C3', 'group': 'CD'}]


class TestDispatchPolicy(LineCase):
    def faulty(self, name='batch'):
        # AB is the held pair; CD is the group the site can still clear directly.
        self.station.diagnose(joint_witness('AB', 9, noise=10, common=5, compensate=True, rows=32,
                                            name=name))
        return name

    def test_both_site_strategies_are_real_and_state_their_tradeoff(self):
        survey = self.faulty()
        outcomes = {}
        for strategy in ('throughput', 'isolation'):
            path = self.directory / f'{strategy}.db'
            station = Station(path)
            station.diagnose(joint_witness('AB', 9, noise=10, common=5, compensate=True, rows=32,
                                           name=survey))
            result = station.dispatch({'session': strategy, 'survey': survey, 'strategy': strategy,
                                       'arrivals': CANDIDATES})
            outcomes[strategy] = result
            self.assertEqual(result['decision']['strategy'], strategy)
            self.assertEqual(result['decision']['cleared_groups'], ['CD'])
            self.assertEqual(result['decision']['held_groups'], ['AB'])
        self.assertEqual(outcomes['throughput']['assignment']['route'], 'inline')
        self.assertEqual(outcomes['throughput']['decision']['reason'],
                         'cleared group fills more than a reference shift could carry')
        self.assertEqual(outcomes['isolation']['assignment']['route'], 'reference')
        # The consequences differ in what the roster can accept.
        throughput = {row['tile']: row['status'] for row in outcomes['throughput']['intake']['arrivals']}
        isolation = {row['tile']: row['status'] for row in outcomes['isolation']['intake']['arrivals']}
        self.assertEqual(throughput, {'A1': 'awaiting-rescan', 'C1': 'accepted',
                                      'C2': 'accepted', 'C3': 'accepted'})
        self.assertEqual(isolation, {'A1': 'accepted', 'C1': 'accepted',
                                     'C2': 'deferred-capacity', 'C3': 'deferred-capacity'})

    def test_dispatch_with_only_cleared_candidates_opens_the_direct_gate(self):
        survey = self.faulty()
        result = self.station.dispatch({'session': 'day', 'survey': survey,
                                       'arrivals': [{'tile': 'C1', 'group': 'CD'}]})
        self.assertEqual(result['assignment']['route'], 'inline')
        self.assertEqual(result['intake']['arrivals'][0]['status'], 'accepted')

    def test_repeat_dispatch_on_an_open_shift_follows_the_open_gate(self):
        survey = self.faulty()
        first = self.station.dispatch({'session': 'day', 'survey': survey, 'strategy': 'throughput',
                                       'arrivals': CANDIDATES})
        second = self.station.dispatch({'session': 'day', 'survey': survey, 'strategy': 'isolation',
                                        'arrivals': CANDIDATES})
        self.assertEqual(first['assignment']['route'], second['assignment']['route'])
        self.assertTrue(second['assignment']['reused'])
        self.assertEqual(second['intake'], {**first['intake']})

    def test_unknown_strategy_is_rejected(self):
        from crosslight.workpieces import dispatch_form
        with self.assertRaisesRegex(ValueError, 'strategy must be'):
            dispatch_form({'session': 'day', 'survey': 'batch', 'strategy': 'fastest', 'arrivals': CANDIDATES})
        self.assertEqual(dispatch_form({'session': 'day', 'survey': 'batch', 'arrivals': CANDIDATES})['strategy'],
                         'throughput')


class TestRosterAmendment(LineCase):
    def reference_shift(self):
        self.station.diagnose(joint_witness('AB', 9, noise=10, common=5, compensate=True, rows=32,
                                            name='batch'))
        return self.station.plan({'session': 'day', 'survey': 'batch', 'route': 'reference'})

    def job(self, tile, group):
        return {'job': f'day.{tile}', 'session': 'day', 'tile': tile, 'group': group}

    def scan(self, tile, nonce='ref'):
        return {'scan': f'day.{tile}.{nonce}', 'job': f'day.{tile}', 'session': 'day',
                'tile': tile, 'probe': 'reference', 'values': [3000, 3200]}

    def test_withdraw_and_substitute_keeps_capacity_and_releases_substitute(self):
        self.reference_shift()
        a1 = self.station.queue(self.job('A1', 'AB'))
        c1 = self.station.queue(self.job('C1', 'CD'))
        a1_scan = self.station.read_scan(self.scan('A1'))
        c1_scan = self.station.read_scan(self.scan('C1'))
        self.assertTrue(self.station.out(a1['job'], a1_scan['scan'])['departed'])
        self.assertEqual(self.station.session('day')['remaining'], 0)

        # Corrections keep shift, diagnosis and path; the substitute takes the
        # withdrawn item's slot because it meets the same gate conditions.
        corrected = self.station.amend({'session': 'day', 'remove': ['day.C1'],
                                        'add': [{'job': 'day.C2', 'tile': 'C2', 'group': 'CD'}]})
        self.assertEqual((corrected['removed'], corrected['added']), (['day.C1'], ['day.C2']))
        self.assertEqual(corrected['remaining'], 0)
        self.assertEqual(corrected['departed'], 1)
        self.assertEqual(corrected['withdrawn'], ['day.C1'])
        with self.assertRaisesRegex(EvidenceError, 'withdrawn'):
            self.station.out(c1['job'], c1_scan['scan'])
        self.assertEqual([row['scan'] for row in self.station.scan_audit('day.C1')['readings']],
                         [c1_scan['scan']])

        c2 = self.station.queue(self.job('C2', 'CD'))
        c2_scan = self.station.read_scan(self.scan('C2'))
        receipt = self.station.out(c2['job'], c2_scan['scan'])
        self.assertTrue(receipt['departed'])
        # The departed original still occupies its original slot and receipt.
        history = self.station.receipt('day.A1')
        self.assertEqual((history['scan'], history['route']), ('day.A1.ref', 'reference'))
        self.assertEqual(history['diagnosis']['group'], 'AB')
        self.assertEqual(history['diagnosis']['heads_on_hold'], ['A', 'B'])
        self.assertEqual(self.station.session('day')['departed'], 2)
        self.assertEqual(self.station.session('day')['withdrawn'], ['day.C1'])

    def test_correction_cannot_break_gate_conditions_or_capacity(self):
        self.reference_shift()
        self.station.queue(self.job('A1', 'AB'))
        self.station.queue(self.job('C1', 'CD'))
        with self.assertRaisesRegex(Conflict, 'remaining pass slots'):
            self.station.amend({'session': 'day', 'remove': [],
                                'add': [{'job': 'day.C3', 'tile': 'C3', 'group': 'CD'}]})
        with self.assertRaisesRegex(Conflict, 'already used'):
            self.station.amend({'session': 'day', 'remove': ['day.C1'],
                                'add': [{'job': 'day.C1', 'tile': 'C1b', 'group': 'CD'}]})
        self.assertEqual(self.station.verify()['jobs'], 2)

    def test_direct_gate_correction_only_admits_the_cleared_group(self):
        self.station.diagnose(joint_witness('AB', 9, noise=10, common=5, compensate=True, rows=32,
                                            name='batch'))
        self.station.plan({'session': 'direct', 'survey': 'batch', 'route': 'inline'})
        self.station.queue({'job': 'direct.C1', 'session': 'direct', 'tile': 'C1', 'group': 'CD'})
        with self.assertRaisesRegex(Conflict, 'does not meet the open gate'):
            self.station.amend({'session': 'direct', 'remove': [],
                                'add': [{'job': 'direct.A2', 'tile': 'A2', 'group': 'AB'}]})
        self.assertEqual(self.station.verify()['jobs'], 1)

    def test_departed_item_cannot_be_withdrawn_but_its_receipt_survives(self):
        self.reference_shift()
        a1 = self.station.queue(self.job('A1', 'AB'))
        c1 = self.station.queue(self.job('C1', 'CD'))
        a1_scan = self.station.read_scan(self.scan('A1'))
        a1_receipt = self.station.out(a1['job'], a1_scan['scan'])
        with self.assertRaisesRegex(Conflict, 'still occupies its original slot'):
            self.station.amend({'session': 'day', 'remove': ['day.A1'], 'add': []})
        # Withdrawing the waiting item instead is legal and keeps A1's receipt.
        result = self.station.amend({'session': 'day', 'remove': ['day.C1'], 'add': []})
        self.assertEqual(result['withdrawn'], ['day.C1'])
        self.assertEqual(self.station.receipt('day.A1'), a1_receipt)

    def test_closed_shift_refuses_corrections(self):
        self.reference_shift()
        self.station.queue(self.job('A1', 'AB'))
        self.station.close('day')
        with self.assertRaisesRegex(Conflict, 'closed'):
            self.station.amend({'session': 'day', 'remove': ['day.A1'], 'add': []})

    def test_amendment_document_is_strict(self):
        from crosslight.workpieces import amendment_form
        with self.assertRaisesRegex(ValueError, 'at least one'):
            amendment_form({'session': 'day', 'remove': [], 'add': []})
        with self.assertRaisesRegex(ValueError, 'requires fields'):
            amendment_form({'session': 'day', 'remove': []})
