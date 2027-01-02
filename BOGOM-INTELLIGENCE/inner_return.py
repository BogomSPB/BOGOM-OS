# SPDX-License-Identifier: AGPL-3.0-only
"""Отложенные задачи одной копии. Возврат только при доступной проверке пути."""
from dataclasses import asdict

from information_memory import Scope
from information_search import label
from inner_goals import binding
from inner_memory import hold, term
from inner_practice import prepare
from inner_skills import Index
from semantic_memory import digest, encode

VERSION = 'world-deferred/1'


def waiting(api,episode):
    """События в исходном порядке. Проверка завершает только собственное поручение."""
    chain = []
    while episode:
        item = api.memory.get(episode)
        chain.append(item)
        episode = item.active('inner_start')[0].data['previous']
    queue,controls = {},{}
    for item in reversed(chain):
        for row in item.active('inner_deferred'):
            queue[row.term] = row.data
        for row in item.active('inner_returned'):
            queue.pop(row.term,None)
        progress = item.active('inner_result')[0].data.get('progress')
        if progress and progress['observed']:
            for example in progress['rows']:
                controls[tuple(example['actions'])] = example['outcome']
    return queue,controls


def defer(api,episode,scope,goal,reference_root=None,**options):
    if reference_root is not None and not label(reference_root):
        raise ValueError('invalid reference')
    if type(scope) is not Scope:
        return hold('changed')
    plan = api.plan_task(episode,scope,goal,**options)
    if plan['status']!='no_plan':
        return hold('ready_now' if plan['status']=='plan' else plan['status'])
    queue,_ = waiting(api,episode)
    token = digest([VERSION,episode,plan['task'],reference_root])
    for key,prior in queue.items():
        if encode(prior['task'])==encode(plan['task']) and prior['reference']==reference_root:
            return hold('already_deferred',request=key)
    if len(queue)>=16:
        return hold('queue_limit')
    data = dict(version=VERSION,source=episode,task=plan['task'],reason=plan['reason'],
                reference=reference_root,scope=asdict(scope))
    with api.memory.transaction(True) as db:
        item,head = api.memory._read(db,episode)
        newest = db.execute('SELECT episode FROM meanings WHERE kind=? AND term=? ORDER BY id DESC LIMIT 1',
                            ('inner_start',term(item.origin['title']))).fetchone()
        if newest!=(episode,) or not Index(api.memory,db).basis(episode):
            return hold('changed')
        if any(r.term==token for r in item.active('inner_deferred')):
            return hold('already_deferred',request=token)
        from inner_history import remember
        data['model'] = digest(item.active('inner_result')[0].data['model'])
        api.memory._append(db,episode,head,'inner_deferred',token,data)
        remember(api,db,token)
    return hold('deferred',request=token,episode=episode,reason=plan['reason'])


def choose(api,episode,scope,*,budget=128,required=None,reference=None):
    if required is not None and not label(required):
        raise ValueError('invalid request')
    guard = prepare(api,episode,scope,programs=[],budget=budget)
    if guard['status']!='covered':
        return guard
    pending,controls = waiting(api,episode)
    if required is not None and required not in pending:
        return hold('unknown_request')
    roots = api.memory.get(episode).active('inner_start')[0].data['roots']
    access = binding(reference,None,roots)
    if access not in ('not_requested','pending'):
        return hold('reference_unverified',external=access)
    chosen = None
    reasons = []
    for token,row in pending.items():
        task = dict(row['task'])
        goal = task.pop('goal')
        current = api.plan_task(episode,scope,goal,**task)
        info = dict(request=token,goal=goal,source=row['source'],status=current['status'])
        reasons.append(info)
        if current['status']!='plan':
            continue
        if row['reference'] is not None and (reference is None or row['reference']!=reference.root):
            info['status'] = 'missing_reference'
            continue
        branch = tuple(task['after']+current['actions'])
        # Контрольная таблица может опровергнуть путь, но не способна подтвердить его
        # без новой проверки. Её значения в модель не подставляются.
        if any(branch[:i] in controls and encode(step['frame'])!=encode(controls[branch[:i]])
               for i,step in enumerate(current['steps'])):
            info['status'] = 'control_conflict'
            continue
        cost = (len(branch)+1)*(3 if reference else 2)
        info.update(cost=cost,status='ready' if cost<=budget else 'budget')
        if cost>budget or (required is not None and required!=token):
            continue
        if chosen is None or cost<chosen['cost']:
            chosen = dict(request=token,source=row['source'],proposal=current,cost=cost)
    status = ('ready' if chosen else 'required_pending' if required else
              'waiting' if pending else 'empty')
    return hold(status,episode=episode,selected=chosen,requests=reasons,required=required,
                localised=False,spent=0)


def run(api,episode,scope,read,*,budget=128,required=None,reference=None):
    from inner_task import solve
    decision = choose(api,episode,scope,budget=budget,required=required,reference=reference)
    if decision['status']!='ready':
        return dict(decision,spent=0)
    selected = decision['selected']
    task = dict(selected['proposal']['task'])
    goal = task.pop('goal')
    result = solve(api,episode,scope,goal,read,reference,budget,1,task,returning=selected)
    return dict(result,decision=decision)
