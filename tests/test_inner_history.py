# SPDX-License-Identifier: AGPL-3.0-only
"""История до вопроса. Изоляция профилей и перезапуск перед продолжением."""
from dataclasses import replace
from pathlib import Path
import shutil
import sys
import tempfile
from unittest import TestCase
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/path) for path in (
    'BOGOM-CORE/v2','BOGOM-INTELLIGENCE','BOGOM-INTELLIGENCE/gpu/text3d','BOGOM-MOTION')]

from intelligence import Intelligence
from inner_history import sufficient
from inner_outlook import compatible, decide, Outlook, scenarios
from inner_retention import FIELDS, pack, unpack
from semantic_dialogue import Conversation
from semantic_memory import encode, Meanings
import test_inner_outlook as lab
import test_inner_initiative as calls
import test_inner_study as tasks


class Selection(TestCase):
    def test_equal_last_step_does_not_replace_joint_support(self):
        # Одинаковая последняя проба, разный совместный ответ.
        rows = [[['A'],[1],3],[['B'],[1],3],[['C'],[1],3]]
        masks = [[0,2,3],[0,1,3],[0,1,2]]
        result = sufficient(rows,masks,4)
        self.assertEqual(result['indices'],[0,1,2])
        self.assertEqual(result['surviving'],[0])
        self.assertEqual(sufficient(rows,[[1,2,3]]+masks[1:],4)['surviving'],[1])
        self.assertEqual(sufficient(rows,[[1],[2],[0,1]],4)['surviving'],[])

    def test_shortest_record_can_keep_two_small_witnesses_instead_of_one(self):
        rows = [[['A'],['x'*200],3],[['B'],[1],3],[['C'],[1],3]]
        d = sufficient(rows,[[2],[2,1],[0,2]],3)
        self.assertEqual((d['indices'],d['surviving'],d['spent'],d['used']),([1,2],[2],9,3))

    def test_apply_all_future_costs_and_counts(self):
        menu = [dict(word=[str(k)],price=3,
                     results=[(encode([x]),8,bool(x)) for x in col])
                for k,col in enumerate(((0,0,1,1),(0,0,0,1),(0,1,0,1)))]
        rows = [[['0'],[0],3],[['1'],[0],3]]
        states = scenarios(menu)
        masks = [compatible(menu,states,*r) for r in rows]
        kept = sufficient(rows,masks,len(states))
        self.assertEqual(kept['indices'],[0])
        for checks in range(2,5):
            for budget in range(6,25):
                value = Outlook(36,4,checks)
                before = decide(menu,rows,budget,value)
                after = decide(menu,kept['observations'],budget,value,paid=3,omitted=1)
                self.assertEqual(before,after)

    def test_capacity_in_bytes_and_isolation(self):
        d = dict(object={'subject':'плата'},cause='история',step=dict(next='reassess'),
                 plan=['AB'],trace=[['ответ']],evidence=['проверка'])
        for budget in (0,1,32,64,100,140,175,300):
            block = pack('ключ','момент',d,budget)
            self.assertLessEqual(len(block),budget)
            data = unpack('ключ','момент',block)
            if data:
                self.assertIn('object',data)
                self.assertEqual(data,{k:d[k] for k in data})
            for case,stamp in [('ключ','позже'),('чужой','момент')]:
                self.assertFalse(unpack(case,stamp,block))
            self.assertFalse(unpack('ключ','момент',block+b'!'))
        self.assertEqual(data,d)
        for limit in (False,-1,65537,1.5):
            with self.assertRaises(ValueError):
                pack('ключ','момент',d,limit)

    def test_empty_profile(self):
        with tempfile.TemporaryDirectory() as folder:
            api = Intelligence.inner_world(folder)
            self.assertEqual(api.case_history('нет')['status'],'unknown_case')
            self.assertFalse(api.memory.path.exists())
            self.assertIn('целей сейчас нет',Conversation(folder).intent('На чём мы остановились?'))


class Return(TestCase):
    @classmethod
    def setUpClass(cls):
        lab.Review.setUpClass.__func__(cls)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)/'profile'
        shutil.copytree(self.root/'base',self.folder)
        self.b = lab.Board('г')
        self.token = self.api().start_project(self.e,lab.S,budget=4096,outlook=lab.T)['project']

    def api(self):
        return Intelligence.inner_world(self.folder)

    def step(self):
        return self.api().resume_project(lab.S,self.b.read,reference=self.b.reference,budget=4096)

    def packet(self):
        with self.api().memory.transaction() as db:
            return db.execute('SELECT packet FROM inner_cases WHERE token=?',(self.token,)).fetchone()[0]

    def substitute(self,packet):
        with self.api().memory.transaction(True) as db:
            db.execute('UPDATE inner_cases SET packet=? WHERE token=?',(packet,self.token))

    def test_late_question_does_not_parse_archive(self):
        self.assertEqual(self.step()['status'],'probed')
        with patch.object(Meanings,'_read',side_effect=AssertionError):
            for question in FIELDS:
                report = self.api().case_history(self.token,question)
                self.assertEqual(report['status'],'retained')
                self.assertLessEqual(report['bytes'],1024)
                self.assertFalse(report['executable'])
                expected = {'object',question}
                if question=='trace':
                    expected.add('plan')
                self.assertEqual(set(report['data']),expected)
            report = self.api().case_history(self.token)
            self.assertEqual(report['data']['cause']['goal'],lab.goal(3))
            self.assertEqual(report['data']['object']['scope']['subject'],lab.S.subject)
            self.assertEqual(report['data']['step']['next'],'reassess')
        with self.assertRaises(ValueError):
            self.api().case_history(self.token,'лишнее')

    def test_early_interruption_is_never_an_empty_response(self):
        log = []
        def stop(q):
            log.append(q.root)
            if len(log)>1:
                raise InterruptedError()
            return self.b.read(q)
        with self.assertRaises(InterruptedError):
            self.api().resume_project(lab.S,stop,reference=self.b.reference,budget=4096)
        d = self.api().case_history(self.token)['data']
        self.assertEqual(d['plan'][0]['roots'],[*lab.R,self.b.reference.root])
        self.assertEqual(d['trace'][0]['reads'][0][1],'accepted')
        self.assertEqual(len(d['trace'][0]['reads']),1)
        self.assertIsNone(d['evidence'])
        self.assertEqual((d['step']['state'],d['step']['next']),('unconfirmed','wait'))
        self.assertEqual(self.step()['status'],'waiting')
        self.assertIn('1 из 3',Conversation(self.folder).intent('На чём мы остановились?'))

    def test_cancelled_and_swapped_cache(self):
        before = self.packet()
        self.api().cancel_project(self.token,'отмена')
        data = self.api().case_history(self.token)['data']
        self.assertEqual(data['step']['state'],'cancelled')
        self.substitute(before)
        self.assertEqual(self.api().case_history(self.token)['status'],'archive_required')
        self.assertEqual(self.api().case_history(self.token,'step',archive=True)['data']['step'],data['step'])
        self.assertEqual(self.step()['status'],'empty')
        self.assertEqual(self.b.spent,0)

    def test_new_question_uses_named_archive_only_when_requested(self):
        api = Intelligence.inner_world(self.folder,case_bytes=1)
        r = api.resume_project(lab.S,self.b.read,reference=self.b.reference,budget=4096)
        self.assertEqual(r['status'],'probed')
        d = self.api().case_history(self.token,'plan')
        self.assertEqual((d['status'],d['data'],d['bytes']),('archive_required',{},0))
        recovered = self.api().case_history(self.token,'plan',archive=True)
        self.assertEqual(recovered['status'],'archive')
        self.assertEqual(recovered['data']['plan'][0]['word'],r['decision']['word'])
        self.assertEqual(self.api().next_project()['decision']['checks_used'],1)

    def test_old_profile_and_corruption_have_the_same_decision(self):
        for i in range(3):
            self.assertEqual(self.step()['status'],'probed')
        before = self.api().next_project()['decision']
        self.substitute(b'wrong')
        self.assertEqual(self.api().case_history(self.token)['status'],'archive_required')
        self.assertEqual(self.api().next_project()['decision'],before)
        with self.api().memory.transaction(True) as db:
            db.execute('DROP TABLE inner_cases')
        self.assertEqual(self.api().next_project()['decision'],before)
        self.assertEqual(self.api().case_history(self.token,archive=True)['status'],'archive')
        self.assertEqual(self.step()['status'],'probed')
        d = self.api().case_history(self.token)
        self.assertEqual((d['status'],d['data']['evidence']['indices']),('retained',[3]))
        self.assertEqual(d['data']['evidence']['spent'],36)
        self.assertEqual(self.api().next_project()['decision']['remaining'],4060)
        self.assertEqual(self.step()['status'],'verified_on_copy')
        self.assertEqual(self.api().case_history(self.token)['data']['step']['state'],'completed')

    def test_saved_material_cannot_replace_live_authority(self):
        self.assertEqual(self.step()['status'],'probed')
        for field in lab.S.__dataclass_fields__:
            d = self.api().resume_project(replace(lab.S,**{field:'?'}),self.fail,reference=self.b.reference)
            self.assertEqual(d['status'],'changed')
        self.api().withdraw(self.archive,'отзыв')
        self.assertEqual(self.step()['status'],'waiting')
        self.assertEqual(self.api().case_history(self.token)['data']['step']['state'],'matched')
        self.assertEqual(self.b.spent,9)

    def test_interruption_after_three_probes_keeps_their_joint_constraint(self):
        for _ in range(3):
            self.step()
        def stop(q):
            raise InterruptedError()
        with self.assertRaises(InterruptedError):
            self.api().resume_project(lab.S,stop,reference=self.b.reference,budget=4096)
        d = self.api().case_history(self.token,archive=True)['data']
        self.assertEqual((len(d['plan']),len(d['trace'])),(4,4))
        self.assertEqual(d['trace'][-1]['reads'],[])
        self.assertEqual(d['evidence']['indices'],[0,1,2])
        self.assertEqual(d['step']['next'],'wait')
        self.assertEqual(self.step()['status'],'waiting')


class Deferred(TestCase):
    def test_same_goal_different_prefixes(self):
        with tempfile.TemporaryDirectory() as folder:
            api = Intelligence.inner_world(folder)
            rig = tasks.board(('в','б'))
            tasks.start(api,'Архив',rig,replace(tasks.S,body='А'),1)
            e = tasks.start(api,'Пульт',rig)
            slow = api.defer_task(e,tasks.S,dict(x=1),after=('а',))['request']
            fast = api.defer_task(e,tasks.S,dict(x=1))['request']
            before = api.case_history(slow)['data']
            self.assertEqual(before['plan']['task']['after'],['а'])
            self.assertEqual(before['step']['next'],'find_path')
            lesson = api.study(e,tasks.S,rig,budget=512)
            api = Intelligence.inner_world(folder)
            d = api.return_to_task(lesson['episode'],tasks.S,rig)
            self.assertEqual(d['status'],'verified_on_copy')
            api = Intelligence.inner_world(folder)
            self.assertEqual(api.case_history(slow)['data'],before)
            ended = api.case_history(fast)['data']
            self.assertEqual(ended['step']['state'],'returned')
            self.assertEqual(ended['trace'][0]['episode'],d['episode'])
            self.assertEqual(ended['trace'][0]['word'],['в','б'])
            self.assertEqual(api.plan_return(d['episode'],tasks.S)['selected']['request'],slow)


class Service(TestCase):
    @classmethod
    def setUpClass(cls):
        calls.Initiative.setUpClass.__func__(cls)

    def setUp(self):
        calls.Initiative.setUp(self)

    def serve(self,n=1,**kw):
        key,witness = calls.record(self.api,self.e,calls.S,'новое',n)
        return self.api.serve_request(self.e,calls.S,key,kw.pop('read',calls.panel),
            reference=calls.REF,actor='Лев',witness=witness,now=12,deadline=9,**kw)

    def read(self,token):
        return Intelligence.inner_world(self.root).case_history(token,archive=True)['data']

    def test_early_success_does_not_observe_the_tail(self):
        r = self.serve(2)
        d = self.read(r['operation'])
        self.assertEqual(d['step']['confirmed'],1)
        self.assertGreater(len(d['plan']['order']),1)
        self.assertEqual([x['word'] for x in d['evidence']],d['plan']['order'][:1])
        self.assertEqual([x['root'] for x in d['trace']],[*calls.ROOTS,calls.REF.root])
        self.assertEqual(d['step']['received'],3)
        text = Conversation(self.root).intent('Что осталось от последней просьбы в модели «Кнопки»?')
        self.assertIn('итог неизвестен',text)

    def test_partial_and_timeout_are_not_success(self):
        r = self.serve(budget=9)
        d = self.read(r['operation'])
        self.assertEqual(d['step']['state'],'budget')
        self.assertEqual(d['step']['confirmed'],1)
        self.assertEqual(d['step']['received'],3)
        self.assertEqual(d['plan']['order'][0],r['observations'][0]['word'])
        self.assertEqual(d['evidence'],r['observations'])

    def test_no_response_is_not_a_zero(self):
        r = self.serve(read=lambda q:None)
        d = self.read(r['operation'])
        self.assertEqual(d['step']['state'],'unavailable')
        self.assertEqual(d['trace'][0]['status'],'unavailable')
        self.assertEqual(d['step']['received'],0)
        self.assertEqual(d['evidence'],[])

    def test_process_interruption_is_distinct_from_an_issued_order(self):
        def stop(q):
            if q.root==calls.ROOTS[1]:
                raise InterruptedError()
            return calls.panel(q)
        with self.assertRaises(InterruptedError):
            self.serve(read=stop)
        op = self.api.initiative_result(self.e,calls.S)['operation']
        d = self.read(op)
        self.assertEqual(d['step']['state'],'interrupted')
        self.assertEqual((d['step']['issued'],d['step']['received']),(2,1))
        self.assertIsNone(d['trace'][-1]['received'])
        self.assertFalse(d['evidence'])
