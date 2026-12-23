# SPDX-License-Identifier: AGPL-3.0-only
import math,array,hashlib
from pathlib import Path
from vocabulary import KEYS,WIDTH,features
K=sum(map(len,KEYS))
def packed(weights):
    # Фиксированный шаг квантования для компактного автономного прогноза.
    return b'BT3D01'+array.array('b',(round(x*31) for x in weights)).tobytes()
def read(data):
    if len(data)!=6+WIDTH*K or data[:6]!=b'BT3D01':raise ValueError('Модель Text3D')
    return memoryview(data)[6:].cast('b')
def infer(table,text):
    scores=[0]*K
    for f in features(text):
        base=f*K
        for j in range(K):scores[j]+=table[base+j]
    off=0
    answers=[]
    for keys in KEYS:
        logits=scores[off:off+len(keys)]
        top=max(logits)
        answers.append((keys[logits.index(top)],1/sum(math.exp((x-top)/31) for x in logits)))
        off+=len(keys)
    return answers
