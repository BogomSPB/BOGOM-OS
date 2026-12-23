"""Пассивная проверка начала и конца измеряемой нагрузки на одной виртуальной опоре.

Наблюдатель получает шесть каналов на общей шкале времени с шагом 0,25 мс.
Конец нагрузки в пределах разрешения не доказывает физического разрыва
контакта. События не дают разрешения на движение.
"""
from dataclasses import dataclass
import math


def _finite(value):
    return type(value) in (float, int) and math.isfinite(value)


@dataclass(frozen=True)
class LoadEvent:
    kind: str
    window: int
    receiver_tick: int
    reason: str = ""


class ReleaseWatch:
    """Один сеанс одной зоны. Для каждого подключения нужен новый объект session.

    acceleration и extension задают по два коэффициента приведения показаний
    к ньютонам для конкретного стенда. Применимы только после калибровки.
    """

    WAIT = 8      # 2 мс на доставку
    COUNT = 20    # 5 мс на отдельное окно

    def __init__(self, session, acceleration, extension):
        if type(session) is not object:
            raise ValueError("invalid_session")
        try:
            a, b = acceleration
            c, d = extension
            if (not all(_finite(v) for v in (a, b, c, d))
                    or not (a > 0 and b > 0 and c < 0 and d < 0)):
                raise ValueError("invalid_calibration")
        except (TypeError, OverflowError, ValueError) as error:
            raise ValueError("invalid_calibration") from error
        self._session = session
        self._a, self._b, self._c, self._d = a, b, c, d
        self._clock = 0
        self._pending = {}
        self._rows = []
        self._active = self._lost = self._outlier_seen = False
        self._high = self._low = 0
        self._vetoes = 0

    @property
    def lost(self):
        return self._lost

    @property
    def pending_release(self):
        return self._active and not self._lost

    @property
    def vetoes(self):
        """Сколько окончаний отклонено из-за показаний за время доставки."""
        return self._vetoes

    def _event(self, kind, reason=""):
        window = max(0, (self._clock - self.WAIT - 1) // self.COUNT)
        return LoadEvent(kind, window, self._clock, reason)

    def _fail(self, reason):
        self._lost = True
        self._pending.clear()
        self._rows.clear()
        return self._event("lost", reason)

    def _summarize(self, row):
        force, reaction, first, second, displacement, speed = row
        estimated = reaction - (self._a * first + self._b * second)
        difference = reaction - (self._c * displacement + self._d * speed)
        error = max(abs(estimated - force), abs(difference))
        if not math.isfinite(estimated) or not math.isfinite(error):
            raise ValueError("nonfinite_projection")
        return force, estimated, error

    @staticmethod
    def _quiet(rows):
        return (all(max(force, abs(estimate)) <= .005 and error <= .01
                    for force, estimate, error in rows)
                and sum(force for force, _, _ in rows) <= len(rows) * .001
                and abs(sum(estimate for _, estimate, _ in rows)) <= len(rows) * .001)

    def _current(self):
        # Между концом последнего окна и решением давление могло вернуться.
        # Нужны все шесть каналов вплоть до текущего такта включительно.
        recent = []
        for tick in range(self._clock - self.WAIT + 1, self._clock + 1):
            row = self._pending.get(tick)
            if row is None or None in row:
                return False
            recent.append(self._summarize(row))
        return self._quiet(recent)

    def _finish_window(self, rows):
        errors = [error for _, _, error in rows if error > .01]
        if errors:
            # Единственный умеренный выброс после начала нагрузки. Окно
            # целиком отбрасываем, оба следующих окна должны быть чистыми.
            if not self._active or self._outlier_seen or len(errors) != 1 or errors[0] > .03:
                return self._fail("disagreement")
            self._outlier_seen = True
            self._low = 0
            return None
        if not self._active:
            high = any(max(force, abs(estimate)) >= .15 for force, estimate, _ in rows)
            self._high = self._high + 1 if high else 0
            if self._high == 2:
                self._active = True
                self._low = 0
                return self._event("start")
            return None
        self._low = self._low + 1 if self._quiet(rows) else 0
        if self._low >= 2:
            if not self._current():
                self._vetoes += 1
                self._low = 0
                return None
            self._active = False
            self._high = 0
            return self._event("end")
        return None

    def read(self, session, arrival_tick, channels):
        """Такт приёмника начинается с 1. На каждом такте нужен кортеж из шести полей.

        Поле — пара (такт измерения, значение) или None. Порядок полей —
        сила в Н, реакция со знаком в Н, два ускорения в м/с², смещение в м,
        скорость в м/с. При тишине вызывающий передаёт шесть None.
        """
        if self._lost:
            return None
        if session is not self._session:
            return self._fail("session_changed")
        if type(arrival_tick) is not int or arrival_tick != self._clock + 1:
            return self._fail("receiver_clock")
        self._clock = arrival_tick
        if type(channels) is not tuple or len(channels) != 6:
            return self._fail("bad_channels")
        try:
            for index, item in enumerate(channels):
                if item is None:
                    continue
                if type(item) is not tuple or len(item) != 2:
                    return self._fail("bad_packet")
                tick, value = item
                if type(tick) is not int or tick < 1 or not 0 <= arrival_tick - tick <= self.WAIT:
                    return self._fail("source_clock")
                if not _finite(value) or (index == 0 and value < 0):
                    return self._fail("invalid_value")
                row = self._pending.setdefault(tick, [None] * 6)
                if row[index] is not None:
                    return self._fail("duplicate")
                row[index] = value
            due = arrival_tick - self.WAIT
            if due <= 0:
                return None
            row = self._pending.pop(due, None)
            if row is None or None in row:
                return self._fail("missing")
            self._rows.append(self._summarize(row))
            if len(self._rows) == self.COUNT:
                rows, self._rows = self._rows, []
                return self._finish_window(rows)
            return None
        except (OverflowError, ValueError):
            return self._fail("invalid_numeric_data")
