"""Read-only routing for the dated weekday editorial schedule."""

from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from ..trial import LIFE_START, REVIEW, slot


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PLAN = ROOT / "config/content_growth_trial.json"
WEEKDAYS = (
    "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"
)


def plan_for_day(plan, day):
    """Select a mode and at most one unfinished refresh; never publish or mutate."""
    started = dt.date.fromisoformat(plan["started_on"])
    review = dt.date.fromisoformat(plan["review_on"])
    observed = dt.date.fromisoformat(plan["evidence_observed_on"])
    if review <= started:
        raise ValueError("review_on must follow started_on")
    modes = plan["weekday_modes"]
    trial_modes = dict(zip(WEEKDAYS, (
        "new_article", "refresh_existing", "new_article", "refresh_existing",
        "new_article", "off", "off",
    )))
    if "weekday_modes_from" in plan:
        effective = dt.date.fromisoformat(plan["weekday_modes_from"])
        if effective < started or modes != dict(zip(WEEKDAYS, ["new_article"] * 5 + ["off"] * 2)):
            raise ValueError("Expected five new weekday slots from the transition date")
        if day < effective:
            modes = trial_modes
    elif modes != trial_modes:
        raise ValueError("Expected three new articles and two refresh slots, weekdays only")
    mode = modes[WEEKDAYS[day.weekday()]] if day >= started else "off"
    age = (day - observed).days
    evidence_fresh = -1 <= age <= 30
    result = {
        "day": day.isoformat(),
        "mode": mode,
        "started_on": started.isoformat(),
        "review_on": review.isoformat(),
        "review_due": day >= review,
        "evidence_fresh": evidence_fresh,
        "evidence_note": (
            "Page totals, not query-page metrics; verify the selected page's queries."
            if evidence_fresh else
            "Refresh Search Console evidence; do not present the old snapshot as current."
        ),
        "target": None,
        "selection_command": "sh scripts/blog-env python3 -m blog_pipeline.publishing.selection_worklist --today",
    }
    # Keep the original refresh trial and its queue available for historical dates.
    if day >= LIFE_START and "weekday_modes_from" in plan:
        result.update(started_on=str(LIFE_START), review_on=str(REVIEW), review_due=day >= REVIEW,
                      trial_slot=slot(day), performance_command="sh scripts/blog-env python3 -m blog_pipeline.publishing.trial_report")
    if mode == "new_article" and "weekday_modes_from" in plan and day >= effective:
        result.update(
            collection_command=("sh scripts/blog-env python3 -m blog_pipeline.collection.collect_it"
                                if day.weekday() == 4 else "sh scripts/blog-env python3 -m blog_pipeline.collection.collect_life"),
            editorial_lane="developer_insight" if day.weekday() == 4 else "life",
            selection_command="sh scripts/blog-env python3 -m blog_pipeline.publishing.selection_worklist --today --market-only",
            selection_state="DISCOVERY_REQUIRED",
            evidence_scope="external_market",
            next_action="Check Korean Google suggestions, trends, the first organic results and two competing pages. Require an original comparison and reader takeaway. "
                        "Check selection_worklist for current query freshness and three rejected questions before refresh.",
        )
    if mode != "refresh_existing":
        return result

    queue = plan.get("refresh_queue", [])
    eligible = []
    for item in queue:
        if item.get("status") not in {"planned", "in_progress"}:
            continue
        url = urlsplit(item["page_url"])
        path = Path(item["source"])
        if (
            url.scheme != "https" or url.netloc != "won0322.tistory.com"
            or not url.path.strip("/").isdigit() or url.query or url.fragment
            or path.is_absolute() or ".." in path.parts
            or len(path.parts) != 3 or path.parts[:2] not in {
                ("data", "days"), ("data", "automation_cases"), ("data", "guides")
            } or path.suffix != ".json"
        ):
            raise ValueError("Invalid refresh target URL or source path")
        eligible.append(item)
    if eligible:
        result["target"] = min(
            eligible,
            key=lambda item: (item["status"] != "in_progress", item["priority"]),
        )
    else:
        result["selection_required"] = True
        result["selection_state"] = "DISCOVERY_REQUIRED"
        result["next_action"] = (
            "Run selection_command to discover another existing page across ALL observed "
            "queries and preserved sources. A null target is not completion. Review pending "
            "handoffs without rewriting them; do not replace this slot with a new article."
        )
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, default=DEFAULT_PLAN)
    dates = parser.add_mutually_exclusive_group()
    dates.add_argument("--today", action="store_true")
    dates.add_argument("--day", type=dt.date.fromisoformat)
    args = parser.parse_args(argv)
    day = args.day or dt.datetime.now(ZoneInfo("Asia/Seoul")).date()
    plan = json.loads(args.plan.read_text(encoding="utf-8"))
    print(json.dumps(plan_for_day(plan, day), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
