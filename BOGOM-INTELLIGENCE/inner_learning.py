# SPDX-License-Identifier: AGPL-3.0-only
"""Парное испытание нового способа учиться на двух сбрасываемых копиях."""
from dataclasses import replace

from information_memory import Scope
from inner_goals import binding
from inner_memory import hold, add, term
from inner_method import LIMIT, basis, context, design, history
from inner_model import Pause, forecast, learn, simulate
from inner_progress import Examination, grade
from inner_return import waiting
from inner_scene import current
from inner_skills import Index
from semantic_memory import digest, encode, key


def markers(domain,scope):
    return [digest([domain,k,key(scope[k])]) for k in ('event','subject')]


def ready(index,episode,domain,scope):
    if not current(index,episode):
        return 'superseded'
    last = history(index,domain)
    if last and not index.get(last).active('inner_result') and not index.get(last).active('inner_withdraw'):
        return 'unfinished'
    for tag in markers(domain,scope):
        if index.db.execute("SELECT 1 FROM meanings WHERE kind='inner_method_seen' "
                            "AND term=? LIMIT 1",(tag,)).fetchone():
            return 'seen_example'
    if any(index.get(episode).active(k) for k in (
            'inner_project','inner_project_attempt','inner_difficulty_intent',
            'inner_future_intent','inner_detour_pending','inner_request','inner_deferred')):
        return 'task_pending'


def plan(api,episode,scope,*,reference,budget=4096,practice=36,horizon=5,checks=24,value=None):
    """План без обращения к копии. Для старта нужен свободный учебный такт."""
    if type(scope) is not Scope:
        return hold('changed')
    if value is not None and (type(value) is not int or not 1<=value<=10**6):
        raise ValueError('invalid prediction value')
    if any(type(x) is not int or not lo<=x<=hi for x,lo,hi in (
            (budget,0,8192),(practice,1,512),(horizon,3,5),(checks,1,48))):
        raise ValueError('invalid comparison budget')
    row,setup,samples = api._load(episode,scope,current=True)
    if row['status']!='model':
        return hold(row['status'])
    if binding(reference,None,setup['roots'])!='pending':
        return hold('reference_unverified')
    if setup.get('groups'):
        return hold('unsupported_actions')
    if waiting(api,episode)[0]:
        return hold('task_pending')
    domain = context(setup,reference.root)
    with api.memory.transaction() as db:
        index = Index(api.memory,db)
        status = ready(index,episode,domain,setup['scope'])
        if status:
            return hold(status)
        if setup['previous'] and not index.available(episode):
            return hold('task_pending')
        skills = []
        item = index.get(episode)
        while item:
            if item.active('inner_skill'):
                if not index.available(item.identity):
                    return hold('basis_changed')
                data = item.active('inner_skill')[0].data
                if data['external']!='matched' or data['reference']!=reference.root:
                    return hold('reference_unverified')
                skills.append(item.identity)
            parent = item.active('inner_start')[0].data['previous']
            item = index.get(parent) if parent else None
        if len(skills)>LIMIT:
            return hold('history_limit')
        return design(index,episode,row,setup,samples,reference.root,skills,practice,horizon,checks,budget,value)


def claim(index,p,identity,head):
    """Взятие задания и закрепление двух расписаний в одной транзакции."""
    domain = p['domain']
    status = ready(index,p['episode'],domain,p['scope'])
    if status or history(index,domain)!=p['previous'] or not basis(index,p):
        return status or 'basis_changed',head
    put = index.memory._append
    head = put(index.db,identity,head,'inner_method_attempt',domain,p)
    for tag in markers(domain,p['scope']):
        head = put(index.db,identity,head,'inner_method_seen',tag,dict(source=p['episode']))
    return None,head


def decide(rows,extra=0,value=None):
    """Замена способа требует отсутствия потерь. Навыки проверяются отдельно."""
    def versus(a,b):
        return grade([dict(old=t[a],new=t[b]) for t in rows])
    normal = versus('before','ordinary')
    proposed = versus('before','changed')
    head = versus('ordinary','changed')
    difference = head['after']-head['before']
    net = None if value is None else difference*value-extra
    win = (proposed['gained'] and not proposed['lost'] and head['gained'] and not head['lost']
           and (net is None or net>0))
    # При отклонении изменения сохраняем обычную практику, если она
    # улучшила общий счёт на новых вопросах. Старые измеренные ветви
    # обязаны сохраниться целиком при любом выборе.
    selected = ('changed' if win else
                'ordinary' if normal['gained']>normal['lost'] else 'before')
    return dict(ordinary=normal,changed=proposed,comparison=head,selected=selected,
                extra=extra,net=net,difference=difference)


class Comparison(Examination):
    slot = 'learning'

    def __init__(self,proposal,reference,validate):
        super().__init__(proposal,reference)
        self.validate = validate
        self.chosen = None
        self.report.update(approved=False,branches={})

    def read(self,study,w,role,model,bank):
        prediction = forecast(model,w,bank)
        rows = study.collect(w,role,prediction)
        if encode(rows)!=encode(self.external(study,w)):
            raise Pause('reference_conflict')
        add(bank,w,rows)
        study.trials += 1
        study.pending = study.reason = None
        return rows

    def train(self,study,side):
        # Вторая ветвь не получает показаний или решений первой.
        p = self.report['proposal']
        bank = dict(study.samples)
        started = study.spent
        search = p['search'] if side=='changed' else 0
        attempts = []
        def observe(w,why):
            limit = p['practice'] if why=='practice' else p['branch']
            if study.spent-started+search+3*(len(w)+1)>limit:
                raise Pause('branch_limit')
            rows = self.read(study,w,side+'_'+why,study.current,bank)
            attempts.append((w,rows))
        for word in p[side]:
            observe(tuple(word),'practice')
        practice = study.spent-started
        version = learn(tuple(study.setup['actions']),bank,observe,lambda _:None,study.setup['depth'])
        self.report['branches'][side] = dict(practice=practice,search=search,spent=study.spent-started,
                                             model=digest(version['model']),prefixes=len(bank))
        return version,attempts

    def inspect(self,study):
        try:
            self.compare(study)
        except Pause as exc:
            if str(exc) not in ('branch_limit','length_limit','state_limit','no_holdout'):
                raise
            # В обеих ветвях данные отделены от исходной модели до полного зачёта.
            self.report['reason'] = str(exc)
            self.report['observed'] = False

    def compare(self,study):
        p = self.report['proposal']
        models = {'before':study.current}
        versions = {}
        attempts = {}
        for side in ('ordinary','changed'):
            versions[side],attempts[side] = self.train(study,side)
            models[side] = versions[side]['model']
        # Только для обнаружения противоречий. Эту таблицу не отдаём обучению.
        seen = dict(study.samples)
        for series in attempts.values():
            for word,rows in series:
                add(seen,word,rows)
        checks,omitted = [],[]
        for word in p['tests']:
            w = tuple(word)
            if w in seen:
                omitted.append(word)
                continue
            predictions = {k:list(simulate(m,w))[-1][1] for k,m in models.items()}
            checks.append(dict(actions=word,predictions=predictions))
        self.report['omitted'] = omitted
        study.record('inner_method_predictions',dict(tests=checks,omitted=omitted,
                                                     branches=self.report['branches']))
        if not checks:
            raise Pause('no_holdout')
        audit = study.spent
        answers = []
        for test in checks:
            observed = self.read(study,tuple(test['actions']),'exam',study.current,seen)
            correct = {k:encode(y)==encode(observed[-1]) for k,y in test['predictions'].items()}
            answers.append(dict(test,actual=observed[-1],**correct))
        for word in p['controls']:
            actual = self.read(study,tuple(word),'retention',study.current,seen)
            for m in models.values():
                if encode([y for _,y in simulate(m,word)])!=encode(actual):
                    raise Pause('retention_conflict')
        self.validate(study.identity)
        branches = self.report['branches']
        extra = branches['changed']['spent']+p['search']-branches['ordinary']['spent']
        self.report.update(rows=answers,score=decide(answers,extra,p['value']),audit=study.spent-audit,
                           retained=len(p['controls']),observed=True)
        selected = self.report['score']['selected']
        self.chosen = versions.get(selected)
        # Только прошедшая сравнение ветвь становится частью таблицы опыта.
        # Ни одна контрольная цель не входит в новые учебные наблюдения.
        for word,rows in attempts.get(selected,()):
            add(study.samples,word,rows)
            errors = [i for i,(_,y) in enumerate(simulate(study.current,word))
                      if encode(y)!=encode(rows[i])]
            study.record('inner_sample',dict(word=word,frames=rows,differences=errors))
            study.errors += bool(errors)
        self.report['approved'] = selected=='changed'

    def finish(self,study):
        """Зафиксировать именно оценённую версию, без нового сбора после экзамена."""
        from inner_model import mismatch
        if self.chosen is None:
            owner = study.memory.get(study.setup['previous'])
            previous = owner.active('inner_result')[0].data
            return dict(model=study.current,witnesses=previous['witnesses'],reused_model=True)
        expected = self.report['branches'][self.report['score']['selected']]
        model = self.chosen['model']
        if (digest(model)!=expected['model'] or len(study.samples)!=expected['prefixes']
                or mismatch(model,study.samples) is not None):
            raise ValueError('inconsistent learning branch')
        study.save(model)
        return self.chosen


def result(api,episode,scope):
    if type(scope) is not Scope:
        return hold('changed')
    row,_,_ = api._load(episode,scope)
    if row['status']!='model':
        return hold(row['status'],episode=episode)
    info = row.get('learning')
    if not info:
        return hold('no_comparison',episode=episode)
    p = info['proposal']
    with api.memory.transaction() as db:
        index = Index(api.memory,db)
        if not basis(index,p):
            return hold('basis_changed',episode=episode)
        latest = history(index,p['domain'])==episode
    return hold(info.get('reason','assessed'),episode=episode,learning=info,latest=latest,spent=row['spent'],
                ticks=row['spent']+p['search'],localised=False)


def run(api,episode,scope,read,*,reference=None,**options):
    if not callable(read):
        raise ValueError('missing observer')
    p = plan(api,episode,scope,reference=reference,**options)
    if p['status']!='planned':
        return dict(p,spent=0)
    row,setup,samples = api._load(episode,scope,current=True)
    if row['status']!='model' or digest(row['model'])!=p['before']:
        return hold('changed',spent=0)
    roots = tuple(setup['roots'])
    if binding(reference,read,roots)!='pending':
        return hold('reference_unverified',spent=0)

    # При появлении отзыва повторяем полный обход зависимостей до следующей покупки.
    cursor = [0]
    def valid(identity):
        with api.memory.transaction() as db:
            if (db.execute("SELECT episode FROM meanings WHERE kind='inner_start' "
                           "AND term=? ORDER BY id DESC LIMIT 1",(term(title),)).fetchone()!=(identity,)
                    or history(Index(api.memory,db),p['domain'])!=identity):
                raise Pause('basis_changed')
            if db.execute("SELECT 1 FROM meanings WHERE id>? AND kind IN "
                          "('inner_withdraw','inner_skill_withdraw') LIMIT 1",cursor).fetchone():
                index = Index(api.memory,db)
                item = index.get(identity)
                if item.active('inner_withdraw') or not index.basis(episode) or not basis(index,p):
                    raise Pause('basis_changed')
            cursor[0] = db.execute('SELECT max(id) FROM meanings').fetchone()[0]

    def guarded(observer):
        def check(q):
            valid(q.episode)
            return observer(q)
        return check
    title = api.memory.get(episode).origin['title']
    audit = Comparison(p,replace(reference,read=guarded(reference.read)),valid)
    out = api._run(title,scope,setup['actions'],guarded(read),roots,p['budget'],setup['depth'],
                   prior=(episode,row['model'],samples),audit=audit)
    if out['status']!='model':
        return hold(out['status'],episode=out['episode'],spent=out.get('spent',0))
    return dict(result(api,out['episode'],scope),spent=out['spent'])
