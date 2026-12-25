let lang=location.hash.includes('zh')?'zh':'en', clip=1;
const screenNode=document.querySelector('#screen'),box=document.querySelector('#box'),T=(z,e)=>lang==='en'?e:z;
function show(title,body,go,label){
 box.querySelector("h2").textContent=title;box.querySelector("p").textContent=body;
 const btn=box.querySelector("button");btn.textContent=label||T("知道了","Got it");btn.onclick=()=>{box.close();if(go)go()};box.showModal()
}
function page(){return location.hash.slice(3)||'/'}
function jump(p){location.hash=lang+p}
function paint(){
 let p=page();if(p==='/analytics')p+='?days=14';
 lang=location.hash.startsWith('#zh')?'zh':'en';document.documentElement.lang=lang;
 const template=p==='/screenshot'?'/assets':p.startsWith('/posts/')?'/posts':p;
 const current=pages[lang+template]?p:'/';
 screenNode.innerHTML=(pages[lang+template]||pages[lang+'/']).replace(/ART(\d)HERE/g,(_,i)=>art[i]);
 mountTour(current);
 screenNode.querySelectorAll('a:not([data-repo])').forEach(a=>{a.removeAttribute('download');a.dataset.url=a.getAttribute('href');a.href='#'+lang+(a.dataset.url.startsWith('/')?a.dataset.url:page())});
 const indicator=document.querySelector('.demo');
 indicator.tabIndex=0;indicator.setAttribute('role','button');
 indicator.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();notice()}};
 const get=document.createElement('button');
 get.className='btn';get.textContent=T('下载安装','Get the app');get.onclick=installGuide;
 document.querySelector('header .row').prepend(get);
 if(p==='/assets'||p==='/')clip=1;
 document.querySelectorAll('input[type=date]').forEach(i=>i.removeAttribute('required'));
 scrollTo(0,0)
}
function notice(){show(T('互动演示','Interactive preview'),T('这里使用虚构游戏和示例数据。安装后才能导入真实文件、生成视频和使用官方授权。','Explore fictional data. Install the full app to process your own media, import reports and authorize accounts.'))}
window.onhashchange=()=>{document.querySelectorAll('dialog[open]').forEach(d=>d.close());paint()};paint();
document.addEventListener('dragover',e=>e.preventDefault());document.addEventListener('drop',e=>{e.preventDefault();notice()});
document.addEventListener('click',e=>{
 const b=e.target.closest('[data-language],a,.drop,.demo,.still,input[type=button]');
 if(!b||b.dataset.repo)return;e.preventDefault();
 if(b.dataset.language){lang=b.dataset.language;jump(page());return}
 if(b.classList.contains('demo'))return notice();
 if(b.classList.contains('still')){b.classList.toggle('play');return}
 if(b.closest('.drop')||b.id==='movie'){
   const s=document.querySelector('select[name=asset_id]');s.selectedIndex=s.selectedIndex%3+1;
   document.querySelector('#filename').textContent=s.options[s.selectedIndex].text;return
 }
 if(b.name==='files')return jump('/screenshot');
 if(b.tagName==='INPUT')return show(T('已选择示例文件','Sample selected'),b.closest('form').action.includes('import')?'utm_000000_daily.csv':'sunset-crossing.mp4');
 if(b.dataset.jump){document.getElementById(b.dataset.jump)?.scrollIntoView({behavior:'smooth'});return}
 const url=b.dataset.url||'';
 if(url.startsWith('http://localhost:'))return show('n8n',T('本机版在这里打开定时任务页面。','The installed version opens the local workflow editor.'));
 if(url.startsWith('/'))return jump(url);
 if(url.includes('partner.steam'))return show('Steamworks',T('在 Steamworks 官方页面选择游戏 → 营销与曝光 → UTM 分析 → 导出每日 CSV。演示将载入示例数据。','On Steamworks, choose the game → Marketing & Visibility → UTM Analytics → download daily CSV. Preview sample metrics now.'),()=>jump('/analytics'),T('查看示例','See sample report'));
 if(url.includes('buffer.com'))return show('Buffer',T('在 Buffer 登录，点 + New → Connect a New Channel，选择频道，在对应官网确认。演示不会联网。','Sign in on Buffer. Choose + New → Connect a New Channel and review consent on the network. The demo stays offline.'));
 notice()
});
document.addEventListener('submit',e=>{
 e.preventDefault();const f=e.target,path=f.getAttribute('action')||'',d=new FormData(f);
 if(path==='/assets/upload')return jump(d.get('auto_generate')==='0'?'/assets/4':'/screenshot');
 if(path==='/workbench/process'||path==='/scan')return show(T('模拟剪辑完成','Sample cuts ready'),T('选段、横竖版、封面、字幕和三份渠道文案已准备好。点击预览图可播放示意效果。','Explore two formats, captions and channel copy. Click either sample illustration to preview motion.'),()=>jump('/workbench/'+(d.get('asset_id')||clip)),T('查看成片','Review cuts'));
 if(path.endsWith('/release'))return show(T('模拟导出完成','Sample export'),T('安装版会生成视频、渠道文案及追踪链接。演示没有保存或发送任何文件。','The installed app saves videos, copy and links. This demo sends and saves nothing.'),()=>jump('/posts'),T('查看发布任务','View tasks'));
 if(path.includes('import'))return jump('/analytics?days=14');
 if(path.startsWith('/connect/draft/')){
  if(!d.get('confirm'))return show(T('请先勾选确认','Confirm first'),T('核对示例频道后勾选上传确认。这里不会真的上传。','Review the sample channel and tick the box. No upload will take place.'));
  return show(T('演示完成 · 已模拟存入草稿箱','Demo draft saved'),T('正式使用时回到 Buffer 的 Drafts 检查，最后由你决定是否发布。演示没有发送任何内容。','In the app, check Drafts in Buffer. Nothing was uploaded here.'));
 }
 if(path.includes('buffer'))return show(T('模拟授权','Simulated consent'),T('正式版打开 Buffer 官方授权页。授权后需要另行确认才能发送草稿。','The app opens the Buffer consent screen. Sending a draft requires a separate confirmation.'),()=>{f.innerHTML='<strong>✓ Ember Coast · YouTube / X · '+T('模拟连接','Demo connection')+'</strong><a data-url="/workbench/1" href="#'+lang+'/workbench/1">'+T('试存一条草稿','Try a draft')+' →</a>'},T('模拟同意','Simulate consent'));
 if(path==='/tracking'){document.querySelector('#link').textContent='https://store.steampowered.com/app/000000/?'+new URLSearchParams({utm_source:d.get('platform'),utm_medium:'social',utm_campaign:d.get('campaign')||'preview',utm_content:d.get('content_id')||'clip_01'});return}
 if(path.includes('reports'))return show(T('运营报告示例','Sample report'),T('YouTube Shorts 带来的愿望单最多。下次试试把最精彩的镜头提前到第一秒。','YouTube Shorts led wishlist adds. Test the strongest action in the opening second.'));
 if(f.querySelector('input[name=content]'))return show(T('按内容筛选','Filter by content'),T('安装版支持日期、UTM 来源和内容编号筛选。演示可点击顶部天数切换。','Filter real data by date, source and content ID after installation. Try the date presets above.'));
 notice()
})
