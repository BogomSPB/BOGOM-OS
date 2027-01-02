# SPDX-License-Identifier: AGPL-3.0-only
"""Выбор следующего опыта на сбрасываемой копии с учётом уже проверенных ветвей."""
from information_memory import Scope
from inner_goals import Audit
from inner_memory import hold, term
from inner_model import path, MAX_PATH
from semantic_memory import digest

VERSION = 'world-practice/1'


def price(word):
    return 2*(len(word)+1)


def claims(word):
    return {word[:n] for n in range(1,len(word)+1)}


def menu(model,samples):
    """Продолжить изученные начала. Подбор ограничен двенадцатью программами."""
    actions = model['actions']
    chosen = []
    for prefix in sorted(samples,key=lambda w:(len(w),w)):
        if len(prefix)>=MAX_PATH:
            continue
        for a in actions:
            word = prefix+(a,)
            if word in samples:
                continue
            # При свободном месте добавить проверку взаимодействия со следующим тактом.
            if len(word)<MAX_PATH and len(actions)>1:
                b = actions[(actions.index(a)+1)%len(actions)]
                word += (b,)
            if word not in chosen:
                chosen.append(word)
            if len(chosen)==12:
                return chosen
    return chosen


def schedule(programs,known,budget,paused=None,required=None):
    """Точное покрытие различных префиксов при данном меню и цене снимков."""
    start = [] if required is None else [required]
    cost = sum(map(price,start))
    if cost>budget:
        return hold('required_pending',needed=cost,spent=0)
    known = set(known)
    priority = claims(required)-known if required else set()
    rows = [(w,price(w),claims(w)-known-priority) for w in programs if w!=required]
    names = {p for _,_,missing in rows for p in missing}
    bits = {p:1<<i for i,p in enumerate(sorted(names))}
    options = [(w,c,sum(bits[x] for x in missing)) for w,c,missing in rows]
    best = forced = None

    def choose(i,used,covered,selection):
        nonlocal best,forced
        if used>budget:
            return
        if i==len(options):
            score = (bin(covered).count('1'),-used,-len(selection))
            if best is None or score>best[0]:
                best = (score,selection)
            if paused and (paused in selection or paused==required) and (forced is None or score>forced[0]):
                forced = (score,selection)
            return
        word,cost,mask = options[i]
        choose(i+1,used+cost,covered|mask,selection+[word])
        choose(i+1,used,covered,selection)

    choose(0,cost,0,[])
    score,order = best
    # Сохранить выгодную паузу при равном результате и цене.
    if forced and forced[0]==score and paused!=required:
        order = [paused]+[w for w in forced[1] if w!=paused]
    plan = start+order
    if required:
        why = 'required'
    elif not names:
        why = 'covered'
    elif not plan:
        why = 'budget'
    elif paused==plan[0]:
        why = 'resume'
    elif paused:
        why = 'switch'
    else:
        why = 'select'
    return hold('planned' if plan else why,choice=why,selected=[list(w) for w in plan],
                expected=score[0]+len(priority),cost=-score[1],remaining=len(names)-score[0],
                forced=None if forced is None else dict(expected=forced[0][0]+len(priority),
                                                         cost=-forced[0][1]),
                alternatives=[dict(word=list(w),cost=c,missing=len(left)) for w,c,left in rows])


def pending(api,identity):
    """Выгрузить незавершённое упражнение только по цепочке этого опыта."""
    while identity:
        item = api.memory.get(identity)
        r = item.active('inner_result')[0].data
        if 'practice' in r and r['practice']['proposal'].get('choice')!='forecast':
            info = r['practice']
            p = info['proposal']
            return p['programs'],info.get('pending'),p.get('menu_source','unknown')
        identity = item.active('inner_start')[0].data['previous']
    return None,None,None


def selection(proposal):
    """Кто ограничил выбор пробы. Старый журнал может не содержать происхождения меню."""
    if proposal.get('required') is not None:
        return 'required'
    if proposal.get('reason',{}).get('request'):
        return 'question'
    source = proposal.get('menu_source')
    return source if source in ('automatic','restricted') else 'unknown'


def history(api,episode,scope):
    """Учесть только состоявшиеся проверки целых ветвей, без приписывания им награды."""
    if type(scope) is not Scope:
        return hold('changed')
    result,setup,_ = api._load(episode,scope)
    if result['status']!='model':
        return hold(result['status'])
    records = []
    current = episode
    while current:
        item = api.memory.get(current)
        row = item.active('inner_result')[0].data
        start = item.active('inner_start')[0].data
        current = start['previous']
        check = (row.get('practice') or row.get('mission') or row.get('future_trial')
                 or row.get('difficulty_trial'))
        review = row.get('review')
        if not check or not review or not check.get('checked') or 'word' not in check:
            continue
        # Одна проверка может иметь два внутренних чтения и одно внешнее.
        # Привязка та же, поэтому всё это одна попытка на копии.
        role = check.get('kind')
        source,request = 'mission',check.get('returned')
        if 'difficulty_trial' in row:
            role,source = 'difficulty_trial','automatic'
        elif item.active('inner_difficulty_receipt'):
            role,source = 'difficulty_verification','automatic'
        elif 'future_trial' in row:
            role,source = 'future_trial','automatic'
        elif item.active('inner_future_receipt'):
            role,source = 'future_verification','automatic'
        if 'practice' in row:
            source = selection(check['proposal'])
            request = check['proposal'].get('reason',{}).get('request')
            role = 'required' if check['proposal']['required'] else 'practice'
            if check['proposal'].get('choice')=='forecast':
                role = 'study'
        groups = row.get('groups',{})
        ticks = [groups.get(a,a) for a in check['word']]
        records.append(dict(episode=row['episode'],role=role,selection=source,request=request,
                            topic=check['word'][0] if check['word'] else None,actions=ticks,roots=start['roots'],
                            prediction=review['forecast'][-1]['frame'],outcome=review['observed'][-1],
                            differences=review['differences'],external=check['external'],
                            reference=check.get('reference'),spent=row['spent']))
    records.reverse()
    counts = {}
    sources = {}
    for r in records:
        sources[r['selection']] = sources.get(r['selection'],0)+1
        token = digest(r['actions'])
        row = counts.setdefault(token,dict(actions=r['actions'],attempts=0,first=r['episode'],
                                           first_match=None,matched=0,external_matches=0))
        r['repeated'] = row['attempts']>0
        row['attempts'] += 1
        if not r['differences']:
            row['matched'] += 1
            row['first_match'] = row['first_match'] or r['episode']
        row['external_matches'] += int(r['external']=='matched')
    title = api.memory.get(episode).origin['title']
    head = api.memory.find(term(title),'inner_start',limit=1)
    return hold('history',episode=episode,latest=bool(head and head[0].identity==episode),
                scope=setup['scope'],records=records,programs=list(counts.values()),
                attempts=len(records),events=int(bool(records)),selections=sources,utility=None,localised=False)


def prepare(api,episode,scope,*,programs=None,budget=128,required=None):
    if type(budget) is not int or not 0<=budget<=8192:
        raise ValueError('invalid practice budget')
    if type(scope) is not Scope:
        return hold('changed')
    r,setup,samples = api._load(episode,scope,current=True)
    if r['status']!='model':
        return hold(r['status'])
    mission = r.get('mission')
    if mission and (mission['kind']!='verification' or not mission['observed']
                    or mission['external'] not in ('not_requested','matched')):
        return hold('task_pending')
    model = r['model']
    paused = None
    source = 'restricted'
    if programs is None:
        programs,paused,source = pending(api,episode)
        if programs is None:
            programs = menu(model,samples)
            paused = None
            source = 'automatic'
    if type(programs) not in (tuple,list) or len(programs)>12:
        raise ValueError('invalid practice menu')
    def word(w):
        result = path(model['actions'],w)
        if not result:
            raise ValueError('empty practice')
        return result
    options = [word(w) for w in programs]
    if len(set(options))!=len(options):
        raise ValueError('duplicate practice')
    urgent = None if required is None else word(required)
    at = word(paused) if paused else None
    plan = schedule(options,samples,budget,at,urgent)
    plan.update(version=VERSION,episode=episode,scope=setup['scope'],model=digest(model),
                budget=budget,programs=[list(w) for w in options],paused=paused,menu_source=source,
                required=None if not urgent else list(urgent),observed=False,localised=False)
    return plan


class Practice(Audit):
    slot = 'practice'

    def __init__(self,plan):
        first = plan['selected'][0]
        super().__init__(plan,[tuple(first)],None)
        rest = plan['selected'][1:]
        resume = plan['paused'] if plan['required'] and plan['paused']!=first else None
        self.report.update(word=first,pending=resume or (rest[0] if rest else None))


def run(api,episode,scope,read,**options):
    if 'reference' in options:
        if 'programs' in options or 'required' in options:
            return hold('restricted_practice',spent=0)
        from inner_learning import run as compare
        return compare(api,episode,scope,read,**options)
    plan = prepare(api,episode,scope,**options)
    return commit(api,episode,scope,read,plan,Practice)


def commit(api,episode,scope,read,plan,audit_type):
    if plan['status']!='planned':
        return dict(plan,spent=0)
    now,setup,samples = api._load(episode,scope,current=True)
    if now['status']!='model' or digest(now['model'])!=plan['model']:
        return hold('changed',spent=0)
    before = len(samples)
    audit = audit_type(plan)
    own = api.memory.get(episode)
    new = api._run(own.origin['title'],scope,setup['actions'],read,tuple(setup['roots']),
                   plan['budget'],setup['depth'],prior=(episode,now['model'],samples),audit=audit)
    report = new.get('practice',{})
    status = new['status']
    if status=='model':
        status = 'revised' if report['refuted'] else 'checked'
    return hold(status,episode=new['episode'],proposal=plan,practice=report,spent=new.get('spent',0),
                acquired=new.get('prefixes',before)-before,localised=False)
