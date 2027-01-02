# SPDX-License-Identifier: AGPL-3.0-only
"""Выбор целых групп фактов до вопроса с учётом их фактического размера в байтах."""
from itertools import combinations
from hashlib import sha256
import json
import zlib

from semantic_memory import encode

VERSION = 'case/1'
FIELDS = ('object','cause','step','plan','trace','evidence')
DEFAULT = 1024
MAX_BYTES = 65536
MAX_TEXT = 1048576


def limit(value):
    if type(value) is not int or not 0<=value<=MAX_BYTES:
        raise ValueError('invalid case capacity')
    return value


def seal(stamp,payload):
    # Контроль случайной порчи и связи с записями профиля, без аутентификации.
    return sha256(stamp.encode()+payload).digest()


def store(token,stamp,values):
    raw = encode([VERSION,token,values]).encode()
    if len(raw)>MAX_TEXT:
        return b''
    payload = zlib.compress(raw)
    return seal(stamp,payload)+payload


def pack(token,stamp,data,capacity):
    """Перебор до 32 наборов. Частичных полей и записей без предмета нет."""
    limit(capacity)
    if not capacity:
        return b''
    full = store(token,stamp,data)
    if full and len(full)<=capacity:
        return full
    # Для уточнения выбора полезны совместимые версии, при обрыве важнее граница
    # чтения. У каждого вопроса есть обязательная привязка. План и след нужны вместе.
    priority = {'reassess':'evidence','find_path':'plan'}.get(data['step']['next'],'trace')
    best,packet = (),b''
    for n in range(5):
        for chosen in combinations(FIELDS[1:],n):
            if 'trace' in chosen and 'plan' not in chosen:
                continue
            if 'evidence' in chosen and not data['evidence']:
                continue
            subset = {k:data[k] for k in ('object',)+chosen}
            block = store(token,stamp,subset)
            if not block or len(block)>capacity:
                continue
            score = ('step' in chosen,'cause' in chosen,priority in chosen,
                     len(chosen),'plan' in chosen,-len(block))
            if score>best:
                best,packet = score,block
    return packet


def unpack(token,stamp,packet):
    if type(packet) is not bytes or not 32<len(packet)<=MAX_BYTES:
        return {}
    if seal(stamp,packet[32:])!=packet[:32]:
        return {}
    try:
        reader = zlib.decompressobj()
        raw = reader.decompress(packet[32:],MAX_TEXT+1)
        if not reader.eof or reader.unused_data or len(raw)>MAX_TEXT:
            return {}
        version,case,kept = json.loads(raw.decode())
        if (version!=VERSION or case!=token or type(kept) is not dict
                or 'object' not in kept or any(k not in FIELDS for k in kept)):
            return {}
    except (zlib.error,ValueError,TypeError,RecursionError):
        return {}
    return kept
