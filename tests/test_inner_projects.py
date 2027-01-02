# SPDX-License-Identifier: AGPL-3.0-only
"""Одна цель на разных запусках профиля. Рабочих устройств и данных нет."""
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
from inner_request import RequestOrigin
from semantic_dialogue import Conversation
from test_inner_difficulty import A, S, OLD, R, REF, board, goal, witness


class Projects(TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name)
        api = Intelligence.inner_world(cls.root/'base')
        r = api.learn('Пример',OLD,A,board,roots=R,budget=4096,depth=0)
        for word in ('01','331'):
            r = api.check(r['episode'],OLD,[A[int(i)] for i in word],board,budget=4096)
        cls.example = r['episode']
        cls.e = api.learn('Пульт',S,A,board,roots=R,depth=0)['episode']

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)/'profile'
        shutil.copytree(self.root/'base',self.folder)
        self.api = self.reopen()

    def reopen(self):
        return Intelligence.inner_world(self.folder)

    def start(self):
        d = self.api.start_project(self.e,S)
        self.assertEqual((d['status'],d['goal'],d['spent']),('saved',goal(1),0))
        return d['project']

    def train(self):
        d = self.api.train_difficulty(self.e,S,board,reference=REF)
        self.assertEqual(d['status'],'verified_on_copy')
        self.e = d['episode']
        return d['following']['project']

    def blocked(self,reason):
        d = self.reopen().resume_project(S,self.fail,reference=REF)
        self.assertEqual((d['status'],d['spent']),('waiting',0))
        self.assertIn(reason,[r['status'] for r in d['deferred']])

    def test_idle_without_memory_creates_nothing(self):
        profile = self.folder/'unused'
        api = Intelligence.inner_world(profile)
        self.assertEqual(api.recovered_projects,())
        self.assertEqual(api.next_project()['status'],'empty')
        self.assertEqual(api.resume_project(S,self.fail)['status'],'empty')
        self.assertFalse(profile.exists())

    def test_auto_capture_after_practice_and_read_only_dialogue(self):
        token = self.train()
        before = self.api.memory.get(self.e)
        api = self.reopen()
        self.assertEqual(api.recovered_projects,(token,))
        q = 'К какой цели ты вернёшься?'
        answer = Conversation(self.folder).intent(q)
        self.assertIn('Пульт',answer)
        self.assertIn('номер = 2',answer)
        self.assertEqual(api.next_project()['goal'],goal(2))
        self.assertEqual(api.memory.get(self.e),before)
        r = api.resume_project(S,board,reference=REF)
        self.assertEqual((r['status'],r['mastered'],r['spent']),('verified_on_copy',1,6))
        self.assertFalse(r['executable'])
        self.assertEqual(self.reopen().project_status(token)['status'],'completed')
        self.assertEqual(self.reopen().next_project()['goal'],goal(3))

    def test_one_slot_only_and_ordinary_training_closes_same_project(self):
        token = self.start()
        self.assertEqual(self.api.start_project(self.e,S)['status'],'already_saved')
        second = self.train()
        self.assertNotEqual(token,second)
        self.assertEqual(self.reopen().recovered_projects,(second,))
        self.assertEqual(self.api.project_status(token)['result']['skill'],self.e)
        self.assertEqual(self.api.cancel_project(token,'поздно')['status'],'closed')

    def test_timing_never_grants_a_new_attempt(self):
        token = self.start()
        with patch('inner_projects.time.time_ns',return_value=0):
            self.assertIsNone(self.reopen().next_project()['elapsed_ns'])
        with patch('inner_projects.time.time_ns',return_value=8*10**18):
            self.assertGreater(self.reopen().next_project()['elapsed_ns'],10**18)
            self.assertEqual(self.reopen().resume_project(S,self.fail)['status'],'reference_unverified')
        self.assertEqual(self.reopen().project_status(token)['status'],'open')

    def test_cancel_is_terminal_and_does_not_forget_skill(self):
        token = self.train()
        earlier = self.api.project_status(token)['saved']
        self.assertEqual(self.reopen().cancel_project(token,'отмена')['status'],'cancelled')
        self.assertEqual(self.api.cancel_project(token,'повтор')['status'],'already_cancelled')
        self.assertEqual(self.api.start_project(self.e,S)['status'],'closed')
        self.assertEqual(self.reopen().resume_project(S,self.fail,reference=REF)['status'],'empty')
        self.assertEqual(self.api.train_difficulty(self.e,S,self.fail,reference=REF)['status'],'cancelled')
        report = self.reopen().project_status(token)
        self.assertEqual((report['saved'],report['end']['reason']),(earlier,'отмена'))
        self.assertEqual(self.api.skill(self.e)['status'],'available')

    def test_other_world_with_same_name_and_scope(self):
        token = self.start()
        self.api.learn('ПУЛЬТ',S,A,board,roots=R,depth=0)
        self.blocked('superseded')
        self.assertEqual(self.api.cancel_project(token,'другая копия')['status'],'cancelled')
        self.assertEqual(self.reopen().next_project()['status'],'empty')

    def test_binding_of_all_seven_fields(self):
        token = self.start()
        for field in S.__dataclass_fields__:
            d = self.reopen().resume_project(replace(S,**{field:'замена'}),self.fail,reference=REF)
            self.assertEqual((d['status'],d['spent']),('changed',0))
        self.assertEqual(self.reopen().next_project()['project'],token)

    def test_no_old_reference_or_budget_on_return(self):
        token = self.train()
        for ref in (None,replace(REF,independent=False),replace(REF,current=False),
                    replace(REF,paired=False),replace(REF,root='другой'),
                    replace(REF,root=R[0]),replace(REF,read=self.fail)):
            d = self.api.resume_project(S,self.fail,reference=ref)
            self.assertEqual((d['status'],d['spent']),('reference_unverified',0))
        d = self.api.resume_project(S,self.fail,reference=REF,budget=5)
        self.assertEqual((d['status'],d['needed'],d['spent']),('budget',6,0))
        self.assertEqual(self.api.next_project()['project'],token)
        self.assertEqual(self.reopen().resume_project(S,board,reference=REF,budget=6)['spent'],6)

    def test_deferred_task_and_later_episode_of_same_chain(self):
        self.start()
        used = self.api.solve_task(self.e,S,goal(2),board,reference=REF)
        self.assertEqual(used['status'],'verified_on_copy')
        plan = self.reopen().next_project()
        self.assertEqual((plan['source'],plan['episode'],plan['goal']),(self.e,used['episode'],goal(1)))
        self.api.defer_task(used['episode'],S,goal(8))
        self.blocked('task_pending')
        self.assertIn('поручение',Conversation(self.folder).intent('Какая цель осталась незавершённой?'))

    def test_later_verified_episode_keeps_actual_result(self):
        token = self.start()
        self.api.solve_task(self.e,S,goal(2),board,reference=REF)
        r = self.reopen().resume_project(S,board,reference=REF)
        self.assertEqual(r['mastered'],1)
        self.assertEqual(self.api.project_status(token)['status'],'completed')
        self.assertEqual(self.reopen().next_project()['goal'],goal(3))

    def test_withdrawn_basis_and_achieved_skill_are_separate(self):
        token = self.start()
        self.train()
        self.api.withdraw_skill(self.e,'ошибка оценки')
        self.blocked('basis_changed')
        old = self.reopen().project_status(token)
        self.assertEqual((old['status'],old['valid']),('completed',False))

    def test_withdrawn_archive_cannot_be_substituted(self):
        self.start()
        self.assertTrue(self.api.withdraw(self.example,'отзыв опыта'))
        self.blocked('basis_changed')

    def test_new_request_does_not_rewrite_old_project(self):
        token = self.start()
        self.api.record_request(self.e,S,goal(2),RequestOrigin('1','Ира','Лев','опыт','текст',True))
        self.blocked('choice_changed')
        self.assertEqual(self.api.project_status(token)['saved']['goal'],goal(1))

    def test_cancellation_of_source_request(self):
        req = RequestOrigin('1','Ира','Лев','опыт','текст',True)
        msg = self.api.record_request(self.e,S,goal(1),req)
        self.start()
        self.api.withdraw_request(self.e,S,msg['request'],author='Ира',conversation='опыт')
        self.blocked('no_history')

    def test_implicit_stream_cannot_hide_new_speaker(self):
        self.api.record_request(self.e,S,goal(1),RequestOrigin('1','Ира','Лев','опыт','текст',True))
        self.start()
        self.api.record_request(self.e,S,goal(2),RequestOrigin('2','Миша','Лев','опыт','текст',True))
        self.blocked('mixed_history')

    def test_available_copy_does_not_consume_first_unrelated_goal(self):
        first = self.start()
        second = replace(S,subject='прибор',event='другое событие')
        e = self.api.learn('Другой',second,A,board,roots=R,depth=0)['episode']
        token = self.api.start_project(e,second)['project']
        self.assertEqual(self.api.next_project()['project'],first)
        d = self.reopen().resume_project(second,board,reference=REF)
        self.assertEqual((d['project'],d['status']),(token,'verified_on_copy'))
        self.assertEqual(self.reopen().next_project()['project'],first)

    def test_other_profile_and_waiting_item_cannot_hide_ready_project(self):
        token = self.start()
        self.api.defer_task(self.e,S,goal(8))
        e = self.api.learn('Второй',S,A,board,roots=R,depth=0)['episode']
        new = self.api.start_project(e,S)['project']
        other = Intelligence.inner_world(self.folder.parent/'other')
        self.assertEqual(other.project_status(new)['status'],'unknown_project')
        api = self.reopen()
        self.assertEqual(api.recovered_projects,(token,new))
        d = api.next_project()
        self.assertEqual((d['project'],d['deferred'][0]['project']),(new,token))
        self.assertEqual(api.resume_project(S,board,reference=REF)['project'],new)

    def test_conflict_cannot_repeat_or_close_as_verified(self):
        token = self.start()
        def bad(q):
            t = witness(q)
            return replace(t,frames=t.frames[:-1]+(goal(0),))
        r = self.api.resume_project(S,board,reference=replace(REF,read=bad))
        self.assertEqual(r['status'],'reference_conflict')
        self.assertEqual(self.reopen().project_status(token)['status'],'unconfirmed')
        self.blocked('unconfirmed')

    def test_claim_survives_interruption_before_first_answer(self):
        token = self.start()
        def interrupt(q):
            other = self.reopen()
            self.assertEqual(other.project_status(token)['status'],'unconfirmed')
            self.assertEqual(other.resume_project(S,self.fail,reference=REF)['status'],'waiting')
            raise InterruptedError()
        with self.assertRaises(InterruptedError):
            self.api.resume_project(S,interrupt,reference=REF)
        self.assertEqual(self.reopen().project_status(token)['status'],'unconfirmed')
        self.assertIn('исход неизвестен',Conversation(self.folder).intent('К какой цели вернёшься?'))

    def test_interruption_of_first_ordinary_slot_is_visible(self):
        def stop(q):
            raise InterruptedError()
        with self.assertRaises(InterruptedError):
            self.api.train_difficulty(self.e,S,stop,reference=REF)
        self.blocked('unconfirmed')
        token, = self.reopen().recovered_projects
        self.assertEqual(self.api.project_status(token)['saved']['goal'],goal(1))

    def test_cancel_between_selection_and_claim(self):
        import inner_projects
        token = self.start()
        attempt = inner_projects.attempt
        def race(*args):
            self.reopen().cancel_project(token,'остановка до начала')
            return attempt(*args)
        with patch.object(inner_projects,'attempt',race):
            r = self.api.resume_project(S,self.fail,reference=REF)
        self.assertEqual((r['status'],r['spent']),('basis_changed',0))
        self.assertEqual(self.reopen().project_status(token)['status'],'cancelled')

    def test_command_must_be_verified_in_new_readings(self):
        self.start()
        r = self.api.resume_project(S,lambda q:replace(board(q),reset=False),reference=REF)
        self.assertEqual(r['status'],'no_reset')
        self.blocked('unconfirmed')

    def test_unknown_tokens_and_bounds(self):
        self.assertEqual(self.api.cancel_project('нет','отмена')['status'],'unknown_project')
        with self.assertRaises(ValueError):
            self.api.cancel_project('ключ','')
        for n in (False,-1,8193):
            with self.assertRaises(ValueError):
                self.api.resume_project(S,board,reference=REF,budget=n)
