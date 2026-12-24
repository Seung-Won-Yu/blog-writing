import json
import unittest
from pathlib import Path

from blog_pipeline.publishing.market import TARGETS
from blog_pipeline.publishing.tistory_category import CATEGORIES, display_category, publication_category
from blog_pipeline.publishing.build_copy_page import load_drafts

ROOT = Path(__file__).resolve().parents[1]


class TistoryCategoryTests(unittest.TestCase):
    def test_market_selection_and_publication_categories_agree(self):
        self.assertEqual(set(TARGETS), set(CATEGORIES))
        self.assertEqual(list(CATEGORIES.values()), ["똑똑한 소비", "디지털 생활", "디지털 생활", "똑똑한 소비", "업무 효율", "실전 IT/AI·개발 도구"])
        for content in ("daily_news", "automation_case"):
            day = dict(publish_date="2026-12-18", content_type=content, category="AI·개발 도구")
            for group, category in CATEGORIES.items():
                day["editorial"] = {"market_group": group}
                if (content == "automation_case") != (group == "심화 IT"):
                    with self.assertRaises(ValueError):
                        publication_category(day)
                    continue
                self.assertEqual(publication_category(day), category)
                self.assertEqual(display_category(dict(day, tistory_category=category), "2026-12-18"), category)
            for invalid in (None, "", "생활 탐구", "실전 IT"):
                day["editorial"] = {"market_group": invalid}
                with self.assertRaises(ValueError):
                    publication_category(day)

    def test_historical_draft_and_checklist_are_consistent(self):
        for key, category in [("2026-12-16", "디지털 생활"), ("2026-10-01", "똑똑한 소비"),
                              ("2026-11-20-automation", "업무 효율"), ("2026-08-08", "생활 정보"),
                              ("2026-08-11-extra", "실전 IT/AI·개발 도구"),
                              ("2026-07-21", "생활비 절약"), ("2026-08-25-project-revision", "실전 IT/프로젝트·회고"),
                              ("2026-11-23", "실전 IT/개발 가이드")]:
            meta = json.loads((ROOT / f"docs/tistory/{key}.json").read_text(encoding="utf-8"))
            self.assertEqual(display_category(meta, key), category)
        drafts = load_drafts()
        self.assertTrue(drafts)
        for draft in drafts:
            self.assertTrue(any(draft["category"] in line for line in draft["publish_checklist"]), draft["draft_id"])

    def test_raw_export_and_desk_render_the_same_category(self):
        from blog_pipeline.publishing.build_copy_page import render_preview_page
        meta = dict(draft_id="2026-12-16", title="사진", category="IT 트렌드 해설")
        page = render_preview_page(meta, "본문")
        self.assertIn('<span class="category">디지털 생활</span>', page)
        self.assertEqual(page, render_preview_page(dict(meta, category="디지털 생활"), "본문"))
        future = dict(meta, draft_id="2026-12-17", tistory_category="생활 정보")
        self.assertIn('<span class="category">생활 정보</span>', render_preview_page(future, "본문"))

    def test_life_summary_uses_public_category_and_keeps_archive_series(self):
        from blog_pipeline.publishing.export_tistory import build_project_reader_aid
        day = dict(content_type="daily_news", publish_date="2026-12-17",
                   content_label="IT 트렌드 해설", reader_access={"quick_summary":["테스트"]})
        for group, category in CATEGORIES.items():
            day["editorial"] = {"market_group": group}
            day["content_type"] = "automation_case" if group == "심화 IT" else "daily_news"
            self.assertIn(f'class="digest-section-label">{category}</p>', build_project_reader_aid(day))
        old = dict(day, publish_date="2026-07-01", series="프로젝트 제작기", episode=2)
        self.assertIn("프로젝트 제작기 · 2편", build_project_reader_aid(old))
