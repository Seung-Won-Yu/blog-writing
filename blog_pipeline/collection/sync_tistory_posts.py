"""Cache public Tistory post URLs from the blog sitemap."""

import argparse
import datetime as dt
import json
import re
import time
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo

from .collect_news import fetch_url


BLOG_URL = "https://won0322.tistory.com"
SITEMAP_URL = f"{BLOG_URL}/sitemap.xml"
POST_PATH_RE = re.compile(r"/(\d+)")
# Tistory blocks an address that opens many pages in a short time (HTTP 429).
TITLE_LOOKUPS = 10
TITLE_PAUSE = 2


def parse_public_posts(xml_text, *, blog_url=BLOG_URL):
    expected_host = urlsplit(blog_url).netloc.lower()
    root = ET.fromstring(xml_text)
    posts = []
    for node in root:
        values = {
            child.tag.rsplit("}", 1)[-1].lower(): (child.text or "").strip()
            for child in node
        }
        url = values.get("loc", "")
        parsed = urlsplit(url)
        match = POST_PATH_RE.fullmatch(parsed.path.rstrip("/"))
        if parsed.scheme != "https" or parsed.netloc.lower() != expected_host or not match:
            continue
        posts.append(
            {
                "id": int(match.group(1)),
                "url": f"{blog_url}/{match.group(1)}",
                "lastmod": values.get("lastmod", ""),
            }
        )
    return sorted(posts, key=lambda post: post["id"])


def _sync_titles(posts, previous_posts, fetch_title):
    """Reuse confirmed titles. Retry missing or stale entries on the next run."""
    previous = {item.get("url"): item for item in previous_posts}
    deadline = time.monotonic() + 45
    lookups = TITLE_LOOKUPS
    # A bulk edit can exhaust the lookup budget. Fill missing titles first,
    # newest ID first within each group, without changing the catalog order.
    def priority(post):
        return bool(previous.get(post["url"], {}).get("title")), -post["id"]

    for post in sorted(posts, key=priority):
        old = previous.get(post["url"], {})
        if old.get("title"):
            post["title"] = old["title"]
        if post.get("title") and old.get("lastmod") == post["lastmod"] and not old.get("title_pending"):
            continue
        if fetch_title and lookups and time.monotonic() < deadline:
            if lookups < TITLE_LOOKUPS:
                time.sleep(TITLE_PAUSE)
            lookups -= 1
            try:
                title = fetch_title(post["url"]).strip()
            except (OSError, ValueError, HTTPException) as error:
                title = ""
                if isinstance(error, HTTPError) and error.code in (403, 429):
                    lookups = 0
            if title:
                post["title"] = title
                continue
        if post.get("title"):
            post["title_pending"] = True


def build_catalog(xml_text, *, previous=None, now=None, allow_shrink=False, fetch_title=None):
    posts = parse_public_posts(xml_text)
    previous_posts = previous.get("posts", []) if isinstance(previous, dict) else []
    minimum = max(1, int(len(previous_posts) * 0.9))
    if len(posts) < minimum and not allow_shrink:
        raise ValueError(
            f"tistory_sitemap_shrank:{len(posts)}<{minimum}"
        )
    _sync_titles(posts, previous_posts, fetch_title)
    stable = {
        "schema_version": 1,
        "blog_url": BLOG_URL,
        "sitemap_url": SITEMAP_URL,
        "posts": posts,
    }
    previous_stable = {
        key: previous.get(key) for key in stable
    } if isinstance(previous, dict) else {}
    if previous_stable == stable and previous.get("synced_at"):
        synced_at = previous["synced_at"]
    else:
        current = now or dt.datetime.now(ZoneInfo("Asia/Seoul"))
        synced_at = current.isoformat(timespec="seconds")
    return {**stable, "synced_at": synced_at}


def write_catalog(catalog, output_path):
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(catalog, ensure_ascii=False, indent=2) + "\n"
    if path.exists() and path.read_text(encoding="utf-8") == payload:
        return False
    path.write_text(payload, encoding="utf-8")
    return True


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Tistory sitemap에서 실제 공개 글 URL 목록을 동기화합니다."
    )
    parser.add_argument("--sitemap-url", default=SITEMAP_URL)
    parser.add_argument("--output", default="config/tistory_public_posts.json")
    parser.add_argument(
        "--allow-shrink",
        action="store_true",
        help="의도적으로 공개 글을 대량 정리한 직후 새 sitemap을 기준선으로 승인합니다.",
    )
    args = parser.parse_args(argv)

    output = Path(args.output)
    previous = None
    if output.exists():
        try:
            previous = json.loads(output.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            previous = None
    from ..publishing.public_article import fetch_article

    try:
        sitemap = fetch_url(args.sitemap_url, max_attempts=1)
        ET.fromstring(sitemap)
    except (OSError, HTTPException, ET.ParseError) as error:
        if not (isinstance(previous, dict) and previous.get("posts")):
            raise
        # The saved list is enough to pick related posts, so a block must not stop the draft.
        print(f"Tistory에 접속하지 못해 저장된 목록을 씁니다: {len(previous['posts'])}건 / "
              f"{previous.get('synced_at', '')} / {getattr(error, 'code', type(error).__name__)}")
        return 0

    catalog = build_catalog(
        sitemap,
        previous=previous,
        allow_shrink=args.allow_shrink,
        fetch_title=lambda url: fetch_article(url)["title"],
    )
    changed = write_catalog(catalog, output)
    print(
        "Tistory 공개 글 동기화: {}건 / {}".format(
            len(catalog["posts"]), "변경" if changed else "변경 없음"
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
