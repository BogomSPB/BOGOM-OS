'use strict';
const $=q=>document.querySelector(q);
const canvas=$('canvas'), ctx=canvas.getContext('2d');
const reduced=matchMedia('(prefers-reduced-motion: reduce)');
let ru=location.search.includes('lang=ru'), paused=reduced.matches;
let data, points=[], start=[], target=[], key='core', t0=0, angle=-.1, tilt=.18, drag, last=0, running=false;
const tr=(a,b)=>ru?b:a;
function mark(){
  const m=document.createElement('canvas'), g=m.getContext('2d');
  m.width=m.height=256;
  g.drawImage($('#wordmark'),0,101,256,54);
  const bytes=g.getImageData(0,0,256,256).data, pool=[];
  for(let i=0;i<65536;i++) if(bytes[4*i+3]>128) pool.push(i);
  if(!pool.length) throw Error('mark');
  return Array.from({length:8192},(_,i)=>{
    const p=pool[i*1999%pool.length];
    return [(p%256-128)*11.5,(128-(p>>8))*11.5,((i*137)%110)-55];
  });
}
const order=['core','dog','arm','robot','avatar','computer'];
const spectrum=['#29ffde','#18cff5','#138ffa','#2159ff','#6960f5','#9d4fff','#e858d1','#ff726a','#ffc352'];
let auto=!paused, nextTime=0, previousYaw=0, currentYaw=0;
function cycleLabel(){
  $('#cycle').setAttribute('aria-pressed',String(auto));
}
function select(k){
  if(!data)return;
  previousYaw=currentYaw;
  key=k;nextTime=performance.now()+4900;cycleLabel();
  start=points.map(p=>p.slice()); target=data[key];t0=performance.now();
  if(!points.length||paused)points=target.map(p=>p.slice());
  angle=0;tilt=key==='mark'?0:.16;
  for(const b of document.querySelectorAll('[data-key]'))b.setAttribute('aria-pressed',String(b.dataset.key===key));
  wake();
}
function frame(now){
  running=false;
  if(!points.length)return;
  const w=canvas.width,h=canvas.height;
  if(auto&&!paused&&!drag&&now>=nextTime)select(order[(order.indexOf(key)+1)%order.length]);
  if(!paused&&!drag)angle=auto ? .24*Math.sin((now-t0)*Math.PI*2/4900) : angle+Math.min(50,now-last)*.00025;
  last=now;
  const home=({core:.14,dog:-.63,arm:-.45,robot:.48,avatar:.35,mark:0})[key]??-.34;
  const f=paused||!start.length?1:Math.min(1,Math.max(0,(now-t0)/820));
  const yaw=currentYaw=previousYaw+(home+angle-previousYaw)*f*f*(3-2*f);
  const c=Math.cos(yaw),s=Math.sin(yaw),u=Math.cos(tilt),v=Math.sin(tilt);
  const q=f*f*(3-2*f);
  ctx.clearRect(0,0,w,h);

  const scale=Math.min(w,h)*.000363;
  ctx.globalCompositeOperation='lighter';
  for(let i=0;i<points.length;i++){
    const p=points[i],a=start[i]||target[i],b=target[i];
    for(let j=0;j<3;j++)p[j]=a[j]+(b[j]-a[j])*q;
    const x=p[0]*c-p[2]*s,z=p[0]*s+p[2]*c;
    const y=p[1]*u-z*v,depth=p[1]*v+z*u;
    const k=scale*3300/(3300-depth),xx=w/2+k*x,yy=h*.51-y*k;
    const r=(.00150+((i*73)%17)*.000086)*w;
    const tone=.42+.31*Math.sin(.00187*y+.0019*x+.00063*depth)+.13*Math.sin(.004*depth-.002*x);
    ctx.fillStyle=spectrum[Math.max(0,Math.min(8,Math.floor(tone*10)))];
    ctx.globalAlpha=Math.max(.15,Math.min(.98,.70+depth*.00058));
    ctx.fillRect(xx,yy,r,r);
    if(i%9===0){ctx.globalAlpha=.068;ctx.fillRect(xx-2*r,yy-2*r,5*r,5*r)}
  }
  ctx.globalAlpha=1;ctx.globalCompositeOperation='source-over';
  if(!paused&&!drag)wake();
}
function wake(){if(!running&&visible){running=true;requestAnimationFrame(frame)}}
let visible=true;
new IntersectionObserver(([entry])=>{visible=entry.isIntersecting;if(visible)wake()}).observe(canvas);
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
function pauseLabel(){$('#pause').textContent=paused?tr('Rotate','Вращать'):tr('Pause','Пауза')}
$('#pause').onclick=()=>{paused=!paused;auto=false;cycleLabel();pauseLabel();wake()};
reduced.onchange=()=>{paused=reduced.matches;auto=false;cycleLabel();pauseLabel();wake()};

function translate(){
  for(const b of document.querySelectorAll('[data-key]'))b.setAttribute('aria-label',tr(b.dataset.name,b.dataset.local));
  document.documentElement.lang=ru?'ru':'en';
  document.title=tr('BOGOM OS — One core. Many bodies.','BOGOM OS — Одно ядро. Разные тела.');
  $('#lang').setAttribute('aria-label',ru?'English':'Русский');
  $('#lang').textContent=ru?'EN':'RU';
  for(const el of document.querySelectorAll('[data-ru]')){
    el.dataset.en??=el.textContent;el.textContent=ru?el.dataset.ru:el.dataset.en;
  }
  canvas.setAttribute('aria-label',tr('3D model. Rotate with arrow keys','3D-модель. Вращение клавишами со стрелками'));
  $('#modules').replaceChildren();
  for(const [en,r,names] of [
    ['Runtime','Запуск','CORE CONNECTORS PACKAGES'],
    ['Experience','Опыт','ADAPT INTELLIGENCE MEMORY'],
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
  pauseLabel();cycleLabel();document.dispatchEvent(new Event('languagechange'));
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
Promise.all([fetch('assets/forms.json').then(r=>r.json()),$('#wordmark').decode(),fetch('assets/bodies.json').then(r=>r.json())]).then(([forms,_,bodies])=>{
  data={...forms,...bodies};data.mark=mark();select('core');translate();
}).catch(()=>{$('#forms').hidden=true;canvas.style.background='center / contain no-repeat url(assets/core.png)'});
