# SPDX-License-Identifier: AGPL-3.0-only
"""Поручение и занятие. Сравнение очередей на копиях таблицы без новых измерений."""
from inner_inquiry import question
from inner_memory import add, hold
from inner_model import learn, mismatch, Pause, simulate
from inner_practice import price
from inner_return import waiting
from inner_route import route
from inner_skills import library
from inner_study import candidates, decide
from semantic_memory import encode


def project(row,setup,samples,spec,lessons,controls,hypothesis,probe,lesson,
            study_first,reference,budget):
    """Фиксируем до ответов не более двух вопросов, затем отдельно проверяем путь."""
    table = dict(samples)
    model = row['model']
    costs = dict(study=0,question=0,revision=0,verification=0)
    steps = []

    def pay(role,amount):
        if sum(costs.values())+amount>8192:
            raise Pause('projection_limit')
        costs[role] += amount

    def observe(word,role):
        pay(role,price(word))
        add(table,word,[y for _,y in simulate(hypothesis,word)])

    def rebuild():
        return learn(tuple(model['actions']),table,lambda w,_:observe(w,'revision'),
                     lambda _:None,setup['depth'])['model']

    def ask(word,role):
        nonlocal model
        steps.append(dict(role=role,word=list(word)))
        observe(word,role)
        if mismatch(model,table) is not None:
            model = rebuild()

    def plan():
        return route(model,row.get('groups',{}),table,spec,lessons,setup['scope'],
                     episode=row.get('episode'))

    def finish(status):
        total = sum(costs.values()) if status=='projected' else None
        return dict(status=status,total=total,fits=None if total is None else total<=budget,
                    costs=costs,steps=steps,study_included=lesson in table if lesson else None)

    try:
        if study_first:
            ask(lesson,'study')
        # Если занятие открыло готовый путь, вопрос больше не требуется.
        if probe and probe not in table and (not study_first or plan()['status']=='no_plan'):
            ask(probe,'question')
        trial = plan()
        if trial['status']!='plan':
            return finish('unresolved')
        path = tuple(spec['after']+trial['actions'])
        if any(path[:i] in controls and encode(step['frame'])!=encode(controls[path[:i]])
               for i,step in enumerate(trial['steps'])):
            return finish('control_conflict')
        steps.append(dict(role='verification',word=list(path)))
        observe(path,'verification')
        if mismatch(model,table) is not None:
            return finish('refuted')
        if reference is not None:
            pay('verification',len(path)+1)
        model = rebuild()
        updated = plan()
        if updated['status']!='plan' or updated['actions']!=trial['actions']:
            return finish('route_changed')
        return finish('projected')
    except Pause as exc:
        return finish(str(exc))


def explain(api,episode,scope,*,required=None,budget=512,wait_cost=0,
            horizon=3,examples=None,reference=None):
    """Штатный выбор поручения имеет приоритет при любой цене ожидания."""
    if (type(wait_cost) is not int or not 0<=wait_cost<=10**6 or
            type(horizon) is not int or not 2<=horizon<=4):
        raise ValueError('invalid waiting price or study horizon')
    args = dict(required=required,budget=budget,examples=examples,reference=reference)
    decision = question(api,episode,scope,**args)
    if decision['status'] not in ('planned','ready'):
        return dict(decision,spent=0)
    if decision['status']=='planned':
        token = decision['reason']['request']
        probe = tuple(decision['selected'][0])
        first = dict(role='question',word=list(probe),cost=decision['cost'])
    else:
        ready = decision['selected']
        token = ready['request']
        probe = None
        plan = ready['proposal']
        first = dict(role='verification',word=plan['task']['after']+plan['actions'],cost=ready['cost'])
    row,setup,samples = api._load(episode,scope,current=True)
    if row['status']!='model':
        return hold(row['status'],spent=0)
    queue,controls = waiting(api,episode)
    if token not in queue:
        return hold('changed',spent=0)
    spec = queue[token]['task']
    lessons = library(api,spec.get('skills'))
    if lessons is None:
        return hold('skill_unavailable',spent=0)
    versions = candidates(api,episode,row,samples,examples)
    if versions is None:
        return hold('example_unavailable',spent=0)
    study = decide(versions,samples,horizon,budget)
    lesson = tuple(study['selected'][0]) if study['status']=='planned' else None
    if lesson is None:
        relation = 'no_study'
    elif list(lesson)==first['word']:
        relation = 'same'
    elif list(lesson)==first['word'][:len(lesson)]:
        relation = 'prefix'
    else:
        relation = 'separate'
    cases = []
    for source,hypothesis in versions:
        def forecast(study_first):
            return project(row,setup,samples,spec,lessons,controls,hypothesis,probe,lesson,
                           study_first,reference,budget)
        direct = forecast(False)
        other = forecast(True) if lesson else None
        delta = penalty = None
        if other and direct['total'] is not None and other['total'] is not None:
            delta = other['total']-direct['total']
            penalty = max(delta,0)*wait_cost
        cases.append(dict(source=source,task_first=direct,study_first=other,
                          extra_frames=delta,delay_charge=penalty))
    return hold('priority',episode=episode,scope=setup['scope'],request=token,
                goal=spec['goal'],first=first,relation=relation,study_status=study['status'],
                study=list(lesson) if lesson else None,budget=budget,wait_cost=wait_cost,
                reference=reference.root if reference is not None else None,cases=cases,
                conditional=True,observed=False,spent=0,localised=False)
