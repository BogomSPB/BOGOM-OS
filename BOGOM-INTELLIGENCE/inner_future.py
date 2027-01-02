# SPDX-License-Identifier: AGPL-3.0-only
"""Выбор между знакомой работой и освоением результата до новых запросов."""
from collections import Counter

from inner_composition import matches
from inner_memory import add, hold
from inner_model import learn, mismatch, Pause, simulate
from inner_practice import prepare, price
from inner_request import state, valid
from inner_return import waiting
from inner_route import route, task
from inner_topic import bank
from semantic_memory import digest, encode

VERSION = 'world-future/1'
STREAM = ('source','conversation','author','recipient')


def stream_of(entry):
    return tuple(entry.data['origin'][k] for k in STREAM)


def demand(api,episode,stream,window):
    """Отдельные сообщения одного разговора. Выбор занятия не принимает поручений."""
    if stream is not None:
        if type(stream) not in (list,tuple) or len(stream)!=len(STREAM) or not valid(*stream):
            raise ValueError('invalid request stream')
        stream = tuple(stream)
    records,departed = [],set()
    current = episode
    while current:
        item = api.memory.get(current)
        departed.update((e.data['participant'],e.data['conversation'])
                        for e in item.active('inner_departure'))
        for entry in reversed(item.active('inner_request')):
            who = stream_of(entry)
            if (state(item,entry)!='recorded' or (stream is not None and stream!=who)
                    or any((participant,who[1]) in departed for participant in who[2:])):
                continue
            records.append((who,entry))
        current = item.active('inner_start')[0].data['previous']
    if not records:
        return hold('no_history')
    if len({s for s,_ in records})!=1:
        return hold('mixed_history')
    selected = [e for _,e in reversed(records[:window])]
    return dict(status='history',stream=list(records[0][0]),
                requests=[dict(request=e.term,goal=e.data['goal']) for e in selected])


def path_to(model,goal,limit):
    if any(k not in model['frames'][0] or type(model['frames'][0][k]) is not type(v)
           for k,v in goal.items()):
        return None
    proposal = route(model,{}, {},task(model,{},goal,limit=limit))
    return tuple(proposal['actions']) if proposal['status']=='plan' else None


def effect(model,word):
    return list(simulate(model,word))[-1][1]


def verify_cost(word):
    # Два наблюдения копии и отдельная сверка конечного действия.
    return 3*(len(word)+1)


def project(model,depth,samples,world,offer,limit,budget):
    """Возможная переоценка в изолированной таблице. Чужие числа не пишутся в опыт."""
    word = tuple(offer['word'])
    spent = verify_cost(word)
    actual = [y for _,y in simulate(world,word)]
    if offer['choice']=='familiar':
        return model,spent,True
    table = dict(samples)
    add(table,word,actual)

    def read(w,why):
        nonlocal spent
        spent += price(w)
        if spent>budget:
            raise Pause('budget')
        add(table,w,[y for _,y in simulate(world,w)])

    if mismatch(model,table) is not None:
        model = learn(tuple(model['actions']),table,read,lambda _:None,depth)['model']
    goal = offer['goal']
    check = path_to(model,goal,limit)
    if not check or not matches(goal,actual[-1]):
        return model,spent,False
    spent += verify_cost(check)
    if spent>budget:
        raise Pause('budget')
    # На рабочем пути сверяется каждый снимок, включая промежуточные.
    ok = all(encode(a)==encode(b) for (_,a),(_,b) in zip(simulate(model,check),simulate(world,check)))
    if not ok:
        raise Pause('verification_conflict')
    return model,spent,True


def choose(offers):
    """Потеря относительно лучшего доступного решения в каждой версии.
    Числители целые, общий знаменатель — длина использованной истории.
    """
    eligible = [r for r in offers if r['feasible']]
    if not eligible:
        return None
    # Две версии с одинаковыми последствиями для всего меню дают один случай.
    cases = set(zip(*(p['values'] for p in eligible)))
    for i,p in enumerate(eligible):
        losses = sorted((max(c)-c[i] for c in cases),reverse=True)
        p.update(regret=losses[0],losses=losses)
    return min(eligible,key=lambda p:(p['losses'],p['choice']!='familiar',
                                      p['cost'],len(p['word']),p['word'],encode(p['goal'])))


def decide(model,depth,samples,alternatives,requests,slots,limit,budget):
    """Альтернативы содержат архивную модель и реально оплаченные в ней префиксы."""
    goals = {encode(r['goal']):r['goal'] for r in requests}
    counts = Counter(encode(r['goal']) for r in requests)
    order = sorted(goals,key=lambda k:(-counts[k],k))
    base = {k:path_to(model,goals[k],limit) for k in order}
    familiar = next((k for k in order if base[k] and base[k] in samples),None)
    candidates = {}
    for number,(other,raw) in enumerate(alternatives,1):
        for k in order:
            if base[k] is not None:
                continue
            word = path_to(other,goals[k],limit)
            if not word or word not in raw or word in samples:
                continue
            if not matches(goals[k],raw[word]):
                continue
            candidates.setdefault(word,{}).setdefault(k,[]).append(number)
    offers = []
    if familiar is not None:
        offers.append(dict(choice='familiar',word=list(base[familiar]),goal=goals[familiar],sources=[0]))
    else:
        offers.append(dict(choice='wait',word=[],goal=None,sources=[]))
    for word,targets in sorted(candidates.items()):
        k = next(k for k in order if k in targets)
        offers.append(dict(choice='learn',word=list(word),goal=goals[k],sources=targets[k]))
    if len(offers)>33:
        return hold('menu_limit')

    # Порядок состояний разных копий не сопоставим. Проверяем каждую
    # предполагаемую команду именно в той версии, по которой считаем цену.
    worlds = [model]+[x for x,_ in alternatives]
    def solved(predictor,world):
        result = set()
        for k in order:
            w = base[k] if predictor is model else path_to(predictor,goals[k],limit)
            if w is not None and matches(goals[k],effect(world,w)):
                result.add(k)
        return result

    baseline = [solved(model,world) for world in worlds]
    for p in offers:
        p.update(feasible=True,values=[],cases=[],cost=0)
        for index,world in enumerate(worlds):
            try:
                if p['choice']=='wait':
                    revised,cost,confirmed = model,0,False
                elif verify_cost(p['word'])>budget:
                    raise Pause('budget')
                else:
                    revised,cost,confirmed = project(model,depth,samples,world,p,limit,budget)
                after = solved(revised,world)
                gained = [goals[k] for k in order if k in after-baseline[index]]
                lost = [goals[k] for k in order if k in baseline[index]-after]
                now = int(p['choice']=='familiar')
                value = now*len(requests)+slots*sum(counts[k] for k in after)
                p['cost'] = max(p['cost'],cost)
                p['values'].append(value)
                p['cases'].append(dict(cost=cost,confirmed=confirmed,gained=gained,lost=lost))
                if lost:
                    p.update(feasible=False,reason='loss')
            except Pause as exc:
                p.update(feasible=False,reason=str(exc))
                break
    best = choose(offers)
    if best is None:
        return hold('budget' if all(o.get('reason')=='budget' for o in offers)
                    else 'no_feasible_option',offers=offers)
    if best['choice']=='wait':
        return hold('no_useful_lesson',offers=offers)
    return hold('planned',choice=best['choice'],selected=offers.index(best),offers=offers,
                word=best['word'],goal=best['goal'],cost=best['cost'],denominator=len(requests),
                familiar=offers[0]['goal'],regret=best['regret'])


def scenarios(api,episode,setup,samples,model,examples):
    """Разные совместимые версии, без голосования копий и без переноса показаний."""
    evidence = bank(api,episode,setup,samples,examples)
    if evidence is None:
        return None
    tokens,observations = evidence
    sources,alternatives,seen = [episode],[],{digest(model)}
    for token,raw in zip(tokens,observations):
        record,_,_ = api._load(token,current=True)
        other = record.get('model')
        if not other or digest(other) in seen or mismatch(other,samples) is not None:
            continue
        seen.add(digest(other))
        sources.append(token)
        alternatives.append((other,raw))
    return sources,alternatives


def plan(api,episode,scope,*,limit=3,slots=6,window=8,budget=512,stream=None,examples=None):
    if any(type(x) is not int or not 1<=x<=cap
           for x,cap in ((limit,4),(window,16),(slots,16))):
        raise ValueError('invalid future horizon')
    guard = prepare(api,episode,scope,budget=budget,programs=[])
    if guard['status']!='covered':
        return guard
    if waiting(api,episode)[0]:
        return hold('task_pending')
    history = demand(api,episode,stream,window)
    if history['status']!='history':
        return history
    row,setup,samples = api._load(episode,scope,current=True)
    if row['status']!='model':
        return hold(row['status'])
    evidence = scenarios(api,episode,setup,samples,row['model'],examples)
    if evidence is None:
        return hold('example_unavailable')
    sources,alternatives = evidence
    p = decide(row['model'],setup['depth'],samples,alternatives,history['requests'],slots,limit,budget)
    p.update(version=VERSION,episode=episode,scope=setup['scope'],model=guard['model'],
             limit=limit,slots=slots,window=window,budget=budget,sources=sources,
             stream=history['stream'],history=history['requests'],spent=0,
             observed=False,conditional=True,adopted=False,localised=False)
    return p
