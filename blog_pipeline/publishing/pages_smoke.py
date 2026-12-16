"""Verify that GitHub Pages serves the exact handoff page built by CI."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import re
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qsl, quote, unquote, urlencode, urljoin, urlsplit, urlunsplit
from urllib.request import Request, urlopen


def _sha256(value):
    return hashlib.sha256(value).hexdigest()


def _cache_busted_url(url, cache_key=""):
    parts = urlsplit(str(url or "").strip())
    if parts.scheme not in {"http", "https"} or not parts.netloc:
        raise ValueError("url must be an absolute HTTP(S) URL")
    query = parse_qsl(parts.query, keep_blank_values=True)
    if cache_key:
        query.append(("build", str(cache_key)))
    return urlunsplit(
        (parts.scheme, parts.netloc, parts.path or "/", urlencode(query), "")
    )


def _fetch(url, timeout):
    request = Request(
        url,
        headers={
            "User-Agent": "blog-writing-pages-smoke/1.0",
            "Accept": "text/html, image/*",
            "Cache-Control": "no-cache",
        },
    )
    with urlopen(request, timeout=timeout) as response:
        return response.read()


def verify_public_page(
    *,
    url,
    expected_bytes,
    cache_key="",
    max_attempts=8,
    delay_seconds=5.0,
    timeout_seconds=10.0,
    fetcher=None,
    sleep=None,
):
    """Compare the public page with the CI artifact using bounded retries."""
    if not 1 <= int(max_attempts) <= 12:
        raise ValueError("max_attempts must be between 1 and 12")
    if float(delay_seconds) < 0 or float(timeout_seconds) <= 0:
        raise ValueError("delay and timeout must be positive")
    target = _cache_busted_url(url, cache_key)
    expected_digest = _sha256(bytes(expected_bytes))
    fetcher = fetcher or _fetch
    sleep = sleep or time.sleep
    last_error = ""
    actual_digest = ""

    for attempt in range(1, int(max_attempts) + 1):
        try:
            actual = fetcher(target, float(timeout_seconds))
            actual_digest = _sha256(bytes(actual))
            if actual_digest == expected_digest:
                return {
                    "status": "COMPLETE",
                    "attempts": attempt,
                    "url": target,
                    "expected_sha256": expected_digest,
                    "actual_sha256": actual_digest,
                    "error": "",
                }
            last_error = "public_content_mismatch"
        except (HTTPError, URLError, TimeoutError, OSError) as error:
            last_error = str(error)
        if attempt < int(max_attempts):
            sleep(float(delay_seconds))

    return {
        "status": "REMOTE_PUSHED_VERIFY_PENDING",
        "attempts": int(max_attempts),
        "url": target,
        "expected_sha256": expected_digest,
        "actual_sha256": actual_digest,
        "error": last_error,
    }


def newest_drafts(page):
    prefix = b"\n    const drafts = "
    if prefix not in page:
        raise ValueError("missing desk drafts")
    drafts = json.loads(page.split(prefix, 1)[1].split(b";\n", 1)[0])
    if not drafts:
        return []
    latest = drafts[0].get("refreshed_on") or drafts[0]["publish_date"]
    return [d for d in drafts if (d.get("refreshed_on") or d["publish_date"]) == latest]


def verify_desk_copy(page, directory, *, url, **options):
    """The desk fetches separate HTML files which can lag behind the index."""
    paths = set()
    for draft in newest_drafts(page):
        key = draft["draft_id"]
        if not re.fullmatch(r"[0-9A-Za-z_-]+", key):
            raise ValueError("invalid desk draft id")
        for field, relative in (
            ("html_path", f"tistory/{key}.html"),
            ("adfit_html_path", f"tistory/{key}-adfit.html"),
            ("preview_path", f"preview/{key}.html"),
        ):
            if draft.get(field) != relative or not (directory / relative).resolve().is_relative_to(directory.resolve()):
                raise ValueError(f"invalid {field} for {key}")
            paths.add(relative)
    return verify_files(directory, paths, url=url, **options)


def verify_desk_images(page, directory, *, url, **options):
    """Verify the actual files behind every image on the newest work date."""
    assets = set()
    for draft in newest_drafts(page):
        if not draft["image_assets"]:
            raise ValueError(f"missing images for {draft['draft_id']}")
        for asset in draft["image_assets"]:
            relative = unquote(asset.get("preview_src", ""))
            path = (directory / relative).resolve()
            root = (directory / "tistory/assets").resolve()
            if (not relative.startswith("tistory/assets/") or not path.is_relative_to(root)
                    or not path.is_file() or path.suffix.lower() not in {".webp", ".jpg", ".jpeg", ".png"}
                    or ".." in relative.split("/") or "\\" in relative):
                raise ValueError(f"invalid desk image for {draft['draft_id']}")
            assets.add(relative)

    return verify_files(directory, assets, url=url, **options)


def verify_files(directory, paths, *, url, **options):
    def verify(relative):
        return verify_public_page(url=urljoin(url, quote(relative)),
                                  expected_bytes=(directory / relative).read_bytes(), **options)

    with ThreadPoolExecutor(max_workers=4) as pool:
        return list(pool.map(verify, sorted(paths)))


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="배포된 Pages 발행 도우미가 CI 산출물과 같은지 확인합니다."
    )
    parser.add_argument("--url", required=True)
    parser.add_argument("--expected-file", required=True)
    parser.add_argument("--cache-key", default="")
    parser.add_argument("--max-attempts", type=int, default=8)
    parser.add_argument("--delay-seconds", type=float, default=5.0)
    parser.add_argument("--timeout-seconds", type=float, default=10.0)
    args = parser.parse_args(argv)
    try:
        expected = Path(args.expected_file)
        page = expected.read_bytes()
        options = dict(url=args.url, cache_key=args.cache_key, max_attempts=args.max_attempts,
                       delay_seconds=args.delay_seconds, timeout_seconds=args.timeout_seconds)
        result = verify_public_page(expected_bytes=page, **options)
        if result["status"] == "COMPLETE" and expected.name == "index.html":
            copies = verify_desk_copy(page, expected.parent, **options)
            result["checked_html"] = len(copies)
            failed_html = [c["url"] for c in copies if c["status"] != "COMPLETE"]
            checks = verify_desk_images(page, expected.parent, **options)
            failed = [check["url"] for check in checks if check["status"] != "COMPLETE"]
            result["checked_images"] = len(checks)
            if failed or failed_html:
                result.update(status="REMOTE_PUSHED_VERIFY_PENDING",
                              error="html_mismatch" if failed_html else "image_mismatch",
                              failed_html=failed_html, failed_images=failed)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["status"] == "COMPLETE" else 2


if __name__ == "__main__":
    raise SystemExit(main())
