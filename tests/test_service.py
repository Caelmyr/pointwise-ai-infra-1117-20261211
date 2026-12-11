from contextlib import closing
from http.client import HTTPConnection
from threading import Thread
import json
import unittest

from crosslight.console import Server
from crosslight.exercises.samples import joint_witness
from tests.make import LineCase


class TestServiceParity(LineCase):
    """CLI and HTTP must apply the same joint-diagnosis and probe rules."""

    def setUp(self):
        super().setUp()
        self.server = Server(('127.0.0.1', 0), self.path)
        self.thread = Thread(target=self.server.serve_forever, kwargs={'poll_interval': 0.008})
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.thread.join(timeout=2)
        self.server.server_close()
        super().tearDown()

    def call(self, method, path, data=None):
        with closing(HTTPConnection(*self.server.server_address, timeout=3)) as socket:
            if data is None:
                socket.request(method, path)
            else:
                socket.request(method, path, json.dumps(data), {'Content-Type': 'application/json'})
            reply = socket.getresponse()
            return reply.status, json.load(reply)

    def test_http_diagnosis_returns_the_same_group_verdict_as_the_cli(self):
        witness = joint_witness('AB', 9, noise=10, common=5, compensate=True, rows=32, name='batch')
        code, body = self.call('POST', '/api/diagnose', witness)
        self.assertEqual(code, 200)
        direct = self.station.diagnose(witness)
        self.assertEqual(body, direct)
        self.assertEqual((body['status'], body['group'], body['heads_on_hold']),
                         ('review', 'AB', ['A', 'B']))

    def test_http_rejects_old_scan_and_accepts_the_required_probe(self):
        self.station.diagnose(joint_witness('AB', 9, noise=10, common=5, compensate=True,
                                            rows=32, name='batch'))
        self.assertEqual(self.call('POST', '/api/plan',
                                   {'session': 'day', 'survey': 'batch', 'route': 'reference'})[0], 201)
        self.assertEqual(self.call('POST', '/api/queue',
                                   {'job': 'day.A1', 'session': 'day', 'tile': 'A1', 'group': 'AB'})[0], 201)
        for scan in ({'scan': 'day.A1.direct', 'probe': 'heads-ab'},
                     {'scan': 'day.A1.ref', 'probe': 'reference'}):
            self.assertEqual(self.call('POST', '/api/scans', {
                **scan, 'job': 'day.A1', 'session': 'day', 'tile': 'A1', 'values': [3000, 3200]})[0], 200)
        self.assertEqual(self.call('POST', '/api/out', {'job': 'day.A1', 'scan': 'day.A1.direct'})[0], 400)
        code, receipt = self.call('POST', '/api/out', {'job': 'day.A1', 'scan': 'day.A1.ref'})
        self.assertEqual((code, receipt['probe']), (200, 'reference'))
        self.assertEqual(self.call('GET', '/api/receipt?job=day.A1')[1], receipt)
        audit = self.call('GET', '/api/scan-audit?job=day.A1')[1]
        self.assertTrue(audit['departure']['verified'])
        self.assertEqual(audit['departure']['unconsumed'], ['day.A1.direct'])

    def test_http_dispatch_and_amendment_follow_the_open_gate(self):
        self.station.diagnose(joint_witness('AB', 9, noise=10, common=5, compensate=True,
                                            rows=32, name='batch'))
        arrivals = [{'tile': 'A1', 'group': 'AB'}, {'tile': 'C1', 'group': 'CD'},
                    {'tile': 'C2', 'group': 'CD'}, {'tile': 'C3', 'group': 'CD'}]
        code, issued = self.call('POST', '/api/dispatch',
                                 {'session': 'day', 'survey': 'batch', 'strategy': 'throughput',
                                  'arrivals': arrivals})
        self.assertEqual(code, 201)
        self.assertEqual(issued['assignment']['route'], 'inline')
        self.assertEqual({row['tile']: row['status'] for row in issued['intake']['arrivals']},
                         {'A1': 'awaiting-rescan', 'C1': 'accepted', 'C2': 'accepted', 'C3': 'accepted'})
        # Queue the accepted cleared-group candidates, then correct the roster
        # over HTTP; the withdrawn candidate stops departing and a substitute
        # that meets the same gate conditions takes its slot.
        for tile in ('C1', 'C2', 'C3'):
            self.assertEqual(self.call('POST', '/api/queue', {
                'job': f'day.{tile}', 'session': 'day', 'tile': tile, 'group': 'CD'})[0], 201)
        code, corrected = self.call('POST', '/api/amend', {
            'session': 'day', 'remove': ['day.C2'],
            'add': [{'job': 'day.C4', 'tile': 'C4', 'group': 'CD'}]})
        self.assertEqual(code, 201)
        self.assertEqual((corrected['removed'], corrected['added']), (['day.C2'], ['day.C4']))
        self.assertEqual(corrected['withdrawn'], ['day.C2'])
        self.assertEqual(corrected['remaining'], 1)
