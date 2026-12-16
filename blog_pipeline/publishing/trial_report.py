"""Private four-week comparison from two date-bounded, unfiltered Search Console exports."""
import argparse
import csv
import datetime as dt
import hashlib
import io
import json
from pathlib import Path
from statistics import median
from zipfile import ZipFile
from zoneinfo import ZoneInfo

from ..collection.search_demand import PROPERTY, ROOT
from ..trial import LIFE_START, REVIEW, PERIOD, TARGETS
from .life_followup import INTERVALS

WINDOWS = {"baseline": LIFE_START - PERIOD, "trial": LIFE_START}
PRIVATE = Path(".local-drafts/search-demand/lab-2026-12")
ONE = dt.timedelta(days=1)
OPTIONAL = ("returning_visitors", "related_clicks", "tool_uses", "github_clicks")


def counts(clicks, impressions):
    if any(type(x) is not int or x < 0 for x in (clicks, impressions)) or clicks > impressions:
        raise ValueError("Check clicks and impressions")
    return dict(clicks=clicks, impressions=impressions,
                ctr_pct=round(100 * clicks / impressions, 3) if impressions else None)


def read_table(archive, headers):
    tables = []
    for info in archive.infolist():
        if not info.filename.lower().endswith(".csv"):
            continue
        if info.file_size > 5_000_000:
            raise ValueError("Oversized CSV")
        rows = csv.reader(io.StringIO(archive.read(info).decode("utf-8-sig")))
        head = next(rows, [])
        if not head or head[0] not in headers:
            continue
        if head[1:3] not in (["Clicks", "Impressions"], ["클릭수", "노출"], ["클릭수", "노출수"]):
            raise ValueError("Expected single-period Search Console export")
        data = {}
        for row in rows:
            if len(row) != len(head) or not row[0] or row[0] in data:
                raise ValueError("Missing or duplicate key in export")
            data[row[0]] = counts(int(row[1]), int(row[2]))
        tables.append(data)
    if len(tables) != 1:
        raise ValueError(f"Expected one table for {headers}")
    return tables[0]


def read_export(path, start, today):
    if today < start + PERIOD:
        raise ValueError("Wait for the full 28 days and final data")
    with ZipFile(path) as archive:
        chart = read_table(archive, ("Date", "날짜"))
        queries = read_table(archive, ("Top queries", "인기 검색어"))
        pages = read_table(archive, ("Top pages", "인기 페이지", "상위 페이지"))
    if set(chart) != {str(start + i * ONE) for i in range(PERIOD.days)}:
        raise ValueError("Dates do not match the exact 28-day window")
    if not pages or any(not url.startswith(PROPERTY) for url in pages):
        raise ValueError("Check property and page filters")
    # Chart totals include anonymized demand. Do not sum query or page rows for site totals.
    total = counts(sum(r["clicks"] for r in chart.values()), sum(r["impressions"] for r in chart.values()))
    return dict(property=PROPERTY, start=str(start), end=str(start + PERIOD - ONE),
                sha256=hashlib.sha256(path.read_bytes()).hexdigest(), total=total, pages=pages,
                queries=sorted(q for q, row in queries.items() if row["impressions"]))


def archive_export(folder, key, path, today):
    data = read_export(path, WINDOWS[key], today)
    target = folder / (key + ".json")
    if target.exists():
        if json.loads(target.read_text()) != data:
            raise ValueError("A different export is already archived for this window")
        return
    with target.open("x") as stream:
        json.dump(data, stream, ensure_ascii=False)


def build_report(records, exports, today, extra=None):
    extra = extra or {}
    result = {"windows": {}, "tracks": {}, "waiting": [], "late": [], "pages": {}}
    for name, start in WINDOWS.items():
        data = exports.get(name)
        end = start + PERIOD - ONE
        if data and (data["start"] != str(start) or data["end"] != str(end)
                     or data["property"] != PROPERTY or today <= end):
            raise ValueError("Invalid comparison window")
        row = dict(start=str(start), end=str(end), status="OPEN" if today <= end else "NEEDS_EXPORT")
        if data:
            row.update(data["total"], status="VERIFIED_EXPORT", visible_queries=len(data["queries"]))
        optional = extra.get(name, {})
        if optional and (optional.get("start") != str(start) or optional.get("end") != str(end)
                         or not optional.get("source") or today <= end):
            raise ValueError("Verify the optional metrics source and period")
        for k in OPTIONAL:
            value = optional.get(k)
            if value is not None and (type(value) is not int or value < 0):
                raise ValueError("Invalid optional metric")
            row[k] = value
        result["windows"][name] = row
    if all(k in exports for k in WINDOWS):
        before, after = result["windows"].values()
        result["delta"] = {k: round(after[k] - before[k], 3) if None not in (before[k], after[k]) else None
                           for k in ("clicks", "impressions", "ctr_pct", *OPTIONAL)}
        result["new_visible_queries"] = len(set(exports["trial"]["queries"]) - set(exports["baseline"]["queries"]))
    for track, target in TARGETS.items():
        cohort = []
        selected = {d: r for d, r in records.items() if r.get("track") == track
                    and str(LIFE_START) <= r["draft_date"] < str(REVIEW) and r["draft_date"] <= str(today)}
        for draft, record in selected.items():
            if not record.get("published_on") or record["published_on"] > str(today):
                result["waiting"].append(draft)
                continue
            published = dt.date.fromisoformat(record["published_on"])
            if published >= REVIEW:
                result["late"].append(draft)
                continue
            url = record["url"].rstrip("/")
            if not url.startswith(PROPERTY) or not url[len(PROPERTY):].isdigit() or url in result["pages"] or str(published) < record["draft_date"]:
                raise ValueError("Check publication date and unique Tistory URL")
            cohort.append(record)
            pages = exports.get("trial", {}).get("pages", {})
            result["pages"][url] = dict(track=track, published_on=str(published),
                                        window_metrics=pages.get(url, pages.get(url + "/")))
            if track == "it":
                result["pages"][url].update(agent_field=record.get("agent_field"),
                                            evidence_mode=record.get("evidence_mode"))
        ages = {}
        for n in INTERVALS:
            due = 0
            values = []
            for record in cohort:
                start = dt.date.fromisoformat(record["published_on"])
                if today < start + n * ONE:
                    continue
                due += 1
                item = record.get("measurements", {}).get(str(n))
                if not item:
                    continue
                if (item.get("source") != "GSC" or item.get("url") != record["url"]
                        or item.get("start") != str(start) or item.get("end") != str(start + (n-1)*ONE)):
                    raise ValueError("Page measurements must match the URL and its first N days")
                values.append(counts(item["clicks"], item["impressions"]))
            ages[str(n)] = dict(due=due, measured=len(values),
                                **{f"median_{k}": median(v[k] for v in values) if values else None
                                   for k in ("clicks", "impressions")})
        result["tracks"][track] = dict(target=target, prepared=len(selected), published=len(cohort), ages=ages)
    result["status"] = "COMPARED" if "delta" in result else "PENDING"
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in WINDOWS:
        parser.add_argument("--" + key, type=Path)
    parser.add_argument("--confirmed-unfiltered-web", action="store_true")
    args = parser.parse_args()
    today = dt.datetime.now(ZoneInfo("Asia/Seoul")).date()
    folder = ROOT / PRIVATE
    folder.mkdir(parents=True, exist_ok=True)
    exports = {}
    for key in WINDOWS:
        path = getattr(args, key)
        if path:
            if not args.confirmed_unfiltered_web:
                parser.error("Confirm the property, Web search, no filters, and finalized dates first")
            archive_export(folder, key, path, today)
        saved = folder / (key + ".json")
        if saved.exists():
            exports[key] = json.loads(saved.read_text())
    followup = ROOT / ".local-drafts/followup.json"
    extra = folder / "optional.json"
    report = build_report(json.loads(followup.read_text()) if followup.exists() else {}, exports, today,
                          json.loads(extra.read_text()) if extra.exists() else {})
    content = json.dumps(report, ensure_ascii=False, indent=2)
    target = folder / f"report-{today}.json"
    tmp = target.with_suffix(".tmp")
    tmp.write_text(content + "\n")
    tmp.replace(target)
    print(content)


if __name__ == "__main__":
    main()
