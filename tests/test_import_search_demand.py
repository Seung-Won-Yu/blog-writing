import csv
import io
import json
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile

from blog_pipeline.collection.import_search_demand import snapshot_from_export, archive_snapshot, register_query
from blog_pipeline.collection.search_demand import load_snapshot, private_snapshot_path, observed_queries, receipt_queries, public_privacy_reasons
from blog_pipeline.collection.search_demand import source_demand_reasons
from blog_pipeline.publishing.draft_identity import resolve_draft_identity
from unittest.mock import patch
import contextlib
import datetime as dt

HEADER = ['인기 검색어', '지난 28일 클릭수', '지난 28일 클릭수', '지난 28일 노출', '지난 28일 노출']
DATES = dict(observed_at='2026-12-02T09:40:00+09:00', current_start='2026-11-02', current_end='2026-11-29', previous_start='2026-10-05', previous_end='2026-11-01')


class ImportDemandTests(unittest.TestCase):
    def test_public_plan_keeps_editorial_tasks_but_excludes_performance_metrics(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            plan = root / 'config/content_growth_trial.json'
            plan.parent.mkdir()
            task = {'priority': 1, 'title': 'Example'}
            plan.write_text(json.dumps({'refresh_queue': [task]}))
            self.assertEqual(public_privacy_reasons(root=root), [])
            for data in ({'baseline': {'current_ctr_percent': 1}},
                         {'refresh_queue': [task, {'previous_clicks': 0}]}):
                plan.write_text(json.dumps(data))
                self.assertEqual(public_privacy_reasons(root=root), [
                    f'private_search_data_in_public_plan:{plan.name}'
                ])

    def test_public_snapshots_include_no_raw_metrics_even_for_older_dates(self):
        self.assertEqual(public_privacy_reasons(), [])
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            path = root / 'data/search_demand/2026-10-28.json'
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps({'metric_scope': 'query', 'queries': []}))
            self.assertEqual(public_privacy_reasons(root=root), [
                f'private_search_data_in_public_snapshot:{path.name}'
            ])

    def test_public_ci_validates_selected_evidence_without_the_private_cache(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            raw = snapshot_from_export(self.export(folder, [HEADER, ['기술 질문', '1', '0', '3', '0']]), **DATES)
            ref = archive_snapshot(raw, root=root)
            evidence = {'snapshot': ref, 'query': '기술 질문', 'relation': 'same_intent',
                        'existing_page_urls': [], 'intent_gap': '공개 본문을 직접 대조해 기존에 답하지 못한 구체적인 실행 공백을 확인했다.'}
            source = {'editorial': {'search_demand': evidence}}
            identity = resolve_draft_identity('2026-12-02')
            self.assertEqual(source_demand_reasons(source, identity, root=root), ['quality_observed_search_demand'])
            register_query(ref, '기술 질문', root=root)
            self.assertEqual(source_demand_reasons(source, identity, root=root), [])
            private_snapshot_path(ref, root=root).unlink()
            self.assertEqual(source_demand_reasons(source, identity, root=root), [])
            evidence['query'] = '만들어 낸 질문'
            self.assertEqual(source_demand_reasons(source, identity, root=root), ['quality_observed_search_demand'])

    def test_sync_cli_rejects_raw_query_tables_before_any_git_or_network_call(self):
        from blog_pipeline.publishing.repository_sync import main
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); p = root / 'data/search_demand/2026-12-02.json'
            p.parent.mkdir(parents=True); p.write_text(json.dumps({'metric_scope': 'query'}))
            with patch('blog_pipeline.publishing.repository_sync.Path.cwd', return_value=root), patch('blog_pipeline.publishing.repository_sync._run_git_push') as git, contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(['push']), 1)
                git.assert_not_called()

    def test_raw_metrics_stay_local_and_only_selected_presence_is_public(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            raw = snapshot_from_export(self.export(folder, [HEADER, ['기술 질문', '1', '0', '3', '0'], ['공개하지 않을 검색', '2', '0', '8', '0']]), **DATES)
            ref = archive_snapshot(raw, root=root)
            public = json.loads((root / ref).read_text())
            self.assertEqual(public['queries'], [])
            self.assertEqual(json.loads(private_snapshot_path(ref, root=root).read_text()), raw)
            self.assertEqual(load_snapshot(ref, root=root), raw)
            register_query(ref, '기술 질문', root=root)
            public = json.loads((root / ref).read_text())
            self.assertEqual(receipt_queries(public, dt.date(2026, 12, 2)), [{'query': '기술 질문', 'observed': True}])
            self.assertNotIn('current_clicks', json.dumps(public))
            self.assertNotIn('공개하지 않을 검색', json.dumps(public, ensure_ascii=False))
            # CI can validate selected presence, but cannot exhaust a partial receipt as a full table.
            with self.assertRaises(ValueError): observed_queries(public, dt.date(2026, 12, 2))
            with self.assertRaises(ValueError): register_query(ref, '만들어 낸 질문', root=root)
            self.assertEqual(public_privacy_reasons(root=root), [])
            public['queries'][0]['current_clicks'] = 1
            (root / ref).write_text(json.dumps(public))
            self.assertTrue(public_privacy_reasons(root=root))

    def test_tampered_local_observation_does_not_match_the_receipt(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            raw = snapshot_from_export(self.export(folder, [HEADER, ['질문', '1', '0', '3', '0']]), **DATES)
            ref = archive_snapshot(raw, root=root)
            raw['queries'][0]['current_impressions'] = 4
            private_snapshot_path(ref, root=root).write_text(json.dumps(raw))
            with self.assertRaises(ValueError): load_snapshot(ref, root=root)

    def export(self, folder, rows, name='검색어 수.csv'):
        stream = io.StringIO(); csv.writer(stream).writerows(rows)
        path = Path(folder) / 'export.zip'
        with ZipFile(path, 'w') as z: z.writestr(name, stream.getvalue())
        return path

    def test_repeated_headers_keep_current_and_previous_values_separate(self):
        with tempfile.TemporaryDirectory() as folder:
            path = self.export(folder, [HEADER, ['실제 검색', '2', '9', '30', '80']])
            result = snapshot_from_export(path, **DATES)
            self.assertEqual(result['queries'][0], dict(query='실제 검색', current_clicks=2, previous_clicks=9, current_impressions=30, previous_impressions=80))

    def test_page_export_and_malformed_metrics_are_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            for rows in ([['인기 페이지', *HEADER[1:]], ['url', '2', '1', '3', '4']], [HEADER, ['질문', '2', '1', '-1', '4']], [HEADER, ['질문', '2', '1', '3']]):
                with self.subTest(rows=rows), self.assertRaises(ValueError):
                    snapshot_from_export(self.export(folder, rows), **DATES)

    def test_date_comparison_cannot_be_invented_from_export_label(self):
        with tempfile.TemporaryDirectory() as folder:
            path = self.export(folder, [HEADER, ['질문', '1', '0', '3', '0']])
            with self.assertRaises(ValueError): snapshot_from_export(path, **{**DATES, 'previous_end': '2026-11-05'})

    def test_archive_is_immutable_and_activation_preserves_queue(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); config = root / 'config/content_growth_trial.json'
            config.parent.mkdir(); config.write_text(json.dumps({'refresh_queue': [{'status': 'ready_for_review'}]}))
            snapshot = snapshot_from_export(self.export(folder, [HEADER, ['질문', '1', '0', '3', '0']]), **DATES)
            reference = archive_snapshot(snapshot, root=root, activate=True)
            self.assertEqual(json.loads(config.read_text())['refresh_queue'], [{'status': 'ready_for_review'}])
            self.assertEqual(json.loads(config.read_text())['demand_snapshot'], reference)
            snapshot['queries'][0]['current_clicks'] = 2
            with self.assertRaises(ValueError): archive_snapshot(snapshot, root=root)
