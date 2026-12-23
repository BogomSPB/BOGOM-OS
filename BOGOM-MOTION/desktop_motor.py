"""BOGOM-MOTION. Оценка отклика виртуальных суставов по кадрам рабочего стола."""
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import time

from body_skills import Body

# На каждом кадре измеряется отклик v = gain * команда + inertia * прошлое v.
# Суммы скалярных произведений позволяют обучаться без передачи кадров и поз.
BASE = (1., 0.)


def signature(mode, joints):
    if mode not in ('walk','flight','swim','hop','crawl','hover') or not isinstance(joints,list) or not 2<=len(joints)<=96:
        return None
    for i, row in enumerate(joints):
        if not isinstance(row,list) or len(row)!=3 or any(type(v) is not int for v in row):
            return None
        parent, role, size = row
        if not ((parent==-1 and role==0 if i==0 else 0<=parent<i) and 0<=role<=14 and 0<=size<=5500):
            return None
    token=sha256(json.dumps([mode,joints],separators=(',',':')).encode()).hexdigest()
    keys=[f'{mode}/{r}/{min(9,s//80)}/{joints[p][1] if i else -1}' for i,(p,r,s) in enumerate(joints)]
    return token,keys


def fit(prior, sums):
    # Две переменные на сустав. При слабом движении сохраняется предыдущее приближение.
    xx,xy,yy,xv,yv=sums
    ridge=.000004+.002*(xx+yy)
    a=xx+ridge
    c=yy+ridge
    x=xv+ridge*prior[0]
    y=yv+ridge*prior[1]
    det=a*c-xy*xy
    if det<=0:return prior
    return (min(1.15,max(.38,(x*c-xy*y)/det)), min(.43,max(0.,(y*a-xy*x)/det)))


class MotorMemory:
    def __init__(self, path):
        self.db=None
        self.error=False
        try:
            if path:
                path=Path(path)
                path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
                if path.is_symlink():raise OSError()
                path.touch(mode=0o600,exist_ok=True)
            self.db=sqlite3.connect(path or ':memory:',timeout=.15)
            self.db.execute('CREATE TABLE IF NOT EXISTS virtual_settings (id INTEGER PRIMARY KEY, enabled INTEGER)')
            self.db.execute('CREATE TABLE IF NOT EXISTS virtual_v1 (id TEXT PRIMARY KEY, updated INTEGER, frames INTEGER, model TEXT)')
        except (sqlite3.Error,OSError):
            self.error=True

    def learning(self,value=None):
        if not self.error:
            try:
                if value is not None:
                    with self.db:
                        self.db.execute("INSERT OR REPLACE INTO virtual_settings VALUES(1,?)",(int(value),))
                row=self.db.execute("SELECT enabled FROM virtual_settings WHERE id=1").fetchone()
                if row:return bool(row[0])
            except sqlite3.Error:
                self.error=True
        return True if value is None else value

    def load(self, token, keys):
        defaults=[BASE]*len(keys)
        if self.error:return defaults,0,0
        try:
            row=self.db.execute('SELECT frames,model FROM virtual_v1 WHERE id=?',(token,)).fetchone()
            if row:
                model=json.loads(row[1])
                if type(row[0]) is int and row[0]>0 and type(model) is list and len(model)==len(keys) and all(.38<=a<=1.15 and 0<=b<=.43 for a,b in model):
                    return model,row[0],len(model)-1
            found=0
            for i,key in enumerate(keys):
                row=self.db.execute('SELECT model FROM virtual_v1 WHERE id=?',(key,)).fetchone()
                if row:
                    a,b=json.loads(row[0])
                    if .38<=a<=1.15 and 0<=b<=.43:
                        defaults[i]=(.8*a+.2,.8*b)
                        if i:found+=1
            return defaults,0,found
        except (sqlite3.Error,TypeError,ValueError,IndexError):
            self.error=True
            return defaults,0,0

    def save(self, body, keys, model, frames, active):
        if self.error or body.mode!='virtual':return False
        now=time.time_ns()
        try:
            with self.db:
                self.db.execute('INSERT OR REPLACE INTO virtual_v1 VALUES(?,?,?,?)',
                                (body.body_id,now,frames,json.dumps(model)))
                # У похожих тел передаём только оценку отклика по роли и длине.
                groups={}
                for key,ab,valid in zip(keys,model,active):
                    if valid:groups.setdefault(key,[]).append(ab)
                for key,pairs in groups.items():
                    a,b=(sum(v)/len(v) for v in zip(*pairs))
                    self.db.execute('INSERT OR REPLACE INTO virtual_v1 VALUES(?,?,?,?)',
                                    (key,now,0,json.dumps([a,b])))
            return True
        except sqlite3.Error:
            self.error=True
            return False


class DesktopMotor:
    def __init__(self,path=None):
        self.store=MotorMemory(path)
        self.body=None
        self.session=0
        self.enabled=self.store.learning()
        self.saved=self.frames=0

    def attach(self,cloud,mode,joints):
        self.flush()
        self.body=None
        key=signature(mode,joints)
        if key is None or type(cloud) is not int:return
        self.session+=1
        self.cloud=cloud
        token,self.keys=key
        self.body=Body('virtual',token,self.session)
        self.model,self.frames,self.reused=self.store.load(token,self.keys)
        self.prior=self.model[:]
        self.saved=self.initial=self.frames
        self.sums=[[0.]*5 for _ in self.keys]
        self.last=0
        self.error=None

    def read(self,packet):
        if not self.body or not self.enabled or not isinstance(packet,dict):return
        if packet.get('session')!=self.session or packet.get('cloud')!=self.cloud:return
        rows=packet.get('rows')
        frames=packet.get('frames')
        err=packet.get('error')
        if type(frames) is not int or not 1<=frames<=4096 or not isinstance(rows,list) or len(rows)!=len(self.model):return
        if type(err) not in (int,float) or not 0<=err<=32:return
        for row in rows:
            if not isinstance(row,list) or len(row)!=5 or any(type(x) not in (int,float) or not -1e5<=x<=1e5 for x in row):return
            a,b,c,_,_=row
            if min(a,c)<0 or b*b>a*c+1e-5*(1+a*c):return
        self.frames+=frames
        self.error=err
        for i,row in enumerate(rows):
            old=self.sums[i]
            weight=min(1.,500./max(1.,old[0]+old[2]))
            self.sums[i]=[x*weight+y for x,y in zip(old,row)]
            self.model[i]=fit(self.prior[i],self.sums[i])
        if self.saved==self.initial or time.monotonic()-self.last>15:self.flush()

    def flush(self):
        if self.body and self.frames>self.saved:
            if self.store.save(self.body,self.keys,self.model,self.frames,[s[0]>1e-7 for s in self.sums]):
                self.saved=self.frames
                self.last=time.monotonic()

    def plan(self):
        if not self.body:return None
        return dict(session=self.session,cloud=self.cloud,learn=self.enabled,model=self.model)

    def report(self,paused):
        if not self.body:return 'Для обучения нужна форма с подвижными суставами.'
        self.flush()
        state='Обучение выключено.' if not self.enabled else 'Движение на паузе.' if paused else 'Обучение включено.'
        measured=sum(s[0]>1e-7 for s in self.sums[1:])
        message=f'{state} Измерил отклик {measured} из {len(self.model)-1} сегментов. Кадров за сеанс — {self.frames-self.initial}. '
        if self.initial:message+=f'Вернул настройки тела. Кадров в прошлом опыте — {self.initial}. '
        elif self.reused:message+=f'Применил опыт похожих суставов. Совпадений — {self.reused}. '
        if self.store.error:return message+'Память на диске недоступна.'
        return message+('Опыт сохранён.' if self.saved>self.initial else 'Новых записей пока нет.')
