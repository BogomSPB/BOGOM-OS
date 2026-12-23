'use strict';
const $=q=>document.querySelector(q);
const canvas=$('canvas'), ctx=canvas.getContext('2d');
const reduced=matchMedia('(prefers-reduced-motion: reduce)');
let ru=location.search.includes('lang=ru'), paused=reduced.matches;
let data, points=[], start=[], target=[], key='bird', t0=0, angle=-.1, tilt=1.28, drag, last=0, running=false;
const tr=(a,b)=>ru?b:a;
function mark(){
  const m=document.createElement('canvas'), g=m.getContext('2d');
  m.width=m.height=256;
  g.drawImage($('.brand img'),0,0,256,256);
  const bytes=g.getImageData(0,0,256,256).data, pool=[];
  for(let i=0;i<65536;i++) if(bytes[4*i+3]>128) pool.push(i);
  if(!pool.length) throw Error('mark');
  return Array.from({length:8192},(_,i)=>{
    const p=pool[i*1999%pool.length];
    return [(p%256-128)*10,(128-(p>>8))*10,((i*137)%310)-155];
  });
}
const roles={
  computer:['Host discovery · available interfaces','Обнаружение интерфейсов компьютера'],
  dog:['Concept · foot contact and balance','Концепция · опора лап и равновесие'],
  arm:['Concept · joint limits and gripper position','Концепция · пределы суставов и положение захвата'],
  robot:['Concept · coordinate posture, hands and gaze','Концепция · координация позы, рук и взгляда'],
  avatar:['Virtual world · verify the camera again','Виртуальная среда · повторная проверка камеры'],
  bird:['Desktop rig · wings and tail','Скелет оболочки · крылья и хвост'],
  wolf:['Desktop rig · four-legged gait','Скелет оболочки · походка на четырёх лапах'],
  rocket:['Text3D · rocket with four stabilizers','Text3D · ракета с четырьмя стабилизаторами'],
  castle:['Text3D · assembled geometry','Text3D · сборная геометрия'],
  mark:['BOGOM · particle signature','BOGOM · фирменный знак из частиц']
};
const order=['mark','computer','dog','arm','robot','avatar','bird','wolf','rocket','castle'];
let auto=!paused, nextTime=0;
function cycleLabel(){
  $('#cycle').setAttribute('aria-pressed',String(auto));
  $('#task').textContent=tr(...roles[key]);
}
function select(k){
  if(!data)return;
  key=k;nextTime=performance.now()+4900;cycleLabel();
  start=points.map(p=>p.slice()); target=data[key];t0=performance.now();
  if(!points.length||paused)points=target.map(p=>p.slice());
  angle=key==='dog'?-.6:key==='bird'?-.43:-.36;tilt=key==='bird'?1.28:.16;
  for(const b of document.querySelectorAll('[data-key]'))b.setAttribute('aria-pressed',String(b.dataset.key===key));
  $('#meter').textContent='8,192 XYZ  /  '+(data[key+'Parts']?('TEXT3D · '+data[key+'Parts']):key==='mark'?'BOGOM':['wolf','bird'].includes(key)?'RIG':'CONCEPT');
  wake();
}
function frame(now){
  running=false;
  if(!points.length)return;
  const w=canvas.width,h=canvas.height;
  if(auto&&!paused&&!drag&&now>=nextTime)select(order[(order.indexOf(key)+1)%order.length]);
  if(!paused&&!drag)angle+=Math.min(50,now-last)*(auto ? .000138 : .00025);
  last=now;
  const c=Math.cos(angle),s=Math.sin(angle),u=Math.cos(tilt),v=Math.sin(tilt);
  const t=paused?1:Math.min(1,Math.max(0,(now-t0)/820)),q=t*t*(3-2*t);
  ctx.clearRect(0,0,w,h);
  ctx.fillStyle='#455047';
  for(let x=18;x<w;x+=w/20)for(let y=h*.12;y<h*.94;y+=w/20)ctx.fillRect(x,y,1.3,1.3);
  const scale=Math.min(w,h)*.000378;
  ctx.globalCompositeOperation='lighter';
  for(let i=0;i<points.length;i++){
    const p=points[i],a=start[i]||target[i],b=target[i];
    for(let j=0;j<3;j++)p[j]=a[j]+(b[j]-a[j])*q;
    const x=p[0]*c-p[2]*s,z=p[0]*s+p[2]*c;
    const y=p[1]*u-z*v,depth=p[1]*v+z*u;
    const k=scale*3300/(3300-depth),xx=w/2+k*x,yy=h*.51-y*k;
    const r=(.0015+((i*73)%17)*.000085)*w;
    ctx.fillStyle=depth>145?'#e6ffa7':depth<-150?'#8fba3b':'#caff49';
    ctx.globalAlpha=Math.max(.15,Math.min(.94,.52+depth*.00058));
    ctx.fillRect(xx,yy,r,r);
    if(i%9===0){ctx.globalAlpha=.045;ctx.fillRect(xx-2*r,yy-2*r,5*r,5*r)}
  }
  ctx.globalAlpha=1;ctx.globalCompositeOperation='source-over';
  if(!paused&&!drag)wake();
}
function wake(){if(!running){running=true;requestAnimationFrame(frame)}}
new ResizeObserver(()=>{
  canvas.width=Math.round(canvas.clientWidth*Math.min(devicePixelRatio,2));
  canvas.height=Math.round(canvas.clientHeight*Math.min(devicePixelRatio,2));wake();
}).observe(canvas);
canvas.onpointerdown=e=>{auto=false;cycleLabel();drag=[e.clientX,e.clientY];canvas.setPointerCapture(e.pointerId)};
canvas.onpointermove=e=>{if(drag){angle+=(e.clientX-drag[0])*.012;tilt+=(e.clientY-drag[1])*.012;drag=[e.clientX,e.clientY];wake()}};
canvas.onlostpointercapture=()=>{drag=null;wake()};
canvas.onkeydown=e=>{
  if(!['ArrowLeft','ArrowRight','ArrowDown','ArrowUp'].includes(e.key))return;
  e.preventDefault();auto=false;cycleLabel();angle+=(Number(e.key==='ArrowRight')-Number(e.key==='ArrowLeft'))*.2;
  tilt+=(Number(e.key==='ArrowDown')-Number(e.key==='ArrowUp'))*.2;wake();
};
for(const b of document.querySelectorAll('[data-key]'))b.onclick=()=>{auto=false;select(b.dataset.key)};
$('#cycle').onclick=()=>{auto=!auto;if(auto){paused=false;nextTime=0}pauseLabel();cycleLabel();wake()};
let timer;
function replay(animate){
  clearInterval(timer);
  if(!data)return;
  const labels={right:tr('Turn right','Направо'),left:tr('Turn left','Налево'),body_changed:tr('Body changed','Смена тела')};
  const trace=$('#trace');trace.replaceChildren();
  [...data.turns,data.stop,...data.pending].forEach((step,i)=>{
    const li=document.createElement('li'),num=document.createElement('small');
    num.textContent='0'+(i+1)+' / '+(i<2?'OK':i===2?'STOP':'PENDING');
    li.append(num,labels[step]);trace.append(li);
    if(!animate||reduced.matches)li.className='on';
  });
  let i=0;
  if(animate&&!reduced.matches)timer=setInterval(()=>{
    trace.children[i++].className='on';if(i===4)clearInterval(timer);
  },580);
}
function pauseLabel(){$('#pause').textContent=paused?tr('Rotate','Вращать'):tr('Pause','Пауза')}
$('#pause').onclick=()=>{paused=!paused;auto=false;cycleLabel();pauseLabel();wake()};
reduced.onchange=()=>{paused=reduced.matches;auto=false;cycleLabel();pauseLabel();wake()};
$('#replay').onclick=()=>replay(true);
function translate(){
  document.documentElement.lang=ru?'ru':'en';
  $('#lang').textContent=ru?'EN':'RU';
  for(const el of document.querySelectorAll('[data-ru]')){
    el.dataset.en??=el.textContent;el.textContent=ru?el.dataset.ru:el.dataset.en;
  }
  canvas.setAttribute('aria-label',tr('3D model. Rotate with arrow keys','3D-модель. Вращение клавишами со стрелками'));
  $('#modules').replaceChildren();
  for(const [en,r,names] of [
    ['Runtime','Запуск','CORE ADAPT CONNECTORS PACKAGES'],
    ['Experience','Опыт','INTELLIGENCE MEMORY'],
    ['Virtual body','Виртуальное тело','APP MOTION'],
    ['Perception','Восприятие','VISION VOICE TOUCH'],
    ['Actions','Действия','TEXT LOGIC SKILLS']]){
    const row=document.createElement('div'),label=document.createElement('span');
    row.className='row';label.textContent=tr(en,r);row.append(label);
    for(const n of names.split(' ')){
      const a=document.createElement('a');a.textContent=n;
      a.href='https://github.com/BogomSPB/BOGOM-OS/tree/main/BOGOM-'+n;
      row.append(a);
    }
    $('#modules').append(row);
  }
  pauseLabel();cycleLabel();replay(false);
  if(data){
    $('#scores').replaceChildren();
    for(const [n,hits] of data.learning.samples){
      const bar=document.createElement('div');
      bar.style.setProperty('--score',100*hits/n+'%');
      bar.textContent=hits+' / '+n+tr(' correct',' точных прогнозов');
      $('#scores').append(bar);
    }
  }
}
$('#lang').onclick=()=>{ru=!ru;translate();history.replaceState(null,'',location.pathname+(ru?'?lang=ru':'')+location.hash)};
translate();
Promise.all([fetch('assets/forms.json').then(r=>r.json()),$('.brand img').decode()]).then(([forms])=>{
  data=forms;data.mark=mark();select('bird');translate();
}).catch(()=>{$('#meter').textContent=tr('Preview unavailable','Модель недоступна');canvas.style.background='center / contain no-repeat url(assets/cover.png)'});
