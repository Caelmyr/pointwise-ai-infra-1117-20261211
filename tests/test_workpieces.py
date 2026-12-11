import unittest
from crosslight.exercises.samples import arrival
from crosslight.witness import InputError
from crosslight.workpieces import (Arrival, SessionRequest, arrivals_from_doc, compare_handoff, dispatch_changes,
                                    group_wait, lane_report, queue_allowed, queue_preview, shift_handoff)


class TestWorkpieces(unittest.TestCase):
    def test_gate_capacity_and_head_group_scope(self):
        self.assertEqual(queue_allowed('inline',['A']),['CD'])
        self.assertEqual(queue_allowed('reference',['A']),['AB','CD'])
        before={'route':'inline','heads_on_hold':['A','B']}
        after={'route':'reference','heads_on_hold':['A','B']}
        self.assertEqual(dispatch_changes(before,after), {'newly_admitted':['AB'],'no_longer_admitted':[],'capacity_change':-2})

    def test_session_snapshot_counts_lane_and_waiting(self):
        gate={'session':'day','survey':'survey','active':True,'route':'inline'}
        roster=[arrival('day','one','CD'),arrival('day','two','CD')]
        evidence={'heads_on_hold':['AB']}
        report=lane_report(gate,evidence,roster,[{'job':'day.one'}])
        self.assertEqual(report['groups'],{'AB':0,'CD':2})
        self.assertEqual(report['waiting'],['day.two'])
        self.assertEqual(report['remaining'],2)

    def test_preview_consumes_only_matching_input_slots_in_order(self):
        view={'session':'s','active':True,'remaining':1,'eligible_groups':['CD']}
        request=[{'tile':'1','group':'AB'},{'tile':'2','group':'CD'},{'tile':'3','group':'CD'}]
        output=queue_preview(view,request)
        self.assertEqual([x['status'] for x in output['arrivals']],['group on hold','can queue','no pass slot'])
        self.assertEqual(output['remaining_after'],0)
        with self.assertRaisesRegex(InputError,'must be unique'):
            queue_preview(view,[request[0]]*2)

    def test_closed_gate_preview_keeps_all_remaining_work_unqueued(self):
        window={'session':'night','active':False,'remaining':2,'eligible_groups':['AB','CD']}
        batch=[{'tile':'new','group':'CD'}]
        self.assertEqual(queue_preview(window,batch)['arrivals'][0]['status'],'no pass slot')
        self.assertEqual(arrivals_from_doc({'session':'night','arrivals':batch}),('night',batch))

    def test_handoff_keeps_group_and_actual_departure_scan(self):
        setup={'session':'day','route':'reference','survey':'study'}
        arrivals=[arrival('day','1','AB'),arrival('day','2','CD')]
        signed=[{'job':'day.1','scan':'stamp'}]
        sheet=shift_handoff(setup,arrivals,signed)
        self.assertEqual(sheet['groups']['AB']['departed'],[{'job':'day.1','tile':'1','scan':'stamp'}])
        self.assertEqual(group_wait(sheet)['counts'][1],{'group':'CD','awaiting':1,'released':0,'awaiting_tiles':['2']})
        changed=compare_handoff(sheet,shift_handoff(setup,[*arrivals,arrival('day','3','CD')],signed))
        self.assertEqual(changed['groups']['CD']['new_waiting'],['3'])
        self.assertEqual(changed['groups']['AB']['verified_across'],['1'])

    def test_job_document_rejects_unknown_group_and_route(self):
        for bad in ('AA',[],1):
            with self.subTest(bad=bad), self.assertRaises(InputError):
                Arrival.load({**arrival('day','A','AB'),'group':bad})
        with self.assertRaisesRegex(InputError,'route must be'):
            SessionRequest.load({'session':'x','survey':'y','route':'combo'})

    def test_duplicate_physical_tile_across_handoffs_is_visible_in_truth(self):
        from crosslight.workpieces import handoff_unreleased, repeat_tiles
        window={'session':'day','survey':'q','route':'reference'}
        old=shift_handoff(window,[arrival('day','first','AB')],[])
        next_window={**window,'session':'next'}
        new=shift_handoff(next_window,[arrival('next','first','AB'),arrival('next','next-only','CD')],[])
        self.assertEqual(repeat_tiles([old,new]),[{'tile':'first','windows':2}])
        self.assertEqual(handoff_unreleased(new),[
            {'group':'AB','job':'next.first','tile':'first'},
            {'group':'CD','job':'next.next-only','tile':'next-only'}])
