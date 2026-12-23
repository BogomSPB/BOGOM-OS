"""Видимые силуэты двух учебных игровых форм. Один RGB-кадр без истории и имён."""
import random


# Изначальные рисунки виртуальных фигур. Символ # обозначает закрашенную клетку.
_FORMS = {
    "avatar": (
        "...###...", "..#####..", "..#####..", "..#####..", "...###...",
        "....#....", ".#######.", "#########", "##.###.##", "##.###.##",
        "##.###.##", "...###...", "..##.##..", "..##.##..", ".###.###.",
    ),
    "robot": (
        "....#....", ".#######.", ".#######.", ".#######.", ".#######.",
        "...###...", "#########", "#########", "##.###.##", "##.###.##",
        "...###...", ".#######.", "..##.##..", "..##.##..", ".###.###.",
    ),
}
_PALETTE = {"blue": (45, 98, 197), "orange": (227, 117, 36),
            "green": (36, 159, 93), "purple": (145, 71, 193)}
_COLORS = {"blue": "синий", "orange": "оранжевый", "green": "зелёный",
           "purple": "фиолетовый", "unknown": None}
_NAMES = {"avatar": "аватара", "robot": "робота"}
_W, _H = 9, 15


def _pixel(rgb):
    return (type(rgb) in (tuple, list) and len(rgb) == 3
            and all(type(v) is int and 0 <= v <= 255 for v in rgb))


def _dimensions(w, h):
    if type(w) is not int or type(h) is not int or not (1 <= w <= 512 and 1 <= h <= 512):
        raise ValueError("Нужен небольшой прямоугольный кадр")


def _difference(a, b):
    return max(abs(a[0]-b[0]), abs(a[1]-b[1]), abs(a[2]-b[2]))


def _background(frame):
    # Цвет фона оцениваем по краям кадра. Большая часть краёв должна быть свободна.
    border = list(frame[0]) + list(frame[-1])
    for row in frame[1:-1]:
        border.extend((row[0], row[-1]))
    middle = tuple(sorted(c)[len(border)//2] for c in zip(*border))
    if min(middle) >= 205 and sum(_difference(p, middle) <= 8 for p in border) >= .65*len(border):
        return middle
    return None


def _regions(points):
    # Смежность определяется без оглядки на цвет. Разноцветное пятно при
    # пересечении двух фигур не делим на вымышленные целые части.
    while points:
        todo = [points.pop()]
        region = []
        while todo:
            x, y = todo.pop()
            region.append((x, y))
            for neighbor in ((x+1, y), (x, y+1), (x-1, y), (x, y-1)):
                if neighbor in points:
                    points.remove(neighbor)
                    todo.append(neighbor)
        yield region


def _shape(region, x0, y0, width, height):
    scale = width // _W
    if not scale or width != _W*scale or height != _H*scale:
        return None
    # При точном совпадении разрешена каждая закрашенная точка и нет пропусков.
    for form, pattern in _FORMS.items():
        area = sum(row.count("#") for row in pattern) * scale**2
        if len(region) == area and all(
                pattern[(y-y0)//scale][(x-x0)//scale] == "#" for x, y in region):
            return form
    return None


def _tone(frame, region):
    colors = [frame[y][x] for x, y in region]
    center = tuple(sorted(channel)[len(colors)//2] for channel in zip(*colors))
    if any(_difference(pixel, center) > 12 for pixel in colors):
        return "unknown"
    nearby = [name for name, rgb in _PALETTE.items() if _difference(center, rgb) <= 40]
    return nearby[0] if len(nearby) == 1 else "unknown"


def detect(frame):
    """Только полностью видимые известные формы. Правая и нижняя границы исключены."""
    if (type(frame) not in (tuple, list) or not frame or type(frame[0]) not in (list, tuple)):
        raise ValueError("Нужны строки пикселей RGB")
    width, height = len(frame[0]), len(frame)
    _dimensions(width, height)
    if any(type(row) not in (tuple, list) or len(row) != width or not all(map(_pixel, row))
           for row in frame):
        raise ValueError("Нужны строки одинаковой ширины с целыми значениями RGB от 0 до 255")
    background = _background(frame)
    if background is None:
        return []
    visible = {(x, y) for y, row in enumerate(frame) for x, p in enumerate(row)
               if _difference(p, background) > 40}
    result = []
    for region in _regions(visible):
        if len(region) < _H:
            continue
        xs, ys = zip(*region)
        x0, y0, x1, y1 = min(xs), min(ys), max(xs)+1, max(ys)+1
        form = _shape(region, x0, y0, x1-x0, y1-y0)
        if form is not None:
            result.append(dict(bbox=(x0, y0, x1, y1),
                               appearance=dict(color=_tone(frame, region), form=form,
                                               height_px=y1-y0, width_px=x1-x0)))
    return sorted(result, key=lambda row: row["bbox"])


def describe(appearance):
    """Размер указан в пикселях данного кадра. Физический рост неизвестен."""
    form = _NAMES[appearance["form"]]
    color = _COLORS[appearance["color"]]
    w, h = appearance["width_px"], appearance["height_px"]
    _dimensions(w, h)
    description = f"Виден {color} силуэт {form}." if color else f"Виден силуэт {form}. Цвет не определён."
    return f"{description} Размер в пикселях — {w} на {h}."


def render(actors, *, width=96, height=64, background=(245, 245, 245), occluder=None):
    """Учебная сцена из кортежей (левый край, верх, форма, цвет, целый масштаб)."""
    _dimensions(width, height)
    if not _pixel(background):
        raise ValueError("Нужен цвет фона в RGB")
    frame = [[tuple(background)]*width for _ in range(height)]
    for x0, y0, form, color, scale in actors:
        if (type(x0) is not int or type(y0) is not int or form not in _FORMS
                or type(scale) is not int or not 1 <= scale <= 3):
            raise ValueError("Нужны целые координаты, известная форма и масштаб от 1 до 3")
        rgb = _PALETTE.get(color) if type(color) is str else color
        if not _pixel(rgb):
            raise ValueError("Неизвестный цвет фигуры")
        rgb = tuple(rgb)
        for y in range(max(y0, 0), min(height, y0+_H*scale)):
            row = _FORMS[form][(y-y0)//scale]
            for x in range(max(0, x0), min(width, x0+_W*scale)):
                if row[(x-x0)//scale] == "#":
                    frame[y][x] = rgb
    if occluder is not None:
        x0, y0, x1, y1 = occluder
        if not (0 <= x0 < x1 <= width and 0 <= y0 < y1 <= height):
            raise ValueError("Укажите видимый прямоугольник заграждения")
        for y in range(y0, y1):
            frame[y][x0:x1] = [(100, 100, 100)]*(x1-x0)
    return frame


def scenes(seed=0, *, same_color=False, form="avatar"):
    """Кадры пары, перестановки, перекрытия, частичного закрытия и пустого фона."""
    rng = random.Random(seed)
    scale = rng.randint(1, 3)
    left = rng.randint(3, 10)
    right = 96-_W*scale-rng.randint(3, 10)
    y = rng.randint(3, 61-_H*scale)
    a, b = rng.sample(list(_PALETTE), 2)
    if same_color:
        b = a

    def actor(x, color):
        return x, y, form, color, scale

    original = [actor(left, a), actor(right, b)]
    return dict(before=render(original), swapped=render([actor(left, b), actor(right, a)]),
                overlap=render([actor(left, a), actor(left+4*scale, b)]),
                hidden=render(original, occluder=(left, y+5*scale, left+_W*scale, y+9*scale)),
                clear=render([]))
