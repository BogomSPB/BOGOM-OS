import os,subprocess,tempfile,sys,json
from pathlib import Path
src=Path(sys.argv[1])/'Contents/Resources/src/BOGOM-CORE/v2'
with tempfile.TemporaryDirectory() as tmp:
    def start():
        return subprocess.Popen([sys.executable,'-E','-s','-B',src/'desktop_presence.py','--test-memory',Path(tmp)/'demo.db'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
    def stop():
        p.stdin.close()
        assert p.wait(timeout=5)==0
    p=start()
    i=0
    def ask(s,**data):
        global i
        i+=1
        print(json.dumps(dict(screens={},sequence=i,turn=dict(id=i,text=s,**data))),file=p.stdin,flush=True)
        return json.loads(p.stdout.readline())
    def make(s):
        o=ask(s)
        assert 'program' in o['reply'],o['reply']
        plan=o['reply']['program']
        out=ask(s,ready=i)
        scene=out['scene']
        assert scene['form']=='generated' and scene['cloud']==i-1
        print('OK',s,len(json.loads(plan)['parts']),scene['behavior'])
        return dict(program=plan,scene=scene)
    a=make('Создай робота с двумя крыльями и короной')
    assert 'Запомнил' in ask('Запомни форму как Астра')['reply']['answer']
    assert 'занято' in ask('Запомни форму как Астра')['reply']['answer']
    assert 'Сохранил' in ask('Сохрани модель')['reply']['answer']
    assert len(list(Path(tmp).rglob('*.obj')))==1
    stop()
    p=start()
    assert a['program']==make('Создай Астра')['program']
    extra=make("Добавь две антенны")
    assert len(json.loads(extra["program"])["parts"])>len(json.loads(a["program"])["parts"])
    b=make('Построй замок с тремя башнями и флагом')
    c=make('Превратись в ракету с четырьмя стабилизаторами')
    d=make('Собери куб с кольцом сверху и звездой спереди')
    e=make('Покажи чашку с двумя крыльями')
    f=make('Стань драконом с шестью крыльями')
    g=make('Создай космический корабль с двумя антеннами')
    h=make('Создай три шара вокруг высокой башни')
    assert 'Не знаю' in ask('Создай фываолдж')['reply']['answer']
    assert ask('Вернись')['scene']['form']=='self'
    assert ask('Стань птицей')['scene']['form']=='bird'
    stop()
    Path('scenes.json').write_text(json.dumps([a,b,c,d,e,f,g,h]))
