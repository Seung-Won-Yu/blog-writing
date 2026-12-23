import contextlib
import datetime as dt
import io
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from pathlib import Path

from blog_pipeline.collection.sync_tistory_posts import (
    build_catalog,
    main,
    parse_public_posts,
    write_catalog,
)


SITEMAP = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url><loc>https://won0322.tistory.com/category</loc></url>
  <url><loc>https://won0322.tistory.com/132</loc><lastmod>2026-07-20T09:00:00+09:00</lastmod></url>
  <url><loc>https://won0322.tistory.com/126</loc><lastmod>2026-07-18T09:00:00+09:00</lastmod></url>
  <url><loc>https://example.com/999</loc></url>
</urlset>
"""


class TistoryPostSyncTests(unittest.TestCase):
    def setUp(self):
        waiting = patch("blog_pipeline.collection.sync_tistory_posts.time.sleep")
        self.pause = waiting.start()
        self.addCleanup(waiting.stop)

    def test_extracts_only_numeric_public_post_urls(self):
        posts = parse_public_posts(SITEMAP)

        self.assertEqual([post["id"] for post in posts], [126, 132])
        self.assertEqual(posts[1]["url"], "https://won0322.tistory.com/132")

    def test_preserves_sync_time_when_sitemap_is_unchanged(self):
        now = dt.datetime(2026, 7, 21, 9, 0, tzinfo=dt.timezone.utc)
        first = build_catalog(SITEMAP, now=now)
        second = build_catalog(SITEMAP, previous=first, now=now + dt.timedelta(days=1))

        self.assertEqual(second["synced_at"], first["synced_at"])

    def test_title_cache_retries_failed_changes_without_refetching_unchanged_posts(self):
        calls = []

        def offline(url):
            calls.append(url)
            raise TimeoutError()

        first = build_catalog(SITEMAP, fetch_title=lambda url: "처음 제목")
        updated = SITEMAP.replace("2026-07-20", "2026-07-21")
        second = build_catalog(updated, previous=first, fetch_title=offline)
        self.assertEqual(calls, [first["posts"][1]["url"]])
        self.assertTrue(second["posts"][1]["title_pending"])
        self.assertEqual(second["posts"][1]["title"], "처음 제목")
        third = build_catalog(updated, previous=second, fetch_title=lambda url: "수정 제목")
        self.assertEqual([p["title"] for p in third["posts"]], ["처음 제목", "수정 제목"])
        self.assertNotIn("title_pending", third["posts"][1])

    def test_new_title_gets_priority_over_bulk_edits_without_reordering_catalog(self):
        previous = build_catalog(SITEMAP, fetch_title=lambda url: "기존 제목")
        previous["posts"].pop()
        edited = SITEMAP.replace("2026-07-18", "2026-07-21")
        with patch("blog_pipeline.collection.sync_tistory_posts.time.monotonic",
                   side_effect=[0, 1, 46]):
            catalog = build_catalog(edited, previous=previous, fetch_title=lambda url: "새 제목")
        older, newer = catalog["posts"]
        self.assertEqual([older["id"], newer["id"]], [126, 132])
        self.assertEqual(older["title"], "기존 제목")
        self.assertTrue(older["title_pending"])
        self.assertEqual(newer["title"], "새 제목")
        self.assertNotIn("title_pending", newer)

    def test_related_link_with_wrong_destination_title_is_reported(self):
        from blog_pipeline.publishing.daily_guard import _lead_source_reasons

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            catalog = build_catalog(SITEMAP, fetch_title=lambda url: "‘테스트’ 통과")
            write_catalog(catalog, root / "config/tistory_public_posts.json")
            source = {"related_posts": [
                {"url": post["url"], "title": "테스트 통과"} for post in catalog["posts"]
            ]}
            self.assertNotIn("related_title_mismatch", _lead_source_reasons(source, root=root))
            source["related_posts"][0]["title"] = "캐시 설정"
            self.assertIn("related_title_mismatch", _lead_source_reasons(source, root=root))

    def test_a_blocked_blog_keeps_the_saved_list_and_does_not_stop_the_draft(self):
        blocked = HTTPError("https://won0322.tistory.com/sitemap.xml", 429, "Too Many Requests", {}, None)
        for answer in ({"side_effect": blocked}, {"return_value": "<html><p>잠시 중단"}):
            with tempfile.TemporaryDirectory() as directory:
                output = Path(directory) / "posts.json"
                with patch("blog_pipeline.collection.sync_tistory_posts.fetch_url", **answer) as fetch:
                    with self.assertRaises(Exception):  # nothing saved yet
                        main(["--output", str(output)])
                    write_catalog(build_catalog(SITEMAP, fetch_title=lambda url: "제목"), output)
                    before = output.read_text(encoding="utf-8")
                    with contextlib.redirect_stdout(io.StringIO()) as said:
                        self.assertEqual(main(["--output", str(output)]), 0)
                self.assertEqual(output.read_text(encoding="utf-8"), before)
                self.assertIn("저장된 목록", said.getvalue())
                self.assertEqual(fetch.call_count, 2)  # one request for each run, no retry

    def test_title_lookups_are_few_slow_and_stop_at_the_first_block(self):
        rows = "".join(f"<url><loc>https://won0322.tistory.com/{n}</loc></url>" for n in range(1, 31))
        sitemap = f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{rows}</urlset>'
        calls = []
        build_catalog(sitemap, fetch_title=lambda url: calls.append(url) or "제목")
        self.assertEqual((len(calls), self.pause.call_count), (10, 9))

        def block(url):
            calls.append(url)
            raise HTTPError(url, 429, "Too Many Requests", {}, None)

        calls.clear()
        build_catalog(sitemap, fetch_title=block)
        self.assertEqual(len(calls), 1)

    def test_rejects_suspiciously_truncated_sitemap(self):
        previous = {"posts": [{"id": index} for index in range(20)]}

        with self.assertRaisesRegex(ValueError, "tistory_sitemap_shrank"):
            build_catalog(SITEMAP, previous=previous)

    def test_allows_confirmed_intentional_sitemap_shrink(self):
        previous = {"posts": [{"id": index} for index in range(20)]}

        catalog = build_catalog(
            SITEMAP,
            previous=previous,
            allow_shrink=True,
        )

        self.assertEqual([post["id"] for post in catalog["posts"]], [126, 132])

    def test_writes_only_changed_catalog(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "catalog.json"
            catalog = build_catalog(SITEMAP)

            self.assertTrue(write_catalog(catalog, path))
            self.assertFalse(write_catalog(catalog, path))
