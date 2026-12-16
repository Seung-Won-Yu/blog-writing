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
        self.assertEqual(menu, "".join(f"<option>{name}</option>" for name in CATEGORIES.values()))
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
