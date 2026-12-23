from pathlib import Path
import tempfile
import unittest

from blog_pipeline.publishing.build_copy_page import render, safe_image_assets
from blog_pipeline.publishing.pages_smoke import verify_desk_images
from blog_pipeline.publishing.tistory_category import CATEGORIES


class DeskTests(unittest.TestCase):
    def test_active_options_are_the_public_categories_only(self):
        page = render([])
        menu = page.split('<optgroup label="새 글 카테고리">')[1].split("</optgroup>")[0]
        self.assertEqual(menu, "".join(f"<option>{name}</option>" for name in dict.fromkeys(CATEGORIES.values())))
        self.assertIn("기존 IT·자격증 보관 글", page)

    def test_paths_keep_public_url_but_never_trust_supplied_preview_src(self):
        url = "https://seung-won-yu.github.io/blog-writing/tistory/assets/day/대표 사진.webp"
        asset, outside, escape = safe_image_assets([
            {"url": url}, {"url": "https://other.example.com/x", "preview_src": "javascript:x"},
            {"url": url.replace("/day/", "/%2e%2e/")}])
        self.assertEqual(asset["url"], url)
        self.assertEqual(asset["preview_src"], "tistory/assets/day/%EB%8C%80%ED%91%9C%20%EC%82%AC%EC%A7%84.webp")
        self.assertNotIn("preview_src", outside)
        self.assertNotIn("preview_src", escape)

    def test_smoke_covers_same_day_replacement_and_detects_stale_public_image(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            folder = base / "tistory/assets"
            folder.mkdir(parents=True)
            drafts = []
            for i, day in enumerate(["2026-12-16", "2026-08-26", "2026-12-15"]):
                name = f"사진{i}.webp"
                if i < 2:
                    (folder / name).write_bytes(b"original")
                drafts.append(dict(draft_id=day, publish_date=day,
                                   image_assets=[{"preview_src": f"tistory/assets/{name}"}]))
            drafts[1]["refreshed_on"] = "2026-12-16"
            page = render(drafts).encode()
            checks = verify_desk_images(page, base, url="https://example.org/blog/",
                                        fetcher=lambda url, _: b"stale" if "1.webp" in url else b"original",
                                        max_attempts=1)
            self.assertEqual([check["status"] for check in checks], ["COMPLETE", "REMOTE_PUSHED_VERIFY_PENDING"])
            self.assertIn("/blog/tistory/assets/%", checks[0]["url"])
            drafts[0]["image_assets"][0]["preview_src"] = "tistory/assets/../../private.webp"
            with self.assertRaises(ValueError):
                verify_desk_images(render(drafts).encode(), base, url="https://example.org/blog/")

    def test_desk_copies_cover_all_three_files_for_new_and_refreshed_work(self):
        from blog_pipeline.publishing.pages_smoke import verify_desk_copy
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            drafts = []
            for day in ("2026-12-16", "2026-08-26", "2026-12-15"):
                draft = dict(draft_id=day, publish_date=day, html_path=f"tistory/{day}.html",
                             adfit_html_path=f"tistory/{day}-adfit.html", preview_path=f"preview/{day}.html")
                drafts.append(draft)
                if day == "2026-12-15":
                    continue
                for field in ("html_path", "adfit_html_path", "preview_path"):
                    path = root / draft[field]
                    path.parent.mkdir(exist_ok=True)
                    path.write_bytes(b"reviewed")
            drafts[1]["refreshed_on"] = "2026-12-16"
            def fetch(url, timeout):
                return b"stale" if "2026-08-26-adfit.html" in url else b"reviewed"
            checks = verify_desk_copy(render(drafts).encode(), root, url="https://example.org/blog/",
                                      fetcher=fetch, max_attempts=1)
            self.assertEqual(len(checks), 6)
            self.assertEqual([r["url"] for r in checks if r["status"] != "COMPLETE"],
                             ["https://example.org/blog/tistory/2026-08-26-adfit.html"])
            drafts[0]["preview_path"] = "preview/../../unreviewed.html"
            with self.assertRaisesRegex(ValueError, "preview_path"):
                verify_desk_copy(render(drafts).encode(), root, url="https://example.org/blog/", fetcher=fetch)
