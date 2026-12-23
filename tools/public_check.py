"""Проверка состава открытого дерева и ZIP. Не заменяет ручную проверку."""
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import zipfile

root = Path(__file__).resolve().parents[1]
modules = set(json.loads((root / 'versions.json').read_text())['modules'])
blocked = re.compile(r'(?i)(^|/)(\.env(?:\..*)?|private|secrets?|research|local_state|runtime_state|credentials|\.ssh|\.git|__pycache__)(/|$)|\.(pem|key|sqlite3?|db|log|p12|pfx|pyc)$')
patterns = [rb'/(?:Users|home)/[^/\s]+/', rb'[A-Z]:\\Users\\', rb'-----BEGIN [A-Z ]*PRIVATE KEY-----',
            rb'gh[pousr]_[A-Za-z0-9]{36,}', rb'github_pat_[A-Za-z0-9_]{40,}',rb'AKIA[A-Z0-9]{16}']
allowed = modules | {'tests','tools','docs','.github','.gitignore','LICENSE','versions.json',
                     'README.md','README.en.md','README.ru.md','CORE.md','CORE.ru.md','CONTRIBUTING.md',
                     'CHANGELOG.md','SECURITY.md','ROADMAP.md','CODE_OF_CONDUCT.md'}


def check(files):
    seen = set()
    for name, read in files:
        p = PurePosixPath(name)
        if not p.parts or p.parts[0] not in allowed or '..' in p.parts or '\\' in name or blocked.search(name) or name in seen:
            raise SystemExit('Unexpected path in public tree')
        seen.add(name)
        data = read()
        if any(re.search(pattern, data) for pattern in patterns):
            raise SystemExit('Review sensitive content in '+name)
    if not modules <= {n.split('/')[0] for n in seen} or not {'README.md','versions.json','LICENSE','tools/check.py'} <= seen:
        raise SystemExit('Incomplete source package')
    print('Public inventory OK',len(seen))


if len(sys.argv)>1:
    with zipfile.ZipFile(sys.argv[1]) as z:
        def entries():
            for i in z.infolist():
                if not i.filename.startswith('BOGOM-OS/') or (i.external_attr >> 16) & 0o170000 == 0o120000:
                    raise SystemExit('Invalid archive entry')
                if not i.is_dir():
                    yield i.filename[9:], lambda: z.read(i)
        check(entries())
else:
    def tracked():
        for name in subprocess.check_output(['git','ls-files','-z'],cwd=root).decode().split('\0'):
            if name:
                path=root/name
                if path.is_symlink() or not path.resolve().is_relative_to(root):
                    raise SystemExit('Unexpected link')
                yield name, path.read_bytes
    check(tracked())
