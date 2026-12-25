const $=id=>document.getElementById(id);
const player=$('video'),pad=n=>String(n).padStart(2,'0');
let unit,index,position,seekAfterLoad=0;
function link(key){
 const [name,url]=links[key];
 const a=document.createElement('a');a.href=url;a.target='_blank';a.rel='noreferrer';a.textContent=name+' ↗';
 return a
}
function create(tag,txt,parent){
 const el=document.createElement(tag);el.textContent=txt;parent.append(el);return el
}
function buildMenu(){
 let section='';
 lessons.forEach((c,i)=>{
  if(c.group!==section){section=c.group;create('h3',section,$('chapters'))}
  const a=create('a','',$('chapters'));a.href='#'+c.id;
  create('b',pad(i+1),a);create('span',c.title,a);
  const opt=create('option',pad(i+1)+'　'+c.title,$('chapter'));opt.value=c.id
 });
 $('chapter').onchange=()=>{location.hash=$('chapter').value};
 $('prev').onclick=()=>choose(index-1);
 $('next').onclick=()=>{
  if(index<unit.steps.length-1)choose(index+1);
  else location.hash=lessons[(position+1)%lessons.length].id
 };
 player.addEventListener('timeupdate',()=>{
  if(player.readyState<1||player.seeking)return;
  const i=Math.min(unit.steps.length-1,Math.floor((player.currentTime+0.01)/7));
  if(i!==index)display(i)
 });
 player.onloadedmetadata=()=>{if(seekAfterLoad>0)player.currentTime=seekAfterLoad;seekAfterLoad=0};
}
function display(i){
 index=i;
 const [heading,body,,cta]=unit.steps[i];
 $('count').textContent='第 '+(i+1)+' 步　/　共 '+unit.steps.length+' 步';
 $('step').textContent=heading;$('body').textContent=body;
 $('action').replaceChildren(...(cta?[link(cta)]:[]));
 $('prev').disabled=i===0;
 $('next').textContent=i<unit.steps.length-1?'下一步 →':position===lessons.length-1?'回到开头':'下一章 →';
 const chips=Array.from($('steps').children);
 chips.forEach((b,j)=>b.setAttribute('aria-current',j===i?'step':'false'));
 const rail=$('steps'),active=chips[i];
 if(rail.scrollWidth>rail.clientWidth)rail.scrollLeft=active.offsetLeft-rail.offsetLeft-8;
}
function choose(i){
 player.pause();display(i);
 const t=i*7+.83;
 if(player.readyState>0)player.currentTime=t;else seekAfterLoad=t;
 history.replaceState(null,'','#'+unit.id+'/'+(i+1))
}
function openChapter(){
 const [id,step]=location.hash.slice(1).split('/');
 position=Math.max(0,lessons.findIndex(x=>x.id===id));unit=lessons[position];
 const initial=Math.max(0,Math.min(unit.steps.length-1,(parseInt(step,10)||1)-1));
 document.title=unit.title+' · Launchroom 新手教程';
 $('chapter').value=unit.id;
 document.querySelectorAll('nav a').forEach((a,i)=>a.setAttribute('aria-current',i===position?'page':'false'));
 $('kicker').textContent=unit.group+'　/　'+pad(position+1)+'　·　'+unit.steps.length+' 步';
 for(const id of ['title','intro','done','tip'])$(id).textContent=unit[id];
 $('commands').hidden=unit.id!=='discord';
 $('steps').replaceChildren();$('all').replaceChildren();document.querySelector('details').open=false;
 const sources=new Set();
 unit.steps.forEach(([title,body,,cta],i)=>{
  const b=create('button',pad(i+1)+'　'+title,$('steps'));b.onclick=()=>choose(i);
  const li=create('li','',$('all'));create('strong',title,li);li.append(body+' ');
  if(cta){li.append(link(cta));sources.add(cta)}
 });
 const extra={install:['ffmpeg'],discord:['botHelp'],api:['oauth'],docker:['docker'],n8n:['n8n']};
 for(const k of extra[unit.id]||[])sources.add(k);
 $('sources').replaceChildren(...Array.from(sources,link));
 player.pause();seekAfterLoad=initial?initial*7+.83:0;
 player.poster='media/'+unit.id+'.jpg';player.src='media/'+unit.id+'.mp4';
 $('save').href=player.src;$('save').download='Launchroom-'+unit.id+'.mp4';
 display(initial);window.scrollTo(0,0)
}
buildMenu();openChapter();window.addEventListener('hashchange',openChapter);
