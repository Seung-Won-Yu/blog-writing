"""Prepare two replacement articles and two bounded amendment recipes for UI review."""
from __future__ import annotations

import argparse
from html import escape
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from blog_pipeline.publishing.preview_server import make_handler
from reports.render_content_revisions_20261130 import fragment, ad_for

QA = Path('/tmp/blog-adsense-2026-11-30/value-review')


def note(post_id, heading, paragraphs, links):
    return (f'<aside id="value-review-{post_id}-20261130" style="margin:24px 0;padding:20px;'
            'border-left:3px solid #2c7357;background:#eff5f1;color:#202923;line-height:1.8">'
            f'<h2>{escape(heading)}</h2>'
            + ''.join(f'<p>{escape(p)}</p>' for p in paragraphs)
            + '<p>' + ' · '.join(f'<a href="{escape(u)}">{escape(t)}</a>' for t, u in links)
            + '</p></aside>')


def recipes():
    return {
        '191': {
            'title': 'GPT-5.6 가격 인하 기록: 7월 발표와 현재 요금 구분하기',
            'note': note(191, '2026. 11. 30 — 이 글의 가격을 읽는 기준', [
                '이 글은 2026년 7월 30일 발표를 설명한 8월 5일 기록이다. 아래 단가와 가격 유지라는 표현은 당시 기준이며 현재 요금·프로모션·모델 지원을 안내하는 표가 아니다.',
                '현재 공식 출시 페이지에는 이후의 가격 변경 주석과 후속 모델 안내가 있다. 지금의 비용은 적용 플랜·서비스·실제 사용량으로 확인한다. Chat·Work·Codex의 크레딧과 API의 달러 요금을 같은 단위로 섞지 않는다.'], [
                    ['공식 GPT-5.6 발표의 갱신 내용', 'https://openai.com/index/gpt-5-6/'],
                    ['현재 플랜별 크레딧 요금표', 'https://help.openai.com/en/articles/11481834-chatgpt-rate-card-business-enterpriseedu-credit-based-pricing'],
                    ['재시도까지 합치는 비용 기록표와 도구', 'https://won0322.tistory.com/118']]),
            'literal_replacements': [
                ['OpenAI의 현재 발표 기준으로', 'OpenAI의 2026년 7월 30일 발표 기준으로', 1],
                ['공식 모델 문서는 Sol의 입력', '발표 당시 연결한 모델 문서는 Sol의 입력', 1]
            ],
            'paragraph_replacements': []
        },
        '206': {
            'title': 'AI 에이전트 스킬 비교: 읽기 전용 첫 응답에서 확인한 차이',
            'note': note(206, '2026. 11. 30 — 관측 결과와 해석 범위 보완', [
                '세 실행에는 읽기 전용 환경과 첫 응답만 작성하라는 제약이 공통으로 적용됐다. 따라서 git diff가 비어 있다는 사실로 스킬이 구현을 억제했다고 결론 내릴 수 없다.',
                '이 기록에서 비교한 것은 한 과제의 첫 응답에 나타난 질문과 승인 안내의 형태다. 스킬이 없는 기준 응답, 완성 코드의 정확도, 팀 생산성·비용·안전성의 우열은 측정하지 않았다.'], [
                    ['첫 응답 비교의 제약과 대조군 확인표', 'https://seung-won-yu.github.io/blog-writing/examples/2026-11-30/skills-readonly-review.md']]),
            'literal_replacements': [],
            'paragraph_replacements': [
                ['AI 코딩 에이전트가 빨리 실패하는 장면은 대개 비슷하다.',
                 '취소 주문을 합계에서 빼 달라는 요구에는 취소 상태의 문자열과 환불 처리 같은 빈칸이 남을 수 있다. 이 기록은 같은 작은 Python 과제와 읽기 전용·첫 응답 제약 아래 Superpowers, mattpocock/skills, Karpathy Guidelines를 읽은 응답의 질문 형태를 비교했다. 세 응답의 차이는 관측했지만 스킬 때문에 코딩을 멈췄는지나 개발 품질이 좋아졌는지를 검증한 실험은 아니다.'],
                ['세 실행은 같은 gpt-5.6-terra medium, 읽기 전용 sandbox, 임시 세션에서 수행했다.',
                 '당시 기록에 따르면 세 실행은 같은 gpt-5.6-terra medium, 읽기 전용 sandbox, 임시 세션에서 수행했다. 스킬 파일과 과제를 읽고 첫 응답 뒤 종료했으며 세 경우 모두 git diff가 비어 있었다. 파일 쓰기가 제한된 조건이므로 이 무변경을 스킬의 효과로 해석하지 않는다. 비교할 수 있는 관측은 응답에서 어떤 미정 조건을 질문했는지다.']
            ]
        }
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--serve', action='store_true')
    args = parser.parse_args()
    QA.mkdir(parents=True, exist_ok=True)
    allowed = {}
    data = json.loads((ROOT / 'reports/content-value-review-2026-11-30.json').read_text())
    for post in data['posts']:
        body = fragment(post).replace('sw-revision-20261130', 'sw-value-revision-20261130')
        # The current /195 editor contains no inline revenue figure. Do not
        # inherit one from a different article exported under the same date.
        if post.get('preserve_inline_ad') is False:
            body = body.replace(ad_for(post), '')
        body = body.replace('</style>', '#article-view .sw-value-revision-20261130 pre,'
                            '#article-view .sw-value-revision-20261130 pre code{color:#202923!important}</style>', 1)
        target = ROOT / f'reports/tistory-{post["id"]}-value-review-2026-11-30.html'
        target.write_text(body)
        source = QA / f'{post["id"]}-source.html'
        source.write_text('<!doctype html><meta charset="utf-8"><meta name="robots" content="noindex,nofollow"><title>수정 본문 원문</title><pre>' + escape(body) + '</pre>')
        allowed[f'/{post["id"]}-source.html'] = source.resolve()
        preview = QA / f'{post["id"]}.html'
        preview.write_text('<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow"><title>' + escape(post['title']) + '</title><body style="padding:20px;margin:0"><h1 style="font:700 28px/1.4 sans-serif;max-width:860px;margin:0 auto 32px">' + escape(post['title']) + '</h1>' + body.replace(ad_for(post), '<div style="border:1px dashed #647168;padding:16px;margin:24px 0">기존 본문 중간 광고 위치</div>') + '</body></html>')
        allowed[f'/{post["id"]}.html'] = preview.resolve()
        print('prepared', post['id'], flush=True)
    recipe = recipes()
    (ROOT / 'reports/content-value-review-recipes-2026-11-30.json').write_text(json.dumps(recipe, ensure_ascii=False, indent=2) + '\n')
    target = QA / 'recipes.html'
    target.write_text('<!doctype html><meta charset="utf-8"><meta name="robots" content="noindex,nofollow"><title>수정 범위와 원문 대조 규칙</title><pre>' + escape(json.dumps(recipe, ensure_ascii=False)) + '</pre>')
    allowed['/recipes.html'] = target.resolve()
    if args.serve:
        server = ThreadingHTTPServer(('127.0.0.1', 0), make_handler(allowed))
        print(f'Preview ready: http://127.0.0.1:{server.server_address[1]}/118.html', flush=True)
        server.serve_forever()


if __name__ == '__main__':
    main()
