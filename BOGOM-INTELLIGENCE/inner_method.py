# SPDX-License-Identifier: AGPL-3.0-only
"""Как выбирать упражнения по опровержениям собственных ранних моделей."""
from collections import Counter
from itertools import permutations, product

from inner_memory import hold
from inner_model import simulate
from inner_practice import menu, schedule
from semantic_memory import digest, encode, key

VERSION = 'world-method/2'
LIMIT = 12


def context(setup,reference):
    # Названия действий и правильные ответы между предметами не переносим.
    scope = setup['scope']
    return digest([VERSION,[scope[k] for k in ('body','mount','configuration','calibration','window')],
                   setup['roots'],reference,setup['depth']])


def pattern(actions):
    labels = {}
    return tuple(labels.setdefault(a,len(labels)) for a in actions)


def evidence(index,token,domain):
    """Первое расхождение на действительно исполненном и перепроверенном пути."""
    if not index.available(token):
        return
    item = index.get(token)
    skill = item.active('inner_skill')[0].data
    setup = item.active('inner_start')[0].data
    if (skill['external']!='matched' or not skill['reference'] or setup.get('groups')
            or context(setup,skill['reference'])!=domain):
        return
    rec = item.active('inner_result')[0].data
    if rec.get('groups') or not rec.get('review'):
        return
    word = rec['mission']['word']
    actual = rec['review']['observed']
    while setup['previous']:
        item = index.get(setup['previous'])
        setup = item.active('inner_start')[0].data
    first = item.active('inner_result')[0].data
    if first['status']!='model' or first.get('groups') or first.get('model')==rec['model']:
        return
    for i,(_,predicted) in enumerate(simulate(first['model'],word)):
        if encode(predicted)!=encode(actual[i]):
            if 2<=i<=4:
                return dict(source=token,origin=item.identity,scope=skill['scope'],
                            form=list(pattern(word[:i])),step=i)
            return


def history(index,domain):
    last = index.db.execute("SELECT episode FROM meanings WHERE kind='inner_method_attempt' "
                            "AND term=? ORDER BY id DESC LIMIT 1",(domain,)).fetchone()
    return last[0] if last else None


def witnessed(index,program):
    return (program['version']==VERSION and all(index.available(x['source']) for x in program['sources'])
            and all(index.available(t) for t in program['retained']))


def basis(index,program):
    if not witnessed(index,program):
        return False
    anchor = program['anchor']
    if not anchor:
        return True
    if not index.basis(anchor):
        return False
    note = index.get(anchor).active('inner_result')[0].data.get('learning',{})
    return (note.get('approved') is True and note['proposal']['method']==program['method']
            and witnessed(index,note['proposal']))


def prior(index,domain):
    last = history(index,domain)
    if not last:
        return None,None
    item = index.get(last)
    records = item.active('inner_result')
    if not records or records[0].data['status']!='model' or not index.basis(last):
        return last,None
    result = records[0].data['learning']
    p = result['proposal']
    if not result.get('approved') or not basis(index,p):
        return last,None
    return last,p


def suspended(index,previous):
    """Не возвращать отвергнутую схему по тем же свидетельствам после смены версии."""
    if not previous:
        return []
    item = index.get(previous)
    p = item.active('inner_method_attempt')[0].data
    skipped = list(p['suspended'])
    result = item.active('inner_result')
    if result:
        trial = result[0].data['learning']
        if trial.get('observed') and not trial['approved']:
            for entry in p['rules']:
                skipped.append(signature(p['sources'],entry['form']))
    return skipped[-64:]


def signature(rows,form):
    return digest([form,sorted(r['source'] for r in rows if r['form']==form)])


def discover(index,scope,domain):
    """Один голос от предмета и события. Повторы навыка не увеличивают поддержку."""
    subjects,events = {key(scope['subject'])},{key(scope['event'])}
    pool = {}
    ids = index.db.execute("SELECT episode FROM meanings WHERE kind='inner_skill' "
                           "ORDER BY id DESC LIMIT ?",(4*LIMIT,))
    for token, in ids:
        found = evidence(index,token,domain)
        if found:
            s = found['scope']
            pool[token] = (key(s['subject']),key(s['event']),found)
    # Не даём случайному идентификатору записи определять порядок упражнений.
    rows = []
    for subject,event,info in sorted(pool.values(),key=lambda x:(x[:2],x[2]['step'],x[2]['form'])):
        if subject in subjects or event in events:
            continue
        subjects.add(subject)
        events.add(event)
        rows.append(info)
        if len(rows)>=LIMIT:
            break
    return rows


def derive(rows):
    votes = Counter(tuple(r['form']) for r in rows)
    return [dict(form=list(form),support=n) for form,n in sorted(votes.items()) if n>=2]


def lessons(actions,samples,patterns,units):
    """Распределить пробы по частоте, цене и уже проверенным началам."""
    pools = {}
    for entry in patterns:
        form = tuple(entry['form'])
        pools[form] = [tuple(p[i] for i in form)
                       for p in permutations(actions,max(form)+1)]
    seen = set(samples)
    beginnings,counts = Counter(),Counter()
    chosen = []
    while len(chosen)<LIMIT:
        options = []
        for entry in patterns:
            form = tuple(entry['form'])
            price = 3*(len(form)+1)
            if price>units:
                continue
            def rank(w):
                return (beginnings[w[0]],sum(w[:i] in seen for i in range(1,len(w))))
            w = min((w for w in pools[form] if w not in seen),key=rank,default=None)
            if w:
                priority = entry['support']/(price*(counts[form]+1))
                options.append(((-priority,rank(w),form),form,w,price))
        if not options:
            break
        _,form,w,price = min(options)
        chosen.append(list(w))
        units -= price
        beginnings[w[0]] += 1
        counts[form] += 1
        seen.update(w[:i] for i in range(1,len(w)+1))
    return chosen


def direct(model,samples,units):
    # Обычный планировщик считает два канала. Здесь треть каждого окна
    # зарезервирована для внешнего чтения тех же проб.
    plan = schedule(menu(model,samples),samples,2*(units//3))
    return plan.get('selected',[])


def curriculum(actions,samples,rules,units,horizon):
    """Если хватает времени, проверить на выведенной глубине и другие сочетания."""
    depth = max(len(r['form']) for r in rules)
    if depth<horizon:
        width = 3*(depth+1)
        remaining = len(actions)**depth-sum(len(w)==depth for w in samples)
        if 0<remaining*width<=units:
            return [list(w) for w in product(actions,repeat=depth) if w not in samples],depth
    return lessons(actions,samples,rules,units),None


def questions(actions,samples,horizon,checks):
    """Закрепить порядок до занятия, не пользуясь показаниями или ответами."""
    candidates = []
    for seq in product(range(len(actions)),repeat=horizon):
        word = tuple(actions[i] for i in seq)
        if word not in samples:
            candidates.append((digest(seq),list(word)))
    return [w for _,w in sorted(candidates)[:checks]]


def design(index,episode,row,setup,samples,reference,retained,practice,horizon,checks,budget,value):
    domain = context(setup,reference)
    scope = setup['scope']
    previous,original = prior(index,domain)
    skipped = suspended(index,previous)
    if original:
        evidence_rows = original['sources']
        rules = original['rules']
        anchor = original['anchor'] or previous
        phase = 'transfer'
        search = 1
    else:
        evidence_rows = discover(index,scope,domain)
        rules = derive(evidence_rows)
        anchor = None
        phase = 'discovery'
        # Условная цена чтения и разбора полезных примеров в тактах стенда.
        search = sum(1+r['step'] for r in evidence_rows)
    if not rules:
        return hold('insufficient_examples')
    if any(key(scope[k])==key(r['scope'][k]) for r in evidence_rows for k in ('subject','event')):
        return hold('seen_example')
    if skipped and not original:
        rules = [r for r in rules if signature(evidence_rows,r['form']) not in skipped]
        if not rules:
            return hold('method_suspended')
        phase = 'revision'
    evidence_rows = [r for r in evidence_rows if any(r['form']==v['form'] for v in rules)]
    method = digest([VERSION,rules])
    actions = setup['actions']
    changed,complete = curriculum(actions,samples,rules,practice-search,horizon)
    ordinary = direct(row['model'],samples,practice)
    if not changed or not ordinary:
        return hold('no_comparison',search=search)
    tests = questions(actions,samples,horizon,checks)
    if not tests:
        return hold('no_holdout')
    previous_words = [index.get(t).active('inner_result')[0].data['mission']['word'] for t in retained]
    reserve = sum(3*(1+len(w)) for w in tests+previous_words)
    if 2*practice+reserve>budget:
        return hold('budget',needed=2*practice+reserve)
    return hold('planned',version=VERSION,domain=domain,episode=episode,scope=scope,
                before=digest(row['model']),reference=reference,anchor=anchor,previous=previous,
                phase=phase,method=method,sources=evidence_rows,rules=rules,search=search,suspended=skipped,
                practice=practice,branch=(budget-reserve)//2,budget=budget,reserve=reserve,value=value,
                complete_depth=complete,
                ordinary=ordinary,changed=changed,tests=tests,retained=retained,controls=previous_words,
                localised=False)
