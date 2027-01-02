# SPDX-License-Identifier: AGPL-3.0-only
"""Зафиксировать отказ либо измерить ценное различие перед взятием цели."""
from dataclasses import asdict
from secrets import token_hex

from inner_investment import available
from inner_history import remember
from inner_memory import Probe, accept, hold
from inner_model import Pause
from inner_outlook import compatible, options, scenarios
from inner_request import snapshot
from inner_skills import Index
from semantic_memory import digest, encode


def current(api,db,scope,item,origin,p):
    status,now,_ = snapshot(api,db,item.identity,scope)
    if not now:
        return status
    if origin.active('inner_project_end'):
        return 'closed'
    index = Index(api.memory,db)
    if (now!=item or origin.active('inner_project_attempt') or not available(index,p)
            or not available(index,origin.active('inner_project')[0].data)):
        return 'basis_changed'
    return 'ready'


def run(api,scope,item,p,d,read,reference):
    """На момент записи сверяем и эпизод цели, и текущую версию копии."""
    token = d['project']
    owner = d['source']
    decision = d['decision']
    stop = decision['action']=='stop'
    setup = item.active('inner_start')[0].data
    data = dict(episode=item.identity,model=p['model'],decision=decision,reference=reference.root)
    if not stop:
        try:
            menu = options(api,p)
        except Pause:
            return hold('basis_changed',project=token,spent=0)
        if digest(menu)!=decision['basis']:
            return hold('basis_changed',project=token,spent=0)
        word = tuple(decision['word'])
        groups = item.active('inner_result')[0].data.get('groups',{})
        mapping = tuple((k,tuple(v)) for k,v in groups.items() if k in word)
        requests = [Probe(item.identity,token_hex(16),scope,r,word,mapping)
                    for r in setup['roots']+[reference.root]]
        data.update(requests=[asdict(q) for q in requests])
    with api.memory.transaction(True) as db:
        origin,head = api.memory._read(db,owner)
        check = current(api,db,scope,item,origin,p)
        if check!='ready' or origin.events[-1].number!=decision['revision']:
            return hold('basis_changed',project=token,spent=0)
        if stop:
            data.update(state='abandoned',reason=decision['reason'])
            api.memory._append(db,owner,head,'inner_project_end',token,data)
            remember(api,db,token)
            return hold('abandoned',project=token,decision=decision,spent=0)
        head = api.memory._append(db,owner,head,'inner_outlook_plan',token,data)
        remember(api,db,token)
        recorded,_ = api.memory._read(db,owner)
        number = recorded.events[-1].number
        if owner==item.identity:
            item = recorded

    responses = []
    spent = 0
    frames = None
    status = 'matched'
    for i,q in enumerate(requests):
        if i:
            with api.memory.transaction() as db:
                origin,latest = api.memory._read(db,owner)
                if latest!=head or current(api,db,scope,item,origin,p)!='ready':
                    status = 'basis_changed'
                    break
        response = (read if i<2 else reference.read)(q)
        spent += len(word)+1
        validity = accept(q,response)
        raw = asdict(response) if response is not None else None
        responses.append(dict(status=validity,response=raw))
        # При обрыве во время следующего чтения видна длина полученного префикса.
        # Отдельный ответ никогда не заменяет квитанцию всей пробы.
        with api.memory.transaction(True) as db:
            origin,latest = api.memory._read(db,owner)
            if latest!=head or current(api,db,scope,item,origin,p)!='ready':
                status = 'basis_changed'
                break
            head = api.memory._append(db,owner,head,'inner_outlook_read',token,
                                      dict(plan=number,index=i,**responses[-1]))
            remember(api,db,token)
            if owner==item.identity:
                item = api.memory._read(db,owner)[0]
        if validity!='accepted':
            status = validity
            break
        if i and encode(raw['frames'])!=encode(frames):
            status = 'reference_conflict' if i==2 else 'disagreement'
            break
        frames = raw['frames']
    with api.memory.transaction(True) as db:
        origin,latest = api.memory._read(db,owner)
        if latest!=head or current(api,db,scope,item,origin,p)!='ready':
            status = 'basis_changed'
        receipt = dict(plan=number,status=status,spent=spent,responses=responses,
                       frames=frames if status=='matched' else None)
        if status=='matched':
            receipt['compatible'] = compatible(menu,scenarios(menu),list(word),frames,spent)
        api.memory._append(db,owner,latest,'inner_outlook_result',token,receipt)
        remember(api,db,token)
    return hold('probed' if status=='matched' else status,project=token,decision=decision,
                observed=status=='matched',spent=spent,episode=item.identity)
