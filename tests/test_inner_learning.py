# SPDX-License-Identifier: AGPL-3.0-only
"""Упражнения выводятся из истории. Ответы будущих вопросов отделены от практики."""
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
from inner_learning import decide
from inner_memory import Trace
from inner_method import curriculum, lessons, pattern
from semantic_dialogue import Conversation
from semantic_memory import digest

ROOTS = ('экран','метка')


class Plate:
    def __init__(self,n,mode='return',mark=False):
        self.title = 'Пульт '+str(n)
        self.scope = Scope('предмет'+str(n),'рамка','опора','режим','масштаб','событие'+str(n),'окно')
        self.actions = tuple(str(n)+s for s in 'абв')
        self.mode,self.mark = mode,mark
        self.ref = Reference('контакт',self.witness,True,True,True)
        self.requests = []

    def observation(self,w):
        def match(x,y,z):
            if self.mode=='return':
                return x!=y and x==z
            if self.mode=='different':
                return len({x,y,z})==3
            if self.mode=='repeat':
                return x!=y and y==z
            return False
        return dict(свет=any(match(*w[i:i+3]) for i in range(len(w)-2)),вход=self.mark and bool(w))

    def read(self,q):
        self.requests.append(q)
        self.assert_scope(q)
        frames = tuple(self.observation(q.ticks[:i]) for i in range(len(q.ticks)+1))
        return Trace(q.ticket,q.scope,q.root,q.ticks,frames,True,True,True,True)

    def assert_scope(self,q):
        assert q.scope==self.scope and set(q.actions)<=set(self.actions)

    def witness(self,q):
        return self.read(q)

    def start(self,api):
        b = api.learn(self.title,self.scope,self.actions,self.read,roots=ROOTS,depth=0)['episode']
        if self.mark:
            b = api.solve_task(b,self.scope,{'вход':True},self.read,reference=self.ref,skills=[])['episode']
        self.initial = b
        self.requests.clear()
        return b

    def teach(self,api):
        x,y,z = self.actions
        word = (x,y,{'return':x,'different':z,'repeat':y}[self.mode])
        row = api.check(self.start(api),self.scope,word,self.read,budget=4096)
        answer = api.solve_task(row['episode'],self.scope,{'свет':True},self.read,
                                reference=self.ref,skills=[],limit=4)
        assert answer['status']=='verified_on_copy'
        return answer['skill']


class Learning(TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.folder = Path(work.name)/'profile'
        self.api = Intelligence.inner_world(self.folder)
        self.sources = [Plate(k).teach(self.api) for k in (1,2)]

    def fresh(self,n=3,mode='return',mark=False):
        p = Plate(n,mode,mark)
        p.start(self.api)
        return p

    def compare(self,p,**options):
        r = self.api.improve_learning(p.initial,p.scope,p.read,reference=p.ref,**options)
        self.assertFalse(r['executable'])
        self.assertEqual(r['spent'],sum(len(q.ticks)+1 for q in p.requests))
        self.assertEqual(len(p.requests),len({q.ticket for q in p.requests}))
        return r

    def test_derivation_then_transfer(self):
        p = self.fresh()
        planned = self.api.plan_practice(p.initial,p.scope,reference=p.ref)
        self.assertFalse(p.requests)
        self.assertEqual(planned['rules'],[dict(form=[0,1,0],support=2)])
        self.assertEqual(planned['phase'],'discovery')
        r = self.compare(p)
        d = r['learning']
        self.assertEqual(r['status'],'assessed')
        self.assertEqual(planned,d['proposal'])
        self.assertTrue(d['approved'])
        self.assertEqual(d['score']['selected'],'changed')
        self.assertEqual(d['score']['comparison']['lost'],0)
        self.assertGreater(d['score']['comparison']['gained'],0)
        self.assertLessEqual(r['ticks'],planned['budget'])
        for v in d['branches'].values():
            self.assertLessEqual(v['practice']+v['search'],planned['practice'])
            self.assertLessEqual(v['spent']+v['search'],planned['branch'])
        self.assertEqual(r['spent'],d['audit']+sum(x['spent'] for x in d['branches'].values()))
        self.api = Intelligence.inner_world(self.folder)
        self.assertEqual(self.api.learning_result(r['episode'],p.scope),r)
        word = planned['changed'][0]
        self.assertTrue(self.api.predict(r['episode'],p.scope,word)['steps'][-1]['frame']['свет'])
        other = self.fresh(4)
        t = self.api.practice(other.initial,other.scope,other.read,reference=other.ref)
        next_plan = t['learning']['proposal']
        self.assertEqual(next_plan['anchor'],r['episode'])
        self.assertEqual(next_plan['method'],planned['method'])
        self.assertEqual(next_plan['phase'],'transfer')
        self.assertNotEqual(next_plan['changed'],planned['changed'])
        self.assertFalse(self.api.learning_result(r['episode'],p.scope)['latest'])

    def test_holdout_and_only_winner_enters_model(self):
        p = self.fresh()
        r = self.compare(p)
        item = self.api.memory.get(r['episode'])
        d = r['learning']
        freeze = item.active('inner_method_predictions')[0]
        exams = [x for x in item.active('inner_plan') if x.data['reason']=='exam']
        self.assertLess(freeze.number,min(x.number for x in exams))
        self.assertEqual(freeze.data['tests'],[dict(actions=v['actions'],predictions=v['predictions'])
                                                for v in d['rows']])
        _,_,samples = self.api._load(r['episode'])
        self.assertEqual(digest(self.api.recall(r['episode'])['model']),d['branches']['changed']['model'])
        self.assertEqual(len(samples),d['branches']['changed']['prefixes'])
        for a in d['rows']:
            self.assertNotIn(tuple(a['actions']),samples)
        self.assertEqual(len(d['rows'])+len(d['omitted']),len(d['proposal']['tests']))

    def test_revision_and_suspension(self):
        first = self.compare(self.fresh())
        p = self.fresh(4,'different')
        d = self.compare(p)['learning']
        self.assertEqual(d['proposal']['method'],first['learning']['proposal']['method'])
        self.assertFalse(d['approved'])
        self.assertGreater(d['score']['comparison']['lost'],0)
        self.assertEqual(d['score']['selected'],'ordinary')
        q = self.fresh(5,'repeat')
        self.assertEqual(self.compare(q)['status'],'method_suspended')
        self.assertFalse(q.requests)
        for k in (6,7):
            Plate(k,'repeat').teach(self.api)
        new = self.compare(q,practice=48,budget=8192)['learning']
        self.assertEqual(new['proposal']['phase'],'revision')
        self.assertEqual(new['proposal']['rules'],[dict(form=[0,1,1],support=2)])
        self.assertNotEqual(new['proposal']['method'],d['proposal']['method'])

    def test_tie_preserves_before(self):
        p = self.fresh(mode='flat')
        r = self.compare(p)
        self.assertEqual(r['learning']['score']['selected'],'before')
        self.assertFalse(r['learning']['approved'])
        self.assertEqual(self.api.recall(p.initial)['model'],self.api.recall(r['episode'])['model'])

    def test_replay_does_not_buy_trials(self):
        p = self.fresh()
        r = self.compare(p)
        self.assertEqual(self.api.improve_learning(r['episode'],p.scope,p.read,
                         reference=p.ref)['status'],'seen_example')
        p.start(self.api)
        self.assertEqual(self.compare(p)['status'],'seen_example')
        self.assertFalse(p.requests)
        rival = Plate(7)
        rival.scope = replace(rival.scope,event=p.scope.event)
        rival.start(self.api)
        self.assertEqual(self.compare(rival)['status'],'seen_example')

    def test_previous_skills_remain_usable(self):
        p = self.fresh(mark=True)
        skill = self.api.skill(p.initial)
        r = self.compare(p,budget=8192)
        self.assertEqual(r['status'],'assessed')
        self.assertEqual(r['learning']['retained'],1)
        self.assertEqual(self.api.skill(p.initial),skill)
        for i in self.sources:
            self.assertEqual(self.api.skill(i)['status'],'available')
        self.assertTrue(self.api.predict(r['episode'],p.scope,skill['skill']['ticks'])['steps'][-1]['frame']['вход'])

    def test_cost_can_reverse_choice(self):
        p = self.fresh()
        r = self.compare(p,value=1)
        score = r['learning']['score']
        self.assertGreater(score['difference'],0)
        self.assertLess(score['net'],0)
        self.assertFalse(r['learning']['approved'])

    def test_branch_limit_preserves_model(self):
        p = self.fresh()
        r = self.compare(p,budget=510)
        self.assertEqual(r['status'],'branch_limit')
        self.assertFalse(r['learning']['approved'])
        self.assertEqual(self.api.latest(p.title)['model'],self.api.recall(p.initial)['model'])

    def test_no_guess_without_comparison(self):
        p = self.fresh()
        self.assertEqual(self.compare(p,budget=100)['status'],'budget')
        self.assertEqual(self.compare(p,practice=10)['status'],'no_comparison')
        self.assertFalse(p.requests)
        with self.assertRaises(ValueError):
            self.compare(p,value=True)
        with self.assertRaises(ValueError):
            self.compare(p,horizon=8)

    def test_trust_and_task_priority(self):
        p = self.fresh()
        for ref in (None,replace(p.ref,current=False),replace(p.ref,read=p.read),
                    replace(p.ref,root=ROOTS[0]),replace(p.ref,paired=False),replace(p.ref,independent=False)):
            self.assertEqual(self.api.improve_learning(p.initial,p.scope,p.read,
                             reference=ref)['status'],'reference_unverified')
        self.assertEqual(self.api.practice(p.initial,p.scope,p.read,reference=p.ref,
                         required=p.actions)['status'],'restricted_practice')
        self.api.defer_task(p.initial,p.scope,{'свет':True},skills=[],limit=2)
        self.assertEqual(self.compare(p)['status'],'task_pending')
        self.assertFalse(p.requests)

    def test_expired_or_false_witness(self):
        p = self.fresh()
        p.ref = replace(p.ref,read=lambda q:replace(p.read(q),ticket='вчера'))
        self.assertEqual(self.compare(p)['status'],'wrong_request')
        q = self.fresh(4)
        def wrong(probe):
            t = q.read(probe)
            return replace(t,frames=t.frames[:-1]+(dict(t.frames[-1],свет=True),))
        q.ref = replace(q.ref,read=wrong)
        self.assertEqual(self.compare(q)['status'],'reference_conflict')

    def test_donors_are_distinct(self):
        self.api.withdraw_skill(self.sources[0],'ошибка')
        p = Plate(8)
        p.scope = replace(p.scope,subject=Plate(2).scope.subject)
        p.teach(self.api)
        self.assertEqual(self.compare(self.fresh())['status'],'insufficient_examples')

    def test_change_in_conditions(self):
        p = Plate(9)
        p.scope = replace(p.scope,calibration='другой прибор')
        p.start(self.api)
        self.assertEqual(self.compare(p)['status'],'insufficient_examples')
        row = self.api.improve_learning(p.initial,replace(p.scope,body='новое тело'),p.read,reference=p.ref)
        self.assertEqual(row['status'],'changed')
        self.assertFalse(p.requests)

    def test_revocation_after_assessment(self):
        p = self.fresh()
        r = self.compare(p)
        self.api.withdraw_skill(self.sources[0],'изменилось основание')
        self.assertEqual(self.api.learning_result(r['episode'],p.scope)['status'],'basis_changed')
        self.assertEqual(self.compare(self.fresh(4))['status'],'insufficient_examples')
        self.assertTrue(self.api.recall(r['episode'])['learning']['observed'])

    def test_withdrawal_inside_probe(self):
        p = self.fresh()
        def changed(q):
            self.api.withdraw_skill(self.sources[1],'ошибка прибора')
            return p.read(q)
        r = self.api.improve_learning(p.initial,p.scope,changed,reference=p.ref)
        self.assertEqual(r['status'],'basis_changed')
        self.assertEqual(len(p.requests),1)

    def test_dialogue_reads_only(self):
        p = self.fresh()
        r = self.compare(p)
        before = self.api.memory.get(r['episode'])
        answer = Conversation(self.folder).intent('Как ты изменил способ обучения в модели «Пульт 3»?')
        self.assertIn('верных прогнозов',answer)
        self.assertIn('Выбрал новый способ',answer)
        self.assertEqual(self.api.memory.get(r['episode']),before)

    def test_no_trade_of_old_hits_for_average(self):
        rows = [dict(before=False,ordinary=False,changed=True)]*5+[dict(before=True,ordinary=True,changed=False)]
        self.assertEqual(decide(rows)['selected'],'before')
        self.assertEqual(decide(rows)['comparison']['lost'],1)

    def test_return_to_direct_practice_with_a_net_gain(self):
        trial = [dict(before=False,ordinary=True,changed=False)]*2
        missed = dict(before=True,ordinary=False,changed=True)
        self.assertEqual(decide(trial+[missed])['selected'],'ordinary')
        self.assertEqual(decide(trial+[missed,missed])['selected'],'before')

    def test_no_retry_with_the_same_evidence_after_price_rejection(self):
        p = self.fresh()
        r = self.compare(p,value=1)
        self.assertLess(r['learning']['score']['net'],0)
        self.assertEqual(self.compare(self.fresh(4))['status'],'method_suspended')

    def test_complete_practice_is_priced_and_preserves_exam(self):
        rules = [dict(form=[0,1,1],support=2)]
        for units,horizon,expected in ((323,5,None),(324,5,3),(324,3,None)):
            _,depth = curriculum('abc',{},rules,units,horizon)
            self.assertEqual(depth,expected)
        chosen,depth = curriculum('abcd',{('a','a'):{}},[dict(form=[0,0],support=2)],135,4)
        self.assertEqual((len(chosen),depth),(15,2))
        self.assertNotIn(['a','a'],chosen)

    def test_complete_practice_on_the_inferred_depth(self):
        p = self.fresh()
        narrow = self.api.plan_learning(p.initial,p.scope,reference=p.ref,practice=331)
        self.assertIsNone(narrow['complete_depth'])
        r = self.compare(p,practice=332,budget=8192)
        report = r['learning']
        self.assertEqual(report['proposal']['complete_depth'],3)
        self.assertEqual(len(report['proposal']['changed']),27)
        self.assertEqual(report['branches']['changed']['practice'],324)
        self.assertTrue(report['observed'])
        # Обе ветви здесь решили все новые вопросы. Большая проверка
        # сама по себе не даёт основания заменить способ обучения.
        score = report['score']
        self.assertEqual(score['difference'],0)
        self.assertEqual(score['changed']['after'],score['changed']['count'])
        self.assertEqual(score['selected'],'ordinary')
        self.assertFalse(report['approved'])

    def test_permutation_and_mixed_strategies(self):
        self.assertEqual(pattern('abba'),pattern('xyyx'))
        forms = [dict(form=[0,0],support=3),dict(form=[0,1],support=2)]
        a = lessons('abc',{},forms,45)
        self.assertEqual(a,lessons('abc',{},forms[::-1],45))
        self.assertEqual({pattern(w) for w in a},{(0,0),(0,1)})

    def test_learns_from_recovered_skills(self):
        from test_inner_recovery import A, S, GOAL, Panel, ROOTS as channels
        for n in ('первая','вторая'):
            old = Panel(A[:1],True)
            a = replace(S,subject=n,event='до '+n)
            b = replace(a,event='после '+n)
            t = self.api.learn(n,a,A,old.read,roots=channels,depth=0)['episode']
            self.api.solve_task(t,a,GOAL,old.read,reference=old.ref,limit=3,checks=32)
            new = Panel(A[1:3])
            t = self.api.learn(n,b,A,new.read,roots=channels,depth=0)['episode']
            d = self.api.recover_task(t,b,new.read,reference=new.ref)
            self.assertEqual(d['status'],'verified_on_copy')
        t = self.api.learn('стенд',S,A,new.read,roots=channels,depth=0)['episode']
        p = self.api.plan_learning(t,S,reference=new.ref)
        self.assertEqual(p['rules'],[dict(form=[0,1,2],support=2)])

    def test_race_at_first_read(self):
        p = self.fresh()
        other = self.fresh(4)
        attempts = []
        def observer(q):
            if not attempts:
                attempts.append(self.compare(other))
            return p.read(q)
        self.assertEqual(self.api.improve_learning(p.initial,p.scope,observer,
                         reference=p.ref)['status'],'assessed')
        self.assertEqual(attempts[0]['status'],'unfinished')
        self.assertFalse(other.requests)

    def test_previous_observer_lost_on_last_check(self):
        p = self.fresh(mark=True)
        def lost(q):
            answer = p.read(q)
            if q.actions==p.actions[:1]:
                self.api.withdraw_skill(self.sources[0],'отозвано')
            return answer
        p.ref = replace(p.ref,read=lost)
        r = self.compare(p,budget=8192)
        self.assertEqual(r['status'],'basis_changed')
        self.assertFalse(self.api.recall(r['episode'])['learning']['approved'])

    def test_preexisting_answers_are_out_of_exam(self):
        p = self.fresh()
        d = self.compare(p,horizon=3,checks=27)['learning']
        paid = set(map(tuple,d['proposal']['ordinary']+d['proposal']['changed']))
        self.assertTrue(paid.issubset(set(map(tuple,d['omitted']))))
        self.assertFalse(paid.intersection(tuple(t['actions']) for t in d['rows']))

    def test_published_model_is_the_one_examined(self):
        class Release(Plate):
            def observation(self,w):
                on = False
                for i,x in enumerate(w):
                    if on:
                        on = x!=self.actions[1]
                    elif i>=2:
                        on = w[i-2]==x and w[i-1]!=x
                return dict(вход=bool(w),свет=on)
        p = Release(3)
        p.actions = ('а','в','б')
        p.mark = True
        p.start(self.api)
        r = self.compare(p,budget=8192)
        d = r['learning']
        self.assertTrue(d['observed'])
        row = self.api.recall(r['episode'])
        item = self.api.memory.get(r['episode'])
        lock = item.active('inner_method_predictions')[0]
        self.assertEqual(len(item.active('inner_plan'))*3,len(p.requests))
        self.assertTrue(all(x.data['reason'] in ('exam','retention') for x in
                            item.active('inner_plan') if x.number>lock.number))
        choice = d['score']['selected']
        expected = d['proposal']['before'] if choice=='before' else d['branches'][choice]['model']
        self.assertEqual(digest(row['model']),expected)
        self.assertEqual(r['spent'],sum(x['spent'] for x in d['branches'].values())+d['audit'])

    def test_loss_then_second_loss_does_not_restore_first(self):
        self.compare(self.fresh(mode='flat'))
        for k in (6,7):
            Plate(k,'repeat').teach(self.api)
        second = self.compare(self.fresh(8,'flat'))
        self.assertEqual(second['learning']['proposal']['phase'],'revision')
        self.assertEqual(self.compare(self.fresh(9))['status'],'method_suspended')
