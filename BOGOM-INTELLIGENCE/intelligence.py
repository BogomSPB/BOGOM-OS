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
    @staticmethod
    def study_object(body,view,spec,points,history,now_ns):
        """Один контур восприятия внешнего предмета, отдельно от собственного тела."""
        from object_handling import require_virtual
        from object_learning import ObjectStudy
        require_virtual(body,view,spec,now_ns)
        return ObjectStudy(spec,points,history.studies(spec),history.related_studies(spec))

    @staticmethod
    def experiment(station,seed,*,history=None,budget=64):
        """Выбор проверок для неизвестного предмета на изолированном стенде."""
        from causal_study import Experiment
        hints,reference=history.suggest(station) if history is not None else ((),())
        return Experiment(station,seed,budget,hints,reference)

    @staticmethod
    def passage_test(folder, identity, size=20, *, replay=False):
        """Свободен ли прямой путь в конкретной виртуальной сборке."""
        from cause_memory import route
        from semantic_memory import Meanings
        return route(Meanings(folder), identity, size, replay=replay)

    @staticmethod
    def test_relation(folder, identity, *, replay=False):
        """Идентификатор записи, в которой впервые предложено отношение."""
        from cause_memory import relation
        from semantic_memory import Meanings
        return relation(Meanings(folder), identity, replay=replay)

    @staticmethod
    def analogies(folder):
        """Перенос проверяемых отношений между задачами этого профиля."""
        from analogy_memory import Analogies
        from semantic_memory import Meanings
        return Analogies(Meanings(folder))

    @staticmethod
    def information(folder):
        """Поиск различающих наблюдений по текущей задаче и доступным операциям."""
        from information_memory import Information
        from semantic_memory import Meanings
        return Information(Meanings(folder))

    @staticmethod
    def hypotheses(folder):
        """Объяснения события и проверка на изолированных копиях."""
        from hypothesis_memory import Hypotheses
        from semantic_memory import Meanings
        return Hypotheses(Meanings(folder))

    @staticmethod
    def inner_world(folder,*,case_bytes=None):
        """Прогноз и проверка цепочек действий по общей памяти событий."""
        from inner_memory import InnerWorlds
        from semantic_memory import Meanings
        return InnerWorlds(Meanings(folder),case_bytes=case_bytes)

    @staticmethod
    def explain_event(folder,name,scope,read,*,roots,values=None,budget=252,extra_mount=None):
        """На копиях доступны также взаимные перестановки предметов и креплений.
        При расхождении в самом начале меняем вопрос, сохраняя общий счёт проб.
        """
        from hypothesis_origin import discover
        api = Intelligence.hypotheses(folder)
        observation = api.investigate(name,scope,read,roots=roots,values=values,budget=budget)
        spent = observation.get('spent',0)
        origin = None
        if observation['status']=='changed_baseline' and spent==1:
            # Сбой посреди серии может означать дрейф. Такой опыт не продолжаем.
            origin = discover(api,name,read,roots,values,extra_mount,budget-spent,
                              anchor=observation['episode'])
            spent += origin.get('spent',0)
        return dict(observation=observation,origin=origin,spent=spent,executable=False)

    @staticmethod
    def abstractions(folder):
        """Понятия, выведенные из задач и опытов данного профиля."""
        return Intelligence.analogies(folder).concepts()

    @staticmethod
    def missing_concepts(folder,name,*,record=True):
        """Объяснение пробела и следующий вопрос. При записи прогноз фиксируется до ответа."""
        return Intelligence.analogies(folder).diagnose(name,record=record)

    @staticmethod
    def expand_reasoning(folder,name,observe,*,source,limit=64,review=None,review_source=None):
        """От аналогий к новому представлению. Контроль получает только входы после фиксации."""
        return Intelligence.analogies(folder).investigate(
            name,observe,source=source,limit=limit,review=review,review_source=review_source)

    @staticmethod
    def discoveries(folder):
        """Свойства и связи по зафиксированным пробам этого профиля."""
        from facet_memory import Notebook
        from semantic_memory import Meanings
        return Notebook(Meanings(folder))

    @staticmethod
    def functional_concepts(folder):
        """Пересчитать группы по исходам испытаний в этом профиле."""
        from affordances import Experience
        from semantic_memory import Meanings
        return Experience(Meanings(folder))

    @staticmethod
    def physical_concepts(folder):
        """Перестраиваем физические понятия по проверенным наблюдениям."""
        from concept_memory import Library
        return Library(folder)

    @staticmethod
    def transfer(station,body,seed,model):
        from contact_transfer import Transfer
        return Transfer(station,body,seed,model)

    @staticmethod
    def discover_body(bench,sensor,*,journal=None,target_level=None):
        """Изолированные пробы. Не подключается к приводу устройства."""
        from body_discovery import investigate
        if journal is not None:
            return journal.study(bench,sensor,target_level=target_level)
        return investigate(bench,sensor,target_level=target_level)

    @staticmethod
    def imagine(scope,sensor,*,journal=None):
        """Сравнение маршрутов и коррекция прогноза по шагам в виртуальной ячейке."""
        from deliberation import Deliberation
        if journal is not None:
            return journal.study(scope,sensor)
        return Deliberation(scope).run(sensor)

    @staticmethod
    def journeys(folder):
        """Перенос проверяемых гипотез между виртуальными установками."""
        from world_return import Journeys
        return Journeys(folder)

    @staticmethod
    def think(record,goal=None,*,step=0):
        """Повторно проиграть варианты до указанного шага без вызова датчиков."""
        from deliberation import reconsider
        return reconsider(record,goal,step)

    def observe_world(self,now,particles,items=(),external=False):
        if self.error or self.phase!='learning':
            self.desktop_model=None
            return
        if self.desktop_model is None:
            from desktop_prediction import DesktopPrediction
            self.desktop_model=DesktopPrediction()
        self.desktop_model.update(now,particles,items,external)

    @staticmethod
    def discover_measurement(body,examples,*,journal=None):
        """Определить дефицит данных и проверить выбранные измерения на новой группе."""
        from contact_inquiry import Knowledge,calibrate
        if journal is not None:
            return journal.knowledge(body,examples)
        return Knowledge(calibrate(body,examples))

    @staticmethod
    def inquire(knowledge,station,seed,sensor,*,journal=None):
        """Прогноз до контрольной нагрузки и пересмотр локальной версии по свидетельствам."""
        from contact_inquiry import investigate
        if journal is not None:
            return journal.study(knowledge,station,seed,sensor)
        return investigate(knowledge,station,seed,sensor)

    @staticmethod
    def learning_goals(folder):
        from curriculum_memory import Curriculum
        return Curriculum(folder)

    @staticmethod
    def long_term_goals(folder):
        from long_term import Horizon
        return Horizon(folder)

    @staticmethod
    def created_skills(folder):
        from skill_library import Skills
        return Skills(folder)

    @staticmethod
    def reasoning_methods(folder):
        """Самостоятельный поиск способов вывода на изолированных наблюдениях."""
        from reasoning_memory import Reasoning
        return Reasoning(folder)

    @staticmethod
    def transferable_skills(folder):
        from transfer_library import Transfer
        return Transfer(folder)

    @staticmethod
    def surface_comparison(session, body, subjects, sites, *, order=None):
        """Сравнение двух образцов по согласованной карте виртуальных участков."""
        from contact_coverage import Survey
        return Survey(session,body,subjects,sites,order=order)

    @staticmethod
    def comparisons(folder, **options):
        from comparison_cycle import Comparison
        return Comparison(folder, **options)

    def _conversation(self):
        from semantic_dialogue import Conversation
        if not hasattr(self, 'semantics'):
            self.semantics = Conversation(self.folder)
        return self.semantics

    def semantic_scene(self, world, before, title):
        return self._conversation().scene(world, before, title)

    def semantic_turn(self, dialogue, turn):
        return self._conversation().handle(dialogue, turn)

    def comparison_dialogue(self,raw):
        from comparison_dialogue import answer
        return answer(self,raw)

    def experiment_dialogue(self,raw,normalized):
        from created_dialogue import answer_skills
        created=answer_skills(self,raw,normalized)
        if created is not None:
            return created
        from horizon_dialogue import respond_horizon
        plan=respond_horizon(self,raw,normalized)
        if plan is not None:
            return plan
        from learning_goals import answer_goals
        reply=answer_goals(self,raw,normalized)
        if reply is not None:
            return reply
        from inquiry_dialogue import answer_inquiry
        response=answer_inquiry(self,raw,normalized)
        if response is not None:
            return response
        from thought_dialogue import answer_thought
        reply=answer_thought(self,raw,normalized)
        if reply is not None:
            return reply
        from world_dialogue import answer_world
        reply=answer_world(self,raw,normalized)
        if reply is not None:
            return reply
        from body_dialogue import answer_body
        answer_from_body=answer_body(self,raw,normalized)
        if answer_from_body is not None:
            return answer_from_body
        from concept_dialogue import respond
        reply=respond(self,raw,normalized)
        if reply is not None:
            return reply
        from experiment_dialogue import answer
        return answer(self,raw,normalized)

    def object_report(self,labels=None):
        from object_profiles import report
        return report(self.folder,labels or {})

    def __init__(self,folder,native,core=None,*,comparison_witnesses=None):
        # Адаптеры журналов задаёт приложение, подключившее виртуальный стенд.
        self.comparison_witnesses=dict(comparison_witnesses or {})
        self.folder=Path(folder)
        self.core=core
        from learning_goals import Scheduler
        self.goals=Scheduler(self)
        self.db=None
        self.error=None
        self.current={}
        self.last_seq=None
        self.context=None
        self.desktop_outline=None
        self.desktop_model=None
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
        return dict(version='2.2.0-alpha.2',pid=self.pid,updated=time.time(),state=self.phase,error=self.error,
                    enabled=self.enabled,prior=self.gpu["checksum"] if self.gpu else None,
                    language=self.language.summary() if self.language else None,
                    streams={k:v.status() for k,v in self.current.items()})

    def publish(self):
        tmp=self.folder/f".status-{self.pid}"
        with open(tmp,"w",encoding="utf-8") as f:
            json.dump(self.summary(),f,ensure_ascii=False)
        os.chmod(tmp,0o600)
        os.replace(tmp,self.folder/"status.json")

    def close(self):
        self.goals.close()
        if self.db is not None:
            try:
                self.flush()
            finally:
                self.db.close()
                self.db=None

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
        self.desktop_outline=None
        self.desktop_model=None
        if self.language:self.language.reset()
        for s in self.current.values():
            s.pending=None
            s.history=[]

    def observe(self,sequence,now,form,motor,particles,packet,paused):
        if self.error:return
        try:
            if self.last_seq is not None and sequence<=self.last_seq:return
            self.last_seq=sequence
            # Только текущая проекция, отдельно от опыта и параметров стенда.
            self.desktop_outline=None if paused else getattr(particles,'outline',None)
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
            self.goals.tick()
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
