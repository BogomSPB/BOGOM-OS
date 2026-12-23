# SPDX-License-Identifier: AGPL-3.0-only
from pathlib import Path
import tempfile
import sys
import subprocess
import unittest
from types import SimpleNamespace
import json
import shutil
import sqlite3

SOURCE=Path(__file__).resolve().parents[1]/"BOGOM-INTELLIGENCE"
sys.path.insert(0,str(SOURCE))
import intelligence as bi
import prior

@unittest.skipUnless(shutil.which("c++"),"нужен C++17")
class TestIntelligence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.build=tempfile.TemporaryDirectory()
        cls.library=Path(cls.build.name)/'test.dylib'
        subprocess.run(["bash",SOURCE/"build.sh",cls.library],check=True)
    @classmethod
    def tearDownClass(cls):
        cls.build.cleanup()

    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory=Path(tmp.name)
        self.motor=SimpleNamespace(enabled=True,body=None)
        self.particles=SimpleNamespace(sample=(15,.25,.5,.3,.2))

    def open(self,core=None):
        self.agent=bi.Intelligence(self.directory,self.library,core=core)
        self.assertIsNone(self.agent.error)
        self.addCleanup(self.agent.db.close)

    def send(self,i,form="self",paused=False):
        self.agent.observe(i,float(i),form,self.motor,self.particles,None,paused)
        self.assertIsNone(self.agent.error)

    def test_retention_and_restore(self):
        self.open()
        for i in range(1101):
            self.particles.sample=(4,.25,.3,.13+.01*(i%13),.14)
            self.send(i)
        s=self.agent.current['particles/self']
        self.assertEqual(s.total,1100)
        self.assertLessEqual(len(s.rows),512)
        self.assertEqual(sum(s.counts),1100)
        self.agent.flush()
        self.open()
        self.send(1)
        restored=self.agent.current['particles/self']
        self.assertEqual(s.rows,restored.rows)
        self.assertEqual(s.counts,restored.counts)
        self.assertEqual(s.scores,restored.scores)
        for k in range(8):
            x=[k,3,7-k,0,282]
            self.assertEqual(s.m.step(x),restored.m.step(x))

    def test_pause_morph_and_gap(self):
        self.open()
        for i in (0,1,1,9,10):self.send(i)
        self.assertEqual(self.agent.current["particles/self"].total,2)
        self.send(11,paused=True)
        self.send(12)
        self.send(13,"wolf")
        self.send(14,"wolf")
        self.assertEqual(self.agent.current["particles/wolf"].total,1)
        self.motor.enabled=False
        self.send(15)
        self.assertEqual(self.agent.phase,"disabled")
        self.motor.enabled=True
        self.send(16)
        self.assertEqual(self.agent.current["particles/self"].total,2)
        self.particles.sample=None
        self.send(17)
        self.assertIsNone(self.agent.current["particles/self"].pending)

    def test_core_boundary(self):
        self.open(self.directory)
        self.send(0)
        self.assertEqual(self.agent.phase,"waiting_core")
        self.assertFalse(self.agent.current)
        panel=self.directory/'health/panel-status.json'
        panel.parent.mkdir()
        panel.write_text(json.dumps(dict(schema="bogom.core.panel-status/v1",state="ready",soul=False,
                        observed_at=bi.datetime.now(bi.timezone.utc).isoformat())))
        self.send(1)
        self.assertEqual(self.agent.phase,"learning")
        panel.write_text("{}")
        self.send(2)
        self.assertEqual(self.agent.phase,"waiting_core")

    def test_partial_data_not_allowed(self):
        self.open()
        self.send(1);self.send(2);self.agent.flush()
        stored=self.agent.db.execute("SELECT data FROM experience").fetchone()[0]
        self.assertEqual(set(json.loads(stored)),{"counts","weights","scores","checksum","hits","rows","total"})
        with self.agent.db:self.agent.db.execute("UPDATE experience SET data='{}'")
        self.open()
        self.agent.observe(3,3,"self",self.motor,self.particles,None,False)
        self.assertTrue(self.agent.error)
        self.assertIn("недоступна",self.agent.report())

    def test_prior_is_data_only(self):
        f=self.directory/"prior.json"
        f.write_text("not a model")
        self.open()
        self.assertIsNone(self.agent.gpu)
        model=dict(schema=prior.FORMAT,counts=[1]*32768,episodes=256,steps=128)
        model['checksum']=prior.digest(model)
        f.write_text(json.dumps(model))
        self.open()
        for i in range(41):self.send(i)
        self.assertEqual(self.agent.current["particles/self"].scores[5],[1]*40)
        self.agent.flush()
        history=self.agent.current["particles/self"].scores[6]
        self.assertTrue(history)
        model["counts"][:2]=[0,2]
        model["checksum"]=prior.digest({k:v for k,v in model.items() if k!="checksum"})
        f.write_text(json.dumps(model))
        self.open()
        self.send(1)
        stream=self.agent.current["particles/self"]
        self.assertEqual(stream.scores[5],[])
        self.assertEqual(stream.scores[6],history)
        model['counts'][0]=2
        f.write_text(json.dumps(model))
        with self.assertRaises(ValueError):prior.read(f)

    def test_step_and_forecast_are_consistent(self):
        self.open()
        model=bi.Machine(self.agent.lib)
        for d in (0,1,-1,4,5,16,-16,17,-64,65,-80):
            x=[2,2,2,2,512]
            before=model.step(x)
            self.assertEqual(model.step(x,512+d),before)
        with self.assertRaises(ValueError):model.step([17,0,0,0,100])

    def test_update_keeps_old_forms_and_separates_baseline(self):
        import experience
        desktop=self.directory/'CORE-v2/desktop'
        self.directory=desktop/'intelligence'
        self.open()
        for i in range(70):
            self.send(i*2,str(i))
            self.send(i*2+1,str(i))
        self.agent.flush()
        self.assertEqual(self.agent.db.execute("SELECT COUNT(*) FROM experience").fetchone()[0],70)
        backup=experience.snapshot(desktop,desktop.parents[1]/'Experience-backups')
        self.assertFalse((backup/'intelligence/prior.json').exists())
        self.assertEqual(len(json.loads((backup/'manifest.json').read_text())['files']),1)
        model=dict(schema=prior.FORMAT,counts=[1]*32768,episodes=256,steps=128)
        model['checksum']=prior.digest(model)
        pre=desktop.parents[1]/'Pretraining/extent-v1'
        pre.mkdir(parents=True)
        (pre/'prior.json').write_text(json.dumps(model))
        self.open(desktop.parent)
        self.assertEqual(self.agent.gpu,model)
        self.assertEqual(bi.Stream(self.agent,"particles/0").loaded,1)
        (pre/'prior.json').unlink()
        self.open(desktop.parent)
        self.assertIsNone(self.agent.gpu)
        self.assertEqual(bi.Stream(self.agent,"particles/69").loaded,1)
        db=sqlite3.connect(backup/'intelligence/experience-v1.sqlite3')
        self.addCleanup(db.close)
        self.assertEqual(db.execute("SELECT COUNT(*) FROM experience").fetchone()[0],70)

    def test_joint_language(self):
        self.open()
        packet=dict(frames=1,rows=[[0]],error=0)
        for i in range(100):
            self.particles.sample=(4,.25,.3,.2+.05*(i%2),.14)
            packet["error"]=.001*(i%2)
            self.agent.observe(i,i,"bird",self.motor,self.particles,packet,False)
        self.assertIsNone(self.agent.error)
        data=self.agent.summary()["language"]
        self.assertEqual(data["events"],99)
        self.assertIn("++",[c["pattern"] for c in data["concepts"]])
        self.agent.observe(100,100,"bird",self.motor,self.particles,packet,True)
        self.assertIsNone(self.agent.summary()["language"])
        self.open()
        self.agent.observe(1,1,"bird",self.motor,self.particles,packet,False)
        self.assertEqual(self.agent.summary()["language"]["events"],99)
