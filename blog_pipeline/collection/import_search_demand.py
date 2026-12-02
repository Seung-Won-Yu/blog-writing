"""Archive an actual Search Console comparison export without joining page totals."""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import io
import json
from pathlib import Path
from zipfile import ZipFile
from zoneinfo import ZoneInfo

from .search_demand import (ROOT, PROPERTY, observed_queries, private_snapshot_path,
                            snapshot_digest, receipt_queries)


def snapshot_from_export(path, *, observed_at, current_start, current_end,
                         previous_start, previous_end):
    """Column positions matter: comparison exports repeat their header names."""
    path = Path(path)
    with ZipFile(path) as archive:
        names = [n for n in ('검색어 수.csv', 'Queries.csv') if n in archive.namelist()]
        if len(names) != 1:
            raise ValueError('Expected one Search Console query CSV')
        info = archive.getinfo(names[0])
        if info.file_size > 5_000_000:
            raise ValueError('Query export is too large')
        rows = list(csv.reader(io.StringIO(archive.read(info).decode('utf-8-sig'))))
    if not rows or rows[0][:5] not in (
        ['인기 검색어', '지난 28일 클릭수', '지난 28일 클릭수', '지난 28일 노출', '지난 28일 노출'],
        ['Top queries', 'Last 28 days Clicks', 'Previous 28 days Clicks',
         'Last 28 days Impressions', 'Previous 28 days Impressions'],
    ):
        raise ValueError('Expected query comparison columns, not page totals')
    queries = []
    for row in rows[1:]:
        if len(row) != len(rows[0]):
            raise ValueError('Malformed query row')
        values = row[1:5]
        if any(not v.isascii() or not v.isdecimal() for v in values):
            raise ValueError('Expected integer query metrics')
        queries.append(dict(zip(
            ['query', 'current_clicks', 'previous_clicks', 'current_impressions', 'previous_impressions'],
            [row[0], *(int(v) for v in values)],
        )))
    snapshot = {
        'source': 'Google Search Console', 'property': PROPERTY,
        'metric_scope': 'query', 'search_type': 'web', 'observed_at': observed_at,
        'current_period': {'start': current_start, 'end': current_end},
        'previous_period': {'start': previous_start, 'end': previous_end},
        'observation_note': '실제 비교 화면에서 기간을 확인한 공식 CSV 전체 행. 페이지 합계와 연결하지 않음. 0노출 행은 보존하지만 선정에서 제외한다.',
        'export_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
        'export_query_rows': len(queries), 'queries': queries,
    }
    observed = dt.datetime.fromisoformat(observed_at.replace('Z', '+00:00'))
    observed_queries(snapshot, observed.astimezone(ZoneInfo('Asia/Seoul')).date())
    return snapshot


def archive_snapshot(snapshot, *, root=ROOT, activate=False):
    day = dt.datetime.fromisoformat(snapshot['observed_at'].replace('Z', '+00:00')).astimezone(ZoneInfo('Asia/Seoul')).date()
    reference = f'data/search_demand/{day}.json'
    target = private_snapshot_path(reference, root=root)
    serialized = json.dumps(snapshot, ensure_ascii=False, indent=2) + '\n'
    if target.exists() and target.read_text() != serialized:
        previous = json.loads(target.read_text())
        # Re-reading the very same export may reuse its original observation,
        # but cannot refresh its age or alter archived metrics.
        unchanged = {k: v for k, v in previous.items() if k != 'observed_at'} == {k: v for k, v in snapshot.items() if k != 'observed_at'}
        if not unchanged:
            raise ValueError('Existing observed archive is immutable; do not replace cited evidence')
        serialized = target.read_text()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(serialized)
    # Full query lists and numerical metrics must never enter the public repo.
    snapshot = json.loads(serialized)
    receipt_path = Path(root) / reference
    if receipt_path.exists():
        receipt = json.loads(receipt_path.read_text())
        if receipt.get('private_snapshot_sha256') != snapshot_digest(snapshot):
            raise ValueError('Public evidence receipt does not match the local observation')
    else:
        receipt = {k: snapshot[k] for k in ('source', 'property', 'search_type', 'observed_at', 'current_period', 'previous_period')}
        receipt.update(metric_scope='selected_query_presence', private_snapshot_sha256=snapshot_digest(snapshot), queries=[])
        receipt_path.parent.mkdir(parents=True, exist_ok=True)
        receipt_path.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + '\n')
    if activate:
        plan_path = Path(root) / 'config/content_growth_trial.json'
        plan = json.loads(plan_path.read_text())
        plan['demand_snapshot'] = reference
        plan_path.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + '\n')
    return reference


def register_query(reference, query, *, root=ROOT):
    """Expose only a selected editorial phrase, after checking its local evidence."""
    raw = json.loads(private_snapshot_path(reference, root=root).read_text())
    day = dt.datetime.fromisoformat(raw['observed_at']).astimezone(ZoneInfo('Asia/Seoul')).date()
    if query not in {r['query'] for r in observed_queries(raw, day)}:
        raise ValueError('Selected phrase was not observed with positive impressions')
    path = Path(root) / reference
    receipt = json.loads(path.read_text())
    receipt_queries(receipt, day)
    if receipt['private_snapshot_sha256'] != snapshot_digest(raw):
        raise ValueError('Selected query receipt has different local evidence')
    if query not in {r['query'] for r in receipt['queries']}:
        receipt['queries'].append({'query': query, 'observed': True})
        path.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + '\n')
    return reference


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--export', type=Path)
    mode.add_argument('--register-query')
    parser.add_argument('--snapshot')
    parser.add_argument('--observed-at', default=dt.datetime.now(ZoneInfo('Asia/Seoul')).isoformat())
    for key in ('current-start', 'current-end', 'previous-start', 'previous-end'):
        parser.add_argument('--' + key)
    parser.add_argument('--activate', action='store_true')
    args = parser.parse_args(argv)
    if args.register_query:
        if not args.snapshot:
            parser.error('--register-query requires --snapshot')
        register_query(args.snapshot, args.register_query)
        print(json.dumps({'snapshot': args.snapshot, 'registered': True, 'raw_metrics_exported': False}))
        return 0
    if not all(getattr(args, key.replace('-', '_')) for key in ('current-start', 'current-end', 'previous-start', 'previous-end')):
        parser.error('--export requires the actual four comparison dates')
    values = vars(args).copy()
    values.pop('register_query'); values.pop('snapshot')
    path, activate = values.pop('export'), values.pop('activate')
    snapshot = snapshot_from_export(path, **values)
    reference = archive_snapshot(snapshot, activate=activate)
    print(json.dumps({'snapshot': reference, 'archived_rows': len(snapshot['queries']),
                      'usable_queries': len(observed_queries(snapshot, dt.datetime.fromisoformat(snapshot['observed_at']).astimezone(ZoneInfo('Asia/Seoul')).date())),
                      'activated': activate}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
