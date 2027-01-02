# SPDX-License-Identifier: AGPL-3.0-only
"""История одного дела в общей памяти. Отдельно храним план, полученный ответ и вывод."""
from itertools import combinations

from inner_memory import hold
from inner_retention import FIELDS, pack, unpack
from inner_skills import Index
from semantic_memory import digest, encode


def sufficient(observed,masks,count):
    """Самый короткий по записи набор целых проб с тем же пересечением версий.

    Не более шести проб. Сохраняем и пустое пересечение, и стоимость всех проб.
    Совпадения только следующего решения для отбрасывания ответа недостаточно.
    """
    if len(observed)!=len(masks) or len(masks)>6:
        raise ValueError('invalid probe history')
    universe = set(range(count))

    def intersect(indices):
        remaining = universe.copy()
        for i in indices:
            remaining.intersection_update(masks[i])
        return remaining

    indices = range(len(masks))
    target = intersect(indices)
    best = None
    for n in range(len(masks)+1):
        for chosen in combinations(indices,n):
            if intersect(chosen)!=target:
                continue
            rows = [list(observed[i]) for i in chosen]
            candidate = dict(indices=list(chosen),observations=rows,
                             surviving=sorted(target),used=len(observed),
                             spent=sum(row[2] for row in observed))
            key = len(encode(candidate).encode()),n,chosen
            if best is None or key<best[0]:
                best = key,candidate
    return best[1]


def records(index,token):
    """События этой цели или этого окна. Одноимённые задачи не объединяем."""
    source = index.db.execute(
        "SELECT episode FROM meanings WHERE term=? AND kind IN "
        "('inner_project','inner_deferred','inner_initiative_start')",(token,)).fetchone()
    if not source:
        return None
    item = index.get(source[0])
    rows = [e for e in item.events if e.term==token]
    start = rows[0]
    p = start.data
    if p.get('episode',p.get('source'))!=item.identity:
        raise ValueError('wrong case origin')
    if start.kind=='inner_project':
        if digest(p)!=token:
            raise ValueError('wrong project')
        attempts = [e for e in item.active('inner_project_attempt') if e.data['project']==token]
        if attempts:
            a, = attempts
            rows.append(a)
            other = index.get(a.data['attempt'])
            intent, = other.active('inner_difficulty_intent')
            if intent.term!=a.term or digest(intent.data['proposal'])!=a.term:
                raise ValueError('wrong attempt')
            rows.append(intent)
            receipt = index.db.execute("SELECT episode FROM meanings WHERE kind="
                                       "'inner_difficulty_receipt' AND term=?",(a.term,)).fetchone()
            if receipt:
                received, = index.get(receipt[0]).active('inner_difficulty_receipt')
                if received.term!=a.term or received.data['origin']!=other.identity:
                    raise ValueError('wrong receipt')
                rows.append(received)
    elif start.kind=='inner_deferred':
        if digest([p['version'],item.identity,p['task'],p['reference']])!=token:
            raise ValueError('wrong deferred task')
        for (episode,) in index.db.execute("SELECT episode FROM meanings WHERE kind="
                                          "'inner_returned' AND term=? ORDER BY id",(token,)):
            end, = [e for e in index.get(episode).active('inner_returned') if e.term==token]
            if end.data['source']!=item.identity:
                raise ValueError('wrong task receipt')
            rows.append(end)
    elif start.kind!='inner_initiative_start':
        raise ValueError('unknown case type')
    return item.origin['title'],item.active('inner_start')[0].data['roots'],rows


def project(rows):
    p = rows[0].data
    cause = dict(goal=p['goal'],reason=p['reason'],level=p['level'])
    step = dict(state='open',next='review',word=p['word'])
    plans,trace,observed,masks = [],[],[],[]
    evidence = None
    for e in rows[1:]:
        data = e.data
        if e.kind=='inner_outlook_plan':
            decision = data['decision']
            plans.append(dict(at=e.when,id=e.number,word=decision['word'],
                              roots=[q['root'] for q in data['requests']],
                              episode=data['episode'],model=data['model'],basis=decision['basis'],
                              reference=data['reference']))
            trace.append(dict(plan=e.number,reads=[],status='unconfirmed'))
            step = dict(state='unconfirmed',next='wait',word=decision['word'])
        elif e.kind=='inner_outlook_read':
            if data['plan']!=trace[-1]['plan'] or data['index']!=len(trace[-1]['reads']):
                raise ValueError('wrong reading order')
            trace[-1]['reads'].append([e.when,data['status'],data['response'] is not None])
        elif e.kind=='inner_outlook_result':
            if data['plan']!=trace[-1]['plan']:
                raise ValueError('wrong probe receipt')
            status = data['status']
            trace[-1].update(status=status,received=e.when,spent=data['spent'])
            # У старых записей и ответа после изменения условий может не быть
            # самостоятельной отметки времени. Не выдаём время доставки за замер.
            written = len(trace[-1]['reads'])
            for r in data['responses'][written:]:
                trace[-1]['reads'].append([None,r['status'],r['response'] is not None])
            step = dict(state=status,next='reassess' if status=='matched' else 'wait',
                        word=plans[-1]['word'])
            if status=='matched':
                observed.append([plans[-1]['word'],data['frames'],data['spent']])
                masks.append(data.get('compatible'))
        elif e.kind=='inner_project_end':
            step = dict(state=data['state'],next='closed',reason=data.get('reason'))
        elif e.kind=='inner_difficulty_intent':
            step = dict(state='unconfirmed',next='wait',word=data['proposal']['word'])
        elif e.kind=='inner_difficulty_receipt':
            step = dict(state='completed' if data['skill'] else 'not_acquired',
                        next='closed',outcome=data['outcome'],spent=data['spent'])
    if observed and None not in masks:
        first = next(e for e in rows if e.kind=='inner_outlook_plan')
        evidence = sufficient(observed,masks,first.data['decision']['initial'])
    if not plans:
        plans.append(dict(word=p['word'],reference=p.get('reference'),at=rows[0].when))
    return dict(cause=cause,step=step,plan=plans,trace=trace,evidence=evidence)


def initiative(rows):
    p = rows[0].data
    order = p['order'] if p['phase']=='service' else ([p['word']] if p['word'] else [])
    trace = []
    step = dict(state='unconfirmed',next='wait')
    completed = []
    for e in rows[1:]:
        d = e.data
        if e.kind=='inner_initiative_plan':
            q = d['probe']
            trace.append(dict(at=e.when,root=q['root'],word=q['actions'],cost=d['cost'],
                              received=None,status='unconfirmed',reading=False))
        elif e.kind=='inner_initiative_read':
            trace[-1].update(received=e.when,status=d['status'],reading=d['response'] is not None)
        elif e.kind=='inner_initiative_end':
            completed = d.get('observations',[])
            if d['status']=='prepared':
                completed = [dict(word=d['word'],frame=d['frame'],at=d['finished'])]
            step = dict(state=d['status'],next='closed',spent=d['spent'],
                        upper_bound=d.get('upper_bound',False),finished=d['finished'])
    # Единственное положительное показание не подтверждает весь путь.
    # Хвост после остановки остаётся неизвестным, даже если исход уже найден.
    step.update(confirmed=len(completed),issued=len(trace),
                received=sum(r['reading'] for r in trace))
    cause = dict(reason=p['reason'],goal=p.get('goal'),request=p.get('request'),
                 stream=p['stream'])
    return dict(step=step,cause=cause,trace=trace,evidence=completed,
                plan=dict(order=order,reference=p['reference'],now=p['now'],deadline=p['deadline']))


def facts(source):
    title,roots,rows = source
    start = rows[0]
    p = start.data
    if start.kind=='inner_deferred':
        mode = 'deferred'
        trace = [dict(received=e.when,**e.data) for e in rows[1:]]
        data = dict(cause=dict(reason=p['reason'],goal=p['task']['goal']),
                    step=(dict(state='returned',next='closed') if trace else
                          dict(state='deferred',next='find_path')),
                    plan=dict(task=p['task'],reference=p['reference']),trace=trace,evidence=None)
    else:
        mode = p.get('phase','project')
        data = project(rows) if mode=='project' else initiative(rows)
    data['object'] = dict(title=title,episode=p.get('episode',p.get('source')),scope=p['scope'],
                          roots=roots,version=p['version'],model=p.get('model'),
                          phase=mode,at=start.when,last=rows[-1].number)
    return data


def stamp(db,token):
    """Только номера и контрольные суммы. Новое закрытие отменяет старую сводку."""
    events = list(db.execute(
        "SELECT id,checksum FROM meanings WHERE kind IN ('inner_project','inner_project_end',"
        "'inner_deferred','inner_returned',"
        "'inner_outlook_plan','inner_outlook_read','inner_outlook_result','inner_initiative_start',"
        "'inner_initiative_plan','inner_initiative_read','inner_initiative_end') AND term=? "
        "ORDER BY id",(token,)))
    attempt = db.execute(
        "SELECT id,checksum,term FROM meanings WHERE kind='inner_project_attempt' AND episode="
        "(SELECT episode FROM meanings WHERE kind='inner_project' AND term=?)",(token,)).fetchone()
    if attempt:
        events.append(attempt)
        events.extend(db.execute("SELECT id,checksum FROM meanings WHERE kind IN "
                                "('inner_difficulty_intent','inner_difficulty_receipt') "
                                "AND term=? ORDER BY id",(attempt[2],)))
    return digest(events) if events else None


def remember(api,db,token):
    """В той же транзакции, что и изменение дела. Исходный журнал не сокращается."""
    db.execute('CREATE TABLE IF NOT EXISTS inner_cases(token TEXT PRIMARY KEY, packet BLOB NOT NULL)')
    packet = b''
    if api.case_bytes:
        data = facts(records(Index(api.memory,db),token))
        packet = pack(token,stamp(db,token),data,api.case_bytes)
    db.execute('INSERT OR REPLACE INTO inner_cases VALUES(?,?)',(token,packet))


def read(index,token,question=None,archive=False,*,verify=False):
    """Сверяем привязку и содержание. Старый профиль можно читать без обновления."""
    if question is not None and (type(question) is not str or question not in FIELDS):
        raise ValueError('unknown history question')
    if type(archive) is not bool:
        raise ValueError('invalid archive policy')
    db = index.db
    revision = stamp(db,token)
    if revision is None:
        return hold('unknown_case')
    table = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='inner_cases'").fetchone()
    stored = table and db.execute('SELECT packet FROM inner_cases WHERE token=?',(token,)).fetchone()
    packet = stored[0] if stored and type(stored[0]) is bytes else b''
    kept = unpack(token,revision,packet)
    if verify and kept:
        data = facts(records(index,token))
        if encode(kept)!=encode({k:data[k] for k in kept}):
            kept = {}
    result = kept
    status = 'retained'
    if (question and question not in kept) or not kept or (archive and not question and len(kept)<len(FIELDS)):
        result = facts(records(index,token)) if archive else {}
        status = 'archive' if archive else 'archive_required'
    if question and result:
        keys = ('object','plan','trace') if question=='trace' else ('object',question)
        result = {k:result[k] for k in keys}
    return hold(status,case=token,bytes=len(packet),fields=sorted(kept),
                missing=sorted(set(FIELDS)-set(kept)),data=result,historical=True)


def recall(api,token,question,archive):
    if type(token) is not str or not token or not api.memory.path.is_file():
        return hold('unknown_case')
    with api.memory.transaction() as db:
        return read(Index(api.memory,db),token,question,archive)
