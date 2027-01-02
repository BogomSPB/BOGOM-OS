# SPDX-License-Identifier: AGPL-3.0-only
"""Долговременные цели свободной практики. Продолжение только на проверяемой копии."""
from dataclasses import asdict
import time

from information_memory import Scope
from information_search import label
from inner_difficulty import VERSION as POLICY, attempt, plan
from inner_goals import binding
from inner_history import read, remember
from inner_investment import available
from inner_memory import hold, term
from inner_outlook import evaluate, history, terms
from inner_request import snapshot
from inner_skills import Index
from semantic_memory import digest, encode

VERSION = 'world-project/1'


def pending(api):
    """Индекс по всему профилю. Давность и количество несвязанных событий не ограничены."""
    if not api.memory.path.is_file():
        return ()
    with api.memory.transaction() as db:
        return tuple(r[0] for r in db.execute(
            "SELECT p.term FROM meanings p WHERE p.kind='inner_project' AND NOT EXISTS "
            "(SELECT 1 FROM meanings x WHERE x.kind='inner_project_end' "
            "AND x.term=p.term AND x.episode=p.episode) AND NOT EXISTS "
            "(SELECT 1 FROM meanings a JOIN meanings r ON r.term=a.term "
            "AND r.kind='inner_difficulty_receipt' WHERE a.episode=p.episode "
            "AND a.kind='inner_project_attempt') ORDER BY p.id"))


def entry(index,token):
    row = index.db.execute("SELECT episode FROM meanings WHERE kind='inner_project' AND term=?",
                           (token,)).fetchone()
    if not row:
        return None,None
    item = index.get(row[0])
    saved = item.active('inner_project')[0]
    if (saved.term!=token or digest(saved.data)!=token
            or saved.data['episode']!=item.identity):
        raise ValueError('inconsistent project')
    return item,saved


def predecessor(index,item):
    """Только действительная цепочка. Одинаковое название не соединяет опыты."""
    while item.events:
        if item.active('inner_project'):
            return item
        parent = item.active('inner_start')[0].data['previous']
        if not parent:
            break
        item = index.get(parent)
    return None


def proposal(p,reference,stream_pinned=False):
    # Не сохраняем функцию наблюдения, разрешение или результаты будущих проб.
    data = {k:p[k] for k in ('episode','scope','goal','word','level','reason','counts','mastered',
                             'cost','model','budget','limit','window','stream','history','sources',
                             'evidence','inferred_start','start_limit')}
    data.update(version=VERSION,policy=p['version'],reference=reference,proposal=digest(p),
                stream_pinned=stream_pinned)
    return data


def start(api,episode,scope,options,reference=None,*,outlook=None):
    item = api.memory.get(episode)
    p = plan(api,episode,scope,**options)
    if p['status']!='planned':
        return hold(p['status'],spent=0)
    data = proposal(p,reference,options.get('stream') is not None)
    if outlook is not None:
        data['outlook'] = terms(outlook)
    token = digest(data)
    with api.memory.transaction(True) as db:
        reason,now,head = snapshot(api,db,episode,scope)
        if not now:
            return hold(reason,spent=0)
        index = Index(api.memory,db)
        if now!=item or not available(index,p):
            return hold('basis_changed',spent=0)
        prior = predecessor(index,now)
        if prior and not prior.active('inner_project_end') and not prior.active('inner_project_attempt'):
            return hold('already_saved',project=prior.active('inner_project')[0].term,spent=0)
        if prior==now:
            return hold('closed',spent=0)
        api.memory._append(db,episode,head,'inner_project',token,data)
        remember(api,db,token)
    return hold('saved',project=token,episode=episode,level=p['level'],goal=p['goal'],spent=0)


def cancel(api,token,reason):
    """Отмена относится к самому намерению, даже если исходный мир уже недоступен."""
    if not label(token) or not label(reason):
        raise ValueError('missing project or reason')
    if not api.memory.path.is_file():
        return hold('unknown_project')
    with api.memory.transaction(True) as db:
        item,_ = entry(Index(api.memory,db),token)
        if not item:
            return hold('unknown_project')
        ends = item.active('inner_project_end')
        if ends:
            return hold('already_cancelled' if ends[0].data['state']=='cancelled' else 'closed')
        if item.active('inner_project_attempt'):
            return hold('closed')
        _,head = api.memory._read(db,item.identity)
        api.memory._append(db,item.identity,head,'inner_project_end',token,
                           dict(state='cancelled',reason=reason))
        remember(api,db,token)
    return hold('cancelled',project=token)


def claim(api,db,item,head,p,reference,project):
    """Под блокировкой сверяем цель и право начать одну попытку."""
    index = Index(api.memory,db)
    origin = predecessor(index,item)
    if not origin or origin.active('inner_project_attempt'):
        if project or origin==item:
            return 'closed',head
        # Даже обрыв первой обычной тренировки виден после перезапуска.
        data = proposal(p,reference)
        head = api.memory._append(db,item.identity,head,'inner_project',digest(data),data)
        head = api.memory._append(db,item.identity,head,'inner_project_attempt',digest(p),
                                  dict(attempt=item.identity,project=digest(data)))
        return 'ready',head
    row = origin.active('inner_project')[0]
    if project and project!=row.term:
        return 'basis_changed',head
    matches = encode(row.data['goal'])==encode(p['goal']) and row.data['level']==p['level']
    ends = origin.active('inner_project_end')
    if ends:
        state = ends[0].data['state']
        if state in ('cancelled','abandoned') and (project or matches):
            return state,head
        return ('closed' if project else 'ready'),head
    if project:
        decision = p.get('decision',{})
        if (decision.get('action')!='continue' or decision.get('word')!=p['word']
                or decision.get('revision')!=origin.events[-1].number):
            return 'basis_changed',head
    elif row.data.get('outlook') or origin.active('inner_outlook_plan'):
        return 'review_required',head
    if project and (not matches or not available(index,row.data)):
        return 'basis_changed',head
    if matches and row.data['reference'] not in (None,reference):
        return 'reference_unverified',head
    # Явное новое занятие может заменить прежнюю цель. Автовозврат этого делать не может.
    owner = origin.identity
    old = head if owner==item.identity else api.memory._read(db,owner)[1]
    if matches:
        end = api.memory._append(db,owner,old,'inner_project_attempt',digest(p),
                                 dict(attempt=item.identity,project=row.term))
    else:
        end = api.memory._append(db,owner,old,'inner_project_end',row.term,
                                 dict(state='replaced',attempt=item.identity,plan=digest(p)))
        remember(api,db,row.term)
    return 'ready',end if owner==item.identity else head


def status(api,token):
    if not label(token) or not api.memory.path.is_file():
        return hold('unknown_project')
    with api.memory.transaction() as db:
        index = Index(api.memory,db)
        item,row = entry(index,token)
        if not item:
            return hold('unknown_project')
        steps = history(item,token)
        info = dict(project=token,title=item.origin['title'],saved=row.data,when=row.when,
                    checks=steps,probe_spent=sum(x['result']['spent'] for x in steps if x['result']))
        ends = item.active('inner_project_end')
        if ends:
            end = ends[0].data
            return hold(end['state'],end=end,**info)
        started = item.active('inner_project_attempt')
        if not started:
            return hold('open',**info)
        end = dict(started[0].data,plan=started[0].term)
        intent = index.get(end['attempt']).active('inner_difficulty_intent')[0]
        if intent.term!=end['plan']:
            raise ValueError('wrong project intent')
        info['decision'] = intent.data['proposal'].get('decision')
        # Отсутствие квитанции оставляет исход неизвестным. Повторять шаг опасно.
        receipt = db.execute("SELECT episode FROM meanings WHERE kind='inner_difficulty_receipt' "
                             "AND term=?",(end['plan'],)).fetchone()
        if not receipt:
            return hold('unconfirmed',end=end,**info)
        result = index.get(receipt[0]).active('inner_difficulty_receipt')[0]
        if result.term!=end['plan'] or result.data['origin']!=end['attempt']:
            raise ValueError('wrong project receipt')
        skill = result.data['skill']
        return hold('completed' if skill else 'not_acquired',end=end,result=result.data,
                    valid=bool(skill and index.available(skill)),**info)


def review(api,token,outlook=None):
    """Найти ту же цель в текущих условиях, в том числе после посторонней задачи."""
    with api.memory.transaction() as db:
        index = Index(api.memory,db)
        origin,row = entry(index,token)
        if not origin or origin.active('inner_project_end'):
            return hold('closed'),None,None
        saved = row.data
        memory = read(index,token,verify=True)
        retained = memory['data']
        record = dict(bytes=memory['bytes'],fields=memory['fields'],missing=memory['missing'])
        age = time.time_ns()-row.when
        title = origin.origin['title']
        info = dict(project=token,title=title,source=origin.identity,goal=saved['goal'],
                    level=saved['level'],counts=saved['counts'],scope=saved['scope'],
                    reference=saved['reference'],elapsed_ns=age if age>=0 else None,retention=record)
        def block(reason):
            return hold(reason,**info),None,None

        if origin.active('inner_project_attempt'):
            return block('unconfirmed')
        if saved['version']!=VERSION or saved['policy']!=POLICY:
            return block('version_changed')
        e = db.execute("SELECT episode FROM meanings WHERE kind='inner_start' AND term=? "
                       "ORDER BY id DESC LIMIT 1",(term(title),)).fetchone()[0]
        item = index.get(e)
        if not index.basis(e) or not available(index,saved):
            return block('basis_changed')
        if predecessor(index,item)!=origin:
            return block('superseded')
        setup = item.active('inner_start')[0].data
        if (setup['scope']!=saved['scope']
                or setup['roots']!=origin.active('inner_start')[0].data['roots']):
            return block('changed')
        # Отдельная справка для отчёта. Прошлые измерения не меняют цену будущего.
        prior_spent = 0
        cursor = e
        while cursor:
            part = index.get(cursor)
            prior_spent += part.active('inner_result')[0].data['spent']
            cursor = part.active('inner_start')[0].data['previous']
    # Восстановить именно доступные тогда основания даже за границей окна поиска.
    opts = dict(limit=saved['limit'],budget=saved['budget'],window=saved['window'],
                stream=saved['stream'] if saved['stream_pinned'] else None,examples=saved['sources'][1:],
                start_limit=None if saved['inferred_start'] else saved['start_limit'])
    p = plan(api,e,Scope(**saved['scope']),**opts)
    if p['status']!='planned':
        return block(p['status'])
    if (p['level']!=saved['level'] or encode(p['goal'])!=encode(saved['goal'])
            or p['history']!=saved['history']):
        return block('choice_changed')
    decision = evaluate(api,p,origin,row,outlook,retained.get('evidence'))
    if decision['status']!='evaluated':
        return block(decision['status'])
    decision['prior_spent'] = prior_spent
    probes = origin.active('inner_outlook_plan')
    if probes:
        info['reference'] = probes[0].data['reference']
    word = decision['word']
    info.update(episode=e,word=word,counts=p['counts'],cost=decision['cost'],decision=decision,
                replanned=bool(word and word!=saved['word']),
                model_changed=p['model']!=saved['model'])
    return hold('ready',**info),item,(p,opts)


def select(api,scope=None,outlook=None):
    deferred = []
    for token in pending(api):
        report,item,work = review(api,token,outlook)
        if report['status']=='ready':
            if scope is not None and report['scope']!=asdict(scope):
                deferred.append(dict(report,status='changed'))
                continue
            return dict(report,deferred=deferred,spent=0),item,work
        if report['status']!='closed':
            deferred.append(report)
    status = 'waiting' if deferred else 'empty'
    if scope is not None and deferred and all(x['scope']!=asdict(scope) for x in deferred):
        status = 'changed'
    return hold(status,deferred=deferred,spent=0),None,None


def choose(api,outlook=None):
    return select(api,outlook=outlook)[0]


def resume(api,scope,read,reference,budget,outlook=None):
    if not callable(read) or type(budget) is not int or not 0<=budget<=8192:
        raise ValueError('invalid project slot')
    if type(scope) is not Scope:
        return hold('changed',spent=0)
    d,item,work = select(api,scope,outlook)
    if not work:
        return d
    roots = item.active('inner_start')[0].data['roots']
    if (binding(reference,read,roots)!='pending'
            or d['reference'] not in (None,reference.root)):
        return hold('reference_unverified',spent=0)
    p,opts = work
    # В текущий слот должно помещаться только выбранное действие.
    # Цена исходного плана может отличаться даже для той же самой цели.
    if d['cost']>budget:
        return hold('budget',needed=d['cost'],spent=0)
    decision = d['decision']
    if decision['action']!='continue':
        from inner_reconsider import run
        return run(api,scope,item,p,d,read,reference)
    p.update(decision=decision,budget=min(decision['remaining'],budget),cost=d['cost'])
    if p['word']!=d['word']:
        p['word'] = d['word']
        p['choice'] = 'learn' if decision['source'] else 'familiar'
        p['risk'] = None
        p['offers'].append(dict(p['offers'][p['selected']],word=d['word'],cost=d['cost'],
                                choice=p['choice'],source=decision['source'],risk=None))
        p['selected'] = len(p['offers'])-1
    result = attempt(api,d['episode'],scope,item,p,read,reference,opts,d['project'])
    return dict(result,project=d['project'],decision=decision)
