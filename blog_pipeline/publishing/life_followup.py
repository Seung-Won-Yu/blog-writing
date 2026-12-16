"""Private distribution drafts and follow-up dates based on Tistory publication."""
import argparse
import datetime as dt
import json
import re
from zoneinfo import ZoneInfo
from xml.etree.ElementTree import ParseError
from http.client import HTTPException

from ..collection.collect_news import fetch_url, parse_feed
from ..collection.search_demand import ROOT
from .market import TARGETS
from .tistory_category import CATEGORIES

RSS = "https://won0322.tistory.com/rss"
KST = ZoneInfo("Asia/Seoul")
INTERVALS = (7, 28, 90)


def reconcile(records, items, today):
    for record in records.values():
        if record.get("published_on"):
            continue
        matches = [i for i in items if i["title"].strip() == record["title"].strip()
                   and re.fullmatch(r"https://won0322\.tistory\.com/\d+/?", i["url"])]
        if len(matches) != 1 or not matches[0].get("published_at"):
            continue
        stamp = dt.datetime.fromisoformat(matches[0]["published_at"])
        if stamp.tzinfo is None:
            continue
        day = stamp.astimezone(KST).date()
        if record["draft_date"] <= str(day) <= str(today):
            record.update(url=matches[0]["url"], published_on=str(day))


def schedule(records, today):
    checks = []
    for draft, record in records.items():
        if not record.get("published_on"):
            continue
        day = dt.date.fromisoformat(record["published_on"])
        for n in INTERVALS:
            due = day + dt.timedelta(days=n)
            if not record.get("measurements", {}).get(str(n)):
                checks.append(dict(draft=draft, url=record["url"], after_days=n, date=str(due), due=today >= due))
    return sorted(checks, key=lambda check: check["date"])


def prepare(root, records, draft, group):
    if not re.fullmatch(r"[0-9A-Za-z_-]+", draft) or group not in TARGETS:
        raise ValueError("Provide a valid draft ID and group")
    meta = json.loads((root / "docs/tistory" / (draft + ".json")).read_text())
    if meta["draft_id"] != draft or not meta["publish_ready"]:
        raise ValueError("Only prepare reviewed drafts")
    if meta.get("tistory_category") and meta["tistory_category"] != CATEGORIES[group]:
        raise ValueError("Follow-up group differs from the exported Tistory category")
    record = dict(group=group, title=meta["title"], draft_date=meta["publish_date"])
    if draft in records and any(records[draft].get(k) != v for k, v in record.items()):
        raise ValueError("Check the existing record before changing its identity")
    records.setdefault(draft, record)
    path = root / ".local-drafts/threads" / (draft + ".md")
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        lines = [re.sub(r"^(?:\d+\. |직접 얻는 결과: *)", "", s) for s in meta.get("key_summary", [])]
        path.write_text("\n\n".join([meta["title"], *lines, "{{public_url}}"]) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare")
    parser.add_argument("--group", choices=TARGETS)
    parser.add_argument("--sync", action="store_true")
    args = parser.parse_args()
    today = dt.datetime.now(KST).date()
    path = ROOT / ".local-drafts/followup.json"
    records = json.loads(path.read_text()) if path.exists() else {}
    if args.prepare:
        prepare(ROOT, records, args.prepare, args.group)
    status = "LOCAL"
    if args.sync:
        try:
            reconcile(records, parse_feed(fetch_url(RSS), RSS), today)
            status = "RSS_CHECKED"
        except (OSError, HTTPException, ValueError, ParseError):
            status = "RSS_UNAVAILABLE"
    if args.sync or args.prepare:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n")
        tmp.replace(path)
        for key, entry in records.items():
            copy = path.parent / "threads" / (key + ".md")
            if entry.get("url") and copy.is_file():
                body = copy.read_text()
                if "{{public_url}}" in body:
                    copy.write_text(body.replace("{{public_url}}", entry["url"]))
    print(json.dumps(dict(status=status, waiting=[k for k, r in records.items() if not r.get("published_on")],
                          checks=schedule(records, today)), ensure_ascii=False))


if __name__ == "__main__":
    main()
