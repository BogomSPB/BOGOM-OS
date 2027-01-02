# SPDX-License-Identifier: AGPL-3.0-only
"""Кратчайший путь по модели и по уже достигнутым условиям задачи."""
from collections import deque

from inner_memory import hold
from inner_model import frame, path, simulate, forecast, MAX_PATH
from semantic_memory import encode

VERSION = 'world-task/1'


def task(model,groups,goal,*,via=(),ordered=True,after=(),limit=12,preserve=None,
         simultaneous=(),checks=32,advice='adaptive'):
    """Проверить задание и скопировать условия до обращения к наблюдателю."""
    actions = model['actions']
    history = path(actions,after)
    if (type(via) not in (tuple,list) or len(via)>8 or type(ordered) is not bool
            or type(limit) is not int or not 0<=limit<=MAX_PATH-len(history)
            or type(checks) is not int or not 1<=checks<=128 or advice not in ('adaptive','ordered','probe')):
        raise ValueError('invalid task limits')
    if (type(simultaneous) not in (list,tuple) or len(simultaneous)==1
            or not all(a in actions and a not in groups for a in simultaneous)
            or len(set(simultaneous))!=len(simultaneous)):
        raise ValueError('unknown or repeated simultaneous input')
    via = [frame(x) for x in via]
    if not ordered and len(set(map(encode,via)))!=len(via):
        raise ValueError('duplicate unordered milestone')
    return dict(goal=frame(goal),via=via,ordered=ordered,after=list(history),limit=limit,
                preserve=frame(preserve) if preserve is not None else None,
                simultaneous=list(simultaneous),checks=checks,advice=advice)


def route(model,groups,samples,spec,lessons=(),scope=None,*,episode=None):
    after = tuple(spec['after'])
    goals = spec['via']
    end,locks = spec['goal'],spec['preserve'] or {}
    frames = model['frames']
    base = dict(version=VERSION,task=spec,localised=False)
    unknown = set()
    for part in goals+[end,locks]:
        for k,v in part.items():
            if k not in frames[0]:
                unknown.add(k)
            elif type(frames[0][k]) is not type(v):
                raise ValueError('wrong property type')
    if unknown:
        return hold('missing_observation',fields=sorted(unknown),**base)

    def matches(y,g):
        return all(y[k]==v for k,v in g.items())

    allowed = {i for i,y in enumerate(frames) if matches(y,locks)}
    targets = {i for i,y in enumerate(frames) if matches(y,end)}
    hits = [sum(1<<j for j,g in enumerate(goals) if matches(y,g)) for y in frames]
    full = (1<<len(goals))-1

    def advance(i,mask):
        # Упорядоченные этапы требуют разных моментов, даже при равных условиях.
        if spec['ordered']:
            return mask | (hits[i] & (mask+1))
        return mask | hits[i]

    mask = 0
    for step,(i,_) in enumerate(simulate(model,after)):
        if i not in allowed:
            return hold('constraint_unmet',step=step,**base)
        mask = advance(i,mask)
    start = (i,mask)
    exits = {i:[(a,j) for a in model['actions']
                for j in (model['edges'][i][a],) if j in allowed] for i in allowed}

    def search(exclude=None):
        queue = deque([(start,())])
        visited = {start}
        partial = {}
        while queue:
            (i,m),word = queue.popleft()
            if m==full and i in targets:
                return word,partial
            if len(word)>=spec['limit'] or i==exclude:
                continue
            if exclude is None:
                pending = [g for j,g in enumerate(goals) if not m & (1<<j)]
                wanted = pending[0] if pending and spec['ordered'] else end
                rank = (bin(m).count('1'),sum(frames[i][k]==v for k,v in wanted.items()),-len(word))
                if i not in partial or rank>partial[i][0]:
                    partial[i] = (rank,word,m)
            for a,j in exits[i]:
                nxt = (j,advance(j,m))
                if nxt not in visited:
                    queue.append((nxt,word+(a,)))
                    visited.add(nxt)
        return None,partial

    answer,partial = search()
    if answer is None:
        candidates = sorted(partial.values(),key=lambda entry:entry[0],reverse=True)
        progress = candidates[0][2] if candidates else mask
        pending = [g for j,g in enumerate(goals) if not progress & (1<<j)]
        missing = [g for g in pending+[end] if not any(matches(y,g) for y in frames)]
        reason = 'unseen_effect' if missing else 'route_or_horizon'
        if lessons:
            from inner_composition import suggestions
            base['suggestions'] = suggestions(model,groups,[list(after+w) for _,w,_ in candidates],
                                              spec,lessons)
        return hold('no_plan',reason=reason,missing=missing,pending=pending,
                    origins=[list(after+w) for _,w,_ in candidates],**base)

    if answer and lessons:
        from inner_composition import compose
        from inner_subgoal import continuation
        preferred = continuation(model,lessons,scope,spec,start[0],len(answer),episode)
        if preferred is None:
            preferred = compose(model,groups,lessons,scope,start,exits,advance,full,targets,len(answer))
        if preferred:
            answer,details = preferred
            base.update(details)
    if not goals and len(answer)>1 and not base.get('parts'):
        # Заданные этапы и применение готового навыка имеют приоритет.
        from inner_subgoal import discover
        checkpoint = discover(model,start[0],allowed,targets,spec,answer)
        base['subgoal'] = checkpoint
        if checkpoint['status']=='candidate':
            answer = tuple(checkpoint['prepare']+checkpoint['finish'])
    words = after+answer
    steps = forecast(model,words,samples)
    if base.get('parts'):
        from inner_composition import changes
        used = {p.get('source') for p in base['parts']}
        repair = changes(model,groups,[s for s in lessons if s['episode'] in used],steps[len(after):],answer)
        if repair:
            base['repair'] = repair
    middle,visits,seen = [],[],{start[0]}
    done = 0
    for point in steps:
        i,t = point['state'],point['step']
        updated = advance(i,done)
        for j,g in enumerate(goals):
            if (updated^done) & (1<<j):
                visits.append(dict(index=j,goal=g,step=t,history=t<=len(after)))
        done = updated
        if len(after)<t<len(words) and i not in seen:
            seen.add(i)
            # Удаляем состояние только из промежуточных шагов. Другой
            # конечный кадр может удовлетворять тому же частичному запросу.
            if search(i)[0] is None:
                middle.append(dict(step=t,state=i,frame=point['frame']))
    return hold('plan',actions=list(answer),ticks=[groups.get(a,a) for a in answer],
                steps=steps,milestones=visits,necessary=middle,**base)
