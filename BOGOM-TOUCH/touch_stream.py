"""Пассивное наблюдение силы на одной зоне тела. Никаких команд и записей на диск."""
import math
from numbers import Integral, Real
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "BOGOM-MOTION"))
from body_skills import Body


def _number(value):
    if isinstance(value, bool) or not isinstance(value, Real):
        return None
    try:
        value = float(value)
    except (OverflowError, TypeError, ValueError):
        return None
    return value if math.isfinite(value) and value >= 0 else None


class TouchStream:
    """Два последовательных показания подтверждают начало или конец касания.

    Сила задана в ньютонах, время в секундах по монотонным часам источника.
    Полное исчезновение показаний вызывающая сторона передаёт как force_n=None.
    Сам датчик силы не определяет, какая сторона двигалась до контакта.
    """

    def __init__(self, body, site, *, on_n=.15, off_n=.06, max_gap_s=.015):
        if type(body) is not Body:
            raise ValueError("invalid_body")
        if (type(site) is not str or not site.isprintable()
                or not 1 <= len(site) <= 128 or site.strip() != site):
            raise ValueError("invalid_site")
        on, off, gap = map(_number, (on_n, off_n, max_gap_s))
        if on is None or off is None or off >= on or not gap:
            raise ValueError("invalid_settings")
        self._body, self._site = body, site
        self._on, self._off, self._gap = on, off, gap
        self._seq = self._time = self._reason = None
        self._clear()

    def _clear(self):
        self._first = self._start = self._low = None
        self._active = False
        self._peak = 0.

    @property
    def active(self):
        return self._active

    @property
    def reason(self):
        return self._reason

    def _event(self, kind, seq, until):
        return dict(kind=kind, body_id=self._body.body_id, session=self._body.session,
                    site=self._site, seq=seq, first_seq=self._first if self.active else None,
                    peak_n=self._peak if self.active else 0.,
                    duration_s=until-self._start if self.active else 0.)

    def _lost(self, reason, seq):
        # Указываем только уже измеренную длительность. Отпускание не наблюдалось.
        event = self._event("lost", seq, self._time)
        self._clear()
        self._reason = reason
        return dict(event, reason=reason)

    def read(self, body, seq, seconds, force_n):
        """Одно событие start, end, lost либо None. После lost нужен новый поток."""
        if self.reason is not None:
            return None
        if body is not self._body:
            return self._lost("body_changed", None)
        if isinstance(seq, bool) or not isinstance(seq, Integral) or seq < 0:
            return self._lost("invalid_sequence", None)
        seq = int(seq)
        if self._seq is not None and seq != self._seq + 1:
            return self._lost("sequence_gap" if seq > self._seq else "sequence_replay", seq)
        now = _number(seconds)
        if now is None:
            return self._lost("invalid_time", seq)
        if self._time is not None:
            elapsed = now - self._time
            if elapsed <= 0:
                return self._lost("non_monotonic_time", seq)
            if elapsed > self._gap and not math.isclose(elapsed, self._gap, rel_tol=1e-12):
                return self._lost("time_gap", seq)
        force = _number(force_n)
        if force is None:
            return self._lost("missing_feedback" if force_n is None else "invalid_force", seq)
        self._seq, self._time = seq, now
        if not self.active:
            if force < self._on:
                self._clear()
            elif self._first is None:
                self._first, self._start, self._peak = seq, now, force
            else:
                self._active = True
                self._peak = max(self._peak, force)
                return self._event("start", seq, now)
            return None
        self._peak = max(self._peak, force)
        if force > self._off:
            self._low = None
        elif self._low is None:
            self._low = now
        else:
            # Длительность считаем до первого снижения, seq — номер подтверждения.
            event = self._event("end", seq, self._low)
            self._clear()
            return event
        return None
