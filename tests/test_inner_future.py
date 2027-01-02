# SPDX-License-Identifier: AGPL-3.0-only
"""Выбор до появления будущих задач. Прогноз, навык и проверка пользы разделены."""
from dataclasses import replace
from pathlib import Path
import shutil
import sys
import tempfile
from unittest import TestCase

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/path) for path in (
    'BOGOM-CORE/v2','BOGOM-INTELLIGENCE','BOGOM-INTELLIGENCE/gpu/text3d','BOGOM-MOTION')]

from intelligence import Intelligence
from information_memory import Scope
from inner_memory import Trace
from inner_goals import Reference
from inner_request import RequestOrigin
from inner_future import choose
from semantic_dialogue import Conversation

S = Scope('плата','рама','стол','схема','шкала','старт','такт')
OLD = replace(S,subject='образец',event='раньше')
A = ('контакт','замок','запись','печать','свет')
ROOTS = ('проекция','срез')
FIELDS = ('открыто','сохранено','светло','проверено')


def board(q,disabled=False):
    state = None
    def see():
        return {k:state==i for i,k in enumerate(FIELDS)}
    rows = [see()]
    for i,a in enumerate(q.ticks):
        if state is None:
            if a==A[4]:
                state = 2
            elif not disabled and i and q.ticks[i-1:i+1]==A[:2]:
                state = 0
            elif not disabled and i and q.ticks[i-1:i+1]==A[2:4]:
                state = 1
        elif state==0 and a==A[4]:
            state = 3
        rows.append(see())
    return Trace(q.ticket,q.scope,q.root,q.ticks,tuple(rows),True,True,True,True)


def witness(q):
    first = next((k for k in range(len(q.ticks)) if q.ticks[k]==A[4] or
                 (k and q.ticks[k-1:k+1] in (A[:2],A[2:4]))),len(q.ticks))
    rows = []
    for j in range(len(q.ticks)+1):
        a = None if j<=first else q.ticks[first]
        tested = a==A[1] and A[4] in q.ticks[first+1:j]
        rows.append(dict(zip(FIELDS,[a==A[1] and not tested,a==A[3],a==A[4],tested])))
    return Trace(q.ticket,q.scope,q.root,q.ticks,tuple(rows),True,True,True,True)


REF = Reference('приёмник',witness,True,True,True)


def archive(api,name,scope):
    old = api.learn(name,scope,A,board,roots=ROOTS,budget=512,depth=0)
    for word in (A[:2],A[2:4]):
        old = api.check(old['episode'],scope,word,board,budget=2048)
    assert old['status']=='model'
    return old['episode']


class Future(TestCase):
    @classmethod
    def setUpClass(cls):
        saved = tempfile.TemporaryDirectory()
        cls.addClassCleanup(saved.cleanup)
        cls.folder = Path(saved.name)/'original'
        api = Intelligence.inner_world(cls.folder)
        cls.old = archive(api,'Архив',OLD)
        cls.e = api.learn('Пульт',S,A,board,roots=ROOTS,budget=512,depth=0)['episode']

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)/'copy'
        shutil.copytree(self.folder,self.root)
        self.api = Intelligence.inner_world(self.root)

    def messages(self,series='01112303',episode=None,prefix='м',**options):
        for i,k in enumerate(series):
            origin = RequestOrigin(prefix+str(i),'Ира','Лев','опыт','разговор',True)
            d = self.api.record_request(episode or self.e,S,{FIELDS[int(k)]:True},replace(origin,**options))
            self.assertIn(d['status'],('recorded','already_recorded'))
        return d['request']

    def invest(self,series='01112303',observer=board,ref=REF,**kw):
        self.messages(series)
        return self.api.invest_future(self.e,S,observer,reference=ref,**kw)

    def test_choice_predicts_multiple_distinct_tasks_read_only(self):
        self.messages()
        before = self.api.memory.get(self.e)
        p = self.api.plan_future(self.e,S)
        self.assertEqual(p['choice'],'learn')
        self.assertIn(p['goal'],({'открыто':True},{'проверено':True}))
        self.assertEqual(p['word'][:2],list(A[:2]))
        chosen = p['offers'][p['selected']]
        self.assertEqual(len(chosen['cases'][1]['gained']),2)
        self.assertEqual(p['cost'],chosen['cases'][1]['cost'])
        self.assertEqual(self.api.plan_task(self.e,S,p['goal'])['status'],'no_plan')
        self.assertEqual(self.api.memory.get(self.e),before)
        self.assertFalse(p['adopted'] or p['observed'] or p['executable'])

    def test_no_history_or_permission_fabricated(self):
        self.assertEqual(self.api.plan_future(self.e,S)['status'],'no_history')
        self.messages('1',linked=False)
        self.assertEqual(self.api.plan_future(self.e,S)['status'],'no_history')
        self.messages(prefix='новое')
        self.assertEqual(self.api.plan_future(self.e,S,examples=[])['choice'],'familiar')
        self.assertEqual(self.api.plan_future(self.e,S,limit=1)['choice'],'familiar')
        self.assertEqual(self.api.plan_future(self.e,S,slots=1)['choice'],'familiar')
        self.assertEqual(self.api.plan_future(self.e,S,budget=6)['choice'],'familiar')
        self.assertEqual(self.api.plan_future(self.e,S,budget=5)['status'],'budget')
        for opts in (dict(limit=0),dict(slots=True),dict(window=17),dict(stream='один')):
            with self.assertRaises(ValueError):
                self.api.plan_future(self.e,S,**opts)

    def test_demand_changes_without_confusing_history_and_instructions(self):
        self.messages('11111102')
        self.assertEqual(self.api.plan_future(self.e,S)['word'],list(A[2:4]))
        self.messages('22222220',prefix='р')
        self.assertEqual(self.api.plan_future(self.e,S)['choice'],'familiar')
        self.assertEqual(self.api.plan_future(self.e,S,window=16)['word'],list(A[2:4]))
        self.assertFalse(self.api.request_history(self.e,S)['adopted'])
        self.assertEqual(self.api.plan_return(self.e,S)['status'],'empty')

    def test_repeated_cancelled_or_foreign_messages(self):
        token = self.messages('01')
        self.messages('01')
        self.assertEqual(len(self.api.plan_future(self.e,S)['history']),2)
        self.api.withdraw_request(self.e,S,token,author='Ира',conversation='опыт')
        self.assertEqual(len(self.api.plan_future(self.e,S)['history']),1)
        self.messages('2',prefix='ч',recipient='Саша')
        self.assertEqual(self.api.plan_future(self.e,S)['status'],'mixed_history')
        p = self.api.plan_future(self.e,S,stream=('разговор','опыт','Ира','Лев'))
        self.assertEqual(p['history'][0]['goal'],dict(открыто=True))
        self.api.leave_conversation(self.e,S,'Ира','опыт')
        self.assertEqual(self.api.plan_future(self.e,S)['status'],'no_history')

    def test_duplicate_models_and_other_bodies(self):
        self.messages()
        p = self.api.plan_future(self.e,S)
        copy = archive(self.api,'Копия',replace(S,subject='ещё',event='был'))
        other = self.api.plan_future(self.e,S,examples=[copy,self.old])
        self.assertEqual((len(other['sources']),other['offers']),(2,p['offers']))
        different = archive(self.api,'Смена',replace(S,body='иная',event='вчера',subject='чужой'))
        self.assertEqual(self.api.plan_future(self.e,S,examples=[different])['status'],'example_unavailable')
        self.assertEqual(self.api.plan_future(self.e,OLD)['status'],'changed')

    def test_urgent_work_has_priority(self):
        self.messages()
        self.assertEqual(self.api.defer_task(self.e,S,{'сохранено':True})['status'],'deferred')
        d = self.api.invest_future(self.e,S,self.fail,reference=REF)
        self.assertEqual((d['status'],d['spent']),('task_pending',0))

    def test_reject_stale_shared_missing_and_nonpaired(self):
        self.messages()
        before = self.api.memory.get(self.e)
        for ref in (None,replace(REF,independent=False),replace(REF,current=False),
                    replace(REF,paired=False),replace(REF,root=' Срез ')):
            d = self.api.invest_future(self.e,S,self.fail,reference=ref)
            self.assertEqual((d['status'],d['spent']),('reference_unverified',0))
        shared = self.api.invest_future(self.e,S,board,reference=replace(REF,read=board))
        self.assertEqual(shared['status'],'reference_unverified')
        self.assertEqual(self.api.memory.get(self.e),before)

    def test_intention_price_and_real_skill(self):
        self.messages()
        p = self.api.plan_future(self.e,S)
        paid = []
        def check(q):
            intent = self.api.memory.get(self.e).active('inner_future_intent')[0].data
            self.assertEqual(intent['proposal'],p)
            self.assertFalse(hasattr(q,'future') or hasattr(q,'proposal'))
            paid.append(len(q.ticks)+1)
            return board(q)
        def external(q):
            paid.append(len(q.ticks)+1)
            return witness(q)
        d = self.api.invest_future(self.e,S,check,reference=replace(REF,read=external))
        self.assertEqual(d['status'],'acquired')
        self.assertEqual((d['spent'],sum(paid)),(p['cost'],p['cost']))
        self.assertIsNone(d['utility'])
        self.assertFalse(d['executable'] or d['localised'])
        e = d['episode']
        other = Intelligence.inner_world(self.root)
        self.assertEqual(other.future_result(e,S),d)
        self.assertEqual(other.plan_task(e,S,dict(открыто=True))['actions'],list(A[:2]))
        self.assertEqual(other.plan_task(e,S,dict(проверено=True))['actions'],list(A[:2])+[A[4]])
        self.assertEqual(other.skill(e)['skill']['external'],'matched')
        roles = [r['role'] for r in other.practice_history(e,S)['records']]
        self.assertEqual(roles,['future_trial','future_verification'])
        self.assertEqual(other.future_result(self.e,S)['status'],'superseded')

    def test_late_exam_two_versions_frozen_before_observation(self):
        d = self.invest()
        e = d['episode']
        self.messages('01032',e,'п')
        wait = self.api.assess_future(e,S,self.fail,reference=REF)
        self.assertEqual((wait['status'],wait['received']),('waiting',5))
        self.messages('2222',e,'д')
        short = self.api.assess_future(e,S,self.fail,reference=REF,budget=1)
        self.assertEqual((short['status'],short['needed']),('budget',42))
        def actual(q):
            frozen = self.api.memory.get(q.episode).active('inner_intention')[0].data
            self.assertEqual(len(frozen['checks']),6)
            self.assertFalse(hasattr(q,'goal'))
            return board(q)
        exam = self.api.assess_future(e,S,actual,reference=REF,budget=42)
        s = exam['utility']
        self.assertEqual((s['before'],s['after'],s['lost'],s['net_if_familiar_succeeds']),(2,5,0,2))
        self.assertEqual(exam['spent'],42)
        self.assertFalse(self.api.memory.get(exam['episode']).active('inner_sample'))
        other = Intelligence.inner_world(self.root)
        self.assertEqual(other.future_result(exam['episode'],S),exam)
        self.assertEqual(other.assess_future(exam['episode'],S,self.fail,reference=REF)['spent'],0)
        self.assertTrue(other.withdraw_skill(e,'привязка'))
        self.assertEqual(other.future_result(exam['episode'],S)['status'],'basis_changed')

    def test_cancelled_first_event_cannot_be_replaced_by_later_success(self):
        e = self.invest()['episode']
        token = self.messages('1',e,'а')
        self.messages('000000',e,'б')
        self.api.withdraw_request(e,S,token,author='Ира',conversation='опыт')
        self.assertEqual(self.api.assess_future(e,S,self.fail,reference=REF)['status'],'invalid_followup')

    def test_equal_past_different_future_no_retrospective_reselection(self):
        d = self.invest()
        e = d['episode']
        other_root = self.root.parent/'twin'
        shutil.copytree(self.root,other_root)
        other = Intelligence.inner_world(other_root)
        for api,series,expected in [(self.api,'000000',5),(other,'111111',-1)]:
            self.api = api
            self.messages(series,e,'после')
            exam = api.assess_future(e,S,board,reference=REF)
            self.assertEqual(exam['investment'],d)
            self.assertEqual(exam['utility']['net_if_familiar_succeeds'],expected)
        self.assertEqual(other.plan_future(exam['episode'],S,window=6)['word'],list(A[2:4]))

    def test_familiar_success_and_late_loss_of_opportunity(self):
        d = self.invest('22222012')
        self.assertEqual((d['status'],d['now'],d['spent']),('familiar_done',1,6))
        self.messages('000002',d['episode'],'новое')
        summary = self.api.assess_future(d['episode'],S,board,reference=REF)
        self.assertEqual((summary['spent'],summary['utility']['after']),(6,1))

    def test_no_fallback_to_archived_success(self):
        inactive = lambda q:board(q,True)
        d = self.invest(observer=inactive,ref=replace(REF,read=lambda q:board(q,True)))
        self.assertEqual((d['status'],d['skill']),('not_acquired',None))
        self.assertEqual(self.api.skill(d['episode'])['status'],'no_skill')

    def test_conflict_blocks_skill(self):
        conflict = self.invest(ref=replace(REF,read=lambda q:board(q,True)))
        self.assertEqual(conflict['status'],'reference_conflict')
        self.assertEqual(self.api.skill(conflict['episode'])['status'],'no_skill')

    def test_false_reset(self):
        d = self.invest(observer=lambda q:replace(board(q),reset=False))
        self.assertEqual(d['status'],'no_reset')

    def test_bad_evaluation_does_not_count_as_success(self):
        d = self.invest()
        e = d['episode']
        self.messages('000000',e,'новое')
        different = self.api.assess_future(e,S,self.fail,reference=replace(REF,root='другой'))
        self.assertEqual(different['status'],'reference_unverified')
        bad = replace(REF,read=lambda q:replace(witness(q),ticket='другой'))
        result = self.api.assess_future(e,S,board,reference=bad)
        self.assertEqual(result['status'],'wrong_request')
        self.assertNotIn('utility',result)
        self.assertEqual(self.api.skill(e)['status'],'available')

    def test_confirmed_change_withdraws_only_the_dependent_skill(self):
        d = self.invest()
        e = d['episode']
        self.messages('000000',e,'потом')
        disabled = replace(REF,read=lambda q:board(q,True))
        r = self.api.assess_future(e,S,lambda q:board(q,True),reference=disabled)
        self.assertEqual(r['status'],'inconsistent')
        self.assertEqual(self.api.skill(e)['status'],'withdrawn')
        self.assertTrue(self.api.memory.get(e).active('inner_future_receipt'))
        self.assertEqual(self.api.recall(self.old,OLD)['status'],'model')

    def test_cost_of_a_missing_skill_and_refused_final_window(self):
        self.messages()
        p = self.api.plan_future(self.e,S)
        self.assertEqual(self.api.plan_future(self.e,S,budget=p['cost']-1)['word'],list(A[2:4]))
        d = self.api.invest_future(self.e,S,board,reference=REF,budget=p['cost'])
        self.assertEqual(d['spent'],p['cost'])
        self.assertEqual(self.api.future_result(d['episode'],OLD)['status'],'changed')
        self.messages('011122',d['episode'],'будущее')
        result = self.api.assess_future(d['episode'],S,self.fail,budget=512)
        self.assertEqual((result['status'],result['spent']),('reference_unverified',0))

    def test_withdrawn_basis(self):
        e = self.invest()['episode']
        self.api.withdraw(self.old,'отзыв архива')
        self.assertEqual(self.api.future_result(e,S)['status'],'basis_changed')
        self.assertTrue(self.api.memory.get(e).active('inner_future_receipt'))

    def test_dialogue(self):
        self.messages()
        before = self.api.memory.get(self.e)
        c = Conversation(self.root)
        reply = c.intent('Чему тебе стоит научиться в модели «Пульт»?')
        self.assertIn('контакт, затем замок',reply)
        self.assertIn('Пользу нужно проверить',reply)
        self.assertEqual(self.api.memory.get(self.e),before)
        e = self.api.invest_future(self.e,S,board,reference=REF)['episode']
        result = 'Что дало обучение для будущих задач в модели «Пульт»?'
        self.assertIn('пока не измерена',c.intent(result))
        self.messages('010322',e,'п')
        self.api.assess_future(e,S,board,reference=REF)
        self.assertIn('с 5 из 6',Conversation(self.root).intent(result))

    def test_regret_tie_and_duplicated_world(self):
        def winner(rows):
            offers = [dict(values=v,feasible=True,cost=1,word=[str(i)],goal={},
                           choice='learn' if i else 'familiar') for i,v in enumerate(rows)]
            return choose(offers)['word']
        self.assertEqual(winner([[1,1],[0,2]]),['0'])
        self.assertEqual(winner([[1,1],[0,3],[0,4]]),['2'])
        self.assertEqual(winner([[1,1,1],[0,3,3],[0,4,4]]),['2'])
