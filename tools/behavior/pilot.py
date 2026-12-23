# SPDX-License-Identifier: AGPL-3.0-only
"""Доступ к локальному процессу CORE только через его тестовые команды."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'BOGOM-CONNECTORS'))
from virtual_room import SERVICE, request

STEPS = ('avatar','frame','remember','turn right','turn left','new','turn right','avatar','frame')
COMMANDS = (*dict.fromkeys(STEPS),'status','old')


def run(interactive=False):
    events = []
    with tempfile.TemporaryDirectory() as work:
        cmd = [sys.executable,'-B',SERVICE,'--state-dir',work,'--body-fixture-pilot']
        with subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,bufsize=0) as proc:
            try:
                if interactive:
                    print(' / '.join(COMMANDS),'/ quit')
                for step in (sys.stdin if interactive else STEPS):
                    step = step.strip()
                    if step == 'quit':
                        break
                    if step not in COMMANDS:
                        print(' / '.join(COMMANDS),'/ quit')
                        continue
                    command = 'pilot '+step
                    reply = request(proc,command.encode())
                    if interactive:
                        print(json.dumps(reply),flush=True)
                    else:
                        events.append(dict(command=command,reply=reply))
            finally:
                proc.stdin.close()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    raise
            if proc.returncode:
                raise RuntimeError('CORE terminated unexpectedly')
    return events


if __name__ == '__main__':
    run(interactive=True)
