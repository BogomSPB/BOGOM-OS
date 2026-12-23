"""Экспорт публичных демонстраций для сайта. Используются только тестовые данные."""
import json
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / 'BOGOM-APP/presence-macos'), str(root / 'BOGOM-INTELLIGENCE/gpu/text3d')]
sys.path.insert(0,str(root / "tools"))
from display_bodies import shapes
from learning_demo import run as learn
import geometry
import text3d
import solids


def sample(buf):
    # Равномерная подвыборка из 65 536 точек для мобильного браузера.
    xyz = [struct.unpack_from('<3f', buf, i * 32) for i in range(0, 65536, 8)]
    bounds = [(min(a), max(a)) for a in zip(*xyz)]
    scale = 2000 / max(b-a for a,b in bounds)
    return [[round((x-(a+b)/2)*scale) for x,(a,b) in zip(row,bounds)] for row in xyz]


def demo(script):
    return json.loads(subprocess.check_output([sys.executable,'-B',root / script], cwd=tmp))


with tempfile.TemporaryDirectory() as tmp:
    data = {'learning':learn()}
    for name,parts in shapes():
        data[name] = sample(solids.dust(parts,42))
    for body in (geometry.bird, geometry.wolf):
        body()
        path = Path(tmp)/'shape.rig'
        geometry.save(path)
        data[body.__name__] = sample(path.read_bytes())
    for name,prompt in [('rocket','ракету с четырьмя стабилизаторами'),('castle','замок с тремя башнями')]:
        parts = text3d.assemble(prompt)
        data[name] = sample(solids.dust(parts,0))
        data[name+'Parts'] = len(parts)
    trace = demo('BOGOM-CONNECTORS/virtual_room.py')
    boot = demo('BOGOM-CORE/v2/local_core.py')
    data['turns'] = [t['direction'] for t in trace['turns'] if t['accepted']]
    data['stop'] = trace['stop']
    data['pending'] = trace['remaining']
    data['replayed'] = bool(boot['new_boot'] and boot['durable_receipt']['replayed'])
    assert (data['turns'],data['stop'],data['pending'],data['replayed']) == (['right','left'],'body_changed',['right'],True)
    (root/'docs/assets/forms.json').write_text(json.dumps(data,separators=(',',':'))+'\n')
