# SPDX-License-Identifier: AGPL-3.0-only
"""Один свободный выбор и отдельная проверка его пользы на поступивших позже задачах."""
from information_memory import Scope
from inner_composition import matches
from inner_future import VERSION, path_to, plan, stream_of, verify_cost
from inner_goals import binding
from inner_memory import hold
from inner_model import Pause
from inner_progress import Examination, grade
from inner_request import snapshot, state
from inner_return import waiting
from inner_scene import current
from inner_skills import Index
from semantic_memory import digest, encode


def available(index,p):
    return (all(current(index,i) for i in p['sources'][1:])
            and all(index.available(i) for i in p.get('evidence',())))


def append(api,episode,scope,item,kind,data,p,project=None):
    """Фиксация только к тому же снимку, без переписывания прежнего выбора."""
    with api.memory.transaction(True) as db:
        status,now,head = snapshot(api,db,episode,scope)
        if not now:
            return status
        if now!=item or not available(Index(api.memory,db),p):
            return 'basis_changed'
        if now.active(kind):
            return 'already_recorded'
        if kind=='inner_difficulty_intent':
            # Взятие цели и фиксация новой попытки неделимы даже при двух процессах.
            from inner_projects import claim
            result,head = claim(api,db,now,head,p,data['reference'],project)
            if result!='ready':
                return result
        head = api.memory._append(db,episode,head,kind,digest(p),data)
        if kind in ('inner_difficulty_intent','inner_difficulty_receipt'):
            from inner_history import remember
            owner = db.execute("SELECT episode FROM meanings WHERE kind='inner_project_attempt' "
                               "AND term=?",(digest(p),)).fetchone()
            if owner:
                token = api.memory._read(db,owner[0])[0].active('inner_project')[0].term
                remember(api,db,token)
        if kind=='inner_difficulty_receipt' and data['outcome']=='not_acquired':
            api.memory._append(db,episode,head,'inner_detour_pending',digest(p),dict(reason='miss'))
    return 'saved'


def run_copy(api,episode,scope,read,budget,audit):
    row,setup,samples = api._load(episode,scope,current=True)
    if row['status']!='model':
        return hold(row['status'],episode=episode,spent=0)
    owner = api.memory.get(episode)
    return api._run(owner.origin['title'],scope,setup['actions'],read,tuple(setup['roots']),
                    budget,setup['depth'],prior=(episode,row['model'],samples),audit=audit)


class Trial(Examination):
    slot = 'future_trial'

    def inspect(self,study):
        p = self.report['proposal']
        w = tuple(p['word'])
        study.record('inner_intention',dict(proposal=p,reference=self.reference.root))
        study.observe(w,'review')
        if encode(study.review['observed'])!=encode(self.external(study,w)):
            raise Pause('reference_conflict')
        self.report.update(observed=True,hit=matches(p['goal'],study.samples[w]),
                           checked=1,word=list(w),external='matched',reference=self.reference.root,
                           differences=study.review['differences'])


def invest(api,episode,scope,read,reference,**options):
    if not callable(read):
        raise ValueError('invalid observer')
    if type(scope) is not Scope:
        return hold('changed',spent=0)
    item = api.memory.get(episode)
    p = plan(api,episode,scope,**options)
    saved = perform(api,episode,scope,item,p,read,reference)
    return result(api,saved['episode'],scope) if saved['status']=='saved' else saved


class DifficultyTrial(Trial):
    slot = 'difficulty_trial'


def perform(api,episode,scope,item,p,read,reference,*,difficulty=False,project=None):
    """Общая проба и отдельное решение задачи после уточнения модели."""
    if p['status']!='planned':
        return dict(p,spent=0)
    roots = tuple(item.active('inner_start')[0].data['roots'])
    if binding(reference,read,roots)!='pending':
        return hold('reference_unverified',spent=0)
    kind = 'inner_difficulty' if difficulty else 'inner_future'
    stage = append(api,episode,scope,item,kind+'_intent',
                   dict(proposal=p,reference=reference.root),p,project)
    if stage!='saved':
        return hold(stage,spent=0)
    effort = 0
    origin = episode
    learning = p['choice']=='learn'
    hit = True
    if learning:
        audit = (DifficultyTrial if difficulty else Trial)(p,reference)
        trial = run_copy(api,episode,scope,read,p['budget'],audit)
        effort = trial.get('spent',0)
        episode = trial['episode']
        if trial['status']!='model':
            return hold(trial['status'],episode=episode,spent=effort)
        hit = trial[audit.slot]['hit']
    with api.memory.transaction() as db:
        if not available(Index(api.memory,db),p):
            return hold('basis_changed',episode=episode,spent=effort)
    # Проба могла показать новое, но навык требует отдельного выполнения
    # всей задачи на актуальной модели с новой квитанцией.
    skill = None
    outcome = 'not_acquired'
    if hit:
        decision = api.plan_task(episode,scope,p['goal'],limit=p['limit'],skills=[])
        if decision['status']!='plan' or not decision['actions']:
            return hold('no_route',episode=episode,spent=effort)
        check = api.solve_task(episode,scope,p['goal'],read,limit=p['limit'],skills=[],
                               reference=reference,attempts=1,budget=p['budget']-effort)
        effort += check['spent']
        episode = check['episode']
        if check['status']!='verified_on_copy':
            return hold(check['status'],episode=episode,spent=effort)
        skill = check['skill']
        outcome = 'acquired' if learning else 'familiar_done'
    receipt = dict(origin=origin,skill=skill,outcome=outcome,spent=effort)
    if difficulty:
        receipt.update(points=int(bool(skill)),level=len(check['proposal']['actions']) if skill else None)
    else:
        receipt['now'] = int(not learning)
    stage = append(api,episode,scope,api.memory.get(episode),kind+'_receipt',receipt,p)
    if stage!='saved':
        return hold(stage,episode=episode,spent=effort)
    return hold('saved',episode=episode,spent=effort,receipt=receipt)


def receipt(api,episode):
    item = api.memory.get(episode)
    if not item or not item.active('inner_future_receipt'):
        return hold('no_investment')
    receipt = item.active('inner_future_receipt')[0]
    info = receipt.data
    source = api.memory.get(info['origin'])
    intent = source.active('inner_future_intent')[0].data
    p = intent['proposal']
    with api.memory.transaction() as db:
        index = Index(api.memory,db)
        if (p['version']!=VERSION or digest(p)!=receipt.term or not available(index,p)
                or not index.basis(episode) or not index.basis(info['origin'])
                or (info['skill'] and not index.available(info['skill']))):
            return hold('basis_changed')
    return hold(info['outcome'],episode=episode,proposal=p,reference=intent['reference'],
                receipt=receipt.number,skill=info['skill'],spent=info['spent'],now=info['now'],
                observed=True,utility=None,localised=False)


def result(api,episode,scope):
    if type(scope) is not Scope:
        return hold('changed')
    row,_,_ = api._load(episode,scope,current=True)
    exam = row.get('future_review')
    if row['status']!='model':
        return hold(row['status'],episode=episode,spent=row.get('spent',0))
    if not exam:
        return receipt(api,episode)
    prior = receipt(api,exam['proposal']['episode'])
    if 'proposal' not in prior:
        return prior
    return hold('assessed',episode=episode,investment=prior,review=exam,
                utility=exam['score'],spent=row['spent'],localised=False)


def exam_plan(api,episode,scope,entry):
    """До чтения фиксируем обе программы для первых задач после принятого решения."""
    p = entry['proposal']
    item = api.memory.get(episode)
    late = [r for r in item.active('inner_request') if r.number>entry['receipt']
            and list(stream_of(r))==p['stream']][:p['slots']]
    if any(state(item,r)!='recorded' for r in late):
        return hold('invalid_followup')
    if len(late)<p['slots']:
        return hold('waiting',received=len(late),needed=p['slots'])
    earlier = api.recall(p['episode'],scope)
    later = api.recall(episode,scope)
    if earlier['status']!='model' or later['status']!='model' or digest(earlier['model'])!=p['model']:
        return hold('basis_changed')
    checks = []
    cost = 0
    for row in late:
        goal = row.data['goal']
        before,after = (path_to(m['model'],goal,p['limit']) for m in (earlier,later))
        # У разных запросов разные испытания. Совпадающее решение двух версий
        # внутри одного запроса оценивается по одному и тому же наблюдению.
        cost += sum(verify_cost(word) for word in {before,after} if word is not None)
        checks.append(dict(request=row.term,goal=goal,before=before,after=after))
    skill = api.skill(entry['skill'])['skill'] if entry['skill'] else None
    return dict(status='planned',episode=episode,checks=checks,cost=cost,reference=entry['reference'],
                before=p['model'],after=digest(later['model']),now=entry['now'],
                skill=entry['skill'],ticks=skill['ticks'] if skill else None,
                foregone=int(p['choice']=='learn' and p['familiar'] is not None))


class Followup(Examination):
    slot = 'future_review'

    def inspect(self,study):
        plan = self.report['proposal']
        study.record('inner_intention',plan)
        rows = []
        for example in plan['checks']:
            outcomes = {None:False}
            for word in (example['before'],example['after']):
                if word in outcomes:
                    continue
                actual = study.collect(word,'future_review',None)
                study.trials += 1
                study.pending = study.reason = None
                if encode(actual)!=encode(self.external(study,word)):
                    raise Pause('reference_conflict')
                # Ответ экзамена не попадает в обучающую таблицу.
                for n,y in enumerate(actual):
                    if word[:n] in study.samples and encode(study.samples[word[:n]])!=encode(y):
                        # Отзыв относится лишь к проверенному навыку, чей собственный
                        # префикс противоречит обеим свежим записям и внешней сверке.
                        groups = study.setup.get('groups',{})
                        ticks = [groups.get(a,a) for a in word[:n]]
                        self.report.update(conflict=dict(request=example['request'],step=n,ticks=ticks))
                        if plan['skill'] and ticks==plan['ticks'][:n]:
                            self.report['refuted_skill'] = plan['skill']
                        raise Pause('inconsistent')
                outcomes[word] = matches(example['goal'],actual[-1])
            rows.append(dict(request=example['request'],old=outcomes[example['before']],
                             new=outcomes[example['after']]))
        score = grade(rows)
        score.update(delta=score['after']-score['before'],now=plan['now'],
                     net_if_familiar_succeeds=score['after']-score['before']-plan['foregone'])
        self.report.update(observed=True,rows=rows,score=score)


def assess(api,episode,scope,read,reference,budget):
    if type(budget) is not int or not 0<=budget<=8192 or not callable(read):
        raise ValueError('invalid review')
    previous = result(api,episode,scope)
    if 'proposal' not in previous:
        return dict(previous,spent=0)
    if waiting(api,episode)[0]:
        return hold('task_pending',spent=0)
    roots = tuple(api.memory.get(episode).active('inner_start')[0].data['roots'])
    if binding(reference,read,roots)!='pending' or reference.root!=previous['reference']:
        return hold('reference_unverified',spent=0)
    exam = exam_plan(api,episode,scope,previous)
    if exam['status']!='planned':
        return dict(exam,spent=0)
    if exam['cost']>budget:
        return hold('budget',needed=exam['cost'],spent=0)
    row = run_copy(api,episode,scope,read,budget,Followup(exam,reference))
    contradicted = row.get('future_review',{}).get('refuted_skill')
    if contradicted:
        api.withdraw_skill(contradicted,'Подтверждённое расхождение при проверке будущей задачи')
    report = result(api,row['episode'],scope)
    report['spent'] = row.get('spent',0)
    return report
