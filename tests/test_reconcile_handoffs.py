import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from blog_pipeline.publishing.reconcile_handoffs import reconcile
from blog_pipeline.publishing.public_article import parse_article


class ReconcileHandoffsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        p = self.root / 'data/days/2026-09-03.json'; p.parent.mkdir(parents=True)
        p.write_text(json.dumps({'draft_id': '2026-09-03'}))
        self.item = {'draft_id': '2026-09-03', 'source': 'data/days/2026-09-03.json',
                     'page_url': 'https://won0322.tistory.com/221', 'status': 'ready_for_review'}
        self.html = '<p>' + '독자가 다시 실행할 수 있는 전체 문단을 보존한다. ' * 10 + '</p><a href="https://example.org/guide">공식 자료</a><img src="https://example.org/proof.webp">'
        self.public = {'status': 'READ', 'url': self.item['page_url'],
                       'observed_at': '2026-12-02T01:00:00Z',
                       **parse_article('<div class="contents_style">' + self.html + '</div>', self.item['page_url'])}

    def run_plan(self, public, apply=True):
        plan = {'refresh_queue': [copy.deepcopy(self.item)]}
        with patch('blog_pipeline.publishing.reconcile_handoffs.render_post', return_value=self.html):
            result = reconcile(plan, root=self.root, fetcher=lambda url: public, apply=apply)
        return plan['refresh_queue'][0], result

    def test_exact_text_links_and_images_release_the_handoff(self):
        item, result = self.run_plan(self.public)
        self.assertEqual(item['status'], 'published')
        self.assertEqual(result['matched'], 1)
        self.assertEqual(item['public_verified_on'], '2026-12-02')

    def test_dry_run_does_not_change_state(self):
        item, result = self.run_plan(self.public, apply=False)
        self.assertEqual(item['status'], 'ready_for_review')
        self.assertEqual(result['matched'], 1)

    def test_missing_paragraph_link_or_image_preserves_pending(self):
        for field, value in [('text', self.public['text'][:-30]), ('body_links', []), ('body_images', [])]:
            with self.subTest(field=field):
                item, result = self.run_plan({**self.public, field: value})
                self.assertEqual(item['status'], 'ready_for_review')
                self.assertEqual(result['pending'], 1)

    def test_failed_or_wrong_public_read_cannot_mark_published(self):
        for overrides in [{'status': 'READ_UNAVAILABLE'}, {'url': 'https://won0322.tistory.com/197'}]:
            item, result = self.run_plan({**self.public, **overrides})
            self.assertEqual(item['status'], 'ready_for_review')
            self.assertEqual(result['unavailable'], 1)
