"""Команды рабочего стола. Входом служат только слова пользователя."""
from datetime import datetime, timezone
from pathlib import Path
import json
import text3d
import re
from motion_policy import NAMES,choose
from appearance import STUDIES, REST, frame

FORMS = {
    "octopus": (r"осьминог(?:а|ом)?|octopus", "осьминога"),
    "spider": (r"паук(?:а|ом)?|spider", "паука"),
    "wolf": (r"(?:(?:сер\w+|лесн\w+|бел\w+) )?(?:волк(?:а|у|ом)?|волчиц\w*|wolf)", "волка"),
    "bird": (r"птиц(?:а|у|ей|ы)|птичк\w*|ласточ\w*|bird", "птицу"),
    "flower": (r"цвет(?:ок|к\w*|оч\w*|ы|ами)|flower", "цветок"),
    "lantern": (r"фонар\w*|lantern", "фонарь"),
    "shell": (r"раковин\w*|ракуш\w*|shell", "ракушку"),
}
GEOMETRY = {s.object_form: s.geometry for s in STUDIES if s.object_form}
HELP = "Напишите «Создай робота с крыльями», «Сохрани модель», «Запомни форму как Миро», «Стань птицей», «Превратись в волка», «Стань пауком» или «Стань осьминогом». Ещё есть цветок, фонарь и ракушка. Команды «Покажи скелет», «Покажи опыт», «Покажи интеллект», «Замри», «Продолжай» и «Вернись»."
GEOMETRY["octopus"] = GEOMETRY["spider"] = GEOMETRY["wolf"] = GEOMETRY["generated"] = REST
# Название и уточнения сохраняем целиком. Короткие команды не должны поглощать составные.
SHAPE = re.compile(r"^(?:(?:привет|богом|ядро|пожалуйста|давай|теперь|сейчас|а|ну|можешь|ты|тогда|снова|хочу чтобы ты|прошу тебя) )*"
    r"(?:превратись|превратиться|превращайся|преврати себя|преврати меня|становись|стань|стать|обернись|соберись|прими (?:форму|облик|образ)|изобрази|нарисуй|покажи|показать|создай|сделай|построй|смоделируй|сгенерируй|собери|хочу увидеть)"
    r"(?: (?:мне|пожалуйста|себя|из частиц|в виде|теперь|в|во))* (.+)$")
def target(text):
    m = SHAPE.match(text)
    if not m:
        return None
    obj = re.sub(r" (?:пожалуйста|из частиц)$","",m[1]).strip()
    if not obj or re.match(r"^(?:как|где|что|сколько|зачем|когда|какой|мне|это|мой|мои|настройки|статус|помощь|список|код|пример|историю|погоду|время|файл|команды|текст|экран|ответ|вид сбоку|вид спереди|сбоку|спереди|в профиль)(?: |$)",obj):
        return None
    return obj

def status():
    try:
        p = Path.home()/"Library/Application Support/BOGOM/CORE-v2/health/panel-status.json"
        data = json.loads(p.read_bytes())
        age = (datetime.now(timezone.utc) - datetime.fromisoformat(data["observed_at"])).total_seconds()
        if data["schema"] == "bogom.core.panel-status/v1" and 0 <= age < 60:
            if data["state"] == "ready":
                return f'Ядро работает. Задач в очереди — {int(data["queue"])}. Оболочка работает без SOUL.'
            return "Фоновое ядро пока не готово."
    except (OSError, KeyError, TypeError, ValueError):
        pass
    return "Нет свежего отчёта от службы ядра. Рабочий стол доступен."

NUMBERS = {name: n for n,name in enumerate("ноль один два три четыре пять шесть семь восемь девять десять одиннадцать двенадцать тринадцать четырнадцать пятнадцать шестнадцать семнадцать восемнадцать девятнадцать двадцать".split())}
NUMBERS.update(одна=1,две=2)
def arithmetic(text):
    import ast,operator
    value=re.sub(r'^(?:сколько будет|вычисли|посчитай|чему равно)\s*','',text.lower().strip(' ?=.'))
    value=value.replace('×','*').replace('÷','/').replace(',','.').replace('−','-')
    if not re.fullmatch(r'[0-9+*/(). \-]{3,110}',value):return
    if not re.search('[+*/-]',value):return
    functions={ast.Add:operator.add,ast.Sub:operator.sub,ast.Mult:operator.mul,ast.Div:operator.truediv}
    def calc(t):
        if isinstance(t,ast.Constant) and type(t.value) in (float,int):n=t.value
        elif isinstance(t,ast.UnaryOp) and isinstance(t.op,ast.USub):n=-calc(t.operand)
        elif isinstance(t,ast.BinOp) and type(t.op) in functions:n=functions[type(t.op)](calc(t.left),calc(t.right))
        else:raise ValueError()
        if abs(n)>1e14:raise ValueError()
        return n
    try:return f'{value} = {calc(ast.parse(value,mode="eval").body):.12g}'.replace('.',',')
    except ZeroDivisionError:return 'На ноль делить нельзя.'
    except (SyntaxError,ValueError,TypeError):return None

def calculate(raw):
    text = " ".join(raw.casefold().replace("ё","е").strip(" ?.!=\n").split())
    m = re.fullmatch(r"(?:(?:сколько (?:будет|получится)|посчитай|вычисли) )?([а-я]+|-?\d{1,9}) *(плюс|минус|умножить на|разделить на|поделить на|[+*/×−-]) *([а-я]+|-?\d{1,9})",text)
    if not m:
        return arithmetic(raw)
    def number(s):
        return NUMBERS.get(s) if s.isalpha() else int(s)
    left,op,right = m.groups()
    x,y = number(left), number(right)
    if x is None or y is None:
        return None
    if op in ("плюс","+"):
        return f"{x} + {y} = {x+y}."
    if op in ("минус","-","−"):
        return f"{x} − {y} = {x-y}."
    if op in ("умножить на","*","×"):
        return f"{x} × {y} = {x*y}."
    if not y:
        return "На ноль делить нельзя."
    if x%y == 0:
        return f"{x} ÷ {y} = {x//y}."
    return f"{x} ÷ {y} ≈ {x/y:.9g}.".replace(".",",",1)

class Dialogue:
    def __init__(self,motor=None,particles=None):
        self.particles=particles
        self.now=0
        self.motor=motor
        self.storage=Path.home()/"Library/Application Support/BOGOM/Text3D"
        self.reset()
        self.last = None
        self.reply = None

    def reset(self):
        self.form, self.pace, self.angle = "self", .76, 0.
        self.cloud = self.pending = self.subject = None
        self.program=self.building=None
        self.behavior, self.paused = "still", False
        self.roles, self.guide = [], False

    def scene(self, neutral):
        if self.form != "self":
            neutral = frame("generated" if self.form in ("octopus","spider") else self.form, GEOMETRY[self.form], "show", self.pace, .44)
        return {**neutral, "pace": self.pace, "angle": self.angle, "cloud": self.cloud, "behavior": self.behavior, "paused": self.paused, "guide": self.guide}

    def handle(self, request):
        if not request:
            return None
        token = request["id"]
        text = request["text"]
        if not isinstance(text, str) or not 1 <= len(text) <= 2000 or type(token) is not int:
            raise ValueError("invalid_turn")
        if token != self.last:
            if "ready" in request:
                ready = request["ready"]
                if self.pending and type(ready) is int and ready == self.pending[0]:
                    self.cloud, self.subject = self.pending
                    self.program=self.building
                    self.pending = None
                    self.form, self.angle = "generated", 0.
                    self.behavior = choose(self.form,self.subject,request.get("behavior"))
                    self.paused = self.guide = False
                    roles=request.get("roles")
                    self.roles=roles if isinstance(roles,list) and 2<=len(roles)<=96 and all(type(k) is int and 0<=k<=14 for k in roles) else []
                    message = "Готово. " + NAMES[self.behavior]
                    if self.roles:
                        message += " Напишите «Покажи скелет», чтобы увидеть суставы."
                    elif self.behavior in ("walk","flight","hop","swim","crawl"):
                        message = "Не удалось выделить суставы. Показываю упрощённое движение."
                else:
                    message = "Сборка прервалась. Повторите запрос."
            else:
                self.pending = None
                self.wanted = None
                self.append=False
                message = self.command(text)
                if self.wanted:
                    try:
                        self.building=text3d.resolve(self.storage,self.wanted,token if self.wanted==self.subject else 0,self.program if self.append else None)
                        self.pending = (token,self.subject if self.append else self.wanted)
                    except (ValueError,OSError) as exc:
                        message=str(exc) if isinstance(exc,ValueError) else "Не удалось открыть локальную форму."
            self.reply = {"id":token, "answer":message, "form":self.form, "subject":self.subject}
            if self.pending:
                self.reply["generate"] = self.pending[1]
                self.reply["program"] = self.building
            self.last = token
        return self.reply

    def command(self, raw):
        result = calculate(raw)
        if result:
            return result
        text = " ".join(re.findall(r"[\w]+",raw.casefold().replace("ё","е")))
        extra=re.fullmatch(r"(?:добавь|прикрепи|пристрой) (?:к нему |к ней |еще )?(.+)",text)
        if extra:
            if not self.program:return "Сначала создайте объект по описанию."
            if len(extra[1])>240:return "Сократите описание деталей до 240 знаков."
            self.wanted=extra[1]
            self.append=True
            return None
        if text in ("сохрани модель","сохрани 3d","экспорт obj","сохрани объект","сохрани в obj"):
            if not self.program:return "Сначала создайте объект по описанию."
            try:
                path=text3d.write_obj(json.loads(self.program)["parts"],self.storage/"OBJ")
                return "Сохранил "+path.name+" в папку BOGOM/Text3D/OBJ."
            except (OSError,ValueError):return "Не удалось сохранить модель."
        remember=re.fullmatch(r"запомни (?:эту )?(?:форму|модель|объект) как (.+)",text)
        if remember:
            if not self.program:return "Сначала создайте объект по описанию."
            try:text3d.remember(self.storage,remember[1],self.program)
            except FileExistsError:return "Имя уже занято. Выберите другое."
            except (ValueError,OSError):return "Не удалось сохранить форму. Проверьте имя."
            return "Запомнил форму. Напишите «Создай "+remember[1]+"»."
        if self.particles:
            body=self.particles.answer(text,self.now)
            if body:return body
        if re.fullmatch(r"(?:привет|здравствуй(?:те)?|добрый (?:день|вечер)|доброе утро)(?: ядро| богом)?",text):
            return "Привет! Я здесь. О чём поговорим?"
        if re.fullmatch(r"(?:покажи )?(?:статус(?: ядра)?|состояние ядра|как работает ядро|проверь ядро)",text):
            return status()
        if re.search(r"\b(?:что ты умеешь|какие (?:есть )?(?:формы|команды|образы)|во? что (?:ты )?можешь превратиться|помощь)\b",text):
            return HELP
        if re.search(r"\b(?:не|никогда|зачем|почему|объясни|расскажи|напиши|придумай|цитирую|если)\b", text):
            return None
        t = re.sub(r"\b(?:богом|ядро|пожалуйста|давай|теперь|сейчас|а|ну|мне|можешь|ты|тогда|снова|хочу|увидеть|и)\b"," ",text)
        t = " ".join(t.split())
        if re.fullmatch(r"(?:вернись|вернись обратно|вернись (?:в|к) (?:исходную форму|исходной форме|себе)|вернись в|обратно|верни (?:ядро|исходную форму|обычный вид)|стань собой|стань ядром|превратись в|превратись обратно|исходная форма|сброс|домой|верни|обычный вид|ядро)", t) or text=="ядро":
            self.reset()
            return "Возвращаюсь к исходной форме."
        brain=getattr(self,"intelligence",None)
        if brain and t in ("покажи данные noaa","обнови данные noaa"):
            return brain.external(t.startswith("обнови"))
        if brain and t in ("покажи интеллект","покажи прогноз","прогноз","статус интеллекта","как учишься","чему научилось ядро","покажи обучение","bogom intelligence"):
            return brain.report()
        if self.motor:
            if t in ("чему научился","чему научилась","чему научилось","как идет обучение","покажи опыт","покажи прогресс","покажи опыт движения","покажи моторную память","статус обучения","что запомнил","сохрани опыт"):
                motor=self.motor.report(self.paused)
                if brain and t not in ("покажи опыт движения","покажи моторную память"):
                    return (motor+" " if self.motor.body else "")+brain.report()
                return motor
            if t in ("останови обучение","выключи обучение","приостанови обучение","перестань учиться"):
                self.motor.flush()
                self.motor.enabled=self.motor.store.learning(False)
                return "Обучение приостановлено. Прежние настройки движения сохраняются."
            if t in ("продолжай обучение","начни обучение","учись","включи обучение","возобнови обучение"):
                self.motor.enabled=self.motor.store.learning(True)
                return "Обучение включено. Наблюдаю за частицами и движением виртуальных суставов."
        if t in ("покажи скелет","покажи суставы","включи скелет","покажи кости","показать скелет","покажи свой скелет","покажи каркас"):
            if not self.roles:
                return "У этой формы нет автоматически рассчитанного скелета. Попробуйте создать другое существо."
            self.guide=True
            return f"Золотым показаны связи суставов. Сегментов в модели — {len(self.roles)-1}."
        if t in ("скрой скелет","спрячь скелет","выключи скелет","убери скелет","скрой суставы","убери каркас"):
            self.guide=False
            return "Показываю только частицы."
        if t in ("как устроено тело","как устроено твое тело","какие части тела","какие у тебя суставы","как устроен скелет"):
            if not self.roles:return self.particles.describe(self.now) if self.particles else "У этой формы нет автоматически рассчитанного скелета."
            names=("корпус","позвоночник","шея","голова","ноги","колени","стопы","крылья","кончики крыльев","хвост","плавники","щупальца","руки","уши","усики")
            parts=", ".join(n for i,n in enumerate(names) if i in self.roles)
            return f"Моё тело из частиц. Сегментов в модели — {len(self.roles)-1}. Предполагаемые части тела — {parts}. "+("Стою на паузе." if self.paused else NAMES[self.behavior])
        if t in ("стой","стоп","остановись","замри","замри на месте","останови движение","пауза"):
            self.paused = True
            return "Замираю."
        if t in ("двигайся","продолжай","продолжай движение","оживи","оживи образ","иди","иди дальше","лети","плыви","двигайся дальше","возобнови движение"):
            self.paused = False
            return NAMES[self.behavior]
        if text in ("как ты двигаешься","как ты будешь двигаться","какое движение"):
            return "Стою на паузе." if self.paused else NAMES[self.behavior]
        if text in ("другой вариант","еще вариант","еще один вариант","покажи другой вариант","попробуй еще раз","переделай","измени вариант") and self.subject:
            self.wanted = self.subject
            return None
        answers = []
        obj = target(text)
        example = re.fullmatch(r"(?:покажи|изобрази) (?:мне )?как (?:ходит|идет|летит|летает|плывет|плавает|прыгает|ползет|едет) (.+)",text)
        if example:
            obj = example[1]
        if not obj and self.form != "self":
            followup = re.fullmatch(r"(?:а )?теперь (?:в|во) (.+)",text)
            if followup:
                obj = followup[1]
        if obj:
            obj = re.sub(r" (?:котор[а-я]+ |и пусть (?:он[ао]? )?)(?:ходит|идет|летит|летает|плывет|плавает|прыгает|ползет|едет)(?: по (?:моему )?(?:рабочему столу|экрану))?$","",obj)
            obj = re.sub(r" (?:и |чтобы он[ао]? )?(?:полетай|летай|лети|летал[ао]?|походи|пройдись|иди|ходи|ходил[ао]?|плыви|плавай|двигайся)(?: по (?:моему )?(?:рабочему столу|экрану))?$","",obj)
            if " с " not in obj and " и " not in obj:obj = re.sub(r" (?:и )?(?:покажи )?(?:сбоку|спереди|в профиль|замедлись|ускорься)$","",obj)
        for form,(pattern,name) in FORMS.items():
            if re.fullmatch(r"(?:в )?(?:"+pattern+r")",obj or t):
                self.form, self.angle = form, 0.
                self.cloud = self.subject = self.program = None
                self.roles, self.guide = [], False
                self.behavior, self.paused = choose(form), False
                answers.append("Собираю из частиц " + name + ".")
                if form in ("wolf","bird"): answers.append(NAMES[self.behavior])
                break
        if obj and not answers and obj not in ("быстрее","медленнее","помедленнее","побыстрее","прямо","анфас","себя","профиль"):
            if len(obj)>240:
                return "Сократите описание формы до 240 знаков."
            self.wanted = obj
            return None
        if answers or re.fullmatch(r"(?:(?:покажи|повернись|поверни|двигайся|лети|сделай|чуть|еще|вид|немного) )?(?:сбоку|спереди|прямо|анфас|в профиль|замедли\w*|медленнее|помедленнее|быстрее|побыстрее|ускорь\w*|обычная скорость)",t):
            if re.search(r"\b(?:сбоку|в профиль)\b",t):
                self.angle = 1.18
                answers.append("Поворачиваюсь боком.")
            elif re.search(r"\b(?:спереди|прямо|анфас)\b",t):
                self.angle = 0.
                answers.append("Показываю спереди.")
            if re.search(r"\b(?:замедли|(?:по)?медленнее)",t):
                self.pace = max(.3, self.pace*.55)
                answers.append("Замедляюсь.")
            elif re.search(r"\b(?:ускорь|(?:по)?быстрее)",t):
                self.pace = min(2.,self.pace*1.65)
                answers.append("Ускоряюсь.")
            elif t=="обычная скорость":
                self.pace = .76
                answers.append("Возвращаю обычную скорость.")
        return " ".join(answers) or None
