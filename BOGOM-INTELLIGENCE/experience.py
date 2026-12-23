# SPDX-License-Identifier: AGPL-3.0-only
"""Резервная копия личного опыта перед заменой приложения."""
from contextlib import closing
from pathlib import Path
import hashlib
import json
import os
import sqlite3
import tempfile
import time

# Путь к существующим базам фиксирован независимо от номера новой сборки.
FILES=("intelligence/experience-v1.sqlite3","motion/own-v1.sqlite3","motion/experience.sqlite3")

def snapshot(desktop,backups):
    desktop,backups=Path(desktop),Path(backups)
    backups.mkdir(mode=0o700,parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=backups) as tmp:
        stage=Path(tmp)/"data"
        stage.mkdir(mode=0o700)
        hashes={}
        for rel in FILES:
            source=desktop/rel
            if source.is_symlink():raise ValueError("Недопустимая ссылка на опыт")
            if not source.exists():continue
            dest=stage/rel
            dest.parent.mkdir(mode=0o700,exist_ok=True)
            dest.touch(mode=0o600,exist_ok=False)
            with closing(sqlite3.connect(source.resolve().as_uri()+"?mode=ro",uri=True)) as src, closing(sqlite3.connect(dest)) as db:
                src.backup(db)
                if db.execute("PRAGMA integrity_check").fetchall()!=[("ok",)]:
                    raise ValueError("Повреждена база опыта")
            hashes[rel]=hashlib.sha256(dest.read_bytes()).hexdigest()
        if not hashes:return None
        (stage/"manifest.json").write_text(json.dumps(dict(schema=1,files=hashes),sort_keys=True))
        target=backups/str(time.time_ns())
        os.rename(stage,target)
        return target

if __name__=="__main__":
    root=Path.home()/"Library/Application Support/BOGOM"
    print(snapshot(root/"CORE-v2/desktop",root/"Experience-backups"))
