import unittest

from blog_pipeline.publishing.market import TARGETS
from blog_pipeline.publishing.tistory_category import CATEGORIES, display_category, publication_category
from blog_pipeline.publishing.build_copy_page import load_drafts


class TistoryCategoryTests(unittest.TestCase):
    def test_market_selection_and_publication_categories_agree(self):
        self.assertEqual(set(TARGETS), set(CATEGORIES))
        self.assertEqual(list(CATEGORIES.values()), ["생활비 절약", "생활 정보", "디지털 생활", "똑똑한 소비", "업무 효율"])
        for content in ("daily_news", "automation_case"):
            day = dict(publish_date="2026-12-18", content_type=content, category="AI·개발 도구")
            for group, category in CATEGORIES.items():
                day["editorial"] = {"market_group": group}
                self.assertEqual(publication_category(day), category)
                self.assertEqual(display_category(dict(day, tistory_category=category), "2026-12-18"), category)
            for invalid in (None, "", "생활 탐구", "실전 IT"):
                day["editorial"] = {"market_group": invalid}
                with self.assertRaises(ValueError):
                    publication_category(day)

    def test_historical_draft_and_checklist_are_consistent(self):
        drafts = {item["draft_id"]: item for item in load_drafts()}
        for key, category in [("2026-12-16", "디지털 생활"), ("2026-10-01", "똑똑한 소비"),
                              ("2026-11-20-automation", "업무 효율"), ("2026-08-11", "생활 정보"),
                              ("2026-08-06", "생활비 절약"), ("2026-11-23", "실전 IT/개발 가이드")]:
            self.assertEqual(drafts[key]["category"], category)
            self.assertTrue(any(category in line for line in drafts[key]["publish_checklist"]))
