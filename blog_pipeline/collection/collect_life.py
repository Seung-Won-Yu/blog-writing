"""Weekday discovery for Haru. Public feed requests never include private queries."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from html import unescape
import json
import re
from unicodedata import normalize
from urllib.parse import parse_qsl, quote, urlsplit
from http.client import HTTPException
from zoneinfo import ZoneInfo

from xml.etree.ElementTree import ParseError

from .collect_news import fetch_url, parse_feed
from .search_demand import ROOT
from .market_observations import observations
from . import google_discovery

KST = ZoneInfo("Asia/Seoul")


def sources(config):
    yield from config["feeds"].items()
    for topic, (terms, _) in config["topics"].items():
        yield "국내 뉴스 " + topic, ("https://news.google.com/rss/search?q="
                                  + quote(terms + " when:14d") + "&hl=ko&gl=KR&ceid=KR:ko")


def policy_items(text):
    """Read only numbered policy links with an explicit publication date."""
    rows = []
    for path, block in re.findall(r'<a\b[^>]*href="(/news/policyNewsView\.do\?newsId=\d+)"[^>]*>(.*?)</a>', text, re.S):
        title = re.search(r"<strong[^>]*>(.*?)</strong>", block, re.S)
        date = re.search(r">\s*(20\d\d\.\d\d\.\d\d)\s*<", block)
        if not title or not date:
            continue
        try:
            when = datetime.strptime(date[1], "%Y.%m.%d").replace(tzinfo=KST)
        except ValueError:
            continue
        rows.append(dict(title=unescape(re.sub("<[^>]+>", "", title[1])).strip(),
                         url="https://www.korea.kr" + path, published_at=when.isoformat()))
    if not rows:
        raise ValueError("Policy list has no dated entries")
    return rows


PRACTICAL = re.compile(
    r"방법|어떻게|언제|필요|조회|확인|신청|오류|안\s*될|줄이|실수|주의|하는 법|"
    r"대상|조건|기한|준비물|환급|취소 수수료|면제|해결|how to|why ", re.I)


def link_key(value):
    """Deduplicate tracking variants without rewriting the original evidence URL."""
    try:
        url = urlsplit(value)
        if url.scheme != "https" or not url.hostname or url.username is not None:
            return None
        params = tuple(sorted((k, v) for k, v in parse_qsl(url.query, keep_blank_values=True)
                              if not k.lower().startswith("utm_") and k.lower() not in {"gclid", "fbclid"}))
        return url.hostname, url.port or 443, url.path, params
    except (ValueError, TypeError):
        return None


def headline_parts(title, source):
    text = " ".join(normalize("NFKC", title).split())
    headline, sep, outlet = text.rpartition(" - ")
    if sep and source.startswith("국내 뉴스 "):
        return headline, outlet.strip(" :") or source
    return text, source


def collect(config, now, fetch=fetch_url):
    """Keep recent headlines as leads only. One feed failure must not block the rest."""
    day = now.astimezone(KST).date()
    if day.weekday() >= 5:
        return {"day": str(day), "status": "OFF", "candidates": []}
    focus = config["focus"][day.weekday()]
    patterns = {topic: re.compile(pattern, re.I) for topic, (_, pattern) in config["topics"].items()}

    def read(pair):
        name, url = pair
        try:
            text = fetch(url)
            rows = policy_items(text) if name == "정책브리핑" else parse_feed(text, url, KST)
            return name, rows, None
        except (ValueError, OSError, ParseError, LookupError, HTTPException, OverflowError) as exc:
            return name, [], type(exc).__name__

    seen, rows, health = set(), [], {}
    with ThreadPoolExecutor(max_workers=5) as pool:
        for name, items, error in pool.map(read, sources(config)):
            health[name] = {"received": len(items), "matched": 0, "error": error}
            health[name]["duplicates"] = 0
            for item in items:
                link = link_key(item.get("url"))
                try:
                    when = datetime.fromisoformat(item.get("published_at", ""))
                except (TypeError, ValueError):
                    continue
                if not link or not when.tzinfo or not now - timedelta(days=14) <= when <= now:
                    continue
                title, publisher = headline_parts(item["title"], name)
                if re.search(r"학교 전기|교육청|산업계|전기차|신제품|사양 유출|출시|특가|"
                             r"\d+% off|deals? of the day|earbuds|specs leak|rumou?r|[0-9]+MP", title, re.I):
                    continue
                key = re.sub(r"[^가-힣a-z0-9]", "", title.split(" - ")[0].casefold())
                if not key:
                    continue
                if key in seen or link in seen:
                    health[name]["duplicates"] += 1
                    continue
                topics = [k for k, pattern in patterns.items() if pattern.search(title)]
                if not topics:
                    continue
                topic = next((k for k in focus if k in topics), topics[0])
                seen.update((key, link))
                health[name]["matched"] += 1
                rows.append(dict(topic=topic, source=name, publisher=publisher, title=title[:240], url=item["url"],
                                 published_at=when.astimezone(KST).isoformat(), in_focus=topic in focus))
    rows.sort(key=lambda x: x["published_at"], reverse=True)
    # Prefer practical questions over product announcements of equal relevance.
    rows.sort(key=lambda row: not PRACTICAL.search(row["title"]))
    # Re-evaluate after each pick. A syndicator can appear in several search feeds.
    # Keep all other leads for the underrepresented-category pass.
    counts, publishers = {}, {}
    first = []

    def priority(row):
        return (max(counts.get(row["topic"], 0), publishers.get(row["publisher"], 0) // 2),
                not row["in_focus"], not PRACTICAL.search(row["title"]),
                publishers.get(row["publisher"], 0))

    while rows and len(first) < 18:
        pick = min(rows, key=priority)
        rows.remove(pick)
        first.append(pick)
        for counter, key in ((counts, pick["topic"]), (publishers, pick["publisher"])):
            counter[key] = counter.get(key, 0) + 1
    rows = first + rows
    for row in rows:
        row["signal"] = ("trend" if row["source"] == "Google 트렌드 한국" else
                         "policy" if row["source"] == "정책브리핑" else "lead")
    return dict(day=str(day), fetched_at=now.isoformat(), focus=focus, sources=health,
                status="REVIEW_REQUIRED" if rows else "DIRECT_RESEARCH_REQUIRED", candidates=rows)


def recurring_leads(data):
    """Surface year-round needs even when not mentioned in the news."""
    rows = []
    for entry in data["keywords"].values():
        annual = entry.get("google_annual", {})
        if annual.get("months_at_half_peak", 0) >= 8:
            rows.append(dict(keyword=entry["keyword"], signal="google_kr_annual",
                             months=annual["months_at_half_peak"], url=annual["url"]))
    return sorted(rows, key=lambda r: (-r["months"], r["keyword"]))


def main():
    config = json.loads((ROOT / "config/life_sources.json").read_text())
    result = collect(config, datetime.now(KST))
    if result["status"] != "OFF":
        data = observations(ROOT / ".local-drafts", datetime.fromisoformat(result["day"]).date())
        result["recurring"] = recurring_leads(data)
        google = google_discovery.run("life", datetime.fromisoformat(result["day"]).date())
        result["google_status"] = google["status"]
        result["google_count"] = len(google["candidates"])
    target = ROOT / ".local-drafts" / "life-inbox" / (result["day"] + ".json")
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_suffix(".tmp")
    temp.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    temp.replace(target)
    print(json.dumps({"status": result["status"], "path": str(target.relative_to(ROOT)),
                      "counts": {k: v["matched"] for k, v in result.get("sources", {}).items()},
                      "google_count": result.get("google_count", 0), "recurring": len(result.get("recurring", [])), "candidates": len(result["candidates"])}, ensure_ascii=False))


if __name__ == "__main__":
    main()
