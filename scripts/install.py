"""Create or reopen one independent Launchroom workspace. The skill stays clean."""
from pathlib import Path
import argparse, os, re, shutil, subprocess, sys, json
bundle=Path(__file__).resolve().parents[1]/'assets/studio'
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--appid',required=True,help='Steam AppID or store URL')
    p.add_argument('--name',required=True)
    p.add_argument('--tagline',default='')
    p.add_argument('--root',type=Path,default=Path.home()/'Launchroom')
    p.add_argument('--lang',choices=['zh','en'],default='zh')
    for key in ('docker','ai','no-launch','no-open','prepare-only'):
        p.add_argument('--'+key,action='store_true')
    a=p.parse_args()
    found=re.fullmatch(r'(?:https?://store\.steampowered\.com/app/)?([1-9][0-9]{0,9})(?:/.*|\?.*)?',a.appid.strip(),re.I)
    if not found or int(found[1])>=2**32 or not a.name.strip():p.error('Invalid name or AppID')
    if sys.version_info<(3,11):p.error('Python 3.11+ required')
    appid=found[1]
    dest=a.root.expanduser().resolve()/appid
    if dest.is_symlink() or dest.resolve().is_relative_to(bundle.parents[1]): p.error('Use a new workspace outside the skill')
    marker=dest/'.launchroom'
    if dest.exists() and (not marker.is_file() or marker.read_text()!=appid):p.error('Existing directory is not this workspace. Choose --root')
    if not dest.exists():
        dest.mkdir(parents=True)
        for gl in ('app/**/*.py','app/static/ui.js','app/static/app.css','app/templates/*.html','bot/*.py','bot/*.json','db/init/*.sql','n8n/workflows/*.json','start.py','server.py','Dockerfile','.dockerignore','compose.yaml','requirements*.txt','pyproject.toml'):
            for f in bundle.glob(gl):
                if f.is_symlink() or not f.resolve().is_relative_to(bundle.resolve()):p.error('Unexpected linked resource')
                to=dest/f.relative_to(bundle)
                to.parent.mkdir(exist_ok=True,parents=True)
                shutil.copyfile(f,to)
        marker.write_text(appid)
    print('Workspace',dest,flush=True)
    if a.prepare_only:
        profile=dest/'setup.json'
        if not profile.exists() and not (dest/'.env').exists():
            profile.write_text(json.dumps(dict(appid=appid,name=a.name,tagline=a.tagline,lang=a.lang,docker=a.docker,ai=a.ai),ensure_ascii=False),encoding='utf-8')
        print("Prepared only. Continue here with python -B -X utf8 start.py install --profile setup.json")
        return
    args=[sys.executable,'-B','-X','utf8','start.py','install','--appid',appid,'--name='+a.name,'--tagline='+a.tagline,'--lang',a.lang]
    for flag in ('ai','docker','no_launch','no_open'):
        if getattr(a,flag):args.append('--'+flag.replace('_','-'))
    subprocess.run(args,cwd=dest,check=True)
if __name__=='__main__':main()
