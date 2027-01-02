# SPDX-License-Identifier: AGPL-3.0-only
"""Чтение локальных результатов и явный запуск отдельной симуляции."""
import re
import secrets
import sqlite3

from body_fixture import BodyCell
from body_memory import BodyJournal
from concept_dialogue import NAMES
from experiment_dialogue import ru

EMPTY='Проверок тела пока нет. Скажи «Изучи границы своего тела».'
START={'изучи границы своего тела':'parallel','изучи свое тело':'parallel',
       'исследуй свое тело':'parallel','изучи трехпальцевый захват':'tendon',
       'изучи виртуальную кисть':'hand','проверь границы кисти':'hand'}


def motion_text(r):
    axes=r['axes']
    linked=[a for a in axes if a['state']=='linked']
    message=(f"На виртуальном стенде сейчас {NAMES[r['bench']['body']]}. "
             f"Для {len(linked)} из {len(axes)} приводов я нашёл по одной метке, "
             "которая повторяла ход привода и останавливалась при его отключении.")
    if linked:
        a=linked[0]
        lo,hi=a['negative'],a['positive']
        message+=f" У привода №{a['axis']+1} наблюдал ход от {ru(lo['mm'])} до {ru(hi['mm'])} мм."
        if lo['plateau'] and hi['plateau']:
            message+=' По обе стороны дальнейшее увеличение сигнала уже не меняло положение в пределах точности датчика.'
        else:
            message+=' По крайней мере в одном направлении данных для определения предела хода недостаточно.'
    if len(linked)<len(axes):
        message+=' Остальные каналы однозначно определить не смог.'
    return message+' Это проверенный диапазон в симуляции.'


def weight_text(r):
    w=r['weight']
    g=w['tests'][0]['load']
    start=('Предмет двигался вместе с кистью. ' if w['observed_following']
           else 'Совместное движение не подтверждено. ')
    if 'weight_n' in g:
        start+=(f"При первой пробе из {ru(g['weight_n'])} Н на запястье пришлось "
                f"{ru(max(0.,g['wrist_n']))} Н, на опору — {ru(max(0.,g['plate_n']))} Н. ")
    return 'На виртуальном стенде проверил передачу веса. '+start+{
        'contact_supported':'При размыкании контакта и отключении привода предмет оставался на опоре. В этих пробах вес несла кисть.',
        'external_support':'Вес несла внешняя опора. Засчитывать этот подъём кисти нельзя.',
        'shared_load':'Кисть и внешняя опора делили нагрузку.',
        'unknown':'Установить источник действия по этим данным не удалось.'
    }[w['attribution']]


def law_text(r):
    law=r['law']
    point=law.get('target_check')
    if point and point['status'] in ('refuted','uncertain'):
        reason=('показания опровергли прогноз' if point['status']=='refuted'
                else 'точности показаний недостаточно для проверки прогноза')
        return (f"На виртуальном стенде при сжатии на {ru(point['depth_mm'],2)} мм "
                f"{reason}. Сохранённую формулу здесь применять нельзя.")
    if law['status']!='validated':
        return 'Для упругой накладки на виртуальном стенде пока нет зависимости, прошедшей проверку.'
    def label(term):
        if term.startswith('hinge'):
            return 'max(0, x − 0,'+term[-1]+')'
        return {'x':'x','x^2':'x²','x^3':'x³','sqrt(x)':'√x','x^1.5':'x√x'}[term]
    formula=' + '.join(f'{ru(c,4)}·{label(term)}' for term,c in law['terms'])
    test=law['tests'][-1]
    lead='Заново проверил сохранённую зависимость' if law['prior'] else 'Подобрал зависимость'
    message=(f"{lead} для упругой накладки на виртуальном стенде. F ≈ {formula}. "
             "Здесь x — сжатие в миллиметрах, F — сила в ньютонах. "
             f"При {ru(test['depth_mm'],2)} мм ожидал {ru(test['expected_n'],4)} Н, "
             f"измерил {ru(test['measured_n'],4)} Н. ")
    if point:
        message+=(f"При сжатии на {ru(point['depth_mm'],2)} мм прогноз "
                  f"{ru(point['forecast_n'],5)} Н подтвердился в пределах допуска. ")
    if 'confirmed_levels' in law:
        depths=', '.join(ru(j/20,2) for j in law['confirmed_levels'])
        message+=f"Подтверждённые глубины в мм — {depths}. "
    else:
        message+='В старой записи проверены четыре контрольные глубины. '
    return message+'Между проверенными точками точность неизвестна.'


def differences(r):
    check=r['weight']['prior_check']
    if not check:
        return 'Для сравнения нужны две проверки одного виртуального тела.'
    a,b=check['drive_changed'],check['contact_changed']
    if a and b and check['total_error_mm']<=.02:
        return ('Предмет пришёл в прежнее положение, но изменились сразу две зависимости. '
                'Кисть по-другому реагирует на сигнал, а предмет — на фактическое движение кисти.')
    first='изменился' if a else 'остался в пределах допуска'
    second='изменился' if b else 'остался в пределах допуска'
    return ('На виртуальном стенде отклик кисти на сигнал '+first+
            '. Отклик предмета на движение кисти '+second+'.')


def answer_body(brain,raw,normalized):
    text=normalized.replace('ё','е')
    if text in ('где границы твоего тела на экране','где твои границы на экране',
                'какую часть экрана ты занимаешь','где заканчивается твое тело на экране'):
        box=getattr(brain,'desktop_outline',None)
        if not box:
            return 'Сейчас нет свежего измерения границ моих частиц на экране.'
        left,bottom,right,top=box
        return (f"На этом экране облако моих частиц занимает по ширине от {left:.0%} до {right:.0%}, "
                f"по высоте от {bottom:.0%} до {top:.0%}, считая от нижнего левого угла. "
                "Это внешняя рамка проекции. Внутри неё бывают пустые места.")
    launch=START.get(text)
    target=None
    requested=re.fullmatch(r'проверь сжатие на ([01])(?:[.,]([0-9]{1,2}))? мм[.!]?',raw.strip().lower())
    if requested:
        value=int(requested[1])*100+int((requested[2] or '').ljust(2,'0'))
        if value>150 or value%5:
            return 'Выбери сжатие от 0 до 1,50 мм с шагом 0,05 мм.'
        launch='parallel'
        target=value//5
    if text in ('где границы твоего тела','покажи границы своего тела','какие части тела ты контролируешь'):
        show=motion_text
    elif text in ('какую закономерность ты открыл','какие физические закономерности ты открыл',
                  'покажи закон сжатия','как сила зависит от сжатия'):
        show=law_text
    elif text in ('кто держал предмет','кто нес вес','кто поднял предмет','ты сам поднял предмет'):
        show=weight_text
    elif text in ('что изменилось в твоем теле','что изменилось в движении кисти'):
        show=differences
    elif launch:
        show=motion_text if target is None else law_text
    else:
        return None
    if any(c in raw for c in '«»"“”'):
        return None
    if launch and '?' in raw:
        return 'Для запуска дай прямую команду без вопросительного знака.'
    if launch and (not brain.enabled or brain.phase in ('disabled','paused','waiting_core','error')):
        return 'Сейчас обучение приостановлено. Пробы не запускаю.'
    try:
        db=BodyJournal(brain.folder)
        if launch:
            # При повторе на этом же устройстве сохраняется механика, шум новый.
            cell=BodyCell(launch,secrets.token_hex(10),{'parallel':181,'tendon':182,'hand':183}[launch],
                          surface={'parallel':0,'tendon':1,'hand':3}[launch],noise=secrets.randbits(62))
            result=brain.discover_body(cell.bench,cell.sample,journal=db,target_level=target)
        else:
            result=db.latest()
        return show(result) if result else EMPTY
    except (ValueError,TypeError,KeyError,IndexError,OverflowError,OSError,RecursionError,sqlite3.Error):
        return 'Не удалось проверить журнал тела или измерения. Вывод использовать не буду.'
