# SPDX-License-Identifier: AGPL-3.0-only
"""Одна локальная ячейка на задачу. Интернет поставляет только числовые наблюдения."""
from __future__ import annotations

import csv
import hashlib
import json
import math
import os
from pathlib import Path
import random
import statistics
import subprocess
import tempfile

import feed

HERE = Path(__file__).resolve().parent
WING = "wing-local-v1"
LOCAL = "observations-local-v1"
VERSION = 1
LIMIT = 32768


def build() -> Path:
    """Сборка по исходникам, вне каталогов данных и релизных комплектов."""
    code = (HERE / "cell.hpp").read_bytes() + (HERE / "worker.cpp").read_bytes() + (HERE / "frame.hpp").read_bytes()
    import sys
    if str(HERE.parent) not in sys.path:
        sys.path.insert(0, str(HERE.parent))
    from bogom_platform import profile
    process = profile()
    code += process["cache_key"].encode() + os.fsencode(os.environ.get("CXX", "c++"))
    target = HERE / "build" / ("worker-" + hashlib.sha256(code).hexdigest()[:20])
    if not target.is_file():
        target.parent.mkdir(exist_ok=True, mode=0o700)
        with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
            binary = Path(tmp) / "worker"
            flags = ["-arch", process["machine"]] if process["system"] == "Darwin" else []
            subprocess.run([os.environ.get("CXX", "c++"), *flags, "-std=c++17", "-O3",
                            str(HERE / "worker.cpp"), "-o", str(binary)], check=True)
            os.replace(binary, target)
    return target


def wing():
    """Воспроизводимый локальный опыт виртуального крыла, без датчиков Mac."""
    rng = random.Random(1729)
    rows = []
    for _ in range(600):
        x, p = rng.random(), rng.uniform(-0.2, 0.2)
        rows.append((x, p, p + 0.08 + 0.8*x*x))
    return rows


def numbers(row):
    if (len(row) != 3 or any(type(v) not in (float, int) or
            not math.isfinite(v) or abs(v) > 2 for v in row) or not 0 <= row[0] <= 1):
        raise ValueError("Ожидались x от 0 до 1, parent и y от −2 до 2")
    return tuple(map(float, row))


def read_local(path: Path):
    if path.stat().st_size > 4_000_000 or not path.is_file():
        raise ValueError("Нужен обычный CSV не более 4 МБ")
    with path.open(encoding="utf-8", newline="") as src:
        reader = csv.reader(src, strict=True)
        if next(reader, None) != ["x","parent","y"]:
            raise ValueError("Первая строка должна быть x,parent,y")
        rows = []
        for row in reader:
            if len(rows) >= LIMIT:
                raise ValueError("Слишком много строк")
            rows.append(numbers(tuple(map(float, row))))
    return rows


def worker(binary, commands):
    result = subprocess.run([str(binary)], input="\n".join(commands)+"\n",
                            capture_output=True, text=True, timeout=30, check=True)
    return [list(map(float, line.split())) for line in result.stdout.splitlines()]


def check_model(weights):
    if not isinstance(weights, list) or len(weights) != 24 or any(
        type(v) not in (int,float) or not math.isfinite(v) or
        not (-32 <= v <= 32 if i < 12 else 0 <= v <= 1e8)
        for i,v in enumerate(weights)):
        raise ValueError("Повреждено состояние ячейки")
    return weights


def load_command(weights):
    return "load " + " ".join(map(str, check_model(weights)))


def digest(obj):
    blob = json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(blob.encode()).hexdigest()


def read_state(path, task):
    if not path.exists():
        return None
    if path.stat().st_size > 32768:
        raise ValueError("Слишком большой файл состояния")
    state = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(state,dict) or state.pop("checksum", None) != digest(state):
        raise ValueError("Нарушена целостность состояния")
    if state.get("task") != task or state.get("schema") != VERSION:
        raise ValueError("Несовместимая версия состояния")
    if state.get("frame") not in (0,1):
        raise ValueError("Повреждена система отсчёта")
    check_model(state["weights"])
    return state


def write_state(path, state):
    path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as file:
            json.dump(dict(state,checksum=digest(state)),file,allow_nan=False,sort_keys=True)
            file.flush()
            os.fsync(file.fileno())
        os.replace(tmp,path)
    finally:
        Path(tmp).unlink(missing_ok=True)


def validation(binary, task, rows, previous):
    if not 100 <= len(rows) <= LIMIT:
        raise ValueError("Необходимо от 100 до 32768 измерений")
    rows = [numbers(r) for r in rows]
    if previous and len(rows) < previous["rows"]:
        raise ValueError("Получен укороченный ряд")
    fingerprint = digest(rows)
    if previous and previous["data_id"] == fingerprint:
        return previous, "unchanged"
    # Последнее окно не обучает модель. При поступлении новых наблюдений
    # старейшие строки окна можно перенести в учебную часть.
    train, check = rows[:-60], rows[-60:]
    frame = 1
    if task == LOCAL:
        first = train[:128]
        frame = int(worker(binary, [f"frame {len(first)}"] +
                          [f"{x} {p} {y}" for x,p,y in first])[0][0])
        if frame == -1 and any(p != 0 for x,p,y in train):
            raise ValueError("Недостаточно движения корпуса для определения системы отсчёта")
        frame = int(frame == 1)
    raw_check = check
    if not frame:
        train = [(x,0.0,y) for x,p,y in train]
        check = [(x,0.0,y) for x,p,y in check]
    commands, start = [], 0
    if previous and digest(train[:previous["trained"]]) == previous["train_id"]:
        start = previous["trained"]
        commands.append(load_command(previous["weights"]))
    commands.extend(f"train {x} {p} {y}" for x,p,y in train[start:])
    commands.append("save")
    queries = [f"predict {x} {p}" for x,p,y in check]
    commands.extend(queries)
    if previous:
        old_queries = [f"predict {x} {p*previous['frame']}" for x,p,y in raw_check]
        commands.extend([load_command(previous["weights"]), *old_queries])
    params,*scores = worker(binary,commands)
    check_model(params)
    def mae(pred):
        if len(pred)!=len(check):
            raise ValueError("Неполный ответ вычислителя")
        return statistics.fmean(abs(a-y) for a,(_,_,y) in zip(pred,check))
    error = mae([s[0] for s in scores[:len(check)]])
    base = mae([p+0.5 for x,p,y in check])
    if not math.isfinite(error) or error >= base:
        raise ValueError("Кандидат не обошёл постоянный прогноз")
    if previous:
        prior = mae([s[0] for s in scores[len(check):]])
        if error > prior + 1e-7:
            raise ValueError("Кандидат уступил сохранённой ячейке на том же окне")
    metrics = {"mae":error, "baseline_mae":base}
    if task == feed.TASK:
        groups = [[y for x,p,y in train if round(x*11)==i] for i in range(12)]
        if any(len(g)<2 for g in groups):
            raise ValueError("Недостаточно наблюдений одного из месяцев")
        monthly = [statistics.fmean(g) for g in groups]
        metrics.update(mae_ppm=8*error, baseline_ppm=8*base,
                       monthly_ppm=8*mae([monthly[round(x*11)] for x,p,y in check]))
    state = dict(schema=VERSION,task=task,frame=frame,weights=params,metrics=metrics,rows=len(rows),
                 trained=len(train),held_out=len(check),data_id=fingerprint,train_id=digest(train))
    return state, "incremental" if start else "trained"


def cycle(binary, directory, task, online=False, observations=None, snapshot=None):
    if task not in (WING,LOCAL,feed.TASK) or online and task != feed.TASK:
        raise ValueError("Несовместимые режимы обучения")
    if snapshot is not None and (online or task != feed.TASK):
        raise ValueError("Импорт снимка допускается только локально для NOAA")
    path = directory / (task + ".json")
    try:
        previous = read_state(path,task)
    except (OSError,ValueError,TypeError,KeyError,OverflowError) as exc:
        if task != feed.TASK:
            raise
        if not online and snapshot is None:
            return None,"unavailable",str(exc)
        previous = None
    if not online and snapshot is None and observations is None and previous:
        return previous, "offline", None
    try:
        if task == feed.TASK:
            if snapshot is not None:
                if not snapshot.is_file():
                    raise ValueError("Нужен файл измерений NOAA")
                with snapshot.open("rb") as src:
                    raw = src.read(128*1024+1)
            elif online:
                raw = feed.fetch()
            else:
                return None,"unavailable","Нет локального снимка NOAA"
            rows = [(x,0.0,y) for x,y in feed.parse(raw)]
        elif task == WING:
            rows = wing()
        elif observations is not None:
            rows = read_local(observations)
        else:
            raise ValueError("Нет местных наблюдений")
        state,status = validation(binary,task,rows,previous)
        if status != "unchanged":
            if task == feed.TASK:
                state["source"] = feed.SOURCE if online else "local-noaa-csv"
                state["raw_sha256"] = hashlib.sha256(raw).hexdigest()
            write_state(path,state)
        return state,status,None
    except (OSError,ValueError) as exc:
        if task != feed.TASK or snapshot is not None:
            raise
        return previous,"fallback" if previous else "unavailable",str(exc)


def inspect(binary,state,x,p,target,tolerance):
    if not all(math.isfinite(v) for v in (x,p,target,tolerance)) or not (
            0<=x<=1 and abs(p)<=2 and abs(target)<=2 and 0<=tolerance<=2):
        raise ValueError("Некорректный диапазон запроса")
    if state["task"] == feed.TASK and (p != 0 or abs(x*11-round(x*11))>1.e-6):
        raise ValueError("Для NOAA допустимы только 12 месяцев и нулевой parent")
    p *= state["frame"]
    prediction,inv=worker(binary,[load_command(state["weights"]),
                             f"predict {x} {p}", f"inverse {target} {tolerance} {p}"])
    result = {"x":x,"parent":p,"prediction":prediction[0]}
    if state["task"] == feed.TASK:
        result.update(month=1+round(x*11),delta_ppm=8*(prediction[0]-0.5))
    else:
        result.update(target=target,tolerance=tolerance,
                      intervals=[inv[i:i+2] for i in range(1,len(inv),2)])
    return result
