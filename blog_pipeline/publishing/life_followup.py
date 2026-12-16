"""Private distribution drafts and follow-up dates based on Tistory publication."""
import argparse
import datetime as dt
import json
from html import unescape
import re
from pathlib import Path
from zoneinfo import ZoneInfo
from xml.etree.ElementTree import ParseError
from http.client import HTTPException

from ..collection.collect_news import fetch_url, parse_feed
from ..collection.search_demand import ROOT
from .market import TARGETS, IT_GROUP, LIFETIMES
from ..collection.search_demand import LIFE_START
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


def check_proof(root, draft, market):
    """Validate the private reproduction notes against the actual reader-facing HTML."""
    track = market["track"]
    folder = "it-proof" if track == "it" else "life-proof"
    proof = json.loads((root / ".local-drafts" / folder / (draft + ".json")).read_text())
    fields = ["input", "variable", "before", "after", "decision", "limits"]
    research = track == "it" and market.get("evidence_mode") == "research"
    if track == "it":
        if (market.get("evidence_mode") not in ("research", "run")
                or proof.get("evidence_mode") != market["evidence_mode"]
                or proof.get("study_url") != market["study_url"]):
            raise ValueError("Match the selected agent method and study")
        fields += ["metric", "scope", "artifact"]
    if track == "experiment" or (track == "it" and not research):
        fields += ["environment", "command", "output"]
    if track == "it" and not research:
        fields += ["failure", "recovery"]
    if (proof.get("draft_id") != draft or proof.get("track") != track
            or proof.get("keyword") != market["keyword"]
            or not all(isinstance(proof.get(k), str) and proof[k].strip() for k in fields)
            or (track == "it" and not research and proof["output"].strip() == proof["failure"].strip())):
        raise ValueError("Record technical results and comparison evidence before handoff")

    def compact(text):
        return "".join(text.split())

    html = (root / "docs/tistory" / (draft + ".html")).read_text()
    body = compact(unescape(re.sub(r"<[^>]+>", " ", html)))
    if track == "it":
        links = re.findall(r"""href=["']([^"']+)["']""", unescape(html))
        if proof["study_url"] not in links or compact(proof["metric"]) not in body:
            raise ValueError("Cite the actual study and metric in the exported article")
    quotes = [compact(proof[k]) for k in ("before", "after", "decision", "limits")]
    if len(set(quotes)) != len(quotes) or not all(len(q) >= 6 and q in body for q in quotes):
        raise ValueError("Include both results, reader decision and limitations in the exported article")


def prepare(root, records, draft, group, review=None):
    if not re.fullmatch(r"[0-9A-Za-z_-]+", draft) or group not in TARGETS:
        raise ValueError("Provide a valid draft ID and group")
    meta = json.loads((root / "docs/tistory" / (draft + ".json")).read_text())
    if meta["draft_id"] != draft or not meta["publish_ready"]:
        raise ValueError("Only prepare reviewed drafts")
    if meta.get("tistory_category") and meta["tistory_category"] != CATEGORIES[group]:
        raise ValueError("Follow-up group differs from the exported Tistory category")
    record = dict(group=group, title=meta["title"], draft_date=meta["publish_date"])
    day = dt.date.fromisoformat(record["draft_date"])
    if day >= LIFE_START and (draft not in records or review is not None):
        from .selection_worklist import worklist, review_result
        if not review:
            raise ValueError("Provide --review with the validated selection file")
        plan = json.loads((root / "config/content_growth_trial.json").read_text())
        selected = review_result(worklist(plan, day, root=root), review).get("target", {})
        market = selected.get("market", {})
        expected = ("data/automation_cases/" if group == IT_GROUP else "data/days/") + str(day) + ".json"
        if (market.get("group") != group or market.get("lifetime") not in LIFETIMES
                or selected.get("source") != expected
                or json.loads((root / expected).read_text()).get("draft_id") != draft):
            raise ValueError("Draft, group or source does not match selection")
        record.update(lifetime=market["lifetime"], cluster=market["cluster"], keyword=market["keyword"])
        check_proof(root, draft, market)
        record["track"] = market["track"]
        if group == IT_GROUP:
            record.update(agent_field=market["agent_field"], evidence_mode=market["evidence_mode"])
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
    parser.add_argument("--review", type=Path)
    parser.add_argument("--sync", action="store_true")
    args = parser.parse_args()
    today = dt.datetime.now(KST).date()
    path = ROOT / ".local-drafts/followup.json"
    records = json.loads(path.read_text()) if path.exists() else {}
    if args.prepare:
        prepare(ROOT, records, args.prepare, args.group, json.loads(args.review.read_text()) if args.review else None)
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
