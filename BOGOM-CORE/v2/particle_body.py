"""Одно виртуальное тело рабочего стола. При превращении меняется его строение."""
from body_skills import Body

class ParticleBody:
    def __init__(self):
        self.body=Body("virtual","desktop.particles",0)
        self.revision=0
        self.contact_until=-1
        self.sample=None
        self.shift=[0.,0.]

    def morph(self):
        self.revision+=1
        self.contact_until=-1
        self.sample=None
        self.shift=[0.,0.]

    def observe(self,screens,now,paused):
        self.sample=None
        for key in sorted(screens):
            screen=screens[key]
            if not isinstance(screen,dict) or screen.get("screen_visible") is not True:continue
            data=screen.get("particles")
            if not isinstance(data,dict) or data.get("revision")!=self.revision:continue
            total=data.get("count")
            if type(total) is not int or not 1<=total<=2**24:continue
            box=data.get("box")
            if not isinstance(box,list) or len(box)!=6 or not all(type(v) in (float,int) and 0<=v<=1 for v in box):continue
            l,b,r,t,x,y=box
            if not l<=x<=r or not b<=y<=t:continue
            if data.get("touch") is True:self.contact_until=now+8
            item=(total,x,y,r-l,t-b)
            if self.sample and not data.get("touch"):continue
            self.sample=item
            # Коррекция только при приближении основной массы к краю экрана.
            if not paused and not data.get("touch") and data.get("moving") is True:
                for i,(lo,hi) in enumerate(((l,r),(b,t))):
                    step=max(0.,.04-lo)-max(0.,hi-.96)
                    self.shift[i]=max(-.12,min(.12,.75*self.shift[i]+1.35*step))

    def state(self,now):
        state={"kind":self.body.mode,"id":self.body.body_id,"revision":self.revision,
               "contact":now<=self.contact_until,"observed":self.sample is not None}
        if self.sample:
            n,x,y,w,h=self.sample
            state.update(particles=n,center=[x,y],size=[w,h])
        return state

    def describe(self,now):
        if not self.sample:return "Моё тело на компьютере состоит из частиц. Сейчас нет свежего измерения его положения."
        n,x,y,w,h=self.sample
        where="слева" if x<.37 else "справа" if x>.63 else "по центру"
        height="внизу" if y<.36 else "вверху" if y>.64 else "на средней высоте"
        touch=" Недавно было касание." if now<=self.contact_until else ""
        count=f"{n:,}".replace(","," ")
        return (f"Моё тело состоит из частиц. Сейчас на экране их {count}. Я {where}, {height}. "
                f"По ширине занимаю около {w:.0%} экрана, по высоте — {h:.0%}."+touch)

    def answer(self,text,now):
        if text in ("как ты превращаешься","как ты создаешь тело","как ты выбираешь форму","как ты меняешь форму","откуда ты знаешь как выглядит тело"):
            return "Я понимаю текстовые команды и собираю тело из частиц по геометрическому описанию. Движения суставов уточняю по собственному опыту."
        if text in ("ты чувствуешь касание","ты почувствовал касание","было касание","я тебя касался","ты чувствуешь прикосновение","я тебя трогал"):
            if now<=self.contact_until:return "За последние восемь секунд было касание моих частиц."
            return "Сейчас нет данных о недавнем касании."
        if text in ("где ты","где ты сейчас","где твое тело","где ты находишься","какое у тебя тело","что является твоим телом","что такое твое тело","из чего ты состоишь","из чего состоит твое тело","опиши свое тело","покажи состояние тела","сколько в тебе частиц","сколько у тебя частиц","ты видишь свое тело","как ты воспринимаешь свое тело","что ты считаешь своим телом","где ты на экране"):
            return self.describe(now)
