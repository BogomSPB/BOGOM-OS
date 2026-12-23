'use strict';
(()=>{
let record, step=0, subject='bird', joint=13;
const messages=[
  ['Attach avatar','Подключить аватара','A new session starts with no verified camera frame.','Начинается новая сессия. Подтверждённого кадра ещё нет.'],
  ['Learn the pixel order','Определить порядок каналов','A calibration frame reveals BGR. This is a simulated camera.','На калибровочном кадре ядро определило порядок BGR. Камера виртуальная.'],
  ['Write to memory','Записать в память','The pilot stores a test fact about a cup. It does not recognize objects in an image.','Стенд записал тестовый факт о чашке на виртуальном столе. Распознавание объектов здесь не используется.'],
  ['Turn right','Повернуть направо','The scene marker changes from red to blue. CORE confirms the turn.','Метка сцены меняется с красной на синюю. CORE подтверждает поворот.'],
  ['Turn left','Повернуть налево','The scene marker returns to red. Both turns were confirmed.','Метка снова красная. Оба поворота подтверждены.'],
  ['Switch to vacuum','Перейти к пылесосу','The session changes. The cup location is still linked to the avatar’s world.','Сессия сменилась. Запись о чашке остаётся в памяти мира аватара.'],
  ['Turn refused','Поворот отклонён','We sent the same turn again. This body has no avatar room, so CORE denies the request.','Повторяем команду. У этого тела нет доступа к комнате аватара, поэтому CORE отклоняет поворот.'],
  ['Return to avatar','Вернуться к аватару','CORE recalls the cup location. The returning avatar starts a fresh session without a verified frame.','Ядро помнит, где была чашка. Аватар начинает новую сессию без подтверждённого кадра.'],
  ['Verify a fresh frame','Проверить новый кадр','The stored BGR rule passes a new check. The old frame was never carried over.','Сохранённое правило BGR прошло повторную проверку на новом кадре. Старый кадр не переносился.']
];
function row(el,label,value) {
  const box=document.createElement('div'),em=document.createElement('em');
  em.textContent=value;box.append(label,em);el.append(box);
}
function command(){
  const item=record.events[step], msg=messages[step];
  const state=record.events.slice(0,step+1).reverse().find(e=>e.reply.body).reply;
  $('#commands').replaceChildren();
  record.events.forEach((e,i)=>{
    const b=document.createElement('button');
    b.textContent=(i+1)+' · '+e.command.slice(6);
    b.setAttribute('aria-pressed',String(i===step));
    b.onclick=()=>{step=i;command();$('#commands').children[i].focus({preventScroll:true})};
    $('#commands').append(b);
  });
  $('#phase').textContent=tr('STEP ','ШАГ ')+(step+1)+' / '+record.events.length;
  $('#reason').textContent=tr(msg[0],msg[1]);
  $('#explain').textContent=tr(msg[2],msg[3]);
  $('#wire').textContent='> '+item.command+'\n'+JSON.stringify(item.reply,null,2);
  $('#memory').replaceChildren();
  row($('#memory'),tr('Body · session','Тело · сессия'),state.body+' / '+state.session);
  row($('#memory'),tr('Stored fact','Память'),state.last_seen||'—');
  row($('#memory'),tr('Frame verified','Кадр проверен'),state.frame_verified?tr('yes','да'):tr('no','нет'));
  $('#back').disabled=step===0;
  $('#forth').textContent=step===8?tr('Replay ↻','К началу ↻'):tr('Next step →','Следующий шаг →');
  $('#compare').replaceChildren();
  for(const key of ['control','switch']){
    const run=record[key];
    row($('#compare'),key==='control'?tr('Same body','Одно тело'):tr('Handoff','Смена тела'),
        run.turns.length+'/3 · '+run.stop+(run.remaining.length?' · '+tr('pending ','в очереди ')+run.remaining.join(' '):''));
  }
}
function draw(){
  if(!record)return;
  const canvas=$('#curve'),ctx=canvas.getContext('2d');
  const w=canvas.width=Math.round(canvas.clientWidth*2),h=canvas.height=Math.round(canvas.clientHeight*2);
  if(!w||!h)return;
  const series=record[subject==='wolf'?'wolf':'bird'].samples;
  const lines=[1,2].map(k=>series.map(sample=>Math.hypot(...sample[k][joint].map((x,i)=>x-sample[0][joint][i]))/10000));
  const high=Math.max(.0001,...lines.flat()), index=Number($('#scrub').value);
  const x=i=>100+(w-122)*i/40, y=v=>h-54-(h-90)*v/high;
  ctx.font='20px monospace';ctx.lineWidth=2;
  for(let i=0;i<=4;i++){
    const v=i*high/4;
    ctx.fillStyle='#b7bfba';ctx.fillText(v.toFixed(4),4,y(v)+6);
    ctx.fillText((i/2).toFixed(1),x(i*10)-18,h-15);
    ctx.fillStyle='#343b39';ctx.fillRect(100,y(v),w-122,2);
  }
  ctx.fillStyle='#a9b0aa';ctx.fillRect(x(index),20,2,h-66);
  lines.forEach((points,k)=>{
    ctx.strokeStyle=k?'#ceff49':'#ffb48e';ctx.lineWidth=3;ctx.beginPath();
    points.forEach((v,i)=>ctx.lineTo(x(i),y(v)));ctx.stroke();
    ctx.fillStyle=ctx.strokeStyle;ctx.beginPath();ctx.arc(x(index),y(points[index]),7,0,Math.PI*2);ctx.fill();
  });
  const read=(index/20).toFixed(2)+tr(' s · error ',' с · ошибка ')+lines.map(a=>a[index].toFixed(5)).join(' → ');
  $('#reading').textContent=read;
  canvas.setAttribute('aria-label',read);
}
function motor(){
  const wolf=subject==='wolf',restored=subject==='returnBird',body=wolf?record.wolf:record.bird;
  document.querySelectorAll('[data-body]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.body===subject)));
  const errors=body.errors.slice();
  if(restored)errors[errors.length-1]=record.returnBird.error;
  $('#ratio').textContent=(errors[0]/errors.at(-1)).toFixed(1)+'×';
  $('#stages').replaceChildren();
  errors.forEach((e,i)=>row($('#stages'),(i*120)+tr(' training frames',' кадров обучения'),e.toFixed(7)));
  $('#restore').textContent=restored?
    tr('After training the wolf, we reopened the database. All bird coefficients, sampled poses and the final error matched.','После обучения волка заново открыли базу. У птицы совпали все коэффициенты, записанные позы и итоговая ошибка.') :
    tr('The first block gives the biggest change. Later blocks can increase or decrease error.','Самое заметное изменение даёт первый блок. Дальше ошибка может как уменьшаться, так и расти.');
  $('#joint').replaceChildren();
  body.roles.forEach((role,i)=>{
    if(i===0)return;
    const name=({7:tr('Wing','Крыло'),8:tr('Wing tip','Край крыла'),4:tr('Leg','Лапа'),5:tr('Shin','Голень'),6:tr('Foot','Стопа'),9:tr('Tail','Хвост')})[role]||tr('Segment','Звено');
    $('#joint').add(new Option(i+' · '+name,i,false,i===joint));
  });
  $('#weights').replaceChildren();
  for(const i of [0,1])row($('#weights'),i?tr('Inertia','Инерция'):tr('Response','Отклик'),
      [body.plans[0],body.plans.at(-1)].map(p=>p[joint][i].toFixed(4)).join(' → '));
  if(restored)row($('#weights'),tr('Reloaded frames','Возвращено кадров'),record.returnBird.frames);
  draw();
}
$('#back').onclick=()=>{step=Math.max(0,step-1);command()};
$('#forth').onclick=()=>{step=(step+1)%record.events.length;command()};
$('#joint').onchange=e=>{joint=Number(e.target.value);motor()};
$('#scrub').oninput=draw;
for(const b of document.querySelectorAll('[data-body]'))b.onclick=()=>{subject=b.dataset.body;joint=13;motor()};
document.addEventListener('languagechange',()=>{if(record){command();motor()}});
new ResizeObserver(draw).observe($('#curve'));
fetch('assets/behavior.json').then(r=>r.json()).then(data=>{
  record=data;$('#probe').hidden=false;command();motor();$('#labstatus').textContent='';
  if(location.hash==='#motion')$('#motion').scrollIntoView();
}).catch(()=>{$('#probe').hidden=true;$('#labstatus').textContent=tr('Replay unavailable. Download the trace below.','Запись недоступна. Ниже можно скачать измерения.')});
})();
