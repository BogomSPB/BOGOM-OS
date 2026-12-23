"""Пределы зазора по синхронным измерениям двух перемещений вдоль одной оси.

Расчёт описывает только момент измерения. Не устанавливает факт касания,
подлинность каналов или возможность движения.
"""
from dataclasses import dataclass
from math import isqrt
from typing import Optional


@dataclass(frozen=True)
class GapEstimate:
    relation: str
    lower_um: Optional[int] = None
    upper_um: Optional[int] = None


def estimate_gap(tick, carriage, pad, *, threshold_um, error_um=None, layer_um=None):
    """Сравнить зазор с порогом. Все длины в целых микрометрах.

    carriage и pad — пары (такт, смещение от нуля). Положительное смещение
    каретки увеличивает зазор, выдвижение накладки уменьшает его. error_um
    ограничивает суммарную ошибку разности, включая калибровку и округление.
    layer_um задаёт минимум и максимум изменения толщины за пределами датчика
    относительно нуля. Отсутствие такого изменения нужно указать явно (0, 0).
    """
    if type(threshold_um) is not int or threshold_um < 0:
        raise ValueError("invalid_threshold")
    if error_um is not None and (type(error_um) is not int or error_um < 0):
        raise ValueError("invalid_error_bound")
    if layer_um is not None and (
        type(layer_um) is not tuple or len(layer_um) != 2
        or any(type(v) is not int for v in layer_um) or layer_um[0] > layer_um[1]
    ):
        raise ValueError("invalid_layer_bounds")
    if error_um is None or layer_um is None or type(tick) is not int or tick < 1:
        return GapEstimate("unknown")
    for sample in (carriage, pad):
        if (type(sample) is not tuple or len(sample) != 2
                or type(sample[0]) is not int or sample[0] != tick
                or type(sample[1]) is not int):
            return GapEstimate("unknown")
    measured = carriage[1] - pad[1]
    lower = measured - layer_um[1] - error_um
    upper = measured - layer_um[0] + error_um
    return _compare(lower, upper, threshold_um)


def _compare(lower, upper, threshold_um):
    if lower > threshold_um:
        return GapEstimate("above", lower, upper)
    if upper <= threshold_um:
        return GapEstimate("at_most", lower, upper)
    return GapEstimate("unknown", lower, upper)


def _consistent_inward(axial, inward, offset, drop, radius, error):
    """Может ли каждый наклонный луч закончиться на заявленной плоскости?"""
    # Минимальное расстояние от центра до линии луча должно быть больше
    # максимально возможного радиуса. Касательные измерения не используем.
    if 5 * offset + 12 * drop <= 13 * (radius + error):
        return False
    span = 26 * offset
    for i, length in enumerate(inward):
        near, far = axial[i], axial[i ^ 1]
        # Начало луча над плоскостью, конец между двумя осевыми замерами.
        if near - error <= drop or 12 * (length + error) > span:
            return False
        # На длине d луч опустился на 5d/13 и продвинулся внутрь на 12d/13.
        # Линейная интерполяция глубины между замерами сохраняет ошибку
        # в пределах error. Умножаем разность глубин на 26 * offset.
        slope = 10 * offset + 12 * (near - far)
        if slope <= 24 * error:
            return False
        residual = span * (drop - near) + slope * length
        if abs(residual) > (span + slope) * error:
            return False
    return True


def sphere_plane_gap(tick, axial, side, *, offset_um, reference_um, threshold_um,
                     error_um=None, plane_tick=None, inward=None, drop_um=None):
    """Границы зазора между сферой и общей плоскостью на текущем такте.

    Четыре параллельных луча идут из плоскости центра сферы на расстоянии
    offset_um от него по +X, -X, +Y, -Y. Боковой луч с того же расстояния
    направлен к центру. Каждый канал передаёт две пары (такт, длина) —
    рабочее измерение и измерение своего эталона длиной reference_um.
    error_um ограничивает погрешность КАЖДОЙ уже исправленной длины.
    Все длины в целых мкм. Расположение лучей считается точно известным.

    plane_tick — отдельное подтверждение общей плоской поверхности под
    сферой и всеми лучами. Сами четыре луча не исключают выемку или край.

    inward — четыре дополнительных канала в том же порядке, с эталонами.
    Их начала ниже осевых на drop_um. На 13 единиц длины луч проходит 12
    к оси сферы по горизонтали и 5 вниз. Они могут только отменить оценку.
    """
    for value in (offset_um, reference_um):
        if type(value) is not int or value <= 0:
            raise ValueError("invalid_geometry")
    if type(threshold_um) is not int or threshold_um < 0:
        raise ValueError("invalid_threshold")
    if error_um is not None and (type(error_um) is not int or error_um < 0):
        raise ValueError("invalid_error_bound")
    unknown = GapEstimate("unknown")
    if (type(tick) is not int or tick < 1 or type(plane_tick) is not int
            or plane_tick != tick or error_um is None
            or type(axial) is not tuple or len(axial) != 4):
        return unknown

    if inward is not None or drop_um is not None:
        if (type(inward) is not tuple or len(inward) != 4
                or type(drop_um) is not int or drop_um < 0):
            return unknown
    else:
        inward = ()
    distances = []
    for channel in (*axial, side, *inward):
        if type(channel) is not tuple or len(channel) != 2:
            return unknown
        for sample in channel:
            if (type(sample) is not tuple or len(sample) != 2
                    or type(sample[0]) is not int or sample[0] != tick
                    or type(sample[1]) is not int or sample[1] <= 0):
                return unknown
        reading = channel[0][1] - channel[1][1] + reference_um
        if reading <= error_um:
            return unknown
        distances.append(reading)
    xp, xm, yp, ym, radial = distances[:5]
    radius = offset_um - radial
    if radius <= error_um:
        return unknown
    if inward and not _consistent_inward(distances[:4], distances[5:], offset_um,
                                         drop_um, radius, error_um):
        return unknown

    # Обе пары измеряют удвоенную высоту центра. Интервалы обязаны пересекаться.
    margin = 2 * error_um
    h_min = max(xp + xm, yp + ym) - margin
    h_max = min(xp + xm, yp + ym) + margin
    if h_min > h_max:
        return unknown

    # Высота по нормали равна высоте по оси, делённой на длину
    # вектора (наклон по X, наклон по Y, 1). Округляем только наружу.
    dx, dy = abs(xp - xm), abs(yp - ym)
    base = (2 * offset_um) ** 2
    longest = base + (dx + margin) ** 2 + (dy + margin) ** 2
    shortest = base + max(0, dx - margin) ** 2 + max(0, dy - margin) ** 2
    low = isqrt((h_min * offset_um) ** 2 // longest)
    square = (h_max * offset_um) ** 2
    high = isqrt(square // shortest)
    if high ** 2 * shortest < square:
        high += 1
    return _compare(low - radius - error_um, high - radius + error_um, threshold_um)
