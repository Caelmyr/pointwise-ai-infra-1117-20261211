import unittest

from crosslight.console import Station
from crosslight.evidence import EvidenceError
from crosslight.exercises.samples import joint_witness
from crosslight.ledger import Conflict
from tests.make import LineCase


class TestReleaseRules(LineCase):
    def reference_shift(self, survey='fault', name='day'):
        self.station.diagnose(joint_witness('AB', 9, noise=10, common=5, compensate=True, rows=32, name=survey))
        return self.station.plan({'session': name, 'survey': survey, 'route': 'reference'})

    def test_old_direct_scan_cannot_depart_a_reference_shift(self):
        self.reference_shift()
        item = self.station.queue({'job': 'day.A1', 'session': 'day', 'tile': 'A1', 'group': 'AB'})
        direct = self.station.read_scan({'scan': 'day.A1.direct', 'job': item['job'], 'session': 'day',
                                         'tile': 'A1', 'probe': 'heads-ab', 'values': [3000, 3200]})
        reference = self.station.read_scan({'scan': 'day.A1.ref', 'job': item['job'], 'session': 'day',
                                            'tile': 'A1', 'probe': 'reference', 'values': [3000, 3100]})
        audit = self.station.scan_audit(item['job'])
        self.assertEqual([row['applicable'] for row in audit['readings']], [False, True])
        self.assertEqual(audit['expected_probe'], 'reference')
        with self.assertRaisesRegex(EvidenceError, 'not the reference probe'):
            self.station.out(item['job'], direct['scan'])
        self.assertIsNone(self.station.scan_audit(item['job'])['departure'])
        receipt = self.station.out(item['job'], reference['scan'])
        self.assertEqual((receipt['probe'], receipt['route']), ('reference', 'reference'))
        # The competing direct scan stays on file as diagnostics, unused.
        trace = self.station.scan_audit(item['job'])['departure']
        self.assertTrue(trace['verified'])
        self.assertEqual(trace['unconsumed'], [direct['scan']])
        self.assertEqual(self.station.verify()['releases'], 1)

    def test_direct_shift_requires_its_own_group_probe(self):
        self.opened('inline')
        item = self.station.queue({'job': 'day.C1', 'session': 'day', 'tile': 'C1', 'group': 'CD'})
        foreign = self.station.read_scan({'scan': 'day.C1.ab', 'job': item['job'], 'session': 'day',
                                          'tile': 'C1', 'probe': 'heads-ab', 'values': [3000, 3200]})
        reference = self.station.read_scan({'scan': 'day.C1.ref', 'job': item['job'], 'session': 'day',
                                            'tile': 'C1', 'probe': 'reference', 'values': [3000, 3200]})
        for wrong in (foreign, reference):
            with self.subTest(scan=wrong['scan']), self.assertRaisesRegex(EvidenceError, 'heads-cd'):
                self.station.out(item['job'], wrong['scan'])
        own = self.station.read_scan({'scan': 'day.C1.cd', 'job': item['job'], 'session': 'day',
                                      'tile': 'C1', 'probe': 'heads-cd', 'values': [3000, 3200]})
        self.assertTrue(self.station.out(item['job'], own['scan'])['departed'])

    def test_new_shift_cannot_consume_a_closed_shifts_scan(self):
        self.reference_shift()
        item = self.station.queue({'job': 'day.A1', 'session': 'day', 'tile': 'A1', 'group': 'AB'})
        reference = self.station.read_scan({'scan': 'day.A1.ref', 'job': item['job'], 'session': 'day',
                                            'tile': 'A1', 'probe': 'reference', 'values': [3000, 3200]})
        self.station.close('day')
        later = Station(self.path)
        later.plan({'session': 'night', 'survey': 'fault', 'route': 'reference'})
        # The old job still points at the closed shift and its frozen probe.
        with self.assertRaisesRegex(Conflict, 'closed'):
            later.out(item['job'], reference['scan'])
        # The night shift has its own item and can never borrow the old scan.
        night = later.queue({'job': 'night.A1', 'session': 'night', 'tile': 'A1', 'group': 'AB'})
        # The night shift can only release its own item; the old scan record is
        # bound to the old job and cannot be re-pointed at a new one.
        with self.assertRaisesRegex(Conflict, 'another result'):
            later.read_scan({**reference, 'job': night['job'], 'session': 'night'})
        self.assertEqual(later.verify()['releases'], 0)
        self.assertEqual(later.verify()['scans'], 1)
        with self.assertRaisesRegex(Conflict, 'closed'):
            later.out(item['job'], reference['scan'])

    def test_removed_item_scan_remains_readable_but_cannot_depart(self):
        self.reference_shift()
        item = self.station.queue({'job': 'day.A1', 'session': 'day', 'tile': 'A1', 'group': 'AB'})
        stale = self.station.read_scan({'scan': 'day.A1.old', 'job': item['job'], 'session': 'day',
                                        'tile': 'A1', 'probe': 'reference', 'values': [3000, 3200]})
        self.station.amend({'session': 'day', 'remove': ['day.A1'], 'add': []})
        with self.assertRaisesRegex(EvidenceError, 'withdrawn'):
            self.station.out(item['job'], stale['scan'])
        audit = self.station.scan_audit(item['job'])
        self.assertTrue(audit['removed'])
        self.assertEqual([row['scan'] for row in audit['readings']], [stale['scan']])
        self.assertIsNone(audit['departure'])
