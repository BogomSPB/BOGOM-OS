# SPDX-License-Identifier: AGPL-3.0-only
"""Вывести наблюдаемую подцель из того, когда удаётся продолжение."""
from itertools import combinations
from math import prod

from inner_composition import matches
from inner_goals import paths
from inner_memory import hold
from semantic_memory import digest, encode

VERSION = 'world-subgoal/1'
# Поиск дополнительного объяснения не должен сорвать исходный план.
MAX_PAIRS = 4096
MAX_RULES = 200000


def condition(frames,domain,ready,negative,work):
    """Точное описание класса готовности среди доступных состояний.
    Каждая часть правила нужна хотя бы на одном допустимом контроле.
    """
    example = frames[min(ready)]
    # Какие ложные срабатывания отсекает каждое общее равенство?
    others = domain-ready
    full = sum(1<<i for i in others)
    safe = sum(1<<i for i in negative)
    masks = {}
    for k in sorted(example):
        if all(frames[i][k]==example[k] for i in ready):
            bits = sum(1<<i for i in others if frames[i][k]!=example[k])
            if bits & safe:
                masks.setdefault(bits,[]).append(k)
    union = 0
    for bits in masks:
        union |= bits
    if union!=full:
        return None
    for width in range(1,len(masks)+1):
        first,count = None,0
        for subset in combinations(masks,width):
            work['rules'] += 1
            if work['rules']>MAX_RULES:
                return None
            covered = repeated = 0
            for bits in subset:
                repeated |= covered & bits
                covered |= bits
            if covered==full and all(bits & safe & ~repeated for bits in subset):
                if first is None:
                    first = {masks[bits][0]:example[masks[bits][0]] for bits in subset}
                count += prod(len(masks[bits]) for bits in subset)
        if first:
            return first,count
    return None


def discover(model,start,allowed,targets,spec,original):
    """Поиск по прообразам. Для двух одинаковых пар множеств все дальнейшие
    добавления слева дают одинаковые пары. Хватает одного представителя.
    """
    frames,edges = model['frames'],model['edges']
    access = paths(model,start,spec['limit']-1,allowed-targets)
    work = dict(pairs=0,rules=0)
    # Пустое окончание успешно в цели. Каждый новый первый шаг начинается
    # строго до цели. Второе множество означает безопасный полный промах.
    # В последнем такте промах может привести в состояние, которое ещё
    # не встречалось до срока. Его тоже нужно проверить на копии.
    layer = {(frozenset(allowed & targets),frozenset(allowed-targets)):()}
    for length in range(1,len(original)):
        left = len(original)-length
        domain = {i for i,w in access.items() if len(w)+length<=spec['limit']}
        next_layer = {}
        best = None
        for (yes,no),tail in layer.items():
            for a in model['actions']:
                positive = frozenset(i for i in domain if edges[i][a] in yes)
                if not any(len(access[i])==left for i in positive):
                    continue
                negative = frozenset(i for i in domain if edges[i][a] in no)
                pair = positive,negative
                if not negative or pair in next_layer:
                    continue
                work['pairs'] += 1
                if work['pairs']>MAX_PAIRS:
                    return hold('search_limit',work=work)
                word = next_layer[pair] = (a,)+tail
                if start not in negative:
                    continue
                found = condition(frames,domain,positive,negative,work)
                if work['rules']>MAX_RULES:
                    return hold('search_limit',work=work)
                if not found:
                    continue
                rule,count = found
                # Идём к найденному условию. Подготовка и продолжение вместе
                # должны уложиться в длину прежнего кратчайшего решения.
                anchor = next(i for i in access if i in positive and len(access[i])==left)
                answer = access[anchor]+word
                coverage = len({encode(frames[i]) for i in positive})
                rank = (-coverage,len(rule),answer!=original,answer)
                if best is None or rank<best[0]:
                    best = rank,anchor,word,rule,positive,negative,count
        if best:
            rank,anchor,word,rule,positive,negative,count = best
            cases = []
            # Сначала контроль без подготовки, основной путь — последним.
            for i in [start]+[j for j in access if j not in (start,anchor)]+[anchor]:
                if i not in positive and i not in negative:
                    continue
                absent = [k for k,v in rule.items() if frames[i][k]!=v]
                cases.append(dict(prefix=list(access[i]),ready=i in positive,absent=absent))
            return hold('candidate',version=VERSION,condition=rule,prepare=list(access[anchor]),
                        finish=list(word),cases=cases,coverage=-rank[0],domain=len(domain),
                        excluded=len(domain)-len(cases),equivalent_rules=count,
                        work=work,observed=False)
        layer = next_layer
        if not layer:
            break
    return hold('no_condition',work=work)


def continuation(model,lessons,scope,spec,start,length,episode):
    """Вернуться к уже испытанному продолжению после другой подготовки.
    Совпадения одного признака недостаточно. В этой же модели проверялась
    именно такая предыстория, а в новом плане по-прежнему нужен весь остаток.
    """
    if not episode or spec['via'] or not spec['after']:
        return None
    for skill in lessons:
        rule = skill.get('checkpoint')
        if (skill['episode']!=episode or not rule or rule['version']!=VERSION
                or scope!=skill['scope']):
            continue
        if any(spec[k]!=skill['task'][k] for k in ('goal','preserve')):
            continue
        if spec['after'] not in rule['prefixes'] or len(rule['finish'])!=length:
            continue
        if skill['model']!=digest(model) or not matches(rule['condition'],model['frames'][start]):
            continue
        # Кратчайшая длина уже найдена обычным поиском. Ещё раз проверяем
        # каждое ограничение, а также достижение исходной цели.
        i = start
        for action in rule['finish']:
            i = model['edges'][i][action]
            if not matches(spec['preserve'] or {},model['frames'][i]):
                break
        else:
            if matches(spec['goal'],model['frames'][i]):
                part = dict(begin=0,end=length,kind='skill',source=skill['episode'],
                            offset=len(skill['ticks'])-length,transfer=False,
                            checkpoint=rule['condition'],prefix=spec['after'])
                return tuple(rule['finish']),dict(parts=[part],reused=length,transferred=0,by_effect=0)
    return None


def earlier(api,episode,model,rule):
    """Сравниваем смысл прежних целей на нынешних кадрах после синтеза.
    Отзыва и переноса доверия здесь нет. Это только учёт повторов."""
    frames = model['frames']
    signature = [matches(rule,y) for y in frames]
    while episode:
        item = api.memory.get(episode)
        setup = item.active('inner_start')[0].data
        row = item.active('inner_result')[0].data
        plan = row.get('mission',{}).get('proposal',{})
        task = plan.get('task',{})
        candidates = [setup.get('goal'),task.get('goal'),*task.get('via',[]),
                      plan.get('subgoal',{}).get('condition'),
                      row.get('assessment',{}).get('proposal',{}).get('chosen',{}).get('goal')]
        candidates.extend(entry.data['task']['goal'] for entry in item.active('inner_deferred'))
        for old in candidates:
            if old and signature==[matches(old,y) for y in frames]:
                return dict(episode=episode,condition=old)
        episode = setup['previous']
    return None
