"""Read one public page. A temporary failure gets one more try."""
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


def fetch_url(url, timeout=8, retry_delay=0.25, max_attempts=2):
    transient_statuses = {405, 408, 425, 429, 500, 502, 503, 504}
    for attempt in range(max(1, int(max_attempts))):
        request = Request(
            url,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/126.0 Safari/537.36"
                ),
                "Accept": "application/rss+xml, application/atom+xml, application/xml, text/html;q=0.9, */*;q=0.5",
                "Accept-Language": "ko-KR,ko;q=0.9,en-US;q=0.7,en;q=0.5",
                "Cache-Control": "no-cache",
                "Pragma": "no-cache",
            },
        )
        try:
            with urlopen(request, timeout=timeout) as response:
                charset = response.headers.get_content_charset() or "utf-8"
                return response.read().decode(charset, errors="replace")
        except HTTPError as error:
            if attempt + 1 >= max_attempts or error.code not in transient_statuses:
                raise
        except (URLError, TimeoutError):
            if attempt + 1 >= max_attempts:
                raise
        time.sleep(max(0, retry_delay) * (2**attempt))
