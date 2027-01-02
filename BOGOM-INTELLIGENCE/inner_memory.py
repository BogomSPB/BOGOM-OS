# SPDX-License-Identifier: AGPL-3.0-only
"""Прогноз ветви до наблюдения. Память версий и отзыв их оснований."""
from dataclasses import asdict, dataclass
from secrets import token_hex

from information_memory import Scope
from information_search import label
from semantic_memory import digest, encode, key
import inner_model as engine

VERSION = 'inner-world/1'


@dataclass(frozen=True)
class Probe:
    episode: str
    ticket: str
    scope: Scope
    root: str
    actions: tuple
    groups: tuple = ()

    @property
    def ticks(self):
        """Одиночный такт — строка, совместный — кортеж одновременных воздействий."""
        mapping = dict(self.groups)
        return tuple(mapping.get(a,a) for a in self.actions)


@dataclass(frozen=True)
class Trace:
    ticket: str
    scope: Scope
    root: str
    applied: tuple
    frames: tuple
    reset: bool = False
    linked: bool = False
    at_outcome: bool = False
    same_path: bool = False


def term(name):
    if not label(name) or not key(name):
        raise ValueError('missing world name')
    return digest([VERSION,key(name)])


def hold(status,**details):
    return dict(status=status,executable=False,**details)


def accept(q,r):
    if r is None:
        return 'unavailable'
    if type(r) is not Trace or type(r.scope) is not Scope:
        raise ValueError('expected a bound trace')
    if r.ticket!=q.ticket or r.root!=q.root:
        return 'wrong_request'
    if r.scope!=q.scope:
        return 'changed'
    if r.applied!=q.ticks:
        return 'wrong_action'
    if r.reset is not True:
        return 'no_reset'
    if r.linked is not True:
        return 'unbound'
    if r.at_outcome is not True:
        return 'proxy'
    if r.same_path is not True:
        return 'path_unverified'
    if type(r.frames) is not tuple or len(r.frames)!=len(q.actions)+1:
        return 'incomplete'
    for raw in r.frames:
        engine.frame(raw)
    return 'accepted'


def add(samples,word,frames):
    change = {}
    basis = samples.get((),frames[0])
    for i,raw in enumerate(frames):
        prefix = tuple(word[:i])
        if set(raw)!=set(basis) or any(type(raw[k])!=type(v) for k,v in basis.items()):
            raise engine.Pause('schema_changed')
        if prefix in samples and encode(samples[prefix])!=encode(raw):
            raise engine.Pause('inconsistent')
        change[prefix] = engine.frame(raw)
    samples.update(change)


class Experiment:
    def __init__(self,memory,identity,setup,head,read,samples,prior):
        self.memory,self.identity,self.setup,self.head = memory,identity,setup,head
        self.read,self.samples,self.current = read,samples,prior
        self.spent = self.trials = self.errors = 0
        self.pending = self.reason = self.review = None

    def record(self,kind,data):
        with self.memory.transaction(True) as db:
            last = db.execute('SELECT checksum FROM meanings WHERE episode=? ORDER BY id DESC LIMIT 1',
                              (self.identity,)).fetchone()
            if not last or last[0]!=self.head:
                raise ValueError('changed experiment')
            self.head = self.memory._append(db,self.identity,self.head,kind,VERSION,data)

    def save(self,model):
        if encode(model)!=encode(self.current):
            self.record('inner_candidate',model)
        self.current = model

    def probe(self,word,root,groups=None):
        if groups is None:
            groups = self.setup.get('groups',{})
        mapping = tuple((k,tuple(v)) for k,v in groups.items() if k in word)
        return Probe(self.identity,token_hex(16),Scope(**self.setup['scope']),root,word,mapping)

    def collect(self,w,why,planned,groups=None):
        self.pending = list(w)
        self.reason = why
        price = len(w)+1
        if self.spent+2*price>self.setup['budget']:
            raise engine.Pause('budget')
        batch = [self.probe(w,r,groups) for r in self.setup['roots']]
        goal = self.setup['goal']
        aim = why
        if why=='review' and goal is not None:
            matched = all(encode(planned[-1]['frame'].get(k))==encode(v) for k,v in goal.items())
            aim = 'target' if matched else 'explore'
        self.record('inner_plan',dict(requests=[asdict(q) for q in batch],reason=why,
                                       aim=aim,forecast=planned,cost=2*price))
        observations = []
        for q in batch:
            response = self.read(q)
            self.spent += price
            status = accept(q,response)
            raw = asdict(response) if response is not None else None
            self.record('inner_reading',dict(response=raw,status=status))
            if status!='accepted':
                raise engine.Pause(status)
            # Первый ответ копируем до вызова второго наблюдателя.
            observations.append(raw['frames'])
        a,b = observations
        if encode(a)!=encode(b):
            raise engine.Pause('disagreement')
        return a

    def observe(self,w,why):
        planned = engine.forecast(self.current,w,self.samples) if self.current else None
        a = self.collect(w,why,planned)
        errors = [] if not planned else [i for i,p in enumerate(planned)
                                         if encode(p['frame'])!=encode(a[i])]
        if why=='review':
            self.review = dict(forecast=planned,observed=a,differences=errors)
        add(self.samples,w,a)
        self.record('inner_sample',dict(word=w,frames=a,differences=errors))
        self.trials += 1
        self.errors += bool(errors)
        self.pending = self.reason = None

    def run(self,word,audit=None):
        try:
            if audit is not None:
                audit.inspect(self)
            if word is not None:
                self.observe(word,'review')
            # Упражнение или диагностический вопрос с полностью ожидаемым ответом
            # не меняют алфавит и глубину. Прежняя модель уже прошла их проверки.
            if getattr(audit,'slot',None)=='learning':
                result = audit.finish(self)
            elif (audit is not None and self.current and audit.report.get('observed')
                    and (getattr(audit,'slot',None) in ('practice','progress','topic','resource',
                                                        'future_trial','future_review','difficulty_trial')
                         or audit.report.get('kind')=='diagnostic' or audit.report.get('contrast'))
                    and engine.mismatch(self.current,self.samples) is None):
                last = self.memory.get(self.setup['previous']).active('inner_result')[0].data
                result = dict(model=self.current,witnesses=last['witnesses'],reused_model=True)
            else:
                result = engine.learn(tuple(self.setup['actions']),self.samples,self.observe,
                                      self.save,self.setup['depth'])
            result.update(status='model')
        except engine.Pause as exc:
            result = hold(str(exc),pending=self.pending,reason=self.reason)
        if audit is not None:
            result[getattr(audit,'slot','assessment')] = audit.report
        elif 'pending_task' in self.setup:
            result['mission'] = self.setup['pending_task']
        if self.setup.get('groups'):
            result['groups'] = self.setup['groups']
            result['actions'] = self.setup['actions']
        result.update(episode=self.identity,executable=False,spent=self.spent,trials=self.trials,
                      misses=self.errors,review=self.review,prefixes=len(self.samples))
        self.record('inner_result',result)
        detour = result.get('detour')
        if (detour and result['status'] in ('model','budget')
                and detour['phase'] in ('paused','found')):
            self.record('inner_detour_pending',dict(reason=detour['phase']))


class InnerWorlds:
    """Каждый запрос к наблюдателю относится к восстановленной виртуальной копии."""
    def __init__(self,memory,*,case_bytes=None):
        from inner_retention import DEFAULT, limit
        self.case_bytes = limit(DEFAULT if case_bytes is None else case_bytes)
        self.memory = memory
        # На старте только ссылки. Ни показаний, ни права на новую попытку в них нет.
        from inner_projects import pending
        self.recovered_projects = pending(self)

    def _load(self,identity,scope=None,*,current=False):
        samples,chain = {},[]
        item = self.memory.get(identity)
        if not item or item.origin['source']['kind']!='inner_world':
            raise ValueError('unknown world')
        def reject(status):
            return hold(status,episode=identity),None,{}
        if current:
            last = self.memory.find(term(item.origin['title']),'inner_start',limit=1)
            if not last or last[0].identity!=identity:
                return reject('superseded')
        while True:
            if not item or not item.active('inner_start') or not item.active('inner_result'):
                return reject('unfinished')
            if item.active('inner_withdraw'):
                return reject('withdrawn')
            setup = item.active('inner_start')[0].data
            if setup['version']!=VERSION or (scope is not None and
                    (type(scope) is not Scope or setup['scope']!=asdict(scope))):
                return reject('changed')
            chain.append(item)
            previous = setup['previous']
            if not previous:
                break
            if previous!=item.origin['parent'] or len(chain)>64:
                return reject('history_limit')
            item = self.memory.get(previous)
        for part in reversed(chain):
            for e in part.active('inner_sample'):
                add(samples,e.data['word'],e.data['frames'])
        latest = chain[0]
        result = latest.active('inner_result')[0].data
        if result['prefixes']!=len(samples) or ('model' in result and
                                               engine.mismatch(result['model'],samples) is not None):
            raise ValueError('inconsistent replay')
        setup = latest.active('inner_start')[0].data
        if result.get('groups'):
            # Новая операция могла появиться после начала серии.
            setup = dict(setup,groups=result['groups'],actions=result['actions'])
        return result,setup,samples

    def _run(self,name,scope,actions,read,roots,budget,depth,*,parent=None,prior=None,
             word=None,goal=None,audit=None):
        tag = term(name)
        actions = engine.alphabet(actions)
        if (type(scope) is not Scope or not callable(read) or type(roots) is not tuple
                or len(roots)!=2 or not all(label(s) for s in roots)
                or type(budget) is not int or not 0<=budget<=8192
                or type(depth) is not int or not 0<=depth<=3):
            raise ValueError('invalid experiment')
        if key(roots[0])==key(roots[1]):
            return hold('shared_source')
        previous,model,samples = prior or (None,None,{})
        setup = dict(version=VERSION,scope=asdict(scope),actions=actions,roots=roots,
                     budget=budget,depth=depth,previous=previous,goal=goal)
        if previous:
            earlier = self.memory.get(previous).active('inner_result')[0].data
            inherited = earlier.get('groups')
            if inherited:
                setup['groups'] = inherited
            if earlier['status']=='budget' and 'mission' in earlier and audit is None:
                task = earlier['mission']
                setup['pending_task'] = dict(kind='relearning',proposal=task['proposal'],
                                             reference=task.get('reference'),observed=False,
                                             localised=False,executable=False)
                if 'returned' in task:
                    setup['pending_task'].update(returned=task['returned'],deferred_at=task['deferred_at'])
        identity = self.memory.remember(dict(kind='inner_world',run=token_hex(16)),
                                        name,parent=previous or parent)
        with self.memory.transaction(True) as db:
            if getattr(audit,'recovery_seed',None):
                from inner_recovery import supported
                from inner_scene import current
                from inner_skills import Index
                index = Index(self.memory,db)
                if not current(index,previous) or not supported(index,audit.recovery_seed):
                    return hold('basis_changed',episode=previous,spent=0)
            _,head = self.memory._read(db,identity)
            if getattr(audit,'slot',None)=='learning':
                from inner_learning import claim
                from inner_skills import Index
                status,head = claim(Index(self.memory,db),audit.report['proposal'],identity,head)
                if status:
                    return hold(status,episode=previous,spent=0)
            head = self.memory._append(db,identity,head,'inner_start',tag,setup)
        study = Experiment(self.memory,identity,setup,head,read,samples,model)
        study.run(word,audit)
        result = self._load(identity,scope,current=True)[0]
        if getattr(audit,'slot',None)=='learning':
            result.setdefault('spent',study.spent)
        return result

    def learn(self,name,scope,actions,read,*,roots,budget=1024,depth=1):
        return self._run(name,scope,actions,read,roots,budget,depth)

    def plan_task(self,episode,scope,goal,**options):
        """Построить весь маршрут и найти необходимые промежуточные состояния."""
        from inner_task import preview
        return preview(self,episode,scope,goal,options)

    def plan_subgoal(self,episode,scope,goal,*,after=(),limit=12,preserve=None):
        """Найти промежуточное условие без подсказок из банка навыков."""
        from inner_checkpoint import plan
        return plan(self,episode,scope,goal,after,limit,preserve)

    def verify_subgoal(self,episode,scope,goal,read,*,after=(),limit=12,preserve=None,
                       reference=None,budget=4096):
        """Проверить подготовку, контроль и исходный результат только на копиях."""
        from inner_checkpoint import verify
        return verify(self,episode,scope,goal,after,limit,preserve,read,reference,budget)

    def subgoal_result(self,episode,scope):
        """Перечитать проверку с контролем области и отзыва оснований."""
        from inner_checkpoint import result
        return result(self,episode,scope)

    def revalue_skill(self,episode,scope,values,**options):
        """Пересчитать выбор по ценности исходов без нового исполнения."""
        from inner_value import revalue
        return revalue(self,episode,scope,values,**options)

    def plan_resource(self,episode,scope,**options):
        """Прямой ход, альтернативные подготовки и их предсказанные последствия."""
        from inner_resource import prepare
        return prepare(self,episode,scope,**options)

    def verify_resource(self,episode,scope,read,**options):
        """Сопоставить достигнутый эффект, показание и очки на отдельных копиях."""
        from inner_resource import verify
        return verify(self,episode,scope,read,**options)

    def resource_result(self,episode,scope):
        """Прочитать прежнее сравнение с проверкой его оснований."""
        from inner_resource import last
        return last(self,episode,scope)

    def plan_practice(self,episode,scope,**options):
        """Пересчитать свободное упражнение без запуска и изменения памяти."""
        if 'reference' in options:
            if 'programs' in options or 'required' in options:
                return hold('restricted_practice')
            return self.plan_learning(episode,scope,**options)
        from inner_practice import prepare
        return prepare(self,episode,scope,**options)

    def plan_learning(self,episode,scope,*,reference=None,**options):
        """Составить новое занятие и прямое сравнение до получения ответов."""
        from inner_learning import plan
        return plan(self,episode,scope,reference=reference,**options)

    def improve_learning(self,episode,scope,read,*,reference=None,**options):
        """Сравнить способы учиться на новых вопросах в виртуальных копиях."""
        from inner_learning import run
        return run(self,episode,scope,read,reference=reference,**options)

    def learning_result(self,episode,scope):
        """Оценка испытанной версии и доступность оснований после перезапуска."""
        from inner_learning import result
        return result(self,episode,scope)

    def plan_study(self,episode,scope,**options):
        """Найти проверку, различающую прогнозы будущих действий до поручения."""
        from inner_study import plan
        return plan(self,episode,scope,**options)

    def plan_future(self,episode,scope,**options):
        """Оценить свободное занятие до появления будущих запросов."""
        from inner_future import plan
        return plan(self,episode,scope,**options)

    def invest_future(self,episode,scope,read,*,reference=None,**options):
        """Проверить выбранное занятие только на восстановленных копиях."""
        from inner_investment import invest
        return invest(self,episode,scope,read,reference,**options)

    def assess_future(self,episode,scope,read,*,reference=None,budget=512):
        """Сравнить старую и новую модели на первых последующих запросах."""
        from inner_investment import assess
        return assess(self,episode,scope,read,reference,budget)

    def future_result(self,episode,scope):
        """Перечитать замысел и отдельно результат проверки пользы."""
        from inner_investment import result
        return result(self,episode,scope)

    def plan_initiative(self,episode,scope,**options):
        """Оценка свободного окна без наблюдений и изменений памяти."""
        from inner_initiative import plan
        return plan(self,episode,scope,**options)

    def take_initiative(self,episode,scope,read,*,reference=None,**options):
        """Одна обратимая проба на виртуальной копии либо ожидание."""
        from inner_initiative import take
        return take(self,episode,scope,read,reference,**options)

    def serve_request(self,episode,scope,request,read,**options):
        """Проверить адресованную просьбу на копии, включая сам конечный результат."""
        from inner_initiative import serve
        return serve(self,episode,scope,request,read,**options)

    def initiative_result(self,episode,scope):
        """Последнее окно или ответ на просьбу. Новых действий не запускает."""
        from inner_initiative import result
        return result(self,episode,scope)

    def interrupt_initiative(self,episode,scope,operation):
        """Закрыть незавершённое окно, сохраняя границу оплаченной работы."""
        from inner_delivery import abandon
        return abandon(self,episode,scope,operation)

    def plan_difficulty(self,episode,scope,**options):
        """Выбрать трудность и упражнение по подтверждённым решениям."""
        from inner_difficulty import plan
        return plan(self,episode,scope,**options)

    def train_difficulty(self,episode,scope,read,*,reference=None,**options):
        """Один добровольный опыт с повторной проверкой на текущей копии."""
        from inner_difficulty import train
        return train(self,episode,scope,read,reference,**options)

    def difficulty_history(self,episode,scope):
        """Выбранные и фактически подтверждённые уровни вместе с расходами."""
        from inner_difficulty import history
        return history(self,episode,scope)

    def start_project(self,episode,scope,*,outlook=None,**options):
        """Выбрать собственную цель до первого свободного занятия на копии."""
        from inner_projects import start
        return start(self,episode,scope,options,outlook=outlook)

    def next_project(self,*,outlook=None):
        """Самостоятельно найти продолжение во всём профиле без названия модели."""
        from inner_projects import choose
        return choose(self,outlook)

    def resume_project(self,scope,read,*,reference=None,budget=1024,outlook=None):
        """Один свободный слот. Привязку наблюдателей передают заново."""
        from inner_projects import resume
        return resume(self,scope,read,reference,budget,outlook)

    def cancel_project(self,project,reason):
        """Снять одну цель навсегда, сохранив её основания и прежние результаты."""
        from inner_projects import cancel
        return cancel(self,project,reason)

    def project_status(self,project):
        """Различать принятие к проверке и результат на копии."""
        from inner_projects import status
        return status(self,project)

    def case_history(self,token,question=None,*,archive=False):
        """Что удалось сохранить для продолжения цели или поручения на копии."""
        from inner_history import recall
        return recall(self,token,question,archive)

    def plan_session(self,episode,scope,**options):
        """Сравнить планы занятий в одном бюджете с учётом цены смены темы."""
        if 'free' in options:
            return self.plan_initiative(episode,scope,**options)
        from inner_schedule import plan
        return plan(self,episode,scope,**options)

    def predict_choice(self,episode,scope,source,**options):
        """Прогноз первого действия по другой сцене и отдельный расчёт по нынешней."""
        from inner_scene import forecast
        return forecast(self,episode,scope,source,**options)

    def choice_result(self,episode,scope):
        """Сопоставить предварительные прогнозы с первым свободным занятием."""
        from inner_scene import grade
        return grade(self,episode,scope)

    def bookmark_session(self,episode,scope,**options):
        """Сохранить текущий выбор перед перерывом, без новых наблюдений."""
        from inner_pause import bookmark
        return bookmark(self,episode,scope,**options)

    def review_pause(self,episode,scope):
        """Сравнить предыдущий выбор с новым при исходной цене и меню."""
        from inner_pause import review
        return review(self,episode,scope)

    def resume_session(self,episode,scope,read,**options):
        """На восстановленной копии заново сверить опыт и одну предложенную пробу."""
        from inner_pause import resume
        return resume(self,episode,scope,read,**options)

    def plan_topic(self,episode,scope,**options):
        """Найти одинаковое разбиение предметов по исходам разных программ."""
        from inner_topic import plan
        return plan(self,episode,scope,**options)

    def verify_topic(self,episode,scope,read,**options):
        """Проверить найденную связь на другом предмете и независимом канале."""
        from inner_topic import run
        return run(self,episode,scope,read,**options)

    def topic_result(self,episode,scope):
        """Сверить сохранность оснований последнего сравнения."""
        from inner_topic import last
        return last(self,episode,scope)

    def explain_session(self,episode,scope,**options):
        """Пересчитать выбор, изменяя только условия сравнения вариантов."""
        from inner_schedule import explain
        return explain(self,episode,scope,**options)

    def freeze_explanation(self,episode,scope,**options):
        """Заранее записать объяснение и прогноз для другой цены смены."""
        from inner_explanation import freeze
        return freeze(self,episode,scope,**options)

    def assess_explanation(self,episode,scope,base,free,detail):
        """Прочитать первые состоявшиеся проверки из трёх отдельных копий."""
        from inner_explanation import outcome
        return outcome(self,episode,scope,(base,free,detail))

    def explanation_result(self,episode,scope):
        from inner_explanation import outcome
        return outcome(self,episode,scope)

    def plan_reason(self,episode,scope,**options):
        """Найти различающую проверку двух объяснений на исходной копии."""
        from inner_reason import plan
        return plan(self,episode,scope,**options)

    def assess_reason(self,episode,scope,report,reference=None):
        """Сохранить первую проверку ранее записанного вопроса, в том числе отказ."""
        from inner_reason import outcome
        return outcome(self,episode,scope,report=report,reference=reference,save=True)

    def reason_result(self,episode,scope):
        """Прочитать прежнее различение с проверкой его оснований."""
        from inner_reason import outcome
        return outcome(self,episode,scope)

    def compare_choice(self,episode,scope,other,**options):
        """Разделить влияние предыдущей темы и прогнозов на выбор одной пробы."""
        from inner_criterion import compare
        return compare(self,episode,scope,other,**options)

    def price_choice(self,episode,scope,**options):
        """При какой доплате за повтор сменится тема ближайшего упражнения."""
        from inner_schedule import price_choice
        return price_choice(self,episode,scope,**options)

    def run_session(self,episode,scope,read,**options):
        """Пересчитывать план после каждой оплаченной проверки на копии."""
        if 'free' in options:
            return self.take_initiative(episode,scope,read,**options)
        from inner_schedule import run
        return run(self,episode,scope,read,**options)

    def study(self,episode,scope,read,**options):
        """Проверить выбранную ветвь на сбрасываемой копии."""
        from inner_study import run
        return run(self,episode,scope,read,**options)

    def assess_study(self,episode,scope,read,*,reference=None,budget=512):
        """Перепроверить занятие и сравнить исходный прогноз с новым на других ветвях."""
        from inner_progress import assess
        return assess(self,episode,scope,read,reference,budget)

    def practice(self,episode,scope,read,**options):
        """По явному запросу проверить одну ветвь на виртуальной копии."""
        from inner_practice import run
        return run(self,episode,scope,read,**options)

    def compare_skills(self,left,right):
        """Сопоставить результаты при переустановке, отдельно от права переноса."""
        from inner_strategy import compare
        return compare(self,left,right)

    def practice_history(self,episode,scope):
        """История отдельных проверок. Переигрывание одной записи не добавляет событий."""
        from inner_practice import history
        return history(self,episode,scope)

    def skill(self,episode):
        """История проверки и текущая доступность способа для планирования."""
        from inner_skills import recall
        return recall(self,episode)

    def withdraw_skill(self,episode,reason):
        """Отозвать навык у зависимых планов, сохранив сами наблюдения."""
        from inner_skills import withdraw
        return withdraw(self,episode,reason)

    def solve_task(self,episode,scope,goal,read,*,reference=None,budget=4096,attempts=4,**options):
        """Учиться и пересматривать многошаговый план только на виртуальной копии."""
        from inner_task import solve
        return solve(self,episode,scope,goal,read,reference,budget,attempts,options)

    def continue_task(self,episode,scope,read,*,reference=None,budget=4096,attempts=4):
        """Восстановить постановку из журнала, повторно проверить основания."""
        from inner_task import resume_task
        return resume_task(self,episode,scope,read,reference,budget,attempts)

    def recover_task(self,episode,scope,read,*,reference=None,budget=4096):
        """Получить условие из прежнего опыта и проверить замену способа на копии."""
        from inner_recovery import recover
        return recover(self,episode,scope,read,reference,budget)

    @property
    def pending_recoveries(self):
        """Актуальные незавершённые поиски, включая неудачный результат занятия."""
        from inner_recovery import pending
        return pending(self)

    def recovery_result(self,episode,scope):
        """Отличить найденное продолжение от заново проверенного навыка."""
        from inner_recovery import result
        return result(self,episode,scope)

    def defer_task(self,episode,scope,goal,**options):
        """Сохранить условие, для которого пока нет пути."""
        from inner_return import defer
        return defer(self,episode,scope,goal,**options)

    def plan_return(self,episode,scope,**options):
        """Пересчитать очередь на последней модели той же копии."""
        from inner_return import choose
        return choose(self,episode,scope,**options)

    def explain_priority(self,episode,scope,**options):
        """Сравнить вопросы поручения и занятия без изменения их порядка."""
        from inner_priority import explain
        return explain(self,episode,scope,**options)

    def plan_inquiry(self,episode,scope,**options):
        """Какое расхождение мешает ответу на отложенный вопрос."""
        from inner_inquiry import question
        return question(self,episode,scope,**options)

    def learn_for_tasks(self,episode,scope,read,**options):
        """Ограниченная серия на копии. Полный путь проверяется отдельно от вопроса."""
        from inner_inquiry import run
        return run(self,episode,scope,read,**options)

    def return_to_task(self,episode,scope,read,**options):
        """Одна новая проверка выбранного пути с приоритетом явного поручения."""
        from inner_return import run
        return run(self,episode,scope,read,**options)

    def record_request(self,episode,scope,goal,origin):
        """Сохранить отдельную просьбу без постановки цели."""
        from inner_request import record
        return record(self,episode,scope,goal,origin)

    def request_history(self,episode,scope):
        from inner_request import history
        return history(self,episode,scope)

    def review_request(self,episode,scope,request,*,actor=None,witness=None):
        """Сравнить свободный выбор с условием для подтверждённого адресата."""
        from inner_request import review
        return review(self,episode,scope,request,actor=actor,witness=witness)

    def withdraw_request(self,episode,scope,request,*,author,conversation):
        from inner_request import end
        if request is None:
            return hold('unknown_request')
        return end(self,episode,scope,author,conversation,request)

    def leave_conversation(self,episode,scope,participant,conversation):
        from inner_request import end
        return end(self,episode,scope,participant,conversation)

    def choose_goal(self,episode,scope,**options):
        """Сравнить подготовку с ожиданием без измерений и записи."""
        from inner_goals import propose
        return propose(self,episode,scope,**options)

    def verify_goal(self,episode,scope,read,*,reference=None,budget=1024,attempts=3,**options):
        """На восстановленных копиях проверить выбор цели и пересмотреть его при ошибке."""
        from inner_goals import verify
        return verify(self,episode,scope,read,reference,budget,attempts,options)

    def shape(self,identity,*,budget=6144):
        from inner_shape import study
        return study(self,identity,budget)

    def motion(self,identity,signals,*,step=0):
        """Привязать численный прогноз к сохранённому опыту виртуальной ячейки."""
        from semantic_grounding import world_record
        item = self.memory.get(identity)
        if not item or item.origin['source']['kind']!='world':
            raise ValueError('unknown spatial event')
        return engine.motion(world_record(self.memory.path.parent,item),signals,step)

    def recall(self,episode,scope=None):
        """Историческая версия. Нельзя использовать её вместо последней для новой ветви."""
        return self._load(episode,scope)[0]

    def latest(self,name,scope=None):
        items = self.memory.find(term(name),'inner_start',limit=1)
        return self._load(items[0].identity,scope,current=True)[0] if items else hold('unknown')

    def predict(self,episode,scope,actions):
        if type(scope) is not Scope:
            return hold('changed')
        r,_,samples = self._load(episode,scope,current=True)
        if r['status']!='model':
            return r
        steps = engine.forecast(r['model'],actions,samples)
        return hold('forecast',episode=episode,steps=steps)

    def plan(self,episode,scope,goal,*,after=(),limit=12):
        if type(scope) is not Scope:
            return hold('changed')
        r,_,samples = self._load(episode,scope,current=True)
        if r['status']!='model':
            return r
        model = r['model']
        start = engine.path(model['actions'],after)
        word = engine.route(model,goal,start,limit)
        if word is None:
            return hold('not_found',episode=episode,
                        probe=list(engine.explore(model,start,limit,samples)))
        return hold('plan',episode=episode,actions=list(word),
                    steps=engine.forecast(model,start+word,samples))

    def check(self,episode,scope,actions,read,*,budget=1024,goal=None):
        """Проверяем сразу всю ветвь. Непредсказанное различие уточняет модель."""
        if type(scope) is not Scope:
            return hold('changed')
        r,setup,samples = self._load(episode,scope,current=True)
        if r['status']!='model':
            return r
        word = engine.path(setup['actions'],actions)
        name = self.memory.get(episode).origin['title']
        return self._run(name,scope,setup['actions'],read,tuple(setup['roots']),budget,setup['depth'],
                         prior=(episode,r['model'],samples),word=word,
                         goal=None if goal is None else engine.frame(goal))

    def pursue(self,episode,scope,goal,read,*,after=(),limit=12,budget=1024,attempts=4):
        """Проверка выбранной ветви исключительно на копии. При уточнении модели
        новая попытка начинается с того же снимка и воспроизводит всю предысторию.
        """
        if (type(attempts) is not int or not 1<=attempts<=8 or
                type(budget) is not int or not 0<=budget<=8192):
            raise ValueError('invalid planning budget')
        goal = engine.frame(goal)
        log,spent = [],0
        status = 'attempt_limit'
        for _ in range(attempts):
            plan = self.plan(episode,scope,goal,after=after,limit=limit)
            exploratory = plan['status']=='not_found' and bool(plan['probe'])
            if plan['status']!='plan' and not exploratory:
                status = plan['status']
                break
            actions = plan['probe'] if exploratory else plan['actions']
            branch = tuple(after)+tuple(actions)
            if spent+2*(len(branch)+1)>budget:
                status = 'budget'
                break
            r = self.check(episode,scope,branch,read,budget=budget-spent,goal=goal)
            spent += r.get('spent',0)
            episode = r.get('episode',episode)
            log.append(dict(episode=episode,actions=actions,exploratory=exploratory,review=r.get('review')))
            if r['status']!='model':
                status = r['status']
                break
            if exploratory:
                # Новое наблюдение участвует в уточнении, но не заменяет
                # отдельный прогноз и проверку уже выбранного пути к цели.
                continue
            observed = r['review']['observed'][-1]
            if all(encode(observed[k])==encode(v) for k,v in goal.items()):
                status = 'verified_on_copy'
                break
        return hold(status,episode=episode,attempts=log,spent=spent)

    def resume(self,episode,scope,read,*,budget=1024):
        """Продолжать можно только при том же снимке и исчерпании бюджета."""
        if type(scope) is not Scope:
            return hold('changed')
        r,setup,samples = self._load(episode,scope,current=True)
        if r['status']!='budget':
            return r
        if r.get('detour'):
            return hold('reference_unverified',episode=episode,spent=0)
        owner = self.memory.get(episode)
        word = None
        model = None
        if r['reason']=='review':
            model = self.recall(setup['previous'],scope)['model']
            word = tuple(r['pending'])
        return self._run(owner.origin['title'],scope,setup['actions'],read,tuple(setup['roots']),
                         budget,setup['depth'],prior=(episode,model,samples),word=word,goal=setup['goal'])

    def withdraw(self,episode,reason):
        if not label(reason):
            raise ValueError('missing reason')
        with self.memory.transaction(True) as db:
            item,head = self.memory._read(db,episode)
            if not item.events or not item.active('inner_start'):
                raise ValueError('unknown world')
            if item.active('inner_withdraw'):
                return False
            self.memory._append(db,episode,head,'inner_withdraw',VERSION,dict(reason=reason))
        return True
