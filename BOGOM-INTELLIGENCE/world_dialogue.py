# SPDX-License-Identifier: AGPL-3.0-only
"""Ответы по измерениям рабочего стола и отдельным опытам в виртуальной ячейке."""
import math
import secrets
import sqlite3

from experiment_dialogue import ru
from world_fixture import WorldCell
from world_memory import Worlds

START={'построй модель мира и тела':('motor','wall'),
       'построй модель мира':('motor','wall'),
       'проверь модель мира':('compensated','arriving'),
       'проверь прогноз движения':('contact','tall')}
EMPTY='Пока нет сохранённого опыта. Скажи «Построй модель мира и тела».'


def influence(r,question=''):
    a=r.get('influence')
    if not a:
        return 'В этом опыте нет независимой проверки влияния. По одной траектории причину движения установить нельзя.'
    lead='На виртуальном стенде '
    if a['status']=='no_action':
        return lead+'команд на перемещение не было. Приписать себе движение не могу.'
    if a['status']!='supported':
        reason={
            'identity_changed':'метка предмета сменилась',
            'changed_since_check':'после проверки положение изменилось',
            'other_moved':'команда затронула соседний предмет',
            'endpoint_conflict':'шкала на образце расходится с измерением на основании',
            'missing_endpoint':'утрачено текущее показание шкалы на образце',
            'source_changed':'изменился источник показаний',
            'floor_conflict':'след на поверхности расходится с траекторией',
            'unbound_floor':'не удалось проверить след на поверхности',
            'no_floor_motion':'на поверхности нет различимого следа движения',
            'position_conflict':'камера и метка предмета показали разные положения',
            'background_only':'предмет сдвинулся и без моей команды на ту же величину',
            'no_effect':'не заметил сдвига от моей команды',
            'no_result':'влияние заметно, но предмет остался на месте',
            'uncoupled_response':'движение сохранилось при отключении передачи',
            'shared_origin':'у измерений общий источник',
            'challenge_failed':'новые команды не подтвердили связь с предметом',
            'ambiguous_identity':'не удалось различить два экземпляра',
        }.get(a['reason'],'не хватило независимых наблюдений')
        return lead+reason+'. Не могу подтвердить, что переместил нужный предмет.'
    if a['goal_reason']=='goal_without_input':
        return lead+'я повлиял на движение предмета, но и без команд он оказался бы у цели.'
    if a['goal_reason']=='goal_margin':
        return lead+'движение связано с моими командами. Погрешность не позволяет судить о доставке.'
    distance=math.dist(a['difference_without_commands_mm'],(0.,0.,0.))
    if 'без твоих команд' in question:
        return (f"Без команд в этой виртуальной сцене до цели оставалось бы {ru(a['passive_distance_mm'])} мм. "
                f"С моими командами осталось {ru(r['distance_mm'])} мм.")
    if question.startswith('как '):
        return (lead+'я сравнил движение с тем, что произошло бы без команд и при разомкнутой передаче. '
                'На каждом шаге я сверял метку и след на поверхности, проверял движение соседнего предмета. '
                f'Разница конечных положений с командами и без них составила {ru(distance)} мм.')
    return ('Команды повлияли на выбранный предмет на виртуальном стенде. '
            +('Без них он не достиг бы цели.' if a['reached_by_action'] else 'До цели я не дошёл.'))


def summary(r):
    if r['reason']=='unverified influence' or (r['status']=='reached' and
            not r.get('influence',{}).get('reached_by_action')):
        return influence(r)
    if r['status']!='reached':
        return 'На виртуальном стенде остановился до цели. Сохранил наблюдения для проверки.'
    verified=' Заново проверил сохранённую модель.' if r['versions'][0]['reused'] else ''
    repairs=sum(bool(change['replaced']) for change in r['changes'])
    return (f"На виртуальном стенде я оценил, как команда двигает кисть и как кисть двигает предмет.{verified} "
            f"Доставил предмет к цели за {len(r['steps'])} шагов. "
            f"Отклонение от цели — {ru(r['distance_mm'])} мм. Исправлений модели — {repairs}.")


def explain(r):
    review=r.get('motion_review')
    if not r['changes']:
        text='На виртуальном стенде модель во время опыта не менялась.'
    else:
        change=r['changes'][-1]
        if not change['replaced']:
            text='Повторные пробы не подтвердили устойчивого изменения. Сохранил прежнюю модель.'
        else:
            part=' и '.join({'body':'отклик кисти на команду','contact':'отклик предмета на ход кисти'}[k]
                              for k in change['replaced'])
            text=(f"На виртуальном стенде после шага №{change['after_steps']} я заново оценил {part}. "
                  f"На трёх пробах максимальная ошибка прежней версии составила {ru(change['old_max_mm'])} "
                  f"мм, новой — {ru(change['new_max_mm'])} мм.")
    if not review or not review['versions']:
        return text
    last=review['versions'][-1]
    result=next((p['result'] for p in review['pairs'] if p['version']==last['version']),{})
    if result.get('tolerance_refuted'):
        return text+' В двух копиях с разной предысторией один прогноз не мог уложиться в допуск для обеих.'
    if result.get('exact_refuted'):
        text+=' При одинаковой видимой позе одна команда дала разные отклики. Превышение допуска этим не доказано.'
    if last['status']=='improved':
        hand=last['hand']['corrected']
        item=last['item']['corrected']
        counts=[]
        if hand:
            counts.append(f'для кисти — {hand}')
        if item:
            counts.append(f'для предмета — {item}')
        return (text+f" Я сравнил оба прогноза на следующих шагах. Проверено шагов — {last['observations']}. "
                +"Число исправленных промахов "+", ".join(counts)+".")
    return text+{
        'conflicting_measurements':' Показания о движении расходятся. Проверить пользу поправки пока не удалось.',
        'insufficient_evidence':' Для оценки результата пока недостаточно подтверждённых наблюдений.',
        'no_demonstrated_gain':' На следующих шагах преимущество новой версии не подтвердилось.',
        'regressed':' На следующих шагах новая версия ошиблась там, где прежняя укладывалась в допуск.',
        'precision_loss':' Оба прогноза укладывались в допуск, но в части проверок новый оказался дальше от результата. Не переношу эту версию в следующий опыт.',
        'missed':' При движении прогноз вышел за пределы допуска.',
        'consistent':' На проверенных шагах прогноз укладывался в допуск.',
    }[last['status']]


def routes(r):
    if r['status']!='reached':
        return summary(r)
    for event in r['events']:
        if 'plan' not in event:
            continue
        options=event['plan']['options']
        if not options[0]['rejected']:
            continue
        moved=' Заметил изменение сцены и пересчитал путь.' if r['scene_updates'] else ''
        what='кисти' if options[0]['rejected']=='body' else 'предмета'
        count=sum(not o['rejected'] for o in options)
        return (f'На виртуальном стенде прямой путь для {what} проходил слишком близко к препятствию.{moved} '
                f'Сравнил маршруты. Всего вариантов — {len(options)}, из них с достаточным зазором — {count}. '
                'Выбрал обход с учётом длины хода кисти, величины команд и числа шагов. После каждого шага сверял прогноз с измерениями.')
    if not r['steps']:
        return 'На виртуальном стенде не сделал ни одного шага.'
    return 'На виртуальном стенде прямой путь был свободен. После каждого шага я проверял положение кисти и предмета.'


def answer_world(brain,raw,normalized):
    text=normalized.replace('ё','е')
    if any(c in raw for c in '«»"“”'):
        return None
    if text in ('куда движется твое тело','что ты видишь в своей модели мира','где ты будешь через четверть секунды'):
        live=getattr(brain,'desktop_model',None)
        return live.describe() if live else 'Сейчас нет свежего измерения моего тела на экране.'
    launch=START.get(text)
    if launch or text in ('покажи модель мира','покажи модель мира и тела','что ты знаешь о модели мира'):
        show=summary
    elif text in ('ты действительно сдвинул предмет','ты сдвинул нужный предмет',
                  'ты действительно переместил нужный предмет','как ты проверил свое влияние',
                  'как ты проверил что сдвинул нужный предмет','что изменилось без твоих команд',
                  'что было бы без твоих команд','ты повлиял на движение предмета'):
        show=lambda record: influence(record,text)
    elif text in ('какую ошибку ты исправил','как ты исправил ошибку','что ты исправил в модели мира',
                  'как ты проверил исправление прогноза','помогло ли исправление прогноза'):
        show=explain
    elif text in ('как ты выбрал маршрут','почему ты выбрал этот путь','сравни варианты движения'):
        show=routes
    else:
        return None
    if launch and '?' in raw:
        return 'Для запуска дай прямую команду без вопросительного знака.'
    if launch and (not brain.enabled or brain.phase in ('disabled','paused','waiting_core','error')):
        return 'Сейчас обучение приостановлено. Пробы не запускаю.'
    try:
        if launch:
            change,layout=launch
            cell=WorldCell('parallel',secrets.token_hex(10),444,change=change,layout=layout,
                           noise=secrets.randbits(62))
            result=brain.imagine(cell.scope,cell.sample,journal=Worlds(brain.folder))
        elif (brain.folder/'world-v1.sqlite3').exists():
            result=Worlds(brain.folder).latest()
        else:
            return EMPTY
        if result and getattr(brain, 'semantics', None) is not None:
            brain.semantics.report = ('world', result)
        return show(result) if result else EMPTY
    except (ValueError,TypeError,KeyError,IndexError,OverflowError,OSError,RecursionError,sqlite3.Error):
        return 'Не смог проверить измерения или журнал модели мира. Вывод отложил.'
