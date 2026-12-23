# SPDX-License-Identifier: AGPL-3.0-only
"""BOGOM INTELLIGENCE. Изолированная локальная память виртуальных тел."""
from __future__ import annotations
import ctypes as C
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import sqlite3
import time
import prior
from body_language import Patterns

NAMES=("Pulse","Forge","Seam","Cell","без изменения","GPU","история")
WORDS=("почти без изменений","малый рост","рост","сильный рост",
       "малое уменьшение","уменьшение","сильное уменьшение","резкое изменение")
WINDOW=512
def quant(d):
    m=abs(d)
    if m==0:return 0
    if m>64:return 7
    return (3 if d<0 else 0)+(1 if m<=4 else 2 if m<=16 else 3)

def library(path):
    lib=C.CDLL(str(path))
    lib.bi_new.restype=C.c_void_p
    lib.bi_new.argtypes=[]
    lib.bi_delete.argtypes=[C.c_void_p]
    lib.bi_delete.restype=None
    lib.bi_step.argtypes=[C.c_void_p]+[C.c_int]*6+[C.POINTER(C.c_int)]
    lib.bi_step.restype=C.c_int
    return lib

class Machine:
    def __init__(self,lib):
        self.lib=lib
        self.ptr=lib.bi_new()
        if not self.ptr:raise MemoryError()
    def __del__(self):
        if getattr(self,"ptr",None):
            self.lib.bi_delete(self.ptr)
    def step(self,x,y=-1):
        out=(C.c_int*4)()
        result=self.lib.bi_step(self.ptr,*x,y,out)
        if result<0:raise ValueError("invalid cell input")
        return list(out)

class Stream:
    def __init__(self,driver,key):
        self.key=key
        self.driver=driver
        self.gpu=driver.gpu if key.startswith("particles/") else None
        self.weights=self.gpu["checksum"] if self.gpu else ""
        self.total=self.hits=0
        self.rows=[]
        self.loaded=0
        self.scores=[[] for _ in NAMES]
        # Частоты переходов за всё время для каждой пары предыдущих изменений.
        self.counts=[0]*512
        row=driver.db.execute("SELECT data FROM experience WHERE id=?",(key,)).fetchone()
        if row:
            state=json.loads(row[0])
            if state.pop("checksum")!=prior.digest(state):raise ValueError("bad checkpoint")
            self.total=self.loaded=state["total"]
            self.hits=state["hits"]
            self.rows=state["rows"]
            self.scores=state["scores"]
            if len(self.rows)>WINDOW or len(self.scores) not in (6,7):raise ValueError("bad length")
            if len(self.scores)==6:self.scores.append([])
            if any(len(g)>64 or any(v not in (0,1) for v in g) for g in self.scores):
                raise ValueError("bad score")
            if "counts" in state:
                self.counts=state["counts"]
                if len(self.counts)!=512 or any(type(n) is not int or n<0 for n in self.counts):
                    raise ValueError("bad count")
            if self.weights!=state["weights"]:self.scores[NAMES.index("GPU")]=[]
            for r in self.rows:
                if len(r)!=6 or any(type(v) is not int or not 0<=v<=limit
                    for v,limit in zip(r,(7,7,7,7,1024,1024))):raise ValueError("bad row")
            if "counts" not in state:
                for r in self.rows:self.counts[8*(8*r[2]+r[3])+quant(r[5]-r[4])]+=1
        self.replay()
        self.pending=None
        self.history=[]
        self.frame=0
        self.dirty=False
    def replay(self):
        self.m=Machine(self.driver.lib)
        for row in self.rows:self.m.step(row[:5],row[5])
    def save(self):
        if not self.dirty:return
        d=dict(total=self.total,hits=self.hits,rows=self.rows,scores=self.scores,weights=self.weights,counts=self.counts)
        d["checksum"]=prior.digest(d)
        self.driver.db.execute("INSERT OR REPLACE INTO experience VALUES(?,?,?)",
                               (self.key,time.time_ns(),json.dumps(d,separators=(",",":"))))
    def observe(self,w,h,now):
        scale=(w+h)//2
        if self.pending and not 0 < now-self.frame <= 3:
            self.pending=None
            self.history=[]
        if self.pending:
            x,preds,chosen=self.pending
            y=quant(scale-x[4])
            raw=self.m.step(x,scale)
            if raw!=preds[:4]:raise RuntimeError("prediction drift")
            self.counts[8*(8*x[2]+x[3])+y]+=1
            self.rows.append(x+[scale])
            self.total+=1
            self.hits+=int(preds[chosen]==y)
            for log,guess in zip(self.scores,preds):
                if guess>=0:
                    log.append(int(guess==y))
                    del log[:-64]
            self.history=[y]+self.history[:1]
            self.dirty=True
            if len(self.rows)>=WINDOW:
                self.rows=self.rows[128:]
                self.replay()
        x=[min(w//128,7),min(h//128,7),*(self.history+[0,0])[:2],scale]
        offset=8*(8*x[2]+x[3])
        past=self.counts[offset:offset+8]
        vote=past.index(max(past)) if sum(past)>=3 else -1
        preds=self.m.step(x)+[0,prior.prediction(self.gpu["counts"],x) if self.gpu else -1,vote]
        # Пока превосходство не измерено, сохраняем простой прогноз отсутствия изменений.
        chosen=4
        for i in (0,1,2,3,5,6):
            n=len(self.scores[i])
            if n<12 or preds[i]<0:continue
            if i==5 and n<32:continue
            if sum(self.scores[i])/n>sum(self.scores[chosen])/len(self.scores[chosen]):
                chosen=i
        self.pending=(x,preds,chosen)
        self.frame=now
    def status(self):
        data=dict(observed=self.total,correct=self.hits,restored=self.loaded,
                  retained=len(self.rows),transitions=sum(self.counts),recent={name:[sum(log),len(log)] for name,log in zip(NAMES,self.scores)})
        if self.pending:
            _,preds,i=self.pending
            data.update(method=NAMES[i],forecast=WORDS[preds[i]],predictions=preds)
        return data

def ready(home):
    try:
        panel=json.loads((home/"health/panel-status.json").read_bytes())
        age=(datetime.now(timezone.utc)-datetime.fromisoformat(panel["observed_at"])).total_seconds()
        return (panel["schema"]=="bogom.core.panel-status/v1" and panel["state"]=="ready"
                and panel["soul"] is False and -1<age<60)
    except (OSError,ValueError,TypeError,KeyError):
        return False

class Intelligence:
    def __init__(self,folder,native,core=None):
        self.folder=Path(folder)
        self.core=core
        self.db=None
        self.error=None
        self.current={}
        self.last_seq=None
        self.context=None
        self.language=None
        self.last_save=0
        self.gpu=None
        self.phase="starting"
        self.pid=os.getpid()
        self.enabled=True
        self.download=None
        try:
            self.folder.mkdir(parents=True,exist_ok=True,mode=0o700)
            self.lib=library(native)
            path=self.folder/"experience-v1.sqlite3"
            if path.is_symlink():raise ValueError("symlink")
            path.touch(mode=0o600,exist_ok=True)
            self.db=sqlite3.connect(path,timeout=.1)
            self.db.execute("CREATE TABLE IF NOT EXISTS experience(id TEXT PRIMARY KEY, updated INTEGER, data TEXT)")
            self.db.execute("CREATE TABLE IF NOT EXISTS body_language_v1(body TEXT PRIMARY KEY, payload TEXT)")
            pretraining=(core.parent/"Pretraining"/"extent-v1") if core else self.folder
            weights=pretraining/"prior.json"
            if weights.is_file():
                try:self.gpu=prior.read(weights)
                except (OSError,ValueError,TypeError,RecursionError):pass
        except Exception as e:self.fail(e)

    def fail(self,e):
        self.error=type(e).__name__
        self.phase="error"
        try:self.publish()
        except OSError:pass

    def summary(self):
        return dict(version='2.1.0-alpha.1',pid=self.pid,updated=time.time(),state=self.phase,error=self.error,
                    enabled=self.enabled,prior=self.gpu["checksum"] if self.gpu else None,
                    language=self.language.summary() if self.language else None,
                    streams={k:v.status() for k,v in self.current.items()})

    def publish(self):
        tmp=self.folder/f".status-{self.pid}"
        with open(tmp,"w",encoding="utf-8") as f:
            json.dump(self.summary(),f,ensure_ascii=False)
        os.chmod(tmp,0o600)
        os.replace(tmp,self.folder/"status.json")

    def flush(self):
        if self.error:return
        try:
            with self.db:
                for s in self.current.values():s.save()
                if self.language:self.language.save(self.db)
            for s in self.current.values():s.dirty=False
            self.last_save=time.monotonic()
            self.publish()
        except Exception as e:self.fail(e)

    def clear(self):
        if self.language:self.language.reset()
        for s in self.current.values():
            s.pending=None
            s.history=[]

    def observe(self,sequence,now,form,motor,particles,packet,paused):
        if self.error:return
        try:
            if self.last_seq is not None and sequence<=self.last_seq:return
            self.last_seq=sequence
            self.enabled=motor.enabled
            phase=("disabled" if not motor.enabled else "paused" if paused else
                   "waiting_core" if self.core and not ready(self.core) else "learning")
            name=form if not motor.body else form+"-"+motor.body.body_id
            changed=self.context!=name or self.phase!=phase
            if changed:
                self.flush()
                if self.error:return
                self.language=None
                self.current={}
                self.phase=phase
                self.context=name
            if phase!="learning":
                if changed or time.monotonic()-self.last_save>15:self.flush()
                return
            extent=load=None
            def add(kind,a,b):
                k=kind+"/"+name
                if k not in self.current:self.current[k]=Stream(self,k)
                self.current[k].observe(max(0,min(1024,round(1024*a))),max(0,min(1024,round(1024*b))),now)
                return self.current[k].pending[0][4]
            if particles.sample:
                _,_,_,w,h=particles.sample
                extent=add("particles",w,h)
            else:
                for k,s in self.current.items():
                    if k.startswith("particles/"):s.pending=None;s.history=[]
            if packet is not None:
                # Только агрегаты принятого виртуального пакета, без углов и команд привода.
                samples=packet["frames"]*len(packet["rows"])
                effort=math.sqrt(sum(r[0] for r in packet["rows"])/samples)
                load=add("motion",min(1.,effort*25),min(1.,float(packet["error"])*50))
            if self.language is None and extent is not None and load is not None:
                self.language=Patterns(self.db,name)
            if self.language:self.language.observe(sequence,now,extent,load)
            if changed or any(s.dirty and s.total==s.loaded+1 for s in self.current.values()) or time.monotonic()-self.last_save>=10:
                self.flush()
        except Exception as e:self.fail(e)

    def report(self):
        self.flush()
        if self.error:return "Память BOGOM INTELLIGENCE недоступна. Движение работает отдельно."
        if self.phase=="disabled":return "Обучение выключено. Опыт сохранён."
        if self.phase=="paused":return "Обучение приостановлено вместе с движением."
        if self.phase=="waiting_core":return "Жду готовности локального CORE."
        if not self.current:return "Жду измерения тела на рабочем столе."
        lines=[]
        for key,s in self.current.items():
            label="Частицы" if key.startswith("particles/") else "Движение"
            data=s.status()
            msg=f"{label}. Точных прогнозов — {s.hits} из {s.total}. Из памяти — {s.loaded}."
            if s.pending:
                metric="размера" if label=="Частицы" else "нагрузки"
                msg+=f" Прогноз {metric} — {data['forecast']} ({data['method']})."
            lines.append(msg)
        if self.language:
            info=self.language.summary()
            lines.append(f"Связи размера и нагрузки — {len(info['concepts'])}. Совместных изменений — {info['events']}.")
        return " ".join(lines)

    def external(self,refresh=False):
        if not self.core:return "В тестовом сеансе внешние данные отключены."
        import subprocess
        import sys
        proc=getattr(self,"download",None)
        if proc and proc.poll() is None:return "Проверяю данные NOAA. Частицы продолжают работать."
        if refresh:
            if not self.enabled or self.phase!="learning":
                return "Сейчас обучение не активно."
            try:
                self.download=subprocess.Popen([sys.executable,"-E","-s","-B",str(Path(__file__).with_name("external.py"))],
                    stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                return "Проверяю открытые измерения NOAA. Результат по команде «Покажи данные NOAA»."
            except OSError:return "Не удалось запустить обновление."
        try:
            import feed, learner
            state=learner.read_state(Path.home()/".bogom/cell-v1"/(feed.TASK+".json"),feed.TASK)
            if not state:return "Нет локальных измерений NOAA."
            prefix="Обновление не принято. " if proc and proc.returncode else ""
            return (prefix+f"Сезонное изменение CO₂, NOAA. Учебных пар — {state['trained']}, "
                    f"проверочных — {state['held_out']}. Средняя ошибка — {state['metrics']['mae_ppm']:.3f} ppm.")
        except Exception:return "Локальные данные NOAA недоступны."
