# SPDX-License-Identifier: AGPL-3.0-only
"""Вывод локальной зависимости силы от деформации. Только виртуальная мерная плита."""
from fractions import Fraction
from itertools import combinations
from math import inf, isfinite, nextafter, sqrt
from statistics import median

# Базис с размерными коэффициентами. x измерен в мм, F в Н.
# Положительный коэффициент задаёт монотонный вклад. Ноль проверяется отдельно.
BASIS = ('x','x^2','x^3','sqrt(x)','x^1.5','hinge3','hinge6','hinge9')
EPS = .00025
TOL = .0015
# Четыре отложенные точки не используются ни в подборе, ни в выборе проб.
EXAM = (3,11,19,27)
GRID = tuple(i for i in range(1,31) if i not in EXAM)


def basis(term,x):
    if term == 'x':
        return x
    if term == 'x^2':
        return x*x
    if term == 'x^3':
        return x*x*x
    if term == 'sqrt(x)':
        return sqrt(x)
    if term == 'x^1.5':
        return x*sqrt(x)
    if term in BASIS[5:]:
        return max(0.,x-int(term[-1])/10)
    raise ValueError('unknown term')


def predict(terms,x):
    if type(x) not in (int,float) or not 0<=x<=1.5:
        raise ValueError('outside plate range')
    return sum(c*basis(term,x) for term,c in terms)


def dot(a,b):
    return sum(x*y for x,y in zip(a,b))


def models(points):
    """Перебор структур с одним или двумя членами, без названий материалов."""
    y=list(points.values())
    columns={name:[basis(name,j/20) for j in points] for name in BASIS}
    found=[]
    for degree in (1,2):
        for terms in combinations(BASIS,degree):
            a=columns[terms[0]]
            aa,ay=dot(a,a),dot(a,y)
            if aa<1e-10:
                continue
            if degree==1:
                weights=[ay/aa]
            else:
                b=columns[terms[1]]
                bb,by,ab=dot(b,b),dot(b,y),dot(a,b)
                det=aa*bb-ab*ab
                if det<=1e-7*aa*bb:
                    continue
                weights=[(ay*bb-by*ab)/det,(by*aa-ay*ab)/det]
            if any(not .0001<=c<=2. for c in weights):
                continue
            expr=[[term,c] for term,c in zip(terms,weights)]
            errors=[abs(predict(expr,j/20)-measured) for j,measured in points.items()]
            if max(errors)<=TOL/2:
                found.append((degree,max(errors),expr))
    return [item[-1] for item in sorted(found)]


def discover(read,history=()):
    """read получает индекс, назначение пробы и, для контроля, замороженный прогноз."""
    def measure(index,stage,forecast=None):
        values=[read(index,stage,forecast) for _ in range(3)]
        if (any(type(v) not in (float,int) or not isfinite(v) or not -EPS<=v<=1.5 for v in values)
                or max(values)-min(values)>2*EPS):
            raise ValueError('unstable plate')
        return median(values)

    if abs(measure(0,'tare'))>EPS:
        raise ValueError('plate offset')
    points={j:measure(j,'identify') for j in (4,16,30)}
    prior=next((q for q in history if all(abs(predict(q['terms'],i/20)-y)<=TOL
                                          for i,y in points.items())),None)
    sequence=[]
    formulas=[]
    if prior:
        terms=prior['terms']
    else:
        while True:
            formulas=models(points)
            if not formulas:
                return dict(status='unresolved',terms=[],tests=[],probes=len(points),
                            selection=sequence,prior=None)
            # Максимальное расхождение ещё допустимых объяснений.
            candidates=[]
            for j in GRID:
                if j in points:
                    continue
                guesses=[predict(formula,j/20) for formula in formulas]
                candidates.append((max(guesses)-min(guesses),min(abs(j-k) for k in points),j))
            disagreement,_,next_index=max(candidates)
            if (len(points)>=5 and disagreement<=TOL) or len(points)>=10:
                break
            sequence.append(dict(index=next_index,disagreement_n=disagreement))
            points[next_index]=measure(next_index,'distinguish')
        if disagreement>TOL:
            return dict(status='ambiguous',terms=[],tests=[],probes=len(points),
                        selection=sequence,prior=None)
        terms=formulas[0]
    frozen=[(j,predict(terms,j/20)) for j in EXAM]
    tests=[]
    for j,value in frozen:
        observed=measure(j,'validate',value)
        tests.append(dict(depth_mm=j/20,expected_n=value,measured_n=observed,
                          error_n=abs(value-observed)))
    status='validated' if max(t['error_n'] for t in tests)<=TOL else 'refuted'
    return dict(status=status,terms=terms,tests=tests,probes=len(points),
                selection=sequence,compatible=len(formulas) if not prior else None,
                prior=prior['session'] if prior else None,range_mm=[0.,1.5],tolerance_n=TOL)


def point_check(index,values,forecast):
    """Граница для выданного числа на одном уровне. Шум может быть общим."""
    if not values or any(type(v) not in (int,float) or not isfinite(v)
                         or not -EPS<=v<=1.5 for v in values):
        raise ValueError('invalid plate reading')
    radius = Fraction(str(EPS))
    lo = Fraction(max(values))-radius
    hi = Fraction(min(values))+radius
    if lo>hi:
        raise ValueError('incompatible plate readings')
    p = Fraction(forecast)
    tolerance = Fraction(str(TOL))
    if max(p-lo,hi-p)<=tolerance:
        state = 'confirmed'
    elif max(lo-p,p-hi)>tolerance:
        state = 'refuted'
    else:
        state = 'uncertain'
    return dict(level=index,depth_mm=index/20,forecast_n=forecast,readings=len(values),
                interval_n=[nextafter(float(lo),-inf),nextafter(float(hi),inf)],status=state)


def scoped_law(read,history,target):
    """Только показания этого сеанса. Между уровнями форма кривой неизвестна."""
    observed = {}
    def collect(index,stage,forecast):
        value = read(index,stage,forecast)
        observed.setdefault(index,[]).append(value)
        return value

    law = discover(collect,history)
    exam = law['status']
    terms = law['terms']
    checks = []
    extra = 0
    if terms:
        law['domain_mm'] = law.pop('range_mm')
        # Целевая проба допустима лишь после фиксации формулы и прохождения экзамена.
        if exam=='validated' and target is not None and target not in observed:
            forecast = predict(terms,target/20)
            for _ in range(3):
                collect(target,'target',forecast)
                extra += 1
        checks = [point_check(j,observed[j],predict(terms,j/20)) for j in sorted(observed)]
    confirmed = [r['level'] for r in checks if r['status']=='confirmed']
    requested = next((r for r in checks if r['level']==target),None)
    if exam=='validated':
        if any(r['status']=='refuted' for r in checks):
            law['status'] = 'refuted'
        elif requested and requested['status']!='confirmed':
            law['status'] = 'uncertain'
    law.update(exam_status=exam,observed_levels=sorted(observed),confirmed_levels=confirmed,
               points=checks,error_bound_n=EPS,continuous_range_confirmed=False,
               target_level=target,target_check=requested,extra_readings=extra)
    return law
