"""Release a protected handoff only after its full public content matches."""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
import re
import unicodedata
from zoneinfo import ZoneInfo

from ..collection.search_demand import ROOT
from .export_tistory import render_post
from .public_article import fetch_article, parse_article, validate_url


def normalized(text):
    return re.sub(r'\s+', '', unicodedata.normalize('NFC', text))


def inspect_handoff(item, *, root=ROOT, fetcher=fetch_article):
    url = validate_url(item['page_url'])
    source_path = (Path(root) / item['source']).resolve()
    if (not source_path.is_relative_to(Path(root).resolve() / 'data')
            or source_path.suffix != '.json'):
        raise ValueError('Handoff source must be repository data JSON')
    source = json.loads(source_path.read_text())
    if source.get('draft_id') != item['draft_id']:
        raise ValueError('Handoff identity mismatch')
    html = render_post(item['draft_id'], source)
    expected = parse_article('<div class="contents_style">' + html + '</div>', url)
    public = fetcher(url)
    if public.get('status') != 'READ' or public.get('url') != url:
        raise ValueError('Public article was not read at the exact target URL')
    checks = {
        'full_text': normalized(expected['text']) == normalized(public['text']),
        'body_links': expected['body_links'] == public.get('body_links'),
        'body_images': expected['body_images'] == public.get('body_images'),
    }
    return {'draft_id': item['draft_id'], 'page_url': url,
            'status': 'MATCHED' if all(checks.values()) else 'PENDING',
            'checks': checks, 'observed_at': public['observed_at'],
            'source_sha256': hashlib.sha256(source_path.read_bytes()).hexdigest(),
            'publisher_text_sha256': hashlib.sha256(normalized(public['text']).encode()).hexdigest()}


def reconcile(plan, *, root=ROOT, fetcher=fetch_article, apply=False):
    results = []
    for item in plan.get('refresh_queue', []):
        if item.get('status') != 'ready_for_review':
            continue
        try:
            result = inspect_handoff(item, root=root, fetcher=fetcher)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            result = {'draft_id': item.get('draft_id'), 'page_url': item.get('page_url'),
                      'status': 'UNAVAILABLE', 'reason': str(exc)}
        if result['status'] == 'MATCHED' and apply:
            item['status'] = 'published'
            observed = dt.datetime.fromisoformat(result['observed_at'].replace('Z', '+00:00'))
            item['public_verified_on'] = observed.astimezone(ZoneInfo('Asia/Seoul')).date().isoformat()
            item['published_verification'] = {k: result[k] for k in
                ('observed_at', 'source_sha256', 'publisher_text_sha256', 'checks')}
        results.append(result)
    return {'applied': apply, 'matched': sum(r['status'] == 'MATCHED' for r in results),
            'pending': sum(r['status'] == 'PENDING' for r in results),
            'unavailable': sum(r['status'] == 'UNAVAILABLE' for r in results), 'results': results}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', type=Path, default=ROOT / 'config/content_growth_trial.json')
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--report', type=Path)
    args = parser.parse_args(argv)
    plan = json.loads(args.plan.read_text())
    result = reconcile(plan, apply=args.apply)
    if args.apply:
        args.plan.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + '\n')
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
