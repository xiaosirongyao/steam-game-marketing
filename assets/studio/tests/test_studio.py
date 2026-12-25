import re, time, hashlib
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import pytest
from app.config import settings
from app.models import Asset, ContentPack, Post
from app.routers import connect
from app.services.steam_import import import_csv_bytes
from app.services.analytics import analytics_summary
from app.utils import utcnow

def test_report_columns(db,monkeypatch):
    monkeypatch.setattr(settings,'desktop_auth',True)
    raw=f'date,total visits,tracked visits,wishlists\n{utcnow().date()},120,40,8'.encode()
    with pytest.raises(ValueError,match='AppID'):
        import_csv_bytes(db,raw,'utm_543210_daily.csv')
    for _ in range(2): import_csv_bytes(db,raw,'utm_123456_daily.csv')
    t=analytics_summary(db)['totals']
    assert t['visits']==120 and t['tracked_visits']==40 and t['tracked_rate']==20
    import_csv_bytes(db,raw.replace(b'tracked visits',b'not_collected'))
    assert analytics_summary(db)['totals']['tracked_rate'] is None

def test_once_and_expiry(client,monkeypatch):
    monkeypatch.setattr(settings,'desktop_auth',True)
    path=settings.data_path/'.ticket'
    path.write_text(hashlib.sha256(b'test').hexdigest())
    import os
    old=time.time()-180
    os.utime(path,(old,old))
    assert 'expired' in str(client.post('/login/ticket',data={'ticket':'test'}).url)
    path.write_text(hashlib.sha256(b'test').hexdigest())
    assert 'Steamworks' in client.post('/login/ticket',data={'ticket':'test'}).text
    assert not path.exists()
    assert client.post('/login/ticket',data={'ticket':'test'},follow_redirects=False).headers['location'].endswith('expired=1')
    for lang in ['en','zh']:
        client.cookies.set('studio_lang',lang)
        for url in ['/','/assets','/analytics','/settings','/feedback','/posts','/tracking','/connect']:
            assert f'lang="{lang}"' in client.get(url).text

def test_buffer_consent_and_draft_only(client,db,monkeypatch):
    monkeypatch.setattr(settings,'mock_mode',False)
    monkeypatch.setattr(settings,'x_mode','export')
    client.post('/login',data=dict(username=settings.admin_username,password=settings.admin_password))
    csrf=re.search('name="csrf_token" value="([^"]+)"',client.get('/connect').text)[1]
    calls=[]
    def fake(url,**kw):
        calls.append(url)
        if url.endswith('/token'):
            assert kw['data']['code_verifier'] and 'client_secret' not in kw['data']
            result={'access_token':'fictional-token','expires_in':300}
        elif url.endswith('/uploads'):
            assert kw['content'].read()==b'example'
            result={'id':'example-id','status':'ready'}
        else:
            assert url=='https://api.buffer.com'
            query=kw['json']['query']
            if 'organizations' in query:
                result={'data':{'account':{'organizations':[{'id':'org','name':'Example'}]}}}
            elif 'channels' in query:
                result={'data':{'channels':[{'id':'ch','name':'Channel','service':'twitter'}]}}
            else:
                assert kw['json']['variables']['input']['saveToDraft'] is True
                result={'data':{'createPost':{'post':{'id':'post1','status':'draft'}}}}
        return SimpleNamespace(raise_for_status=lambda:None,status_code=201,json=lambda:result)
    monkeypatch.setattr(connect.httpx,'post',fake)
    flow=client.post('/connect/buffer',data={'csrf_token':csrf,'client_id':'public-id'},follow_redirects=False)
    url=urlsplit(flow.headers['location'])
    assert url.hostname=='auth.buffer.com'
    args=parse_qs(url.query)
    assert args['code_challenge_method']==['S256']
    callback='/connect/buffer/callback?code=demo&state='
    assert 'expired' in str(client.get(callback+'other').url) and not calls
    result=client.get(callback+args['state'][0])
    assert 'Channel' in result.text and 'fictional-token' not in result.text
    assert 'expired' in str(client.get(callback+args['state'][0]).url)
    asset=Asset(filename='record.mp4',rel_path='record.mp4',sha256='b'*64,kind='video',status='new')
    db.add(asset);db.flush()
    pack=ContentPack(asset_id=asset.id,title='Review',ai_provider='local',status='pending_review',dedupe_key='e'*64)
    db.add(pack);db.flush()
    path=settings.outputs_path/'demo.mp4'
    path.write_bytes(b'example')
    post=Post(pack_id=pack.id,platform='x',title='test',variant_text='Test',status='pending_approval',idempotency_key='one',video_path=str(path))
    db.add(post);db.commit()
    url=f'/connect/draft/{post.id}'
    data=dict(csrf_token=csrf,revision=connect.release_preview(db,pack)[1],channel='ch')
    assert 'blocked' in str(client.post(url,data=data).url)
    data['confirm']='yes'
    assert 'draft=ok' in str(client.post(url,data=data).url)
    assert 'draft=exists' in str(client.post(url,data=data).url)
    assert calls.count('https://uploads.buffer.com/uploads')==1
    assert 'removed' in str(client.post('/connect/remove',data={'csrf_token':csrf}).url)
    assert 'blocked' in str(client.post(url,data=data).url)
