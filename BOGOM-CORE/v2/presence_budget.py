"""Выбор допустимой детализации образа по свежим измерениям местного тела."""
from dataclasses import dataclass
import json
import math
import sys
import time
from appearance import REST


@dataclass(frozen=True)
class RenderCost:
    # Минимальный запас для ядра и графики в МиБ, число ядер и процент простоя.
    memory: int
    graphics: int
    cores: int
    idle: int


# Пороги местного модуля частиц. У символьного или векторного выхода будут свои.
METAL_COSTS = (RenderCost(256, 48, 1, 8), RenderCost(768, 160, 2, 20),
               RenderCost(1536, 384, 4, 35))
UPGRADE_SECONDS = 6
RETRY_SECONDS = 25
MAX_SAMPLE_GAP = 4
# Частота, длинная сторона кадра и допустимая плотность точек на пиксель вывода.
_DISPLAY = ((0, 0, 0), (12, 720, .035), (24, 1280, .12), (30, 2048, .32))
# Для каждой точки Metal хранит пять заготовок формы по 32 байта.
_CLOUD_STRIDE = 5 * 32


def _integer(value, high):
    return type(value) is int and 0 <= value <= high


def _fraction(value):
    return type(value) in (float, int) and 0 <= value <= 100 and math.isfinite(value)


class PresenceBudget:
    """Решение касается только вывода. Оно не меняет облик, память или состояние SOUL."""

    def __init__(self, costs=METAL_COSTS, *, batch=False):
        self.costs = costs
        self.batch = batch
        self.level = 0
        self._last = None
        self._up_since = None
        self._retry_after = 0

    def _limit(self, sample):
        if not isinstance(sample, dict) or sample.get("output") is not True:
            return 0
        memory, graphics = sample.get("ram_mib"), sample.get("graphics_mib")
        cores, idle = sample.get("cores"), sample.get("idle_pct")
        pressure, heat = sample.get("pressure"), sample.get("heat")
        cap, economy = sample.get("cap"), sample.get("economy")
        if not (_integer(memory, 2**40) and _integer(graphics, 2**40) and _integer(cores, 65535)
                and _fraction(idle) and _integer(pressure, 2) and _integer(heat, 3)
                and _integer(cap, len(self.costs)) and type(economy) is bool):
            return 0
        if pressure == 2 or heat == 3:
            return 0
        if pressure == 1 or heat == 2 or economy:
            cap = min(cap, 1)
        elif heat == 1:
            cap = min(cap, 2)
        for index in range(cap, 0, -1):
            cost = self.costs[index - 1]
            if memory >= cost.memory and graphics >= cost.graphics and cores >= cost.cores and idle >= cost.idle:
                return index
        return 0

    def choose(self, sample, *, now=None):
        now = time.monotonic() if now is None else now
        if self._last is not None and not 0 <= now - self._last <= MAX_SAMPLE_GAP:
            self.level = 0
            self._up_since = None
        self._last = now
        limit = self._limit(sample)
        if not limit or self.level > limit:
            self.level, self._up_since = limit, None
            return self.level
        if not self.level:
            if now >= self._retry_after:
                self.level = limit if self.batch else 1
            return self.level

        # Нагрузка кадра — доля отпущенного ему времени, измеренная текущим адаптером.
        load = sample.get("frame_load")
        active = sample.get("active")
        measured = _integer(active, len(self.costs)) and active == self.level and _fraction(load)
        if measured and load >= 0.90:
            self.level -= 1
            self._up_since = None
            self._retry_after = now + RETRY_SECONDS
        elif limit > self.level and measured and load <= 0.55 and now >= self._retry_after:
            if self._up_since is None:
                self._up_since = now
            elif now - self._up_since >= UPGRADE_SECONDS:
                self.level += 1
                self._up_since = None
        else:
            self._up_since = None
        return self.level

    def particles(self, sample, scene, *, now=None):
        """Сначала определить потребность сцены, затем уложить её в возможности выхода."""
        sample = sample if isinstance(sample, dict) else {}
        width, height = sample.get("width_px"), sample.get("height_px")
        buffer_bytes = sample.get("max_buffer_bytes")
        has_target = (_integer(width, 2**24) and width > 0 and _integer(height, 2**24) and height > 0
                      and _integer(buffer_bytes, 2**60) and buffer_bytes >= _CLOUD_STRIDE)
        level = self.choose(sample if isinstance(scene, dict) and scene and has_target else None, now=now)
        slots = 0
        if level:
            # На облако выделяем до 1/32 свободной памяти. Буферы растут ступенями,
            # чтобы небольшая смена формы не требовала новой подготовки на GPU.
            memory_bytes = min(sample["ram_mib"], sample["graphics_mib"]) * 1048576 // 32
            slots = min(buffer_bytes, memory_bytes) // _CLOUD_STRIDE
        if not slots:
            if level:
                self.choose(None, now=now)
            return {"level": 0, "capacity": 0, "count": 0, "size_min": 0.0, "size_max": 0.0,
                    "fps": 0, "edge": 0, "halo": False}

        geometry = scene.get("geometry")
        geometry = geometry if isinstance(geometry, dict) else {}
        def feature(name):
            value = geometry.get(name)
            return value if _fraction(value) and value <= 1 else getattr(REST, name)

        detail = 0.65 * feature("filament") + 0.35 * feature("folds")
        area = width * height
        density = (.003 + .20 * detail**2) * (1.25 if scene.get("intent") == "show" else 1)
        wanted = max(1, round(area * density))
        fps, edge, point_limit = _DISPLAY[level]
        projection = min(1.0, edge / max(width, height))
        frame_limit = max(1, int(area * projection**2 * point_limit))
        available = 1 << (slots.bit_length() - 1)
        count = min(wanted, frame_limit, available)
        capacity = 1 << (count - 1).bit_length()
        # При нехватке точек слегка увеличиваем зерно в фактической проекции.
        thinning = max(1.0, wanted * projection**2 / count)
        scale = min(5.5, max(.35, 600 / (height * projection) * thinning**.25))
        small = round((0.82 - 0.32 * detail) * scale, 3)
        large = round((1.95 - 0.55 * detail) * scale, 3)
        return {"level": level, "capacity": capacity, "count": count, "size_min": small, "size_max": large,
                "fps": fps, "edge": edge, "halo": level >= 2}


if __name__ == "__main__" and sys.argv[1:] == ["--batch"]:
    # Экспорт в файл использует тот же выбор без открытия личного сеанса.
    budget = PresenceBudget(batch=True)
    for line in sys.stdin.buffer:
        try:
            request = json.loads(line) if len(line) <= 8192 else None
        except (ValueError, RecursionError):
            request = None
        request = request if isinstance(request, dict) else {}
        print(json.dumps(budget.particles(request.get("resources"), request.get("scene"))), flush=True)
