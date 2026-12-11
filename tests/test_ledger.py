from concurrent.futures import ThreadPoolExecutor
import json
import sqlite3

from crosslight.console import Station
from crosslight.exercises.samples import arrival, observation
from crosslight.ledger import Absent, Archive, Conflict
from tests.make import LineCase


class TestLedger(LineCase):
    def test_archive_reopen_keeps_exact_old_route_and_proof(self):
        self.opened('reference')
        queued, proof=self.ready(mode='reference')
        initial=self.station.out(queued['job'],proof['scan'])
        self.station.close('day')
        later=Station(self.path)
        later.plan({'survey':'routine','session':'next','route':'inline'})
        reopened=later.receipt(queued['job'])
        self.assertEqual(initial,reopened)
        self.assertEqual(reopened['route'],'reference')
        self.assertEqual(later.out(queued['job'],proof['scan']),initial)

    def test_repeat_survey_must_match_all_effective_observations(self):
        rows=observation()
        first=self.station.diagnose(rows)
        retry={**rows,'readings':[rows['readings'][0],*rows['readings'][::-1]]}
        self.assertEqual(self.station.diagnose(retry),first)
        with self.assertRaisesRegex(Conflict,'another set of tiles'):
            self.station.diagnose(observation(seed=322))
        self.assertEqual(self.station.verify()['surveys'],1)

    def test_rejected_transaction_leaves_no_partial_statements(self):
        archive=Archive(self.path)
        with self.assertRaises(RuntimeError):
            with archive.access(write=True) as db:
                db.execute('INSERT INTO surveys VALUES (?,?,?)',('staged','{}','{}'))
                raise RuntimeError('policy stopped transaction')
        with archive.access() as db:
            with self.assertRaises(Absent):
                archive.survey(db,'staged')

    def test_concurrent_retries_are_one_queue_record(self):
        self.opened()
        entry=arrival('day','A-3','AB')
        with ThreadPoolExecutor(max_workers=3) as pool:
            seen=list(pool.map(lambda _:Station(self.path).queue(entry),range(6)))
        self.assertTrue(all(item==entry for item in seen))
        self.assertEqual(self.station.verify()['jobs'],1)
        self.assertEqual(self.station.session('day')['remaining'],3)

    def test_backup_and_export_report_same_departures(self):
        self.opened()
        item, scan=self.ready()
        self.station.out(item['job'],scan['scan'])
        archive=self.directory/'archive.sqlite3'
        material=self.directory/'shift.json'
        confirm=self.station.copy(archive)
        reader=Station(archive)
        self.assertEqual(confirm['releases'],1)
        self.assertEqual(reader.export('day'),self.station.export('day'))
        saved=reader.export('day',material)
        self.assertEqual(saved['bytes'],material.stat().st_size)
        self.assertEqual(json.loads(material.read_bytes()),self.station.export('day'))
        with self.assertRaisesRegex(Conflict,'unused separate'):
            self.station.copy(archive)

    def test_unknown_archive_version_refuses_reads(self):
        with sqlite3.connect(self.path) as upstream:
            upstream.execute('PRAGMA user_version=14')
        with self.assertRaisesRegex(Conflict,'unsupported archive version 14'):
            self.station.status()

    def test_scan_identity_cannot_change_links(self):
        self.opened()
        item, scan=self.ready()
        with self.assertRaisesRegex(Conflict,'different item'):
            self.station.read_scan({**scan,'tile':'other'})
        with self.assertRaisesRegex(Conflict,'another result'):
            self.station.read_scan({**scan,'values':[3000,3060]})
        self.assertEqual(self.station.verify()['scans'],1)
