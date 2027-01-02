# SPDX-License-Identifier: AGPL-3.0-only
"""После отказа старого способа. Наблюдатели не получают задания и ожидаемых кадров."""
from dataclasses import replace
from pathlib import Path
import tempfile
import sys
from unittest import TestCase

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/p) for p in (
    'BOGOM-CORE/v2','BOGOM-INTELLIGENCE','BOGOM-INTELLIGENCE/gpu/text3d','BOGOM-MOTION')]

from intelligence import Intelligence
from information_memory import Scope
from inner_goals import Reference
from inner_memory import Trace
from inner_detour import assess
from semantic_dialogue import Conversation

A = ('открыть','поднять','сместить','включить')
GOAL = {'свет':True}
ROOTS = ('камера','линия')
OLD = Scope('плата','модуль','гнездо','режим','линейка','вчера','ход')
S = replace(OLD,event='сегодня')


class Panel:
    def __init__(self,prep,visible=False):
        self.prep,self.visible = prep,visible
        self.spent = 0
        self.calls = []
        self.ref = Reference('эффект',self.check,True,True,True)

    def trace(self,q,frames):
        self.spent += len(q.ticks)+1
        self.calls.append((q.ticks,q.root,q.ticket))
        return Trace(q.ticket,q.scope,q.root,q.ticks,tuple(frames),True,True,True,True)

    def read(self,q):
        rows = []
        for i in range(len(q.ticks)+1):
            part = q.ticks[:i]
            rows.append(dict(свет=part[:len(self.prep)+1]==self.prep+(A[-1],),
                             фаза=int(part==self.prep and self.visible),цел=True))
        return self.trace(q,rows)

    def check(self,q):
        steps = self.prep+(A[-1],)
        ok = True
        rows = [dict(свет=False,фаза=0,цел=True)]
        for i,a in enumerate(q.ticks):
            if i<len(steps):
                ok = ok and a==steps[i]
            rows.append(dict(свет=ok and i+1>=len(steps),
                             фаза=int(self.visible and ok and i+2==len(steps)),цел=True))
        return self.trace(q,rows)


class Recovery(TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)/'profile'

    def api(self):
        return Intelligence.inner_world(self.folder)

    def prepare(self,prep=A[1:2],visible=False,**options):
        old = Panel(A[:1],True)
        self.options = dict(limit=3,checks=32,preserve={'цел':True})
        self.options.update(options)
        api = self.api()
        e = api.learn('Лампа',OLD,A,old.read,roots=ROOTS,depth=0)['episode']
        r = api.solve_task(e,OLD,GOAL,old.read,reference=old.ref,**self.options)
        self.assertEqual(r['status'],'verified_on_copy')
        self.source = r['episode']
        self.b = Panel(prep,visible)
        self.e = api.learn('Лампа',S,A,self.b.read,roots=ROOTS,depth=0)['episode']
        self.b.spent = 0
        self.b.calls.clear()

    def run_search(self,limit=4096,episode='initial'):
        previous = self.b.spent
        r = self.api().recover_task(self.e if episode=='initial' else episode,S,self.b.read,
                                    reference=self.b.ref,budget=limit)
        self.assertLessEqual(r['spent'],limit)
        self.assertEqual(r['spent'],self.b.spent-previous)
        self.assertFalse(r['executable'])
        return r

    def test_solver_finds_hidden_history(self):
        self.prepare(A[1:3])
        api = self.api()
        self.assertEqual(api.plan_task(self.e,S,GOAL,**self.options)['status'],'no_plan')
        r = api.solve_task(self.e,S,GOAL,self.b.read,reference=self.b.ref,**self.options)
        self.assertEqual(r['status'],'verified_on_copy')
        self.assertEqual(r['spent'],self.b.spent)
        self.assertEqual(r['proposal']['actions'],list(A[1:]))
        self.assertEqual(r['proposal']['task']['goal'],GOAL)
        self.assertEqual(r['detour']['checkpoint']['kind'],'history')
        self.assertIsNone(r['detour']['checkpoint']['condition'])
        self.assertEqual(api.skill(r['skill'])['skill']['dependencies'],[self.source])
        self.assertEqual(api.plan_task(r['episode'],S,GOAL)['status'],'plan')
        report = self.api().recovery_result(r['episode'],S)
        self.assertEqual(report['total'],self.b.spent)
        self.assertEqual([x[0] for x in self.b.calls[-3:]],[A[1:]]*3)
        self.assertEqual(len(set(x[2] for x in self.b.calls)),len(self.b.calls))
        self.assertEqual(self.api().pending_recoveries,())

    def test_prior_effect_now_visible(self):
        self.prepare(visible=True)
        d = self.run_search()
        step = d['detour']
        self.assertEqual(step['method'],'graph')
        self.assertEqual(step['checkpoint']['condition'],{'фаза':1})
        self.assertEqual(step['checkpoint']['finish'],['включить'])
        events = self.api().memory.get(step['episode'])
        intent = events.active('inner_detour_plan')[1]
        effect = events.active('inner_detour_observation')[1]
        self.assertLess(intent.number,effect.number)
        self.assertEqual(intent.data['intermediate']['prepare'],['поднять'])
        self.assertEqual(d['spent'],27)

    def test_shorter_prefix_is_checked_again(self):
        self.prepare(('нет',))
        class Short(Panel):
            def read(self,q):
                return self.trace(q,[dict(свет=q.ticks[:n][:2]==(A[1],A[0]),фаза=0,цел=True)
                                     for n in range(len(q.ticks)+1)])
            def check(self,q):
                return self.read(q)
        self.b = Short(('нет',))
        r = self.run_search()
        self.assertEqual(r['status'],'verified_on_copy')
        self.assertEqual(r['proposal']['actions'],[A[1],A[0]])
        row = self.api().recall(r['detour']['episode'])['detour']
        self.assertEqual(row['trials'][-1]['actions'],[A[1],A[0],A[-1]])
        self.assertEqual([x[0] for x in self.b.calls[-3:]],[(A[1],A[0])]*3)

    def test_preexisting_history_is_not_a_free_choice(self):
        self.prepare(A[:2],after=A[:1])
        r = self.run_search()
        self.assertEqual(r['status'],'verified_on_copy')
        self.assertEqual(r['proposal']['task']['after'],[A[0]])
        self.assertEqual(r['proposal']['actions'],[A[1],A[-1]])
        self.assertTrue(all(call[0]==(A[0],A[1],A[-1]) for call in self.b.calls[-3:]))

    def test_unchanged_never_replaces(self):
        self.prepare(A[:1],True)
        r = self.run_search()
        self.assertFalse(r['detour']['changed'])
        self.assertIsNone(r['detour']['checkpoint'])
        self.assertEqual(r['spent'],18)

    def test_old_step_mandatory_cannot_be_substituted(self):
        self.prepare(via=[{'фаза':1}],checks=6)
        d = self.run_search()
        self.assertEqual(d['status'],'check_limit')
        self.assertTrue(any(x['outcome']=='milestone_missing' and x['frames'][-1]['свет']
                            for x in d['detour']['trials']))
        self.assertEqual(self.api().skill(d['episode'])['status'],'no_skill')

    def test_order_and_all_frames_matter(self):
        spec = dict(goal={'ok':True},preserve={'safe':True},ordered=True,via=[{'x':1},{'x':1}])
        a = dict(ok=True,safe=True,x=1)
        self.assertEqual(assess(dict(spec,after=[]),[a])[0],'milestone_missing')
        self.assertEqual(assess(dict(spec,after=[]),[a,a])[0],'hit')
        self.assertEqual(assess(dict(spec,after=[]),[a,dict(a,safe=False),a])[0],'constraint_unmet')
        self.assertEqual(assess(dict(spec,after=[],via=[]),[dict(a,ok=1)])[0],'miss')

    def test_horizon_and_count(self):
        self.prepare(A[1:3],limit=2,checks=3)
        r = self.run_search()
        self.assertEqual(r['status'],'check_limit')
        self.assertTrue(all(len(x[0])<=2 for x in self.b.calls))
        self.assertEqual(len(r['detour']['trials']),4)
        self.assertNotIn(r['episode'],self.api().pending_recoveries)
        self.assertEqual(self.run_search(episode=r['episode'])['spent'],0)

    def test_pause_resume_and_fresh_confirmation(self):
        self.prepare(visible=True)
        self.assertEqual(self.run_search(8)['needed'],9)
        self.assertEqual(self.api().pending_recoveries,())
        a = self.run_search(9)
        self.assertEqual(a['status'],'budget')
        self.assertEqual(self.api().pending_recoveries,(a['episode'],))
        b = self.run_search(9,None)
        self.assertEqual(b['status'],'budget')
        self.assertEqual(self.api().recovery_result(b['episode'],S)['status'],'found')
        d = self.api().continue_task(b['episode'],S,self.b.read,reference=self.b.ref,budget=9)
        self.assertEqual(d['status'],'verified_on_copy')
        self.assertEqual(d['total'],27)
        self.assertEqual(self.b.spent,27)
        self.assertEqual(self.run_search(episode=d['episode'])['status'],'already_checked')
        self.assertEqual(self.run_search(episode=a['episode'])['status'],'superseded')

    def test_pause_during_relearn(self):
        self.prepare()
        d = self.run_search(18)
        self.assertEqual(d['status'],'budget')
        self.assertEqual(self.api().recall(d['episode'])['status'],'budget')
        self.assertEqual(self.api().resume(d['episode'],S,self.fail)['status'],'reference_unverified')
        end = self.run_search(4096,None)
        self.assertEqual(end['status'],'verified_on_copy')
        self.assertEqual(end['total'],self.b.spent)

    def test_wrong_event_or_lost_calibration(self):
        self.prepare()
        for attr in ('body','subject','mount','event','configuration','window','calibration'):
            scope = replace(S,**{attr:'замена'})
            r = self.api().recover_task(self.e,scope,self.fail,reference=self.b.ref)
            self.assertEqual(r['status'],'changed')
        for ref in (None,replace(self.b.ref,root='иная'),replace(self.b.ref,current=False),
                    replace(self.b.ref,paired=False),replace(self.b.ref,read=self.b.read)):
            r = self.api().recover_task(self.e,S,self.b.read,reference=ref)
            self.assertEqual(r['status'],'reference_unverified')
        self.assertFalse(self.b.calls)

    def test_cut_between_discovery_and_use(self):
        self.prepare(visible=True)
        self.run_search(18)
        self.b.prep = ('вне',)
        r = self.run_search(4096,None)
        self.assertEqual(r['status'],'inconsistent')
        self.assertEqual(self.api().skill(r['episode'])['status'],'no_skill')

    def test_false_observer_and_stale_ticket(self):
        self.prepare()
        other = Panel(A[:1],True)
        r = self.api().recover_task(self.e,S,self.b.read,reference=other.ref)
        self.assertEqual(r['status'],'reference_conflict')
        self.assertEqual(self.api().skill(r['episode'])['status'],'no_skill')
        self.prepare()
        def bad(q):
            return replace(self.b.read(q),ticket='раньше')
        self.assertEqual(self.api().recover_task(self.e,S,bad,reference=self.b.ref)['status'],'wrong_request')

    def test_revoke_between_probes_and_after_success(self):
        self.prepare()
        self.run_search(9)
        self.api().withdraw_skill(self.source,'отзыв')
        self.assertEqual(self.run_search(episode=None)['status'],'basis_changed')
        self.prepare()
        r = self.run_search()
        self.api().withdraw_skill(self.source,'неверная область')
        self.assertEqual(self.api().skill(r['skill'])['status'],'withdrawn')
        self.assertNotEqual(self.api().recovery_result(r['episode'],S)['status'],'verified_on_copy')

    def test_new_task_restrictions_and_no_reference(self):
        self.prepare()
        for options in (dict(limit=1),dict(via=[{'фаза':1}]),dict(checks=2)):
            d = self.api().solve_task(self.e,S,GOAL,self.fail,budget=0,reference=self.b.ref,
                                      **dict(self.options,**options))
            self.assertNotIn('detour',d)
        self.assertFalse(self.b.calls)

    def test_dialogue_only_reads(self):
        self.prepare()
        r = self.run_search()
        before = self.api().memory.get(r['episode'])
        reply = Conversation(self.folder).intent('Как ты нашёл другой путь в модели «Лампа»?')
        self.assertIn('той же цели',reply)
        self.assertIn('поднять → включить',reply)
        self.assertEqual(self.api().memory.get(r['episode']),before)

    def test_withdrawal_inside_first_read(self):
        self.prepare()
        def drop(q):
            self.api().withdraw_skill(self.source,'отзыв во время чтения')
            return self.b.read(q)
        r = self.api().recover_task(self.e,S,drop,reference=self.b.ref)
        self.assertEqual((r['status'],r['spent']),('basis_changed',3))
        self.assertEqual(self.b.spent,3)

    def test_must_restore_in_the_same_context(self):
        self.prepare()
        a = self.run_search(9)
        api = self.api()
        self.assertEqual(api.recover_task(None,OLD,self.fail,reference=self.b.ref)['status'],'empty')
        self.assertEqual(api.recover_task(None,S,self.fail,reference=replace(
            self.b.ref,root='чужой'))['status'],'reference_unverified')
        self.assertEqual(api.pending_recoveries,(a['episode'],))
        api.withdraw(a['episode'],'устарело')
        self.assertEqual(api.pending_recoveries,())

    def test_concurrent_claim_and_crash(self):
        self.prepare()
        def interrupted(q):
            self.assertEqual(self.run_search()['status'],'superseded')
            raise InterruptedError()
        with self.assertRaises(InterruptedError):
            self.api().recover_task(self.e,S,interrupted,reference=self.b.ref)
        self.assertEqual(self.api().latest('Лампа')['status'],'unfinished')
        self.assertEqual(self.api().pending_recoveries,())
        self.assertEqual(self.run_search()['status'],'superseded')

    def test_lost_reference_at_final_execution(self):
        self.prepare(visible=True)
        self.run_search(18)
        other = Panel(A[:1],True)
        d = self.api().recover_task(None,S,self.b.read,reference=other.ref)
        self.assertEqual(d['status'],'reference_conflict')
        self.assertEqual(self.api().skill(d['episode'])['status'],'no_skill')
        self.assertEqual(self.api().recovery_result(d['episode'],S)['status'],'reference_conflict')

    def test_cannot_infer_across_subjects(self):
        self.prepare()
        api = self.api()
        s = replace(S,subject='похожая вещь')
        e = api.learn('Лампа',s,A,self.b.read,roots=ROOTS,depth=0)['episode']
        r = api.recover_task(e,s,self.fail,reference=self.b.ref)
        self.assertEqual(r['status'],'no_failed_method')

    def test_lesson_recovery_after_restart(self):
        from test_inner_outlook import A as keys, Board, goal, R, S as scope
        class Longer(Board):
            def reply(self,q,numbers):
                if q.ticks[:3]==('а','г','лево'):
                    numbers[3:] = [3]*(len(numbers)-3)
                return super().reply(q,numbers)
        api = self.api()
        for i,k in enumerate(keys[:4]):
            example = replace(scope,event='тогда'+str(i),subject='образец'+str(i))
            b = Board(k)
            r = api.learn('Пример'+str(i),example,keys,b.read,roots=R,depth=0,budget=4096)
            api.check(r['episode'],example,[k,'лево'],b.read,budget=4096)
        b = Longer()
        e = api.learn('Пульт',scope,keys,b.read,roots=R,depth=0)['episode']
        for n in (1,2):
            e = api.solve_task(e,scope,goal(n),b.read,reference=b.reference,skills=[])['episode']
        key = api.start_project(e,scope,budget=4096)['project']
        for _ in range(3):
            self.assertEqual(self.api().resume_project(scope,b.read,reference=b.reference)['status'],'probed')
        failed = self.api().resume_project(scope,b.read,reference=b.reference)
        self.assertEqual(failed['status'],'not_acquired')
        self.assertEqual(self.api().pending_recoveries,(failed['episode'],))
        d = self.api().recover_task(None,scope,b.read,reference=b.reference,budget=8192)
        self.assertEqual(d['status'],'verified_on_copy')
        self.assertEqual(d['proposal']['actions'],['а','г','лево'])
        self.assertEqual(d['proposal']['task']['goal'],goal(3))
        self.assertEqual(self.api().project_status(key)['status'],'not_acquired')
        self.assertEqual(self.api().pending_recoveries,())
        row = self.api().recall(d['detour']['episode'])['detour']
        self.assertEqual(len(row['seed']['skipped']),3)
        self.assertFalse(any(t['actions'] in row['seed']['skipped'] for t in row['trials']))
