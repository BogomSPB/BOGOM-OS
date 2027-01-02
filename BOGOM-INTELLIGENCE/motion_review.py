# SPDX-License-Identifier: AGPL-3.0-only
"""Парные истории на копиях и проверка двух прогнозов по последующим шагам."""
from copy import deepcopy
from dataclasses import asdict, replace
from fractions import Fraction
from itertools import combinations
from math import dist, sqrt

from plan_evidence import aligned, digest
from world_influence import camera_agrees, fault, floor_check, location
from world_intervention import capture, read_floor
from world_model import AXES, ERROR, ZERO, Dynamics, Reading, add, delta, observe, scale, vector

LEGACY = 'bogom.motion-review/1'
SCHEMA = 'bogom.motion-review/2'
NOISE = Fraction(1, 1000)  # Граница одной координаты object_motion в WorldCell.


def separation(left, right):
    """Минимальное расстояние между двумя областями допустимого сдвига."""
    if not vector(left) or not vector(right):
        raise ValueError('invalid paired displacement')
    def gap(a, b):
        return max(0, abs(Fraction(str(a))-Fraction(str(b)))-2*NOISE)
    squared = sum(gap(a, b)**2 for a, b in aligned(left, right))
    return dict(exact_refuted=squared > 0,
                tolerance_refuted=squared > (2*Fraction(str(ERROR)))**2,
                minimum_worst_error_mm=sqrt(squared)/2)


def paths(signal):
    # Две замкнутые петли в разных направлениях. У обеих одинаковые
    # длительность, суммарная команда и проверяемый последний шаг.
    i = max(range(3), key=lambda k: abs(signal[k]))
    # Две единичные стороны под 120°. Проекция площади на каждую
    # координатную плоскость равна 1/2, норма любой частичной суммы ≤ 1.
    u = scale(delta(AXES[i], AXES[(i+1) % 3]), 1/sqrt(2))
    v = scale(delta(AXES[(i+1) % 3], AXES[(i+2) % 3]), 1/sqrt(2))
    return ((u, v, scale(u,-1), scale(v,-1), signal),
            (v, u, scale(v,-1), scale(u,-1), signal))


def extra_paths(signal):
    # В одной наклонной плоскости две компоненты могут взаимно погаситься.
    # Ещё два независимых направления дают четыре сопоставимые истории.
    i = max(range(3), key=lambda k: abs(signal[k]))
    def loop(j):
        a,b = AXES[j % 3], AXES[(j+1) % 3]
        u,v = scale(add(a,b),.5), scale(delta(b,a),.5)
        return u,v,scale(u,-1),scale(v,-1),signal
    return loop(i),loop(i+1)


def collect(cell, q, programs, axis):
    """Только копии ячейки. Каждое движение проходит её штатные ограничения."""
    raw = []
    for path in programs:
        branch = deepcopy(cell)
        if branch is cell or branch.payload is cell.payload or branch.neighbor is cell.neighbor:
            raise ValueError('world branch was not isolated')
        rows = []
        raw.append(rows)
        for k, signal in enumerate(path):
            command = replace(q, signal=signal, sequence=q.sequence+k)
            branch.arm_floor(axis)
            try:
                reading = branch.sample(command)
            except ValueError as exc:
                if str(exc) not in ('fixture boundary', 'fixture interlock', 'curved interlock'):
                    raise
                rows.append(dict(blocked=str(exc)))
                break
            if type(reading) is not Reading or reading.query != command:
                raise ValueError('unexpected motion test response')
            rows.append(dict(reading=asdict(reading), mark=capture(branch), floor=read_floor(branch)))
    return raw


def supported(before, after, hand, item):
    # Две метки округлены до 0,001 мм. К разности добавляется
    # покоординатная погрешность 0,001 мм канала перемещения.
    for name, measured in (('hand', hand), ('target', item)):
        shift = delta(location(after, name), location(before, name))
        if any(abs(x-y) > .002000001 for x,y in zip(measured,shift)):
            return False
    return True


def compare(scope, scene, start, step, sources, q, programs, axis, raw):
    """Сравниваем правила на видимой сетке основания. Причина расхождения неизвестна."""
    if len(raw) != len(programs):
        raise ValueError('missing history branch')
    ends = []
    for path, rows in zip(programs, raw):
        if not rows or len(rows) > len(path):
            raise ValueError('invalid branch length')
        previous, frame = scene, start
        for k, row in enumerate(rows):
            if 'blocked' in row:
                return dict(status='unavailable', reason='branch_blocked')
            expected = replace(q, signal=path[k], sequence=q.sequence+k)
            packet = dict(row['reading'])
            if digest(packet.pop('query')) != digest(asdict(expected)):
                raise ValueError('changed branch command')
            reading = Reading(expected, **packet)
            try:
                current = observe(reading, expected, scope, previous)
            except ValueError:
                return dict(status='unavailable', reason='invalid_branch_observation')
            mark = row['mark']
            problem = fault(mark, start, step+k+1, sources)
            if problem or not camera_agrees(mark, current):
                return dict(status='unavailable', reason=problem or 'inconsistent_position')
            problem = floor_check(row['floor'], frame, mark, axis)
            if problem or mark['other'] != start['other']:
                return dict(status='unavailable', reason=problem or 'other_moved')
            measured = reading.object_motion
            if not supported(frame, mark, reading.encoder, measured):
                return dict(status='unavailable', reason='inconsistent_motion')
            if k == len(path)-1:
                ends.append((frame, measured))
            previous, frame = current, mark
        if len(rows) != len(path):
            raise ValueError('incomplete history branch')
    if any(frame != ends[0][0] for frame,_ in ends[1:]):
        return dict(status='unmatched', reason='different_visible_pose')
    pairs = (dict(witness=[i,j], **separation(ends[i][1], ends[j][1]))
             for i,j in combinations(range(len(ends)),2))
    strongest = max(pairs, key=lambda x:(x['tolerance_refuted'], x['minimum_worst_error_mm']))
    return dict(status='compared', **strongest)


def within(prediction, actual):
    """Диапазон ошибки с учётом погрешности отдельно на каждой оси."""
    e = float(NOISE)
    gaps = [abs(a-b) for a,b in aligned(prediction, actual)]
    if sum(max(0, d-e)**2 for d in gaps) > ERROR**2 + 1e-12:
        return 'miss'
    if sum((d+e)**2 for d in gaps) <= ERROR**2 - 1e-12:
        return 'hit'
    return 'uncertain'


def distance_change(before, after, reading):
    """Знак разности квадратов ошибок в одном и том же измеренном исходе."""
    if not all(vector(v) for v in (before,after,reading)):
        raise ValueError('invalid comparison vectors')
    if before==after or tuple(before)==tuple(after):
        return 'same'
    # Квадраты неизвестной координаты сокращаются. Для оставшейся линейной
    # формы худшее отклонение на параллелепипеде равно сумме по координатам.
    center = width = Fraction(0)
    for old,new,raw in aligned(before,after,reading):
        b,p,y = (Fraction(str(x)) for x in (old,new,raw))
        center += (p-b)*(2*y-b-p)
        width += 2*abs(p-b)*NOISE
    return 'closer' if center>width else 'farther' if center < -width else 'uncertain'


def score(events, key, channel, *, compare_distance=True):
    # Сравниваем только прогнозы, сохранённые до очередного действия.
    counts = dict(corrected=0, harmed=0, missed=0, uncertain=0)
    if compare_distance:
        counts['distance'] = dict(closer=0,farther=0,same=0,uncertain=0,farther_within=0)
    for event in events:
        fact = event['reading'][channel]
        new = within(event['forecast'][key], fact)
        old = within(event['previous_forecast'][key], fact) if 'previous_forecast' in event else new
        counts['corrected'] += old == 'miss' and new == 'hit'
        counts['harmed'] += old == 'hit' and new == 'miss'
        counts['missed'] += new == 'miss'
        counts['uncertain'] += 'uncertain' in (old,new)
        if compare_distance and 'previous_forecast' in event:
            sign = distance_change(event['previous_forecast'][key],event['forecast'][key],fact)
            counts['distance'][sign] += 1
            counts['distance']['farther_within'] += sign=='farther' and old==new=='hit'
    return counts


class MotionReview:
    """Результаты диагностики не разрешают команд и не изменяют историю."""

    def __init__(self, record):
        self.schema = SCHEMA if record is None else record['motion_review']['schema']
        if self.schema not in (SCHEMA,LEGACY):
            raise ValueError('unknown motion review')
        self.saved = None if record is None else record['motion_review']['pairs']
        self.pairs = []

    def before(self, session, q, event):
        version = len(session.versions)
        if version > 1:
            previous = Dynamics(**session.versions[-2]['model'])
            h, p = previous.forward(q.signal)
            event['previous_forecast'] = dict(version=version-1, hand=h, item=p)
        monitor = session.monitor
        if (not monitor.attached or dist(q.signal,ZERO) == 0
                or (self.pairs and self.pairs[-1]['version'] == version)):
            return
        start = monitor.rows[-1]['raw']['before']
        programs = paths(q.signal) + extra_paths(q.signal)
        axis = scale(q.signal, 1/dist(q.signal,ZERO))
        key = digest([self.schema, monitor.binding, monitor.rows[-1]['key'], start,
                      session.versions[-1], programs])
        saved = None
        if self.saved is not None:
            index = len(self.pairs)
            if index >= len(self.saved) or self.saved[index]['key'] != key:
                raise ValueError('foreign motion review')
            saved = self.saved[index]['raw']
            if type(saved) is not list:
                raise ValueError('invalid motion review')
        raw = []
        for count in (2,4):
            if saved is not None:
                raw = saved[:count]
            else:
                raw.extend(collect(monitor.stand.cell, q, programs[count-2:count], axis))
            verdict = compare(session.scope, session.scene, start, len(session.steps),
                              monitor.sources, q, programs[:count], axis, raw)
            if verdict['status'] != 'compared' or verdict['tolerance_refuted']:
                break
        pair = dict(key=key, version=version, sequence=q.sequence, raw=raw, result=verdict)
        event['motion_pair'] = digest(pair)
        self.pairs.append(pair)

    def report(self, data):
        verified = {}
        for row in data['influence']['checks']:
            if row.get('verified'):
                s = row['sequence']
                raw = row['raw']
                reading = data['events'][s-1]['reading']
                verified[s] = supported(raw['before'], raw['after'],
                                        reading['encoder'], reading['object_motion'])
        by_version = {r['version']:r['result'] for r in self.pairs}
        reviews = []
        for n, version in enumerate(data['versions'], 1):
            sequences = [s for s in data['steps'] if s in verified and s > version['tests_through']
                         and data['events'][s-1]['forecast']['version'] == n]
            disputed = [s for s in sequences if not verified[s]]
            settled = [data['events'][s-1] for s in sequences if verified[s]]
            hand = score(settled, 'hand', 'encoder',compare_distance=self.schema==SCHEMA)
            item = score(settled, 'item', 'object_motion',compare_distance=self.schema==SCHEMA)
            pair = by_version.get(n, {})
            if disputed:
                state = 'conflicting_measurements'
            elif pair.get('tolerance_refuted'):
                state = 'insufficient_features'
            elif hand['harmed'] or item['harmed']:
                state = 'regressed'
            elif hand['missed'] or item['missed']:
                state = 'missed'
            elif any(r.get('distance',{}).get('farther_within') for r in (hand,item)):
                state = 'precision_loss'
            elif (len(settled) < 2 or hand['uncertain'] or item['uncertain']
                  or pair.get('status') != 'compared'):
                state = 'insufficient_evidence'
            elif n == 1 or not version.get('replaced'):
                state = 'consistent'
            elif hand['corrected'] or item['corrected']:
                state = 'improved'
            else:
                state = 'no_demonstrated_gain'
            reviews.append(dict(version=n, status=state, observations=len(settled),
                                hand=hand, item=item, disputed=disputed))
        return dict(schema=self.schema, pairs=self.pairs, versions=reviews, command_ready=False,
                    virtual_attempts=sum(len(path) for p in self.pairs for path in p['raw']))
