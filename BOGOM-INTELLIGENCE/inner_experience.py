# SPDX-License-Identifier: AGPL-3.0-only
"""Поиск прежней проверки для конкретной задачи на новой копии."""
from inner_detour import assess
from inner_future import verify_cost
from inner_memory import term
from inner_route import VERSION as TASK
from inner_skills import Index, VERSION as SKILL
from semantic_memory import digest, encode

VERSION = 'world-experience/1'


def same_record(index,source,cue):
    """После паузы и перед каждым чтением нужен именно выбранный факт."""
    rows = index.get(source).active('inner_skill')
    return (cue['version']==VERSION and len(rows)==1 and rows[0].number==cue['number']
            and rows[0].when==cue['when'] and source==cue['source']
            and digest(rows[0].data)==cue['record'])


def verified(item,start,result,plan):
    """Пересечь запись навыка с первичным опытом, включая внешний ответ."""
    marks = item.active('inner_skill')
    if len(marks)!=1 or marks[0].term!=SKILL:
        return None
    mark = marks[0]
    saved = mark.data
    audit = result['mission']
    review = result.get('review')
    task = plan['task']
    actions = plan['actions']
    word = task['after']+actions
    if (result['status']!='model' or not actions or plan.get('version')!=TASK
            or audit['kind']!='verification' or not audit['observed'] or audit['refuted']
            or audit['external']!='matched' or not audit['reference'] or audit['word']!=word
            or not review or review['differences'] or mark.number<=item.active('inner_result')[0].number):
        return None
    frames = review['observed']
    ticks = [start.get('groups',{}).get(a,a) for a in actions]
    if (saved['scope']!=start['scope'] or saved['roots']!=start['roots']
            or saved['model']!=digest(result['model']) or saved['external']!='matched'
            or saved['reference']!=audit['reference'] or encode(saved['task'])!=encode(task)
            or saved['ticks']!=ticks or len(frames)!=len(word)+1
            or encode(saved['frames'])!=encode(frames[len(task['after']):])
            or encode(frames)!=encode([p['frame'] for p in plan['steps']])
            or assess(task,frames)[0]!='hit'):
        return None
    plans = item.active('inner_reference_plan')
    replies = item.active('inner_reference')
    if len(plans)!=1 or len(replies)!=1 or not plans[0].number<replies[0].number<mark.number:
        return None
    q = plans[0].data['request']
    row = replies[0].data
    raw = row.get('response')
    if (row['status']=='accepted' and raw and raw['scope']==q['scope']==start['scope']
            and raw['root']==q['root']==audit['reference'] and raw['ticket']==q['ticket']
            and q['episode']==item.identity and q['actions']==word
            and all(raw.get(k) is True for k in ('reset','linked','at_outcome','same_path'))
            and encode(raw['frames'])==encode(frames)
            and raw['applied']==[start.get('groups',{}).get(a,a) for a in word]):
        return mark


def remembered(api,episode,setup,samples,spec=None,*,budget=None):
    """Индекс названия указывает куда смотреть. Достоверность проверяется по эпизоду.

    Дата записи и число напоминаний не заменяют проверки. При нескольких
    вариантах предпочитаем согласие с уже измеренным началом и меньшую цену.
    """
    with api.memory.transaction() as db:
        index = Index(api.memory,db)
        current = index.get(episode)
        name = current.origin['title']
        boundary = current.active('inner_start')[0].number
        # Сначала по by_term находим нужную модель, затем по by_episode её
        # проверки. Глобальное окно подсказок для составления планов не меняем.
        rows = db.execute(
            "SELECT s.episode FROM meanings s WHERE s.kind='inner_start' AND s.term=? AND s.id<? "
            "AND EXISTS (SELECT 1 FROM meanings p WHERE p.episode=s.episode AND p.id<? "
            "AND p.kind IN ('inner_intention','inner_detour_intent','inner_skill')) "
            "ORDER BY s.id DESC",(term(name),boundary,boundary))
        best = rank = None
        completed = set()
        wanted = encode(spec) if spec is not None else None
        scope = setup['scope']
        for token, in rows:
            index.cache.clear()
            item = index.get(token)
            old = item.active('inner_start')[0].data
            if (item.origin['title']!=name or old['scope']['event']==scope['event']
                    or dict(old['scope'],event=scope['event'])!=scope
                    or any(old.get(k)!=setup.get(k) for k in ('version','roots','actions','groups'))):
                continue
            results = item.active('inner_result')
            result = results[0].data if len(results)==1 else {}
            audit = result.get('mission',{})
            plan = audit.get('proposal',{})
            if audit.get('kind')!='verification':
                # Незаконченная или отвергнутая проверка той же задачи
                # закрывает более ранние советы до следующего успеха.
                detours = item.active('inner_detour_intent')
                intentions = item.active('inner_intention')
                if token in completed:
                    continue
                if detours:
                    plan = detours[0].data['seed']
                elif intentions and not results:
                    plan = intentions[0].data.get('proposal',{})
                else:
                    continue
            task = plan.get('task')
            if not task or task.get('skills') is not None:
                continue
            request = encode(task)
            if wanted is not None and wanted!=request:
                continue
            if best and request!=encode(best['task']):
                return None  # Без явно заданной цели нельзя выбирать между поручениями.
            if (audit.get('kind')!='verification' or not index.available(token)
                    or audit.get('external')!='matched'):
                break
            mark = verified(item,old,result,plan)
            if not mark or mark.number>=boundary:
                break
            if plan.get('detour'):
                completed.add(plan['detour']['episode'])
            word = tuple(task['after']+plan['actions'])
            cost = verify_cost(word)
            if budget is not None and cost>budget:
                continue
            frames = result['review']['observed']
            if {k:type(v) for k,v in frames[0].items()}!={k:type(v) for k,v in samples[()].items()}:
                continue
            # Учитываем только совместно прочитанные кадры с тем же префиксом.
            known = [i for i in range(len(word)+1) if word[:i] in samples]
            conflicts = [i for i in known if encode(samples[word[:i]])!=encode(frames[i])]
            if spec is not None and word in samples:
                # Полностью известный неудачный исход не надо покупать снова.
                if assess(task,[samples[word[:i]] for i in range(len(word)+1)])[0]!='hit':
                    continue
            score = (len(conflicts),cost,-len(known))
            if best and score>=rank:
                continue
            cue = dict(version=VERSION,source=token,number=mark.number,when=mark.when,
                       record=digest(mark.data),event=old['scope']['event'],target=episode,
                       position=boundary,word=list(word),expected='hit',price=cost,
                       compared=known,conflicts=conflicts,reference=audit['reference'],
                       alternative=dict(kind='no_failed_method'),executable=False)
            best = dict(kind='skill',source=token,task=task,actions=plan['actions'],
                        expected=mark.data['frames'],reference=audit['reference'],experience=cue)
            rank = score
        return best
