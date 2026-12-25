"""Windows release builder. Explicit positive list, never package a live workspace."""
import hashlib,json,os,struct,subprocess,tempfile,zipfile,re
from pathlib import Path
root=Path(__file__).resolve().parents[1]
studio=root/'assets/studio'
dist=root/'dist'
dist.mkdir(exist_ok=True)
def source():
    for gl in ['app/**/*.py','app/static/ui.js','app/static/app.css','app/templates/*.html','start.py','server.py',
               'requirements.txt','requirements-bot.txt','compose.yaml','Dockerfile','.dockerignore',
               'db/init/*.sql','n8n/workflows/*.json','bot/*.py','bot/faq.json','bot/community.json','pyproject.toml']:
        for f in sorted(studio.glob(gl)):
            if not f.resolve().is_relative_to(studio.resolve()) or f.is_symlink():raise RuntimeError(f.name)
            yield f
def write_files(z,files,base):
    for f in files:
        text=f.read_text(encoding='utf-8')
        # Only the public contact address in the demonstration is intentional.
        checked=text.replace('393869632@qq.com','[contact]') if f==root/'demo.html' else text
        if re.search(r'(?i)Users[/\\][^/\\\s]+[/\\]Desktop|private[-_]outreach|@gmail\.com|@qq\.com|sk-[A-Za-z0-9_-]{24}|ghp_[a-zA-Z0-9]{24}|-----BEGIN .*PRIVATE KEY',checked):raise RuntimeError(f.name)
        z.writestr(f.relative_to(base).as_posix(),text.encode('utf8'))
def icon(file):
    n=64
    data=bytearray()
    for y in reversed(range(n)):
        for x in range(n):
            r,g,b= (255,255,255) if 12<x<51 and 12<y<51 and (x+y>62 or min(x,y)<16) else (99,80,232)
            visible=max(0,abs(x-31.5)-19)**2+max(0,abs(y-31.5)-19)**2<=144
            data.extend([b,g,r,255 if visible else 0])
    mask=bytes(n*n//8)
    dib=struct.pack('<IiiHHIIiiII',40,n,n*2,1,32,0,len(data),0,0,0,0)+data+mask
    file.write_bytes(struct.pack('<HHHBBBBHHII',0,1,1,n,n,0,0,1,32,len(dib),22)+dib)
with tempfile.TemporaryDirectory() as tmp:
    p=Path(tmp)
    with zipfile.ZipFile(p/'studio.zip','w',8) as z:write_files(z,source(),studio)
    icon(p/'brand.ico')
    csc=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    subprocess.run([str(csc),'/nologo','/codepage:65001','/target:winexe','/optimize+','/platform:anycpu',
      '/r:System.Drawing.dll','/r:System.Windows.Forms.dll','/r:System.Web.Extensions.dll','/r:System.IO.Compression.dll',
      '/r:System.IO.Compression.FileSystem.dll','/r:Microsoft.CSharp.dll','/win32icon:'+str(p/'brand.ico'),
      '/out:'+str(dist/'Launchroom-Setup.exe'),'/resource:'+str(p/'studio.zip')+',studio',str(root/'windows/Setup.cs')],check=True)
if (root/'SKILL.md').exists():
    with zipfile.ZipFile(dist/'steam-game-marketing.zip','w',8) as z:
        write_files(z,[root/'SKILL.md',root/'demo.html',root/'agents/openai.yaml',*sorted((root/'references').glob('*.md')),
                       *sorted((root/'scripts').glob('*.py')),*source(),*sorted((studio/'tests').glob('*.py'))],root.parent)
    (dist/'SHA256SUMS.txt').write_text(''.join(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+p.name+'\n' for p in
        [dist/'Launchroom-Setup.exe',dist/'steam-game-marketing.zip',root/'demo.html']),encoding='utf8')
    # Keep the two Pages downloads byte-identical to the public distribution.
    downloads=root/'docs/downloads'
    downloads.mkdir(parents=True,exist_ok=True)
    for name in ('Launchroom-Setup.exe','steam-game-marketing.zip'):
        (downloads/name).write_bytes((dist/name).read_bytes())
print('Built', (dist/'Launchroom-Setup.exe').stat().st_size)
