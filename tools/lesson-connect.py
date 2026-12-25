"""Render the real connection form offline using a fictional callback address."""
import sys
from types import SimpleNamespace as Obj
from pathlib import Path
from jinja2 import Environment, FileSystemLoader, select_autoescape

app = Path(__file__).resolve().parents[1] / 'assets/studio/app'
env = Environment(loader=FileSystemLoader(app/'templates'), autoescape=select_autoescape())
markup = env.get_template('connect.html').render(
    lang='zh', T=lambda zh,en:zh, request=Obj(url=Obj(path='/connect')),
    settings=Obj(game_name='Ember Coast',steam_app_id='000000',buffer_client_id='',n8n_port=15678,showcase=False),
    callback='http://127.0.0.1:18760/connect/buffer/callback', visits_imported=0
)
body = markup[markup.index('<body>'):]
out = '<!doctype html><meta charset="utf-8"><style>'+(app/'static/app.css').read_text(encoding='utf8')+'</style>'+body
(Path(sys.argv[1])/'connect.html').write_bytes(out.encode('utf8'))
