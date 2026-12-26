# SPDX-License-Identifier: AGPL-3.0-only
"""Язык событий виртуального тела. Проверка прогноза строго до обновления."""
import json
import math
from itertools import product

import prior

SCHEMA = "bogom.body-language/1"
SIGNS = "-0+"
EVENTS = tuple(a + b for a, b in product(SIGNS, repeat=2))
KEYS = set(EVENTS) | {a + "/" + b for a, b in product(EVENTS, repeat=2)}
WINDOW = 16


def sign(change):
    return SIGNS[1 + (change > 0) - (change < 0)]


def winner(counts):
    return counts.index(max(counts))


class Patterns:
    """Первый знак — размер облака, второй — агрегат движения."""

    def __init__(self, db, body):
        self.body = body
        self.reset()
        self.rules = {}
        self.base = [0] * len(EVENTS)
        row = db.execute("SELECT payload FROM body_language_v1 WHERE body=?", (body,)).fetchone()
        if row:
            data = json.loads(row[0])
            if (data.pop("checksum") != prior.digest(data) or data["schema"] != SCHEMA
                    or data["body"] != body):
                raise ValueError("Повреждена память понятий")
            self.base, self.rules = data["base"], data["rules"]
            if not self.rules.keys() <= KEYS:
                raise ValueError("Неизвестное событие")
            for counts in [self.base] + [rule["counts"] for rule in self.rules.values()]:
                if len(counts) != 9 or any(type(n) is not int or n < 0 for n in counts):
                    raise ValueError("Ошибка частот")
            for rule in self.rules.values():
                if len(rule["tests"]) > WINDOW or any(type(x) is not int or x not in range(4)
                                                       for x in rule["tests"]):
                    raise ValueError("Ошибка оценок")

    def reset(self):
        self.last = None
        self.history = []
        self.pending = {}

    def save(self, db):
        data = dict(schema=SCHEMA, body=self.body, base=self.base, rules=self.rules)
        data["checksum"] = prior.digest(data)
        db.execute("INSERT OR REPLACE INTO body_language_v1 VALUES (?,?)",
                   (self.body, json.dumps(data, separators=(",", ":"))))

    @staticmethod
    def accepted(tests):
        # Старший бит — точность понятия, младший — точность простого прогноза.
        hits = sum(t >> 1 for t in tests)
        return (len(tests) == WINDOW and hits >= 12
                and hits - sum(t & 1 for t in tests) >= 3)

    def observe(self, seq, now, extent, load):
        # Пропуск кадра разрывает цепочку прогнозов. NaN иначе даёт ложный нулевой сдвиг.
        if type(seq) is not int or not all(
            type(x) is int or (type(x) is float and math.isfinite(x))
            for x in (now, extent, load)
        ):
            self.reset()
            return
        prev = self.last
        if prev is None or seq != prev[0] + 1 or not 0 < now - prev[1] <= 3:
            self.reset()
            self.last = seq, now, extent, load
            return
        self.last = seq, now, extent, load
        event = sign(extent - prev[2]) + sign(load - prev[3])
        actual = EVENTS.index(event)
        for key, (guess, baseline) in self.pending.items():
            rule = self.rules[key]
            if guess is not None:
                rule["tests"].append(2 * (guess == actual) + (baseline == actual))
                del rule["tests"][:-WINDOW]
            rule["counts"][actual] += 1
        self.base[actual] += 1
        self.history = (self.history + [event])[-2:]
        self.pending = {}
        baseline = winner(self.base)
        for length in range(1, len(self.history) + 1):
            key = "/".join(self.history[-length:])
            counts = self.rules.setdefault(key, dict(counts=[0] * 9, tests=[]))["counts"]
            # Для пары сравнение с прогнозом по последнему событию.
            guess = winner(counts) if sum(counts) >= 4 else None
            self.pending[key] = guess, baseline
            if guess is not None:
                baseline = guess

    def summary(self):
        concepts = []
        for key, rule in sorted(self.rules.items()):
            tests = rule["tests"]
            if self.accepted(tests):
                concepts.append(dict(pattern=key, follows=EVENTS[winner(rule["counts"])],
                                     hits=sum(t >> 1 for t in tests),
                                     baseline=sum(t & 1 for t in tests), checked=len(tests)))
        return dict(schema=SCHEMA, events=sum(self.base), patterns=len(self.rules),
                    concepts=concepts, active=[c["pattern"] for c in concepts
                                               if c["pattern"] in self.pending])
