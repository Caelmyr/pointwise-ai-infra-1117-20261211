from contextlib import closing
from http.client import HTTPConnection
from threading import Thread
import json

from crosslight.console import Server, Station
from crosslight.console.http import argument, read_station
from crosslight.exercises.samples import arrival, measure, observation
from crosslight.ledger import Absent, Conflict
from crosslight.witness import InputError
from tests.make import LineCase


class TestConsole(LineCase):
    def test_active_gate_cannot_run_parallel_routes(self):
        self.opened()
        new={'session':'other','survey':'routine','route':'reference'}
        with self.assertRaisesRegex(Conflict,'close the active session'):
            self.station.plan(new)
        self.station.close('day')
        self.assertEqual(self.station.plan(new)['capacity'],2)
        with self.assertRaisesRegex(Conflict,'frozen route'):
            self.station.plan({**new,'route':'inline'})

    def test_reference_capacity_and_slot_idempotency(self):
        self.opened('reference')
        first=arrival('day','1','AB')
        self.station.queue(first)
        self.station.queue(arrival('day','2','CD'))
        self.assertEqual(self.station.queue(first),first)
        with self.assertRaisesRegex(Conflict,'remaining pass slots'):
            self.station.queue(arrival('day','3','CD'))
        self.assertEqual(self.station.session('day')['remaining'],0)

    def test_closed_window_blocks_departure_except_exact_retry(self):
        self.opened()
        a, m=self.ready('1')
        b, n=self.ready('2')
        confirmed=self.station.out(a['job'],m['scan'])
        self.station.close('day')
        with self.assertRaisesRegex(Conflict,'closed'):
            self.station.out(b['job'],n['scan'])
        reopened=Station(self.path)
        self.assertEqual(reopened.out(a['job'],m['scan']),confirmed)
        with self.assertRaisesRegex(Conflict,'another scan'):
            reopened.out(a['job'],n['scan'])

    def test_wrong_item_scan_never_creates_departure(self):
        self.opened()
        a,m=self.ready('1')
        b,_=self.ready('2')
        with self.assertRaisesRegex(ValueError,'reserved item'):
            self.station.out(b['job'],m['scan'])
        with self.assertRaises(Absent):
            self.station.receipt(b['job'])
        self.assertTrue(self.station.out(a['job'],m['scan'])['departed'])

    def test_inspection_endpoints_return_persisted_inputs(self):
        self.opened()
        self.assertEqual(self.station.quality('routine')['unique'],8)
        self.assertEqual(self.station.usage('routine')['sessions'],['day'])
        self.assertEqual(self.station.calibrations()['surveys'][0]['sessions'],1)
        self.assertEqual(self.station.review_signals('routine')['pair_products']['AB*CD'],[1,1])
        with self.assertRaisesRegex(InputError,'single survey'):
            argument('survey=1&survey=2','survey')
        self.assertEqual(read_station(self.station,'/api/absent','')[0],404)

    def test_http_actual_queue_scan_and_departure_on_one_socket(self):
        with Server(('127.0.0.1',0),self.path) as server:
            thread=Thread(target=server.serve_forever,kwargs={'poll_interval':0.008})
            thread.start()
            try:
                def call(path,data=None):
                    with closing(HTTPConnection(*server.server_address,timeout=2)) as socket:
                        if data is None:
                            socket.request('GET',path)
                        else:
                            socket.request('POST',path,json.dumps(data),{'Content-Type':'application/json'})
                        reply=socket.getresponse()
                        return reply.status,json.load(reply)
                self.assertEqual(call('/healthz')[0],200)
                self.assertIn('/api/queue',call('/routes')[1]['post'])
                self.assertEqual(call('/api/diagnose',observation())[0],200)
                self.assertEqual(call('/api/plan',{'session':'main','survey':'routine','route':'inline'})[0],201)
                item=arrival('main','rim','CD')
                self.assertEqual(call('/api/queue',item)[0],201)
                scan=measure(item,'inline')
                self.assertEqual(call('/api/scans',scan)[0],200)
                code, receipt=call('/api/out',{'job':item['job'],'scan':scan['scan']})
                self.assertEqual((code,receipt['probe']),(200,'heads-cd'))
                self.assertTrue(call('/api/scan-audit?job=main.rim')[1]['departure']['verified'])
                self.assertEqual(call('/api/receipt?job=main.rim')[1],receipt)
            finally:
                server.shutdown()
                thread.join(timeout=1)
            self.assertFalse(thread.is_alive())

    def test_no_release_for_flat_survey_and_no_aliasing_other_survey(self):
        doc=observation(name='flat')
        for row in doc['readings']:
            row['heads']={'A':10,'B':20,'C':30,'D':40}
        self.station.diagnose(doc)
        with self.assertRaisesRegex(Conflict,'cannot authorize'):
            self.station.plan({'session':'x','survey':'flat','route':'inline'})
        self.assertEqual(self.station.status()['sessions'],[])
        self.opened()
        self.assertEqual(self.station.session('day')['survey'],'routine')
        self.assertEqual(self.station.verify()['surveys'],2)

    def test_physical_tile_already_booked_under_another_identity(self):
        self.opened()
        a=arrival('day','same','AB')
        self.station.queue(a)
        with self.assertRaisesRegex(Conflict,'already in the session'):
            self.station.queue({**a,'job':'same-retry'})
        changed={**a,'tile':'other'}
        with self.assertRaisesRegex(Conflict,'another tile'):
            self.station.queue(changed)
        self.assertEqual(self.station.session('day')['remaining'],3)

    def test_file_backed_window_preview_matches_fixed_route_slots(self):
        self.opened('reference')
        first=self.station.queue(arrival('day','reserved','CD'))
        doc={'session':'day','arrivals':[{'tile':'new-a','group':'AB'},{'tile':'other','group':'CD'}]}
        outcome=self.station.preview(doc)
        self.assertEqual([row['status'] for row in outcome['arrivals']],['can queue','no pass slot'])
        self.assertEqual(self.station.laboratory('day')['outstanding'],{'reference':[{'job':first['job'],'tile':'reserved'}]})
        self.assertEqual(self.station.session('day')['remaining'],1)

    def test_storage_export_duplicate_session_keys_do_not_leak(self):
        self.opened()
        first,proof=self.ready('one')
        self.station.out(first['job'],proof['scan'])
        self.station.close('day')
        self.station.plan({'session':'later','survey':'routine','route':'reference'})
        self.ready('one',mode='reference',name='later')
        reopened=Station(self.path)
        direct=reopened.export('day')
        later=reopened.export('later')
        self.assertEqual(len(direct['scans']),1)
        self.assertEqual(len(later['scans']),1)
        self.assertEqual((direct['scans'][0]['probe'],later['scans'][0]['probe']),('heads-ab','reference'))
        self.assertEqual(len(later['releases']),0)
        self.assertEqual(len(direct['releases']),1)

    def test_inspection_reports_compare_real_scans_without_consuming_them(self):
        self.opened('reference')
        item, direct=self.ready(mode='inline')
        second=measure(item,'reference','cross')
        second['values']=[3050,3300]
        self.station.read_scan(second)
        before=self.station.scan_audit(item['job'])
        self.assertEqual([r['applicable'] for r in before['readings']],[True,False])
        self.assertIsNone(before['departure'])
        delta=self.station.compare_scans(direct['scan'],second['scan'])
        self.assertEqual(delta['change'],[50,100])
        self.assertEqual(delta['probes'],['heads-ab','reference'])
        envelope=self.station.scan_envelopes('day')['instruments']
        self.assertEqual([item['probe'] for item in envelope],['heads-ab','reference'])
        self.assertEqual(envelope[1]['upper'],[3050,3300])
        self.assertEqual(self.station.verify()['releases'],0)
