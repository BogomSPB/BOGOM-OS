# SPDX-License-Identifier: AGPL-3.0-only
"""Календарные напоминания, таймеры устройства и шаги мира для PLAN.

Вызывается доверенным приложением с отдельным ключом одной личности.
Появление записи в очереди не разрешает исполнение физического действия.
"""
from datetime import datetime, timedelta, timezone
from dataclasses import dataclass
import hmac
import json
import secrets
from uuid import uuid4
from zoneinfo import ZoneInfo

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from local_scheduler import _identifier, _number
from plan_queue import PlanQueue

_LABEL = b"BOGOM/plan-calendar/1/"
_MAX_DEADLINE = (1 << 63) - 1


@dataclass(frozen=True)
class Sample:
    utc: int
    uptime: int
    boot: str

    def __post_init__(self):
        _number(self.utc)
        _number(self.uptime)
        _identifier(self.boot)
        if self.utc > 253402214399:
            raise ValueError("invalid_calendar_time")


@dataclass(frozen=True)
class World:
    world: str
    history: str
    tick: int

    def __post_init__(self):
        _identifier(self.world)
        _identifier(self.history)
        _number(self.tick)


@dataclass(frozen=True)
class Notice:
    task: str
    series: str
    position: int
    skipped: int


@dataclass(frozen=True)
class Poll:
    queued: tuple[Notice, ...]
    review: tuple[tuple[str, str], ...]


def _instant(local, zone):
    # При переводе часов назад используется первое вхождение местного времени.
    aware = local.replace(tzinfo=zone, fold=0)
    utc = aware.astimezone(timezone.utc)
    if utc.astimezone(zone).replace(tzinfo=None) != local:
        raise ValueError("missing_local_time")
    return int(utc.timestamp())


def _occurrence(first, index, repeat):
    if repeat == "yearly":
        year = first.year + index
        try:
            return first.replace(year=year)
        except ValueError:
            # 29 февраля в невисокосном году отмечается 28 февраля.
            return first.replace(year=year, day=28)
    return first + timedelta(days=index * (7 if repeat == "weekly" else 1))


def _calendar_due(rule, utc):
    first = datetime.fromisoformat(rule["local"])
    repeat = rule["repeat"]
    if utc < rule["first_utc"]:
        return None
    if repeat == "once":
        return 0
    zone = ZoneInfo(rule["zone"])
    today = datetime.fromtimestamp(utc, zone).date()
    if repeat == "yearly":
        index = today.year - first.year
    else:
        index = (today - first.date()).days // (7 if repeat == "weekly" else 1)
    if index < 0:
        return None
    if _instant(_occurrence(first, index, repeat), zone) > utc:
        index -= 1
    return index if index >= 0 else None


class PlanCalendar:
    """Единственный календарь на файл PlanQueue. Имена и даты закрыты."""

    def __init__(self, queue, key):
        if not isinstance(queue, PlanQueue) or type(key) is not bytes or len(key) != 32:
            raise ValueError("dedicated_calendar_key_required")
        self.queue = queue
        self._cipher = AESGCM(hmac.digest(key, _LABEL + b"records", "sha256"))
        self._ids = hmac.digest(key, _LABEL + b"tasks", "sha256")
        with self.queue._queue._transaction() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS agenda (
                          id TEXT PRIMARY KEY NOT NULL, record BLOB NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS reminders (
                          task TEXT PRIMARY KEY NOT NULL, series TEXT NOT NULL, position INTEGER NOT NULL,
                          UNIQUE(series,position))""")
            if not db.execute("SELECT 1 FROM agenda LIMIT 1").fetchone():
                if db.execute("SELECT 1 FROM reminders LIMIT 1").fetchone():
                    raise ValueError("missing_calendar")
                self._put(db, "_clock", {"previous": None, "blocked": False})
            self._read(db, "_clock")

    def _put(self, db, identifier, data):
        nonce = secrets.token_bytes(12)
        plain = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()
        record = nonce + self._cipher.encrypt(nonce, plain, _LABEL + identifier.encode())
        db.execute("""INSERT INTO agenda VALUES (?,?) ON CONFLICT(id)
                      DO UPDATE SET record=excluded.record""", (identifier, record))

    def _read(self, db, identifier):
        row = db.execute("SELECT record FROM agenda WHERE id=?", (identifier,)).fetchone()
        if row is None:
            raise KeyError("unknown_calendar_record")
        raw = row[0]
        return json.loads(self._cipher.decrypt(raw[:12], raw[12:], _LABEL + identifier.encode()))

    def _new(self, title, rank, **condition):
        if type(title) is not str or not title.strip() or len(title) > 1024:
            raise ValueError("invalid_title")
        series = uuid4().hex
        with self.queue._queue._transaction() as db:
            self._read(db, "_clock")
            self._put(db, series, dict(title=title, rank=_number(rank), last=-1,
                                      cancelled=False, **condition))
        return series

    def calendar(self, title, local, zone, *, repeat="once", rank=10):
        if (type(local) is not datetime or local.tzinfo is not None or local.microsecond
                or local.fold or repeat not in ("once", "daily", "weekly", "yearly")):
            raise ValueError("local_datetime_and_repeat_required")
        instant = _instant(local, ZoneInfo(zone))
        return self._new(title, rank, kind="calendar", local=local.isoformat(),
                         zone=zone, first_utc=instant, repeat=repeat)

    def timer(self, title, sample, *, seconds, rank=10):
        if type(sample) is not Sample:
            raise ValueError("expected_sample")
        return self._new(title, rank, kind="timer", boot=sample.boot, high=sample.uptime,
                         target=_number(sample.uptime + _number(seconds, 1)))

    def world(self, title, stamp, *, ticks, rank=10):
        if type(stamp) is not World:
            raise ValueError("expected_world")
        return self._new(title, rank, kind="world", world=stamp.world,
                         history=stamp.history, high=stamp.tick,
                         target=_number(stamp.tick + _number(ticks, 1)))

    def describe(self, series):
        with self.queue._queue._read_snapshot() as db:
            return self._read(db, _identifier(series))

    def _task(self, series, index):
        return hmac.digest(self._ids, f"{series}/{index}".encode(), "sha256").hex()

    def reminder(self, task):
        """Только доверенная программа после проверки текущего доступа."""
        with self.queue._queue._read_snapshot() as db:
            db.execute("BEGIN")
            row = db.execute("SELECT series,position FROM reminders WHERE task=?",
                             (_identifier(task),)).fetchone()
            if row is None:
                return None
            if self._task(*row) != task:
                raise ValueError("reminder_mismatch")
            rule = self._read(db, row[0])
            return None if rule["cancelled"] else rule["title"]

    def _change(self, series, rank=None):
        with self.queue._queue._transaction() as db:
            rule = self._read(db, _identifier(series))
            if rule["cancelled"]:
                return False
            if rank is None:
                rule["cancelled"] = True
            else:
                rule["rank"] = _number(rank)
            self._put(db, series, rule)
            for task, index in db.execute("SELECT task,position FROM reminders WHERE series=?", (series,)):
                if self._task(series, index) != task:
                    raise ValueError("reminder_mismatch")
                if rank is None:
                    self.queue._cancel(db, task)
                else:
                    self.queue._prioritize(db, task, rank)
            return True

    def cancel(self, series):
        return self._change(series)

    def prioritize(self, series, rank):
        return self._change(series, _number(rank))

    def _clock(self, db, sample, confirmed):
        state = self._read(db, "_clock")
        previous = state["previous"]
        if previous is not None:
            boot, utc, uptime = previous
            wall_delta = sample.utc - utc
            elapsed = sample.uptime - uptime
            if wall_delta < 0 or (boot == sample.boot and
                                  (elapsed < 0 or abs(wall_delta - elapsed) > 2)):
                state["blocked"] = True
        if confirmed:
            state["blocked"] = False
        state["previous"] = [sample.boot, sample.utc, sample.uptime]
        self._put(db, "_clock", state)
        return state["blocked"]

    @staticmethod
    def _due(rule, sample, worlds, blocked):
        if rule["kind"] == "calendar":
            if blocked:
                return None, "verify_calendar"
            try:
                return _calendar_due(rule, sample.utc), None
            except ValueError:
                return None, "verify_local_time"
        if rule["kind"] == "timer":
            if (rule.get("interrupted") or sample.boot != rule["boot"]
                    or sample.uptime < rule["high"]):
                rule["interrupted"] = True
                return None, "verify_boot"
            rule["high"] = sample.uptime
            return (0 if sample.uptime >= rule["target"] else None), None
        stamp = worlds.get(rule["world"])
        if stamp is None:
            return None, "missing_world"
        if stamp.history != rule["history"] or stamp.tick < rule["high"]:
            return None, "verify_history"
        rule["high"] = stamp.tick
        return (0 if stamp.tick >= rule["target"] else None), None

    def poll(self, sample, *, worlds=(), confirmed_clock=False):
        if type(sample) is not Sample or type(confirmed_clock) is not bool:
            raise ValueError("expected_clock_sample")
        current = {}
        for stamp in worlds:
            if type(stamp) is not World or stamp.world in current:
                raise ValueError("ambiguous_world")
            current[stamp.world] = stamp
        queued, review = [], []
        with self.queue._queue._transaction() as db:
            blocked = self._clock(db, sample, confirmed_clock)
            ids = db.execute("SELECT id FROM agenda WHERE id!='_clock' ORDER BY rowid").fetchall()
            for series, in ids:
                rule = self._read(db, series)
                if rule["cancelled"] or (rule["last"] >= 0 and rule.get("repeat", "once") == "once"):
                    continue
                before = rule.copy()
                index, reason = self._due(rule, sample, current, blocked)
                if reason:
                    review.append((series, reason))
                if index is None or index <= rule["last"]:
                    if before != rule:
                        self._put(db, series, rule)
                    continue
                # После перерыва нужна одна актуальная подсказка, а не серия
                # исполнительных команд за каждый пропущенный день.
                task = self._task(series, index)
                self.queue._add(db, task, [task], rank=rule["rank"], deadline=_MAX_DEADLINE)
                db.execute("INSERT INTO reminders VALUES (?,?,?)", (task, series, index))
                queued.append(Notice(task, series, index, index-rule["last"]-1))
                rule["last"] = index
                self._put(db, series, rule)
        return Poll(tuple(queued), tuple(review))
