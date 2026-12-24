import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from blog_pipeline.collection.web import fetch_url


class Response:
    class headers:
        get_content_charset = staticmethod(lambda: "utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    @staticmethod
    def read():
        return "정상 응답".encode("utf-8")


class FetchTests(unittest.TestCase):
    def fetch(self, *answers, **options):
        with patch("blog_pipeline.collection.web.urlopen", side_effect=answers) as opened, \
                patch("blog_pipeline.collection.web.time.sleep") as slept:
            try:
                return fetch_url("https://example.com/feed", retry_delay=0, **options), opened, slept
            except OSError as error:
                return error, opened, slept

    def test_one_temporary_failure_is_retried_with_browser_headers(self):
        busy = HTTPError("https://example.com/feed", 405, "method not allowed", {}, None)
        for failure in (busy, URLError("dns")):
            body, opened, slept = self.fetch(failure, Response())
            self.assertEqual(body, "정상 응답")
            self.assertEqual((opened.call_count, slept.call_count), (2, 1))
            headers = opened.call_args_list[0].args[0].headers
            self.assertIn("Mozilla/5.0", headers["User-agent"])
            self.assertIn("ko-KR", headers["Accept-language"])

    def test_a_refusal_or_a_single_attempt_is_not_retried(self):
        missing = HTTPError("https://example.com/feed", 404, "not found", {}, None)
        busy = HTTPError("https://example.com/feed", 429, "slow down", {}, None)
        for failure, options in ((missing, {}), (busy, {"max_attempts": 1})):
            error, opened, slept = self.fetch(failure, Response(), **options)
            self.assertIs(error, failure)
            self.assertEqual((opened.call_count, slept.call_count), (1, 0))


if __name__ == "__main__":
    unittest.main()
