# SPDX-License-Identifier: AGPL-3.0-only
"""Цель дана только в конце. Проверяющие видят команды, без прогноза и условий."""
from dataclasses import replace
from pathlib import Path
import sys
import tempfile
from unittest import TestCase
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/p) for p in (
    'BOGOM-CORE/v2','BOGOM-INTELLIGENCE','BOGOM-INTELLIGENCE/gpu/text3d','BOGOM-MOTION')]

from intelligence import Intelligence
from information_memory import Scope
from inner_goals import Reference
from inner_memory import Trace
from inner_route import route,task
from semantic_dialogue import Conversation
from semantic_grounding import visual
from semantic_memory import encode
import inner_subgoal


S = Scope('плата','рука','опора','монтаж','шкала','старт','окно')
ROOTS = ('вид','срез')
A = ('зарядить','закрыть','сменить цвет','передать')
GOAL = {'получено':True}


def trace(q,rows):
    return Trace(q.ticket,q.scope,q.root,q.ticks,tuple(rows),True,True,True,True)


def board(q):
    charge = lock = color = done = False
    def see():
        return dict(заряд=charge,замок=lock,цвет=color,получено=done)
    rows = [see()]
    for a in q.ticks:
        charge |= a==A[0]
        lock |= a==A[1]
        color ^= a==A[2]
        done |= a==A[3] and charge and lock
        rows.append(see())
    return trace(q,rows)


def second(q):
    rows = []
    for pos in range(len(q.ticks)+1):
        steps = q.ticks[:pos]
        rows.append(dict(замок=A[1] in steps,цвет=bool(steps.count(A[2])%2),
                         получено=any(x==A[3] and set(A[:2])<=set(steps[:i])
                                      for i,x in enumerate(steps)),заряд=A[0] in steps))
    return trace(q,rows)


def hidden(q):
    return trace(q,[dict(получено=i>=2) for i in range(len(q.ticks)+1)])


REF = Reference('приёмник',second,independent=True,current=True,paired=True)


class Discovery(TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.api = Intelligence.inner_world(self.folder)
        self.memory = self.api.memory

    def start(self,read=board,actions=A,depth=0):
        d = self.api.learn('Пульт',S,actions,read,roots=ROOTS,depth=depth,budget=4096)
        self.assertEqual(d['status'],'model')
        return d['episode']

    def test_from_task_to_condition_and_negative_examples(self):
        e = self.start()
        before = self.memory.get(e)
        p = self.api.plan_task(e,S,GOAL)
        r = p['subgoal']
        self.assertEqual(p['task']['via'],[])
        self.assertEqual(r['condition'],dict(замок=True,заряд=True))
        self.assertEqual(r['coverage'],2)
        self.assertEqual(r['prepare']+r['finish'],p['actions'])
        self.assertEqual({tuple(x['absent']) for x in r['cases']},
                         {(),('замок',),('заряд',),('замок','заряд')})
        self.assertFalse(r['observed'] or p['executable'])
        self.assertEqual(self.memory.get(e),before)

    def test_diamond_has_no_individually_required_state(self):
        model = dict(actions=['left','right','post'],
                     frames=[dict(ready=i in (1,2),side=i%2,done=i==3) for i in range(4)],
                     edges=[dict(left=1,right=2,post=i and 3) for i in range(4)])
        p = route(model,{}, {},task(model,{},dict(done=True)))
        self.assertEqual(p['necessary'],[])
        self.assertEqual(p['subgoal']['condition'],{'ready':True})
        self.assertEqual(p['subgoal']['coverage'],2)

    def test_earlier_checkpoint_when_final_readiness_is_invisible(self):
        m = dict(actions=['x'],frames=[dict(v=i) for i in (0,1,0,2)],
                 edges=[dict(x=i) for i in (1,2,3,3)])
        d = route(m,{}, {},task(m,{},dict(v=2),limit=3))
        self.assertEqual(d['subgoal']['condition'],{'v':1})
        self.assertEqual(d['subgoal']['finish'],['x','x'])

    def test_control_may_end_in_a_new_state_at_the_deadline(self):
        m = dict(actions=['a','b'],frames=[dict(ready=i==1,done=i==4) for i in range(5)],
                 edges=[dict(a=a,b=b) for a,b in [(1,2),(1,4),(2,3),(3,3),(4,4)]])
        r = route(m,{}, {},task(m,{},dict(done=True),limit=2))['subgoal']
        self.assertEqual(r['excluded'],0)
        self.assertIn(dict(prefix=['b'],ready=False,absent=['ready']),r['cases'])

    def test_no_shortcut_or_fabricated_condition(self):
        e = self.start(hidden,('нажать',),depth=2)
        d = self.api.plan_subgoal(e,S,GOAL)
        self.assertEqual((d['status'],d['reason']),('no_subgoal','no_condition'))
        self.assertEqual(d['proposal']['actions'],['нажать']*2)
        self.assertEqual(self.api.verify_subgoal(e,S,GOAL,self.fail)['status'],'no_subgoal')

    def test_already_met_direct_missing_and_too_short(self):
        e = self.start()
        self.assertEqual(self.api.plan_subgoal(e,S,dict(заряд=False))['reason'],'already_met')
        self.assertEqual(self.api.plan_subgoal(e,S,dict(заряд=True))['reason'],'direct')
        self.assertEqual(self.api.plan_subgoal(e,S,dict(свет=1))['status'],'missing_observation')
        self.assertEqual(self.api.plan_subgoal(e,S,GOAL,limit=2)['status'],'no_plan')
        with self.assertRaises(ValueError):
            self.api.plan_subgoal(e,S,dict(заряд=1))

    def test_history_preserve_and_explicit_task(self):
        e = self.start()
        opts = dict(after=[A[0]],preserve=dict(цвет=False),limit=2)
        d = self.api.plan_subgoal(e,S,GOAL,**opts)
        r = d['proposal']['subgoal']
        self.assertEqual(r['condition'],dict(замок=True))
        self.assertTrue(all(A[2] not in c['prefix'] for c in r['cases']))
        self.assertEqual(self.api.verify_subgoal(e,S,GOAL,board,**opts)['spent'],d['cost'])
        self.assertNotIn('subgoal',self.api.plan_task(self.api.latest('Пульт')['episode'],S,
                         GOAL,via=[dict(замок=True)],skills=[]))
        self.assertEqual(self.api.plan_subgoal(e,S,GOAL)['status'],'superseded')

    def test_limits_preserve_the_baseline(self):
        e = self.start()
        for attr in ('MAX_RULES','MAX_PAIRS'):
            with patch.object(inner_subgoal,attr,0):
                p = self.api.plan_subgoal(e,S,GOAL)
                self.assertEqual(p['reason'],'search_limit')
                self.assertEqual(len(p['proposal']['actions']),3)

    def test_bound_history_is_saved_before_read_and_recalled(self):
        e = self.start()
        calls = []
        def read(q):
            records = self.memory.get(q.episode).active('inner_intention')
            self.assertEqual(len(records),1)
            self.assertIn(list(q.actions),records[0].data['branches'])
            self.assertFalse(hasattr(q,'condition') or hasattr(q,'forecast'))
            calls.append(q.ticket)
            return board(q)
        d = self.api.plan_subgoal(e,S,GOAL)
        self.assertTrue(d['proposal']['subgoal']['new'])
        self.assertEqual(self.api.verify_subgoal(e,S,GOAL,self.fail,
                         reference=REF,budget=d['with_reference']-1)['spent'],0)
        checked = self.api.verify_subgoal(e,S,GOAL,read,reference=REF,budget=d['with_reference'])
        self.assertEqual((checked['status'],checked['external']),('verified_on_copy','matched'))
        self.assertEqual(checked['audit']['proposal'],d['proposal'])
        self.assertEqual(len(set(calls)),16)
        self.assertEqual(checked['spent'],84)
        self.assertFalse(checked['executable'] or checked['localised'])
        latest = checked['episode']
        other = Intelligence.inner_world(self.folder)
        self.assertEqual(checked,other.subgoal_result(latest,S))
        self.assertEqual(other.skill(latest)['skill']['task']['goal'],GOAL)
        self.assertFalse(other.plan_subgoal(latest,S,GOAL)['proposal']['subgoal']['new'])
        self.assertEqual(other.continue_task(latest,S,self.fail)['status'],'reference_unverified')
        self.assertEqual(other.subgoal_result(latest,replace(S,event='другое'))['status'],'changed')
        self.assertTrue(other.withdraw(e,'привязка'))
        self.assertEqual(other.subgoal_result(latest,S)['status'],'withdrawn')
        self.assertTrue(self.memory.get(latest).active('inner_intention'))

    def test_semantic_alias_of_prior_goal(self):
        def twin(q):
            return trace(q,[dict(x,готовность=x['замок'] and x['заряд'],
                                 готов=x['замок'] and x['заряд']) for x in board(q).frames])
        e = self.start(twin)
        before = self.api.solve_task(e,S,dict(готовность=True),twin)
        r = self.api.plan_subgoal(before['episode'],S,GOAL)['proposal']['subgoal']
        self.assertEqual(r['equivalent_rules'],2)
        self.assertEqual(r['condition'],dict(готов=True))
        self.assertFalse(r['new'])
        self.assertEqual(r['previous']['condition'],dict(готовность=True))

    def test_return_through_another_checked_preparation(self):
        reviewed = self.api.verify_subgoal(self.start(),S,GOAL,board)
        e = reviewed['episode']
        record = self.api.skill(e)['skill']
        alternative = next(p for p in record['checkpoint']['prefixes'] if A[2] in p)
        self.assertNotIn(A[2],record['ticks'])
        other = Intelligence.inner_world(self.folder)
        opts = dict(after=alternative,limit=1)
        plan = other.plan_task(e,S,GOAL,**opts)
        self.assertEqual(plan['actions'],[A[3]])
        self.assertEqual(plan['parts'][0]['checkpoint'],dict(замок=True,заряд=True))
        self.assertEqual(plan['parts'][0]['source'],e)
        self.assertFalse(plan['observed'] or plan['executable'])
        self.assertNotIn('parts',other.plan_task(e,S,GOAL,skills=[],**opts))
        # Та же картинка после неиспытанной последовательности.
        extra = other.plan_task(e,S,GOAL,after=alternative+[A[2],A[2]],limit=1)
        self.assertNotIn('parts',extra)
        self.assertEqual(other.plan_task(e,S,GOAL,after=[A[0]],limit=1)['status'],'no_plan')
        solved = other.solve_task(e,S,GOAL,board,**opts)
        self.assertEqual(solved['status'],'verified_on_copy')
        self.assertEqual(solved['spent'],2*(len(alternative)+2))
        self.assertEqual(other.skill(solved['episode'])['skill']['dependencies'],[e])
        self.assertTrue(other.withdraw_skill(e,'отзыв подтверждения'))
        self.assertEqual(other.skill(solved['episode'])['status'],'withdrawn')

    def test_replay_does_not_transfer_checked_prefix_to_another_scope(self):
        e = self.api.verify_subgoal(self.start(),S,GOAL,board)['episode']
        record = self.api.skill(e)['skill']
        alternative = next(p for p in record['checkpoint']['prefixes'] if A[2] in p)
        changed = replace(S,event='новый такт')
        fresh = self.api.learn('Другой пульт',changed,A,board,roots=ROOTS,depth=0,budget=4096)
        plan = self.api.plan_task(fresh['episode'],changed,GOAL,after=alternative,limit=1,skills=[e])
        self.assertNotIn('parts',plan)
        self.assertFalse(plan['executable'])
        # Даже при тех же обозначениях и таблице это новый опыт с иными источниками.
        again = self.api.learn('Пульт',S,A,board,roots=('новый','второй'),depth=0,budget=4096)
        p = self.api.plan_task(again['episode'],S,GOAL,after=alternative,limit=1,skills=[e])
        self.assertNotIn('parts',p)

    def test_single_success_does_not_teach_a_rule_about_other_routes(self):
        e = self.api.solve_task(self.start(),S,GOAL,board)['episode']
        self.assertNotIn('checkpoint',self.api.skill(e)['skill'])
        p = self.api.plan_task(e,S,GOAL,after=list(A[:3]),limit=1)
        self.assertNotIn('parts',p)

    def test_reject_stale_or_dependent_external_check(self):
        e = self.start()
        for ref in (replace(REF,independent=False),replace(REF,current=False),
                    replace(REF,paired=False),replace(REF,root=' ВИД '),replace(REF,read=board)):
            d = self.api.verify_subgoal(e,S,GOAL,board,reference=ref)
            self.assertEqual((d['status'],d['spent']),('reference_unverified',0))
        self.assertEqual(self.api.latest('Пульт')['episode'],e)
        self.assertEqual(self.api.verify_subgoal(e,replace(S,body='иное'),GOAL,
                                                 self.fail)['status'],'changed')

    def test_changed_consequence_is_not_a_skill(self):
        def broken(q):
            return trace(q,[dict(x,получено=False) for x in board(q).frames])
        e = self.start()
        d = self.api.verify_subgoal(e,S,GOAL,broken)
        self.assertEqual(d['status'],'refuted')
        self.assertTrue(d['audit']['differences'])
        self.assertEqual(self.api.skill(d['episode'])['status'],'no_skill')
        self.assertEqual(self.api.recall(e)['status'],'model')
        self.assertEqual(self.api.subgoal_result(d['episode'],S),d)
        self.assertIn('опровергла',Conversation(self.folder).intent(
            'Что показала проверка подцели в модели «Пульт»?'))

    def test_primary_matches_but_reference_disagrees(self):
        def broken(q):
            return trace(q,[dict(x,получено=False) for x in board(q).frames])
        d = self.api.verify_subgoal(self.start(),S,GOAL,board,reference=replace(REF,read=broken))
        self.assertEqual(d['status'],'reference_conflict')
        self.assertEqual(self.api.skill(d['episode'])['status'],'no_skill')
        self.assertTrue(d['audit']['observed'])

    def test_withdrawal_during_review_keeps_charge_without_authorising_skill(self):
        e = self.start()
        calls = []
        def reverse(q):
            if not calls:
                self.assertTrue(self.api.withdraw(e,'отзыв во время опыта'))
            calls.append(len(q.ticks)+1)
            return board(q)
        d = self.api.verify_subgoal(e,S,GOAL,reverse)
        self.assertEqual((d['status'],d['spent']),('withdrawn',sum(calls)))
        self.assertGreater(sum(calls),0)
        self.assertEqual(self.api.skill(d['episode'])['status'],'no_skill')

    def test_no_credit_for_proxy_reset_or_stolen_receipt(self):
        for attr,expected in ((dict(at_outcome=False),'proxy'),(dict(reset=False),'no_reset'),
                              (dict(ticket='чужой'),'wrong_request'),(dict(same_path=False),'path_unverified')):
            d = self.api.verify_subgoal(self.start(),S,GOAL,lambda q:replace(board(q),**attr))
            self.assertEqual(d['status'],expected)
            self.assertEqual(self.api.skill(d['episode'])['status'],'no_skill')

    def test_chat_read_only_and_corrected_mission(self):
        e = self.start()
        before = self.memory.get(e)
        c = Conversation(self.folder)
        topic = ' в модели «Пульт», чтобы получить получено = да'
        for question in ('Какую подцель ты выберешь','Что нужно сначала'):
            msg = c.intent(question+topic+'?')
            self.assertIn('замок = да, заряд = да',msg)
            self.assertNotIn('цвет',msg)
        self.assertIsNone(c.intent('Проверь подцель'+topic+'?'))
        self.assertIn('наблюдатель',c.intent('Проверь подцель'+topic))
        self.assertEqual(self.memory.get(e),before)

    def test_shape_on_copy_through_dialogue(self):
        image = visual(encode(dict(seed=0,parts=[
            ['box',x,0,0,.03,.35,.55,0,0,0] for x in (-1,1,0,.16)])))
        subject = self.memory.remember(dict(kind='display',attempt='A',geometry=image['geometry']),
                                       'Лад',visual=image)
        self.memory.add(subject,'name',dict(text='Лад'))
        saved = self.memory.get(subject)
        c = Conversation(self.folder)
        self.assertIn('различаю',c.intent('Изучи поведение «Лад»'))
        query = ' для «Лад», чтобы открыть проход 20'
        self.assertIn('проход шириной 10 %',c.intent('Какую подцель выберешь'+query+'?'))
        self.assertIsNone(c.intent('Проверь подцель'+query+'?'))
        self.assertIn('прогноз совпал',c.intent('Проверь подцель'+query))
        self.assertIn('Внешнего подтверждения нет',Conversation(self.folder).intent(
            'Что показала проверка подцели для «Лад»?'))
        self.assertEqual(saved,self.memory.get(subject))
