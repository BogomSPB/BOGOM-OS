from pathlib import Path
import tempfile,subprocess,sys,json,sqlite3
app=Path(sys.argv[1])
driver=app/'Contents/Resources/src/BOGOM-CORE/v2/desktop_presence.py'
with tempfile.TemporaryDirectory() as d:
    root=Path(d)
    folder=root/'test.db.intelligence'
    def status():
        data=json.loads((folder/'status.json').read_text())
        assert data['error'] is None,data
        return data
    def open_driver():
        return subprocess.Popen([sys.executable,'-E','-s','-B',driver,'--test-memory',root/'test.db'],
                                 stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
    def ask(i,text=None,revision=0,motor=None):
        width=.18+.024*(i%9)
        screen={'screen_visible':True,'particles':{'count':504,'revision':revision,'box':[.2,.1,.2+width,.55,.3,.2]}}
        query={'sequence':i,'screens':{'1':screen},'motor':motor}
        if text:query.update(turn={'id':i,'text':text},presets={'bird':[[-1,0,0],[0,2,100]]})
        print(json.dumps(query),file=p.stdin,flush=True)
        a=json.loads(p.stdout.readline())
        assert a.get('sequence')==i,a
        return a
    def close():
        p.stdin.close()
        assert p.wait(timeout=5)==0
    p=open_driver()
    for i in range(1,556):ask(i)
    print(ask(556,'Покажи интеллект')['reply']['answer'])
    s=status()['streams']['particles/self']
    assert s['observed']==555 and s['retained']==427,s
    assert all(s['recent'][k][1]==64 for k in ('Pulse','Forge','Cell','Seam'))
    ask(556)
    close()
    p=open_driver()
    print(ask(1,'Покажи опыт')['reply']['answer'])
    assert status()['streams']['particles/self']['restored']==555
    a=ask(2,'Стань птицей')
    m=a['scene']['motor']
    assert m
    packet=dict(session=m['session'],cloud=m['cloud'],rows=[[.02,0,.01,.01,0]]*2,frames=20,error=.002)
    for i in range(3,25):ask(i,revision=1,motor=packet)
    print(ask(25,'Покажи прогноз',1,packet)['reply']['answer'])
    assert len(status()['streams'])==2
    assert all(v['observed']==22 for v in status()['streams'].values())
    ask(26,'Останови обучение',1)
    for i in range(27,30):ask(i,revision=1,motor=packet)
    close()
    p=open_driver()
    ask(1);ask(2)
    assert status()['state']=='disabled'
    ask(3,'Включи обучение')
    ask(4);ask(5,'Сохрани опыт')
    assert status()['streams']['particles/self']['observed']==557,status()
    close()
    print('PASS 3 launches, rollover, body switch, pause, motor, save, restore')
