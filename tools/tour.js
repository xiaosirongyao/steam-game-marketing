// The tour uses fixture data only. Never read visitor files or submit a real post.
const networks = {
 youtube_shorts:'YouTube Shorts', x:'X / Twitter', tiktok:'TikTok',
 facebook:'Facebook', instagram:'Instagram', reddit:'Reddit', discord:'Discord'
};
const visited = new Set();
function shortcuts(){
 return `<div class="tour-links">
  <a href="/screenshot"><b>01</b>${T('用一张截图','Try a screenshot')}</a>
  <a href="/workbench/1"><b>02</b>${T('看成片和文案','Review a clip')}</a>
  <a href="/posts"><b>03</b>${T('试试各平台怎么发','Explore channels')}</a>
  <a href="/analytics"><b>04</b>${T('看愿望单数据','See wishlists')}</a>
 </div>`
}
function pictureTour(){
 return `<div class="heading"><div><a href="/assets">← ${T('素材库','Media library')}</a>
  <h1>${T('一张游戏截图，能做出什么？','What can one screenshot do?')}</h1>
  <p class="muted">${T('示例已选好，点下方按钮看结果。全程不用上传或登录。','Try a sample image. No uploads or sign-in needed.')}</p></div></div>
 <section class="panel tour-card">
  <div class="source"><img src="${art[0]}" alt="Ember Coast"><div class="between"><strong>island-sunset.png</strong><span class="badge">PNG</span></div></div>
  <div class="stack">
   <div class="kicker">EMBER COAST　/　STEAM</div>
   <h2>${T('自动写英文文案，制作两版视频','English copy and two video sizes')}</h2>
   <p>${T('同一张图做成横屏和竖屏 MP4，画面保持静止。想自动剪出精彩片段，可换成游戏录屏。','The image stays still in both MP4s. Use gameplay footage for automatic highlight cuts.')}</p>
   <p class="muted">${T('默认按游戏资料写文案。装好可选的视觉模型后，还能根据画面写。','Copy uses your game profile by default. An optional local vision model can also describe the scene.')}</p>
   <a class="btn primary" href="/workbench/4">${T('用这张图生成文案和视频','Try this screenshot')} →</a>
   <a href="/">${T('换成游戏录屏试试','Try a gameplay clip instead')} ↗</a>
  </div>
 </section>`
}
function channels(key){
 const network=Object.hasOwn(networks,key)?key:'youtube_shorts';
 const name=networks[network], draft=['youtube_shorts','x'].includes(network);
 const faq=network==='discord', reuse=!faq&&!draft&&network!=='tiktok';
 const vertical=['youtube_shorts','tiktok','instagram'].includes(network);
 const ex=examples[clip], [copy,url]=ex.posts[reuse||faq?(vertical?'tiktok':'x'):network];
 const file=vertical?'portrait.mp4':'landscape.mp4';
 const title=faq?T('回答玩家问题','Answer a player'):draft?T('存到 Buffer 草稿箱','Save a Buffer draft'):T('自己上传','Upload manually');
 const help=faq?T('配置可选的 Discord 机器人后，可自动回答已设置的常见问题，收集反馈和 Bug。宣传帖仍需手动发。','Set up the optional bot for approved answers, feedback and bug reports. Share promotional posts manually.'):
  draft?T('先连接 Buffer 并授权。确认后可把视频和英文文案存入草稿箱，最后在 Buffer 里发布或定时发送。','Connect Buffer and approve the upload. Review your draft in Buffer to publish or schedule it.'):
  reuse?T('可以复用已有视频和文案。按平台需要修改后自行上传，工作台没有直发接口。','Adapt an existing export and upload it yourself. No direct publishing integration.'):
  T('自动准备竖屏视频、英文文案和 Steam 链接。到 TikTok 上传，检查文案和商业内容披露再发布。','Take the portrait video, copy and Steam link to TikTok. Review disclosures before posting.');
 const label=faq?T('试试机器人回复','Try a bot reply'):draft?T('模拟存为草稿','Simulate saving a draft'):T('看看导出文件','Preview export files');
 const result=faq?T('机器人 · 在 Steam 搜索 Ember Coast，进入商店页，点击「添加至愿望单」。','Bot · Search for Ember Coast on Steam. Open its store page and click “Add to your wishlist.”'):
  draft?T('演示完成 · 草稿已备好。正式使用时，到 Buffer 草稿箱选时间或点发布。','Demo complete · Draft ready. In the full workflow, schedule or publish from Buffer.'):
  file+'  ·  post.txt  ·  post.json';
 const state=clip+'-'+network;
 return `<section class="panel channels">
  <div class="row tabs">${Object.entries(networks).map(([k,n])=>`<a class="btn" href="/posts/${k}" ${network===k?'aria-current="page"':''}>${n}</a>`).join('')}</div>
  <div class="tour-card">
   <div class="source">
    <div class="cover ${vertical?'port':''}"><img src="${art[ex.thumb]}" alt="Ember Coast"><span>${faq?'Discord · FAQ':vertical?'9:16':'16:9'}</span></div>
    <strong>${faq?'# player-help':ex.title}</strong>
   </div>
   <div class="stack">
    <div class="kicker">${name}</div>
    <h2>${title}</h2>
    <p>${help}</p>
    ${faq?`<p class="copy">${T('玩家 · 在哪里可以加愿望单？','Player · Where do I wishlist the game?')}</p>`:
    `<div class="copy">${copy}${reuse?'':'<code>'+url+'</code>'}</div>`}
    <div class="row"><button class="primary" data-sample="${state}">${label} →</button>
     <a href="${faq?'/feedback':draft?'/connect':'/workbench/'+clip}">${faq?T('看玩家反馈','See feedback'):draft?T('试试授权','Try connecting'):T('回看成片','Review cuts')}</a></div>
    <div class="notice tight" role="status" id="result" ${visited.has(state)?'':'hidden'}>${result}</div>
   </div>
  </div>
  <div class="tour-foot between"><span class="muted">${T('只做演示，不会上传、保存文件或公开发帖。','Preview only. No files saved, uploads or public posts.')}</span><a href="/analytics">${T('发完怎么看愿望单？','Track wishlists')} →</a></div>
 </section>`
}
function mountTour(path){
 const main=screenNode.querySelector('main');
 document.title=T('Steam 游戏海外宣发助手','Steam Marketing Studio')+' · Launchroom';
 if(path==='/') {
  main.querySelector('.heading .muted').textContent=T('用示例游戏试一遍，不用登录，也不会发帖。','Explore a sample game. No sign-in or public posts.');
  main.querySelector('.heading').insertAdjacentHTML('afterend',shortcuts());
 }
 if(path==='/screenshot') main.innerHTML=pictureTour();
 if(path==='/assets') main.querySelector('form').insertAdjacentHTML('beforeend',`<a href="/screenshot">${T('试用一张示例截图','Try a sample screenshot')} →</a>`);
 if(path.startsWith('/workbench/')){
  clip=Number(path.split('/')[2]);
  if(clip===4){
   main.classList.add('image-cut');
   main.querySelector('.heading p').textContent=T('截图做成的两版视频保持静止。下方可切换查看三份英文文案和链接。','Both videos use a still image. Expand the three captions and links below.');
   main.querySelectorAll('.still').forEach(el=>{el.classList.replace('still','photo')});
  }
  main.querySelector('.heading').insertAdjacentHTML('beforeend',`<a class="btn primary" href="/posts">${T('看看各平台怎么发','Explore channels')} →</a>`);
 }
 if(path==='/posts'||path.startsWith('/posts/')){
  main.querySelector('h1').textContent=T('发布任务','Publishing');
  const hint=main.querySelector('p');
  hint.textContent=T('选个平台，试试从准备素材到发帖前的最后一步。','Choose a channel to see the last step before you publish.');
  hint.insertAdjacentHTML('afterend',channels(path.split('/')[2]));
  main.querySelectorAll('.spaced .item>div').forEach(item=>{item.textContent=networks[item.textContent]||item.textContent});
  main.querySelector('.spaced').insertAdjacentHTML('afterbegin',`<h2>${T('其他示例 · 点标题看成片','Sample projects · Select a title to review')}</h2>`);
 }
}
function contactAuthor(){
 const dialog=document.getElementById('contact');
 const note='GitHub steam-game-marketing + '+T('你的具体需求','your request');
 const email='393869632@qq.com';
 dialog.innerHTML=`<div class="stack"><div class="between"><h2>${T('联系作者','Contact the author')}</h2><button class="bare" data-close aria-label="${T('关闭','Close')}">✕</button></div>
  <div class="between"><strong>${T('微信','WeChat')} · <span>sipeng8899</span></strong><button data-copy="sipeng8899">${T('复制微信号','Copy ID')}</button></div>
  <div>QQ ${T('邮箱','email')} · <a data-repo="true" href="mailto:${email}?subject=${encodeURIComponent(note)}">${email}</a></div>
  <p class="muted">${T('加微信时写在验证消息里，发邮件时写在标题里。请把最后一段换成你的需求。','Include the project name and your request in the WeChat invitation or email subject.')}</p>
  <code>${note}</code><button data-copy="${note}" class="primary">${T('复制备注模板','Copy template')}</button>
  <p class="muted">${T('例如「GitHub steam-game-marketing + 想接入 Facebook」','Example · GitHub steam-game-marketing + Facebook integration')}</p>
 </div>`;
 dialog.querySelector('[data-close]').onclick=()=>dialog.close();
 dialog.querySelectorAll('[data-copy]').forEach(button=>button.onclick=async()=>{
  try{await navigator.clipboard.writeText(button.dataset.copy);button.textContent=T('已复制 ✓','Copied ✓')}
  catch{const r=document.createRange();r.selectNodeContents(dialog.querySelector(button.classList.contains('primary')?'code':'strong span'));const s=getSelection();s.removeAllRanges();s.addRange(r);button.textContent=T('已选中，请复制','Selected · copy manually')}
 });
 dialog.onclose=()=>{if(page()==='/contact')jump('/')};
 dialog.showModal()
}
document.addEventListener('click',e=>{
 const action=e.target.closest('[data-sample]');
 if(action){visited.add(action.dataset.sample);document.getElementById('result').hidden=false}
 if(e.target.closest('[data-contact]'))contactAuthor()
})

function installGuide(){
 const dialog=document.getElementById('contact');
 const site='https://xiaosirongyao.github.io/steam-game-marketing/downloads/';
 const anchor=(url,label,css='')=>`<a data-repo="true" class="${css}" href="${url}" target="_blank" rel="noreferrer">${label}</a>`;
 dialog.innerHTML=`<div class="stack"><div class="between"><h2>${T('安装前请先看','Before installing')}</h2><button class="bare" data-close aria-label="${T('关闭','Close')}">✕</button></div>
 <div class="docker-help"><strong>${T('用 Docker 高级版，必须先装好并启动 Docker Desktop！','Docker mode requires a running Docker Desktop engine.')}</strong>
 <ol><li>${anchor('https://docs.docker.com/desktop/setup/install/windows-install/',T('下载 Windows 版 Docker Desktop（官网）','Get Docker Desktop for Windows'))} ↗</li>
 <li>${T('安装后从开始菜单打开 Docker Desktop。等引擎显示运行中，保持它开启。','Install and open Docker Desktop. Wait until the Linux engine is running. Leave it open.')}</li>
 <li>${T('再双击 Launchroom-Setup.exe，勾选 Docker，点「安装并打开」。','Then run Launchroom-Setup.exe, select Docker and click Install & open.')}</li></ol></div>
 <p>${T('只做视频、写文案或看报表？直接运行同一个安装器，不勾选 Docker。','For editing, copy and reports, run the same installer with Docker unchecked.')}</p>
 ${anchor(site+'Launchroom-Setup.exe',T('下载 Windows 安装器','Download Windows installer'),'btn primary')}
 ${anchor(site+'steam-game-marketing.zip',T('下载 Codex / Claude Code 技能包','Get the Codex / Claude Code skill'),'btn')}
 ${anchor('https://github.com/xiaosirongyao/steam-game-marketing#readme',T('查看项目、安装教程与校验值','Source, setup guide and checksums'))}
 </div>`;
 dialog.onclose=null;
 dialog.querySelector('[data-close]').onclick=()=>dialog.close();
 dialog.showModal()
}
