# SPDX-License-Identifier: AGPL-3.0-only
"""Сложность свободной практики по кратчайшим решениям и подтверждённым умениям."""
from collections import Counter

from information_memory import Scope
from inner_composition import matches
from inner_future import demand, path_to, project, scenarios, verify_cost
from inner_investment import perform
from inner_memory import hold
from inner_model import MAX_PATH, Pause, route, simulate
from inner_practice import prepare
from inner_return import waiting
from inner_skills import Index
from semantic_memory import digest, encode

VERSION = 'world-difficulty/1'
DEPTH = 4
REQUIRED = 2


def record(index,episode,row,setup):
    """Проверяем основания заново. Смена модели может открыть более короткий путь."""
    abilities,events,starts = [],[],[]
    chain = []
    while episode:
        item = index.get(episode)
        chain.append((episode,item))
        episode = item.active('inner_start')[0].data['previous']
    model = row['model']
    for token,item in reversed(chain):
        receipts = item.active('inner_difficulty_receipt')
        if receipts:
            receipt = receipts[0]
            info = receipt.data
            intent = index.get(info['origin']).active('inner_difficulty_intent')[0].data
            p = intent['proposal']
            if p['version']!=VERSION or receipt.term!=digest(p):
                raise ValueError('inconsistent difficulty receipt')
            events.append(dict(episode=token,origin=info['origin'],selected=p['level'],
                               goal=p['goal'],word=p['word'],reason=p['reason'],
                               start_limit=p.get('start_limit',0),risk=p.get('risk'),
                               before=p['mastered'],points=info['points'],actual=info['level'],
                               spent=info['spent'],skill=info['skill'],reference=intent['reference'],
                               valid=bool(info['skill'] and index.available(info['skill']))))
        if not item.active('inner_skill') or not index.available(token):
            continue
        skill = item.active('inner_skill')[0].data
        spec = skill['task']
        if (skill['scope']!=setup['scope'] or skill['roots']!=setup['roots']
                or skill['external']!='matched' or not skill['reference']):
            continue
        if spec['after']:
            starts.append((token,len(spec['after'])))
            continue
        if spec['via'] or spec['preserve']:
            continue
        goal = spec['goal']
        shortest = route(model,goal,(),DEPTH)
        end = skill['frames'][-1]
        if (not shortest or len(shortest)!=len(skill['ticks']) or not matches(goal,end)
                or any(x['goal']==goal or x['frame']==end for x in abilities)):
            continue
        abilities.append(dict(skill=token,level=len(shortest),goal=goal,frame=end))
    counts = [sum(a['level']==level for a in abilities) for level in range(1,DEPTH+1)]
    mastered = next((i for i,n in enumerate(counts) if n<REQUIRED),DEPTH)
    return dict(mastered=mastered,counts=counts,required=REQUIRED,abilities=abilities,chain=len(chain),
                starts=starts,start_limit=max((size for _,size in starts),default=0),
                has_requests=any(r.active('inner_request') for _,r in chain),
                events=events,spent=sum(t['spent'] for t in events),points=sum(t['points'] for t in events))


def history(api,episode,scope):
    if type(scope) is not Scope:
        return hold('changed')
    row,setup,_ = api._load(episode,scope,current=True)
    if row['status']!='model':
        return hold(row['status'])
    with api.memory.transaction() as db:
        state = record(Index(api.memory,db),episode,row,setup)
    return hold('history',episode=episode,scope=setup['scope'],localised=False,**state)


def goals(versions,requests):
    """Наблюдавшиеся изменения полей и конкретные просьбы. Названий уровней на входе нет."""
    relevant = {encode(r['goal']):r['goal'] for r in requests}
    start = versions[0][1][()]
    options = dict(relevant)
    for model,raw in versions:
        for y in model['frames']:
            for k,v in y.items():
                if v!=start[k]:
                    options[encode({k:v})] = {k:v}
    return sorted(options.values(),key=encode)


def exposure(model,requests,word,end,start_limit):
    """Может ли привычное решение промахнуться после допустимого начала?

    Ищем пример, когда продолжение является кратчайшим решением текущей
    модели, а полная запись другой версии ему противоречит. Из отсутствия
    такого примера нельзя вывести гарантию для всех предысторий.
    """
    predicted = list(simulate(model,word))[-1][1]
    for r in requests:
        goal = r['goal']
        if not matches(goal,predicted) or matches(goal,end):
            continue
        for i in range(1,min(start_limit+1,len(word))):
            if route(model,goal,word[:i],len(word)-i)==word[i:]:
                return dict(request=r['request'],goal=goal,after=list(word[:i]),
                            actions=list(word[i:]),expected=predicted,alternative=end)
    return None


def exercises(versions,requests,abilities,limit,start_limit):
    """Один и тот же кратчайший путь не превращается в несколько занятий из-за алиасов."""
    amounts = Counter(encode(x['goal']) for x in requests)
    options = {}
    for goal in goals(versions,requests):
        for source,(model,raw) in enumerate(versions):
            word = path_to(model,goal,limit)
            if not word or word not in raw or not matches(goal,raw[word]):
                continue
            end = raw[word]
            known = any(matches(goal,x['frame']) for x in abilities)
            # У текущей проверенной версии преимущество перед предположением из архива.
            rank = (source!=0,len(word),word)
            key = encode(goal)
            if key not in options or rank<options[key][0]:
                options[key] = rank,dict(goal=goal,word=list(word),level=len(word),source=source,
                                         known=known,weight=amounts[key] if requests else 1,
                                         choice='learn' if source else 'familiar')
    unique = {}
    for _,candidate in sorted(options.values(),key=lambda x:(-x[1]['weight'],x[1]['known'],
                                                              x[0],encode(x[1]['goal']))):
        word = tuple(candidate['word'])
        if word not in unique:
            if start_limit and requests and candidate['source']:
                risk = exposure(versions[0][0],requests,word,
                                versions[candidate['source']][1][word],start_limit)
                if risk:
                    candidate.update(risk=risk,weight=max(1,candidate['weight']))
            unique[word] = candidate
    return list(unique.values())


def estimate(offers,versions,depth,limit,budget):
    """Пересмотр оплачивается отдельно от исполнения. Расчёт условен на известных версиях."""
    model,samples = versions[0]
    for x in offers:
        cost = verify_cost(x['word'])
        x.update(cost=cost,feasible=cost<=budget)
        if x['choice']!='learn' or cost>budget:
            continue
        try:
            for world,_ in versions:
                _,paid,_ = project(model,depth,samples,world,x,limit,budget)
                x['cost'] = max(x['cost'],paid)
        except Pause as exc:
            x.update(feasible=False,blocked=str(exc))


def select(offers,mastered,last,limit):
    """Уровень не даёт очков. Сначала доступный полезный результат, затем его цена."""
    frontier = min(mastered+1,limit)
    available = [x for x in offers if x['feasible']]
    fresh = [x for x in available if not x['known']]
    def first(rows):
        return min(rows,key=lambda x:(-x['weight'],x['cost'],x['word'],encode(x['goal'])))

    if last and not last['points'] and last['selected']>1:
        lower = [x for x in available if x['level']==min(frontier,last['selected']-1)]
        if lower:
            return first([x for x in lower if not x['known']] or lower),'review'
    useful = [x for x in offers if x['weight'] and not x['known']]
    if not useful:
        return None,'covered'
    candidates = [x for x in fresh if x['weight'] and x['level']<=frontier]
    if any(x['level']>frontier for x in useful):
        # Для будущей трудной цели допустима подготовка на пока незнакомом результате.
        candidates += [x for x in fresh if not x['weight'] and x['level']==frontier]
    if not candidates:
        if any(not x['feasible'] and x['level']<=frontier and not x['known'] for x in offers):
            return None,'budget'
        return None,'insufficient_variety'
    level = max(x['level'] for x in candidates)
    pick = first([x for x in candidates if x['level']==level])
    if not last:
        reason = 'start'
    elif level>last['selected']:
        reason = 'advance'
    elif level<last['selected']:
        reason = 'lower'
    else:
        reason = 'practice'
    return pick,reason


def plan(api,episode,scope,*,limit=DEPTH,budget=1024,window=16,stream=None,examples=None,
         start_limit=None):
    if (type(limit) is not int or not 1<=limit<=DEPTH
            or type(window) is not int or not 1<=window<=16
            or (start_limit is not None and (type(start_limit) is not int or not 0<=start_limit<=MAX_PATH))):
        raise ValueError('invalid difficulty horizon')
    guard = prepare(api,episode,scope,budget=budget,programs=[])
    if guard['status']!='covered':
        return guard
    if waiting(api,episode)[0]:
        return hold('task_pending')
    item = api.memory.get(episode)
    if item.active('inner_future_receipt'):
        return hold('assessment_pending')
    if item.active('inner_difficulty_intent'):
        return hold('already_recorded')
    past = demand(api,episode,stream,window)
    if past['status']!='history' and (past['status']!='no_history' or stream is not None):
        return past
    requests = past.get('requests',[])
    row,setup,samples = api._load(episode,scope,current=True)
    if row['status']!='model':
        return hold(row['status'])
    with api.memory.transaction() as db:
        index = Index(api.memory,db)
        state = record(index,episode,row,setup)
    if not requests and state['has_requests']:
        return hold('no_history')
    evidence = scenarios(api,episode,setup,samples,row['model'],examples)
    if evidence is None:
        return hold('example_unavailable')
    sources,other = evidence
    versions = [(row['model'],samples)]+other
    evidence_ids = [a['skill'] for a in state['abilities']]
    inferred = start_limit is None
    if inferred:
        start_limit = state['start_limit']
        evidence_ids.extend(i for i,size in state['starts'] if size==start_limit)
    offers = exercises(versions,requests,state['abilities'],limit,start_limit)
    if len(offers)>64:
        return hold('menu_limit')
    estimate(offers,versions,setup['depth'],limit,budget)
    prior = state['events'][-1] if state['events'] else None
    best,reason = select(offers,state['mastered'],prior,limit)
    info = dict(version=VERSION,episode=episode,scope=setup['scope'],model=guard['model'],
                limit=limit,budget=budget,window=window,stream=past.get('stream'),history=requests,
                sources=sources,evidence=evidence_ids,start_limit=start_limit,inferred_start=inferred,
                mastered=state['mastered'],counts=state['counts'],required=REQUIRED,
                offers=offers,reason=reason,observed=False,spent=0,localised=False,conditional=True)
    if best is None:
        if reason=='covered' and any(
                not matches(x['goal'],samples[()])
                and not any(matches(x['goal'],a['frame']) for a in state['abilities']) for x in requests):
            reason = info['reason'] = 'no_target'
        return hold(reason,**info)
    if state['chain']+1+int(best['choice']=='learn')>65:
        return hold('history_limit',**info)
    return hold('planned',choice=best['choice'],goal=best['goal'],word=best['word'],level=best['level'],
                cost=best['cost'],selected=offers.index(best),risk=best.get('risk'),**info)


def train(api,episode,scope,read,reference,**options):
    if not callable(read):
        raise ValueError('invalid observer')
    if type(scope) is not Scope:
        return hold('changed',spent=0)
    item = api.memory.get(episode)
    p = plan(api,episode,scope,**options)
    return attempt(api,episode,scope,item,p,read,reference,options)


def attempt(api,episode,scope,item,p,read,reference,options,project=None):
    step = perform(api,episode,scope,item,p,read,reference,difficulty=True,project=project)
    if step['status']!='saved':
        return step
    current = history(api,step['episode'],scope)
    if current['status']!='history':
        return hold(current['status'],episode=step['episode'],spent=step['spent'])
    last = current['events'][-1]
    following = None
    if last['valid']:
        from inner_projects import start
        # Новое намерение выбираем по результату занятия. Само занятие здесь не запускается.
        following = start(api,step['episode'],scope,options,reference.root)
    return hold('verified_on_copy' if last['valid'] else 'not_acquired',
                episode=step['episode'],proposal=p,attempt=last,mastered=current['mastered'],
                counts=current['counts'],observed=True,spent=step['spent'],localised=False,
                following=following)
