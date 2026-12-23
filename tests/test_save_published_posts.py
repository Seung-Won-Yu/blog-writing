import json
import tempfile
import unittest
from pathlib import Path

from blog_pipeline.collection.save_published_posts import AD, article_body, save


def page(body, modified="2026-12-23T17:52:51+09:00"):
    return (f'<meta property="og:title" content="A &amp; B"><meta property="article:modified_time" content="{modified}">'
            f'<div class="tt_article_useless_p_margin contents_style">{body}</div><div class="after">다음 글</div>')


class SavePublishedPostsTests(unittest.TestCase):
    def test_body_keeps_nested_blocks_and_drops_ads_and_scripts(self):
        body = article_body(page('<div><p>본문</p><script>var a="</div>";</script></div>'
                                 '<div class="revenue_unit_wrap">\n <div class="revenue_unit_item adfit">\n'
                                 '<div class="revenue_unit_info">728x90</div><ins class="kakao_ad_area"></ins></div>\n</div><p>끝</p>'))
        self.assertEqual(body, f"<div><p>본문</p></div>{AD}<p>끝</p>\n")

    def test_missing_or_unclosed_body_is_an_error(self):
        for text in ("<p>없음</p>", '<div class="tt_article_useless_p_margin contents_style"><p>안 닫힘'):
            with self.assertRaises(ValueError):
                article_body(text)

    def test_only_public_posts_are_saved_and_older_copies_do_not_win(self):
        with tempfile.TemporaryDirectory() as directory:
            root, new, old = Path(directory), Path(directory) / "new", Path(directory) / "old"
            for folder in (root / "config", new, old):
                folder.mkdir()
            (root / "config/tistory_public_posts.json").write_text(json.dumps({"posts": [
                {"id": 7, "url": "https://b.example/7", "title": "제목"}, {"id": 8, "url": "https://b.example/8", "title": "없음"}]}))
            (new / "7.html").write_text(page("<p>새 글</p>"))
            (new / "9.html").write_text(page("<p>지운 글</p>"))
            (old / "7.html").write_text(page("<p>옛 글</p>", "2026-12-01T09:00:00+09:00"))
            self.assertEqual(save(new, root), {"saved": 1, "missing": [8]})
            self.assertEqual(save(old, root)["saved"], 0)
            self.assertEqual((root / "data/published/7.html").read_text(), "<p>새 글</p>\n")
            self.assertFalse((root / "data/published/9.html").exists())
            self.assertEqual(json.loads((root / "data/published/index.json").read_text())[0]["title"], "A & B")


if __name__ == "__main__":
    unittest.main()
