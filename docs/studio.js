'use strict';
const $=q=>document.querySelector(q);
let ru=new URLSearchParams(location.search).get('lang')==='ru';
let data;
const tr=(a,b)=>ru?b:a;
function translate(){
  document.documentElement.lang=ru?'ru':'en';
  const link=document.getElementById('crypto-link');
  if(link)link.href=(location.protocol==='file:'?'crypto/index.html':'crypto/')+(ru?'?lang=ru':'');
  document.title=tr('BOGOM OS · Interactive demos','BOGOM OS · Демонстрации');
  $('#lang').setAttribute('aria-label',ru?'English':'Русский');
  $('#lang').textContent=ru?'EN':'RU';
  for(const el of document.querySelectorAll('[data-ru]')){
    el.dataset.en??=el.textContent;el.textContent=ru?el.dataset.ru:el.dataset.en;
  }
  $('#modules').replaceChildren();
  for(const [en,r,names] of [
    ['Runtime','Среда выполнения','CORE CONNECTORS PACKAGES'],
    ['Learning and memory','Обучение и память','ADAPT INTELLIGENCE MEMORY'],
    ['Virtual body','Виртуальное тело','APP MOTION'],
    ['Perception','Восприятие','VISION VOICE TOUCH'],
    ['Language and actions','Язык и действия','TEXT LOGIC SKILLS']]){
    const row=document.createElement('div'),label=document.createElement('span');
    row.className='row';label.textContent=tr(en,r);row.append(label);
    for(const n of names.split(' ')){
      const a=document.createElement('a');a.textContent=n;
      a.href='https://github.com/BogomSPB/BOGOM-OS/tree/main/BOGOM-'+n;
      row.append(a);
    }
    $('#modules').append(row);
  }
  document.dispatchEvent(new Event('languagechange'));
  if(data){
    $('#scores').replaceChildren();
    for(const [n,hits] of data.learning.samples){
      const bar=document.createElement('div');
      bar.style.setProperty('--score',100*hits/n+'%');
      bar.textContent=hits+' / '+n+tr(' correct predictions',' верных прогнозов');
      $('#scores').append(bar);
    }
  }
}
$('#lang').onclick=()=>{
  ru=!ru;
  translate();
  const url=new URL(location.href);
  if(ru)url.searchParams.set('lang','ru');
  else url.searchParams.delete('lang');
  history.replaceState(null,'',url);
};
translate();

// The replays and local fonts can finish in any order, changing the position
// of deep links. Stop following the destination once a visitor takes control.
const targetId = location.hash.slice(1);
if (['lab','start','experiment','motion','system','collaborate','support'].includes(targetId)) {
  const anchor = document.getElementById(targetId);
  const controller = new AbortController();
  const options = {signal: controller.signal, passive: true};
  const stop = () => controller.abort();
  for (const name of ['keydown','pointerdown','wheel','touchstart','hashchange']) {
    window.addEventListener(name, stop, options);
  }
  const realign = () => {
    if (!controller.signal.aborted && anchor) anchor.scrollIntoView({block:'start'});
  };
  document.addEventListener('replayready',realign,options);
  document.fonts.ready.then(realign);
  window.addEventListener('load',realign,options);
  setTimeout(stop, 8000);
}
fetch('assets/forms.json').then(r=>r.json()).then(forms=>{
  data=forms;
  translate();
}).catch(()=>{ $('#scores').hidden=true; })
  .finally(()=>document.dispatchEvent(new Event('replayready')));

const copyEmail=$('#copy-email');
if(navigator.clipboard?.writeText){
  copyEmail.hidden=false;
  let labelTimer;
  copyEmail.onclick=async()=>{
    clearTimeout(labelTimer);
    try {
      await navigator.clipboard.writeText($('#support-email').pathname);
      copyEmail.textContent=tr('Copied','Скопировано');
    } catch {
      copyEmail.textContent=tr('Copy the address manually','Скопируйте адрес вручную');
    }
    labelTimer=setTimeout(()=>{copyEmail.textContent=tr('Copy email','Скопировать email')},2500);
  };
}
