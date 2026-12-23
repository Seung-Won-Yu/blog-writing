import datetime as dt
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from blog_pipeline.collection import google_discovery as google
from blog_pipeline.publishing.market import IT_GROUP, demand_cap, market_report

ROOT = Path(__file__).resolve().parents[1]
TUESDAY, THURSDAY = dt.date(2026, 12, 29), dt.date(2026, 12, 24)


class SearchEvidenceTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def report(self):
        return {"market": {"proven": google.proven_topics(ROOT)}}

    def test_unsearched_phrase_falls_below_the_minimum(self):
        market = dict(group="디지털 생활", keyword="PDF 상대 경로 링크")
        self.assertEqual(demand_cap(market, self.report(), dt.date(2026, 12, 23), False), 12)
        self.assertEqual(demand_cap(market, self.report(), THURSDAY, False), 5)
        self.assertEqual(demand_cap(market, self.report(), THURSDAY, True), 17)
        self.assertEqual(demand_cap(dict(market, group=IT_GROUP), self.report(), THURSDAY, False), 12)

    def test_followup_needs_the_proven_post_and_a_related_phrase(self):
        market = dict(group="디지털 생활", keyword="외장하드 용량 줄어듬", proven_url="https://won0322.tistory.com/241")
        self.assertEqual(demand_cap(market, self.report(), THURSDAY, False), 14)
        for bad in (dict(keyword="보조배터리 정격 차이"), dict(proven_url="https://won0322.tistory.com/1"), dict(proven_url=None)):
            self.assertEqual(demand_cap(dict(market, **bad), self.report(), THURSDAY, False), 5)

    def test_followup_seeds_lead_on_tuesday_and_thursday_only(self):
        seeds = google.discovery_seeds(ROOT, THURSDAY, "life")
        self.assertEqual(seeds[:2], google.followup_seeds(ROOT, THURSDAY))
        self.assertNotEqual(google.followup_seeds(ROOT, THURSDAY), google.followup_seeds(ROOT, TUESDAY))
        self.assertEqual(google.followup_seeds(ROOT, dt.date(2026, 12, 30)), [])
        self.assertEqual(google.followup_seeds(ROOT, dt.date(2026, 12, 22)), [])
        first_month = [google.followup_seeds(ROOT, THURSDAY + dt.timedelta(days=n)) for n in range(28)]
        topics = [topic for pair in first_month for topic, _ in pair]
        self.assertEqual(set(topics), {t["topic"] for t in google.proven_topics(ROOT)})

    def test_public_file_has_no_traffic_numbers(self):
        text = (ROOT / "config/proven_topics.json").read_text(encoding="utf-8")
        for row in json.loads(text)["topics"]:
            self.assertEqual(set(row), {"topic", "url", "seeds"})

    def test_check_records_presence_and_survives_a_second_phrase(self):
        answers = iter([["usb 포맷", ["usb 포맷 형식", "맥 usb"]], ["없는 말", []]])
        fetch = lambda *a, **k: json.dumps(next(answers))
        self.assertTrue(google.check("usb  포맷", TUESDAY, root=self.root, fetch=fetch)["observed"])
        self.assertFalse(google.check("없는 말", TUESDAY, root=self.root, fetch=fetch)["observed"])
        self.assertEqual(google.read_checks(self.root, TUESDAY), ["usb 포맷"])
        with patch("blog_pipeline.publishing.market.observations", return_value={}), \
                patch("blog_pipeline.publishing.market.recurring_leads", return_value=[]):
            self.assertEqual(market_report(self.root, TUESDAY)["checked_phrases"], ["usb 포맷"])


if __name__ == "__main__":
    unittest.main()
