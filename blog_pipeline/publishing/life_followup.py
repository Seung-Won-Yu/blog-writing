"""Private distribution drafts and follow-up dates based on Tistory publication."""
import argparse
import datetime as dt
import json
import hashlib
import re
from pathlib import Path
from zoneinfo import ZoneInfo
from xml.etree.ElementTree import ParseError
from http.client import HTTPException

from ..collection.collect_news import fetch_url, parse_feed
from ..collection.search_demand import ROOT
from .editorial_format import story_heading
from .writing import check_copy, editing_notes
from .voice import check_voice, greeting_notes
from ..editorial_assignment import check_assignment_copy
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


def check_proof(root, draft, market, *, html=None, official_url=None, require_plan=False, intro=None):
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
    else:
        fields.append("reader_check")
    if track == "experiment" or (track == "it" and not research):
        fields += ["environment", "command", "output"]
    if track == "it" and not research:
        fields += ["failure", "recovery"]
    missing = [k for k in fields if not isinstance(proof.get(k), str) or not proof[k].strip()]
    if missing:
        raise ValueError("비공개 검증 기록에 필요한 항목 " + ", ".join(missing))
    if (proof.get("draft_id") != draft or proof.get("track") != track
            or proof.get("keyword") != market["keyword"]
            or (track == "it" and not research and proof["output"].strip() == proof["failure"].strip())):
        raise ValueError("Record technical results and comparison evidence before handoff")

    from .export_tistory import ANSWER_FIRST_FROM
    if html is None:
        html = (root / "docs/tistory" / (draft + ".html")).read_text()
    check_copy(html, proof, official_url, reader_case=market["reader_case"], require_plan=require_plan, intro=intro,
               answer_first=draft[:10] >= ANSWER_FIRST_FROM)


def check_selected(root, day, draft, group, review, *, source_only=False):
    from .selection_worklist import worklist, review_result
    if not re.fullmatch(r"[0-9A-Za-z_-]+", draft):
        raise ValueError("Provide a valid draft ID")
    if not review or day < LIFE_START:
        raise ValueError("Provide --review with the validated selection file")
    plan = json.loads((root / "config/content_growth_trial.json").read_text())
    expected = ("data/automation_cases/" if group == IT_GROUP else "data/days/") + str(day) + ".json"
    source = json.loads((root / expected).read_text())
    manual_it = (group == IT_GROUP and day.weekday() < 4
                 and source.get("publication_mode") == "manual_extra")
    result = review_result(worklist(plan, day, root=root, manual_it=manual_it), review)
    selected = result.get("target", {})
    market = selected.get("market", {})
    if (market.get("group") != group or market.get("lifetime") not in LIFETIMES
            or selected.get("source") != expected):
        raise ValueError("Draft, group or source does not match selection. " + result.get("reason", ""))
    if (source.get("draft_id") != draft or source.get("publish_date") != str(day)
            or source.get("editorial", {}).get("market_group") != group
            or source.get("editorial", {}).get("search_demand") != selected["external_demand"]):
        raise ValueError("선정한 질문·공식 근거와 원고의 editorial.search_demand, market_group 및 원고 ID·날짜를 대조하세요.")
    if not story_heading(source):
        raise ValueError("신규 원고의 editorial.story_heading에 첫 장면의 소제목을 넣으세요.")
    if group == IT_GROUP:
        verification = source.get("verification", {})
        expected_mode = "executed" if market["evidence_mode"] == "run" else "source_research"
        if verification.get("mode") != expected_mode or market["study_url"] not in verification.get("source_urls", []):
            raise ValueError("금요일 verification.mode 및 source_urls를 선정한 검증 방식·연구와 맞추세요.")
    if source_only:
        from .export_tistory import render_post
        html = render_post(draft, source)
    else:
        html = (root / "docs/tistory" / (draft + ".html")).read_text()
    check_voice(root, day, source)
    check_assignment_copy(result["writing_brief"].get("assignment"), html)
    require_plan = day >= dt.date(2026, 12, 18)
    editorial = source["editorial"]
    check_proof(root, draft, market, html=html, official_url=selected["external_demand"]["official_url"],
                require_plan=require_plan, intro=editorial if require_plan or "greeting" in editorial else None)
    return market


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
    if day >= LIFE_START:
        html = root / "docs/tistory" / (draft + ".html")
        digest = hashlib.sha256(html.read_bytes()).hexdigest()
        previous = records.get(draft, {})
        if not review and previous.get("reviewed_html") == digest:
            market = previous
        else:
            market = check_selected(root, day, draft, group, review)
        record.update(lifetime=market["lifetime"], cluster=market["cluster"], keyword=market["keyword"])
        record["track"] = market["track"]
        if group == IT_GROUP:
            record.update(agent_field=market["agent_field"], evidence_mode=market["evidence_mode"])
    if draft in records and any(records[draft].get(k) != v for k, v in record.items()):
        raise ValueError("Check the existing record before changing its identity")
    records.setdefault(draft, record)
    if day >= LIFE_START:
        records[draft]["reviewed_html"] = digest
    path = root / ".local-drafts/threads" / (draft + ".md")
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        lines = [re.sub(r"^(?:\d+\. |직접 얻는 결과: *)", "", s) for s in meta.get("key_summary", [])]
        path.write_text("\n\n".join([meta["title"], *lines, "{{public_url}}"]) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--prepare")
    action.add_argument("--check-source", type=dt.date.fromisoformat, metavar="YYYY-MM-DD")
    parser.add_argument("--group", choices=TARGETS)
    parser.add_argument("--review", type=Path)
    parser.add_argument("--sync", action="store_true")
    args = parser.parse_args()
    today = dt.datetime.now(KST).date()
    if args.check_source:
        if not args.review or not args.group or args.sync:
            parser.error("--check-source requires --review and --group without --sync")
        folder = "automation_cases" if args.group == IT_GROUP else "days"
        source = json.loads((ROOT / "data" / folder / (str(args.check_source) + ".json")).read_text())
        draft = source["draft_id"]
        market = check_selected(ROOT, args.check_source, draft, args.group,
                                json.loads(args.review.read_text()), source_only=True)
        notes = greeting_notes(ROOT, args.check_source, source) + editing_notes(source, market)
        print(json.dumps(dict(status="SOURCE_CHECKED", draft_id=draft, edit_notes=notes), ensure_ascii=False))
        return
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
