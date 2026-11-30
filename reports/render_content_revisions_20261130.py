"""Render the three 2026-11-30 reviewed manual Tistory revisions."""
from __future__ import annotations
import argparse
from html import escape
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import sys
import re
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from blog_pipeline.publishing.preview_server import make_handler
from reports.render_content_revisions_20261027 import STYLE,paragraphs,ad_for
STYLE=STYLE.replace('sw-revision-20261027','sw-revision-20261130')
STYLE+='\n.sw-revision-20261130 pre,.sw-revision-20261130 pre code{color:#202923!important}\n'
QA=Path('/tmp/blog-adsense-2026-11-30/previews')

def fragment(post):
    parts=[f'<style>{STYLE}</style>',f'<article class="sw-revision-20261130" data-revision-post="{post["id"]}">','<p class="rev-date">2026. 11. 30 내용 확인·개정 · 원 발행일 유지</p>',f'<p class="rev-lead">{escape(post["lead"])}</p>']
    for index,s in enumerate(post['sections']):
        parts += [f'<section><h2>{escape(s["heading"])}</h2>',paragraphs(s['paragraphs'])]
        t=s.get('table')
        if t:
            parts+=['<div class="rev-table" tabindex="0" role="region" aria-label="'+escape(s['heading'])+'"><table><thead><tr>'+''.join('<th scope="col">'+escape(x)+'</th>' for x in t['headers'])+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+escape(x)+'</td>' for x in row)+'</tr>' for row in t['rows'])+'</tbody></table></div>']
        if s.get('prompt'):parts.append('<pre>'+escape(s['prompt'])+'</pre>')
        parts+=[paragraphs(s.get('paragraphs_after',[])),'</section>']
        if index==1:parts.append(ad_for(post))
    for heading,links in [('다시 쓸 자료',post.get('downloads',[])),('참고한 자료',post['references']),('이어서 읽기',post.get('related',[]))]:
        if links:parts+=['<section class="rev-refs"><h2>'+heading+'</h2><ul>'+''.join('<li><a href="'+escape(url)+'" rel="noopener">'+escape(title)+'</a></li>' for title,url in links)+'</ul></section>']
    return '\n'.join(parts+['</article>'])+'\n'

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--serve',action='store_true');args=parser.parse_args()
    posts=json.loads((ROOT/'reports/content-revisions-2026-11-30.json').read_text())['posts'];assert {x['id'] for x in posts}=={115,125,128}
    QA.mkdir(parents=True,exist_ok=True);allowed={}
    for p in posts:
        body=fragment(p);out=ROOT/f'reports/tistory-{p["id"]}-revision-2026-11-30.html';out.write_text(body)
        raw=QA/f'{p["id"]}-source.html';raw.write_text('<!doctype html><meta charset="utf-8"><meta name="robots" content="noindex,nofollow"><title>수정 본문 원문</title><pre>'+escape(body)+'</pre>');allowed[f'/{p["id"]}-source.html']=raw.resolve()
        preview=body.replace(ad_for(p),'<div style="padding:18px;border:1px dashed #8a9991;margin:28px 0">기존 본문 중간 광고 위치</div>')
        target=QA/f'{p["id"]}.html';target.write_text('<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow"><title>'+escape(p['title'])+'</title><body style="margin:0;padding:24px 20px"><h1 style="max-width:860px;margin:0 auto 32px;font:700 28px/1.4 sans-serif">'+escape(p['title'])+'</h1>'+preview+'</body></html>');allowed[f'/{p["id"]}.html']=target.resolve()
        print(p['id'],len(re.sub('<[^>]+>','',body)),'characters',flush=True)
    if args.serve:
        server=ThreadingHTTPServer(('127.0.0.1',0),make_handler(allowed));print(f'Preview ready: http://127.0.0.1:{server.server_address[1]}/115.html',flush=True);server.serve_forever()
if __name__=='__main__':main()
