# SPDX-License-Identifier: AGPL-3.0-only
"""Свободная проба до поступления новой просьбы. Срок и проверка на копии."""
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
from inner_goals import Reference
from inner_memory import Trace
from inner_request import RequestOrigin, RequestWitness
from semantic_dialogue import Conversation

S = Scope('плата','рама','стол','схема','шкала','старт','такт')
A = ('ввод','а','б','в','г')
ROOTS = ('экран','метка')
OPTIONS = dict(now=0,free=12,deadline=9,penalty=36)
GOAL = {'свет':1}


def panel(q,shift=True):
    rows = []
    for n in range(len(q.ticks)+1):
        output = 0
        if n>=2 and q.ticks[0]==A[0] and q.ticks[1]!=A[0]:
            k = A.index(q.ticks[1])-1
            output = (k^int(shift))+1
        rows.append(dict(свет=output))
    return Trace(q.ticket,q.scope,q.root,q.ticks,tuple(rows),True,True,True,True)


def contact(q):
    state = 0
    values = [0]
    for i,button in enumerate(q.ticks):
        if i==1 and q.ticks[0]=='ввод':
            state = {'а':2,'б':1,'в':4,'г':3}.get(button,0)
        values.append(state)
    return Trace(q.ticket,q.scope,q.root,q.ticks,tuple({'свет':v} for v in values),True,True,True,True)


REF = Reference('приёмник',contact,True,True,True)


def record(api,e,s,i,n=1,**kw):
    origin = replace(RequestOrigin(str(i),'Ира','Лев','задачи','диалог',True),**kw)
    goal = dict(свет=n)
    r = api.record_request(e,s,goal,origin)
    assert r['status']=='recorded',r
    return r['request'],RequestWitness(e,s,origin.message,origin.author,origin.recipient,
        origin.conversation,origin.source,goal,'свидетель',True,True,True)


def example(api,name,shift):
    s = replace(S,subject=name,event='опыт'+name)
    def reader(q):
        return panel(q,shift)
    r = api.learn(name,s,A,reader,roots=ROOTS,depth=0)
    for button in A[1:]:
        r = api.check(r['episode'],s,(A[0],button),reader,budget=4096)
        assert r['status']=='model'
    return r['episode']


class Initiative(TestCase):
    @classmethod
    def setUpClass(cls):
        base = tempfile.TemporaryDirectory()
        cls.addClassCleanup(base.cleanup)
        cls.folder = Path(base.name)/'original'
        api = Intelligence.inner_world(cls.folder)
        cls.archives = [example(api,'левая',False),example(api,'правая',True)]
        cls.e = api.learn('Кнопки',S,A,panel,roots=ROOTS,depth=0)['episode']

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)/'copy'
        shutil.copytree(self.folder,self.root)
        self.api = Intelligence.inner_world(self.root)
        self.log = []

    def read(self,q):
        self.log.append(q)
        return panel(q)

    def history(self,sequence='1111'):
        for i,k in enumerate(sequence):
            record(self.api,self.e,S,i,int(k))

    def plan(self,**kw):
        return self.api.plan_initiative(self.e,S,**dict(OPTIONS,**kw))

    def take(self,read=None,reference=REF,**kw):
        return self.api.take_initiative(self.e,S,read or self.read,
            reference=reference,**dict(OPTIONS,**kw))

    def request(self,n=1,message='сейчас'):
        return record(self.api,self.e,S,message,n)

    def serve(self,pair,**kw):
        request,w = pair
        options = dict(read=self.read,reference=REF,actor='Лев',witness=w,now=12,deadline=9)
        return self.api.serve_request(self.e,S,request,**dict(options,**kw))

    def test_paid_result_can_reorder_but_cannot_verify_a_new_request(self):
        first = self.serve(self.request(2))
        self.assertEqual(first['spent'],9)
        self.assertEqual(first['observations'][0]['frame'],dict(свет=2))
        self.api = Intelligence.inner_world(self.root)
        self.log.clear()
        second = self.serve(self.request(1,'опять'),now=30,recall_ticks=9)
        self.assertEqual((second['verified'],second['spent']),(True,9))
        self.assertEqual(second['recalled']['operation'],first['operation'])
        self.assertFalse(second['recalled']['evidence'][0]['match'])
        self.assertIsNone(second['saved'])
        self.assertEqual(len(self.log),2)
        self.assertTrue(all(q.ticks==('ввод','б') for q in self.log))
        self.assertEqual(self.api.initiative_result(self.e,S)['report']['recalled'],second['recalled'])
        self.assertIn('прошлой просьбе',
                      Conversation(self.root).intent('Что дала инициатива в модели «Кнопки»?'))

    def test_earlier_measurement_only_within_the_declared_time(self):
        self.serve(self.request(2))
        later = self.request(1,'дальше')
        for value in (True,-1,8193,1.5):
            with self.assertRaises(ValueError):
                self.serve(later,now=30,recall_ticks=value)
        r = self.serve(later,now=30,recall_ticks=8)
        self.assertIsNone(r['recalled'])
        self.assertEqual(r['spent'],18)

    def test_reference_change_blocks_a_previous_service_hint(self):
        self.serve(self.request(2))
        r = self.serve(self.request(1,'ещё'),now=30,recall_ticks=40,
                       reference=replace(REF,root='новый выход'))
        self.assertIsNone(r['recalled'])
        self.assertEqual(r['spent'],18)

    def test_default_does_not_assume_a_stable_interval(self):
        self.serve(self.request(2))
        r = self.serve(self.request(1,'снова'),now=21)
        self.assertIsNone(r['recalled'])
        self.assertEqual(r['spent'],18)

    def test_recalled_path_cannot_replace_a_missing_receipt(self):
        self.serve(self.request(2))
        r = self.serve(self.request(1,'ещё'),now=30,recall_ticks=20,
                       reference=replace(REF,read=lambda q:None))
        self.assertTrue(r['recalled'])
        self.assertEqual((r['status'],r['verified'],r['observations']),('unavailable',False,[]))

    def test_older_same_goal_success_cannot_bypass_a_later_refusal(self):
        self.serve(self.request(1))
        failure = self.serve(self.request(2,'сбой'),now=30,read=lambda q:None)
        self.assertFalse(failure['verified'])
        r = self.serve(self.request(1,'после'),now=45,recall_ticks=80)
        self.assertIsNone(r['recalled'])
        self.assertEqual(r['spent'],18)

    def test_cancelled_service_cannot_reorder(self):
        first = self.request(2)
        self.serve(first)
        self.api.withdraw_request(self.e,S,first[0],author='Ира',conversation='задачи')
        r = self.serve(self.request(1,'новая'),now=30,recall_ticks=30)
        self.assertIsNone(r['recalled'])
        self.assertEqual(r['spent'],18)

    def test_unfinished_service_cannot_reorder(self):
        r = self.serve(self.request(1),budget=9)
        self.assertFalse(r['verified'])
        self.assertEqual(len(r['observations']),1)
        second = self.serve(self.request(3,'другая'),now=30,recall_ticks=90)
        self.assertIsNone(second['recalled'])

    def test_switch_after_previous_outcome_still_requires_fresh_evidence(self):
        self.serve(self.request(2))
        r = self.serve(self.request(1,'ещё'),now=30,recall_ticks=40,
                       read=lambda q:panel(q,False),reference=replace(REF,read=lambda q:panel(q,False)))
        self.assertTrue(r['recalled'])
        self.assertEqual((r['word'],r['saved'],r['spent']),(['ввод','а'],-9,18))
        self.assertTrue(r['verified'])
        self.assertFalse(r['on_time'])
        self.assertEqual(r['recheck'],'different')
        self.api = Intelligence.inner_world(self.root)
        self.assertEqual(self.plan(now=49)['conflict'],r['operation'])
        again = self.serve(self.request(2,'после'),now=50,recall_ticks=90)
        self.assertIsNone(again['recalled'])

    def test_known_miss_can_be_moved_to_the_end_after_restart(self):
        self.take(scheduled=('ввод','б'),read=lambda q:panel(q,False),
                  reference=replace(REF,read=lambda q:panel(q,False)))
        # Первый путь подходит для первой задачи и не подходит для следующей.
        first = self.serve(self.request(1),read=lambda q:panel(q,False),
                           reference=replace(REF,read=lambda q:panel(q,False)))
        self.assertTrue(first['verified'])
        self.api = Intelligence.inner_world(self.root)
        second = self.serve(self.request(2,'другая'),now=40,recall_ticks=50,
                            read=lambda q:panel(q,False),reference=replace(REF,read=lambda q:panel(q,False)))
        self.assertTrue(second['verified'])
        self.assertTrue(second['recalled'])
        self.assertEqual(second['spent'],9)

    def test_choice_and_verified_action_after_restart(self):
        self.history()
        item = self.api.memory.get(self.e)
        p = self.plan()
        self.assertEqual(p['choice'],'prepare')
        self.assertEqual((p['word'],p['cost']),(['ввод','а'],9))
        self.assertEqual(p['offers'][0]['net'],[27,2])
        self.assertEqual(self.api.memory.get(self.e),item)
        first = self.take()
        self.assertEqual((first['status'],first['spent']),('prepared',9))
        self.assertFalse(first['verified'] or first['executable'])
        self.api = Intelligence.inner_world(self.root)
        r = self.serve(self.request())
        self.assertEqual((r['status'],r['word'],r['spent']),('verified_on_copy',['ввод','б'],9))
        self.assertTrue(r['on_time'] and r['changed'])
        self.assertFalse(r['executable'])
        self.assertEqual(len({q.ticket for q in self.log}),4)
        self.assertEqual(self.api.recall(self.e,S)['model'],item.active('inner_result')[0].data['model'])
        self.assertEqual(self.plan(now=21)['choice'],'wait')
        self.assertEqual(self.serve(self.request(message='новая'),now=22)['spent'],9)

    def test_wait_still_serves_fresh_request(self):
        self.history()
        self.assertEqual(self.take(scheduled=())['status'],'wait')
        r = self.serve(self.request())
        self.assertEqual((r['status'],r['spent'],r['on_time']),('verified_on_copy',18,False))

    def test_no_history_or_too_little(self):
        self.assertEqual(self.take()['reason'],'no_history')
        self.assertEqual(self.log,[])
        self.request()
        self.assertEqual(self.plan(now=1)['status'],'task_pending')
        self.assertEqual(self.plan()['status'],'clock')

    def test_mixed_and_unlinked_messages(self):
        record(self.api,self.e,S,1,linked=False)
        self.assertEqual(self.plan()['reason'],'no_history')
        record(self.api,self.e,S,2)
        self.assertEqual(self.plan()['reason'],'short_history')
        record(self.api,self.e,S,3,author='Оля')
        self.assertEqual(self.plan()['status'],'mixed_history')
        self.assertEqual(self.plan(stream=('диалог','задачи','Ира','Лев'))['reason'],'short_history')

    def test_demand_shift_and_price(self):
        self.history('11111333')
        self.assertEqual(self.plan()['reason'],'cost')
        self.assertEqual(self.plan()['offers'][0]['net'],[-9,16])
        self.assertEqual(self.plan(window=2)['word'],['ввод','в'])
        self.assertEqual(self.plan(window=2,penalty=0)['choice'],'wait')
        self.assertEqual(self.plan(window=2,deadline=18)['choice'],'wait')
        self.assertEqual(self.plan(window=2,penalty=9)['choice'],'wait')

    def test_reserve_and_inclusive_deadline(self):
        self.history()
        self.assertEqual(self.plan(reserve=4)['reason'],'reserve')
        self.assertEqual(self.plan(free=8)['reason'],'reserve')
        self.assertEqual(self.plan(reserve=3)['choice'],'prepare')
        self.assertEqual(self.take(free=0)['spent'],0)
        self.assertTrue(self.serve(self.request(),now=0,deadline=18)['on_time'])

    def test_fixed_order_and_clock(self):
        self.history()
        self.assertEqual(self.plan(scheduled=A[2:4])['reason'],'outside_menu')
        self.assertEqual(self.take(scheduled=('ввод','б'))['reason'],'scheduled')
        self.assertEqual(self.plan(now=8)['status'],'clock')
        request = self.request()
        self.assertEqual(self.serve(request,now=8)['status'],'clock')
        self.assertEqual(self.serve(request,now=9)['spent'],9)

    def test_expired_or_changed_limit(self):
        self.history()
        self.take()
        request = self.request()
        r = self.serve(request,now=13)
        self.assertEqual((r['spent'],r['prepared'],r['on_time']),(18,None,False))
        self.assertEqual(self.api.initiative_result(self.e,S)['proposal']['reason'],'expired')

    def test_different_person_cannot_inherit_hint(self):
        self.history()
        self.take()
        request = record(self.api,self.e,S,'чужая',author='Оля')
        r = self.serve(request)
        self.assertEqual((r['spent'],r['prepared']),(18,None))

    def test_changed_request_can_reach_another_goal(self):
        self.history()
        self.take()
        r = self.serve(self.request(n=3))
        self.assertEqual((r['verified'],r['changed'],r['spent']),(True,False,18))
        self.assertEqual(r['frame'],dict(свет=3))

    def test_unrelated_examples_or_missing(self):
        self.history()
        self.assertEqual(self.plan(examples=[])['choice'],'wait')
        self.assertEqual(self.plan(examples=self.archives[:1])['choice'],'wait')
        self.assertEqual(self.plan(examples=[self.e])['status'],'example_unavailable')
        self.assertEqual(self.plan(examples=self.archives)['word'],self.plan()['word'])

    def test_deferred_task_before_and_during_slot(self):
        self.history()
        def urgent(q):
            self.assertEqual(self.api.defer_task(self.e,S,GOAL)['status'],'deferred')
            return self.read(q)
        self.assertEqual(self.take(read=urgent)['status'],'interrupted')
        self.assertEqual(len(self.log),1)
        self.assertEqual(self.plan(now=13)['status'],'task_pending')

    def test_message_in_middle_costs_one_read(self):
        self.history()
        pair = []
        def arrival(q):
            pair.append(self.request())
            return self.read(q)
        r = self.take(read=arrival)
        self.assertEqual((r['status'],r['spent'],r['frame']),('interrupted',3,None))
        self.assertEqual(self.plan(now=4)['status'],'task_pending')
        urgent = self.serve(pair[0],now=3)
        self.assertEqual((urgent['verified'],urgent['spent']),(True,18))

    def test_request_cancelled_inside_final_check(self):
        self.history()
        pair = self.request()
        def cancel(q):
            self.api.withdraw_request(self.e,S,pair[0],author='Ира',conversation='задачи')
            return contact(q)
        r = self.serve(pair,reference=replace(REF,read=cancel))
        self.assertEqual((r['status'],r['spent']),('interrupted',9))
        self.assertFalse(r['verified'] or r['on_time'])
        self.assertEqual(self.serve(pair,now=22)['status'],'cancelled')

    def test_cancelled_first_request_does_not_move_hint_to_next(self):
        self.history()
        self.take()
        first = self.request()
        self.api.withdraw_request(self.e,S,first[0],author='Ира',conversation='задачи')
        r = self.serve(self.request(message='вторая'))
        self.assertEqual((r['spent'],r['prepared']),(18,None))

    def test_incomplete_or_wrong_authorization(self):
        self.history()
        pair = self.request()
        for k,v,want in [('current',False,'stale'),('message','новая','wrong_event'),
                         ('root','экран','shared_source'),('independent',False,'shared_source'),
                         ('goal',{'свет':True},'wrong_event')]:
            self.assertEqual(self.serve(pair,witness=replace(pair[1],**{k:v}))['status'],want)
        self.assertEqual(self.serve(pair,actor='Ира')['status'],'other_recipient')
        self.assertEqual(self.serve(pair,reference=replace(REF,root='свидетель'))['status'],'reference_unverified')
        self.assertEqual(self.log,[])

    def test_duplicate_and_budget(self):
        self.history()
        request = self.request()
        r = self.serve(request,budget=17)
        self.assertEqual((r['status'],r['spent']),('budget',9))
        self.assertFalse(r['verified'])
        self.assertEqual(self.serve(request,now=22)['status'],'already_attempted')

    def test_reference_conditions(self):
        self.history()
        for ref in (None,replace(REF,root='метка'),replace(REF,root='диалог'),
                    replace(REF,current=False),replace(REF,read=self.read),replace(REF,paired=False)):
            self.assertEqual(self.take(reference=ref)['status'],'reference_unverified')
        self.assertEqual(self.log,[])
        self.assertEqual(self.take(read=lambda q:panel(q,False))['status'],'reference_conflict')

    def test_replay_wrong_ticket(self):
        self.history()
        def swapped(q):
            return replace(panel(q),ticket='другой')
        self.assertEqual(self.take(read=swapped)['status'],'wrong_request')
        self.assertEqual(self.serve(self.request(),read=swapped)['status'],'wrong_request')

    def test_prepared_does_not_substitute_for_fresh_result(self):
        self.history()
        self.take()
        r = self.serve(self.request(),read=lambda q:panel(q,False))
        self.assertEqual((r['status'],r['spent']),('reference_conflict',9))
        self.assertFalse(r['verified'])

    def test_hidden_switch_costs_second_attempt(self):
        self.history()
        self.take()
        r = self.serve(self.request(),read=lambda q:panel(q,False),
                       reference=replace(REF,read=lambda q:panel(q,False)))
        self.assertEqual((r['word'],r['spent'],r['on_time']),(['ввод','а'],18,False))

    def test_revocation_during_observation(self):
        self.history()
        def prior_gone(q):
            self.api.withdraw(self.archives[0],'ошибка')
            return self.read(q)
        self.assertEqual(self.take(read=prior_gone)['status'],'basis_changed')
        self.assertEqual(len(self.log),1)
        self.assertFalse(self.api.initiative_result(self.e,S)['basis'])

    def test_reentrant_and_abandoned_purchase(self):
        self.history()
        other = Intelligence.inner_world(self.root)
        def stop(q):
            self.assertEqual(self.take()['status'],'busy')
            s = other.initiative_result(self.e,S)
            self.assertEqual(s['status'],'unfinished')
            self.assertEqual(other.interrupt_initiative(self.e,S,'иной')['status'],'not_pending')
            self.assertEqual(other.interrupt_initiative(self.e,S,s['operation'])['spent'],3)
            return self.read(q)
        self.assertEqual(self.take(read=stop)['status'],'interrupted')
        self.assertEqual(len(self.log),1)
        self.assertEqual(self.plan(now=3)['status'],'planned')

    def test_exception_does_not_lock_memory(self):
        self.history()
        with self.assertRaises(RuntimeError):
            self.take(read=lambda q:(_ for _ in ()).throw(RuntimeError()))
        r = self.api.initiative_result(self.e,S)
        self.assertEqual((r['report']['status'],r['report']['spent']),('interrupted',3))
        self.assertEqual(self.plan(now=3)['status'],'planned')

    def test_input_limits_and_version(self):
        self.history()
        for kwargs in (dict(limit=0),dict(free=True),dict(window=17),dict(deadline=-1),
                       dict(reserve=0.1),dict(now=False),dict(scheduled=('неизвестно',))):
            with self.assertRaises(ValueError):
                self.plan(**kwargs)
        r = self.api.plan_initiative(self.e,replace(S,body='новое'),**OPTIONS)
        self.assertEqual(r['status'],'changed')
        self.assertEqual(self.api.initiative_result(self.e,S)['status'],'no_initiative')

    def test_session_and_dialogue(self):
        self.history()
        self.assertEqual(self.api.plan_session(self.e,S,**OPTIONS),self.plan())
        q = 'Что дала твоя инициатива в модели «Кнопки»?'
        self.api.run_session(self.e,S,self.read,reference=REF,**OPTIONS)
        self.assertIn('Заранее проверил',Conversation(self.root).intent(q))
        self.serve(self.request())
        item = self.api.memory.get(self.e)
        self.assertIn('Уложился в срок',Conversation(self.root).intent(q))
        self.assertEqual(self.api.memory.get(self.e),item)

    def test_schedule_can_prepare_unpopular_route(self):
        self.history()
        first = self.take(scheduled=('ввод','в'))
        self.assertEqual((first['status'],first['spent']),('prepared',9))
        self.assertEqual(self.take(now=10)['status'],'window_taken')
        self.assertEqual(self.serve(self.request(3))['spent'],9)

    def test_wait_for_new_facts_after_cancellation(self):
        self.history()
        token,_ = self.request()
        self.take()
        self.api.withdraw_request(self.e,S,token,author='Ира',conversation='задачи')
        self.assertFalse(self.api.initiative_result(self.e,S)['basis'])
        r = self.serve(self.request(message='позже'))
        self.assertEqual((r['prepared'],r['spent']),(None,18))

    def test_lost_reference_does_not_promote_old_trial(self):
        self.history()
        self.take()
        r = self.serve(self.request(),reference=replace(REF,root='новый приёмник'))
        self.assertEqual((r['verified'],r['prepared'],r['spent']),(True,None,18))

    def test_fresh_no_route_and_insufficient_budget(self):
        self.history()
        r = self.serve(self.request(5))
        self.assertEqual((r['status'],r['verified'],r['spent']),('no_route',False,0))
        pair = self.request(message='другое')
        r = self.serve(pair,budget=0)
        self.assertEqual((r['status'],r['spent']),('budget',0))
        self.assertEqual(self.log,[])

    def test_conflicting_live_sources(self):
        self.history()
        r = self.take(read=lambda q:panel(q,q.root==ROOTS[0]))
        self.assertEqual((r['status'],r['spent']),('disagreement',6))
        self.assertFalse(r['verified'])
        self.assertEqual(self.serve(self.request())['spent'],18)

    def test_wrong_path_even_with_expected_frame(self):
        self.history()
        r = self.take(read=lambda q:replace(panel(q),same_path=False))
        self.assertEqual((r['status'],r['spent']),('path_unverified',3))
        self.assertIsNone(r['frame'])

    def test_competing_start_rechecks_basis(self):
        from unittest.mock import patch
        from inner_delivery import begin
        self.history()
        def contest(*args):
            self.request()
            return begin(*args)
        with patch('inner_delivery.begin',contest):
            self.assertEqual(self.take()['status'],'basis_changed')
        self.assertEqual(self.log,[])

    def test_later_measurement_does_not_rewrite_old_history(self):
        self.history()
        self.take()
        past = self.api.memory.get(self.e).events
        answer = self.serve(self.request())
        later = self.api.memory.get(self.e)
        self.assertEqual(later.events[:len(past)],past)
        self.assertEqual(len(later.active('inner_initiative_read')),6)
        self.assertEqual(len(later.active('inner_initiative_end')),2)
        self.assertEqual(answer['preparation'],9)
        self.assertEqual(len(later.active('inner_skill')),0)

    def test_paid_contradiction_suspends_until_rebinding(self):
        self.history()
        first = self.take()
        answer = self.serve(self.request(),read=lambda q:panel(q,False),
                            reference=replace(REF,read=lambda q:panel(q,False)))
        self.assertEqual((answer['saved'],answer['recheck']),(-9,'different'))
        self.assertEqual(answer['prepared'],first['operation'])
        self.api = Intelligence.inner_world(self.root)
        prior = len(self.log)
        held = self.take(now=32,scheduled=('ввод','в'))
        self.assertEqual((held['status'],held['reason']),('wait','unstable'))
        self.assertEqual(len(self.log),prior)
        late = self.serve(self.request(3,'после'),now=44)
        self.assertEqual((late['status'],late['saved']),('verified_on_copy',0))
        self.assertEqual(self.plan(now=70)['reason'],'unstable')
        current = self.api.check(self.e,S,('ввод',),self.read)
        self.assertEqual(current['status'],'model')
        self.assertEqual(self.api.plan_initiative(current['episode'],S,**OPTIONS)['reason'],'unstable')
        fresh = replace(S,event='после замены')
        e = self.api.learn('Кнопки',fresh,A,panel,roots=ROOTS,depth=0)['episode']
        for i in range(3):
            record(self.api,e,fresh,'позже'+str(i))
        self.assertEqual(self.api.plan_initiative(e,fresh,**OPTIONS)['choice'],'prepare')

    def test_no_counterfactual_credit_for_unseen_first_path(self):
        self.history()
        self.take()
        r = self.serve(self.request())
        self.assertTrue(r['verified'] and r['changed'])
        self.assertEqual((r['recheck'],r['saved'],r['baseline_spent']),('unknown',None,None))
        self.assertIn('неизвестна',Conversation(self.root).intent('Что дала инициатива в модели «Кнопки»?'))

    def test_fresh_agreement_does_not_generalise(self):
        self.history()
        self.take(scheduled=('ввод','б'))
        result = self.serve(self.request())
        self.assertEqual(result['recheck'],'same')
        self.assertIsNone(result['saved'])
        self.assertFalse(result['localised'])
        self.assertIsNone(self.plan(now=30)['conflict'])
