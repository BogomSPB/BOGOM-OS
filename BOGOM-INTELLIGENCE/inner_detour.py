# SPDX-License-Identifier: AGPL-3.0-only
"""После отказа старой подготовки искать путь к тому же результату."""
from itertools import chain, product

from inner_composition import matches
from inner_model import simulate
from inner_route import route
from inner_subgoal import condition
from semantic_memory import encode

VERSION = 'world-detour/2'
MAX_WORDS = 4096


def assess(spec,frames):
    """Проверка прямо по показаниям. Совпадение последнего кадра само по себе мало."""
    seen,visits = set(),[]
    for step,y in enumerate(frames):
        if not matches(spec['preserve'] or {},y):
            return 'constraint_unmet',visits
        for j,g in enumerate(spec['via']):
            if j in seen:
                continue
            if matches(g,y):
                seen.add(j)
                visits.append(dict(index=j,goal=g,step=step,history=step<=len(spec['after'])))
            if spec['ordered']:
                break
    if len(seen)!=len(spec['via']):
        return 'milestone_missing',visits
    return ('hit' if matches(spec['goal'],frames[-1]) else 'miss'),visits


def edits(actions,old,at,limit):
    # Начинаем около первого отличия от прежнего опыта. В том числе вставляем
    # подготовку ПЕРЕД шагом, который сам по себе выглядел бесполезным.
    points = sorted(range(len(old)),key=lambda i:(abs(i-at),-i))
    for width in (1,2):
        for i in points:
            for n in (1,0):
                if len(old)+width-n<=limit:
                    for part in product(actions,repeat=width):
                        yield old[:i]+part+old[i+n:]
    for i in points:
        yield old[:i]+old[i+1:]


def prepared(actions,old,at,limit):
    """По одному новому началу на пробу. Проверка целой программы даёт
    также все промежуточные кадры. Одинаковый кадр не объединяет истории.
    """
    for a in actions:
        yield 'edit',old[:at]+(a,)+old[at+1:]
    # Чтобы сохранить окончание, допускаем и замену, и удлинение подготовки.
    # Сначала пробуем перед теми действиями, которые раньше давали результат.
    for cut in sorted(range(1,len(old)),key=lambda i:(abs(i-at-1),i)):
        left,tail = old[:cut-1],old[cut:]
        for width in (1,2):
            if len(left)+width+len(tail)<=limit:
                for part in product(actions,repeat=width):
                    yield 'prepare',left+part+tail
    # Те же операции могут работать в другом порядке. Меняем одну соседнюю
    # пару и при наличии времени проверяем вставку между её действиями.
    for i in sorted(range(len(old)-1),key=lambda j:abs(j-at)):
        left,right = old[:i]+old[i+1:i+2],old[i:i+1]+old[i+2:]
        yield 'order',left+right
        if len(old)<limit:
            for a in actions:
                yield 'order',left+(a,)+right


def proposals(actions,old,at,limit):
    yield from prepared(actions,old,at,limit)
    local = iter(edits(actions,old,at,limit))
    lengths = sorted(range(1,limit+1),key=lambda n:(abs(n-len(old)),-n))
    fresh = chain.from_iterable(product(actions,repeat=n) for n in lengths)
    seen = {old,()}
    primary = (('edit',local),('search',fresh))
    for k in range(MAX_WORDS):
        for kind,words in (primary[::-1] if k%4==3 else primary):
            candidate = next((w for w in words if w not in seen),None)
            if candidate is not None:
                seen.add(candidate)
                yield kind,candidate
                break
        else:
            break


def menu(model,groups,samples,seed,failed):
    spec = seed['task']
    old = tuple(seed['actions'])
    prefix = tuple(spec['after'])
    seen = {old,()}
    # Дешёвый контроль. Даже готовый путь ещё нужно исполнить на копии.
    plan = route(model,groups,samples,spec)
    if plan['status']=='plan':
        word = tuple(plan['actions'])
        if word not in seen:
            seen.add(word)
            yield 'graph',word
    at = next((i for i,(before,now) in enumerate(zip(seed['expected'][1:],
              failed[len(prefix)+1:])) if encode(before)!=encode(now)),len(old)-1)
    actions = tuple(model['actions'])
    observed = {w[:i] for w in seen for i in range(len(w)+1)}
    deferred = []
    for kind,word in proposals(actions,old,at,spec['limit']):
        if word in seen:
            continue
        seen.add(word)
        whole = prefix+word
        if whole in samples:
            rows = [samples[whole[:i]] for i in range(len(whole)+1)]
            if assess(spec,rows)[0]!='hit':
                continue
        if spec['preserve'] and any(not matches(spec['preserve'],y)
                                    for _,y in simulate(model,whole)):
            continue
        if word in observed:
            continue
        if kind=='prepare' and word[:-1] in observed:
            deferred.append((kind,word))
            continue
        if kind not in ('prepare','order') and deferred:
            for deferred_kind,w in deferred:
                if w not in observed:
                    yield deferred_kind,w
                    observed.update(w[:i] for i in range(1,len(w)+1))
            deferred.clear()
        observed.update(word[:i] for i in range(1,len(word)+1))
        yield kind,word
    yield from ((kind,w) for kind,w in deferred if w not in observed)


def intermediate(trials,actions):
    """До чтения определить, какую подготовку проверяем на прежнем окончании."""
    for cut in range(1,len(actions)):
        tail = actions[cut:]
        controls = [i for i,x in enumerate(trials)
                    if x['outcome']!='hit' and x['actions'][-len(tail):]==tail]
        if controls:
            return dict(prepare=actions[:cut],finish=tail,against=controls)
    if trials and len(actions)>1:
        return dict(prepare=actions[:-1],finish=actions[-1:],against=[])
    return None


def checkpoint(seed,trials,success):
    """Выделить промежуточную цель, при которой то же окончание впервые сработало.
    Если кадр не различает случаи, сохраняем конкретную подготовку со всей историей.
    """
    before = len(seed['task']['after'])
    idea = success['intermediate']
    if not idea:
        return None
    controls = [trials[i] for i in idea['against']]
    found = None
    if controls:
        frames = [success['frames'][before+len(idea['prepare'])]]
        frames.extend(x['frames'][-len(idea['finish'])-1] for x in controls)
        domain = set(range(len(frames)))
        found = condition(frames,domain,{0},domain-{0},dict(rules=0))
    return dict(idea,condition=found[0] if found else None,
                kind='observed' if found else 'history',controls=[x['actions'] for x in controls],
                equivalent=found[1] if found else 0,localised=False)
