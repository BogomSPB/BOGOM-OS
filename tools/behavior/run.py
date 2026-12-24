# SPDX-License-Identifier: AGPL-3.0-only
"""Запуск CORE и штатного виртуального мотора на тестовых телах в отдельном каталоге."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT/'BOGOM-APP/presence-macos'
MOTION = ROOT/'BOGOM-MOTION'
sys.path[:0] = [str(APP), str(MOTION), str(ROOT/'BOGOM-CONNECTORS')]
import geometry
sys.path.insert(0,str(Path(__file__).resolve().parent))
import pilot
import virtual_room
from desktop_motor import DesktopMotor


def core():
    same = virtual_room.demo(['right','left','right'])
    changed = virtual_room.demo()
    assert same['stop'] == 'completed' and len(same['turns']) == 3
    assert same['turns'][:2] == changed['turns'] and changed['remaining'] == ['right']
    assert changed['stop'] == 'body_changed' and len(changed['turns']) == 2
    assert all(t['accepted'] and t['result']=='confirmed' for t in same['turns'])
    states = json.loads(subprocess.check_output(
        [sys.executable,'-B',ROOT/'BOGOM-CORE/v2/body_adapt_demo.py']))
    camera = []
    for key in ('avatar_verified','new_vacuum','return_before_read','return_after_read'):
        state = states[key]
        assert state['scope']=='synthetic_local_only' and not state['real_vision_verified']
        cup = next(m for m in state['memory'] if m['source_body']=='avatar')
        camera.append(dict(body=state['body'],session=state['session'],
                           bound=state['fixture_camera_bound'],verified=state['fixture_frame_verified'],
                           order=state['learned_frame_order'],sameWorld=cup['same_world'],
                           remembered=cup['value']=='on the virtual desk'))
    assert [r['verified'] for r in camera] == [True,False,False,True]
    assert [r['sameWorld'] for r in camera] == [True,False,True,True]
    assert all(r['remembered'] for r in camera)
    events = pilot.run()
    replies = [e['reply'] for e in events]
    assert replies[1]['adapter_origin'] == 'learned' and replies[1]['frame_verified']
    assert replies[5]['body'] == 'vacuum-new' and replies[6]['status'] == 'denied'
    assert replies[7]['last_seen'] == 'virtual desk' and not replies[7]['frame_verified']
    assert replies[8]['adapter_origin'] == 'revalidated' and replies[8]['frame_verified']
    return dict(control=same, switch=changed, camera=camera, events=events)


def measure(exe, path, mode, controller, cloud, previous=None, restore=False):
    with subprocess.Popen([exe,path,mode],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True) as proc:
        joints = json.loads(proc.stdout.readline())
        controller.attach(cloud,mode,joints)
        assert controller.body and controller.enabled and not controller.store.error
        initial = controller.frames
        if previous:
            before = json.dumps(controller.plan())
            controller.read(previous)
            assert before == json.dumps(controller.plan()) and controller.frames == initial

        def trial(offset,record=False):
            req = dict(plan=controller.plan(),offset=offset,record=record)
            print(json.dumps(req),file=proc.stdin,flush=True)
            result = json.loads(proc.stdout.readline())
            assert result['frames']==120 and result['session']==controller.session
            assert result['adjusted'] > 0 and result['measured'] > 0
            return result

        # Проверочная траектория отделена от обучения. Её пакеты не передаются в read.
        first = trial(600,True)
        if restore:
            proc.stdin.close()
            assert initial == 480
            return first
        assert initial == 0
        plans = [controller.plan()['model'][:]]
        errors = [first['error']]
        for step in range(4):
            packet = trial(120*step)
            controller.read(packet)
            assert controller.frames==120*(step+1)
            final = trial(600,step==3)
            plans.append(controller.plan()['model'][:])
            errors.append(final['error'])
        controller.flush()
        assert controller.saved == 480 and errors[-1] < errors[0]
        proc.stdin.close()
        samples = []
        for (target,cold),(again,trained) in zip(first['samples'], final['samples']):
            assert target == again
            samples.append([target,cold,trained])
        assert len(samples)==41
        return dict(plans=plans,roles=[j[1] for j in joints],parents=[j[0] for j in joints], errors=errors,
                    frames=controller.frames, samples=samples), packet, final


def run():
    report = core()
    with tempfile.TemporaryDirectory() as work:
        tmp = Path(work)
        exe = tmp/'motor'
        subprocess.run(['swiftc','-O',APP/'Motion.swift',APP/'Skeleton.swift',
                        MOTION/'VirtualMotor.swift',Path(__file__).with_name('main.swift'),'-o',exe],check=True)
        db = tmp/'motor.sqlite'
        motor = DesktopMotor(db)
        previous = None
        for cloud,(body,mode) in enumerate([(geometry.bird,'flight'),(geometry.wolf,'walk')],1):
            body()
            path = tmp/body.__name__
            geometry.save(path)
            trace,previous,final = measure(exe,path,mode,motor,cloud,previous)
            report[body.__name__] = trace
            if cloud==1:
                bird_result = final
        motor.store.db.close()
        fresh = DesktopMotor(db)
        restored = measure(exe,tmp/'bird','flight',fresh,3,previous,restore=True)
        assert restored['error']==bird_result['error'] and restored['samples']==bird_result['samples']
        report['returnBird'] = dict(frames=fresh.frames,error=restored['error'],matching=True)
        assert fresh.model == [list(pair) for pair in report['bird']['plans'][-1]]
        fresh.store.db.close()
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--export',type=Path)
    parser.add_argument('--verify',action='store_true')
    parser.add_argument('--core-only',action='store_true')
    args = parser.parse_args()
    if not __debug__:
        raise SystemExit('Run without -O')
    result = core() if args.core_only else run()
    if args.verify:
        from math import isclose
        published = json.loads((ROOT/'docs/assets/behavior.json').read_text())
        for field in ('control','switch','events','camera'):
            assert result[field] == published[field], field
        if not args.core_only:
            for name in ('bird','wolf'):
                actual, expected = result[name], published[name]
                assert actual['parents'] == expected['parents'] and actual['roles'] == expected['roles']
                assert actual['frames'] == expected['frames']
                for x,y in zip(actual['errors'],expected['errors'],strict=True):
                    assert isclose(x,y,rel_tol=.01,abs_tol=1e-7), (name,x,y)
            assert result['returnBird']['matching'] and published['returnBird']['matching']
    if args.export:
        args.export.write_text(json.dumps(result,separators=(',',':'),allow_nan=False)+'\n')
    print('Turns',len(result['control']['turns']),len(result['switch']['turns']),result['switch']['stop'])
    print('Camera', [s['verified'] for s in result['camera']])
    if not args.core_only:
        for name in ('bird','wolf'):
            print(name, result[name]['errors'])
        print('Restored',result['returnBird'])
