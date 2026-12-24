import contextlib
import datetime as dt
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from blog_pipeline.publishing import daily_guard, old_pages

TODAY = dt.date(2026, 12, 24)
OLD, EDGE, NEW = "2026-12-09-automation", "2026-12-10", "2026-12-24"


class OldPagesTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        for draft in (OLD, EDGE, NEW):
            for path in (*old_pages.pages(self.root, draft), self.root / "docs/tistory" / f"{draft}.json",
                         self.root / "docs/tistory/assets" / draft / "대표.webp"):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("{}", encoding="utf-8")

    def left(self, draft):
        return [page.exists() for page in old_pages.pages(self.root, draft)]

    def test_only_pages_older_than_two_weeks_go(self):
        self.assertEqual([OLD], old_pages.put_old_away(self.root, TODAY))
        self.assertEqual([False] * 5, self.left(OLD))
        self.assertEqual([True] * 5, self.left(EDGE))
        self.assertEqual([True] * 5, self.left(NEW))
        self.assertTrue((self.root / "docs/tistory" / f"{OLD}.json").is_file())  # duplicate checks read it
        self.assertTrue((self.root / "docs/tistory/assets" / OLD / "대표.webp").is_file())  # public posts load it
        self.assertEqual([], old_pages.put_old_away(self.root, TODAY))

    def checked(self):
        seen = []
        with patch.object(daily_guard, "inspect_draft_state",
                          side_effect=lambda draft, **_: seen.append(draft) or {"draft_id": draft, "status": "COMPLETE", "reasons": []}):
            daily_guard.inspect_publish_ready_drafts(root=self.root)
        return seen

    def test_the_release_check_skips_only_drafts_that_were_put_away_whole(self):
        self.assertEqual([OLD, EDGE, NEW], self.checked())
        old_pages.put_old_away(self.root, TODAY)
        self.assertEqual([EDGE, NEW], self.checked())
        old_pages.pages(self.root, OLD)[0].write_text("half", encoding="utf-8")
        self.assertEqual([OLD, EDGE, NEW], self.checked())

    def test_a_recent_draft_without_pages_is_still_checked(self):
        for page in old_pages.pages(self.root, EDGE):
            page.unlink()
        self.assertIn(EDGE, self.checked())

    def test_command_reports_what_it_removed(self):
        with patch.object(old_pages, "ROOT", self.root), contextlib.redirect_stdout(io.StringIO()) as said:
            old_pages.main(["--day", NEW])
        self.assertIn(f"1 {OLD}", said.getvalue())


if __name__ == "__main__":
    unittest.main()
