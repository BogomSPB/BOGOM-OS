# SPDX-License-Identifier: AGPL-3.0-only
"""Локальная сборка программ геометрии. Ввод не исполняется."""
import re,math,random,json,hashlib
from pathlib import Path
from functools import lru_cache
from vocabulary import WORDS,clean,NOUNS
from decoder import infer,read
from recipes import recipe
from solids import write_obj,build

@lru_cache(maxsize=1)
def model():
    data=Path(__file__).with_name('text3d.bin').read_bytes()
    if hashlib.sha256(data).hexdigest()!='dc0fae3308ba70444c2a56836d03f2e507ce0114315a1aa24f6f414418f67b07':
        raise ValueError('Модель повреждена')
    return read(data)

EXTRA={'ножках':'leg','башне':'tower','стуле':'chair','башенкой':'tower','ушками':'ear','колечком':'ring','кубиками':'box','шаровыми':'sphere','кольцом':'ring','чашкой':'cup','колесом':'wheel','звездочки':'star','двигателем':'cylinder','крылышками':'wing','колесиках':'wheel','крылами':'wing','кубе':'box','кубом':'box','кубиков':'box','шаре':'sphere','шаром':'sphere','шарика':'sphere','шариками':'sphere','купол':'sphere','куполом':'sphere','куполами':'sphere','пирамиде':'pyramid','пирамидой':'pyramid','конусом':'cone','конусе':'cone','конусами':'cone','цилиндре':'cylinder','цилиндром':'cylinder','платформе':'plate','подставке':'plate','основании':'plate','крыше':'roof','флагами':'flag','двигатели':'cylinder','двигателями':'cylinder','турбинами':'cylinder','башенками':'tower','столе':'table','ногах':'leg','колесах':'wheel','колоннах':'leg','лапах':'leg','рогами':'horn','ушей':'ear','звездой':'star','крыльях':'wing','колец':'ring','спутниками':'sphere','спутника':'sphere','шляпой':'top','деревьями':'tree','роботе':'robot','домике':'house','дереве':'tree','короной':'crown','кристаллами':'diamond','парусами':'wing','фарами':'eye','шипами':'horn','глазами':'eye','деревца':'tree'}
NUM={'двух':2,'трех':3,'четырех':4,'пяти':5,'шести':6,'семи':7,'восьми':8,'девять':9,'десять':10,'двенадцать':12,'двадцать':20}
ALIASES={**WORDS[0],**EXTRA}
SIZES={'normal':(1,1,1),'tall':(.84,1.52,.84),'wide':(1.48,.88,1.18),'small':(.56,.56,.56),'large':(1.38,1.38,1.38),'flat':(1,.37,1)}
def dimensions(parts):
    vertices,_=build(parts)
    axes=list(zip(*vertices))
    low=list(map(min,axes))
    high=list(map(max,axes))
    return [(b-a)/2 for a,b in zip(low,high)],[(b+a)/2 for a,b in zip(low,high)]
def place(parts,scale,center=(0,0,0),flip=1):
    for k,x,y,z,w,h,d,ax,ay,az in parts:
        yield [k,round(x*scale[0]*flip+center[0],5),round(y*scale[1]+center[1],5),
               round(z*scale[2]+center[2],5),round(w*scale[0],5),round(h*scale[1],5),
               round(d*scale[2],5),ax,ay*flip,az*flip]
def nearest(noun,words):
    # Отвергаем случайное совпадение подстроки в длинном неизвестном слове.
    return any(len(w)>=3 and abs(len(w)-len(t))<=3 and
               (w[:4]==t[:4] or (len(w)>=5 and any(w[:i]+w[i+1:]==t for i in range(len(w)))))
               for t in NOUNS[noun].split() for w in words)
def decode(clause):
    words=clean(clause).split()
    if not words:raise ValueError('Нет описания')
    (noun,p),(rel,pr),(size,ps),(amount,pn)=infer(model(),clause)
    known=[ALIASES[w] for w in words if w in ALIASES]
    if known:
        if noun not in known:noun=known[0]
    elif p<.58 or not nearest(noun,words):
        raise ValueError('Не знаю форму «'+' '.join(words)[:48]+'». Опишите её из частей, например «создай куб с двумя крыльями и кольцом сверху».')
    if pr<.65 or ('кольцом' in words and rel=='around'):rel='auto'
    if ps<.7:size='normal'
    n=int(amount) if amount!='default' and pn>.8 and any(w in WORDS[3] for w in words) else 0
    for word in words:
        if word in WORDS[1] and word!='кольцом':rel=WORDS[1][word]
        if word in WORDS[2]:size=WORDS[2][word]
        if word in WORDS[3]:n=int(WORDS[3][word])
        if word in NUM:n=NUM[word]
        if word.isdigit():
            n=int(word)
            if n==0:raise ValueError('Укажите положительное число деталей.')
        if word.startswith(('маленьк','небольш')):size='small'
        if word.startswith(('огромн','больш')):size='large'
    if n>24:raise ValueError('За один раз можно повторить деталь до 24 раз.')
    if any(w in words for w in ('колесах','ножках','ногах','лапах','колоннах')):rel='below'
    return noun,n,rel,size

def clauses(text):
    text=clean(text)
    text=re.sub(r' (?:с профилем|по профилю) ', ' профиль ',text)
    text=re.sub(r'^(?:(?:3d|3д|объемн\w*|трехмерн\w*|модель|объект|фигур\w*|в виде|из) )+','',text)
    text=text.replace('летающая тарелка','нло').replace('летающую тарелку','нло')
    text=text.replace('космический корабль','звездолет').replace('космического корабля','звездолета')
    text=re.sub(r'^.+? (?:состоящ\w+ из|из) (?!частиц\b)','',text)
    text=re.sub(r' (?:а затем|плюс|добавь|затем) ',' и ',text)
    text=re.sub(r' (?:с|со|и|плюс) ', ' | ',text)
    items=[s.strip() for s in text.split('|') if s.strip()]
    if not items:raise ValueError('Опишите форму.')
    match=re.fullmatch(r'(.+?) (на|над|под|слева от|справа от|вокруг) (.+)',items[0])
    if match:
        a,link,b=match.groups()
        if link=='под':items[:1]=[a,b+' сверху']
        elif link=='на' and re.search(r'(?:колесах|ножках|ногах|лапах|колоннах)$',b):items[:1]=[a,b+' снизу']
        else:
            relation={'на':'сверху','над':'сверху','под':'снизу','слева от':'слева','справа от':'справа','вокруг':'вокруг'}[link]
            items[:1]=[b,a+' '+relation]
    return items

def assemble(text,variant=0,base=None,folder=None):
    items=clauses(text)
    if len(items)>16:raise ValueError('Слишком много групп. Разделите запрос.')
    rng=random.Random(variant)
    parts=[]
    if base:
        (W,H,D),(x,y,z)=dimensions(base)
        parts=list(place(base,(1,1,1),(-x,-y,-z)))
        root_parts=len(parts)
    head=items[0]
    if re.search(r'крылат\w*',head):items.append('два крыла')
    if re.search(r'рогат\w*',head):items.append('два рога')
    if re.search(r'хвостат\w*',head):items.append('хвост')
    if re.search(r'двуглав\w*',head):items.append('две головы')
    for idx,clause in enumerate(items,int(bool(base))):
        profile=re.search(r'(?:^| )профиль ([0-9 ]+)$',clause)
        saved=named(folder,clause) if folder else None
        if profile:
            values=list(map(int,profile[1].split()))
            if not 2<=len(values)<=32 or not all(1<=v<=100 for v in values):
                raise ValueError("Для профиля укажите от 2 до 32 радиусов от 1 до 100.")
            key,n,rel,size='profile',1,'auto','normal'
            unit=[['profile/'+'/'.join(map(str,values)),0,0,0,.7,1,.7,0,0,0]]
        elif saved and saved.is_file():
            key,n,rel,size='named',1,'auto','normal'
            unit=json.loads(load_name(saved))['parts']
        else:
            key,n,rel,size=decode(clause)
            unit=recipe(key)
        if not idx:
            if key=='castle' and any('баш' in w for w in items[1:]):unit=unit[:1]+unit[9:]
            if key=='rocket' and any('стабилизатор' in w for w in items[1:]):unit=unit[:6]+unit[8:]
            if key=='car' and any('колес' in w for w in items[1:]):unit=[p for p in unit if p[0]!='ring']
        if key=='ring' and 'горизонтальн' in clause:unit[0][7]=0
        scale=SIZES[size]
        if variant:scale=tuple(v*rng.uniform(.85,1.15) for v in scale)
        unit=list(place(unit,scale))
        (w,h,d),(a,b,c)=dimensions(unit)
        unit=list(place(unit,(1,1,1),(-a,-b,-c)))
        if not idx:
            n=n or 1
            if len(unit)*n>96:raise ValueError('Слишком много частей.')
            for j in range(n):
                parts.extend(place(unit,(1,1,1),((j-(n-1)/2)*2.22*w,0,0)))
            root_parts=len(parts)
            W,H,D=w*(1+1.11*(n-1)),h,d
            continue
        if rel=='auto':
            rel=('sides' if key in ('wing','handle','fin') else 'front' if key in ('eye','window','door','star','heart')
                 else 'below' if key in ('leg','wheel') else 'back' if key=='tail' else 'above')
        n=n or (2 if key in ('wing','horn','eye','ear','fin','antenna') or rel=='sides' else
                 4 if key in ('wheel','leg') else 1)
        if len(parts)+len(unit)*n>96:raise ValueError('Слишком много частей.')
        m=max(W,H,D)
        f={'wing':.86,'roof':1.16,'head':.47,'eye':.14,'leg':.54,'flag':.48,'tower':.59,
           'wheel':.32,'window':.19,'door':.36,'horn':.37,'antenna':.4,'tail':.69}.get(key,.41)
        if n>3 and rel not in ('around','below','sides'):f=min(f,1.05/n)
        q=m*f/max(w/scale[0],h/scale[1],d/scale[2])
        for j in range(n):
            t=(2*j/(n-1)-1 if n>1 else 0)
            side=1 if j%2 else -1
            x=y=z=0
            if rel in ('above','below'):
                x=t*.68*W;y=(H+.8*h*q)*(1 if rel=='above' else -1)
                if rel=='above':
                    top=H
                    if n>1 or key in ('flag','horn','antenna','ear','tower'):
                        points,_=build(parts[:root_parts] if key!='flag' else parts)
                        near=[py for px,py,pz in points if abs(px-x)<max(w*q,.14*W)]
                        if near:top=max(near)
                    y=top+.8*h*q
                if key in ('wheel','leg') and n>=4 and n%2==0:
                    x=((j//2)*2/(n//2-1)-1)*W*.73;z=side*D*.76
            elif rel in ('left','right','sides'):
                side=-1 if rel=='left' else 1 if rel=='right' else side
                x=side*(W+.38*w*q)
                y=(t*.72*H if rel!='sides' else ((j//2)-((n+1)//2-1)/2)*h*q*1.65)
            elif rel in ('back','front'):
                z=(D+.45*d*q)*(-1 if rel=='back' else 1)
                x=t*.53*W
            elif rel=='around':
                x=(W+w*q)*math.cos(2*math.pi*j/n);z=(D+d*q)*math.sin(2*math.pi*j/n)
            else:x=t*.6*W
            parts.extend(place(unit,(q,q,q),(x,y,z),side if rel=='sides' else 1))
    return parts

def plan(text,variant=0,folder=None):
    return json.dumps(dict(parts=assemble(text,variant,folder=folder),seed=variant),separators=(',',':'),allow_nan=False)

def named(folder,name):
    tag=hashlib.sha256(clean(name).encode()).hexdigest()
    return Path(folder)/'names'/(tag+'.json')

def remember(folder,name,program):
    if not name or len(name)>60 or not program:raise ValueError('Укажите короткое имя.')
    f=named(folder,name)
    f.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    with f.open('x') as out:out.write(program)

def load_name(p):
    with p.open('rb') as f:raw=f.read(20001)
    try:
        doc=json.loads(raw)
        if len(raw)>20000 or type(doc['seed']) is not int or not 1<=len(doc['parts'])<=96:raise ValueError()
        for row in doc['parts']:
            if (not isinstance(row,list) or len(row)!=10 or not isinstance(row[0],str)
                or any(type(v) not in (int,float) or not abs(v)<10000 for v in row[1:])):raise ValueError()
        build(doc['parts'])
    except (ValueError,TypeError,KeyError,IndexError,OverflowError,RecursionError):
        raise ValueError('Локальная форма повреждена.') from None
    return raw.decode()

def resolve(folder,subject,variant,base=None):
    if base:
        return json.dumps(dict(parts=assemble(subject,variant,json.loads(base)["parts"],folder),seed=variant),
                          separators=(',',':'),allow_nan=False)
    p=named(folder,subject)
    if p.is_file():return load_name(p)
    return plan(subject,variant,folder)
