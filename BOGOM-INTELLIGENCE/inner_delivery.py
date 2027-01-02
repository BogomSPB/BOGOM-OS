# SPDX-License-Identifier: AGPL-3.0-only
"""Короткие проверки с отдельной квитанцией результата. Состояние мира не заменяется."""
from dataclasses import asdict
from secrets import token_hex

from inner_composition import matches
from inner_future import verify_cost
from inner_history import remember
from inner_initiative import START, END, VERSION, pending
from inner_memory import accept, add, hold, Probe, Trace
from inner_model import Pause
from inner_request import snapshot
from inner_scene import current
from inner_skills import Index
from semantic_memory import digest, encode


def supported(api,db,proposal):
    index = Index(api.memory,db)
    return (proposal['version']==VERSION and
            all(current(index,i) for i in proposal['sources']))


def begin(api,item,scope,p):
    with api.memory.transaction(True) as db:
        status,now,head = snapshot(api,db,p['episode'],scope)
        if not now:
            return hold(status,spent=0)
        if item!=now or not supported(api,db,p):
            return hold('basis_changed',spent=0)
        token = digest([VERSION,head,p])
        api.memory._append(db,p['episode'],head,START,token,p)
        remember(api,db,token)
        return dict(status='started',operation=token)


def log(api,scope,p,token,kind,data):
    """Каждая следующая покупка сверяет очередь и основания с началом опыта."""
    with api.memory.transaction(True) as db:
        item,head = api.memory._read(db,p['episode'])
        start = pending(item)
        if not start or start.term!=token:
            if kind==END:
                data.update(status='interrupted',verified=False,word=None,frame=None,on_time=False)
            return 'interrupted'
        status = None
        if not supported(api,db,p):
            status = 'basis_changed'
        elif any(e.number>start.number and e.kind not in ('inner_initiative_plan','inner_initiative_read')
                 for e in item.events):
            status = 'interrupted'
        if kind==END and status:
            data.update(status=status,verified=False,word=None,frame=None,on_time=False)
        if not status or kind!='inner_initiative_plan':
            api.memory._append(db,p['episode'],head,kind,token,data)
            remember(api,db,token)
        return status


def abandon(api,episode,scope,token):
    """Освободить незавершённое окно после остановки процесса. Повтора покупок нет."""
    with api.memory.transaction(True) as db:
        status,item,head = snapshot(api,db,episode,scope)
        if not item:
            return hold(status)
        start = pending(item)
        if not start or start.term!=token:
            return hold('not_pending')
        p = start.data
        # При обрыве между вызовом и записью считаем всю заказанную работу оплаченной.
        cost = sum(e.data['cost'] for e in item.active('inner_initiative_plan') if e.term==token)
        data = dict(phase=p['phase'],now=p['now'],finished=p['now']+cost,spent=cost,
                    request=p.get('request'),status='interrupted',verified=False,word=None,
                    stream=p.get('stream'),goal=p.get('goal'),upper_bound=True)
        api.memory._append(db,episode,head,END,token,data)
        remember(api,db,token)
    return hold('interrupted',spent=cost,upper_bound=True)


def review(item,p,report,observed):
    """Сравниваем с ожиданием только по свежим оплаченным результатам этой просьбы."""
    if p['prepared']:
        old = next(e.data for e in item.active(END) if e.term==p['prepared'])
        word = tuple(old['word'])
        if word in observed:
            report['recheck'] = ('same' if encode(observed[word])==encode(old['frame']) else 'different')
    if p['recalled']:
        origin = p['recalled']['operation']
        prior = next(e.data for e in item.active(END) if e.term==origin)
        used = {tuple(r['word']) for r in p['recalled']['evidence']}
        compared = [encode(observed[w])==encode(r['frame']) for r in prior['observations']
                    for w in [tuple(r['word'])] if w in used and w in observed]
        if compared:
            report['recheck'] = 'same' if all(compared) else 'different'
    ticks = 0
    for path in p['baseline']:
        w = tuple(path)
        if w not in observed:
            return
        ticks += verify_cost(w)
        if matches(p['goal'],observed[w]):
            report.update(baseline_spent=ticks,saved=ticks-report['spent'])
            return


def run(api,item,scope,p,read,reference):
    free = p['phase']=='free'
    ref = reference.root if not free or p['word'] else None
    p = dict(p,reference=ref)
    episode = p['episode']
    row,setup,samples = api._load(episode,scope,current=True)
    if row['status']!='model':
        return hold(row['status'],spent=0)
    lock = begin(api,item,scope,p)
    if lock['status']!='started':
        return lock
    token = lock['operation']
    roots = setup['roots']
    report = dict(phase=p['phase'],version=VERSION,model=p['model'],limit=p['limit'],
                  sources=p['sources'],stream=p['stream'],now=p['now'],spent=0,reference=ref,
                  verified=False,word=None,frame=None,localised=False)
    if free:
        report.update(choice=p['choice'],reason=p['reason'],expires=p['expires'])
    else:
        report.update(goal=p['goal'],request=p['request'],changed=p['changed'],
                      observations=[],recalled=p['recalled'],
                      recheck='unknown',baseline_spent=None,saved=None,
                      prepared=p['prepared'],preparation=p['preparation'],deadline=p['deadline'])
    budget = p['free']-p['reserve'] if free else p['budget']

    def record(kind,data):
        stopped = log(api,scope,p,token,kind,data)
        if stopped:
            raise Pause(stopped)

    def verify(word):
        if report['spent']+verify_cost(word)>budget:
            raise Pause('budget')
        observations = []
        for root in [*roots,ref]:
            q = Probe(episode,token_hex(16),scope,root,word)
            price = len(word)+1
            record('inner_initiative_plan',dict(probe=asdict(q),cost=price))
            report['spent'] += price
            response = (reference.read if root==ref else read)(q)
            verdict = accept(q,response)
            raw = asdict(response) if type(response) is Trace else None
            record('inner_initiative_read',dict(response=raw,status=verdict))
            if verdict!='accepted':
                raise Pause(verdict)
            observations.append(raw['frames'])
            if len(observations)>1 and encode(observations[-1])!=encode(observations[0]):
                raise Pause('reference_conflict' if root==ref else 'disagreement')
        add(samples,word,observations[0])
        return observations[0][-1]

    try:
        if free:
            report.update(status='wait')
            if p['word']:
                frame = verify(tuple(p['word']))
                report.update(status='prepared',word=p['word'],frame=frame)
        else:
            report.update(status='unmet' if p['order'] else 'no_route')
            observed = {}
            for w in p['order']:
                frame = verify(tuple(w))
                observed[tuple(w)] = frame
                # Только после сверки всей последовательности и проверки схемы.
                report['observations'].append(dict(word=list(w),frame=frame,at=p['now']+report['spent']))
                if matches(p['goal'],frame):
                    report.update(status='verified_on_copy',word=w,frame=frame,verified=True)
                    review(item,p,report,observed)
                    break
    except Pause as e:
        report.update(status=str(e))
    except BaseException:
        report.update(status='interrupted')
        raise
    finally:
        report.update(finished=p['now']+report['spent'])
        if not free:
            report.update(on_time=report['verified'] and report['spent']<=p['deadline'])
        log(api,scope,p,token,END,report)
    return dict(report,episode=episode,operation=token,executable=False)
