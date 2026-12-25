document.querySelectorAll('form[method=get]').forEach(f=>f.addEventListener('submit',()=>{for(const input of f.querySelectorAll('input[type=date]'))if(!input.value)input.disabled=true}));
const el=id=>document.getElementById(id), en=document.documentElement.lang==='en';
if(el('ticket')&&location.hash.length>1){el('ticket').elements.ticket.value=location.hash.slice(1);history.replaceState(null,'','/login');el('ticket').submit()}
document.querySelectorAll('[data-language]').forEach(b=>b.onclick=()=>{document.cookie='studio_lang='+b.dataset.language+'; Path=/; SameSite=Lax; Max-Age=31536000';location.reload()});
if(el('movie')){const v=el('movie'),d=el('drop');v.onchange=()=>{if(v.files[0])el('filename').textContent=v.files[0].name};d.ondragover=e=>{e.preventDefault();d.classList.add('active')};d.ondragleave=()=>d.classList.remove('active');d.ondrop=e=>{e.preventDefault();v.files=e.dataTransfer.files;v.onchange();d.classList.remove('active')}}
document.querySelectorAll('form[data-busy]').forEach(f=>f.addEventListener('submit',e=>{if(f.querySelector('#movie')&&!el('movie').files.length&&!f.elements.asset_id.value){e.preventDefault();el('movie').click();return}const b=f.querySelector('button');b.disabled=true;b.textContent=en?'Processing…':'正在处理…'}));
document.querySelectorAll('.thumb').forEach(i=>{if(i.complete&&!i.naturalWidth)i.hidden=true;i.onerror=()=>i.hidden=true})

if(el('copy-uri'))el('copy-uri').onclick=async()=>{
 const field=el('redirect-uri'),status=el('copy-status');
 try{await navigator.clipboard.writeText(field.textContent);status.textContent=en?' Copied. Paste in Redirect URI.':' 已复制，粘贴到 Buffer 的 Redirect URI。'}
 catch{const range=document.createRange();range.selectNodeContents(field);const s=getSelection();s.removeAllRanges();s.addRange(range);status.textContent=en?' Press Ctrl+C to copy.':' 已选中，请按 Ctrl+C 复制。'}
};
