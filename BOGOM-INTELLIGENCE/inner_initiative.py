# SPDX-License-Identifier: AGPL-3.0-only
"""Свободное окно и поступившая позже просьба в журнале одной виртуальной модели."""
from information_memory import Scope
from inner_composition import matches
from inner_foresight import evaluate, reorder, routes, select
from inner_future import demand, scenarios, stream_of
from inner_goals import binding
from inner_memory import hold
from inner_model import path
from inner_practice import prepare
from inner_request import check, state, valid
from inner_return import waiting
from semantic_memory import digest, encode, key

VERSION = 'world-initiative/1'
START = 'inner_initiative_start'
END = 'inner_initiative_end'


def bounded(value,low,high):
    if type(value) is not int or not low<=value<=high:
        raise ValueError('invalid initiative limit')


def last(item,phase=None):
    for entry in reversed(item.active(END)):
        if phase is None or entry.data['phase']==phase:
            return entry


def pending(item):
    starts = item.active(START)
    end = last(item)
    return starts[-1] if starts and (not end or starts[-1].number>end.number) else None


def boundary(api,episode,scope,item,now,limit,phase):
    bounded(now,0,10**12)
    bounded(limit,1,4)
    if type(scope) is not Scope:
        return 'changed'
    if not item or not item.active('inner_start'):
        return 'unknown'
    if pending(item):
        return 'busy'
    end = last(item)
    if end and (now<end.data['finished'] or
                (phase=='free' and now<=end.data['now'])):
        return 'clock'
    guard = prepare(api,episode,scope,programs=[],budget=0)
    if guard['status']!='covered':
        return guard['status']
    if waiting(api,episode)[0] or item.active('inner_detour_pending'):
        return 'task_pending'
    if phase=='free':
        if end and end.data['status']=='prepared' and now<=end.data['expires']:
            return 'window_taken'
        # Не принимать запись истории за поручение. Любая новая адресованная
        # просьба после начала свободных окон останавливает свободный выбор.
        starts = item.active(START)
        if starts:
            done = {r.data.get('request') for r in item.active(END) if r.data['phase']=='service'}
            if any(e.number>starts[0].number and state(item,e)=='recorded' and e.term not in done
                   for e in item.active('inner_request')):
                return 'task_pending'


def load(api,episode,scope,examples):
    row,setup,samples = api._load(episode,scope,current=True)
    if row['status']!='model':
        return row['status'],None
    if setup.get('groups'):
        return 'unsupported_actions',None
    bank = scenarios(api,episode,setup,samples,row['model'],examples)
    if bank is None:
        return 'example_unavailable',None
    sources,alternatives = bank
    return None,(row['model'],setup,samples,sources,alternatives)


def previous(item,goal,stream,context):
    """Ранее сработавший маршрут доступен и без свободной подготовки."""
    recorded = {e.term for e in item.active('inner_request') if state(item,e)=='recorded'}
    for end in reversed(item.active(END)):
        d = end.data
        if d['phase']!='service' or d.get('stream')!=stream:
            continue
        if (not d.get('verified') or d['request'] not in recorded or
                any(d.get(k)!=value for k,value in context.items())):
            return None
        if encode(d['goal'])==encode(goal):
            return tuple(d['word'])


def incidental(item,entry,p,words):
    """Побочный результат последней просьбы меняет только порядок уже доступных путей."""
    end = last(item,'service')
    if not end or not p['recall_ticks'] or end.number>=entry.number:
        return None
    old = end.data
    if (not old.get('verified') or old.get('recheck')=='different'
            or encode(old['goal'])==encode(p['goal'])
            or any(old[k]!=p[k] for k in ('model','version','sources','reference','limit','stream'))):
        return None
    start = next(e for e in item.active(START) if e.term==end.term)
    if any(start.data[k]!=p[k] for k in ('scope','actor','witness')):
        return None
    origin = next((e for e in item.active('inner_request') if e.term==old['request']),None)
    if not origin or state(item,origin)!='recorded':
        return None
    if any(e.number>end.number and (e.kind in ('inner_cancel_request','inner_departure','inner_deferred')
           or (e.kind=='inner_request' and e!=entry)
           or (e.kind==END and e.data['status']!='wait')) for e in item.events):
        return None
    priority = {}
    evidence = []
    for row in old.get('observations',()):
        w = tuple(row['word'])
        age = p['now']-row['at']
        if 0<=age<=p['recall_ticks'] and w in words:
            hit = matches(p['goal'],row['frame'])
            priority[w] = -1 if hit else 1
            evidence.append(dict(word=list(w),at=row['at'],age=age,match=hit))
    order = sorted(words,key=lambda w:priority.get(w,0))
    if order!=words:
        return dict(operation=end.term,evidence=evidence,order=[list(w) for w in order])


def conflict(api,item):
    """Переход к очередной версии той же модели не восстанавливает стабильность."""
    while item:
        for event in reversed(item.active(END)):
            r = event.data
            if r.get('verified') and r.get('recheck')=='different':
                return event.term
        parent = item.active('inner_start')[0].data['previous']
        item = api.memory.get(parent) if parent else None


def plan(api,episode,scope,*,now,free,deadline,penalty=0,reserve=0,window=8,
         limit=3,stream=None,examples=None,scheduled=None):
    """До чтений. Все цены, остаток времени и срок задаёт организатор копии."""
    for x,lo,hi in ((free,0,8192),(reserve,0,8192),(deadline,0,8192),(penalty,0,10**6),(window,1,16)):
        bounded(x,lo,hi)
    item = api.memory.get(episode)
    status = boundary(api,episode,scope,item,now,limit,'free')
    if status:
        return hold(status,spent=0)
    history = demand(api,episode,stream,window)
    if history['status'] not in ('history','no_history'):
        return hold(history['status'],spent=0)
    status,context = load(api,episode,scope,examples)
    if status:
        return hold(status,spent=0)
    model,setup,samples,sources,alternatives = context
    if scheduled is not None:
        scheduled = path(model['actions'],scheduled)
    history_rows = history.get('requests',[])
    who = history.get('stream')
    context = dict(version=VERSION,model=digest(model),sources=sources,limit=limit)
    menus = {}
    for entry in history_rows:
        goal = entry['goal']
        k = encode(goal)
        prior = previous(item,goal,who,context)
        if k not in menus and not (prior and len(prior)<=limit):
            menus[k] = routes(model,samples,alternatives,goal,limit)
    offers = evaluate(history_rows,menus,alternatives,deadline,penalty)
    choice,reason = select(offers,history_rows,free,reserve,scheduled,alternatives,limit)
    warning = conflict(api,item)
    if warning:
        choice,reason = None,'unstable'
    return hold('planned',phase='free',episode=episode,version=VERSION,model=digest(model),
                scope=setup['scope'],sources=sources,stream=who,history=history_rows,
                now=now,free=free,reserve=reserve,expires=now+free,deadline=deadline,
                penalty=penalty,window=window,limit=limit,offers=offers,conflict=warning,
                reason=reason if who or warning else 'no_history',
                choice='prepare' if choice else 'wait',word=choice['word'] if choice else [],
                cost=choice['cost'] if choice else 0,scheduled=scheduled is not None,
                localised=False,adopted=False,spent=0)


def take(api,episode,scope,read,reference,**options):
    from inner_delivery import run
    item = api.memory.get(episode)
    p = plan(api,episode,scope,**options)
    if p['status']!='planned':
        return p
    if p['word']:
        roots = tuple(item.active('inner_start')[0].data['roots'])
        if (not callable(read) or binding(reference,read,roots)!='pending'
                or key(reference.root)==key(p['stream'][0])):
            return hold('reference_unverified',spent=0)
    return run(api,item,scope,p,read,reference)


def hint(item,request,who,p):
    end = last(item)
    if not end or end.data['phase']!='free':
        return None,'not_prepared'
    report = end.data
    if report['status']!='prepared':
        return None,report['status']
    if end.number>=request.number or report['stream']!=who:
        return None,'wrong_request'
    first = next((e for e in item.active('inner_request') if e.number>end.number),None)
    if first!=request:
        return None,'intervening_request'
    if p['now']>report['expires']:
        return None,'expired'
    if any((report[k]!=p[k]) for k in ('reference','model','version','limit','sources')):
        return None,'basis_changed'
    start = next(e for e in item.active(START) if e.term==end.term)
    if any(e.number>start.number and e.kind in ('inner_cancel_request','inner_departure','inner_deferred')
           for e in item.events):
        return None,'basis_changed'
    return end,'available'


def serve(api,episode,scope,request,read,*,actor,witness,reference,now,deadline,
          budget=512,limit=3,examples=None,recall_ticks=0):
    """Только явный вызов для подтверждённого адресата. Итог требует свежей проверки."""
    from inner_delivery import run
    bounded(deadline,0,8192)
    bounded(budget,0,8192)
    bounded(recall_ticks,0,8192)
    item = api.memory.get(episode)
    status = boundary(api,episode,scope,item,now,limit,'service')
    if status:
        return hold(status,spent=0)
    if not valid(request):
        return hold('unknown_request',spent=0)
    entry = next((e for e in item.active('inner_request') if e.term==request),None)
    if not entry:
        return hold('unknown_request',spent=0)
    verdict = check(item,entry,actor,witness)
    if verdict!='addressed':
        return hold(verdict,spent=0)
    if any(e.data.get('request')==request for e in item.active(END)):
        return hold('already_attempted',spent=0)
    roots = tuple(item.active('inner_start')[0].data['roots'])
    who = list(stream_of(entry))
    if (not callable(read) or binding(reference,read,roots)!='pending'
            or key(reference.root) in (key(who[0]),key(witness.root))):
        return hold('reference_unverified',spent=0)
    status,context = load(api,episode,scope,examples)
    if status:
        return hold(status,spent=0)
    model,setup,samples,sources,alternatives = context
    if entry.data['model']!=digest(model):
        return hold('basis_changed',spent=0)
    goal = entry.data['goal']
    p = dict(phase='service',episode=episode,version=VERSION,model=digest(model),
             scope=setup['scope'],sources=sources,request=request,stream=who,actor=actor,
             witness=witness.root,goal=goal,now=now,deadline=deadline,budget=budget,
             limit=limit,reference=reference.root,recall_ticks=recall_ticks)
    context = {k:p[k] for k in ('version','model','sources','limit','reference')}
    baseline = routes(model,samples,alternatives,goal,limit,previous(item,goal,who,context))
    prep,reason = hint(item,entry,who,p)
    recalled = None
    order = baseline
    if prep:
        order = reorder(baseline,goal,tuple(prep.data['word']),prep.data['frame'])
    elif recall_ticks and not conflict(api,item):
        recalled = incidental(item,entry,p,baseline)
        if recalled:
            order = [tuple(w) for w in recalled['order']]
    p['recalled'] = recalled
    free = last(item)
    charged = free.data['spent'] if free and free.data['phase']=='free' and free.number<entry.number else 0
    p.update(prepared=prep.term if prep else None,preparation=charged,reason=reason,changed=order!=baseline,
             baseline=[list(w) for w in baseline],order=[list(w) for w in order])
    return run(api,item,scope,p,read,reference)


def result(api,episode,scope):
    from inner_request import snapshot
    from inner_delivery import supported
    with api.memory.transaction() as db:
        status,item,_ = snapshot(api,db,episode,scope)
        if not item:
            return hold(status)
        start = pending(item)
        if start:
            return hold('unfinished',operation=start.term)
        end = last(item)
        if not end:
            return hold('no_initiative')
        start = next(e for e in item.active(START) if e.term==end.term)
        proposal = start.data
        active = supported(api,db,proposal)
        if proposal['phase']=='service':
            entry = next(e for e in item.active('inner_request') if e.term==proposal['request'])
            active = active and state(item,entry)=='recorded'
        elif any(e.number>start.number and e.kind in ('inner_cancel_request','inner_departure')
                 for e in item.events):
            active = False
        return hold('history',episode=episode,operation=end.term,proposal=proposal,
                    report=end.data,basis=active,localised=False)
