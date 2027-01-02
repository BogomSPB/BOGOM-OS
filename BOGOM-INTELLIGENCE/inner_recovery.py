# SPDX-License-Identifier: AGPL-3.0-only
"""Цель переживает отказ способа. Каждая проба только на сбрасываемой копии."""
from dataclasses import asdict, replace

from information_memory import Scope
from inner_composition import matches
from inner_detour import VERSION, assess, checkpoint, intermediate, menu
from inner_future import verify_cost
from inner_goals import binding
from inner_memory import add, hold, term
from inner_model import Pause, forecast
from inner_progress import Examination
from inner_return import waiting
from inner_route import VERSION as TASK, task
from inner_skills import Index, retain
from inner_experience import remembered, same_record
from inner_task import Check
from semantic_memory import digest, encode


def pending(api):
    if not api.memory.path.is_file():
        return ()
    with api.memory.transaction() as db:
        rows = db.execute("SELECT p.episode FROM meanings p JOIN meanings s ON p.episode=s.episode "
                          "WHERE p.kind='inner_detour_pending' AND s.kind='inner_start' "
                          "AND NOT EXISTS (SELECT 1 FROM meanings x WHERE x.kind=s.kind "
                          "AND x.term=s.term AND x.id>s.id) ORDER BY p.id")
        index = Index(api.memory,db)
        return tuple(i for i, in rows if index.basis(i))


def lesson(api,episode,row,setup):
    """Только законченная неудачная попытка. Отменённую или закрытую идею не продлеваем."""
    trial = row.get('difficulty_trial')
    if not trial or trial.get('hit') is not False or trial['external']!='matched':
        return None
    item = api.memory.get(episode)
    receipts = item.active('inner_difficulty_receipt')
    if len(receipts)!=1 or receipts[0].data['outcome']!='not_acquired':
        return None
    p = trial['proposal']
    if digest(p)!=receipts[0].term or p['episode']!=receipts[0].data['origin']:
        return None
    spec = task(row['model'],setup.get('groups',{}),p['goal'],limit=p['limit'])
    spec['skills'] = []
    # Оплаченные отрицательные сведения ускоряют поиск. Даже при совпадении
    # нынешнего ответа внешний результат проверяем заново.
    skipped = []
    if p.get('decision'):
        from inner_projects import predecessor
        from inner_outlook import history
        with api.memory.transaction() as db:
            index = Index(api.memory,db)
            source = predecessor(index,index.get(p['episode']))
            attempts = source.active('inner_project_attempt') if source else []
            if not attempts or attempts[0].term!=digest(p):
                return None
            for step in history(source,attempts[0].data['project']):
                plan,response = step['plan'],step['result']
                if (plan['episode']==p['episode'] and response and response['status']=='matched'
                        and plan['reference']==trial['reference'] and assess(spec,response['frames'])[0]=='miss'):
                    skipped.append(plan['decision']['word'])
    return dict(kind='lesson',source=episode,task=spec,actions=p['word'],expected=[],
                reference=trial['reference'],evidence=p,skipped=skipped)


def refuted(record):
    if (record and record.get('kind')=='verification' and record.get('refuted')
            and record.get('reference') and not record.get('returned') and not record.get('contrast')):
        p = record['proposal']
        if p['actions'] and p['task'].get('skills') is None:
            return dict(kind='prediction',source=p['episode'],task=p['task'],actions=p['actions'],
                        expected=[x['frame'] for x in p['steps'][len(p['task']['after']):]],
                        reference=record['reference'])


def supported(index,seed):
    if seed['kind']=='skill':
        return (index.available(seed['source']) and ('experience' not in seed or
                same_record(index,seed['source'],seed['experience'])))
    if seed['kind']=='lesson':
        from inner_investment import available
        return index.basis(seed['source']) and available(index,seed['evidence'])
    return index.basis(seed['source'])


def checked(seed,frames,actions,kind):
    outcome,_ = assess(seed['task'],frames)
    return dict(kind=kind,actions=list(actions),frames=frames,outcome=outcome)


class Search(Examination):
    slot = 'detour'

    def __init__(self,state,reference):
        self.report,self.reference = state,reference

    def inspect(self,study):
        d = self.report
        seed = d['seed']
        spec = seed['task']
        start = tuple(spec['after'])
        groups = study.setup.get('groups',{})
        trials = d['trials']
        samples = dict(study.samples)
        study.record('inner_detour_intent',dict(seed=seed,version=VERSION,previous=len(trials)))
        if d['phase']=='found':
            return  # Достроить модель после перерыва, не покупать поиск заново.
        for row in trials:
            add(samples,start+tuple(row['actions']),row['frames'])

        def buy(kind,word):
            whole = start+word
            cost = verify_cost(whole)
            # Сохраняем вопрос до чтения. Пропущенный или оборванный опыт
            # не входит в trials и не опровергает ни один вариант.
            d['unanswered'] = dict(kind=kind,word=list(whole),price=cost)
            if study.spent+cost>study.setup['budget']:
                d.update(phase='paused',needed=cost)
                return False
            predicted = forecast(study.current,whole,study.samples)
            if spec['preserve'] and any(not matches(spec['preserve'],step['frame'])
                                        for step in predicted):
                raise Pause('constraint_unmet')
            idea = intermediate(trials,list(word))
            study.record('inner_detour_plan',dict(kind=kind,word=whole,price=cost,intermediate=idea,
                         finish=spec['goal'],preserve=spec['preserve'],via=spec['via']))
            frames = study.collect(whole,'detour',predicted)
            if encode(frames)!=encode(self.external(study,whole)):
                raise Pause('reference_conflict')
            add(samples,whole,frames)
            row = checked(seed,frames,word,kind)
            row['intermediate'] = idea
            study.record('inner_detour_observation',row)
            trials.append(row)
            d.pop('unanswered')
            study.trials += 1
            study.pending = study.reason = None
            if row['outcome']=='constraint_unmet':
                raise Pause('constraint_unmet')
            # Весь купленный ряд остаётся в журнале. Повторяем только
            # необходимый префикс, если в нём уже выполнены и цель, и этапы.
            count = next((n for n in range(1,len(word)+1)
                          if assess(spec,frames[:len(start)+n+1])[0]=='hit'),None)
            if count is None:
                return True
            choice = row
            if count<len(word):
                choice = checked(seed,frames[:len(start)+count+1],word[:count],kind)
                choice['intermediate'] = intermediate(trials[:-1],choice['actions'])
            d.update(phase='found',changed=choice['actions']!=seed['actions'],chosen=choice,
                     checkpoint=checkpoint(seed,trials[:-1],choice))
            # Сверяем с моделью также неудачные попытки. Нельзя сохранить
            # найденный путь ценой забытого контрпримера.
            for trial in trials:
                w = start+tuple(trial['actions'])
                actual = trial['frames']
                add(study.samples,w,actual)
                expected = forecast(study.current,w,study.samples)
                errors = [i for i,v in enumerate(expected) if encode(v['frame'])!=encode(actual[i])]
                study.record('inner_sample',dict(word=w,frames=actual,differences=errors))
            return False

        d.pop('needed',None)
        if not trials and not buy('original',tuple(seed['actions'])):
            return
        seen = {tuple(t['actions']) for t in trials}
        seen.update(tuple(w) for w in seed.get('skipped',[]))
        for kind,word in menu(study.current,groups,study.samples,seed,trials[0]['frames']):
            if word in seen:
                continue
            if len(trials)-1>=spec['checks']:
                d.update(phase='check_limit',unanswered=dict(kind=kind,word=list(start+word),
                                                             price=verify_cost(start+word)))
                return
            if not buy(kind,word):
                return
            seen.add(word)
        d.update(phase='no_alternative')


def proposal(row,setup,samples,d):
    seed = d['seed']
    spec = seed['task']
    chosen = d['chosen']
    actions = chosen['actions']
    frames = chosen['frames']
    outcome,visits = assess(spec,frames)
    steps = forecast(row['model'],spec['after']+actions,samples)
    if (outcome!='hit' or not 1<=len(actions)<=spec['limit']
            or encode(frames)!=encode([s['frame'] for s in steps])):
        raise Pause('basis_changed')
    groups = setup.get('groups',{})
    evidence = {}
    if 'experience' in seed:
        evidence['experience'] = dict(seed['experience'],outcome=d['trials'][0]['outcome'])
    return hold('plan',version=TASK,episode=row['episode'],task=spec,actions=actions,steps=steps,
                ticks=[groups.get(a,a) for a in actions],milestones=visits,necessary=[],
                observed=False,external='not_requested',localised=False,
                detour=dict(version=VERSION,episode=row['episode'],source=seed['source'],
                            kind=seed['kind'],previous=seed['actions'],changed=d['changed'],
                            checkpoint=d['checkpoint'],method=chosen['kind'],**evidence))


def recover(api,episode,scope,read,reference,budget,seed=None):
    """Возвращаться можно только к последней версии с теми же основаниями."""
    if type(budget) is not int or not 0<=budget<=8192 or not callable(read):
        raise ValueError('invalid recovery slot')
    spent = 0

    def stop(status,**details):
        return hold(status,episode=episode,spent=spent,localised=False,**details)

    if type(scope) is not Scope:
        return stop('changed')
    if episode is None:
        choices = [e for e in pending(api)
                   if api.memory.get(e).active('inner_start')[0].data['scope']==asdict(scope)]
        if len(choices)!=1:
            return stop('ambiguous' if choices else 'empty')
        episode = choices[0]
    row,setup,samples = api._load(episode,scope,current=True)
    state = row.get('detour')
    if row['status']!='model' and not (state and row['status']=='budget'):
        return stop(row['status'])
    if state:
        if state['version']!=VERSION or state['scope']!=asdict(scope):
            return stop('changed')
        if state['phase'] not in ('paused','found'):
            return stop(state['phase'])
        seed = state['seed']
        if state['phase']!='found' or row['status']=='budget':
            state['prior'] += row['spent']
    else:
        if row.get('mission',{}).get('proposal',{}).get('detour'):
            return stop('already_checked')
        seed = seed or lesson(api,episode,row,setup) or refuted(row.get('mission'))
        if seed is None and not setup['previous']:
            seed = remembered(api,episode,setup,samples)
        if not seed:
            return stop('no_failed_method')
        state = dict(version=VERSION,scope=asdict(scope),seed=seed,prior=0,trials=[],phase='start')
    if (binding(reference,read,tuple(setup['roots']))!='pending' or reference.root!=seed['reference']):
        return stop('reference_unverified')
    if waiting(api,episode)[0]:
        return stop('task_pending')
    with api.memory.transaction() as db:
        if not supported(Index(api.memory,db),seed):
            return stop('basis_changed')
    name = api.memory.get(episode).origin['title']

    def run(audit):
        nonlocal row,episode,spent,setup,samples
        audit.recovery_seed = seed
        # Отзыв во время вызова наблюдателя должен остановить и последующие
        # оплачиваемые запросы. Начатый эпизод ещё не имеет итоговой записи.
        def guarded(observe):
            def bound(q):
                with api.memory.transaction() as db:
                    last = db.execute("SELECT episode FROM meanings WHERE kind='inner_start' "
                                      "AND term=? ORDER BY id DESC LIMIT 1",(term(name),)).fetchone()
                    index = Index(api.memory,db)
                    if last!=(q.episode,) or not index.basis(episode) or not supported(index,seed):
                        raise Pause('basis_changed')
                return observe(q)
            return bound
        audit.reference = replace(reference,read=guarded(reference.read))
        row = api._run(name,scope,setup['actions'],guarded(read),tuple(setup['roots']),budget-spent,
                       setup['depth'],prior=(episode,row.get('model'),samples),audit=audit)
        episode = row['episode']
        spent += row.get('spent',0)
        if row['status']!='model':
            return False
        row,setup,samples = api._load(episode,scope,current=True)
        return row['status']=='model'

    if state['phase']!='found' or row['status']=='budget':
        needed = state.get('needed',verify_cost(seed['task']['after']+seed['actions']))
        if state['phase']!='found' and budget<needed:
            return stop('budget',needed=needed)
        if not run(Search(state,reference)):
            return stop(row['status'])
        state = row['detour']
        if state['phase']!='found':
            return stop('budget' if state['phase']=='paused' else state['phase'],
                        needed=state.get('needed'),detour=state)
    try:
        p = proposal(row,setup,samples,state)
    except Pause as exc:
        return stop(str(exc))
    whole = tuple(p['task']['after']+p['actions'])
    if verify_cost(whole)>budget-spent:
        return stop('budget',needed=verify_cost(whole),detour=state)
    audit = Check(p,whole,reference,'verification')
    audit.report['reference'] = reference.root
    audit.report['detour_spent'] = state['prior']+row['spent']
    if not run(audit):
        return stop(row['status'])
    if audit.report['external']!='matched' or audit.report['refuted']:
        return stop('reference_conflict' if audit.report['external']=='conflict' else 'reference_unverified')
    if not retain(api,episode,scope,p):
        return stop('basis_changed')
    return stop('verified_on_copy',proposal=p,skill=episode,observed=True,external='matched',
                detour=p['detour'],total=audit.report['detour_spent']+row['spent'])


def result(api,episode,scope):
    if type(scope) is not Scope:
        return hold('changed')
    row,_,_ = api._load(episode,scope,current=True)
    if 'detour' in row:
        state = row['detour']
        with api.memory.transaction() as db:
            if not supported(Index(api.memory,db),state['seed']):
                return hold('basis_changed')
        return hold(state['phase'] if row['status']=='model' else row['status'],
                    detour=state,total=state['prior']+row['spent'])
    check = row.get('mission',{})
    d = check.get('proposal',{}).get('detour')
    if not d:
        return hold(row['status'] if row['status']!='model' else 'no_recovery')
    skill = api.skill(episode)
    if skill['status']!='available':
        return hold(row['status'] if row['status']!='model' else
                    'reference_conflict' if check.get('external')=='conflict' else 'unconfirmed')
    return hold('verified_on_copy',detour=d,goal=skill['skill']['task']['goal'],
                actions=check['proposal']['actions'],total=check['detour_spent']+row['spent'])
