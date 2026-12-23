# SPDX-License-Identifier: AGPL-3.0-only
"""Переносится только таблица чисел. Исполняемый код сервера не загружается."""
import hashlib
import json
from pathlib import Path

FORMAT="bogom.extent.transition/1"
def digest(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()

def validate(doc):
    if not isinstance(doc,dict) or set(doc)!={"schema","steps","episodes","counts","checksum"}:
        raise ValueError("Неверные поля таблицы")
    if doc["schema"]!=FORMAT or doc["steps"]!=128 or type(doc["episodes"]) is not int or not 1<=doc["episodes"]<=2**31:
        raise ValueError("Несовместимый формат")
    counts=doc["counts"]
    if not isinstance(counts,list) or len(counts)!=32768 or any(type(v) is not int or not 0<=v<=2**40 for v in counts):
        raise ValueError("Неверные частоты")
    if sum(counts)!=doc["steps"]*doc["episodes"] or doc["checksum"]!=digest({k:v for k,v in doc.items() if k!="checksum"}):
        raise ValueError("Нарушена целостность таблицы")
    return doc

def read(path):
    with Path(path).open("rb") as f:
        data=f.read(600001)
    if len(data)>600000:raise ValueError("Файл слишком большой")
    return validate(json.loads(data))

def prediction(counts,features):
    a,b,c,d=features[:4]
    i=(((a*8+b)*8+c)*8+d)*8
    block=counts[i:i+8]
    if sum(block)<8:return -1
    return block.index(max(block))
