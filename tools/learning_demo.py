# SPDX-License-Identifier: AGPL-3.0-only
"""Compare a synthetic stream across two independent Python processes."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace

src = Path(__file__).resolve().parents[1] / 'BOGOM-INTELLIGENCE'
sys.path.insert(0, str(src))
from intelligence import Intelligence


def session(path, mode):
    agent = Intelligence(path, path / 'demo.dylib')
    if agent.error:
        raise RuntimeError(agent.error)
    motor = SimpleNamespace(enabled=True, body=None)
    samples = []
    try:
        frames = range(1101) if mode == 'train' else [1]
        for i in frames:
            cloud = SimpleNamespace(sample=(4, .25, .3, .13 + .01 * (i % 13), .14))
            agent.observe(i, float(i), 'self', motor, cloud, None, False)
            if agent.error:
                raise RuntimeError(agent.error)
            stream = agent.current['particles/self']
            if i in (50, 200, 500, 1100):
                samples.append([stream.total, stream.hits, len(stream.rows)])
        if mode == 'train':
            agent.flush()
        state = [stream.total, stream.hits, stream.rows, stream.counts,
                 stream.scores, stream.weights]
        digest = hashlib.sha256(json.dumps(state, sort_keys=True, allow_nan=False).encode())
        probes = [stream.m.step([k, 3, 7-k, 0, 282]) for k in range(8)]
        return dict(samples=samples, loaded=stream.loaded, total=stream.total,
                    state=digest.hexdigest(), predictions=probes)
    finally:
        agent.db.close()


def run():
    with tempfile.TemporaryDirectory() as work:
        subprocess.run(['bash', src / 'build.sh', Path(work) / 'demo.dylib'], check=True)

        def child(mode):
            script = (
                "import json, runpy, sys; from pathlib import Path; "
                "worker = runpy.run_path(sys.argv[1])['session']; "
                "print(json.dumps(worker(Path.cwd(), sys.argv[2])))"
            )
            cmd = [sys.executable, '-I', '-B', '-c', script, Path(__file__).resolve(), mode]
            return json.loads(subprocess.check_output(cmd, cwd=work))

        before = child('train')
        after = child('restore')
        if before['loaded'] or not after['loaded'] or before['total'] != 1100:
            raise RuntimeError('Expected a new stream followed by a restored stream')
        for field in ('total', 'state', 'predictions'):
            if before[field] != after[field]:
                raise RuntimeError(f'Restart mismatch in {field}')
        return dict(samples=before['samples'], restored=True)


if __name__ == '__main__':
    print(json.dumps(dict(run(), processes=2, probes_matched=8)))
