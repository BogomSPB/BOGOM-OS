# SPDX-License-Identifier: AGPL-3.0-only
"""Карта тела, конкурирующие формулы и независимые показания нагрузки."""
from contextlib import closing
from dataclasses import replace
from pathlib import Path
import copy
import sqlite3
import sys
import tempfile
import unittest

root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root/p) for p in ('BOGOM-CORE/v2','BOGOM-MEMORY/v2','BOGOM-INTELLIGENCE','BOGOM-MOTION')]
from intelligence import Intelligence
from body_discovery import Bench,LEGACY,investigate
from body_fixture import BodyCell
from body_memory import BodyJournal,replay_body
from body_dialogue import answer_body,law_text
from load_evidence import balance_load
from response_law import EXAM,discover,predict,point_check
from object_memory import Condition,ObjectView
from object_reasoning import Interaction
from particle_body import ParticleBody


def run(body='parallel',session='run',seed=8911,db=None,**kwargs):
    sim=BodyCell(body,session,seed,**kwargs)
    return Intelligence.discover_body(sim.bench,sim.sample,journal=db)


class BodyTests(unittest.TestCase):
    def test_returned_formula_is_not_a_certificate_for_unseen_depth(self):
        class Ridge(BodyCell):
            def force(self,x):
                return super().force(x)+.004*max(0.,1-abs(x-1.05)/.08)
        with tempfile.TemporaryDirectory() as tmp:
            db=BodyJournal(tmp)
            run(session='start',db=db)
            before=run(session='ordinary',db=db)
            self.assertNotIn(21,before['law']['observed_levels'])
            self.assertFalse(before['law']['continuous_range_confirmed'])
            changed=Ridge('parallel','shift',8911)
            r=Intelligence.discover_body(changed.bench,changed.sample,journal=db,target_level=21)
            law=r['law']
            self.assertEqual((law['exam_status'],law['status']),('validated','refuted'))
            self.assertEqual(law['extra_readings'],3)
            self.assertNotIn(21,law['confirmed_levels'])
            self.assertTrue(all(x['stage']=='target' and x['forecast_n']==law['target_check']['forecast_n']
                                for x in r['log'][-3:]))
            self.assertEqual(BodyJournal(tmp).latest(),r)
            self.assertIn('опровергли',law_text(r))
            fresh=BodyCell('parallel','back',8911)
            back=Intelligence.discover_body(fresh.bench,fresh.sample,journal=db,target_level=21)
            self.assertEqual(back['law']['prior'],'ordinary')
            self.assertEqual(back['law']['target_check']['status'],'confirmed')
            self.assertFalse(back['command_ready'])

    def test_check_depth_reuses_only_current_measurements(self):
        for j in (0,4,EXAM[0],30):
            cell=BodyCell('tendon','trial',142)
            r=Intelligence.discover_body(cell.bench,cell.sample,target_level=j)
            self.assertEqual(r['law']['extra_readings'],0)
            self.assertIn(j,r['law']['confirmed_levels'])
            self.assertEqual(r,replay_body(r,[]))
            r['law']['target_check']['status']='refuted'
            with self.assertRaises(ValueError):
                replay_body(r,[])
        failed=BodyCell('hand','trial',143,fault='change')
        f=Intelligence.discover_body(failed.bench,failed.sample,target_level=20)
        self.assertEqual(f['law']['extra_readings'],0)
        self.assertEqual(f['law']['status'],'refuted')

    def test_uncertain_or_inconsistent_plate_is_not_confirmation(self):
        self.assertEqual(point_check(7,[.1015]*3,.1)['status'],'uncertain')
        self.assertEqual(point_check(7,[.1015]*300,.1)['status'],'uncertain')
        with self.assertRaises(ValueError):
            point_check(7,[.1,.1006],.1)
        for level in (-1,31,True,2.7,'5'):
            cell=BodyCell('parallel','bad',906)
            with self.assertRaises(ValueError):
                Intelligence.discover_body(cell.bench,cell.sample,target_level=level)
            self.assertEqual(cell.seq,0)

    def test_old_body_log_replays_without_inventing_coverage(self):
        cell=BodyCell('parallel','previous',15)
        old=investigate(cell.bench,cell.sample,schema=LEGACY)
        self.assertEqual(replay_body(old,[]),old)
        self.assertNotIn('confirmed_levels',old['law'])
        self.assertIn('старой записи',law_text(old))
        old['law']['confirmed_levels']=[0,5]
        with self.assertRaises(ValueError):
            replay_body(old,[])

    def test_direct_plate_request_and_no_implicit_rounding(self):
        with tempfile.TemporaryDirectory() as tmp:
            brain=Intelligence.__new__(Intelligence)
            brain.folder=Path(tmp)
            brain.enabled=True
            brain.phase='ready'
            cmd='проверь сжатие на 0,85 мм'
            self.assertIsNone(answer_body(brain,cmd+'?',cmd))
            self.assertIn('шагом',answer_body(brain,cmd.replace('85','83'),cmd))
            self.assertFalse(list(Path(tmp).iterdir()))
            self.assertIn('подтвердился',answer_body(brain,cmd,cmd))
            self.assertEqual(BodyJournal(tmp).latest()['law']['target_level'],17)

    def test_map_blind_permutations(self):
        for body in ('hand','tendon','parallel'):
            for seed in range(6):
                cell=BodyCell(body,'trial',seed,noise=seed+8)
                result=Intelligence.discover_body(cell.bench,cell.sample)
                self.assertFalse(result['command_ready'])
                for axis in result['axes']:
                    j=axis['axis']
                    self.assertEqual(axis['marker'],cell.order.index(j))
                    for bound,end in zip(('negative','positive'),cell.limit[j]):
                        observed=axis[bound]
                        # У короткого хода низкий коэффициент передачи иногда
                    # оставляет недостаточно точек для вывода о насыщении.
                    if end < cell.gains[j]*1.5-.01:
                        self.assertTrue(observed['plateau'])
                    elif end > cell.gains[j]*1.5+.01:
                        self.assertFalse(observed['plateau'])
                        self.assertAlmostEqual(abs(observed['mm']),end,delta=.002)

    def test_large_stroke_does_not_imply_a_discovered_stop(self):
        sim=BodyCell('parallel','long',42)
        sim.limit[0]=(3.,3.)
        a=Intelligence.discover_body(sim.bench,sim.sample)['axes'][0]
        self.assertFalse(a['positive']['plateau'])
        self.assertFalse(a['negative']['plateau'])
        self.assertLess(a['positive']['mm'],2.002)

    def test_no_false_ownership_when_equal_or_jammed(self):
        result=run(fault='twin')
        axis=result['axes'][0]
        self.assertEqual(axis['state'],'ambiguous')
        self.assertEqual(len(axis['candidates']),2)
        self.assertIsNone(axis['marker'])
        self.assertEqual(run(fault='jam')['axes'][0]['state'],'no_response')
        with self.assertRaisesRegex(ValueError,'uncontrolled actuator'):
            run(fault='cross')

    def test_contact_and_support_are_separate(self):
        for situation,answer in (('wrist','contact_supported'),('external','external_support'),
                                  ('sync','external_support'),('shared','shared_load'),('blind','unknown')):
            w=run(load=situation)['weight']
            self.assertTrue(w['observed_following'])
            self.assertEqual(w['contact_dependent'],situation!='sync')
            self.assertEqual(w['attribution'],answer)
            self.assertFalse(w['command_ready'])
        double=run(fault='balance')['weight']
        self.assertEqual((double['load'],double['attribution']),('conflict','unknown'))

    def test_equal_endpoint_can_hide_two_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=BodyJournal(tmp)
            run(session='a',db=db)
            r=run(session='b',db=db,fault='compensation')
            diff=r['weight']['prior_check']
            self.assertLess(diff['total_error_mm'],.01)
            self.assertTrue(diff['drive_changed'] and diff['contact_changed'])
            self.assertEqual(r['weight']['attribution'],'unknown')
            self.assertEqual(r['weight']['load'],'wrist')
            self.assertTrue(any('forecast_links' in e for e in r['log']))
            self.assertEqual(BodyJournal(tmp).latest(),r)

    def test_sensor_intervals(self):
        self.assertEqual(balance_load([.1]*3,[.1]*3,None)['state'],'unknown')
        self.assertEqual(balance_load([.001]*3,[0.]*3,[.001]*3)['state'],'unknown')
        result=balance_load([.15]*3,[.1]*3,[.05]*3)
        self.assertEqual(result['state'],'shared')
        self.assertLess(result['share'][0],2/3)
        self.assertGreater(result['share'][1],2/3)
        for readings in ([0.,float('nan'),0.],[0.]*2,[.13,.14,.15],[False]*3):
            with self.assertRaises(ValueError):
                balance_load([.1]*3,readings,[.1]*3)

    def test_motion_alone_cannot_enable_followup(self):
        obj=ObjectView('v1','item','t1',1,(0.,0.,.04),(.08,.08,.08),.5,.25,1)
        w=Interaction('body','session',obj,Condition('empty',False,False,'fixture'),2)
        for i,phase in enumerate(('approach','probe')):
            target=(0.,0.,.04+.006*i)
            w.anticipate(phase,target,0.,3+i*4)
            w.compare('body','session',replace(obj,revision=2+i,observed_ns=4+i*4,center_m=target),5+i*4)
        self.assertTrue(w.motion_observed)
        self.assertFalse(w.confirmed_lift)
        self.assertEqual(w.summary()['action_source'],'unknown')
        with self.assertRaisesRegex(ValueError,'unconfirmed'):
            w.anticipate('lift',(0.,0.,.15),0.,10)

    def test_unknown_law_and_shift_in_test_are_not_promoted(self):
        self.assertEqual(run(surface=4)['law']['status'],'unresolved')
        refuted=run(fault='change')
        self.assertEqual(refuted['law']['status'],'refuted')
        self.assertTrue(any(t['error_n']>.01 for t in refuted['law']['tests']))

    def test_symbolic_search_without_fixture(self):
        # Другое сочетание из доступного словаря. Такого образца нет в симуляторе.
        def oracle(j,stage,forecast):
            self.assertEqual(j in EXAM,stage=='validate')
            self.assertEqual(stage=='validate',forecast is not None)
            x=j/20
            return .071*x**3+.183*max(0.,x-.3)
        law=discover(oracle)
        self.assertEqual(law['status'],'validated')
        self.assertEqual({name for name,c in law['terms']},{'x^3','hinge3'})
        self.assertEqual(len(law['tests']),4)
        with self.assertRaises(ValueError):
            predict(law['terms'],1.5001)

    def test_replay_preserves_forecast_before_measurement(self):
        good=run()
        self.assertEqual(good,replay_body(good,[]))
        for key in ('forecast_n','stage','probe'):
            bad=copy.deepcopy(good)
            bad['log'][-1][key]=dict(bad['log'][-1]['probe'],sequence=1) if key=='probe' else 42
            with self.assertRaises(ValueError):
                replay_body(bad,[])

    def test_renewal_and_return(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=BodyJournal(tmp)
            a=run(session='old',db=db)
            self.assertIsNone(run('hand','other',db=db)['law']['prior'])
            b=run(session='changed',surface=1,db=db)
            self.assertIsNone(b['law']['prior'])
            c=run(session='again',db=BodyJournal(tmp),noise=77)
            self.assertEqual(c['law']['prior'],'old')
            self.assertEqual(c['law']['terms'],a['law']['terms'])
            self.assertLess(c['law']['probes'],a['law']['probes'])
            self.assertEqual(len(c['law']['tests']),4)
            self.assertEqual(c,db.latest())
            failed=run(session='different',db=db,fault='change')
            self.assertEqual(failed['law']['status'],'refuted')
            self.assertIsNone(run(session='recheck',db=db)['law']['prior'])

    def test_storage_and_faults(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=BodyJournal(tmp)
            with self.assertRaises(ValueError):
                run(fault='cross',db=db)
            self.assertIsNone(db.latest())
            good=run(db=db)
            with self.assertRaises(sqlite3.IntegrityError):
                run(db=db)
            self.assertEqual(db.latest(),good)
            with closing(db.connect()) as conn,conn:
                conn.execute("UPDATE episodes SET record='{}'")
            with self.assertRaises(ValueError):
                db.latest()

    def test_validation(self):
        with self.assertRaises(ValueError):
            Bench('a','arm',2,5,mode='physical')
        for change in (dict(restored_mm=.2),dict(pressure_n=float('inf')),dict(markers_mm=[None])):
            cell=BodyCell('tendon','s1',42)
            with self.assertRaises(ValueError):
                Intelligence.discover_body(cell.bench,lambda q:replace(cell.sample(q),**change))
        cell=BodyCell('tendon','s1',42)
        with self.assertRaises(ValueError):
            Intelligence.discover_body(cell.bench,lambda q:replace(cell.sample(q),probe=replace(q,body='other')))

    def test_desktop_outline_expires(self):
        body=ParticleBody()
        screen=dict(screen_visible=True,particles=dict(count=20,revision=0,box=[.1,.2,.3,.4,.25,.35]))
        body.observe({'1':screen},3,False)
        self.assertEqual(body.outline,(.1,.2,.3,.4))
        body.morph()
        self.assertIsNone(body.outline)
        body.observe({'1':screen},4,False)
        self.assertIsNone(body.outline)

    def test_no_launch_from_mention_or_question(self):
        brain=Intelligence.__new__(Intelligence)
        brain.enabled=False
        cmd='изучи границы своего тела'
        self.assertIsNone(answer_body(brain,'«'+cmd+'»',cmd))
        self.assertIn('команду',answer_body(brain,cmd+'?',cmd))
        self.assertIn('приостановлено',answer_body(brain,cmd,cmd))
