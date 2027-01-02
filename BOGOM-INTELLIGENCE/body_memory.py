# SPDX-License-Identifier: AGPL-3.0-only
"""История модели тела. Прошлая формула допускается только к повторному испытанию."""
from contextlib import closing
from pathlib import Path
from hashlib import sha256
import json
import sqlite3

from body_discovery import Bench,Probe,Feedback,LEGACY,SCHEMA,investigate
from experiment_memory import encode


def replay_body(record,history,reference=None):
    if (type(record) is not dict or record.get('schema') not in (LEGACY,SCHEMA)
            or type(record.get('law')) is not dict or
            not 1<=len(record['log'])<=240 or len(encode(record))>300000):
        raise ValueError('bad body episode')
    spec=Bench(**record['bench'])
    rows=iter(record['log'])
    def read(q):
        row=next(rows,None)
        if not row:
            raise ValueError('truncated body episode')
        return Feedback(Probe(**row['probe']),**row['reading'])
    fresh=investigate(spec,read,history,reference,schema=record['schema'],
                      target_level=record['law'].get('target_level'))
    if encode(fresh)!=encode(record):
        raise ValueError('body replay mismatch')
    return fresh


def remember(previous,result):
    law=result['law']
    prior=law['prior']
    if law['status']=='refuted':
        if law.get('exam_status')=='validated':
            # Местное опровержение не уничтожает прошлую гипотезу.
            # Следующий опыт заново проверит её на своей накладке.
            return previous
        return [r for r in previous if r['session']!=prior]
    if law['status']!='validated':
        return previous
    latest=dict(session=result['bench']['session'],terms=law['terms'])
    return [latest]+[r for r in previous if r['terms']!=latest['terms']][:3]


def reference_of(episode):
    if episode and episode['weight']['links']:
        return dict(session=episode['bench']['session'],**episode['weight']['links'])
    return None


class BodyJournal:
    def __init__(self,folder):
        folder=Path(folder)
        self.path=folder/'body-v1.sqlite3'
        if folder.is_symlink() or self.path.is_symlink():
            raise ValueError('unsafe body journal')
        folder.mkdir(parents=True,mode=0o700,exist_ok=True)
        self.path.touch(mode=0o600,exist_ok=True)
        with closing(self.connect()) as db:
            db.executescript('''CREATE TABLE IF NOT EXISTS episodes(
                id INTEGER PRIMARY KEY, scope TEXT NOT NULL, session TEXT UNIQUE NOT NULL,
                record TEXT NOT NULL, checksum TEXT NOT NULL);
                CREATE INDEX IF NOT EXISTS body_scope ON episodes(scope,id);''')

    def connect(self):
        return sqlite3.connect(self.path,timeout=.5)

    def history(self,db,scope):
        prior=[]
        latest=None
        last_id=0
        for index,session,payload,checksum in db.execute(
                'SELECT id,session,record,checksum FROM episodes WHERE scope=? ORDER BY id',(scope,)):
            if sha256(payload.encode()).hexdigest()!=checksum:
                raise ValueError("damaged body record")
            latest=replay_body(json.loads(payload),prior,reference_of(latest))
            bench=Bench(**latest['bench'])
            if bench.session!=session or encode(bench.scope())!=scope:
                raise ValueError('wrong body journal')
            prior=remember(prior,latest)
            last_id=index
        return last_id,prior,latest

    def latest(self):
        with closing(self.connect()) as db:
            db.execute('BEGIN')
            row=db.execute('SELECT scope FROM episodes ORDER BY id DESC LIMIT 1').fetchone()
            return self.history(db,row[0])[2] if row else None

    def study(self,bench,sensor,*,target_level=None):
        if type(bench) is not Bench:
            raise ValueError('invalid body')
        scope=encode(bench.scope())
        with closing(self.connect()) as db:
            last_id,prior,previous=self.history(db,scope)
        reference=reference_of(previous)
        report=investigate(bench,sensor,prior,reference,target_level=target_level)
        checked=replay_body(report,prior,reference)
        with closing(self.connect()) as db,db:
            db.execute('BEGIN IMMEDIATE')
            if db.execute('SELECT coalesce(max(id),0) FROM episodes WHERE scope=?',(scope,)).fetchone()[0]!=last_id:
                raise ValueError('body changed concurrently')
            payload=encode(checked)
            db.execute('INSERT INTO episodes(scope,session,record,checksum) VALUES(?,?,?,?)',
                       (scope,bench.session,payload,sha256(payload.encode()).hexdigest()))
        return checked
