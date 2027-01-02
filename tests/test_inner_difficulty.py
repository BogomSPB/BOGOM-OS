# SPDX-License-Identifier: AGPL-3.0-only
"""Самостоятельная практика. Цена, реальная проверка и область применимости."""
from dataclasses import replace
from pathlib import Path
import shutil
import sys
import tempfile
from unittest import TestCase

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/p) for p in (
    'BOGOM-CORE/v2','BOGOM-INTELLIGENCE','BOGOM-INTELLIGENCE/gpu/text3d','BOGOM-MOTION')]

from intelligence import Intelligence
from information_memory import Scope
from inner_goals import Reference
from inner_memory import Trace
from inner_request import RequestOrigin
from semantic_dialogue import Conversation

A = ('сдвиг','лево','право','поворот')
S = Scope('плата','рама','стол','схема','шкала','старт','такт')
OLD = replace(S,subject='образец',event='раньше')
R = ('проекция','срез')


def goal(i):
    return {'номер':i}


def board(q,cap=4):
    prefix = ''
    result = 0
    rows = [goal(0)]
    for action in q.ticks:
        k = A.index(action)
        if not result:
            if k in (0,3):
                prefix = (prefix+str(k))[-3:]
            else:
                level = (4 if cap>=4 and prefix.endswith('300') else
                         3 if cap>=3 and prefix.endswith('33') else
                         2 if cap>=2 and prefix.endswith('0') else 1)
                result = 2*(level-1)+k
        rows.append(goal(result))
    return Trace(q.ticket,q.scope,q.root,q.ticks,tuple(rows),True,True,True,True)


def witness(q,cap=4):
    t = q.ticks
    n = next((i for i,x in enumerate(t) if x in A[1:3]),len(t))
    modes = [(),A[:1],(A[3],A[3]),(A[3],A[0],A[0])]
    rank = max(k for k,u in enumerate(modes[:cap]) if not k or t[max(0,n-len(u)):n]==u)
    rows = tuple(goal(0 if i<=n else 2*rank+A.index(t[n])) for i in range(len(t)+1))
    return Trace(q.ticket,q.scope,q.root,t,rows,True,True,True,True)


REF = Reference('приёмник',witness,True,True,True)


class Difficulty(TestCase):
    @classmethod
    def setUpClass(cls):
        saved = tempfile.TemporaryDirectory()
        cls.addClassCleanup(saved.cleanup)
        cls.base = Path(saved.name)
        api = Intelligence.inner_world(cls.base/'origin')
        row = api.learn('Архив',OLD,A,board,roots=R,budget=4096,depth=0)
        for word in ('01','331','3001'):
            row = api.check(row['episode'],OLD,[A[int(i)] for i in word],board,budget=4096)
            assert row['status']=='model'
        cls.archive = row['episode']
        e = api.learn('Пульт',S,A,board,roots=R,depth=0)['episode']
        cls.stages = {0:e}
        for n in (1,2,3,4):
            path = cls.base/('level'+str(n))
            shutil.copytree(cls.base/('origin' if n==1 else 'level'+str(n-1)),path)
            api = Intelligence.inner_world(path)
            d = api.train_difficulty(e,S,board,reference=REF)
            assert d['status']=='verified_on_copy',d
            e = d['episode']
            cls.stages[n] = e

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.start(0)

    def start(self,n):
        path = self.root/str(n)
        if not path.exists():
            shutil.copytree(self.base/('level'+str(n) if n else 'origin'),path)
        self.folder = path
        self.api = Intelligence.inner_world(path)
        self.e = self.stages[n]

    def request(self,i,**kw):
        o = RequestOrigin('м'+str(i),'Ира','Лев','опыт','разговор',True)
        d = self.api.record_request(self.e,S,goal(i),replace(o,**kw))
        self.assertIn(d['status'],('recorded','already_recorded'))
        return d['request']

    def step(self,read=board,reference=REF,**kw):
        d = self.api.train_difficulty(self.e,S,read,reference=reference,**kw)
        self.e = d.get('episode',self.e)
        return d

    def test_self_generated_growth_spending_and_restart(self):
        self.start(4)
        for _ in range(4):
            d = self.step()
            self.assertEqual(d['status'],'verified_on_copy')
            self.assertFalse(d['executable'])
            self.assertEqual(d['proposal']['cost'],d['spent'])
            self.api = Intelligence.inner_world(self.folder)
        h = self.api.difficulty_history(self.e,S)
        self.assertEqual(h['counts'],[2]*4)
        self.assertEqual(h['mastered'],4)
        self.assertEqual([x['selected'] for x in h['events']],[1,1,2,2,3,3,4,4])
        self.assertEqual([x['points'] for x in h['events']],[1]*8)
        self.assertEqual(h['spent'],sum(x['spent'] for x in h['events']))
        self.assertEqual(self.step(self.fail)['status'],'covered')
        self.assertEqual(self.api.plan_task(self.e,S,goal(8),skills=[])['status'],'plan')

    def test_plan_is_read_only_and_forecast_is_not_achievement(self):
        self.start(2)
        before = self.api.memory.get(self.e)
        p = self.api.plan_difficulty(self.e,S)
        self.assertEqual((p['reason'],p['level'],p['mastered']),('advance',2,1))
        self.assertFalse(p['observed'] or p['executable'])
        self.assertEqual(p['spent'],0)
        self.assertEqual(self.api.memory.get(self.e),before)
        self.assertEqual(self.api.plan_task(self.e,S,p['goal'],skills=[])['status'],'no_plan')

    def test_plan_frozen_before_payment(self):
        self.start(2)
        origin = self.e
        proposal = self.api.plan_difficulty(origin,S)
        cost = []
        def check(q):
            intent = self.api.memory.get(origin).active('inner_difficulty_intent')[0].data
            self.assertEqual(intent['proposal'],proposal)
            self.assertFalse(hasattr(q,'level') or hasattr(q,'goal'))
            cost.append(len(q.ticks)+1)
            return board(q)
        def external(q):
            cost.append(len(q.ticks)+1)
            return witness(q)
        d = self.step(check,replace(REF,read=external))
        self.assertEqual(d['spent'],sum(cost))
        self.assertEqual(d['attempt']['actual'],2)
        self.assertEqual(d['mastered'],1)
        self.assertEqual(self.api.skill(d['attempt']['skill'])['status'],'available')
        history = self.api.practice_history(self.e,S)
        self.assertEqual([r['role'] for r in history['records'][-2:]],
                         ['difficulty_trial','difficulty_verification'])
        self.assertEqual(len(self.api.difficulty_history(self.e,S)['events']),3)

    def test_repeated_success_and_reward_do_not_promote(self):
        for _ in range(2):
            d = self.api.solve_task(self.e,S,goal(1),board,reference=REF)
            self.e = d['episode']
        p = self.api.plan_difficulty(self.e,S)
        self.assertEqual((p['counts'],p['goal']),([1,0,0,0],goal(2)))
        self.assertEqual(self.step()['mastered'],1)

    def test_duplicate_endpoint_and_shortcut(self):
        def read(q):
            return replace(board(q),frames=tuple(dict(y,копия=y['номер']) for y in board(q).frames))
        def external(q):
            return replace(witness(q),frames=tuple(dict(y,копия=y['номер']) for y in witness(q).frames))
        e = self.api.learn('Дубль',S,A,read,roots=R,depth=0)['episode']
        for target in (goal(1),{'копия':1}):
            e = self.api.solve_task(e,S,target,read,reference=replace(REF,read=external))['episode']
        h = self.api.difficulty_history(e,S)
        self.assertEqual(h['counts'],[1,0,0,0])
        self.assertEqual(self.api.plan_difficulty(e,S)['level'],1)

    def test_long_setup_and_internal_only_are_not_mastery(self):
        self.e = self.api.solve_task(self.e,S,goal(1),board,reference=REF,after=[A[3]])['episode']
        self.e = self.api.solve_task(self.e,S,goal(2),board)['episode']
        self.assertEqual(self.api.plan_difficulty(self.e,S)['counts'],[0]*4)

    def test_no_reason_to_go_higher(self):
        self.start(2)
        self.request(1)
        self.request(2)
        self.assertEqual(self.step(self.fail)['status'],'covered')
        self.request(8)
        p = self.api.plan_difficulty(self.e,S)
        self.assertEqual(p['level'],2)
        self.assertIn(p['goal'],(goal(3),goal(4)))

    def test_learned_use_after_other_actions_needs_a_harder_test(self):
        self.start(4)
        for i in range(1,5):
            self.request(i)
        self.assertEqual(self.api.plan_difficulty(self.e,S)['status'],'covered')
        # Успешное решение после реальной предыстории расширяет область проверки.
        used = self.api.solve_task(self.e,S,goal(1),board,reference=REF,after=[A[3],A[0],A[3]])
        self.assertEqual(used['status'],'verified_on_copy')
        self.e = used['episode']
        p = self.api.plan_difficulty(self.e,S)
        self.assertEqual((p['start_limit'],p['level'],p['counts']),(3,3,[2,2,0,0]))
        self.assertTrue(p['inferred_start'])
        self.assertEqual(p['risk']['after']+p['risk']['actions'],p['word'])
        self.assertNotEqual(p['risk']['expected'],p['risk']['alternative'])
        self.assertIn('знакомый способ',Conversation(self.folder).intent(
            'Какую сложность обучения выберешь в модели «Пульт»?'))
        self.assertEqual(self.api.plan_difficulty(self.e,S,start_limit=0)['status'],'covered')
        self.assertTrue(self.api.withdraw_skill(used['skill'],'отзыв предыстории'))
        self.assertEqual(self.api.plan_difficulty(self.e,S)['status'],'covered')

    def test_unseen_start_changes_a_short_task(self):
        self.start(4)
        for i in (1,2,3,4):
            self.request(i)
        e = self.e
        before = self.api.plan_task(e,S,goal(1),after=[A[3],A[3]],skills=[])
        self.assertEqual(before['actions'],[A[1]])
        for level in (3,3,4):
            d = self.step(start_limit=6)
            self.assertEqual(d['attempt']['actual'],level)
        self.assertEqual(self.api.plan_difficulty(self.e,S,start_limit=6)['status'],'covered')
        after = self.api.plan_task(self.e,S,goal(1),after=[A[3],A[3]],skills=[])
        self.assertEqual(after['status'],'plan')
        self.assertNotEqual(after['actions'],before['actions'])
        self.assertEqual(self.api.difficulty_history(self.e,S)['mastered'],3)
        for size in (-1,True,33):
            with self.assertRaises(ValueError):
                self.api.plan_difficulty(self.e,S,start_limit=size)
        solved = self.api.solve_task(self.e,S,goal(1),board,reference=REF,after=[A[3],A[3]],skills=[])
        self.assertEqual(solved['status'],'verified_on_copy')
        self.assertEqual(solved['proposal']['actions'],after['actions'])

    def test_deferred_task_has_priority(self):
        self.assertEqual(self.api.defer_task(self.e,S,goal(2))['status'],'ready_now')
        self.assertEqual(self.api.defer_task(self.e,S,goal(8))['status'],'deferred')
        d = self.step(self.fail)
        self.assertEqual((d['spent'],d['status']),(0,'task_pending'))

    def test_unknown_demand_no_substitution(self):
        self.request(99)
        self.assertEqual(self.step(self.fail)['status'],'no_target')

    def test_withdrawn_or_unbound_history(self):
        t = self.request(1)
        self.api.withdraw_request(self.e,S,t,author='Ира',conversation='опыт')
        self.request(2,linked=False)
        self.assertEqual(self.step(self.fail)['status'],'no_history')

    def test_mixed_and_duplicate_requests(self):
        self.request(2)
        self.request(2)
        self.request(1,recipient='Лена')
        self.assertEqual(self.step(self.fail)['status'],'mixed_history')
        p = self.api.plan_difficulty(self.e,S,stream=('разговор','опыт','Ира','Лев'))
        self.assertEqual(len(p['history']),1)
        self.assertEqual(p['goal'],goal(2))

    def test_miss_leads_to_review_once(self):
        self.start(2)
        d = self.step(lambda q:board(q,1),replace(REF,read=lambda q:witness(q,1)))
        self.assertEqual(d['status'],'not_acquired')
        self.assertIsNone(d['attempt']['actual'])
        self.assertFalse(d['attempt']['points'])
        self.assertEqual(d['spent'],9)
        review = self.step(lambda q:board(q,1),replace(REF,read=lambda q:witness(q,1)))
        self.assertEqual((review['proposal']['level'],review['proposal']['reason']),(1,'review'))
        self.assertEqual(review['counts'],[2,0,0,0])
        self.assertEqual(self.step(self.fail)['status'],'covered')

    def test_conditional_transfer_requires_fresh_reference(self):
        self.start(2)
        for ref in (None,replace(REF,current=False),replace(REF,paired=False),
                    replace(REF,root=' Срез '),replace(REF,independent=False)):
            d = self.step(self.fail,ref)
            self.assertEqual((d['status'],d['spent']),('reference_unverified',0))
        self.assertEqual(self.step(board,replace(REF,read=board))['status'],'reference_unverified')
        self.assertEqual(self.step(board,replace(REF,read=lambda q:witness(q,1)))['status'],'reference_conflict')
        self.assertEqual(self.api.skill(self.e)['status'],'no_skill')

    def test_wrong_path_or_reset(self):
        r = self.step(lambda q:replace(board(q),reset=False))
        self.assertEqual(r['status'],'no_reset')
        self.start(1)
        r = self.step(lambda q:replace(board(q),same_path=False))
        self.assertEqual(r['status'],'path_unverified')

    def test_budget_and_options(self):
        self.start(2)
        p = self.api.plan_difficulty(self.e,S)
        self.assertEqual(self.step(self.fail,budget=p['cost']-1)['status'],'budget')
        self.assertEqual(self.step(budget=p['cost'])['spent'],p['cost'])
        for bad in (dict(limit=0),dict(limit=5),dict(window=True),dict(budget=-1)):
            with self.assertRaises(ValueError):
                self.api.plan_difficulty(self.e,S,**bad)

    def test_withdrawal_changes_frontier_but_history_survives(self):
        self.start(4)
        h = self.api.difficulty_history(self.e,S)
        self.assertEqual(h['mastered'],2)
        self.assertTrue(self.api.withdraw_skill(h['events'][0]['skill'],'проверка'))
        new = self.api.difficulty_history(self.e,S)
        self.assertEqual(new['mastered'],0)
        self.assertEqual(len(new['events']),4)
        self.assertFalse(new['events'][0]['valid'])
        self.assertEqual(self.api.plan_difficulty(self.e,S)['level'],1)
        self.assertEqual(self.step()['mastered'],2)

    def test_no_transfer_to_another_body_or_superseded_version(self):
        original = self.e
        self.step()
        self.assertEqual(self.api.plan_difficulty(original,S)['status'],'superseded')
        self.assertEqual(self.api.plan_difficulty(self.e,OLD)['status'],'changed')
        new = replace(S,body='рука')
        e = self.api.learn('Рука',new,A,board,roots=R,depth=0)['episode']
        self.assertEqual(self.api.difficulty_history(e,new)['counts'],[0]*4)
        self.assertEqual(self.api.plan_difficulty(e,new,examples=[self.archive])['status'],'example_unavailable')

    def test_no_current_archive_no_transfer(self):
        self.start(2)
        self.api.withdraw(self.archive,'источник отозван')
        self.assertEqual(self.api.plan_difficulty(self.e,S,examples=[self.archive])['status'],
                         'example_unavailable')
        self.assertEqual(self.step(self.fail)['status'],'covered')

    def test_future_investment_preserves_late_exam(self):
        self.request(1)
        d = self.api.invest_future(self.e,S,board,reference=REF)
        self.e = d['episode']
        self.assertEqual(self.step(self.fail)['status'],'assessment_pending')
        for i in range(6):
            self.request(1,message='п'+str(i))
        self.e = self.api.assess_future(self.e,S,board,reference=REF)['episode']
        p = self.api.plan_difficulty(self.e,S)
        self.assertEqual((p['status'],p['counts']),('covered',[1,0,0,0]))

    def test_dialogue(self):
        self.start(2)
        before = self.api.memory.get(self.e)
        question = 'Какую сложность обучения выберешь в модели «Пульт»?'
        self.assertIn('уровень 2',Conversation(self.folder).intent(question))
        self.assertIn('уровень 1',Conversation(self.folder).intent('Какой уровень освоен в модели «Пульт»?'))
        self.assertEqual(self.api.memory.get(self.e),before)
        self.step()
        out = Conversation(self.folder).intent('Как менялась сложность в модели «Пульт»?')
        self.assertIn('1 → 1 → 2',out)
