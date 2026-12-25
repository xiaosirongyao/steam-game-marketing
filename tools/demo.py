"""Build a single offline demo directly from the shipping templates. No customer data."""
from types import SimpleNamespace as Obj
import base64, json, re, random
from pathlib import Path
from datetime import date,timedelta
from jinja2 import Environment,FileSystemLoader,select_autoescape
ROOT=Path(__file__).resolve().parents[1]
APP=ROOT/'assets/studio/app'
env=Environment(loader=FileSystemLoader(APP/'templates'),autoescape=select_autoescape())
env.filters['media_url']=lambda _: '#preview'
def vista(j):
    rand=random.Random(j*113)
    sky,light,far,near,ink=[('#473878','#ffab82','#925388','#463665','#1b2040'),('#123952','#71ecdd','#217e8b','#1a596f','#12233b'),('#915265','#ffdd9c','#e08460','#a54255','#311e39')][j%3]
    parts=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 450"><defs><linearGradient id="s" x2="0" y2="1"><stop stop-color="{sky}"/><stop offset=".68" stop-color="{light}"/><stop offset="1" stop-color="{near}"/></linearGradient></defs><rect width="800" height="450" fill="url(#s)"/>']
    for i in range(50):
        parts.append(f'<circle fill="#fff6d2" opacity=".72" cx="{rand.randrange(800)}" cy="{rand.randrange(175)}" r="{rand.choice([1,1,1.6])}"/>')
    parts.append('<circle fill="#ffedc1" cx="445" cy="173" r="86"/>')
    for i,c in enumerate((far,near)):
        y=223+i*65
        points=' '.join(f'{x},{y+rand.randrange(-80,35)}' for x in range(0,851,50))
        parts.append(f'<polygon fill="{c}" points="0,310 {points} 850,310"/>')
    for i in range(66):
        x=rand.randrange(800)
        parts.append(f'<rect fill="{light}" opacity=".52" x="{x}" y="{rand.randrange(310,450)}" width="{rand.randrange(6,66)}" height="2"/>')
    for i in range(38):
        x=rand.choice([rand.randrange(200),rand.randrange(635,820)])
        y=335+int(abs(x-400)/5)
        h=rand.randrange(70,210)
        parts.append(f'<path fill="{ink}" d="M{x} {y-h}l-28 {h}h56z M{x} {y-h}l-25 {h*.64}h50z"/>')
    parts.append(f'<path fill="{ink}" d="M0 321L120 338 209 397 315 355 422 344 467 370 440 392 560 435 708 336 800 305V450H0Z"/><path fill="{ink}" d="M378 350l14-50h15l15 45-19-1-3-11-5 17Z"/><circle cx="400" cy="292" r="11" fill="{ink}"/><path fill="#fd6255" d="M409 301l-6 11-36 4-37-8-30 4 35-14 37 8Z"/><path d="M478 150l16 6 14-11 M509 134l9 4 10-8" fill="none" stroke="{ink}" stroke-width="3"/></svg>')
    return 'data:image/svg+xml;base64,'+base64.b64encode(''.join(parts).encode()).decode()
art=[vista(i) for i in range(3)]
settings=Obj(game_name='Ember Coast',steam_app_id='000000',showcase=True,game_store_url='https://store.steampowered.com/app/000000/',mock_mode=False,buffer_client_id='',n8n_port=15678,game_tagline='Explore the islands before nightfall.',database_url='sqlite:',outputs_path='data/outputs')
labels={'x':'X / Twitter','youtube_shorts':'YouTube Shorts','tiktok':'TikTok'}
assets=[Obj(id=i+1,filename=n,kind='video',duration=duration,status='analyzed') for i,(n,duration) in enumerate([('sunset-crossing.mp4',92),('tidepool-run.mov',65),('cliffside-trail.mp4',128)])]
packs=[Obj(id=i+1,title=n,asset=assets[i],status=['pending_review','pending_review','approved'][i],platform_variants={},ai_provider='ollama',demo_thumb='ART'+str(i)+'HERE',created_at=date(2026,9,21-i)) for i,n in enumerate(['The last ferry at sunset','Escape the rising tide','A trail through the cliffs'])]
assets.append(Obj(id=4,filename='island-sunset.png',kind='image',duration=None,status='analyzed'))
packs.append(Obj(id=4,title='One sunset, a hundred islands',asset=assets[-1],status='pending_review',platform_variants={},ai_provider='ollama',demo_thumb='ART0HERE',created_at=date(2026,9,21)))
hooks=[
    ('One last crossing before the sun goes down.', 'Find your way between the islands before nightfall.', 'Would you wait for the last ferry?'),
    ('The tide is rising. So is your heart rate.', 'Race the tide to the last safe island.', 'How far can you run before the sea catches you?'),
    ('A narrow trail. A coast full of secrets.', 'Follow the cliff path to a hidden cove.', 'Would you take the shortcut along the cliffs?'),
    ('A scarf in the wind, a sunset over the islands. Where would you go next?', 'Catch the last light over a hundred islands.', 'Pick an island before the sun goes down. Which one?'),
]
def posts_for(p):
    return [Obj(id=i+1,title=p.title,pack_id=p.id,platform=k,video_path="sample.mp4",status='pending_approval',tracking_url=settings.game_store_url+f'?utm_source={k}&utm_content=pack{p.id}_{k}',variant_text=phrase+' Explore Ember Coast on Steam. #IndieGame') for i,(k,phrase) in enumerate(zip(labels,hooks[p.id-1]))]
examples={p.id:dict(title=p.title,thumb=int(p.demo_thumb[3]),posts={q.platform:[q.variant_text,q.tracking_url] for q in posts_for(p)}) for p in packs}
def metrics(n):
    end=date(2026,9,21)
    counts=[120,201,162,320,272,384,331,250,412,297,343,482,358,437]
    counts=([i%240+85 for i in range(90)]+counts)[-n:]
    visits=sum(counts)
    tracked=int(visits*.58)
    wl=int(tracked*.103)
    ratios=[.49,.32,.19]
    def split(total):
        a,b=[int(total*r) for r in ratios[:2]]
        return [a,b,total-a-b]
    by=[Obj(key=k,wishlists=split(wl)[i],visits=split(visits)[i],impressions=split(visits*46)[i],clicks=split(int(visits*1.28))[i],spend=[72,35,0][i],purchases=split(wl//6)[i],has_steam=True,has_social=True) for i,k in enumerate(['youtube_shorts','tiktok','x'])]
    daily=[dict(visits=x,date=str(end-timedelta(days=n-1-i))) for i,x in enumerate(counts)]
    d=Obj(visits=visits,tracked_visits=tracked,wishlists=wl,tracked_rate=round(wl/tracked*100,2))
    content=[Obj(pack_id=p.id,title=p.title,wishlists=by[i].wishlists,utm_content=f'pack{p.id}_{by[i].key}') for i,p in enumerate(packs[:3])]
    return dict(days=n,max_wl=by[0].wishlists,max_visits=max(counts),summary=Obj(totals=d,by_source=by,platform_labels=labels,period=Obj(start=daily[0]['date'],end=str(end)),content_attribution=content,daily=daily))
pages={}
for lang in ['en','zh']:
    def page(path,t,**kw):
        html=env.get_template(t+'.html').render(lang=lang,T=lambda a,b:b if lang=='en' else a,request=Obj(url=Obj(path=path),query_params={}),settings=settings,mode='ollama',ffmpeg_ok=True,**kw)
        html=html[html.index('<aside>'):html.index('</body>')]
        html=re.sub(r'\s+',' ',html)
        html=html.replace(' required','').replace('type="file"','type="button" value="'+('Select sample' if lang=='en' else '选择示例')+'"')
        pages[lang+path]=html
    page('/','workbench',sources=assets[:3],packs=packs)
    page('/assets','assets',assets=assets)
    for p in packs:
        page('/workbench/'+str(p.id),'workbench_review',pack=p,channels=[Obj(id=k,label='DEMO',platform=k,name='Ember Coast') for k in ['x','youtube_shorts']],cuts={'横版':'v','竖版':'p'},labels=labels,rows=[dict(post=q,eligible=True,mode='export') for q in posts_for(p)])
        page('/assets/'+str(p.id),'asset_detail',asset=p.asset,packs=[p],artifacts=[Obj(kind=k,path=f,platform=v) for k,f,v in [('cover','poster.jpg','16:9'),('cut','portrait.mp4','9:16'),('captions','captions.srt','EN')]])
    for days in [7,14,28,90]:page('/analytics?days='+str(days),'analytics',**metrics(days))
    page('/connect','connect',callback='http://127.0.0.1:18760/connect/buffer/callback')
    page('/tracking','tracking',platform='x')
    page('/feedback','feedback',feedback=[Obj(category='Feedback',message='The tide sequence looks great. Is there a demo?',status='open')])
    page('/posts','posts',posts=sum([posts_for(p) for p in packs],[]))
    page('/settings','settings',ai_config=Obj(vision_model='qwen2.5vl:3b',max_frames=3),vision_capability=Obj(vision=True))
html="""<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; script-src 'unsafe-inline'; style-src 'unsafe-inline'; form-action 'none'; base-uri 'none'"><link rel="icon" type="image/svg+xml" href="data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%2040%2040%22%3E%3Crect%20width%3D%2240%22%20height%3D%2240%22%20rx%3D%2210%22%20fill%3D%22%236851ec%22%2F%3E%3Cpath%20fill%3D%22%23fff%22%20d%3D%22M7%207h26v26H7zm3%203v20l20-20z%22%20fill-rule%3D%22evenodd%22%2F%3E%3C%2Fsvg%3E"><title>Launchroom · Demo</title><style>"""+(APP/'static/app.css').read_text(encoding='utf8')+"""
"""+(ROOT/'tools/demo.css').read_text(encoding='utf8')+"""
dialog{width:min(92%,510px);padding:27px;border:0;border-radius:18px;color:inherit}dialog::backdrop{background:#10122a80}dialog button{margin-top:18px}dialog p{margin-top:10px}.demo{cursor:pointer}.row input[type=button]{cursor:pointer}
</style></head><body><div id="screen"></div><dialog id="install-help"></dialog><dialog id="box"><h2></h2><p></p><button class="primary"></button></dialog><script>
const pages="""+json.dumps(pages,ensure_ascii=False)+''',art='''+json.dumps(art)+''',examples='''+json.dumps(examples,ensure_ascii=False)+''';
'''+(ROOT/'tools/tour.js').read_text(encoding='utf8')+'\n'+(ROOT/'tools/demo.js').read_text(encoding='utf8')+'</script></body></html>'
(ROOT/'demo.html').write_bytes(html.encode('utf8'))
(ROOT/'docs').mkdir(exist_ok=True)
(ROOT/'docs/index.html').write_bytes(html.encode('utf8'))
