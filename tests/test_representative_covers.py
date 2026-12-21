import json
import tempfile
import unittest
from pathlib import Path

from blog_pipeline.publishing.build_copy_page import load_drafts
from blog_pipeline.publishing.build_integration_page import load_revisions
from blog_pipeline.publishing.covers import ROOT, load_covers


class RepresentativeCoversTests(unittest.TestCase):
    def test_each_cover_reaches_one_desk_without_replacing_body_art(self):
        posts, drafts = load_covers()
        revisions = {p["id"]: p for p in load_revisions() if "thumbnail" in p}
        original = {d["draft_id"]: d for d in load_drafts()}
        self.assertEqual(len(posts), len(drafts) + len(revisions))
        self.assertTrue(posts)
        self.assertEqual({p["url"] for p in posts.values()},
                         {p["url"] for p in drafts.values()} | {p["thumbnail"]["url"] for p in revisions.values()})
        paths = {p["preview_src"] for p in posts.values()}
        self.assertEqual(paths, {p.relative_to(ROOT / "docs").as_posix()
                                 for p in (ROOT / "docs/tistory/assets/haru-covers").glob("*.webp")})
        for key, cover in drafts.items():
            self.assertEqual(cover["kind"], "cover")
            self.assertNotIn(cover["url"], [a["url"] for a in original[key]["image_assets"]])
        for key, post in revisions.items():
            self.assertNotIn("illustration", post)
            self.assertEqual(posts[key], post["thumbnail"])

    def test_reject_missing_image_duplicate_post_or_duplicate_draft(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            folder = root / "docs/tistory/assets/haru-covers"
            folder.mkdir(parents=True)
            for i in (1, 2):
                (folder / f"{i}.webp").touch()
            path = root / "config/tistory_covers.json"
            path.parent.mkdir()
            item = {"id": 1, "draft_id": "day", "alt": "돋보기"}
            for extra in ({"id": 3, "draft_id": "other"}, {"id": 1, "draft_id": "other"}, {"id": 2}):
                path.write_text(json.dumps([item, dict(item, **extra)]), encoding="utf-8")
                with self.assertRaises(ValueError):
                    load_covers(root)
