# SPDX-License-Identifier: AGPL-3.0-only
"""Давний навык влияет на выбор первой пробы. Его вывод не переносится."""
from dataclasses import replace
from pathlib import Path
import tempfile
from unittest import TestCase

from test_inner_recovery import A, S, OLD, GOAL, ROOTS, Panel, Intelligence, Conversation
from inner_skills import library
from semantic_memory import encode, digest

OPTIONS = dict(limit=3,checks=32,preserve={'цел':True})
NAME = 'Лампа'


class Marked(Panel):
    def __init__(self,prep,signal,visible):
        super().__init__(prep,visible)
        self.signal = signal

    def trace(self,q,frames):
        return super().trace(q,[dict(y,код=self.signal) for y in frames])


class Experience(TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.folder = Path(work.name)/'isolated'

    def api(self):
        return Intelligence.inner_world(self.folder)

    def store(self,panel=None,scope=OLD,name=NAME,**options):
        b = panel or Panel(A[:1],True)
        api = self.api()
        e = api.learn(name,scope,A,b.read,roots=ROOTS,depth=0)['episode']
        r = api.solve_task(e,scope,GOAL,b.read,reference=b.ref,**dict(OPTIONS,**options))
        self.assertEqual(r['status'],'verified_on_copy')
        return r['episode']

    def today(self,panel=None,scope=S,name=NAME,roots=ROOTS):
        self.b = panel or Panel(A[1:2])
        self.scope = scope
        self.e = self.api().learn(name,scope,A,self.b.read,roots=roots,depth=0)['episode']
        self.b.spent = 0
        self.b.calls.clear()

    def plan(self,**options):
        return self.api().plan_task(self.e,self.scope,GOAL,**dict(OPTIONS,**options))

    def solve(self,**options):
        return self.api().solve_task(self.e,self.scope,GOAL,self.b.read,reference=self.b.ref,
                                     **dict(OPTIONS,**options))

    def test_outside_library_and_unchanged_after_notes(self):
        source = self.store()
        api = self.api()
        for i in range(17):
            self.store(Panel((),False),name='Иная '+str(i),skills=[])
        self.assertNotIn(source,[s['episode'] for s in library(api)])
        self.today()
        before = self.plan()
        self.assertEqual(before['status'],'no_plan')
        cue = before['experience']
        self.assertEqual(cue['source'],source)
        self.assertGreater(cue['position']-cue['number'],100)
        self.assertFalse(cue['executable'])
        for _ in range(5):
            api.skill(source)
            api.memory.add(source,'note',dict(text=NAME))
        self.assertEqual(self.plan(),before)
        self.assertFalse(self.b.calls)
        r = self.solve()
        self.assertEqual(r['status'],'verified_on_copy')
        self.assertEqual(r['detour']['source'],source)
        self.assertEqual(r['detour']['experience']['outcome'],'miss')
        self.assertEqual(r['proposal']['actions'],list(A[1:2]+A[-1:]))
        self.assertEqual(self.b.spent,r['spent'])
        self.assertFalse(r['executable'])

    def test_choice_is_recorded_before_first_read(self):
        source = self.store()
        self.today()
        observed = []
        def check(q):
            intent = self.api().memory.get(q.episode).active('inner_detour_intent')
            c = intent[0].data['seed']['experience']
            self.assertEqual(c['source'],source)
            self.assertEqual(c['word'],list(q.ticks))
            self.assertEqual(c['expected'],'hit')
            self.assertNotIn('outcome',c)
            observed.append(c['alternative'])
            return self.b.read(q)
        r = self.api().solve_task(self.e,S,GOAL,check,reference=self.b.ref,budget=9,**OPTIONS)
        self.assertEqual(r['status'],'budget')
        self.assertEqual(len(observed),2)
        d = self.api().recovery_result(r['episode'],S)['detour']
        self.assertEqual(len(d['trials']),1)
        self.assertNotEqual(d['trials'][0]['actions'],d['unanswered']['word'])
        self.api().withdraw_skill(source,'архив отозван')
        self.assertEqual(self.api().continue_task(r['episode'],S,self.fail,
                                                 reference=self.b.ref)['status'],'basis_changed')
        self.today()
        self.solve(budget=9)
        self.assertEqual(tuple(observed[0]['word']),self.b.calls[0][0])

    def test_decision_depends_on_joint_observations_not_recency(self):
        first = self.store(Marked(A[:1],42,True))
        last = self.store(Marked(A[1:2],37,True),replace(OLD,event='позже'))
        for code,expected in [(42,first),(37,last)]:
            self.today(Marked(A[:1],code,False))
            cue = self.plan()['experience']
            self.assertEqual(cue['compared'],[0,1])
            self.assertEqual(cue['conflicts'],[1])
            self.assertEqual(cue['source'],expected)
            self.assertFalse(self.b.calls)

    def test_no_cue_for_neighbour_or_other_scope(self):
        self.store()
        for field in ('subject','mount','body','configuration','calibration','window'):
            self.today(scope=replace(S,**{field:'иная'}))
            self.assertNotIn('experience',self.plan())
        self.today(scope=OLD)
        self.assertNotIn('experience',self.plan())
        self.today(name='Лампа 2')
        self.assertNotIn('experience',self.plan())
        self.today(roots=('камера','иное'))
        self.assertNotIn('experience',self.plan())

    def test_task_selection_overrides_automatic_lookup(self):
        self.store()
        self.today()
        for options in (dict(skills=[]),dict(limit=2),dict(checks=1),dict(after=A[:1]),
                        dict(preserve=None),dict(via=[{'фаза':1}]),dict(advice='ordered')):
            self.assertNotIn('experience',self.plan(**options))
        self.assertNotIn('experience',self.api().plan_task(self.e,S,{'фаза':1},**OPTIONS))
        self.assertNotIn('detour',self.solve(skills=[]))

    def test_incompatible_observations_do_not_enter_the_comparison(self):
        self.store(Marked(A[:1],42,True))
        self.today()
        self.assertNotIn('experience',self.plan())

    def test_new_path_and_small_budget(self):
        self.store()
        self.today(Panel(A[1:2],True))
        self.assertNotIn('experience',self.plan())
        r = self.solve()
        self.assertNotIn('detour',r)
        self.assertEqual(r['spent'],9)
        self.today()
        self.assertNotIn('detour',self.solve(budget=8))
        self.assertLessEqual(self.b.spent,8)

    def test_refusal_prevents_fallback_to_older_success(self):
        self.store()
        other = Panel(A[1:2],True)
        self.today(Panel(A[:1],True),replace(S,event='раньше'))
        self.b.ref = other.ref
        self.assertEqual(self.solve()['status'],'reference_conflict')
        self.today()
        self.assertNotIn('experience',self.plan())

    def test_withdrawn_newest_does_not_restore_an_earlier_attempt(self):
        self.store()
        newest = self.store(Panel(A[1:2],True),replace(OLD,event='позже'))
        self.api().withdraw_skill(newest,'пересмотр')
        self.today()
        self.assertNotIn('experience',self.plan())

    def test_different_requests_are_ambiguous_without_goal(self):
        self.store()
        self.store(Panel(A[1:2],True),replace(OLD,event='позже'),limit=2)
        self.today()
        self.assertEqual(self.api().recover_task(self.e,S,self.fail,reference=self.b.ref)['status'],
                         'no_failed_method')
        self.assertIn('experience',self.plan())

    def test_unknown_observation_stays_open(self):
        self.store()
        self.today()
        r = self.api().solve_task(self.e,S,GOAL,lambda q:None,reference=self.b.ref,**OPTIONS)
        self.assertEqual(r['status'],'unavailable')
        d = self.api().recovery_result(r['episode'],S)['detour']
        self.assertFalse(d['trials'])
        self.assertEqual(d['unanswered']['word'],[A[0],A[-1]])
        self.assertEqual(self.api().skill(r['episode'])['status'],'no_skill')

    def test_reference_must_be_separate_and_current(self):
        self.store()
        self.today()
        for options in (dict(current=False),dict(paired=False),dict(independent=False),
                        dict(root=ROOTS[0])):
            r = self.api().solve_task(self.e,S,GOAL,self.fail,
                                      reference=replace(self.b.ref,**options),**OPTIONS)
            self.assertEqual((r['status'],r['spent']),('reference_unverified',0))

    def change_one_mark(self,token):
        # Только копия теста. Проверка содержания даже при согласованной сумме.
        memory = self.api().memory
        with memory.transaction(True) as db:
            item,_ = memory._read(db,token)
            row = item.events[-1]
            self.assertEqual(row.kind,'inner_skill')
            prev = db.execute("SELECT checksum FROM meanings WHERE episode=? AND id<? "
                              "ORDER BY id DESC LIMIT 1",(token,row.number)).fetchone()[0]
            payload = encode(dict(row.data,ticks=[A[2],A[-1]]))
            stamp = digest([prev,row.number,row.when,row.kind,row.term,payload,row.replaces])
            db.execute("UPDATE meanings SET payload=?,checksum=? WHERE id=?",(payload,stamp,row.number))

    def test_changed_one_record_cannot_pass_as_a_new_trajectory(self):
        source = self.store()
        self.today()
        self.assertIn('experience',self.plan())
        self.change_one_mark(source)
        self.assertNotIn('experience',self.plan())

    def test_changed_one_record_during_pause(self):
        source = self.store()
        self.today()
        r = self.solve(budget=9)
        self.change_one_mark(source)
        d = self.api().recover_task(r['episode'],S,self.fail,reference=self.b.ref)
        self.assertEqual((d['status'],d['spent']),('basis_changed',0))

    def test_origin_check_and_dialogue_after_restart(self):
        source = self.store()
        self.today()
        r = self.solve()
        api = self.api()
        before = api.memory.get(r['episode'])
        ask = 'Как давний опыт повлиял на решение в модели «Лампа»?'
        answer = Conversation(self.folder).intent(ask)
        self.assertIn('вчера',answer)
        self.assertIn('Без него',answer)
        self.assertIn('поднять → включить',answer)
        self.assertEqual(before,self.api().memory.get(r['episode']))
        self.change_one_mark(source)
        self.assertEqual(self.api().skill(r['episode'])['status'],'withdrawn')
        self.assertNotIn('вчера',Conversation(self.folder).intent(ask))
