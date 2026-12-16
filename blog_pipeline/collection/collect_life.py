"""Weekday discovery for Haru. Public feed requests never include private queries."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from html import unescape
import json
import re
from urllib.parse import quote
from http.client import HTTPException
from zoneinfo import ZoneInfo

from xml.etree.ElementTree import ParseError

from .collect_news import fetch_url, parse_feed
from .search_demand import ROOT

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
            for item in items:
                if not item["published_at"] or not item["url"].startswith("https://"):
                    continue
                when = datetime.fromisoformat(item["published_at"])
                if not now - timedelta(days=14) <= when <= now:
                    continue
                title = item["title"]
                if re.search(r"학교 전기|교육청|산업계|전기차|신제품|사양 유출|출시|특가|"
                             r"\d+% off|deals? of the day|earbuds|specs leak|rumou?r|[0-9]+MP", title, re.I):
                    continue
                key = re.sub(r"[^가-힣a-z0-9]", "", title.split(" - ")[0].casefold())
                if not key or key in seen or item["url"] in seen:
                    continue
                topics = [k for k, pattern in patterns.items() if pattern.search(title)]
                if not topics:
                    continue
                topic = next((k for k in focus if k in topics), topics[0])
                seen.update((key, item["url"]))
                health[name]["matched"] += 1
                rows.append(dict(topic=topic, source=name, title=title[:240], url=item["url"],
                                 published_at=item["published_at"], in_focus=topic in focus))
    rows.sort(key=lambda x: x["published_at"], reverse=True)
    # Prefer practical questions over product announcements of equal relevance.
    rows.sort(key=lambda x: not re.search("방법|어떻게|언제|필요|조회|확인|신청|오류|안될|줄이|실수|주의|하는 법|how to|why ", x["title"], re.I))
    # Interleave topics and publishers so one launch cannot fill the front page.
    counts, publishers = {}, {}
    for row in rows:
        topic, publisher = row["topic"], row["source"]
        row["rank_group"] = max(counts.get(topic, 0), publishers.get(publisher, 0) // 2)
        counts[topic] = counts.get(topic, 0) + 1
        publishers[publisher] = publishers.get(publisher, 0) + 1
    rows.sort(key=lambda x: (x["rank_group"], not x["in_focus"]))
    for row in rows:
        del row["rank_group"]
        row["signal"] = ("trend" if row["source"] == "Google 트렌드 한국" else
                         "policy" if row["source"] == "정책브리핑" else "lead")
    return dict(day=str(day), fetched_at=now.isoformat(), focus=focus, sources=health,
                status="REVIEW_REQUIRED" if rows else "DIRECT_RESEARCH_REQUIRED", candidates=rows)


def main():
    config = json.loads((ROOT / "config/life_sources.json").read_text())
    result = collect(config, datetime.now(KST))
    target = ROOT / ".local-drafts" / "life-inbox" / (result["day"] + ".json")
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_suffix(".tmp")
    temp.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    temp.replace(target)
    print(json.dumps({"status": result["status"], "path": str(target.relative_to(ROOT)),
                      "counts": {k: v["matched"] for k, v in result.get("sources", {}).items()},
                      "candidates": len(result["candidates"])}, ensure_ascii=False))


if __name__ == "__main__":
    main()
