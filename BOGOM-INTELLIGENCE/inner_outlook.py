# SPDX-License-Identifier: AGPL-3.0-only
"""Ожидаемая отдача оставшихся шагов свободного занятия на копии."""
from dataclasses import asdict, dataclass
from functools import lru_cache

from inner_composition import matches
from inner_future import path_to, project, verify_cost
from inner_memory import hold
from inner_model import Pause, simulate
from semantic_memory import digest, encode

VERSION = 'world-outlook/1'


@dataclass(frozen=True)
class Outlook:
    """Стоимость результата и доступной при остановке альтернативы в единицах кадра."""
    reward: int
    alternative: int = 0
    checks: int = 4

    def __post_init__(self):
        if (any(type(x) is not int or not 0<=x<=10**6 for x in (self.reward,self.alternative))
                or type(self.checks) is not int or not 0<=self.checks<=6):
            raise ValueError('invalid project outlook')


def terms(value):
    if type(value) is not Outlook:
        raise ValueError('expected Outlook')
    return asdict(value)


def options(api,p):
    """Только испытанные пути к той же цели на той же ступени."""
    versions,paths = [],{}
    for i,source in enumerate(p['sources']):
        record,setup,raw = api._load(source,current=True)
        if record['status']!='model':
            raise Pause('basis_changed')
        model = record['model']
        versions.append(model)
        if not i:
            current,samples,depth = model,raw,setup['depth']
        word = path_to(model,p['goal'],p['limit'])
        if (word and len(word)==p['level'] and word in raw and matches(p['goal'],raw[word])):
            paths.setdefault(word,i)
    if tuple(p['word']) not in paths or digest(current)!=p['model']:
        raise Pause('basis_changed')
    # Вариант считается один раз по всему ряду доступных ответов и цен.
    # Число его копий и имена моделей не увеличивают вероятность.
    offers = []
    for word,i in sorted(paths.items()):
        offer = dict(word=list(word),choice='learn' if i else 'familiar',source=i,goal=p['goal'])
        results = []
        for version in versions:
            frames = [y for _,y in simulate(version,word)]
            _,paid,hit = project(current,depth,samples,version,offer,p['limit'],p['budget'])
            results.append((encode(frames),paid,hit))
        offers.append(dict(offer,results=results,price=verify_cost(word)))
    return offers


def scenarios(offers):
    return tuple(dict.fromkeys(zip(*(x['results'] for x in offers))))


def compatible(offers,unique,word,frames,cost):
    """Сравниваем целую последовательность, включая первый кадр."""
    j = next((k for k,x in enumerate(offers) if x['word']==word),None)
    if j is None or offers[j]['price']!=cost:
        return None
    signal = encode(frames)
    return [i for i,row in enumerate(unique) if row[j][0]==signal]


def decide(offers,history,budget,values,*,omitted=0,paid=0):
    """Перебор деревьев наблюдений. Во всех сравнениях используем целые суммы."""
    unique = scenarios(offers)
    ids = tuple(range(len(unique)))
    remaining = budget-paid
    used = len(history)+omitted
    for word,frames,cost in history:
        possible = compatible(offers,unique,word,frames,cost)
        if possible is None:
            return hold('basis_changed')
        ids = tuple(i for i in ids if i in possible)
        remaining -= cost
    if not ids:
        return hold('outside_model')
    if remaining<0 or used>values.checks:
        return hold('budget')

    @lru_cache(None)
    def solve(states,left,steps):
        n = len(states)
        choices = [('stop',None,n*values.alternative,0,())]
        for j,x in enumerate(offers):
            outcomes = [unique[i][j] for i in states]
            high = max(o[1] for o in outcomes)
            if high<=left:
                net = sum(values.reward*int(hit)-paid for _,paid,hit in outcomes)
                choices.append(('continue',j,net,high,()))
            if not steps or x['price']>left:
                continue
            groups = {}
            for i,(signal,_,_) in zip(states,outcomes):
                groups.setdefault(signal,[]).append(i)
            if len(groups)<2:
                continue
            children = [solve(tuple(part),left-x['price'],steps-1)[0]
                        for part in groups.values()]
            net = sum(c[2] for c in children)-n*x['price']
            choices.append(('probe',j,net,x['price'],tuple(map(len,groups.values()))))
        # Равенство со свободной альтернативой не оправдывает расход.
        # При прочих равных предпочитаем завершить проверку сразу.
        return tuple(sorted(choices,key=lambda r:(-r[2],r[0]=='probe',r[3])))

    ranks = solve(ids,remaining,values.checks-used)
    if len(ranks)==1:
        return hold('budget')
    action,j,total,cost,parts = ranks[0]
    if action=='stop':
        # Недостаток остатка сам по себе не опровергает идею.
        ceiling = max(o[1] for state in unique for o in state)+values.checks*max(
            x['price'] for x in offers)
        if remaining<ceiling and solve(ids,ceiling,values.checks-used)[0][0]!='stop':
            return hold('budget')
    possible = any(unique[i][k][2] for i in ids for k in range(len(offers)))
    reason = ('information' if action=='probe' else 'positive_return' if action=='continue'
              else 'no_supported_path' if not possible else 'alternative')
    def describe(choice):
        mode,k,score,price,groups = choice
        return dict(action=mode,word=offers[k]['word'] if k is not None else None,
                    total=score,cost=price,groups=list(groups))
    return hold('evaluated',version=VERSION,action=action,reason=reason,
                selected=j,word=None if j is None else offers[j]['word'],cost=cost,
                values=terms(values),total=total,denominator=len(ids),
                initial=len(unique),surviving=list(ids),remaining=remaining,
                compared=list(map(describe,ranks)),conditional=True)


def history(item,token):
    """Сохранённый выбор и ответы раздельны. Начатый запрос без ответа не повторяем."""
    starts = [r for r in item.active('inner_outlook_plan') if r.term==token]
    results = [r for r in item.active('inner_outlook_result') if r.term==token]
    if len(results)>len(starts):
        raise ValueError('missing probe plan')
    steps = []
    for i,start in enumerate(starts):
        result = results[i].data if i<len(results) else None
        if result and result['plan']!=start.number:
            raise ValueError('wrong probe receipt')
        steps.append(dict(plan=start.data,result=result))
    return steps


def evaluate(api,p,origin,row,outlook,retained=None):
    steps = history(origin,row.term)
    prior = row.data.get('outlook')
    if steps:
        prior = steps[0]['plan']['decision']['values']
    if outlook is not None and prior is not None and terms(outlook)!=prior:
        return hold('terms_changed')
    values = Outlook(**prior) if prior else outlook if outlook is not None else Outlook(p['budget'])
    terms(values)
    observed = []
    for step in steps:
        frozen,result = step['plan'],step['result']
        if not result:
            return hold('unconfirmed')
        if result['status']!='matched':
            return hold(result['status'])
        if (frozen['episode']!=p['episode'] or frozen['model']!=p['model']
                or frozen['decision']['version']!=VERSION):
            return hold('basis_changed')
        observed.append((frozen['decision']['word'],result['frames'],result['spent']))
    try:
        menu = options(api,p)
    except Pause as exc:
        return hold(str(exc))
    # Сокращение относится к конкретной таблице версий. Новая проверка по исходным
    # ответам защищает от устаревшей сводки и от перестановки строк таблицы.
    chosen = observed
    if retained and observed:
        from inner_history import sufficient
        unique = scenarios(menu)
        masks = [compatible(menu,unique,*entry) for entry in observed]
        if (None not in masks and retained==sufficient(observed,masks,len(unique))
                and all(step['plan']['decision']['basis']==digest(menu) for step in steps)):
            chosen = retained['observations']
    spent = sum(r[2] for r in observed)
    decision = decide(menu,chosen,p['budget'],values,omitted=len(observed)-len(chosen),
                      paid=spent-sum(r[2] for r in chosen))
    if decision['status']!='evaluated':
        return decision
    decision.update(checks_used=len(steps),probe_spent=spent,
                    basis=digest(menu),revision=origin.events[-1].number)
    if decision['selected'] is not None:
        decision['source'] = menu[decision['selected']]['source']
    if steps and steps[0]['plan']['decision']['basis']!=decision['basis']:
        return hold('basis_changed')
    return decision
