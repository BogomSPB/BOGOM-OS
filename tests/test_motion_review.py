# SPDX-License-Identifier: AGPL-3.0-only
"""История, точность будущего прогноза и допуск к повторному использованию."""
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
import math
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'BOGOM-INTELLIGENCE'))
from deliberation import Deliberation
from intelligence import Intelligence
from motion_review import distance_change, paths, score, separation
from world_dialogue import answer_world, explain
from world_fixture import WorldCell
from world_memory import Worlds, replay_world, retain
from world_model import ZERO, add


class Twist(WorldCell):
    """Замкнутая петля оставляет в образце след, зависящий от направления."""
    def __init__(self, gain, body='parallel', seed=444):
        super().__init__(body,'twist',seed,layout='open')
        self.accumulated=ZERO
        self.area=0.
        self.gain=gain

    def motion(self,q):
        h,p=super().motion(q)
        if q.mode=='advance':
            x,y,_=self.accumulated
            if self.accumulated==ZERO:
                p=add(p,(0.,0.,self.gain*self.area))
            self.area+=x*q.signal[1]-y*q.signal[0]
            self.accumulated=add(self.accumulated,q.signal)
        return h,p


class MotionReviewTests(unittest.TestCase):
    def test_distance_can_worsen_even_inside_tolerance(self):
        event=dict(previous_forecast=dict(item=[.02,0,0]),forecast=dict(item=[.05,0,0]),
                   reading=dict(object_motion=[0,0,0]))
        counts=score([event],'item','object_motion')
        self.assertEqual((counts['missed'],counts['harmed']),(0,0))
        self.assertEqual(counts['distance']['farther_within'],1)
        event['forecast'],event['previous_forecast']=event['previous_forecast'],event['forecast']
        self.assertEqual(score([event],'item','object_motion')['distance']['closer'],1)
        del event['previous_forecast']
        self.assertEqual(sum(score([event],'item','object_motion')['distance'].values()),0)

    def test_projection_is_strict_and_uses_each_coordinate_bound(self):
        x=(.004,.004,0)
        self.assertEqual(distance_change(x,ZERO,(.001,.001,0)),'uncertain')
        self.assertEqual(distance_change(x,ZERO,(.001,.0009,0)),'closer')
        self.assertEqual(distance_change(ZERO,x,(.001,.0009,0)),'farther')
        self.assertEqual(distance_change(x,list(x),ZERO),'same')
        with self.assertRaises(ValueError):
            distance_change(x,ZERO,(0,0,float('nan')))

    def test_partial_gain_and_precision_loss_do_not_promote_the_whole_model(self):
        cell=WorldCell('parallel','mixed',105883,change='compensated',layout='open',noise=6)
        r=self.study(cell)
        review=r['motion_review']['versions'][-1]
        self.assertEqual(r['status'],'reached')
        self.assertEqual(review['status'],'precision_loss')
        self.assertGreater(review['hand']['corrected'],0)
        self.assertEqual(review['item']['harmed'],0)
        self.assertGreater(review['item']['distance']['farther_within'],0)
        self.assertEqual(retain([],r),[])
        self.assertIn('дальше от результата',explain(r))
        review['item']['distance']['farther_within']=0
        with self.assertRaises(ValueError):
            replay_world(r,[])

    def study(self, cell):
        r=Intelligence.imagine(cell.scope,cell.sample)
        self.assertEqual(len(r['steps']),cell.moves)
        self.assertEqual(len(r['events']),cell.seq)
        self.assertFalse(r['motion_review']['command_ready'])
        replay_world(r,[])
        return r

    def test_diagnostic_loops_cover_three_projections_at_equal_cost(self):
        for signal in ((2.,0.,0.),(0.,2.,0.),(0.,0.,2.)):
            first,second=paths(signal)
            for path in (first,second):
                self.assertEqual(len(path),5)
                position=ZERO
                for u in path[:-1]:
                    self.assertLessEqual(math.dist(u,ZERO),1.)
                    position=add(position,u)
                    self.assertLessEqual(math.dist(position,ZERO),1.)
                self.assertEqual(position,ZERO)
                self.assertEqual(path[-1],signal)
            for a,b in [(0,1),(0,2),(1,2)]:
                def area(path):
                    u,v=path[:2]
                    return u[a]*v[b]-u[b]*v[a]
                self.assertAlmostEqual(abs(area(first)),.5)
                self.assertAlmostEqual(area(first),-area(second))

    def test_strict_bounds_per_coordinate(self):
        for v,exact,large in [((.002,-.002,.002),False,False),
                              ((.002001,0,0),True,False),
                              ((.182,0,0),True,False),
                              ((.18200001,0,0),True,True),
                              ((.13,-.13,0),True,True)]:
            p=separation(v,ZERO)
            self.assertEqual((p['exact_refuted'],p['tolerance_refuted']),(exact,large))
        for v in [(1,2),(float('nan'),0,0),(False,0,0)]:
            with self.assertRaises(ValueError):
                separation(v,ZERO)

    def test_equal_pose_different_history_and_distinct_conclusions(self):
        for gain,exact,major in [(0.,False,False),(.03,True,False),(.12,True,True)]:
            with self.subTest(gain=gain):
                cell=Twist(gain)
                r=self.study(cell)
                self.assertEqual(r['status'],'reached')
                self.assertEqual(r['changes'],[])
                check=r['motion_review']
                self.assertEqual(check['virtual_attempts'],10 if major else 20)
                pair,=check['pairs']
                self.assertEqual(pair['result']['exact_refuted'],exact)
                self.assertEqual(pair['result']['tolerance_refuted'],major)
                self.assertEqual(bool(retain([],r)),not major)
                self.assertEqual(pair['raw'][0][-1]['reading']['query'],
                                 pair['raw'][1][-1]['reading']['query'])
                self.assertNotEqual(pair['raw'][0][0]['reading']['query'],
                                    pair['raw'][1][0]['reading']['query'])
                if major:
                    self.assertIn('не мог уложиться',explain(r))

    def test_two_hidden_effects_cancel_on_the_first_pair(self):
        class Mixed(Twist):
            def motion(self,q):
                x,y,z=self.accumulated
                if q.mode=='advance':
                    self.area-=y*q.signal[2]-z*q.signal[1]
                return super().motion(q)
        r=self.study(Mixed(.16))
        review=r['motion_review']
        self.assertEqual(review['virtual_attempts'],20)
        pair,=review['pairs']
        self.assertEqual(pair['result']['witness'],[2,3])
        self.assertTrue(pair['result']['tolerance_refuted'])
        self.assertEqual(retain([],r),[])

    def test_binding_and_fork_failures_do_not_verify_a_model(self):
        class Broken(Twist):
            def advance(self,q):
                h,p=super().advance(q)
                if self.accumulated==ZERO and self.area:
                    self.payload.serial='different'
                return h,p
        class Blocked(Twist):
            def sample(self,q):
                if q.mode=='advance' and not self.moves and q.signal[0]==0:
                    raise ValueError('fixture interlock')
                return super().sample(q)
        for cell,reason in [(Broken(.15),'identity_changed'),(Blocked(.15),'branch_blocked')]:
            r=self.study(cell)
            self.assertEqual(r['motion_review']['pairs'][0]['result']['reason'],reason)
            self.assertEqual(retain([],r),[])
            self.assertTrue(r['influence']['reached_by_action'])

    def test_old_and_new_are_frozen_before_observation(self):
        snapshot={}
        class Watched(WorldCell):
            def sample(self,q):
                if self is live and q.mode=='advance' and len(trial.versions)>1:
                    event=trial.events[-1]
                    self_while_reading(event)
                    snapshot[q.sequence]=deepcopy(event['previous_forecast'])
                return super().sample(q)
        def self_while_reading(event):
            self.assertNotIn('reading',event)
            self.assertEqual(event['forecast']['version'],2)
            self.assertEqual(event['previous_forecast']['version'],1)
        live=Watched('parallel','pre',444,layout='open',change='compensated')
        trial=Deliberation(live.scope)
        r=trial.run(live.sample)
        review=r['motion_review']['versions'][-1]
        self.assertEqual(review['observations'],len(snapshot))
        self.assertGreater(len(snapshot),1)
        self.assertEqual(review['hand']['corrected'],len(snapshot))
        self.assertEqual(review['item']['corrected'],0)
        self.assertEqual(review['status'],'improved')
        for seq,forecast in snapshot.items():
            self.assertEqual(forecast,r['events'][seq-1]['previous_forecast'])
        self.assertEqual([x['model'] for x in retain([],r)],[r['versions'][-1]['model']])

    def test_bad_revision_after_three_successful_probes(self):
        class Fleeting(WorldCell):
            def motion(self,q):
                # Сбой исчезает сразу после испытаний новой версии.
                self.change='motor' if self.moves==2 or (self.moves==3 and q.mode!='advance') else 'stable'
                return super().motion(q)
        r=self.study(Fleeting('parallel','brief',444,layout='open'))
        self.assertLess(r['changes'][0]['new_max_mm'],.09)
        failed=r['motion_review']['versions'][1]
        self.assertEqual(failed['status'],'regressed')
        self.assertEqual(failed['item']['harmed'],1)
        self.assertNotIn(r['versions'][1]['model'],[p['model'] for p in retain([],r)])

    def test_verified_delivery_does_not_certify_an_inaccurate_channel(self):
        class Biased(WorldCell):
            def sample(self,q):
                r=super().sample(q)
                if self is live and q.mode=='advance':
                    r.object_motion[2]+=.01
                return r
        live=Biased('hand','bias',444,layout='open')
        r=self.study(live)
        self.assertTrue(r['influence']['reached_by_action'])
        check=r['motion_review']['versions'][0]
        self.assertEqual(check['disputed'],r['steps'])
        self.assertEqual(check['observations'],0)
        self.assertEqual(check['status'],'conflicting_measurements')
        self.assertEqual(retain([],r),[])

    def test_short_trial_cannot_promote_a_rule(self):
        c=WorldCell('parallel','one',444,layout='open')
        c.scope=replace(c.scope,goal=add(c.item,(1.,0.,0.)))
        r=self.study(c)
        self.assertEqual(r['motion_review']['versions'][0]['status'],'insufficient_evidence')
        self.assertEqual(retain([],r),[])

    def test_replay_rejects_relabelled_trials_and_unearned_credit(self):
        r=self.study(WorldCell('parallel','test',444,layout='open',change='contact'))
        for fault in ('scope','order','reading','credit','forecast','missing'):
            d=deepcopy(r)
            pair=d['motion_review']['pairs'][0]
            if fault=='scope':
                pair['raw'][1][-1]['reading']['query']['body']='hand'
            elif fault=='order':
                pair['raw'].reverse()
            elif fault=='reading':
                pair['raw'][0][-1]['reading']['object_motion'][1]+=.0001
            elif fault=='credit':
                d['motion_review']['versions'][1]['item']['corrected']+=1
            elif fault=='forecast':
                d['events'][d['steps'][-1]-1]['previous_forecast']['version']=2
            else:
                del d['motion_review']
            with self.assertRaises(ValueError):
                replay_world(d,[])

    def test_reopen_and_discuss_without_more_trials(self):
        with tempfile.TemporaryDirectory() as work:
            folder=Path(work)
            cell=WorldCell('parallel','reopen',444,change='contact',layout='open')
            r=Intelligence.imagine(cell.scope,cell.sample,journal=Worlds(folder))
            with patch('motion_review.collect',side_effect=AssertionError('repeated branch')):
                self.assertEqual(r,Worlds(folder).latest())
                self.assertFalse(Intelligence.think(r,step=5)['command_ready'])
                question='помогло ли исправление прогноза'
                reply=answer_world(SimpleNamespace(folder=folder),question+'?',question)
                self.assertIn('сравнил оба прогноза',reply)
                self.assertIsNone(answer_world(SimpleNamespace(folder=folder),'как дела','как дела'))
