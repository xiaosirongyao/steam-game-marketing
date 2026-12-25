"""Consent belongs to the browser. No third-party passwords, refresh tokens or cloud login cookies."""
import base64, hashlib, hmac, secrets, time, re, threading
from urllib.parse import urlencode
import httpx
from fastapi import APIRouter, Depends, Form, HTTPException, Request
from sqlalchemy.orm import Session
from sqlalchemy import func,select
from app.config import settings
from app.db import get_db
from app.models import ContentPack, SteamMetric, Post
from app.security import SESSION_COOKIE, csrf_for, sign_session
from app.services.operations import release_blocker,release_preview
from app.services.state import audit, is_paused, get_state, set_state
from app.services.video import resolve_media_path
from app.utils import sha256_file
from .web import _guard_csrf, context, templates, _redirect
router=APIRouter()
_pending={}
_sessions={}
_lock=threading.RLock()
def connection(request):
    key=csrf_for(request)
    with _lock:
        for k in list(_sessions):
            if _sessions[k]['until']<=time.time():_sessions.pop(k,None)
        return _sessions.get(key,{})
def disconnect(request):
    with _lock:
        _sessions.pop(csrf_for(request),None)
        _pending.pop(csrf_for(request),None)

@router.post('/api/desktop/stop')
def stop(request:Request):
    if not settings.desktop_auth or not hasattr(request.app.state,'server') or not hmac.compare_digest(request.headers.get("X-API-Key",""),settings.api_key):
        raise HTTPException(403)
    request.app.state.server.should_exit=True
    return {'ok':True}

@router.post('/login/ticket')
def enter(request:Request,ticket:str=Form(...)):
    path=settings.data_path/'.ticket'
    with _lock:
        try:
            valid=(settings.desktop_auth and 0<=time.time()-path.stat().st_mtime<120
                   and hmac.compare_digest(path.read_text(),hashlib.sha256(ticket.encode()).hexdigest()))
            if valid:path.unlink()
        except OSError:valid=False
    if not valid:return _redirect('/login?expired=1')
    token,_=sign_session(settings.admin_username)
    res=_redirect('/' if (settings.data_path/'.started').exists() else '/connect')
    (settings.data_path/'.started').touch()
    res.set_cookie(SESSION_COOKIE,token,httponly=True,samesite='lax',max_age=settings.session_ttl_minutes*60)
    return res

def callback():
    return settings.app_base_url.rstrip('/')+'/connect/buffer/callback'
@router.get('/connect')
def guide(request:Request,db:Session=Depends(get_db)):
    rows=db.scalar(select(func.count(SteamMetric.id)))
    return templates.TemplateResponse('connect.html',context(request,db,callback=callback(),visits_imported=rows,flag=request.query_params.get('status','')))

@router.post('/connect/buffer')
def begin(request:Request,csrf_token:str=Form(...),client_id:str=Form(default='')):
    _guard_csrf(request,csrf_token)
    cid=(settings.buffer_client_id or client_id).strip()
    if not re.fullmatch(r'[\w.-]{4,180}',cid,re.ASCII):return _redirect('/connect?status=id')
    verifier=secrets.token_urlsafe(60)
    state=secrets.token_urlsafe(32)
    challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('=')
    disconnect(request)
    with _lock:
        for k in list(_pending):
            if time.time()>_pending[k][0]:_pending.pop(k,None)
        _pending[csrf_for(request)]=(time.time()+600,state,cid,verifier)
    return _redirect('https://auth.buffer.com/auth?'+urlencode(dict(client_id=cid,redirect_uri=callback(),response_type='code',
            scope='account:read posts:read posts:write assets:write',state=state,code_challenge=challenge,code_challenge_method='S256',prompt='consent')))

def gql(token,query,variables=None):
    res=httpx.post('https://api.buffer.com',headers={'Authorization':'Bearer '+token},
        json=dict(query=query,variables=variables or {}),timeout=30)
    res.raise_for_status()
    data=res.json()
    if data.get('errors'):raise ValueError('Buffer error')
    return data['data']

@router.get('/connect/buffer/callback')
def finish(request:Request,code:str='',state:str=''):
    key=csrf_for(request)
    with _lock:
        item=_pending.get(key)
        if not item or item[0]<time.time() or not hmac.compare_digest(item[1].encode(),state.encode()):
            return _redirect('/connect?status=expired')
        _pending.pop(key)
    if not code:return _redirect('/connect?status=cancel')
    try:
        r=httpx.post('https://auth.buffer.com/token',data=dict(grant_type='authorization_code',
            client_id=item[2],code=code,redirect_uri=callback(),code_verifier=item[3]),timeout=30)
        r.raise_for_status()
        credentials=r.json()
        token=credentials['access_token']
        orgs=gql(token,'{ account { organizations { id name } } }')['account']['organizations']
        channels=[]
        for org in orgs:
            if not re.fullmatch(r'[\w-]+',org['id']):continue
            rows=gql(token,'{ channels(input: {organizationId:"'+org['id']+'"}) { id name service } }')['channels']
            for row in rows:
                row.update(org=org['id'],label=org['name'],platform={'twitter':'x','x':'x','youtube':'youtube_shorts','tiktok':'tiktok'}.get(row['service'].lower(),''))
                channels.append(row)
        with _lock:
            _sessions[key]=dict(token=token,channels=channels,until=time.time()+min(3600,int(credentials.get('expires_in',3600))))
        return _redirect('/connect?status='+('ok' if channels else 'empty'))
    except (httpx.HTTPError,ValueError,TypeError,KeyError,AttributeError):
        return _redirect('/connect?status=error')

@router.post('/connect/remove')
def remove(request:Request,csrf_token:str=Form(...)):
    _guard_csrf(request,csrf_token)
    disconnect(request)
    return _redirect('/connect?status=removed')

def send_draft(token,ch,post,path):
    if not path.is_file() or not 0<path.stat().st_size<=100*1024**2:raise ValueError('Check file size')
    enc=lambda value:base64.b64encode(value.encode()).decode()
    headers={'Authorization':'Bearer '+token,'Tus-Resumable':'1.0.0',
        'Upload-Metadata':'filename '+enc('clip.mp4')+',organizationId '+enc(ch['org']),
        'Upload-Length':str(path.stat().st_size),'Content-Length':str(path.stat().st_size),
        'Content-Type':'application/offset+octet-stream'}
    with path.open('rb') as stream:
        r=httpx.post('https://uploads.buffer.com/uploads',content=stream,headers=headers,timeout=180)
    r.raise_for_status()
    asset=r.json()
    if r.status_code!=201 or asset.get('status')!='ready':raise ValueError('Media not ready')
    inp=dict(channelId=ch['id'],text=post.variant_text,mode='addToQueue',schedulingType='automatic',
             saveToDraft=True,assets=[dict(video=dict(id=asset['id']))])
    if post.platform=='youtube_shorts':
        inp.update(metadata=dict(youtube=dict(title=post.title[:100],type='short',categoryId='20')))
    node=gql(token,'mutation Draft($input:CreatePostInput!){createPost(input:$input){... on PostActionSuccess{post{id status}} ... on MutationError{message}}}',{'input':inp})['createPost']['post']
    if node['status'].lower()!='draft':raise ValueError('Check Buffer')
    return node['id']

@router.post('/connect/draft/{post_id}')
def draft(request:Request,post_id:int,csrf_token:str=Form(...),channel:str=Form(...),revision:str=Form(...),
          confirm:str=Form(''),db:Session=Depends(get_db)):
    _guard_csrf(request,csrf_token)
    post=db.get(Post,post_id)
    if not post or post.platform not in ('x','youtube_shorts'):raise HTTPException(404)
    pack=db.get(ContentPack,post.pack_id)
    session=connection(request)
    ch=next((c for c in session.get('channels',[]) if c['id']==channel and c['platform']==post.platform),None)
    back='/workbench/'+str(pack.id)+'?draft='
    path=resolve_media_path(post.video_path)
    if (not ch or not path or confirm!='yes' or not path.is_file() or is_paused(db) or release_blocker(pack)
        or settings.mock_mode or settings.showcase or settings.emergency_pause or release_preview(db,pack)[1]!=revision):
        return _redirect(back+'blocked')
    key='draft:'+hashlib.sha256((channel+revision+str(post_id)+sha256_file(path)).encode()).hexdigest()
    with _lock:
        if get_state(db,key):return _redirect(back+'exists')
        set_state(db,key,'pending')
        db.commit()
    try:
        ident=send_draft(session['token'],ch,post,path)
        set_state(db,key,ident)
        audit(db,'desktop','buffer_draft','post',post_id,{'draft':ident})
        db.commit()
        return _redirect(back+'ok')
    except (httpx.HTTPError,ValueError,TypeError,KeyError,OSError,AttributeError):
        return _redirect(back+'unknown')
