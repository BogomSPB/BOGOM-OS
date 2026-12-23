"""Сводка частых показаний одной зоны. Не подтверждает контакт или его отсутствие."""
from dataclasses import dataclass
import math
from numbers import Integral, Real


@dataclass(frozen=True)
class ForceWindow:
    start_ns: int
    end_ns: int
    count: int
    peak_n: float
    mean_n: float
    impulse_n_s: float
    threshold_n: float
    above_count: int

    @property
    def fraction_at_threshold(self):
        return self.above_count / self.count


def _force(value):
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError("invalid_force")
    try:
        value = float(value)
    except OverflowError as exc:
        raise ValueError("invalid_force") from exc
    if not math.isfinite(value) or value < 0:
        raise ValueError("invalid_force")
    return value


def summarize_window(samples, *, start_ns, period_ns, count, threshold_n):
    """Пары (время в наносекундах, ньютоны) на правом конце каждого такта.

    Одна зона одной сессии. Время монотонное. При пропуске, повторе или
    лишнем показании весь интервал недостоверен. Соседние окна не перекрываются.
    """
    for value in (start_ns, period_ns, count):
        if isinstance(value, bool) or not isinstance(value, Integral):
            raise ValueError("invalid_clock")
    start_ns, period_ns, count = map(int, (start_ns, period_ns, count))
    if start_ns < 0 or period_ns <= 0 or count <= 0:
        raise ValueError("invalid_clock")
    threshold = _force(threshold_n)
    if threshold == 0:
        raise ValueError("invalid_threshold")
    try:
        stream = iter(samples)
    except TypeError as exc:
        raise ValueError("missing_sample") from exc
    values = []
    for index, sample in enumerate(stream, 1):
        if index > count:
            raise ValueError("extra_sample")
        try:
            stamp, force = sample
        except (TypeError, ValueError) as exc:
            raise ValueError("invalid_sample") from exc
        if (isinstance(stamp, bool) or not isinstance(stamp, Integral)
                or int(stamp) != start_ns + period_ns * index):
            raise ValueError("sample_time_mismatch")
        values.append(_force(force))
    if len(values) != count:
        raise ValueError("missing_sample")
    duration_ns = count * period_ns
    try:
        mean = math.fsum(v / count for v in values)
        impulse = mean * (duration_ns / 1_000_000_000)
    except OverflowError as exc:
        raise ValueError("window_overflow") from exc
    if not math.isfinite(impulse):
        raise ValueError("window_overflow")
    return ForceWindow(start_ns, start_ns + duration_ns, count, max(values), mean,
                       impulse, threshold, sum(v >= threshold for v in values))
