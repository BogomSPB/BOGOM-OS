# SPDX-License-Identifier: AGPL-3.0-only
"""Многошаговое поручение, дополнительный опыт и возврат к исходной цели."""
from information_memory import Scope
from inner_memory import hold
from inner_goals import Audit, binding
from inner_joint import Survey, combinations_of
from inner_model import explore
from inner_route import task, route
from inner_skills import library, retain
from inner_strategy import advise
from semantic_memory import encode


def proposal(api,result,samples,spec,lessons,scope):
    out = route(result['model'],result.get('groups',{}),samples,spec,lessons,scope,
                episode=result['episode'])
    if out['status']=='no_plan':
        advise(api,result,samples,out,lessons)
    out.update(episode=result['episode'],observed=False,external='not_requested')
    return out


def preview(api,episode,scope,goal,options):
    if type(scope) is not Scope:
        return hold('changed')
    result,setup,samples = api._load(episode,scope,current=True)
    if result['status']!='model':
        return hold(result['status'],episode=episode)
    requested = options.pop('skills',None)
    lessons = library(api,requested)
    if lessons is None:
        return hold('skill_unavailable',episode=episode)
    spec = task(result['model'],result.get('groups',{}),goal,**options)
    spec['skills'] = None if requested is None else list(requested)
    plan = proposal(api,result,samples,spec,lessons,setup['scope'])
    if plan['status']=='no_plan' and requested is None and not setup['previous']:
        from inner_experience import remembered
        seed = remembered(api,episode,setup,samples,spec)
        if seed:
            plan['experience'] = dict(seed['experience'],alternative=dict(kind='no_plan'))
    return plan


class Check(Audit):
    slot = 'mission'

    def __init__(self,plan,word,reference,kind):
        super().__init__(plan,[word],reference)
        self.report.update(kind=kind,word=list(word))


def sequential(model,samples,plan):
    spec = plan['task']
    end = len(spec['after'])+spec['limit']
    for start in plan['origins']:
        origin = tuple(start)
        tail = explore(model,origin,end-len(origin),samples)
        if tail:
            return origin+tail
    return ()


def limits(read,budget,attempts):
    if (type(budget) is not int or not 0<=budget<=8192 or not callable(read)
            or type(attempts) is not int or not 1<=attempts<=8):
        raise ValueError('invalid task budget')


def solve(api,episode,scope,goal,read,reference,budget,attempts,options,previous=None,returning=None):
    limits(read,budget,attempts)
    log = []
    spent = tested = 0
    spec = None
    scan = True
    consulted = False
    requested = options.pop('skills',None)

    def stop(status,**details):
        return hold(status,episode=episode,attempts=log,spent=spent,joint_checks=tested,
                    localised=False,**details)

    if type(scope) is not Scope:
        return stop('changed')
    for _ in range(attempts):
        current,setup,samples = api._load(episode,scope,current=True)
        if current['status']!='model':
            return stop(current['status'])
        model,groups = current['model'],current.get('groups',{})
        roots = tuple(setup['roots'])
        # При продолжении прерванного поиска сохраняем только подсказки,
        # которые действительно определили порядок проб. Другой опыт
        # мог появиться или быть отозван за время перерыва.
        selected = requested
        if selected is None and previous:
            hints = previous['proposal'].get('suggestions',[])
            selected = list(dict.fromkeys(h['source'] for h in hints))
        lessons = library(api,selected)
        if lessons is None:
            return stop('skill_unavailable')
        if spec is None:
            spec = task(model,groups,goal,**options)
            requested = spec['skills'] = None if requested is None else list(requested)
        plan = proposal(api,current,samples,spec,lessons,setup['scope'])
        if returning and 'proposal' in returning and (
                plan['status']!='plan' or encode(plan)!=encode(returning['proposal'])):
            return stop('changed')
        if plan['status'] not in ('plan','no_plan'):
            return stop(plan['status'],proposal=plan)
        validity = binding(reference,read,roots)
        if validity not in ('not_requested','pending'):
            return stop('reference_unverified',external=validity)

        if plan['status']=='plan':
            branch = tuple(spec['after']+plan['actions'])
            needed = (2 if reference is None else 3)*(len(branch)+1)
            audit = Check(plan,branch,reference,'verification')
        else:
            menu = combinations_of(model['actions'],spec['simultaneous'],groups)
            remaining = spec['checks']-tested
            strategy = plan.get('strategy',{})
            question = strategy.get('question')
            if previous is not None:
                # Порядок начатого обхода закреплён до получения ответов.
                plan['suggestions'] = previous['proposal'].get('suggestions',[])
                plan['strategy'] = previous['proposal'].get('strategy',{})
            if (scan and menu and remaining>0 and question and previous is None and not consulted
                    and len(log)+1<attempts and question['worst']<=budget-spent):
                consulted = True
                needed = question['cost']
                audit = Check(plan,tuple(question['word']),None,'diagnostic')
            elif scan and menu and remaining>0 and plan['origins']:
                audit = Survey(plan,menu,remaining,previous)
                needed = previous['needed'] if previous else 2*(len(plan['origins'][0])+2)
                previous = None
            else:
                branch = sequential(model,samples,plan)
                needed = 2*(len(branch)+1)
                audit = Check(plan,branch,None,'exploration') if branch else None
            # До первого чтения уже известно, как поступили бы без возврата
            # к прежнему способу. Явный выбор навыков и готовый путь приоритетны.
            if (validity=='pending' and not log and attempts>1 and not returning
                    and requested is None and not setup['previous']):
                from inner_experience import remembered
                from inner_recovery import recover
                seed = remembered(api,episode,setup,samples,spec,budget=budget)
                if seed and seed['reference']==reference.root:
                    alternative = dict(kind='no_plan')
                    if audit:
                        alternative = dict(kind=audit.report['kind'],needed=needed)
                        if 'word' in audit.report:
                            alternative['word'] = audit.report['word']
                        if needed>budget:
                            alternative['kind'] = 'budget'
                    seed['experience']['alternative'] = alternative
                    answer = recover(api,episode,scope,read,reference,budget,seed)
                    return dict(answer,attempts=log,joint_checks=tested)
            if audit is None:
                return stop('no_plan',proposal=plan)
        if spent+needed>budget:
            return stop('budget',needed=needed,proposal=plan)
        audit.report['reference'] = None if reference is None else reference.root
        if returning:
            audit.report.update(returned=returning['request'],deferred_at=returning['source'])
        name = api.memory.get(episode).origin['title']
        new = api._run(name,scope,setup['actions'],read,roots,budget-spent,setup['depth'],
                       prior=(episode,model,samples),audit=audit)
        episode = new['episode']
        spent += new.get('spent',0)
        record = new.get('mission')
        if record:
            tested += len(record.get('tested',()))-record.get('reused',0)
            log.append(dict(episode=episode,**record))
        if new['status']!='model':
            return stop(new['status'])
        if record['kind']=='diagnostic':
            # Оплаченные кадры входят в обычную память. Следующая попытка
            # заново проверит все подсказки, в том числе при новом отклике.
            continue
        if record['kind']=='joint_search':
            if record.get('interrupted'):
                return stop('budget',needed=record['needed'])
            if record.get('limited'):
                return stop('attempt_limit',reason='joint_check_limit',needed=record['needed'])
            scan = bool(record['selected'] or record.get('refuted_prefix') is not None)
            continue
        if record['refuted']:
            if (record['kind']=='verification' and validity=='pending' and not returning
                    and requested is None and len(log)+2<=attempts and plan['actions']
                    and new.get('review')):
                from inner_detour import assess
                from inner_recovery import recover, refuted
                if assess(spec,new['review']['observed'])[0]=='miss':
                    answer = recover(api,episode,scope,read,reference,budget-spent,refuted(record))
                    return dict(answer,spent=spent+answer['spent'],attempts=log,joint_checks=tested)
            scan = True
            continue
        if record['kind']=='exploration':
            continue
        outside = record['external']
        if outside not in ('not_requested','matched'):
            return stop('reference_conflict' if outside=='conflict' else 'reference_unverified',
                        external=outside,observed=record['observed'])
        # Даже после совпадения всех кадров повторно проверяем, осталась ли
        # эта трасса решением исходной задачи в уточнённой версии.
        updated,_,history = api._load(episode,scope,current=True)
        if updated['status']!='model':
            return stop(updated['status'])
        revised = proposal(api,updated,history,spec,lessons,setup['scope'])
        if revised['status']!='plan' or encode(revised['actions'])!=encode(plan['actions']):
            continue
        if not retain(api,episode,scope,plan):
            return stop('basis_changed',observed=True,external=outside)
        return stop('verified_on_copy',proposal=plan,observed=True,external=outside,
                    skill=episode if plan['actions'] else None)
    return stop('attempt_limit')


def resume_task(api,episode,scope,read,reference,budget,attempts):
    limits(read,budget,attempts)
    if type(scope) is not Scope:
        return hold('changed')
    r,setup,_ = api._load(episode,scope,current=True)
    if r['status'] not in ('model','budget'):
        return hold(r['status'],episode=episode)
    if r.get('detour') or r.get('difficulty_trial',{}).get('hit') is False:
        return api.recover_task(episode,scope,read,reference=reference,budget=budget)
    record = r.get('mission')
    if record and record.get('proposal',{}).get('detour'):
        return hold('already_checked',episode=episode,spent=0)
    if not record:
        return hold('no_task',episode=episode)
    returning = None
    if 'returned' in record:
        if api.memory.get(episode).active('inner_returned'):
            return hold('already_checked',episode=episode,spent=0)
        returning = dict(request=record['returned'],source=record['deferred_at'])
    expected = record.get('reference')
    if expected is not None and (reference is None or getattr(reference,'root',None)!=expected):
        return hold('reference_unverified',episode=episode,external='missing_reference')
    valid = binding(reference,read,tuple(setup['roots']))
    if valid not in ('not_requested','pending'):
        return hold('reference_unverified',episode=episode,external=valid)
    spec = dict(record['proposal']['task'])
    if record.get('contrast'):
        return api.verify_subgoal(episode,scope,spec['goal'],read,reference=reference,budget=budget,
                                  after=spec['after'],limit=spec['limit'],preserve=spec['preserve'])
    if spec.get('skills') is not None and library(api,spec['skills']) is None:
        return hold('skill_unavailable',episode=episode,spent=0)
    spent = 0
    if r['status']=='budget':
        restored = api.resume(episode,scope,read,budget=budget)
        spent = restored.get('spent',0)
        episode = restored['episode']
        if restored['status']!='model':
            return hold(restored['status'],episode=episode,spent=spent)
    goal = spec.pop('goal')
    previous = record if record.get('interrupted') or (record.get('limited') and 'needed' in record) else None
    result = solve(api,episode,scope,goal,read,reference,budget-spent,attempts,spec,previous,returning)
    result['spent'] += spent
    result['relearning'] = spent
    return result
