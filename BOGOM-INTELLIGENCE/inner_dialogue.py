# SPDX-License-Identifier: AGPL-3.0-only
"""Обсуждение последствий на копии. Вопрос не перемещает предметы."""
import re

from inner_memory import InnerWorlds
from inner_shape import context, groups, name, observer

TITLE = r'[«"]([^»"]{1,80})[»"]'
SAVED_CASE = re.compile(r'(?:что осталось от последней просьбы|на чем остановилась проверка просьбы) в модели '+TITLE)
FUTURE = re.compile(r'(чему (?:тебе )?стоит научиться|какой навык пригодится|что дало обучение для будущих задач) в модели '+TITLE)
DIFFICULTY = re.compile(r'(какую сложность (?:обучения )?выберешь|какой уровень освоен|как менялась сложность) в модели '+TITLE)
DETOUR = re.compile(r'(?:как ты нашел другой путь|как удалось достичь цели|нашел ли ты другой способ) в модели '+TITLE)
EXPERIENCE = re.compile(r'(?:как (?:давний|прошлый) опыт повлиял на (?:выбор|решение)|'
                        r'какой (?:давний|прошлый) опыт ты учел) в модели '+TITLE)
INITIATIVE = re.compile(r'(?:что дала (?:твоя )?инициатива|стоит ли готовиться заранее|'
                        r'почему ты (?:подготовился заранее|решил подождать)) в модели '+TITLE)
METHOD = re.compile(r'(?:как ты (?:изменил|улучшил) способ обучения|что дала смена способа обучения|'
                    r'как ты проверил способ обучения) в модели '+TITLE)
LEARN = re.compile(r'(?:изучи (?:последствия действий с|поведение)|построй модель мира для) '+TITLE)
GOAL = re.compile(r'(?:(проверь),? )?как открыть проход(?: (10|20|40))? (?:в|у) '+TITLE)
SHIFT = r'(?:сдвинуть|сдвинь|сдвину) (?:групп[ыу] )?([1-3](?:(?:,? (?:затем |и |потом )?)[1-3]){0,15})'
WHAT = re.compile(r'что (?:будет|произойдет|изменится) с '+TITLE+r',? если '+SHIFT)
CHECK = re.compile(r'проверь прогноз (?:для|на копии) '+TITLE+r',? если '+SHIFT)
PREDICT = re.compile(r'что (?:будет|произойдет) в модели '+TITLE+r' после (.{1,256})')
PREPARE = re.compile(r'(какую цель (?:ты )?выберешь|выбери цель|проверь выбранную цель|что показала проверка цели) (в модели|для) '+TITLE+r'( без потери сроков)?')
THERE_BACK = re.compile(r'(?:(проверь),? )?как открыть и (?:снова )?закрыть проход(?: (10|20|40))? (?:в|у) '+TITLE)
MISSION = re.compile(r'как в модели '+TITLE+r' (?:получить|достичь) ([^=,]{1,60}) ?= ?([^,]{1,100})')
REVIEW_TASK = re.compile(r'что показала проверка задачи (в модели|для) '+TITLE)
CHECKPOINT = r'(какую подцель (?:ты )?выберешь|что нужно сначала|проверь подцель) '
SUBGOAL = re.compile(CHECKPOINT+r'в модели '+TITLE+
                     r',? чтобы (?:получить|достичь) ([^=,]{1,60}) ?= ?([^,]{1,100})')
PASSAGE_GOAL = re.compile(CHECKPOINT+r'для '+TITLE+r',? чтобы открыть проход(?: (10|20|40))?')
REVIEW_SUBGOAL = re.compile(r'что показала проверка подцели (в модели|для) '+TITLE)
SKILL = re.compile(r'(какой навык ты запомнил|из чего состоит навык|отзови навык) (в модели|для) '+TITLE)
REHEARSE = re.compile(r'проверь навык на копии '+TITLE)
DEFER = re.compile(r'(отложи задачу) (в модели|для) '+TITLE+r' ([^=,]{1,60}) ?= ?([^,]{1,100})')
RETURN = re.compile(r'(к какой задаче (?:ты )?вернешься|вернись к задаче) (в модели|для) '+TITLE)
INQUIRY = re.compile(r'(что (?:тебе )?нужно выяснить|разбери отложенные задачи) (в модели|для) '+TITLE)
PRIORITY = re.compile(r'(что проверишь сначала|можно ли совместить поручение и занятие) (в модели|для) '+TITLE+
                      r'(?:,? бюджет ([0-9]{1,4}))?(?:,? цена ожидания ([0-9]{1,7}))?')
STUDY = re.compile(r'(что стоит изучить|проверь выбранное занятие|что показало занятие|что дало занятие) (в модели|для) '+TITLE)
TOPIC = re.compile(r'(какую новую связь (?:ты )?нашел|какую тему (?:ты )?нашел|что показала проверка связи) (в модели|для) '+TITLE)
AFTER_PAUSE = re.compile(r'(что выберешь после перерыва|изменился ли выбор после перерыва) (в модели|для) '+TITLE)
COMPARE_CHOICE = re.compile(r'(запиши прогноз выбора|какой выбор предскажешь) (в модели) '+TITLE+
                            r' по модели '+TITLE+r'(?:,? горизонт ([2-4]))?')
REQUEST = re.compile(r'(чья просьба|что меняет просьба)(?: ([0-9]{1,6}))? в модели '+TITLE)
REASON = re.compile(r'(как различить причины выбора|запомни проверку причины выбора|что показала проверка причины выбора) (в модели) '+TITLE+
                    r'(?:,? бюджет ([0-9]{1,4}),? смена ([0-9]{1,4}))?')
CRITERION = re.compile(r'(что повлияло на выбор) (в модели) '+TITLE+r' по сравнению с '+TITLE+
                       r'(?:,? бюджет ([0-9]{1,4}),? смена ([0-9]{1,4}))?')
CHOICE_RESULT = re.compile(r'(сбылся ли прогноз выбора) (в модели) '+TITLE)
VALUE = re.compile(r'(как изменится выбор) (в модели) '+TITLE+r'(?: после '+TITLE+r')?'
                   r',? если оценки (.{1,256})')
RESOURCE = re.compile(r'(зачем нужна была подготовка|что дала подготовка|что изменило подготовительное действие) (в модели) '+TITLE)
EXPLANATION = re.compile(r'(запомни объяснение выбора) (в модели) '+TITLE+
                         r'(?:,? бюджет ([0-9]{1,4}),? смена ([0-9]{1,4}))?')
EXPLANATION_RESULT = re.compile(r'(подтвердилось ли объяснение выбора) (в модели) '+TITLE)
SESSION = re.compile(r'(как спланируешь занятия|почему такой порядок занятий|(?:почему|из-за чего) (?:ты )?выбрал эту тему|почему именно эта тема|чем объясняется выбор темы|проведи занятия|запомни выбор занятия|при какой доплате сменишь тему) (в модели|для) '+TITLE+
                     r'(?:,? бюджет ([0-9]{1,4}),? смена ([0-9]{1,4}))?')
PRACTICE = re.compile(r'(какое упражнение (?:ты )?выберешь|проверь следующее упражнение|что показало упражнение|сколько было проверок|кто выбирал занятия) (в модели|для) '+TITLE)


def status(report):
    return {'unknown':'Сначала нужно изучить эту копию.',
            'budget':'Лимит наблюдений исчерпан. Прогноз пока не готов.',
            'inconsistent':'При повторе той же последовательности результат изменился. Версию отложил.',
            'disagreement':'Две проверки разошлись. Прогноз отложил.',
            'withdrawn':'Отозвано наблюдение, на котором держался прогноз.',
            'unfinished':'Опыт прервался до проверки модели.',
            'unavailable':'На границе прохода не удалось уверенно определить результат.',
            'path_unverified':'Нет подтверждения, что наблюдалось то же воздействие.'}.get(
                report['status'],'Оснований для прогноза пока недостаточно.')


def describe(r):
    if r['status']!='model':
        return status(r)
    count = len(r['model']['frames'])
    msg = ('Теперь различаю состояния по тому, что произойдёт дальше. Всего их '+str(count)+'.'
           if count>1 else 'Пока различаю только одно состояние.')
    msg += f' Проверил варианты действий на копии. Вместе с исходной ситуацией их {r["prefixes"]}.'
    if r['witnesses']:
        w = r['witnesses'][0]
        msg += (' Нашёл одинаковые на вид ситуации с разными последствиями. '
                'Их различает продолжение «'+', '.join(w['continuation'])+'».')
    return msg


def answer(c,text,command):
    if text in ('что ты сохранил для продолжения','что ты запомнил для продолжения дела',
                'что осталось в памяти для продолжения','на чем мы остановились'):
        return history_answer(InnerWorlds(c.memory))
    saved = SAVED_CASE.fullmatch(text)
    if saved:
        return request_trace(InnerWorlds(c.memory),saved[1])
    initiative = INITIATIVE.fullmatch(text)
    if initiative:
        return initiative_answer(InnerWorlds(c.memory),initiative[1])
    method = METHOD.fullmatch(text)
    if method:
        return method_answer(InnerWorlds(c.memory),method[1])
    detour = DETOUR.fullmatch(text)
    if detour:
        return detour_answer(InnerWorlds(c.memory),detour[1])
    experience = EXPERIENCE.fullmatch(text)
    if experience:
        return experience_answer(InnerWorlds(c.memory),experience[1])
    if text in ('стоит ли продолжать работу','стоит ли продолжать эту идею',
                'стоит ли продолжать занятие','почему стоит продолжать занятие'):
        return outlook_answer(InnerWorlds(c.memory).next_project())
    if text in ('к какой цели ты вернешься','к какой цели вернешься',
                'какая цель осталась незавершенной','что осталось отложенным после перерыва'):
        return project_answer(InnerWorlds(c.memory).next_project())
    difficulty = DIFFICULTY.fullmatch(text)
    if difficulty:
        return difficulty_answer(c,difficulty)
    future = FUTURE.fullmatch(text)
    if future:
        return future_answer(c,future)
    checkpoint = SUBGOAL.fullmatch(text) or PASSAGE_GOAL.fullmatch(text) or REVIEW_SUBGOAL.fullmatch(text)
    if checkpoint:
        if checkpoint[1]=='проверь подцель' and not command:
            return None
        return subgoal_answer(c,checkpoint)
    choice = (COMPARE_CHOICE.fullmatch(text) or CHOICE_RESULT.fullmatch(text)
              or RESOURCE.fullmatch(text) or VALUE.fullmatch(text))
    if choice:
        if choice[1]=='запиши прогноз выбора' and not command:
            return None
        return practice_answer(c,choice)
    topic = TOPIC.fullmatch(text)
    if topic:
        return practice_answer(c,topic)
    session = (SESSION.fullmatch(text) or AFTER_PAUSE.fullmatch(text) or CRITERION.fullmatch(text)
               or REASON.fullmatch(text) or REQUEST.fullmatch(text)
               or EXPLANATION.fullmatch(text) or EXPLANATION_RESULT.fullmatch(text))
    if session:
        if not command and session[1] in ('проведи занятия','запомни выбор занятия',
                                          'запомни проверку причины выбора','запомни объяснение выбора'):
            return None
        return practice_answer(c,session)
    revisit = DEFER.fullmatch(text) or RETURN.fullmatch(text) or INQUIRY.fullmatch(text) or PRIORITY.fullmatch(text)
    if revisit:
        if not command and revisit[1] in ('отложи задачу','вернись к задаче','разбери отложенные задачи'):
            return None
        return practice_answer(c,revisit)
    study = STUDY.fullmatch(text)
    if study:
        if study[1]=='проверь выбранное занятие' and not command:
            return None
        return practice_answer(c,study)
    exercise = PRACTICE.fullmatch(text)
    if exercise:
        if exercise[1]=='проверь следующее упражнение' and not command:
            return None
        return practice_answer(c,exercise)
    skill,rehearse = SKILL.fullmatch(text),REHEARSE.fullmatch(text)
    if skill or rehearse:
        if not command and (rehearse or skill[1]=='отзови навык'):
            return None
        return skill_answer(c,skill,rehearse)
    itinerary = THERE_BACK.fullmatch(text)
    if itinerary:
        if itinerary[1] and not command:
            return None
        return passage(c,itinerary)
    mission,report = MISSION.fullmatch(text),REVIEW_TASK.fullmatch(text)
    if mission or report:
        return mission_answer(c,mission,report)
    task = PREPARE.fullmatch(text)
    if task:
        if task[1] in ('выбери цель','проверь выбранную цель') and not command:
            return None
        return preparation(c,task)
    generic = PREDICT.fullmatch(text)
    learn,goal,what,check = (pattern.fullmatch(text) for pattern in (LEARN,GOAL,WHAT,CHECK))
    if not any((generic,learn,goal,what,check)) or ((learn or check or goal and goal[1]) and not command):
        return None
    api = InnerWorlds(c.memory)
    if generic:
        r = api.latest(generic[1])
        if r['status']!='model':
            return status(r)
        from information_memory import Scope
        setup = c.memory.get(r['episode']).active('inner_start')[0].data
        scope = Scope(**setup['scope'])
        actions = tuple(x.strip() for x in generic[2].split(','))
        if len(actions)>16 or not set(actions)<=set(setup['actions']):
            return 'В этой модели доступны действия «'+'», «'.join(setup['actions'])+'».'
        d = api.predict(r['episode'],scope,actions)
        if d['status']!='forecast':
            return status(d)
        def value(v):
            return ('да' if v else 'нет') if type(v) is bool else str(v)
        return 'По модели ожидаю следующее. '+' '.join(
            str(s['step'])+'. '+', '.join(k+' — '+value(v) for k,v in s['frame'].items())+'.'
            for s in d['steps'][1:])
    label = goal[3] if goal else (learn or what or check)[1]
    matches = c.select(label)
    if len(matches)!=1 or matches[0].origin['source']['kind'] not in ('scene','display'):
        return 'Нужна одна сохранённая модель с таким именем.'
    item = matches[0]
    scope = context(item)
    r = api.shape(item.identity) if learn else api.latest(name(item.identity),scope)
    if r['status']!='model':
        return status(r)
    if learn:
        parts = groups(item.origin['visual']['parts'])
        mapping = '. '.join('Группа '+k+' — '+', '.join(str(i+1) for i in v) for k,v in parts.items())
        return (describe(r)+' '+mapping+'. Номера относятся к деталям исходной модели. '
                'На копии первый сдвиг отводит группу в сторону, повторный возвращает её.')
    if goal:
        size = goal[2] or '20'
        if goal[1]:
            _,read = observer(c.memory,item)
            d = api.pursue(r['episode'],scope,{size:True},read,budget=6144)
            if d['status']=='verified_on_copy':
                moves = d['attempts'][-1]['actions']
                if not moves:
                    return 'Проверил на копии. Проход уже открыт.'
                return 'Проверил на копии. Проход открылся после сдвига групп в порядке '+', '.join(moves)+'.'
            return status(d)
        d = api.plan(r['episode'],scope,{size:True})
        if d['status']=='not_found':
            return 'В пределах проверенной модели путь к цели не нашёл.'
        if d['status']!='plan':
            return status(d)
        if not d['actions']:
            return 'По исходному снимку проход уже открыт.'
        return ('По модели на копии можно открыть проход. Порядок сдвига групп — '+
                ', затем '.join(d['actions'])+'. Исходный предмет не менял.')
    word = tuple(re.findall('[1-3]',(what or check)[2]))
    if not set(word)<=set(r['model']['actions']):
        return 'У этой модели нет такой группы.'
    if check:
        _,read = observer(c.memory,item)
        d = api.check(r['episode'],scope,word,read,budget=6144)
        if d['status']!='model':
            return status(d)
        if d['review']['differences']:
            return 'Прогноз расходился с результатом на копии. Пересмотрел модель.'
        return 'Проверил на копии. Прогноз совпал на каждом шаге. Исходный предмет не менял.'
    d = api.predict(r['episode'],scope,word)
    if d['status']!='forecast':
        return status(d)
    states = ['открыт' if f['frame']['20'] else 'закрыт' for f in d['steps']]
    return ('Прогноз для центрального прохода шириной 20 % от размера модели. '
            'Сначала проход '+states[0]+', затем '+' → '.join(states[1:])+'.')

def preparation(c,task):
    """Вопрос читает прогноз. Только явная команда проверки обращается к копии."""
    from information_memory import Scope
    api = InnerWorlds(c.memory)
    owner = None
    if task[2]=='для':
        matches = c.select(task[3])
        if len(matches)!=1 or matches[0].origin['source']['kind'] not in ('scene','display'):
            return 'Нужна одна сохранённая модель с таким именем.'
        owner = matches[0]
        scope = context(owner)
        r = api.latest(name(owner.identity),scope)
    else:
        r = api.latest(task[3])
        if r['status']=='model':
            setup = c.memory.get(r['episode']).active('inner_start')[0].data
            scope = Scope(**setup['scope'])
    if r['status']!='model':
        return status(r)
    if task[1]=='что показала проверка цели':
        check = r.get('assessment')
        if not check:
            return 'В этой версии ещё нет проверки выбранной цели.'
        if task[4] and not check['proposal']['parameters']['keep_deadlines']:
            return 'Последняя проверка не требовала сохранить прежние сроки.'
        if check['refuted']:
            return 'Обнаружил расхождение с прогнозом. Выбор цели нужно пересмотреть.'
        if not check['observed']:
            return 'Проверка выбранной цели не завершена.'
        ext = check['external']
        if ext=='matched':
            note = ' Отдельный контроль совпал.'
        elif ext=='not_requested':
            note = ' Внешнего подтверждения нет.'
        else:
            note = ' Отдельный контроль не подтвердил прогноз.'
        return ('Проверил на копии пути к результатам и обратно. Совпало ветвей — '+
                str(check['checked'])+' из '+str(check['required'])+'.'+note)
    verified = ''
    protected = bool(task[4])
    if task[1]=='проверь выбранную цель':
        if owner is None:
            return 'Для проверки этой модели нужен доступ к исходному виртуальному стенду.'
        _,read = observer(c.memory,owner)
        test = api.verify_goal(r['episode'],scope,read,budget=6144,keep_deadlines=protected)
        if test['status']!='verified_on_copy':
            return status(test)
        verified = 'Проверил на копии пути к результатам и обратно. '
        proposal = test['proposal']
    else:
        proposal = api.choose_goal(r['episode'],scope,keep_deadlines=protected)
        if proposal['status']!='proposed':
            return status(proposal)
    base,chosen = proposal['baseline'],proposal['chosen']
    if chosen['actions']:
        aim = 'Пока нет поручения, выберу подготовку. '
        aim += 'Порядок сдвига групп — ' if owner else 'Порядок действий — '
        aim += ', затем '.join(chosen['actions'])+'. '
        aim += 'Обратный путь по модели — '+', затем '.join(chosen['recovery'])+'. '
    else:
        aim = ('Останусь на месте. Без потери прежних сроков улучшения не нашёл. ' if protected else
               'Останусь на месте. Подготовка не даёт выигрыша по сумме трёх сроков. ')
    def scores(row):
        return ', '.join(map(str,row['counts']))
    timing = ''
    if chosen['actions']:
        timing = (' Если подготовка входит в срок, останется вариантов — '+
                  ', '.join(map(str,chosen['shared_clock']))+'.')
    return (verified+aim+'Разных результатов за один, два и три шага после поручения '
            'без подготовки — '+scores(base)+', при моём выборе — '+scores(chosen)+
            '. На возврат отдельно отвожу до шести шагов. Прежних вариантов, потерянных '
            'для каждого срока, — '+', '.join(map(str,chosen['losses']))+'.'+timing)

def moves(plan):
    return ', затем '.join('одновременно ('+', '.join(op)+')' if type(op) is list else op
                           for op in plan['ticks'])


def history_answer(api):
    """Историческая причина и решение на сегодня показываются раздельно."""
    d = api.next_project()
    if d['status']=='empty':
        return project_answer(d)
    entry = d['deferred'][0] if d['status']=='waiting' else d
    r = api.case_history(entry['project'],archive=True)
    if r['status'] not in ('archive','retained'):
        return project_answer(d)
    data = r['data']
    reason = {'start':'выбрал первое занятие','practice':'решил закрепить навык',
              'advance':'повысил сложность','lower':'снизил сложность',
              'review':'вернулся к пройденному уровню'}
    why = reason.get(data['cause']['reason'],'выбрал занятие')
    source = 'По полному журналу' if r['status']=='archive' else 'По краткой записи'
    text = f"{source} восстановил предмет «{data['object']['scope']['subject']}». Раньше {why}."
    trace = data['trace']
    if trace and trace[-1]['status']=='unconfirmed':
        count = sum(r[2] for r in trace[-1]['reads'])
        total = len(data['plan'][-1]['roots'])
        text += f' Сохранено ответов — {count} из {total}. Итог пробы неизвестен.'
    evidence = data['evidence']
    if evidence:
        text += (f" Для различения версий оставил проб — {len(evidence['indices'])} из "
                 f"{evidence['used']}. Учёл все затраты на пробы в кадрах — {evidence['spent']}.")
    return text+' '+project_answer(d)


def request_trace(api,title):
    from inner_initiative import START
    from inner_memory import term
    items = api.memory.find(term(title),'inner_start',limit=1)
    starts = items[0].active(START) if items else []
    row = next((e for e in reversed(starts) if e.data['phase']=='service'),None)
    if not row:
        return 'На этой копии пока нет попыток по просьбе.'
    r = api.case_history(row.term,archive=True)
    if not r.get('data'):
        return 'Нужно сверить историю этой просьбы.'
    d = r['data']
    n = len(d['plan']['order'])
    s = d['step']
    text = (f"Предмет «{d['object']['scope']['subject']}». Проверено путей — "
            f"{s['confirmed']} из {n}. Получено ответов — {s['received']}.")
    if s['state']=='verified_on_copy':
        text += ' В той попытке результат на копии подтверждён.'
    else:
        text += ' Подтверждённого результата просьбы нет.'
    if s['confirmed']<n:
        text += ' Про остальные пути итог неизвестен.'
    return text


def initiative_answer(api,title):
    from information_memory import Scope
    row = api.latest(title)
    if row['status']!='model':
        return 'Нужна актуальная модель с проверенной привязкой.'
    token = row['episode']
    setup = api.memory.get(token).active('inner_start')[0].data
    result = api.initiative_result(token,Scope(**setup['scope']))
    if result['status']=='unfinished':
        return 'Проверка прервана или ещё идёт. Итога пока нет.'
    if result['status']!='history':
        return 'На этой копии пока не сравнивал подготовку с ожиданием.'
    if not result['basis']:
        return 'Основание прежнего выбора изменилось. Нужна новая проверка.'
    r = result['report']
    if r['status']=='prepared':
        return ('Заранее проверил на копии путь «'+' → '.join(r['word'])+'». Потратил '+
                str(r['spent'])+' тактов. Польза станет понятна после просьбы.')
    if r['status']=='wait':
        why = {'cost':'Выгода не покрывала цену пробы.', 'reserve':'Сохранил время в резерве.',
               'unstable':'На том же пути результат изменился между пробой и просьбой.',
               'short_history':'Пока мало обращений.', 'no_history':'Пока нет подходящей истории.',
               'scheduled_wait':'В этом окне предусмотрено ожидание.'}
        return 'Решил подождать. '+why.get(r['reason'],'Не нашёл полезной предварительной проверки.')
    if r['verified']:
        change = ('Предварительная проба изменила порядок попыток.' if r['changed'] else
                  'Сохранил обычный порядок попыток.')
        if r.get('recalled'):
            change = 'Изменил порядок попыток по наблюдению при прошлой просьбе.'
        timing = 'Уложился в срок.' if r['on_time'] else 'Срок пропущен.'
        note = ''
        if r.get('recheck')=='different':
            note = ' Повтор того же пути дал другой результат. Приостановил подготовку на этой копии.'
            if r.get('recalled'):
                note += ' Отложил и перенос подсказок между просьбами.'
        if r.get('saved') is not None and r['saved']<0:
            note += ' Лишнее время после просьбы в тактах — '+str(-r['saved'])+'.'
        elif r['changed'] and r.get('saved') is None:
            note += ' Точная экономия времени неизвестна.'
        return (change+' После просьбы подтвердил результат на копии за '+str(r['spent'])+
                ' тактов. '+timing+' На предварительную пробу ушло '+str(r['preparation'])+' тактов.'+note)
    return 'Подтверждения на копии нет. Затрачено тактов — '+str(r['spent'])+'.'


def method_answer(api,title):
    from information_memory import Scope
    row = api.latest(title)
    while 'episode' in row:
        token = row['episode']
        setup = api.memory.get(token).active('inner_start')[0].data
        if 'learning' in row:
            break
        if not setup['previous']:
            return 'Способы обучения на этой модели пока не сравнивал.'
        row = api.recall(setup['previous'])
    else:
        return 'Не нашёл проверки для этой модели.'
    result = api.learning_result(token,Scope(**setup['scope']))
    if result['status']!='assessed':
        return {'basis_changed':'Основание сравнения отозвано. Нужна новая проверка.',
                'branch_limit':'Времени на проверку не хватило. Сохранил исходную модель.',
                'no_holdout':'Не осталось новых вопросов для сравнения.'}.get(
                    result['status'],'Сравнение не подтверждено.')
    report = result['learning']
    p = report['proposal']
    score = report['score']
    gain = score['comparison']
    intro = ('Проверил прежний способ обучения на новом предмете.' if p['phase']=='transfer'
             else 'По прошлым ошибкам изменил порядок упражнений.')
    lesson = ' → '.join(p['changed'][0])
    if p.get('complete_depth'):
        intro += (f" Времени хватило на все неизученные сочетания длины {p['complete_depth']}. "
                  f"Проверил {len(p['changed'])}.")
    ending = {'changed':'Выбрал новый способ.', 'ordinary':'Оставил обычную практику.',
              'before':'Сохранил исходную модель.'}[score['selected']]
    if score['selected']=='ordinary' and score['ordinary']['lost']:
        usual = score['ordinary']
        ending += (f" В сравнении с исходной моделью обычная практика исправила "
                   f"{usual['gained']} прогнозов и испортила {usual['lost']}.")
    if score['net'] is not None and score['net']<=0 and score['difference']>0:
        ending += ' При заданной цене ответа выигрыш не покрыл затраты.'
    return (f"{intro} Первая проба «{lesson}». На {gain['count']} новых задачах "
            f"обычная практика дала {gain['before']} верных прогнозов, новый способ дал {gain['after']}. "
            f"Исправлено {gain['gained']}, потеряно {gain['lost']}. {ending}")


def experience_answer(api,title):
    """Пояснить записанное решение без новой пробы или подбора задним числом."""
    from information_memory import Scope
    row = api.latest(title)
    if 'episode' not in row:
        return 'Не нашёл этой модели.'
    token = row['episode']
    scope = Scope(**api.memory.get(token).active('inner_start')[0].data['scope'])
    result = api.recovery_result(token,scope)
    state = result.get('detour',{})
    cue = state.get('experience') or state.get('seed',{}).get('experience')
    if not cue:
        return 'В последней проверке не вижу подтверждённой связи с давним опытом.'
    old = ' → '.join(cue['word'])
    text = f"В событии «{cue['event']}» сработал путь «{old}». С него я начал новую проверку."
    alternative = cue['alternative']
    if alternative.get('word') and alternative['kind']!='budget' and alternative['word']!=cue['word']:
        text += " Без него я бы сначала проверил «"+' → '.join(alternative['word'])+"»."
    if result['status']=='verified_on_copy':
        if cue['outcome']!='hit':
            text += ' Теперь прежний способ не привёл к цели.'
        return text+' На копии заново подтвердил путь «'+' → '.join(result['actions'])+'».'
    if state.get('unanswered'):
        return text+' Пока нет ответа для «'+' → '.join(state['unanswered']['word'])+'».'
    return text+' Окончательный результат пока не подтверждён.'


def detour_answer(api,title):
    from information_memory import Scope
    row = api.latest(title)
    if 'episode' not in row:
        return 'Не нашёл этой модели.'
    token = row['episode']
    scope = Scope(**api.memory.get(token).active('inner_start')[0].data['scope'])
    result = api.recovery_result(token,scope)
    if result['status']!='verified_on_copy':
        return {'paused':'Сохранил проверенные варианты. Для следующей пробы нужен ещё один подход.',
                'found':'Нашёл возможный путь. Осталось проверить его целиком.',
                'check_limit':'Исчерпал выделенные пробы. Другой способ пока не подтверждён.',
                'no_alternative':'Среди проверенных вариантов другой путь пока не нашёл.',
                'reference_conflict':'Показания разошлись. Принять результат пока нельзя.'}.get(
                    result['status'],'У меня нет подтверждённого результата такого поиска.')
    d = result['detour']
    goal = ', '.join(k+' = '+('да' if v is True else 'нет' if v is False else str(v))
                     for k,v in result['goal'].items())
    route = ' → '.join(result['actions'])
    if not d['changed']:
        return f'Прежний способ снова сработал на копии. Проверил «{goal}» путём «{route}».'
    note = ''
    task = d['checkpoint']
    if task:
        note = ' Сначала '+', затем '.join(task['prepare'])+'.'
        if task['kind']=='history':
            note += ' Для подготовки сохранил всю последовательность действий.'
    return (f"Прежний путь «{' → '.join(d['previous'])}» не сработал."+note+
            f' Для той же цели «{goal}» проверил на копии путь «{route}».')


def outlook_answer(d):
    """Объяснение читается из того же расчёта, что и решение свободного слота."""
    if d['status']!='ready':
        return project_answer(d)
    v = d['decision']
    if v['action']=='stop':
        reason = ('Среди оставшихся версий не вижу пути к этому результату.'
                  if v['reason']=='no_supported_path' else
                  'С учётом цены проверок продолжение не выгоднее доступной альтернативы.')
        action = 'Остановился бы. '+reason
    elif v['action']=='probe':
        action = f"Сначала сравнил бы оставшиеся версии на копии. Цена проверки — {v['cost']} кадров."
    else:
        action = 'Продолжил бы занятие и заново проверил результат на копии.'
    return (f"Модель «{d['title']}». "+action+
            f" Осталось версий — {v['denominator']} из {v['initial']}. "
            f"Оценка выбранного варианта после будущих затрат — {v['total']/v['denominator']:.2f}, "
            f"при остановке — {v['values']['alternative']}. "
            'Прошлые расходы не добавляют пользы.')


def project_answer(d):
    """По одному профилю, без подсказки о модели. Вопрос не меняет очередь."""
    if d['status']=='empty':
        return 'Открытых учебных целей сейчас нет.'
    if d['status']=='waiting':
        first = d['deferred'][0]
        reason = {'basis_changed':'нужно заново подтвердить основание выбора',
                  'outside_model':'новое показание не объясняет ни одна из прежних версий',
                  'terms_changed':'нужно пересмотреть условия оценки',
                  'reference_conflict':'наблюдатели разошлись в ответах',
                  'unconfirmed':'попытка уже началась, а её исход неизвестен',
                  'task_pending':'сначала нужно разобрать поручение',
                  'assessment_pending':'сначала нужно оценить прошлое занятие',
                  'superseded':'под этим названием уже другая модель',
                  'no_history':'прежняя история просьб больше не действует',
                  'covered':'повторная проверка уже не нужна',
                  'choice_changed':'новый выбор расходится с прежней целью'}.get(
                      first['status'],'изменились условия проверки')
        return f"Помню цель в модели «{first['title']}». Пока отложу её, {reason}."
    if d['decision']['action']!='continue':
        return outlook_answer(d)
    def show(v):
        return ('да' if v else 'нет') if type(v) is bool else str(v)
    aim = ', '.join(k+' = '+show(v) for k,v in d['goal'].items())
    return (f"В модели «{d['title']}» осталось проверить «{aim}» на уровне {d['level']}. "
            f"Уже подтверждено разных результатов на этой ступени — {d['counts'][d['level']-1]}. "
            'Для продолжения нужна свежая сверка на копии.')


def difficulty_answer(c,query):
    """Различать выбор сложности и подтверждённое исполнение на копии."""
    from information_memory import Scope
    api = InnerWorlds(c.memory)
    row = api.latest(query[2])
    if row['status']!='model':
        return status(row)
    e = row['episode']
    scope = Scope(**api.memory.get(e).active('inner_start')[0].data['scope'])
    if not query[1].startswith('какую'):
        state = api.difficulty_history(e,scope)
        if state['status']!='history':
            return status(state)
        level = state['mastered']
        text = (f'Из исходного состояния на копии подтверждён уровень {level}.' if level else
                'Первый уровень пока не подтверждён.')
        text += ' Разных результатов по уровням — '+', '.join(map(str,state['counts']))+'.'
        if state['events']:
            path = ' → '.join(str(t['selected']) for t in state['events'])
            text += f" Выбранная сложность менялась так — {path}. Потрачено кадров — {state['spent']}."
            if not state['events'][-1]['valid']:
                text += ' У последней попытки нет действующего подтверждения.'
        return text
    p = api.plan_difficulty(e,scope)
    if p['status']!='planned':
        return {'covered':'В проверенных условиях усложнять занятие пока незачем.',
                'task_pending':'Сначала нужно разобрать отложенное поручение.',
                'assessment_pending':'Сначала нужно оценить пользу предыдущего занятия.',
                'no_target':'Пока не вижу проверяемого пути к оставшимся целям.',
                'mixed_history':'Для выбора сложности нужен один разговор.',
                'no_history':'Нет действующей истории просьб для этого занятия.',
                'insufficient_variety':'Для повышения нужен другой подтверждённый результат.',
                'budget':'Для следующего занятия не хватает бюджета.'}.get(p['status'],status(p))
    seq = moves(dict(ticks=[row.get('groups',{}).get(a,a) for a in p['word']]))
    why = {'advance':'Предыдущие уровни подтверждены.',
           'practice':'На этом уровне проверю другой результат.',
           'start':'Начну с доступного упражнения.',
           'lower':'Сейчас полезнее более простое упражнение.',
           'review':'После неудачи вернусь к более простому упражнению.'}
    warning = ' После предыдущих действий знакомый способ может дать другой результат.' if p.get('risk') else ''
    return (f"Выбрал бы уровень {p['level']}. "+why[p['reason']]+warning+
            ' На копии проверил бы шаги «'+seq+'». Это прогноз.')


def future_answer(c,query):
    """Диалог читает выбор и его оценку. Привязанную копию предоставляет стенд."""
    from information_memory import Scope
    api = InnerWorlds(c.memory)
    row = api.latest(query[2])
    if row['status']!='model':
        return status(row)
    e = row['episode']
    scope = Scope(**api.memory.get(e).active('inner_start')[0].data['scope'])
    if query[1].startswith('что дало'):
        report = api.future_result(e,scope)
        if report['status']=='assessed':
            s = report['utility']
            text = (f"На следующих запросах прежняя модель справилась с {s['before']} из {s['count']}, "
                    f"после занятия — с {s['after']} из {s['count']}. "
                    f"Новых решений — {s['gained']}, потерянных — {s['lost']}.")
            if report['review']['proposal']['foregone']:
                text += (f" Если бы знакомая работа удалась, разница с её учётом "
                         f"составила бы {s['net_if_familiar_succeeds']:+d}.")
            return text
        return {'no_investment':'В этой версии ещё нет результата занятия ради будущих задач.',
                'familiar_done':'На копии выполнена знакомая работа. Польза для будущих задач пока не измерена.',
                'acquired':'Новый навык проверен на копии. Польза на следующих запросах пока не измерена.',
                'not_acquired':'На копии выбранный навык не подтвердился.',
                'basis_changed':'Основание прежней оценки больше не действует.'}.get(report['status'],status(report))
    p = api.plan_future(e,scope)
    if p['status']!='planned':
        return {'task_pending':'Сначала нужно разобрать отложенное поручение.',
                'mixed_history':'Нужно выбрать один источник и разговор для сравнения.',
                'no_history':'Мне пока не хватает истории запросов с известным происхождением.',
                'no_useful_lesson':'По имеющемуся опыту пока не могу обосновать выбор нового навыка.'}.get(
                    p['status'],status(p))
    def show(v):
        return ('да' if v else 'нет') if type(v) is bool else str(v)
    goal = ', '.join(k+' = '+show(v) for k,v in p['goal'].items())
    seq = moves(dict(ticks=[row.get('groups',{}).get(a,a) for a in p['word']]))
    if p['choice']=='familiar':
        return ('Сейчас выбрал бы знакомую работу «'+goal+'». По доступным вариантам '
                'новый навык пока не оправдывает пропуск этой работы. Это прогноз.')
    cases = p['offers'][p['selected']]['cases']
    count = max(len(x['gained']) for x in cases)
    reach = 'один новый результат' if count==1 else f'до {count} разных результатов'
    return ('Я бы выбрал цель «'+goal+'». На копии проверил бы шаги «'+seq+
            f"». Учтено запросов из истории — {p['denominator']}. Если прежняя связь сохранилась, "
            f"так можно получить {reach}. Пользу нужно проверить на новых задачах.")


def practice_answer(c,query):
    """Запрос плана не запускает действие. Проверка доступна лишь для сохранённой формы."""
    from information_memory import Scope
    api = InnerWorlds(c.memory)
    owner = None
    if query[2]=='для':
        owners = c.select(query[3])
        if len(owners)!=1 or owners[0].origin['source']['kind'] not in ('scene','display'):
            return 'Нужна одна сохранённая модель с таким именем.'
        owner = owners[0]
        scope = context(owner)
        row = api.latest(name(owner.identity),scope)
    else:
        row = api.latest(query[3])
        if row['status']=='model':
            scope = Scope(**api.memory.get(row['episode']).active('inner_start')[0].data['scope'])
    if row['status']!='model':
        return status(row)
    if query.re is TOPIC:
        if query[1]=='что показала проверка связи':
            return describe_topic(api.topic_result(row['episode'],scope))
        return describe_topic(api.plan_topic(row['episode'],scope))
    if query.re is VALUE:
        return value_answer(api,row,scope,query)
    if query.re in (EXPLANATION,EXPLANATION_RESULT):
        if query.re is EXPLANATION and max(int(query[4] or 32),int(query[5] or 2))>8192:
            return 'Лимит и цена смены должны быть в пределах от 0 до 8192.'
        return explanation_answer(api,row,scope,query)
    if query.re is REQUEST:
        return request_answer(api,row,scope,query)
    if query.re is REASON:
        return reason_answer(api,row,scope,query)
    if query.re is CRITERION:
        return criterion_answer(api,row,scope,query)
    if query.re is PRIORITY:
        budget,rate = int(query[4] or 512),int(query[5] or 0)
        if budget>8192 or rate>10**6:
            return 'Допустимый бюджет до 8192 снимков, цена ожидания до миллиона за снимок.'
        return priority_answer(api.explain_priority(row['episode'],scope,budget=budget,wait_cost=rate))
    if query.re is RESOURCE:
        return describe_resource(api.resource_result(row['episode'],scope))
    if query.re is CHOICE_RESULT:
        return describe_choice(api.choice_result(row['episode'],scope))
    if query.re is COMPARE_CHOICE:
        source = api.latest(query[4])
        if source['status']!='model':
            return 'Нужна действующая версия исходной модели.'
        return describe_choice(api.predict_choice(row['episode'],scope,source['episode'],
                               save=query[1]=='запиши прогноз выбора',horizon=int(query[5] or 3)))
    if query.re is AFTER_PAUSE:
        return describe_pause(api.review_pause(row['episode'],scope))
    if query.re is SESSION:
        budget,fee = int(query[4] or 32),int(query[5] or 0)
        if max(budget,fee)>8192:
            return 'Лимит и цена смены должны быть в пределах от 0 до 8192.'
        if query[1]=='при какой доплате сменишь тему':
            return describe_price(api.price_choice(row['episode'],scope,budget=budget,switch_cost=fee))
        if query[1]=='запомни выбор занятия':
            return describe_pause(api.bookmark_session(row['episode'],scope,budget=budget,switch_cost=fee))
        explain = query[1] not in ('почему такой порядок занятий','как спланируешь занятия','проведи занятия')
        planner = api.explain_session if explain else api.plan_session
        p = planner(row['episode'],scope,budget=budget,switch_cost=fee)
        if p['status']=='task_pending':
            return 'Есть незавершённое поручение. Сначала нужно разобраться с ним.'
        if p['status']=='budget':
            return f"Для такого порядка занятий нужно хотя бы {p['needed']} единиц."
        if p['status']!='planned':
            return 'Пока не нашёл сочетания коротких проб, которое различит будущие последствия.'
        if explain:
            return topic_answer(p['explanation'])
        if query[1]=='проведи занятия':
            if owner is None:
                return 'Для проверки этой модели нужен доступ к исходному виртуальному стенду.'
            _,read = observer(c.memory,owner)
            d = api.run_session(row['episode'],scope,read,budget=budget,switch_cost=fee)
            why = {'budget':'Не хватает бюджета на продолжение.',
                   'unexpected':'Показания вышли за рамки всех версий. Прежний план остановлен.',
                   'step_limit':'Достигнут предел числа проб.',
                   'no_alternative':'Доступные версии больше не расходятся.',
                   'no_dispute':'Спорных прогнозов не осталось.',
                   'no_separator':'Остались вопросы без подходящих проб.'}.get(d['status'])
            return (f"На копии потрачено снимков — {d['spent']}, на смену темы — {d['fees']}. "+
                    (why or status(d)))
        comparison = p['comparison']
        full = comparison['plan']
        order = ' → '.join('«'+', затем '.join(w)+'»' for w in full['selected'])
        return (f"План — {order}. При бюджете {budget} нужно снимков — {full['frames']}, "
                f"смен начала — {full['switches']} по {fee}. Если одна из версий верна, "
                f"прояснится минимум {full['resolved']} из {p['disputed']} спорных прогнозов. "
                f"За одну пробу — {comparison['single']['resolved']}, без смен — {comparison['stay']['resolved']}. "
                "После каждой пробы пересчитаю план. Уточнение модели тоже расходует бюджет.")
    if query[1].endswith('нужно выяснить') or query[1]=='разбери отложенные задачи':
        proposal = api.plan_inquiry(row['episode'],scope)
        if proposal['status']=='empty':
            return 'У этой модели нет отложенных задач.'
        if proposal['status']=='task_pending':
            return 'Сначала нужно закончить проверку поручения.'
        if proposal['status'] not in ('ready','planned'):
            return 'Пока нет доступной проверки, которая поможет выбрать путь к цели.'
        if query[1]=='разбери отложенные задачи':
            if owner is None:
                return 'Для проверки этой модели нужен доступ к исходному виртуальному стенду.'
            _,read = observer(c.memory,owner)
            result = api.learn_for_tasks(row['episode'],scope,read)
            note = ('Все задачи проверены.' if result['status']=='resolved' else
                    'Остановился. Остальные задачи пока не подтверждены.')
            return (f"Решено на копии — {len(result['completed'])}. Снимков — {result['spent']}. "+note)
        if proposal['status']=='ready':
            return 'Уже нашёл путь к цели. Осталось проверить его целиком.'
        why = proposal['reason']
        word = ', затем '.join(proposal['selected'][0])
        def shown(x):
            return ('да' if x else 'нет') if type(x) is bool else str(x)
        return (f"После «{word}» нужно проверить свойство «{why['field']}». "
                f"Мой прогноз — {shown(why['current'])}, в другой версии — {shown(why['alternative'])}. "
                f"На пробу нужно снимков — {proposal['cost']}. Путь к цели ещё не проверен.")
    if query[1]=='отложи задачу':
        from semantic_memory import key
        frame = row['model']['frames'][0]
        fields = [k for k in frame if key(k)==key(query[4])]
        if len(fields)!=1:
            return 'Нужно одно измеряемое свойство этой модели.'
        field,value = fields[0],query[5].strip()
        if type(frame[field]) is bool:
            if value not in ('да','нет'):
                return 'Нужно значение «да» или «нет».'
            value = value=='да'
        elif type(frame[field]) is int:
            if not re.fullmatch(r'-?[0-9]{1,10}',value) or abs(int(value))>10**9:
                return 'Нужно целое число в пределах шкалы.'
            value = int(value)
        else:
            values = {y[field] for y in row['model']['frames'] if key(y[field])==key(value)}
            if len(values)!=1:
                return 'Нужно известное модели значение свойства.'
            value = values.pop()
        result = api.defer_task(row['episode'],scope,{field:value})
        return {'deferred':'Отложил задачу. Путь пока не найден.',
                'ready_now':'Путь уже есть в модели. Его можно проверить.',
                'already_deferred':'Эта задача уже в очереди.',
                'queue_limit':'Список отложенных задач заполнен.'}.get(result['status'],status(result))
    if query[1].endswith('вернешься') or query[1]=='вернись к задаче':
        decision = api.plan_return(row['episode'],scope)
        if decision['status']=='empty':
            return 'У этой модели нет отложенных задач.'
        if decision['status']=='waiting':
            return 'Пока нет доступной проверки отложенных задач.'
        if decision['status']!='ready':
            return status(decision)
        selected = decision['selected']
        if query[1]=='вернись к задаче':
            if owner is None:
                return 'Для проверки этой модели нужен доступ к исходному виртуальному стенду.'
            _,read = observer(c.memory,owner)
            result = api.return_to_task(row['episode'],scope,read,required=selected['request'])
            if result['status']!='verified_on_copy':
                return status(result)
            return 'Проверил весь путь на копии и завершил отложенную задачу.'
        def display(v):
            return ('да' if v else 'нет') if type(v) is bool else str(v)
        goal = selected['proposal']['task']['goal']
        aim = ', '.join(k+' = '+display(v) for k,v in goal.items())
        return 'Нашёл путь к цели «'+aim+'». На его проверку нужно снимков — '+str(selected['cost'])+'.'
    if query[1]=='что дало занятие':
        check = row.get('progress')
        if not check or not check['score']:
            return 'Для оценки пользы нужна отдельная проверка на новых продолжениях.'
        score = check['score']
        return (f"Проверено новых продолжений — {score['count']}. Верных прогнозов до занятия — "
                f"{score['before']}, после — {score['after']}. Исправлено — {score['gained']}, "
                f"потеряно — {score['lost']}. На контроль ушло снимков — {row['spent']}.")
    if query[1]=='что показало занятие':
        if row.get('progress'):
            row = api.recall(row['progress']['proposal']['source'],scope)
        check = row.get('practice')
        if not check or check['proposal'].get('choice')!='forecast':
            return 'В этой версии ещё нет такой проверки.'
        answer = ('Получил новый ответ вне известных вариантов.' if check['unexpected'] else
                  'Среди прежних прогнозов есть совпадение.')
        return answer+' Снимков с пересмотром — '+str(row['spent'])+'. Польза оценивается на других действиях.'
    if query[1] in ('что стоит изучить','проверь выбранное занятие'):
        selected = api.plan_study(row['episode'],scope,budget=1024)
        if selected['status']=='task_pending':
            return 'Сначала нужно закончить проверку поручения.'
        if selected['status']!='planned':
            return 'Пока не нашёл короткой проверки, которая различит прогнозы на три шага.'
        word = ', затем '.join(selected['selected'][0])
        if query[1]=='что стоит изучить':
            return (f"Предлагаю проверить «{word}». Спорных прогнозов на три шага — {selected['disputed']}. "
                    f"Если верна одна из известных версий, прояснится как минимум {selected['resolved']}. "
                    f"На пробу нужно снимков — {selected['cost']}. Пересмотр модели оплачивается отдельно.")
        if owner is None:
            return 'Для проверки этой модели нужен доступ к исходному виртуальному стенду.'
        _,read = observer(c.memory,owner)
        result = api.study(row['episode'],scope,read,budget=1024)
        if result['status'] not in ('checked','revised'):
            return status(result)
        return 'Проверил выбранное занятие на копии. Исходная форма сохранена.'
    if query[1] in ('сколько было проверок','кто выбирал занятия'):
        log = api.practice_history(row['episode'],scope)
        if log['status']!='history':
            return status(log)
        if query[1]=='кто выбирал занятия':
            n = log['selections']
            if not n:
                return 'В этой истории пока нет проверенных занятий и поручений.'
            return (f"По собственному списку — {n.get('automatic',0)}, по заданному списку — "
                    f"{n.get('restricted',0)}, обязательных упражнений — {n.get('required',0)}. "
                    f"Вопросов для решения задач — {n.get('question',0)}, проверок поручений — "
                    f"{n.get('mission',0)}. Источник выбора неизвестен в {n.get('unknown',0)} случаях.")
        return (f"Проверок отдельных последовательностей на копии — {log['attempts']}. "
                f"Разных программ — {len(log['programs'])}. Исходных событий — {log['events']}. "
                "Повтор на том же снимке не подтверждает пользу при смене условий.")
    if query[1]=='что показало упражнение':
        check = row.get('practice')
        if not check:
            return 'В этой версии ещё нет результата упражнения.'
        note = 'Уточнил модель после расхождения.' if check['refuted'] else 'Прогноз совпал на каждом шаге.'
        return ('Проверил на копии последовательность «'+', '.join(check['word'])+'». '+note+
                ' Снимков с учётом пересмотра — '+str(row['spent'])+'. Внешнего подтверждения нет.')
    plan = api.plan_practice(row['episode'],scope,budget=32)
    if plan['status']=='task_pending':
        return 'Сначала нужно закончить проверку поручения.'
    if plan['status']=='covered':
        return 'Уже проверил все последовательности из этого списка.'
    if plan['status']!='planned':
        return status(plan)
    word = ', затем '.join(plan['selected'][0])
    if query[1]=='проверь следующее упражнение':
        if owner is None:
            return 'Для проверки этой модели нужен доступ к исходному виртуальному стенду.'
        _,read = observer(c.memory,owner)
        result = api.practice(row['episode'],scope,read,budget=32)
        if result['status'] not in ('checked','revised'):
            return status(result)
        return ('Проверил на копии одно упражнение. '+word+'. Новых последовательностей с начала — '+
                str(result['acquired'])+'. Исходную форму не менял.')
    reason = {'resume':'Продолжу отложенное упражнение.',
              'switch':'Пересчитал план с учётом новых наблюдений.'}.get(plan['choice'],'Выберу упражнение.')
    return (reason+' Сначала «'+word+'». Во всём плане новых последовательностей с начала — '+
            str(plan['expected'])+'. На проверку нужно снимков — '+str(plan['cost'])+
            '. Пересмотр модели оплачивается отдельно.')


def describe_topic(d):
    if d['status']=='planned':
        left,right = d['probe'],d['effect']
        one = ', затем '.join(left['actions'])
        two = ', затем '.join(right['actions'])
        return (f"На {len(d['sources'])} предметах получились одинаковые группы по двум признакам. "
                f"Первый — «{left['field']}» после «{one}», второй — «{right['field']}» после «{two}». "
                f"Групп — {len(d['classes'])}. На новом предмете нужно сначала предсказать второй "
                f"результат по первому, затем проверить его отдельно. На пробы нужно снимков — "
                f"{d['cost']}. Пересмотр модели потребует дополнительных снимков, если прогноз изменится.")
    if d['status'] in ('matched','refuted'):
        info = d['topic']
        outcome = 'Прогноз совпал на этой копии.' if d['status']=='matched' else 'Прогноз не совпал.'
        def shown(x):
            return ('да' if x else 'нет') if type(x) is bool else str(x)
        return (f"{outcome} Ожидал «{shown(info['predicted'])}», получил «{shown(info['actual'])}». "
                "Результат относится к этой проверке.")
    return {'insufficient_examples':'Нужны наблюдения хотя бы четырёх других предметов в тех же условиях.',
            'no_relation':'На доступных наблюдениях подходящей связи пока нет.',
            'task_pending':'Сначала нужно закончить поручение.',
            'no_topic':'В этой версии ещё нет такой проверки.',
            'outside':'Получено незнакомое значение. Второй результат по этой связи не предсказывал.',
            'basis_changed':'Основания прежней проверки изменились. Старый вывод применять нельзя.'}.get(
                d['status'],status(d))


def explanation_answer(api,row,scope,query):
    if query[1]=='запомни объяснение выбора':
        d = api.freeze_explanation(row['episode'],scope,budget=int(query[4] or 32),
                                   switch_cost=int(query[5] or 2))
    else:
        d = api.explanation_result(row['episode'],scope)
    state = d['status']
    if state=='recorded':
        p = d['plan']
        return (f"Записал прогноз до проверки. При исходной цене начну с «{p['base']}», "
                f"при бесплатной смене — с «{p['free']}». Наблюдений пока нет.")
    if state in ('supported','refuted','unstable_control'):
        x,y,z = [r['word'][0] for r in d['trials']]
        conclusion = {'supported':'Прогноз подтвердился на этих копиях.',
                      'refuted':'Проверка опровергла прогноз.',
                      'unstable_control':'Поменялся и контрольный выбор. Выделить влияние цены нельзя.'}[state]
        return (f"При исходной цене первая тема — «{x}», при бесплатной смене — «{y}», "
                f"при смене автора посторонней просьбы — «{z}». "+conclusion)
    reasons = {'no_prediction':'Заранее записанного объяснения нет.',
               'pending':'Прогноз записан. Оценки по трём копиям пока нет.',
               'already_recorded':'Объяснение на этой копии уже записано.',
               'equal_prices':'Смена уже бесплатна. Нужна другая исходная цена.',
               'limited_menu':'Рассмотрена лишь часть доступных проб.',
               'basis_changed':'Основания объяснения изменились. Прежний вывод отложен.',
               'no_alternative':'В архиве нет подходящих альтернатив.',
               'budget':'Для пробы не хватает бюджета.',
               'task_pending':'Сначала нужно закончить поручение.',
               'different_conditions':'Условия опыта не совпали с записанными. Вывод отложен.',
               'different_context':'Постороннее сообщение не подходит для сравнения.',
               'missing':'Отсутствует первая проба хотя бы на одной копии.'}
    return reasons.get(state,'Сопоставить первые пробы на трёх копиях не удалось.')


def request_answer(api,row,scope,query):
    log = api.request_history(row['episode'],scope)
    if log['status']!='history':
        return status(log)
    entries = log['requests']
    if not entries:
        return 'На этой копии нет записанных просьб с указанием участников.'
    index = int(query[2] or 0)
    if not query[2] and len(entries)>1:
        return f'В истории этой копии просьб — {len(entries)}. Уточните номер от 1 до {len(entries)}.'
    if query[2] and not 1<=index<=len(entries):
        return 'Просьбы с таким номером на этой копии нет.'
    event = entries[(index or 1)-1]
    who = event['origin']
    role = (f"По записи автор — «{who['author']}», адресат — «{who['recipient']}», "
            f"разговор — «{who['conversation']}». " if event['attributed'] else
            'Привязка сообщения к участникам не подтверждена. ')
    end = {'departed':'Участник вышел из разговора.', 'cancelled':'Просьба отозвана.',
           'unbound':'Использовать эту запись как поручение нельзя.'}.get(
               event['state'],'Актуальность просьбы требует отдельной проверки.')
    def show(frame):
        return ', '.join(f'{k} = {v}' for k,v in frame.items())
    intent = 'Условие — '+show(event['goal'])+'. '
    if query[1]=='что меняет просьба':
        compare = event['comparison']
        if compare['same_actions'] is None:
            intent += 'Сравнить две программы не удалось. '
        else:
            intent += 'При свободном выборе — '+show(compare['free']['goal'])+'. '
            intent += ('Программы совпадают. ' if compare['same_actions'] else 'Программы различаются. ')
    return role+intent+end+' Личное предпочтение по просьбе не установлено.'


def reason_answer(api,row,scope,query):
    if query[1]=='что показала проверка причины выбора':
        d = api.reason_result(row['episode'],scope)
    else:
        budget,fee = int(query[4] or 32),int(query[5] or 0)
        if max(budget,fee)>8192:
            return 'Бюджет и цена смены должны быть в пределах от 0 до 8192.'
        d = api.plan_reason(row['episode'],scope,budget=budget,switch_cost=fee,
                            save=query[1]=='запомни проверку причины выбора')
    state = d['status']
    if state not in ('planned','recorded','distinguished'):
        return {'indistinguishable':'В доступных условиях обе версии дают один и тот же выбор. Причина остаётся неизвестной.',
                'no_contrast':'Не нашёл двух сопоставимых объяснений одинакового выбора.',
                'no_prediction':'Заранее записанного вопроса нет.',
                'already_recorded':'Вопрос на этой копии уже зафиксирован.',
                'pending':'Проверка записана. Наблюдения ещё нет.',
                'basis_changed':'Основания проверки изменились. Прежний вывод отложен.',
                'task_pending':'Сначала нужно закончить поручение.',
                'outside_pair':'Подтверждённое наблюдение не подходит ни к одной из двух версий.',
                'disagreement':'Источники расходятся. Обе версии остаются открыты.',
                'shared_source':'Общее происхождение показаний не позволяет выбрать версию.',
                'unverified':'Выбор наблюдался, но ему не хватает независимого подтверждения.',
                'missing':'Показание не получено. Это не доказывает остановку.',
                'unbound':'Не подтверждены условия исходного опыта.',
                'probe_changed':'Изменился отклик на контрольное действие. Сравнение отложено.',
                'wrong_event':'Показание относится к другому вопросу или опыту.'}.get(state,status(d))

    def show(word):
        return '«'+', затем '.join(word)+'»' if word else 'остановка'

    def basis(h):
        return {'cost':'стоимость пробы','gain':'выигрыш в информации',
                'only_option':'единственный доступный вариант','order':'порядок равных вариантов',
                'continuation':'продолжение прошлой темы','stop':'нехватка бюджета'}[h['initial']['reason']]

    p = d['plan']
    a,b = p['hypotheses']
    if state=='distinguished':
        i = d['within_pair']
        return (f"Наблюдение — {show(d['word'])}. Среди двух версий ему соответствует только версия "
                f"{i+1}. В ней на исходный выбор повлиял следующий фактор — {basis([a,b][i])}. "
                "Вывод зависит от независимости наблюдения и сохранности исходных условий.")
    test = p['selected']
    prefix = 'Записал проверку. ' if state=='recorded' else ''
    command = 'На исходной копии повторить '+show(test['probe']) if test['probe'] else 'Оставить исходную копию как есть'
    return (prefix+f"Исходный выбор {show(a['initial']['word'])} допускает две версии. "
            f"Первая — {basis(a)}, вторая — {basis(b)}. "
            f"{command} и посмотреть на следующий выбор. "
            f"По первой версии — {show(test['words'][0])}, по второй — {show(test['words'][1])}. "
            f"Расход до ответа в худшем случае — {test['cost']}, включая {test['paid']} на подготовку. "
            "Пока это прогноз. Действий не выполнял.")


def criterion_answer(api,row,scope,query):
    other = api.latest(query[4])
    if other['status']!='model':
        return status(other)
    budget,fee = int(query[5] or 32),int(query[6] or 0)
    if max(budget,fee)>8192:
        return 'Бюджет и цена смены должны быть в пределах от 0 до 8192.'
    d = api.compare_choice(row['episode'],scope,other['episode'],budget=budget,switch_cost=fee)
    if d['status']!='compared':
        return {'same_history':'Для сравнения нужны две разные истории.',
                'different_basis':'Не совпадают модель, исходные наблюдения или условия проверки.',
                'changed':'Для сравнения нужны одинаковые условия наблюдения.',
                'different_menu':'Различаются доступные пробы. Изолировать влияние истории не удалось.',
                'limited_menu':'Для сравнения нужен меньший набор проб.',
                'task_pending':'Сначала нужно закончить поручение.',
                'no_alternative':'Не хватает разных прогнозов для выбора.',
                'no_dispute':'Нет спорных продолжений для сравнения.'}.get(d['status'],status(d))
    bank = d['banks'][0]
    def show(choice):
        return '«'+', затем '.join(choice['word'])+'»' if choice['word'] else 'проба не помещается в бюджет'
    first,second = map(show,bank['choices'])
    why = {'budget':'При смене темы одна из проб выходит за бюджет.',
           'price':'При равной пользе повлияла цена смены темы.',
           'tie':'При равной пользе и цене правило предпочло продолжить предыдущую тему.',
           'ties_changed':'Первый выбор совпал, но набор равноценных проб изменился.',
           'stable':'Предыдущая тема не изменила лучший вариант.',
           'unaffordable':'На полезную пробу не хватает бюджета в обеих историях.'}
    msg = [f'В первой истории — {first}, во второй — {second}.',why[bank['history_effect']]]
    if bank['common']:
        msg.append('Общий лучший вариант — «'+', затем '.join(bank['common'][0])+'».')
    elif bank['history_effect']!='unaffordable':
        msg.append('Общего лучшего варианта нет. Нужно уточнить, какое действие действительно выполнили последним.')
    msg.append('Оба решения объясняет одно правило при одинаковых прогнозах. Новых действий не было.')
    return ' '.join(msg)


def priority_answer(d):
    if d['status']!='priority':
        return {'empty':'У этой модели нет отложенных задач.',
                'task_pending':'Сначала нужно закончить проверку поручения.',
                'budget':'На следующий шаг поручения не хватает бюджета.',
                'missing_reference':'Для поручения нужна указанная при постановке независимая проверка.',
                'control_conflict':'Есть противоречие с контрольным наблюдением. Сначала нужна сверка.',
                'no_question':'Пока нет пробы, которая прояснит путь к цели.'}.get(d['status'],status(d))
    step = d['first']
    kind = 'проба' if step['role']=='question' else 'проверка всего пути'
    word = ', затем '.join(step['word']) or 'исходное состояние'
    msg = [f"Сначала поручение. Следующий шаг — {kind} «{word}». Число снимков на этот шаг — {step['cost']}."]
    if d['relation']=='same':
        msg.append('Для занятия нужна та же проба. При успешном чтении она даст данные для обеих задач.')
    elif d['relation']=='prefix':
        msg.append('При успешном чтении начало этой проверки даст и нужные для занятия наблюдения.')
    elif d['relation']=='separate':
        msg.append("Для занятия нужна другая проба «"+', затем '.join(d['study'])+'». Её пока отложу.')
    else:
        msg.append('Свободное занятие для сравнения пока недоступно.')
    cases = d['cases']
    totals = [c['task_first']['total'] for c in cases if c['task_first']['total'] is not None]
    def span(numbers):
        lo,hi = min(numbers),max(numbers)
        return str(lo) if lo==hi else f'от {lo} до {hi}'
    if totals:
        msg.append('Расчётное число снимков на всё поручение в версиях с найденным решением — '
                   +span(totals)+'.')
    if len(totals)<len(cases):
        msg.append('В других версиях полная цена неизвестна.' if totals else 'Полная цена неизвестна.')
    risks = [c for c in cases if c['task_first']['fits'] and c['study_first']
             and c['study_first']['fits'] is False]
    if risks:
        msg.append('Если начать с занятия, можно не уложиться в бюджет.')
    elif totals and max(totals)>d['budget']:
        msg.append('Даже без занятия бюджета может не хватить.')
    charges = [c['delay_charge'] for c in cases if c['delay_charge'] is not None]
    if d['wait_cost'] and charges:
        msg.append('Доплата за ожидание в сравнимых вариантах — '+span(charges)+'.')
    msg.append('Это условный расчёт. Новых наблюдений не было.')
    return ' '.join(msg)


def value_answer(api,row,scope,query):
    """Числовая шкала задаётся только для этого вопроса."""
    from semantic_memory import key
    after = ()
    if query[4]:
        after = tuple(a for a in row['model']['actions'] if key(a)==key(query[4]))
        if len(after)!=1:
            return 'Нужно одно известное действие перед выбором.'
    values = []
    for pair in query[5].split(','):
        hit = re.fullmatch(r'(-?[0-9]{1,10}) *= *(-?[0-9]{1,10})',pair.strip())
        if not hit:
            return 'Укажите пары вида «1 = 2» через запятую.'
        values.append((int(hit[1]),int(hit[2])))
    try:
        d = api.revalue_skill(row['episode'],scope,values,after=after)
    except ValueError:
        return 'Нужны целые оценки для целочисленных результатов, каждый результат укажите один раз.'
    if d['status']=='missing_values':
        return 'Не хватает оценок для следующих результатов — '+', '.join(map(str,d['missing']))+'.'
    if d['status']!='revalued':
        return {'unverified_task':'Нужен проверенный навык с отдельным подтверждением результата.',
                'different_task':'Для сравнения нужна простая задача с одним результатом.',
                'short_horizon':'Прежний навык требует больше одного шага.',
                'task_pending':'Сначала нужно закончить поручение.',
                'basis_changed':'Основание прежнего навыка отозвано.'}.get(d['status'],status(d))
    if not d['choices']:
        return 'По этим оценкам ни одна проба не выигрывает у остановки. Действий не выполнял.'
    options = [f"«{p['actions'][0]}» даёт {p['outcome']}" for p in d['choices']]
    msg = ['По модели '+', '.join(options)+'.']
    if d['verdict']=='tie':
        msg.append('У этих вариантов одинаковая оценка.')
    if d['same_action_new_outcome']:
        msg.append(f"Прежнее действие теперь даёт другой результат. Раньше получал {d['original']['outcome']}.")
    elif not d['repeat_optimal']:
        msg.append('Повтор прежнего действия проигрывает.')
    msg.append('Это прогноз без новой проверки.')
    return ' '.join(msg)


def describe_price(d):
    if d['status']!='priced':
        return {'no_previous':'Пока нет проверенного занятия для сравнения.',
                'task_pending':'Сначала нужно закончить поручение.',
                'budget':'Даже без доплаты на следующую пробу не хватает бюджета.',
                'no_alternative':'Не хватает разных прогнозов для выбора упражнения.',
                'no_separator':'Одна короткая проба пока не проясняет спорные прогнозы.',
                'no_dispute':'Среди рассматриваемых прогнозов нет разногласий.'}.get(d['status'],status(d))
    old,alt = d['previous'],d['alternative']
    if d['reason']=='no_repeat':
        return f'Для темы «{old}» нет полезной пробы в этом списке. Цену повтора сравнить нельзя.'
    if not alt:
        why = ('На другую тему не хватает бюджета.' if d['reason']=='switch_budget'
               else 'Другой полезной темы в списке нет.')
        return f"{why} При доплате за повтор от {d['stop']} ед. придётся остановиться."
    new = alt['word'][0]
    if d['threshold']==0:
        return f'Уже без доплаты за повтор вместо «{old}» выбрал бы «{new}».'
    msg = [f"Для ближайшей пробы сменил бы «{old}» на «{new}» при доплате за повтор от {d['threshold']} ед."]
    if d['reason']=='budget':
        msg.append('Прежний вариант перестанет помещаться в бюджет.')
    else:
        msg.append('При равной пользе и цене выбираю меньше переключений.')
    if d['previous_source']=='required':
        msg.append('Предыдущее упражнение было обязательным.')
    if d['limited']:
        msg.append('Рассмотрена только часть проб.')
    return ' '.join(msg)


def describe_resource(d):
    if d['status']=='no_comparison':
        return 'Нужна проверка рабочего действия с подготовкой и без неё на отдельных копиях.'
    if d['status']=='basis_changed':
        return 'Основание сравнения отозвано. Прежний вывод применять нельзя.'
    if d['status']!='compared':
        return status(d)
    report = d['report']
    if report['restored']:
        start = report['proposal']['chosen'][0]
        text = f'Прямой ход не сработал. После «{start}» ход удался.'
    elif report['direct']:
        text = 'На копии хватило прямого хода.'
    else:
        text = 'Восстановление работы не подтверждено.'
    names = {'effect':'рабочий результат','indicator':'показание индикатора','points':'очки'}
    reasons = [names[k] for k in report['compatible']]
    if len(reasons)>1:
        return text+' Выбор допускает несколько объяснений — '+', '.join(reasons)+'.'
    if not reasons:
        return text+' Ни одно из трёх правил не объясняет выбор.'
    return text+' Из трёх проверенных правил с выбором согласуется только одно — '+reasons[0]+'.'


def describe_choice(d):
    if d['status'] in ('recorded','preview'):
        start = 'Записал прогноз.' if d['status']=='recorded' else 'Предварительное сравнение.'
        def shown(a):
            return '«'+a+'»' if a is not None else 'нет однозначного соответствия'
        p = d['predictions']
        return (f"{start} По названию — {shown(p['name'])}, по одиночному отклику — "
                f"{shown(p['effect'])}. Расчёт в нынешней модели даёт {shown(p['calculated'])}. "
                "Новых проб не делал.")
    if d['status']=='compared':
        def mark(x):
            return 'без прогноза' if x is None else 'совпало' if x else 'не совпало'
        s = d['score']
        note = ' Первоначальный прогноз результата действия был опровергнут.' if d['outcome_refuted'] else ''
        return (f"Занятие началось с «{d['first']}». По названию — {mark(s['name'])}, "
                f"по отклику — {mark(s['effect'])}. По текущему расчёту — {mark(s['calculated'])}. "
                "Этот выбор сам по себе не доказывает устойчивый интерес."+note)
    return {'no_prediction':'В этой истории нет записанного прогноза выбора.',
            'pending':'Прогноз уже записан. Жду следующего занятия.',
            'same_scene':'Нужна другая сцена и другое событие.',
            'basis_changed':'Основания сравнения изменились.',
            'not_free':'Для сравнения нужно занятие, выбранное самостоятельно.',
            'conditions_changed':'Условия выбора изменились. Сравнение отложено.',
            'already_predicted':'На это занятие уже записан другой прогноз.',
            'no_alternative':'В новой сцене пока нет разных прогнозов для выбора занятия.',
            'task_pending':'Есть незавершённое поручение.'}.get(d['status'],status(d))


def describe_pause(d):
    if d['status'] in ('saved','already_saved'):
        start = 'Сохранил выбор' if d['status']=='saved' else 'Этот выбор уже сохранён'
        return start+' до перерыва. Первая проба — «'+', затем '.join(d['plan']['selected'][0])+'».'
    if d['status']=='review':
        before,after = (', затем '.join(d[k]) for k in ('before','after'))
        text = (f'Снова выбрал бы «{after}».' if d['same_word'] else
                f'До перерыва выбрал «{before}», теперь выбрал бы «{after}».')
        if d['intervening']:
            text += f" За это время выполнено упражнений — {d['intervening']}."
        if not d['same_examples']:
            text += ' Изменился набор примеров.'
        if d['recalled']:
            text += ' В недавних записях не хватило примеров. Пересчитал выбор по сохранённым ссылкам.'
        return (text+f" Минимум снимков для проверки на копии с независимым контролем — {d['frames']}. "
                "При сравнении планов новых проб не делал.")
    return {'no_bookmark':'Нет сохранённого выбора для возврата.',
            'no_alternative':'В доступных примерах не нашёл разных прогнозов для сравнения.',
            'task_pending':'Сначала нужно закончить поручение.',
            'basis_changed':'Основания прежнего выбора изменились. Возвращение отложено.'}.get(
                d['status'],status(d))


def topic_answer(info):
    """Объяснять текущий расчёт без догадок о постоянном интересе."""
    actual = info['actual']
    without = info['without_topic']
    msg = [f"Предлагаю начать с «{info['topic']}». При известных версиях план проясняет "
           f"минимум {actual['resolved']} спорных прогнозов."]
    if without['status']=='planned':
        msg.append(f"Без него можно прояснить минимум {without['resolved']}.")
    elif without['status']=='budget':
        msg.append('Другие начала не укладываются в бюджет.')
    else:
        msg.append('Без этого начала подходящего плана в списке нет.')
    if len(actual['starts'])>1:
        msg.append('Есть равноценные начала — '+', '.join(actual['starts'])+'.')
    if info['order_sensitive']:
        msg.append(f"Без учёта предыдущей темы начал бы с «{info['no_previous']['first']}».")
        if not info['price_sensitive'] and info['neutral']['first']!=info['topic']:
            msg.append('При равной пользе и цене я предпочитаю меньше переключений.')
    source = info['previous_source']
    if source in ('required','question','restricted','unknown'):
        msg.append({'required':'Предыдущее упражнение было обязательным.',
                    'question':'Предыдущая проба понадобилась для поручения.',
                    'restricted':'В прошлый раз список был задан извне.',
                    'unknown':'Происхождение прошлого списка неизвестно.'}[source])
        alt = info['from_automatic']
        if info['automatic_topic'] is not None and alt['first']!=info['topic']:
            msg.append(f"Если считать переходы от моего последнего выбора из своего списка, "
                       f"начал бы с «{alt['first']}»." if alt['first'] else
                       'Если считать переходы от моего последнего выбора, бюджета не хватит.')
    if info['price_sensitive']:
        msg.append(f"При бесплатной смене начал бы с «{info['free']['first']}».")
    if info['name_sensitive']:
        msg.append('Порядок названий влияет на выбор при равенстве оценок.')
    peers = info['equal_length']
    if len(peers)>1:
        best = max(v for k,v in peers.items() if k!=info['topic'])
        msg.append(f"За одну пробу той же длины с этим началом можно прояснить "
                   f"{peers[info['topic']]}, с лучшим другим — {best}.")
    else:
        msg.append('Другого начала для сравнения на той же длине нет.')
    if info['limited']:
        msg.append('Рассмотрена только часть доступных проб.')
    msg.append('По такому выбору нельзя установить устойчивый интерес.')
    return ' '.join(msg)


def skill_answer(c,query,rehearse):
    api = InnerWorlds(c.memory)
    if rehearse or query[2]=='для':
        owners = c.select(rehearse[1] if rehearse else query[3])
        if len(owners)!=1 or owners[0].origin['source']['kind'] not in ('scene','display'):
            return 'Нужна одна сохранённая модель с таким именем.'
        owner = owners[0]
        scope = context(owner)
        r = api.latest(name(owner.identity),scope)
    else:
        r = api.latest(query[3])
    if r['status']!='model':
        return status(r)
    episode = r['episode']
    source = episode
    # Упражнение с тем же результатом не закрывает доступ к прежнему навыку.
    # После опровержения продолжать цепочку таким способом уже нельзя.
    while r.get('practice') and r.get('reused_model'):
        source = c.memory.get(source).active('inner_start')[0].data['previous']
        r = c.memory.get(source).active('inner_result')[0].data
    row = api.skill(source)
    if row['status']=='no_skill':
        return 'У этой версии пока нет навыка с полной проверкой пути.'
    if row['status']!='available':
        return 'Отозван навык или его основание. В журнале осталась история проверки.'
    data = row['skill']
    if rehearse:
        if data['reference'] is not None:
            return 'Для повторения нужен также отдельный наблюдатель из исходной проверки.'
        task = dict(data['task'])
        goal = task.pop('goal')
        task['skills'] = [source]
        _,read = observer(c.memory,owner)
        result = api.solve_task(episode,scope,goal,read,**task)
        if result['status']!='verified_on_copy':
            return status(result)
        return ('Проверил весь путь на копии. '+moves(result['proposal'])+
                '. Исходная форма сохранена. Внешнего подтверждения нет.')
    if query[1]=='отзови навык':
        api.withdraw_skill(source,'просьба пользователя')
        return 'Отозвал навык и зависимые способы. Наблюдения сохранил.'
    prefix = 'После действий '+', '.join(data['task']['after'])+' — ' if data['task']['after'] else ''
    note = ('Совпало с отдельной проверкой этой попытки.' if data['external']=='matched'
            else 'Внешнего подтверждения нет.')
    parts = ''
    if data['dependencies']:
        parts = (f" Прежних навыков в основе — {len(data['dependencies'])}. "
                 f"Из опыта взято шагов — {data['reused']} из {len(data['ticks'])}.")
    if data['repair']:
        steps = ', '.join(str(x['step']) for x in data['repair']['changes'])
        parts += ' Шаги с заменой команды — '+steps+'.'
    return 'Проверенный путь на копии. '+prefix+moves(data)+'.'+parts+' '+note


def passage(c,match):
    matches = c.select(match[3])
    if len(matches)!=1 or matches[0].origin['source']['kind'] not in ('scene','display'):
        return 'Нужна одна сохранённая модель с таким именем.'
    owner = matches[0]
    api = InnerWorlds(c.memory)
    scope = context(owner)
    r = api.latest(name(owner.identity),scope)
    if r['status']!='model':
        return status(r)
    size = match[2] or '20'
    goal,via = {size:False},[{size:True}]
    if match[1]:
        _,read = observer(c.memory,owner)
        result = api.solve_task(r['episode'],scope,goal,read,via=via,budget=6144)
        if result['status']!='verified_on_copy':
            return status(result)
        plan = result['proposal']
        note = 'Проверил всю последовательность на копии. '
    else:
        plan = api.plan_task(r['episode'],scope,goal,via=via)
        if plan['status']!='plan':
            return 'В этой модели пока нет пути через оба этапа.'
        note = 'Прогноз для копии. '
    t = plan['milestones'][0]['step']
    stage = 'Сначала проход уже открыт' if not t else 'Проход открыт после шага '+str(t)
    return (note+'Порядок сдвига групп — '+moves(plan)+'. '+stage+
            ', закрыт после шага '+str(len(plan['actions']))+'. Исходную форму не менял.')


def mission_answer(c,query,report):
    from information_memory import Scope
    api = InnerWorlds(c.memory)
    if report and report[1]=='для':
        matches = c.select(report[2])
        if len(matches)!=1 or matches[0].origin['source']['kind'] not in ('scene','display'):
            return 'Нужна одна сохранённая модель с таким именем.'
        r = api.latest(name(matches[0].identity),context(matches[0]))
    else:
        r = api.latest(query[1] if query else report[2])
    if r['status']!='model':
        return status(r)
    if report:
        log = r.get('mission')
        if not log:
            return 'В этой версии ещё нет проверки задачи.'
        if log.get('limited') or log.get('interrupted'):
            if 'needed' not in log:
                return 'Поиск сочетаний прерван. План ещё не проверен.'
            return (f"Проверил {len(log['tested'])} вариантов с учётом прошлых опытов. "
                    f"Поиск не завершён. Следующая проба потребует {log['needed']} снимков.")
        if log['kind']!='verification':
            return 'Получил дополнительный опыт. Целый план ещё нужно проверить.'
        if log['refuted']:
            return 'Обнаружил расхождение на шаге '+str(log['differences'][0])+'. Нужно пересмотреть план.'
        if not log['observed']:
            return 'Проверка задачи не завершена.'
        ext = log['external']
        label = ('Отдельное наблюдение совпало.' if ext=='matched' else
                 'Внешнего подтверждения нет.' if ext=='not_requested' else
                 'Отдельное наблюдение не подтвердило прогноз.')
        return 'На копии все шаги совпали с прогнозом. '+label
    setup = api.memory.get(r['episode']).active('inner_start')[0].data
    goal = named_goal(r['model']['frames'],query[2],query[3])
    if isinstance(goal,str):
        return goal
    plan = api.plan_task(r['episode'],Scope(**setup['scope']),goal)
    if plan['status']!='plan':
        return 'В заданном числе шагов план не найден.'
    if not plan['actions']:
        return 'По модели это условие выполнено в начале.'
    response = ('По модели порядок действий — '+moves(plan)+'. Обязательных промежуточных '
                'состояний в пределах этого поиска — '+str(len(plan['necessary']))+'.')
    if plan.get('subgoal',{}).get('status')=='candidate':
        response += ' '+checkpoint_text(plan)
    return response


def named_goal(frames,field,value):
    from semantic_memory import key
    fields = [k for k in frames[0] if key(k)==key(field)]
    if len(fields)!=1:
        return 'Нужно однозначное измеряемое свойство этой модели.'
    k = fields[0]
    def show(v):
        return ('да' if v else 'нет') if type(v) is bool else key(str(v))
    values = {row[k] for row in frames if show(row[k])==key(value)}
    if len(values)!=1:
        return 'В модели пока нет однозначного результата с таким значением.'
    return {k:values.pop()}


def checkpoint_text(plan,shape=False):
    rule = plan['subgoal']
    def show(v):
        return ('да' if v else 'нет') if type(v) is bool else str(v)
    condition = ', '.join(k+' = '+show(v) for k,v in rule['condition'].items())
    split = len(rule['prepare'])
    text = ('Промежуточная цель по модели — '+condition+'. Сначала '+moves(dict(ticks=plan['ticks'][:split]))+
            ', затем '+moves(dict(ticks=plan['ticks'][split:]))+'.')
    if shape:
        def passage_size(k,v):
            return ('открыть' if v else 'закрыть')+' проход шириной '+k+' % размера модели'
        aim = ' и '.join(passage_size(k,v) for k,v in rule['condition'].items())
        text = ('Промежуточная цель по модели — '+aim+'. Сначала сдвинуть группу '+
                ', затем группу '.join(rule['prepare'])+'. После этого сдвинуть группу '+
                ', затем группу '.join(rule['finish'])+'.')
    if rule.get('previous'):
        text += ' По известным ситуациям это повтор прежней цели.'
    if rule['equivalent_rules']>1:
        text += ' Есть и другие признаки с теми же предсказаниями.'
    return text


def subgoal_answer(c,query):
    from information_memory import Scope
    api = InnerWorlds(c.memory)
    owner = None
    if query.re is PASSAGE_GOAL or query[1]=='для':
        owners = c.select(query[2])
        if len(owners)!=1 or owners[0].origin['source']['kind'] not in ('scene','display'):
            return 'Нужна одна сохранённая модель с таким именем.'
        owner = owners[0]
        scope = context(owner)
        row = api.latest(name(owner.identity),scope)
    else:
        row = api.latest(query[2])
        if 'mission' in row or row['status']=='model':
            scope = Scope(**api.memory.get(row['episode']).active('inner_start')[0].data['scope'])
    if row['status']!='model' and 'mission' not in row:
        return status(row)
    if query.re is REVIEW_SUBGOAL:
        outcome = api.subgoal_result(row['episode'],scope)
    else:
        if row['status']!='model':
            return status(row)
        goal = ({query[3] or '20':True} if owner else
                named_goal(row['model']['frames'],query[3],query[4]))
        if isinstance(goal,str):
            return goal
        if query[1]=='проверь подцель':
            if not owner:
                return 'Для проверки нужен наблюдатель виртуальной копии. В этой беседе доступен прогноз.'
            _,read = observer(c.memory,owner)
            outcome = api.verify_subgoal(row['episode'],scope,goal,read)
        else:
            outcome = api.plan_subgoal(row['episode'],scope,goal)
    state = outcome['status']
    if state=='no_subgoal':
        return {'direct':'По модели достаточно одного действия. Подцель не нужна.',
                'already_met':'По модели цель уже достигнута.',
                'search_limit':'Поиск подцели исчерпал лимит. Путь к результату сохранился.'}.get(
                    outcome['reason'],'Путь есть, но по наблюдениям выделить проверяемую подцель не удалось.')
    if state=='proposed':
        return checkpoint_text(outcome['proposal'],owner is not None)+' Без подготовки такое же продолжение не даёт результата. Это прогноз.'
    if state=='verified_on_copy':
        audit = outcome['audit']
        outcomes = audit['outcomes']
        ready = [r['achieved'] for r in outcomes if r['condition']]
        missing = [r['achieved'] for r in outcomes if not r['condition']]
        note = ' Отдельное наблюдение совпало.' if outcome['external']=='matched' else ' Внешнего подтверждения нет.'
        return (checkpoint_text(audit['proposal'],owner is not None)+
                f" На копиях прогноз совпал во всех проверках ({audit['checked']}). "
                f"При выполненном условии цель достигнута в {sum(ready)} из {len(ready)} случаев, "
                f"без него — в {sum(missing)} из {len(missing)}."+note)
    return {'refuted':'Копия опровергла прогноз. Прежняя запись сохранена.',
            'no_check':'В этой версии ещё нет отдельной проверки подцели.',
            'no_plan':'В пределах срока не нашёл пути к цели.',
            'reference_conflict':'Внешнее наблюдение разошлось с прогнозом.',
            'basis_changed':'Основание проверки больше не действует.'}.get(state,status(outcome))
