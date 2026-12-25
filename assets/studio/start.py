"""Local installation and launcher. Run from its own copy, never from a packaged skill."""
from __future__ import annotations
from contextlib import contextmanager
import argparse, hashlib, json, os, secrets, shutil, socket, subprocess as sp, sys, time, urllib.request, webbrowser
from pathlib import Path
ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
ENV = ROOT/'.env'
WIN = os.name=='nt'
VENV = ROOT/'.venv'/('Scripts/python.exe' if WIN else 'bin/python')
def say(s):
    print(s,flush=True)
@contextmanager
def setup_lock():
    # A second wizard can finish its profile before the first Docker build binds its ports.
    if not WIN:
        yield
        return
    import msvcrt
    with (ROOT.parent/'.launchroom-setup.lock').open('a+b') as f:
        f.seek(0)
        msvcrt.locking(f.fileno(),msvcrt.LK_LOCK,1)
        try:
            yield
        finally:
            f.seek(0)
            msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)

def reserved_ports():
    used=set()
    for sibling in ROOT.parent.iterdir():
        if sibling==ROOT or not sibling.name.isdecimal() or sibling.is_symlink():continue
        try:
            env=sibling/'.env'
            if env.is_symlink() or not (sibling/'start.py').is_file() or not env.is_file():continue
            with env.open(encoding='utf8') as f:
                for line in f:
                    key,_,val=line.strip().partition('=')
                    if key in ('APP_PORT','N8N_PORT') and val.isdigit():used.add(int(val))
        except (OSError,UnicodeError):
            continue
    return used

def free(want, reserved=()):
    for p in range(want, want+100):
        if p in reserved:continue
        with socket.socket() as so:
            if WIN:so.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
            try: so.bind(('127.0.0.1',p))
            except OSError: continue
            return p
    raise SystemExit('No available loopback port / 端口被占用')
def read():
    return dict(line.split('=',1) for line in ENV.read_text(encoding='utf8').splitlines() if '=' in line and not line.startswith('#'))
def setup(a):
    if ENV.exists():
        conf=read()
        if 'STUDIO_ID' not in conf: raise SystemExit('Existing configuration / 请选择空目录')
        if a.appid and a.appid!=conf['STEAM_APP_ID']: raise SystemExit('Use a new folder per game / 每款游戏请使用独立目录')
        return conf
    if a.profile:
        j=json.loads(Path(a.profile).read_text(encoding='utf-8-sig'))
        a.name,a.appid,a.tagline,a.lang,a.docker,a.ai=[j[k] for k in ['name','appid','tagline','lang','docker','ai']]
    if not (a.name and a.name.strip() and len(a.name)<=90 and a.appid and a.appid.isascii() and a.appid.isdigit() and 0<int(a.appid)<2**32):
        raise SystemExit('Enter a game name and numeric AppID / 请填写游戏名和数字 AppID')
    reserved=reserved_ports()
    port=free(18760,reserved)
    uid=secrets.token_hex(6)
    provider='ollama' if a.ai else 'local'
    cfg=dict(STUDIO_ID=uid,DESKTOP_AUTH='true',LANGUAGE=a.lang,APP_PORT=port,APP_BASE_URL=f'http://127.0.0.1:{port}',
        GAME_ID='app-'+a.appid,STEAM_APP_ID=a.appid,GAME_STORE_URL=f'https://store.steampowered.com/app/{a.appid}/',
        GAME_GENRE='Indie',GAME_DESCRIPTION='',GAME_TAGLINE='',ENV='local',ALLOW_INSECURE_DEMO_PASSWORDS='false',
        MOCK_MODE='false', X_MODE='export',YOUTUBE_MODE='export',TIKTOK_MODE='export',ENABLE_REAL_PUBLISHING='false',
        AUTO_PUBLISH='false',ALLOW_SIMULATED_TEST_ASSETS='false',AI_PROVIDER=provider,VISION_PROVIDER=provider,
        AUTO_SCAN_ENABLED='false',OLLAMA_MODEL='qwen2.5vl:3b',VISION_MODEL='qwen2.5vl:3b',
        AI_FALLBACK_TO_MOCK='false',STUDIO_ENGINE='docker' if a.docker else 'local',
        N8N_PORT=free(15678,reserved) if a.docker else 0,COMPOSE_PROJECT_NAME='sma'+uid)
    for k in ['SECRET_KEY','ADMIN_PASSWORD','API_KEY','POSTGRES_PASSWORD','N8N_ENCRYPTION_KEY']:
        cfg[k]=secrets.token_hex(32)
    Path('data').mkdir(exist_ok=True)
    if not WIN and a.docker:raise SystemExit("Desktop Docker mode targets Windows. Use native SQLite on other hosts.")
    with open('data/profile.json','x',encoding='utf8') as f:
        json.dump(dict(name=a.name.strip(),tagline=a.tagline.strip()[:170]),f,ensure_ascii=False)
    with ENV.open('x',encoding='utf8') as f:
        f.write(''.join(f'{k}={v}\n' for k,v in cfg.items()))
    if not WIN: ENV.chmod(0o600)
    return read()
def run(*args):
    sp.run([str(v) for v in args],check=True)
def check_docker():
    try:
        engine=sp.run(['docker','version','--format','{{.Server.Os}}'],capture_output=True,text=True,timeout=12)
        if engine.returncode or engine.stdout.strip()!='linux':raise OSError('Engine unavailable')
        sp.run(['docker','compose','version','--short'],capture_output=True,check=True,timeout=12)
    except (OSError,sp.SubprocessError):
        raise SystemExit('请安装并打开 Docker Desktop，等 Linux 引擎运行后重试。/ Start Docker Desktop and wait for its Linux engine. https://docs.docker.com/desktop/setup/install/windows-install/') from None

def compose_up(build=False):
    check_docker()
    try:
        run('docker','compose','up','-d',*(['--build'] if build else []))
    except sp.CalledProcessError:
        raise SystemExit('Docker 启动失败，检查上方的下载或端口报错。/ Check the download or port error above.') from None

def deps(cfg):
    if cfg['STUDIO_ENGINE']=='docker':
        say('Starting Docker / 启动容器')
        compose_up(build=True)
        return
    for tool in ['ffmpeg','ffprobe']:
        if not shutil.which(tool): raise SystemExit('Missing / 缺少 '+tool)
    if not VENV.is_file(): run(sys.executable,'-m','venv','.venv')
    sig=hashlib.sha256(Path('requirements.txt').read_bytes()).hexdigest()
    marker=ROOT/'.venv/.studio-deps'
    if not marker.is_file() or marker.read_text()!=sig:
        say('Installing Python dependencies / 正在安装 Python 组件')
        run(VENV,'-m','pip','install','--disable-pip-version-check','--progress-bar','off','-r','requirements.txt')
        run(VENV,'-B','-c','import fastapi,uvicorn,sqlalchemy,httpx,jinja2,multipart,pydantic_settings')
        marker.write_text(sig)
def health(cfg):
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(cfg['APP_BASE_URL']+'/healthz',timeout=2) as res:
            j=json.load(res)
            return j.get('ok') and j.get('studio')==cfg['STUDIO_ID'] and j.get('ffmpeg')
    except Exception: return False
def launch(cfg,a):
    if not health(cfg):
        if cfg['STUDIO_ENGINE']=='docker':
            # Docker binds the port before FastAPI is ready. Wait for our own studio ID.
            if a.action!='install':compose_up()
            say('Waiting for the studio / 正在等待工作台启动')
        else:
            if free(int(cfg['APP_PORT']))!=int(cfg['APP_PORT']):raise SystemExit('Port in use / 本机端口冲突，请检查端口')
            if not VENV.is_file(): raise SystemExit('Run install first / 请先安装')
            Path("logs").mkdir(exist_ok=True)
            flags={'creationflags':0x08000000} if WIN else {'start_new_session':True}
            with open('logs/server.log','ab') as f:
                proc=sp.Popen([str(VENV),'-B','server.py'],
                    stdin=sp.DEVNULL,stdout=f,stderr=f,**flags)
            Path("data/server.pid").write_text(str(proc.pid))
        for i in range(100):
            if health(cfg):break
            if 'proc' in locals() and proc.poll() is not None: break
            time.sleep(.75)
    if not health(cfg):raise SystemExit('Health check failed / 启动失败，请检查 logs/server.log 或 Docker 日志')
    say('OK '+cfg['APP_BASE_URL'])
    if not a.no_open:
        ticket=secrets.token_urlsafe(32)
        tmp=Path('data')/('ticket-'+secrets.token_hex(6))
        tmp.write_text(hashlib.sha256(ticket.encode()).hexdigest())
        tmp.replace('data/.ticket')
        url=cfg['APP_BASE_URL']+'/login#'+ticket
        if WIN: os.startfile(url)
        else: webbrowser.open(url)
def n8n(cfg):
    if cfg["STUDIO_ENGINE"]!="docker": raise SystemExit("Docker mode required")
    flag=Path("data/.workflows")
    if flag.exists():raise SystemExit("Already imported / 已导入，不重复覆盖")
    creds=[dict(id="LaunchroomLocal1",name="Launchroom local API",type="httpHeaderAuth",
                data=dict(name="X-API-Key",value=cfg["API_KEY"])),
           dict(id="steam-agent-pg",name="Steam Agent Postgres",type="postgres",
                data=dict(host="db",database="studio",user="studio",password=cfg["POSTGRES_PASSWORD"],port=5432,ssl="disable"))]
    # Supply private data via stdin only, remove the private file inside the container after import.
    command="""umask 077
f=$(mktemp) || exit 1
trap 'rm -f "$f"' EXIT
cat > "$f" && n8n import:credentials --input="$f" && n8n import:workflow --separate --input=/starter-workflows/"""
    sp.run(["docker","compose","exec","-T","-u","node","n8n","sh","-c",command],
           input=json.dumps(creds).encode(),stdout=sp.DEVNULL,stderr=sp.DEVNULL,check=True)
    flag.touch()
    say("Imported 8 inactive workflows / 已导入 8 个未激活的工作流")
def main():
    p=argparse.ArgumentParser()
    p.add_argument('action',choices=['install','open','status','stop','workflows'])
    for k in ['name','appid','tagline','profile']:p.add_argument('--'+k,default='')
    for k in ['ai','docker','no-open','no-launch']:p.add_argument('--'+k,action='store_true')
    p.add_argument('--lang',choices=['zh','en'],default='zh')
    a=p.parse_args()
    if sys.version_info<(3,11):raise SystemExit("Install Python 3.12 / 请安装 Python 3.12")
    if a.action!='install' and not ENV.exists():raise SystemExit('Run install first / 请先安装')
    if a.action=='install':
        with setup_lock():cfg=setup(a)
        if cfg.get('AI_PROVIDER')=='ollama' and not Path('data/.model-ready').exists():
            say('Ollama · qwen2.5vl:3b')
            run('ollama','pull','qwen2.5vl:3b')
            Path('data/.model-ready').touch()
        deps(cfg)
        if a.no_launch:return
    cfg=read()
    if a.action=='workflows':return n8n(cfg)
    if a.action=='status':
        say(cfg['APP_BASE_URL']+' '+('OK' if health(cfg) else 'OFFLINE'))
        return
    if a.action=='stop':
        if cfg['STUDIO_ENGINE']=='docker':run('docker','compose','stop')
        elif health(cfg):
            req=urllib.request.Request(cfg['APP_BASE_URL']+'/api/desktop/stop',data=b'',headers={'X-API-Key':cfg['API_KEY']})
            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req,timeout=6) as res:assert res.status==200
        return
    launch(cfg,a)
if __name__=='__main__':
    main()
