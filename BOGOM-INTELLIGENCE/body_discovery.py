# SPDX-License-Identifier: AGPL-3.0-only
"""Границы управляемого движения, передача веса и закон податливости виртуального тела."""
from __future__ import annotations
from dataclasses import dataclass,asdict
import math
from statistics import median

from load_evidence import balance_load
from response_law import discover, scoped_law

LEGACY='bogom.body-discovery/1'
SCHEMA='bogom.body-discovery/2'
CALIBRATION='isolated-elastic-bench/1'
POSITION_ERROR=.002  # мм, каждый канал отдельно


@dataclass(frozen=True)
class Bench:
    session: str
    body: str
    drives: int
    markers: int
    calibration: str=CALIBRATION
    mode: str='virtual'

    def __post_init__(self):
        if (self.calibration!=CALIBRATION or self.mode!='virtual'
                or type(self.drives) is not int or not 1<=self.drives<=6
                or type(self.markers) is not int or not self.drives<=self.markers<=16
                or any(type(s) is not str or not s.isascii() or not s.isalnum() or not 1<=len(s)<=48
                       for s in (self.session,self.body))):
            raise ValueError('invalid virtual bench')

    def scope(self):
        return [self.calibration,self.body,self.drives,self.markers]


@dataclass(frozen=True)
class Probe:
    session: str
    body: str
    sequence: int
    kind: str
    channel: int
    level: int
    isolated: bool
    contact: bool


@dataclass(frozen=True)
class Feedback:
    probe: Probe
    encoders_mm: list
    markers_mm: list
    restored_mm: float
    depth_mm: float=0.
    pressure_n: float=0.
    hand_mm: float=0.
    target_mm: float=0.
    wrist_n: float|None=None
    plate_n: float|None=None


def finite(x):
    return type(x) in (int,float) and math.isfinite(x)


def validate(r,q,spec):
    if (type(r) is not Feedback or type(r.probe) is not Probe or r.probe!=q
            or type(r.probe.sequence) is not int or type(r.probe.level) is not int
            or type(r.probe.channel) is not int or type(r.probe.isolated) is not bool
            or type(r.probe.contact) is not bool):
        raise ValueError('stale or foreign feedback')
    for vector,n in ((r.encoders_mm,spec.drives),(r.markers_mm,spec.markers)):
        if type(vector) is not list or len(vector)!=n or any(not finite(v) or abs(v)>4 for v in vector):
            raise ValueError('invalid displacement channels')
    if not finite(r.restored_mm) or abs(r.restored_mm)>POSITION_ERROR:
        raise ValueError('rest position changed')
    if not all(finite(v) and abs(v)<=4 for v in (r.hand_mm,r.target_mm,r.depth_mm,r.pressure_n)):
        raise ValueError('invalid measurement')
    if q.kind=='pad' and abs(r.depth_mm-q.level/20)>.00001:
        raise ValueError('uncontrolled indentation')
    if q.kind!='pad' and (r.depth_mm or r.pressure_n):
        raise ValueError('unexpected plate contact')
    if q.kind=='motion':
        if any(abs(v)>POSITION_ERROR for i,v in enumerate(r.encoders_mm) if q.isolated or i!=q.channel):
            raise ValueError('uncontrolled actuator')
    if q.kind=='lift':
        if q.isolated and abs(r.hand_mm)>POSITION_ERROR:
            raise ValueError('wrist isolation failed')
        if any(v is not None and (not finite(v) or not -.001<=v<=10) for v in (r.wrist_n,r.plate_n)):
            raise ValueError('invalid force channels')


def map_motion(bench,ask):
    """Проверяем изолированный привод, его соседа, оба направления и достижимый ход."""
    paths=[]
    records=[]
    for i in range(bench.drives):
        rows=[]
        for level in (-4,4):
            rows.append(ask('motion',i,level,isolated=True))
        bounds=[]
        for sign in (-1,1):
            values=[]
            for level in (2,4,6,8,10,12,14,16):
                frame=ask('motion',i,level*sign)
                rows.append(frame)
                v=frame.encoders_mm[i]*sign
                if v < -POSITION_ERROR or (values and v<values[-1]-2*POSITION_ERROR):
                    raise ValueError('non-monotone actuator')
                values.append(v)
                # Два последовательных увеличения без различимого движения.
                if len(values)>=3 and max(values[-3:])-min(values[-3:])<=2*POSITION_ERROR:
                    break
            bounds.append(dict(mm=sign*max(0.,max(values)),plateau=(
                max(values[-3:])-min(values[-3:])<=2*POSITION_ERROR)))
        for level in (4,-4):
            rows.append(ask('motion',i,level))
        records.extend(rows)
        paths.append(dict(axis=i,negative=bounds[0],positive=bounds[1]))
    for axis in paths:
        i=axis['axis']
        # Учитываем в том числе кадры, где движется другой привод.
        candidates=[m for m in range(bench.markers) if all(
            abs(r.markers_mm[m]-r.encoders_mm[i])<=2*POSITION_ERROR for r in records)]
        if min(abs(axis[name]['mm']) for name in ('negative','positive'))<.04:
            state='no_response'
        elif len(candidates)==1:
            state='linked'
        else:
            state='ambiguous' if candidates else 'untracked'
        axis.update(state=state,marker=candidates[0] if state=='linked' else None,
                    candidates=candidates if state!='no_response' else [])
    return paths


def compare_links(links,sample):
    """Два остатка относительно независимых измерений. Оцениваем в мм."""
    if not links:
        return None
    h,t=sample['hand_mm'],sample['target_mm']
    actual=sample['level']/10
    arm=actual*links['drive']
    item=h*links['contact']
    # С учётом погрешности отсчёта и переноса ошибки калибровки.
    return dict(hand_error_mm=abs(h-arm),object_error_mm=abs(t-item),
                total_error_mm=abs(t-arm*links['contact']),
                drive_changed=abs(h-arm)>.012,contact_changed=abs(t-item)>.02)


def trace_weight(ask,reference=None):
    """Размыкаем контакт и привод раздельно. Траектория не подменяет весы."""
    rest=[ask('lift',-1,0,isolated=True).plate_n for _ in range(3)]
    groups=[]
    links=None
    forecast=None
    for level in (5,8):
        if level==8 and links:
            forecast=dict(hand_mm=.8*links['drive'],contact_gain=links['contact'])
        for contact,isolated in ((True,False),(False,False),(True,True),(False,True)):
            samples=[ask('lift',-1,level,contact=contact,isolated=isolated,
                         forecast_links=forecast if contact and not isolated else None) for _ in range(3)]
            evidence=balance_load(rest,[r.wrist_n for r in samples],[r.plate_n for r in samples])
            changes=[r.target_mm for r in samples]
            hands=[r.hand_mm for r in samples]
            if any(max(v)-min(v)>2*POSITION_ERROR for v in (changes,hands)):
                raise ValueError('unsteady motion')
            groups.append(dict(contact=contact,isolated=isolated,level=level,hand_mm=median(hands),
                               target_mm=median(changes),load=evidence))
        if level==5:
            first=groups[0]
            if first['hand_mm']>.2:
                links=dict(drive=first['hand_mm']/.5,contact=first['target_mm']/first['hand_mm'])
    test=[g for g in groups if g['contact'] and not g['isolated']]
    controls=[g for g in groups if g not in test]
    matches=all(g['hand_mm']>.2 and abs(g['target_mm']-g['hand_mm'])<=2*POSITION_ERROR for g in test)
    absent=all(abs(g['target_mm'])<=POSITION_ERROR for g in controls)
    levels={g['load']['state'] for g in test}
    state=next(iter(levels)) if len(levels)==1 else 'unknown'
    source='unknown'
    if state=='external':
        source='external_support'
    elif state=='shared':
        source='shared_load'
    elif (matches and absent and state=='wrist' and
          all(g['load']['state']=='external' for g in controls)
          and all(g['hand_mm']>.2 for g in controls if not g['isolated'])):
        source='contact_supported'
    fresh=compare_links(links,test[-1])
    if not fresh or fresh['drive_changed'] or fresh['contact_changed']:
        links=None
    check=compare_links(reference,test[-1])
    # Изменившееся передаточное отношение не означает, что кисть
    # восстановила прежнее умение, даже когда совпала конечная точка.
    return dict(observed_following=matches,contact_dependent=matches and absent,
                links=links,validation=fresh,prior_check=check,
                load=state,attribution=source,tests=groups,command_ready=False)


def investigate(bench,sensor,history=(),reference=None,*,target_level=None,schema=SCHEMA):
    if type(bench) is not Bench:
        raise ValueError('virtual bench required')
    if schema not in (SCHEMA,LEGACY) or (target_level is not None and
            (type(target_level) is not int or not 0<=target_level<=30 or schema!=SCHEMA)):
        raise ValueError('invalid plate level or schema')
    log=[]
    def ask(kind,channel,level,*,isolated=False,contact=False,stage=None,forecast=None,forecast_links=None):
        if len(log)>=240:
            raise ValueError('probe budget')
        q=Probe(bench.session,bench.body,len(log)+1,kind,channel,level,isolated,contact)
        # Прогноз фиксируется до получения следующего показания.
        row=dict(probe=asdict(q),stage=stage,forecast_n=forecast)
        if forecast_links is not None:
            row['forecast_links']=forecast_links
        r=sensor(q)
        validate(r,q,bench)
        row['reading']=asdict(r)
        del row['reading']['probe']
        log.append(row)
        return r
    axes=map_motion(bench,ask)
    weight=trace_weight(ask,reference)
    # Отдельная измерительная плита сжимает упругую накладку кисти.
    def read(index,stage,forecast):
        return ask('pad',-1,index,contact=True,stage=stage,forecast=forecast).pressure_n
    law=discover(read,history) if schema==LEGACY else scoped_law(read,history,target_level)
    return dict(schema=schema,source='virtual',command_ready=False,bench=asdict(bench),
                history=list(history),reference=reference,axes=axes,weight=weight,law=law,log=log)
