# SPDX-License-Identifier: AGPL-3.0-only
"""Одна свободная проба до поступления просьбы. Цена ожидания в тактах копии."""
from fractions import Fraction

from inner_composition import matches
from inner_future import path_to, verify_cost
from semantic_memory import encode


def routes(model,samples,alternatives,goal,limit,prior=None):
    """Те же предложения доступны после ожидания. Другие предметы дают только подсказки."""
    direct = path_to(model,goal,limit)
    if direct is not None and direct in samples:
        return [direct]
    words = set()
    for other,table in alternatives:
        w = path_to(other,goal,limit)
        if w and w in table and matches(goal,table[w]):
            words.add(w)
    if direct is not None:
        words.add(direct)
    if prior and len(prior)<=limit:
        words.add(prior)
    return sorted(words,key=lambda w:(w!=prior,w!=direct,len(w),w))


def reorder(words,goal,word,outcome):
    """Проба меняет только очередь. Все варианты остаются доступны для свежей проверки."""
    if word not in words:
        return words
    rest = [w for w in words if w!=word]
    return [word]+rest if matches(goal,outcome) else rest+[word]


def comparisons(words,goal,alternatives):
    """Один голос на различимый ряд. Не достраивать пропущенное чтение по модели."""
    seen = set()
    for _,table in alternatives:
        if not all(w in table for w in words):
            continue
        vector = tuple(matches(goal,table[w]) for w in words)
        if vector not in seen:
            seen.add(vector)
            yield table


def cost(words,goal,table,deadline,penalty):
    ticks = 0
    for w in words:
        ticks += verify_cost(w)
        if matches(goal,table[w]):
            return ticks+penalty*int(ticks>deadline)
    return ticks+penalty


def estimate(words,goal,alternatives,deadline,penalty):
    if len(words)<2:
        return {}
    tables = list(comparisons(words,goal,alternatives))
    if len(tables)<2:
        return {}
    offers = {}
    for w in words:
        cases = []
        for table in tables:
            order = reorder(words,goal,w,table[w])
            wait = cost(words,goal,table,deadline,penalty)
            after = cost(order,goal,table,deadline,penalty)
            cases.append(dict(wait=wait,after=after))
        offers[w] = cases
    return offers


def fraction(value):
    return [value.numerator,value.denominator]


def evaluate(history,menus,alternatives,deadline,penalty):
    """Оценка на полном окне и на его последней половине. В каждом окне есть ожидание."""
    keys = [encode(r['goal']) for r in history]
    goals = {encode(r['goal']):r['goal'] for r in history}
    prices = {k:estimate(words,goals[k],alternatives,deadline,penalty) for k,words in menus.items()}
    ranked = []
    for w in sorted({w for rows in prices.values() for w in rows}):
        rows = []
        gains = {}
        for k,table in prices.items():
            if w not in table:
                continue
            cases = table[w]
            delta = [r['wait']-r['after'] for r in cases]
            gains[k] = Fraction(sum(delta),len(delta))
            rows.append(dict(goal=goals[k],order=[list(a) for a in menus[k]],cases=cases))
        price = verify_cost(w)
        def net(part):
            return sum((gains.get(k,0) for k in part),Fraction())/len(part)-price
        full,recent = net(keys),net(keys[len(keys)//2:])
        floor = min(full,recent)
        offer = dict(word=list(w),cost=price,full=fraction(full),recent=fraction(recent),
                     net=fraction(floor),comparisons=rows)
        ranked.append(((-floor,price,w),offer))
    return [r for _,r in sorted(ranked)]


def select(offers,history,free,reserve,scheduled,alternatives,limit):
    if scheduled is not None:
        if not scheduled:
            return None,'scheduled_wait'
        # У явного расписания нет фильтра частоты, выгоды или прошлых решений.
        # Операция всё равно должна быть известна по оплаченному пути.
        if not history or len(scheduled)>limit or not any(scheduled in table for _,table in alternatives):
            return None,'outside_menu'
        option = dict(word=list(scheduled),cost=verify_cost(scheduled))
        return (option,'scheduled') if option['cost']<=free-reserve else (None,'reserve')
    if not offers:
        return None,'no_advantage'
    if len(history)<2:
        return None,'short_history'
    profitable = [o for o in offers if o['net'][0]>0]
    if not profitable:
        return None,'cost'
    for option in profitable:
        if option['cost']<=free-reserve:
            return option,'benefit'
    return None,'reserve'
