"""Демонстрация сохранения опыта на синтетической последовательности."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace

src = Path(__file__).resolve().parents[1] / 'BOGOM-INTELLIGENCE'
sys.path.insert(0,str(src))
from intelligence import Intelligence


def run():
    with tempfile.TemporaryDirectory() as work:
        path = Path(work)
        lib = path/'demo.dylib'
        subprocess.run(['bash', src/'build.sh', lib], check=True)
        motor = SimpleNamespace(enabled=True, body=None)
        samples = []
        agent = Intelligence(path,lib)
        for i in range(1101):
            cloud = SimpleNamespace(sample=(4,.25,.3,.13+.01*(i%13),.14))
            agent.observe(i,float(i),'self',motor,cloud,None,False)
            if i in (50,200,500,1100):
                stream = agent.current['particles/self']
                samples.append([stream.total,stream.hits,len(stream.rows)])
        agent.flush()
        agent.db.close()
        fresh = Intelligence(path,lib)
        fresh.observe(1,1.,'self',motor,cloud,None,False)
        restored = fresh.current['particles/self']
        assert restored.loaded and stream.rows == restored.rows and stream.scores == restored.scores
        assert samples[-1] == [restored.total,restored.hits,len(restored.rows)]
        fresh.db.close()
        return dict(samples=samples, restored=True)


if __name__ == '__main__':
    print(json.dumps(run()))
