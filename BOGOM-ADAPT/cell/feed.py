# SPDX-License-Identifier: AGPL-3.0-only
"""Месячный ряд NOAA GML. Доступ в интернет нужен только при вызове fetch()."""

from __future__ import annotations

import calendar
import http.client
import re
import ssl
import time

_HOST = "gml.noaa.gov"
_PATH = "/webdata/ccgg/trends/co2/co2_mm_mlo.csv"
SOURCE = "https://" + _HOST + _PATH
TASK = "noaa-mlo-seasonal-delta-v1"
_MAX_BYTES = 128 * 1024
_HEADER = "year,month,decimal date,average,deseasonalized,ndays,sdev,unc"
_NUMBER = re.compile(r"-?[0-9]{1,4}(?:\.[0-9]{1,6})?")


def fetch() -> bytes:
    """Прямой HTTPS GET к NOAA без перенаправлений, прокси и тела запроса."""
    deadline = time.monotonic() + 15
    conn = http.client.HTTPSConnection(_HOST, timeout=6, context=ssl.create_default_context())
    try:
        conn.request("GET", _PATH)
        with conn.getresponse() as response:
            if response.status != 200:
                raise OSError(f"NOAA вернула HTTP {response.status}")
            if response.headers.get_content_type() != "text/csv":
                raise ValueError("Ожидался файл CSV от NOAA")
            if response.getheader("Content-Encoding", "identity").lower() != "identity":
                raise ValueError("Сжатый ответ NOAA не поддерживается")
            size = response.getheader("Content-Length")
            if size is not None and (
                not re.fullmatch(r"[0-9]{1,6}", size) or not 0 < int(size) <= _MAX_BYTES
            ):
                raise ValueError("Недопустимый размер ответа NOAA")
            data = bytearray()
            while True:
                if time.monotonic() >= deadline:
                    raise TimeoutError("Истекло время чтения данных NOAA")
                chunk = response.read1(min(16384, _MAX_BYTES + 1 - len(data)))
                if not chunk:
                    break
                data.extend(chunk)
                if len(data) > _MAX_BYTES:
                    raise ValueError("Файл NOAA превышает допустимый размер")
            if size is not None and len(data) != int(size):
                raise ValueError("Ответ NOAA получен не полностью")
    except http.client.HTTPException as exc:
        raise OSError("Ошибка протокола HTTP при обращении к NOAA") from exc
    finally:
        conn.close()
    raw = bytes(data)
    parse(raw)  # Не возвращаем непроверенные байты для записи в кэш.
    return raw


def parse(raw: bytes) -> list[tuple[float, float]]:
    """Из месяца года предсказываем изменение средней концентрации CO₂ в ppm."""
    if not isinstance(raw, bytes) or not 0 < len(raw) <= _MAX_BYTES:
        raise ValueError("Некорректный размер или тип файла NOAA")
    lines = (s for s in raw.decode("utf-8").splitlines() if s and not s.startswith("#"))
    if next(lines, None) != _HEADER:
        raise ValueError("Неизвестный формат таблицы NOAA")

    pairs = []
    last_month = 0
    prev_ppm = None
    for line in lines:
        cells = line.split(",")
        if len(cells) != 8 or not all(_NUMBER.fullmatch(c) for c in cells):
            raise ValueError("Ожидалось восемь числовых полей NOAA")
        year, month, days = int(cells[0]), int(cells[1]), int(cells[5])
        date, ppm, adjusted = map(float, cells[2:5])
        sigma, uncertainty = map(float, cells[6:])
        current = year * 12 + month
        if not (1958 <= year <= 2100 and 1 <= month <= 12 and current > last_month
                and abs(date - year - (month - 0.5) / 12) <= 0.01):
            raise ValueError("Некорректная дата или нарушен порядок месяцев NOAA")
        if not (-1 <= days <= calendar.monthrange(year, month)[1]
                and 200 <= ppm <= 800 and 200 <= adjusted <= 800
                and (sigma >= 0 or sigma == -9.99)
                and (uncertainty >= 0 or uncertainty == -0.99)):
            raise ValueError("Некорректные значения измерений NOAA")

        adjacent = current == last_month + 1
        last_month = current
        # До 1975 года берём только метаданные для проверки структуры.
        # Во время перерыва на Мауна-Лоа NOAA использовала другую станцию.
        if (year < 1975 or days <= 0 or sigma < 0 or uncertainty < 0
                or 202212 <= year * 100 + month <= 202307):
            prev_ppm = None
            continue
        if adjacent and prev_ppm is not None:
            delta = ppm - prev_ppm
            if abs(delta) > 4:
                raise ValueError("Изменение CO₂ вышло за шкалу задачи v1")
            pairs.append(((month - 1) / 11, 0.5 + delta / 8))
        prev_ppm = ppm
    if len(pairs) < 100:
        raise ValueError("Недостаточно пригодных месячных пар NOAA")
    return pairs
