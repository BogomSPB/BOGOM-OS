"""Локальный выбор собственного облика и того, чем стоит поделиться с наблюдателем."""
from __future__ import annotations
from dataclasses import asdict, dataclass, replace
from hashlib import sha256
import math
import re


@dataclass(frozen=True)
class Geometry:
    aperture: float
    twist: float
    folds: float
    stretch: float
    lean: float
    filament: float
    hue: float
    tilt: float


REST = Geometry(.70, .62, .41, .47, .59, .68, .47, .57)
SCENE_SCHEMA = "bogom.presence.1"


@dataclass(frozen=True)
class Study:
    words: str
    object_form: str | None
    geometry: Geometry


# Словарь доступных изобразительных средств. Одна тема допускает и предмет, и абстракцию.
STUDIES = (
    Study("течени|волн|ветер|ветр|поток|водоворот", None,
          Geometry(.90, .88, .27, .29, .75, .83, .25, .75)),
    Study("пол[её]т|летат|летаю|крыл|птиц|ласточ", "bird",
          Geometry(.82, .33, .29, .20, .79, .84, .33, .70)),
    Study("растени|росток|цвето[кч]|цветы|лепест|прораст|ботан", "flower",
          Geometry(.55, .42, .90, .80, .33, .53, .82, .42)),
    Study("сияни|свет|свечени|огон|фонар|преломл", "lantern",
          Geometry(.38, .36, .34, .82, .49, .85, .91, .30)),
    Study("раковин|спирал|моллюск|виток|витк", "shell",
          Geometry(.76, .93, .64, .50, .72, .37, .59, .74)),
)
_STUDY_PATTERNS = tuple(re.compile(r"\b(?:" + s.words + ")") for s in STUDIES)
_SKIP_CLAUSE = re.compile(r"\b(?:не|нет|без|стань|изобрази|превратись|покажи)\b")


def clauses(rows):
    for row in rows:
        for part in re.split(r"[,.;!?\n]", row.casefold()):
            if part.strip() and not _SKIP_CLAUSE.search(part):
                yield " ".join(part.split())


def topic_counts(rows):
    # Повтор той же фразы не усиливает предпочтение. Сохраняются только тематические веса.
    texts = set(clauses(rows))
    return tuple(min(4, sum(bool(pattern.search(s)) for s in texts)) for pattern in _STUDY_PATTERNS)


def mix(a, b, weight):
    return Geometry(*(round(x + (y - x) * weight, 5)
                      for x, y in zip(asdict(a).values(), asdict(b).values())))


def weighted_shape(weights):
    total = sum(weights)
    values = zip(*(asdict(study.geometry).values() for study in STUDIES))
    return Geometry(*(sum(v * w for v, w in zip(axis, weights)) / total for axis in values))


@dataclass(frozen=True)
class Portrait:
    home: Geometry
    goals: tuple
    knowledge: tuple
    lessons: tuple
    explore: float
    share: float
    reserve: float
    literal: float


def portrait(profile, learned=()):
    if profile is None:
        return None
    character = " ".join(clauses((*profile.get("character", ()), *profile.get("communication", ()),
                                 *profile.get("goals", ()))))
    def wants(stems):
        return float(bool(re.search(r"\b(?:" + stems + ")", character)))

    explore = wants("любозна|любопыт|исслед|изуч|эксперимент|искать")
    share = wants("делит|делюс|поделит|показыв|объясн|общитель|помог|рассказыв")
    reserve = wants("сдержан|наблюдать молча|осмотрител|уедин|молчал|созерца")
    literal = wants("нагляд|предметн|конкрет|узнаваем")
    goals = topic_counts((*profile.get("goals", ()), profile.get("purpose", "")))
    knowledge = topic_counts(profile.get("starting_knowledge", ()))
    lessons = topic_counts(learned)

    # Устойчивая исходная вариация одной SOUL. Отображаемое имя, устройство и часы сюда не входят.
    grain = sha256(("bogom-presence-v1/" + profile["soul_id"]).encode()).digest()
    home = Geometry(*(round(.18 + .64 * byte / 255, 5) for byte in grain[:8]))
    home = replace(home, aperture=.75 * home.aperture + .25 * (.38 + .47 * explore),
                   filament=.78 * home.filament + .22 * (.32 + .55 * reserve))
    prior = tuple(3 * g + k for g, k in zip(goals, knowledge))
    if sum(prior):
        home = mix(home, weighted_shape(prior), .44)
    if sum(lessons):
        # Опыт сдвигает привычную форму постепенно, с убывающим влиянием повторов.
        weights = tuple(n * (1 + .35 * min(g, 2)) for n, g in zip(lessons, goals))
        home = mix(home, weighted_shape(weights), .26 * (1 - math.exp(-sum(lessons) / 6)))
    return Portrait(home, goals, knowledge, lessons, explore, share, reserve, literal)


def choose_study(p):
    # Сравниваем «остаться собой», предметный пример и свободный этюд по собственным целям.
    best = .56 + .48 * p.reserve
    choice = None
    for i, study in enumerate(STUDIES):
        g, k, n = p.goals[i], p.knowledge[i], p.lessons[i]
        if not (g or k or n):
            continue
        affinity = .20 * min(g, 2) + .09 * min(k, 2) + .10 * min(n, 2)
        affinity += .32 * p.share + .16 * p.explore
        abstract = affinity + .10 * p.explore
        literal = affinity + .26 * p.literal + .06 * min(k + n, 2) - .10
        for score, form in ((abstract, "self"), (literal, study.object_form)):
            if form and score > best:
                best = score
                choice = form, mix(p.home, study.geometry, .84)
    return choice


def frame(form, geometry, intent, pace, energy):
    return {"schema": SCENE_SCHEMA, "form": form, "geometry": asdict(geometry), "intent": intent,
            "pace": round(pace, 4), "warmth": round(geometry.hue, 4), "energy": round(energy, 4)}


class Appearance:
    def __init__(self, started=None):
        self.last = None
        self.started = started
        self.considered = None
        self.study = None

    def update(self, now, personal=None):
        if not math.isfinite(now) or self.last is not None and now < self.last:
            raise ValueError("appearance_clock")
        self.last = now
        if personal is None:
            self.started = self.considered = self.study = None
            return frame("self", REST, "neutral", .76, .12)
        if self.considered != personal:
            if self.started is None or self.considered is not None:
                self.started = now
            self.considered = personal
            self.study = choose_study(personal)
        pace = .70 + .26 * personal.explore - .12 * personal.reserve
        elapsed = now - self.started
        pause = 2.2 + 1.6 * personal.reserve + .8 * (1 - personal.share) + .5 * personal.home.folds
        duration = 5.5 + 2 * personal.explore + personal.home.twist
        if self.study and pause <= elapsed < pause + duration:
            form, geometry = self.study
            return frame(form, geometry, "show", pace, .33)
        return frame("self", personal.home, "home", pace, .15)
