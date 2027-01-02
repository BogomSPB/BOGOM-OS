# SPDX-License-Identifier: AGPL-3.0-only
"""Решение на копии, включая одинаковое прошлое и разные продолжения."""
from dataclasses import replace
from pathlib import Path
import shutil
import sys
import tempfile
from unittest import TestCase
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/p) for p in (
    'BOGOM-CORE/v2','BOGOM-INTELLIGENCE','BOGOM-INTELLIGENCE/gpu/text3d','BOGOM-MOTION')]

from intelligence import Intelligence
from inner_goals import Reference
from inner_memory import Trace
from inner_outlook import Outlook, decide
from semantic_dialogue import Conversation
from semantic_memory import encode
from test_inner_difficulty import goal, R, S


class Choice(TestCase):
    def menu(self,n,price=10):
        return [dict(word=[str(i)],price=3,
                     results=[(encode([int(i==j)]),price if i==j else 3,i==j)
                              for j in range(n+1)]) for i in range(n)]

    def test_exact_value_and_lookahead(self):
        # Сразу решать невыгодно. Можно уточнить одну позицию, затем вторую.
        offers = self.menu(2)
        d = decide(offers,[],100,Outlook(33,14,2))
        self.assertEqual((d['action'],d['total'],d['denominator']),('probe',45,3))
        self.assertEqual(decide(offers,[],100,Outlook(33,14,0))['action'],'stop')
        self.assertEqual(decide(offers,[],100,Outlook(33,14,1))['action'],'stop')
        self.assertEqual(decide(offers,[],100,Outlook(31,14,2))['action'],'stop')

    def test_tie_never_spends(self):
        d = decide(self.menu(1),[],100,Outlook(22,6))
        self.assertEqual(d['action'],'stop')
        self.assertEqual(d['total'],12)

    def test_duplicates_do_not_buy_confidence(self):
        offers = self.menu(3)
        before = decide(offers,[],90,Outlook(31,8))
        for x in offers:
            x['results'].extend([x['results'][0]]*10)
        self.assertEqual(decide(offers,[],90,Outlook(31,8)),before)

    def test_permutation_and_remaining_resource(self):
        offers = self.menu(3)
        t = Outlook(50,10)
        d = decide(offers,[],100,t)
        for x in offers:
            x['results'].reverse()
        self.assertEqual(d['total'],decide(list(reversed(offers)),[],100,t)['total'])
        self.assertEqual(decide(offers,[],4,t)['status'],'budget')

    def test_silence_restricts_scenarios_but_is_not_failure(self):
        offers = self.menu(3)
        partial = [(['0'],[0],3),(['1'],[0],3)]
        d = decide(offers,partial,100,Outlook(60,12))
        self.assertEqual((d['action'],d['denominator'],d['remaining']),('probe',2,94))
        empty = decide(offers,partial+[(['2'],[0],3)],100,Outlook(60,12))
        self.assertEqual((empty['action'],empty['reason']),('stop','no_supported_path'))
        self.assertEqual(decide(offers,[(['2'],[2],3)],100,Outlook(60))['status'],'outside_model')

    def test_terms_are_bounded_integers(self):
        for bad in ((-1,), (True,), (2,1.3), (2,0,7), (0,0,False), (10**7,)):
            with self.assertRaises(ValueError):
                Outlook(*bad)


A = ('а','б','в','г','лево','право')
T = Outlook(600,24)


class Board:
    def __init__(self,active=None):
        self.active = active
        self.spent = 0
        self.reference = Reference('контроль',self.witness,True,True,True)

    def reply(self,q,numbers):
        self.spent += len(q.ticks)+1
        return Trace(q.ticket,q.scope,q.root,q.ticks,tuple(map(goal,numbers)),True,True,True,True)

    def read(self,q):
        rows = [0]
        armed = False
        for button in q.ticks:
            if rows[-1]:
                rows.append(rows[-1])
            elif button=='лево':
                rows.append(3 if armed else 1)
            elif button=='право':
                rows.append(2)
            else:
                armed = button==self.active
                rows.append(0)
        return self.reply(q,rows)

    def witness(self,q):
        t = q.ticks
        n = next((i for i,x in enumerate(t) if x in A[-2:]),len(t))
        answer = 0 if n==len(t) else 2 if t[n]=='право' else 3 if n and t[n-1]==self.active else 1
        return self.reply(q,[0 if i<=n else answer for i in range(len(t)+1)])


class Review(TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name)
        api = Intelligence.inner_world(cls.root/'base')
        for i,k in enumerate(A[:4]):
            scope = replace(S,subject='образец'+str(i),event='раньше'+str(i))
            b = Board(k)
            r = api.learn('Пример'+str(i),scope,A,b.read,roots=R,depth=0,budget=4096)
            r = api.check(r['episode'],scope,[k,'лево'],b.read,budget=4096)
            assert r['status']=='model'
        cls.archive = r['episode']
        b = Board()
        e = api.learn('Пульт',S,A,b.read,roots=R,depth=0,budget=4096)['episode']
        for target in (1,2):
            r = api.solve_task(e,S,goal(target),b.read,reference=b.reference,skills=[])
            assert r['status']=='verified_on_copy'
            e = r['episode']
        cls.e = e

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)/'profile'
        shutil.copytree(self.root/'base',self.path)
        self.b = Board()
        d = self.api().start_project(self.e,S,budget=4096,outlook=T)
        self.assertEqual((d['status'],d['goal']),('saved',goal(3)))
        self.token = d['project']

    def api(self):
        return Intelligence.inner_world(self.path)

    def step(self,**params):
        before = self.b.spent
        d = self.api().resume_project(S,self.b.read,reference=self.b.reference,budget=4096,**params)
        self.assertEqual(d['spent'],self.b.spent-before)
        self.assertFalse(d['executable'])
        return d

    def test_no_result_then_slow_success(self):
        self.b.active = 'г'
        for i in range(4):
            d = self.step()
            self.assertEqual((d['status'],d['spent']),('probed',9))
            self.assertEqual(d['decision']['denominator'],5-i)
            self.assertEqual(d['decision']['word'],[A[i],'лево'])
            self.assertEqual(self.api().project_status(self.token)['status'],'open')
        self.assertEqual(self.api().difficulty_history(self.e,S)['counts'],[2,0,0,0])
        r = self.step()
        self.assertEqual(r['status'],'verified_on_copy')
        self.assertEqual(r['attempt']['goal'],goal(3))
        self.assertEqual(r['attempt']['word'],['г','лево'])
        old = self.api().project_status(self.token)
        self.assertEqual((old['status'],old['probe_spent']),('completed',36))
        self.assertEqual(old['decision']['remaining'],4096-36)
        self.assertEqual(old['result']['spent']+old['probe_spent'],self.b.spent)

    def test_quit_preserves_goal_skill_and_trace(self):
        for _ in range(4):
            self.assertEqual(self.step()['status'],'probed')
        d = self.step()
        self.assertEqual((d['status'],d['spent']),('abandoned',0))
        api = self.api()
        self.assertEqual(api.next_project()['status'],'empty')
        self.assertEqual(api.skill(self.e)['status'],'available')
        self.assertEqual(api.train_difficulty(self.e,S,self.fail,reference=self.b.reference)['status'],
                         'abandoned')
        old = api.project_status(self.token)
        self.assertEqual(old['end']['reason'],'no_supported_path')
        self.assertEqual(old['saved']['goal'],goal(3))
        self.assertEqual(len(old['checks']),4)
        self.assertTrue(all(len(s['result']['responses'])==3 for s in old['checks']))

    def test_insufficient_economic_return_does_not_need_a_probe(self):
        path = self.path.parent/'small'
        shutil.copytree(self.root/'base',path)
        api = Intelligence.inner_world(path)
        key = api.start_project(self.e,S,outlook=Outlook(10,9))['project']
        self.assertIn('Остановился бы',Conversation(path).intent('Стоит ли продолжать работу?'))
        d = api.resume_project(S,self.fail,reference=self.b.reference)
        self.assertEqual((d['status'],d['decision']['reason']),('abandoned','alternative'))
        self.assertEqual(api.project_status(key)['probe_spent'],0)

    def test_dialogue_read_only_and_controls(self):
        before = self.api().memory.get(self.e)
        answer = Conversation(self.path).intent('Стоит ли продолжать занятие?')
        self.assertIn('цена проверки',answer.lower())
        self.assertEqual(self.api().memory.get(self.e),before)
        self.assertEqual(self.api().train_difficulty(self.e,S,self.fail,reference=self.b.reference)['status'],
                         'review_required')
        self.assertEqual(self.api().resume_project(S,self.fail,reference=self.b.reference,
                                                   budget=8)['status'],'budget')
        self.assertEqual(self.step(outlook=Outlook(3))['deferred'][0]['status'],'terms_changed')

    def test_slot_must_cover_only_the_chosen_step(self):
        self.b.active = 'а'
        def resume(budget):
            return self.api().resume_project(S,self.b.read,reference=self.b.reference,budget=budget)
        self.assertEqual(self.api().next_project()['cost'],9)
        self.assertEqual(resume(8)['needed'],9)
        self.assertEqual(self.b.spent,0)
        self.assertEqual(resume(9)['status'],'probed')
        self.assertEqual(self.b.spent,9)
        next_step = self.api().next_project()
        self.assertEqual(next_step['decision']['action'],'continue')
        price = next_step['cost']
        self.assertGreater(price,9)
        self.assertEqual(resume(price-1)['needed'],price)
        self.assertEqual(self.b.spent,9)
        self.assertEqual(resume(price)['status'],'verified_on_copy')
        self.assertEqual(self.b.spent,price+9)

    def test_stopping_does_not_require_a_free_paid_slot(self):
        for _ in range(4):
            self.step()
        spent = self.b.spent
        d = self.api().resume_project(S,self.fail,reference=self.b.reference,budget=0)
        self.assertEqual((d['status'],d['spent']),('abandoned',0))
        self.assertEqual(self.b.spent,spent)

    def test_no_automatic_cancellation_of_explicit_work(self):
        self.step()
        self.api().defer_task(self.e,S,goal(77))
        d = self.step()
        self.assertEqual(d['deferred'][0]['status'],'task_pending')
        self.assertEqual(self.api().project_status(self.token)['status'],'open')

    def test_new_context_unavailable_or_shared_reader(self):
        api = self.api()
        r = api.resume_project(replace(S,body='другое'),self.fail,reference=self.b.reference)
        self.assertEqual(r['status'],'changed')
        for ref in (None,replace(self.b.reference,current=False),replace(self.b.reference,root=R[0])):
            self.assertEqual(api.resume_project(S,self.fail,reference=ref)['status'],'reference_unverified')
        self.assertEqual(api.project_status(self.token)['checks'],[])

    def test_anchor_lost_between_rounds(self):
        self.step()
        self.api().withdraw(self.archive,'плохая привязка')
        d = self.step()
        self.assertEqual((d['status'],d['spent']),('waiting',0))
        self.assertEqual(d['deferred'][0]['status'],'basis_changed')

    def test_identical_unknown_signal_is_not_a_verdict(self):
        def unknown(q):
            return self.b.reply(q,[0,0,9])
        r = self.api().resume_project(S,unknown,reference=replace(self.b.reference,read=lambda q:unknown(q)))
        self.assertEqual(r['status'],'probed')
        self.assertEqual(self.step()['deferred'][0]['status'],'outside_model')
        self.assertEqual(self.api().project_status(self.token)['status'],'open')

    def test_reference_conflict_is_not_a_miss(self):
        self.b.reference = Board('а').reference
        api = self.api()
        d = api.resume_project(S,self.b.read,reference=self.b.reference)
        self.assertEqual((d['status'],d['spent']),('reference_conflict',9))
        self.assertEqual(api.next_project()['deferred'][0]['status'],'reference_conflict')
        self.assertEqual(api.project_status(self.token)['status'],'open')

    def test_stale_ticket_costs_only_first_reading(self):
        def stale(q):
            return replace(self.b.read(q),ticket='вчера')
        d = self.api().resume_project(S,stale,reference=self.b.reference)
        self.assertEqual((d['status'],d['spent']),('wrong_request',3))
        self.assertEqual(self.step()['deferred'][0]['status'],'wrong_request')

    def test_cancel_during_probe_stops_before_second_reading(self):
        def cancel(q):
            self.api().cancel_project(self.token,'отмена')
            return self.b.read(q)
        d = self.api().resume_project(S,cancel,reference=self.b.reference)
        self.assertEqual((d['status'],d['spent']),('basis_changed',3))
        self.assertEqual(self.api().project_status(self.token)['status'],'cancelled')
        self.assertEqual(self.step()['status'],'empty')

    def test_crash_after_reservation(self):
        def crash(q):
            state = self.api().project_status(self.token)['checks'][0]
            self.assertTrue(state['plan']['requests'])
            self.assertIsNone(state['result'])
            self.assertEqual(self.step()['deferred'][0]['status'],'unconfirmed')
            raise InterruptedError()
        with self.assertRaises(InterruptedError):
            self.api().resume_project(S,crash,reference=self.b.reference)
        self.assertEqual(self.step()['deferred'][0]['status'],'unconfirmed')

    def test_claim_after_another_process_already_paid(self):
        import inner_reconsider
        run = inner_reconsider.run
        def race(*args):
            with patch.object(inner_reconsider,'run',run):
                self.assertEqual(self.step()['status'],'probed')
            return run(*args)
        with patch.object(inner_reconsider,'run',race):
            r = self.api().resume_project(S,self.fail,reference=self.b.reference)
        self.assertEqual((r['status'],r['spent']),('basis_changed',0))
        self.assertEqual(len(self.api().project_status(self.token)['checks']),1)
