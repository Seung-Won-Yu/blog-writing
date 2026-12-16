import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path

from blog_pipeline.publishing.market import market_report
from blog_pipeline.publishing.life_followup import reconcile, prepare, schedule


class TestMarketFollowup(unittest.TestCase):
    def test_closed_weeks_expiry_and_bad_inputs(self):
        day = dt.date(2026, 12, 16)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / ".local-drafts/market/2026-12-16.json"
            path.parent.mkdir(parents=True)
            group = dict(url="https://datalab.naver.com/keyword/trendResult.naver?hashKey=test",
                         series=dict(a=[28, 30, 32, 15], b=[2, 3, 8, 5]))
            data = dict(week="2026-12-07", observed_on=str(day), groups=[group])
            path.write_text(json.dumps(data))
            self.assertEqual(market_report(folder, day)["trends"]["groups"], [group])
            self.assertTrue(market_report(folder, day + dt.timedelta(days=7))["trends"]["refresh_due"])
            for age in (-1, 15):
                self.assertFalse(market_report(folder, day + dt.timedelta(days=age))["trends"]["groups"])
            for bad in (dict(data, week="2026-12-14"), dict(data, groups=[None]), dict(data, groups=[])):
                path.write_text(json.dumps(bad))
                self.assertFalse(market_report(folder, day)["trends"]["groups"])

    def test_exact_rss_match_kst_due_dates_and_private_copy(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            path = root / "docs/tistory/2026-12-16.json"
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps(dict(draft_id=path.stem, title="본문", publish_date=path.stem,
                                            publish_ready=True, key_summary=["요약"])))
            records = {}
            prepare(root, records, path.stem, "생활비 절약")
            copy = root / ".local-drafts/threads/2026-12-16.md"
            copy.write_text("내 수정")
            prepare(root, records, path.stem, "생활비 절약")
            self.assertEqual(copy.read_text(), "내 수정")
            day = dt.date(2026, 12, 17)
            item = dict(title="본문", url="https://won0322.tistory.com/999", published_at="2026-12-16T23:59:00Z")
            for items in ([item, item], [dict(item, url="https://wrong.com/1")], [dict(item, title="다른 글")]):
                reconcile(records, items, day)
                self.assertEqual(schedule(records, day), [])
            reconcile(records, [item], day)
            reconcile(records, [dict(item, published_at="2026-12-20T23:59:00Z")], day + dt.timedelta(days=5))
            checks = schedule(records, day + dt.timedelta(days=7))
            self.assertEqual([c["date"] for c in checks], ["2026-12-24", "2027-01-14", "2027-03-17"])
            self.assertEqual([c["due"] for c in checks], [True, False, False])
            records[path.stem]["measurements"] = {"7": {"source": "GSC"}}
            self.assertEqual(len(schedule(records, day)), 2)
