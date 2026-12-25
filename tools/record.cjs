// Usage: node tools/record.cjs ABSOLUTE_SCRATCH_PATH [chapter]
// Run lesson-wizard.ps1 into that folder first. Produces silent frames for encode.ps1.
const {chromium}=require('playwright'),fs=require('node:fs'),path=require('node:path'),{pathToFileURL}=require('node:url');
const repo=path.join(__dirname,'..'),out=path.resolve(process.argv[2]);
const check=(ok,msg)=>{if(!ok)throw Error(msg)};
const file=f=>pathToFileURL(path.resolve(repo,f)).href;
const data=b=>'data:image/png;base64,'+b.toString('base64');
const wizard={
 profile:['profile',40,172,662,144],basic:['basic',45,181,578,158],tools:['tools',42,175,657,140],
 start:['tools',511,539,223,43],finish:['finish',39,122,646,129],advanced:['advanced',43,186,609,37],
 ready:['ready',42,226,644,47],folder:['finish',40,296,164,43],ai:['basic',44,308,603,40]
};
const live={
 upload:['/','.drop'],assets:['/assets','form[action="/assets/upload"]'],
 preview:['/workbench/1','section.preview'],copy:['/workbench/1','details[open] .copy'],
 export:['/workbench/1','form[action$="/release"] button'],draft:['/workbench/1','form[action^="/connect/draft"]'],
 skip:['/connect','a.btn[href="#zh/"]'],buffer:['/connect','#buffer-social .btn'],
 api:['/connect','#api-help summary'],redirect:['/connect','#copy-uri'],client:['/connect','form[action="/connect/buffer"]'],
 tracking:['/tracking','form button.primary'],url:['/tracking','#link'],steam:['/connect','#steam-data .btn'],
 import:['/connect','#steam-data form'],analytics:['/analytics','.stats'],n8n:['/connect','#n8n a:last-child'],feedback:['/feedback','.item']
};
(async()=>{
 const chrome=await chromium.launch({executablePath:process.env.CHROME_EXE||'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',headless:true});
 try{
 const screen=await chrome.newPage({viewport:{width:1250,height:3400}}),stage=await chrome.newPage({viewport:{width:1440,height:810}});
 for(const p of [screen,stage]){p.setDefaultTimeout(4000);await p.route(/^https?:/,r=>r.abort())}
 await stage.goto(file('tools/lesson-frame.html'));
 await stage.addScriptTag({path:path.join(repo,'docs/start/lessons.js')});
 const lessons=await stage.evaluate(()=>lessons);
 async function capture(key){
  if(wizard[key]){
   const [id,...focus]=wizard[key];
   return {label:'Windows 安装器 · 示例资料',data:data(fs.readFileSync(path.join(out,id+'.png'))),focus}
  }
  const [route,sel]=live[key];
  await screen.goto(file('demo.html')+'#zh'+route);
  await screen.waitForFunction(r=>location.hash==='#zh'+r,route);
  await screen.waitForTimeout(55);
  if(key==='redirect'||key==='client'||key==='api'){
   await screen.goto(pathToFileURL(path.join(out,'connect.html')).href);
   if(key!=='api')await screen.evaluate(()=>document.querySelector('#api-help').open=true);
  }
  if(key==='url'||key==='tracking'){
   await screen.fill('input[name=campaign]','demo_week');await screen.fill('input[name=content_id]','clip_01');
   await screen.locator('main button.primary').first().click()
  }
  if(key==='draft')await screen.locator('form[action^="/connect/draft"] input[name=confirm]').first().check();
  const el=screen.locator(sel).first();await el.waitFor();
  const r=await el.boundingBox(),w=Math.max(600,Math.min(1190,Math.round(r.width)+110)),h=Math.max(362,Math.ceil(r.height)+82);
  const x=Math.max(0,Math.min(1250-w,Math.floor(r.x+r.width/2-w/2))),y=Math.max(0,Math.min(3400-h,Math.floor(r.y+r.height/2-h/2)));
  const b=await screen.screenshot({clip:{x,y,width:w,height:h}});
  return {label:'Launchroom 工作台 · 虚构游戏示例',data:data(b),focus:[r.x-x,r.y-y,r.width,r.height]}
 }
 for(const [li,lesson] of lessons.entries()){
  if(process.argv[3]&&!process.argv[3].split(',').includes(lesson.id))continue;
  const dir=path.join(out,lesson.id);fs.mkdirSync(dir,{recursive:true});
  const seq=['ffconcat version 1.0'],gif=['ffconcat version 1.0'];
  for(const [i,step] of lesson.steps.entries()){
   const shot=step[2].startsWith('@')?await capture(step[2].slice(1)):null;
   await stage.evaluate(v=>window.show(v),{lesson,which:i,num:li+1,shot});
   for(let f=0;f<10;f++){
    await stage.evaluate(i=>window.frame(i),f);
    const name='s'+i+'-'+f+'.png';
    await stage.screenshot({path:path.join(dir,name)});
    seq.push('file '+name,'duration '+(f===9?'6.28':'0.08'));
    if(f===9||f===6)gif.push('file '+name,'duration '+(f===9?'3.6':'0.20'))
   }
  }
  const last='file s'+(lesson.steps.length-1)+'-9.png';
  for(const [filename,lines] of [['movie',seq],['gif',gif]])fs.writeFileSync(path.join(dir,filename+'.ffconcat'),lines.concat(last,'').join('\n'));
  console.log(lesson.id,lesson.steps.length)
 }
 }finally{await chrome.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
