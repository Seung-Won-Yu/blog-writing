"""Read observed Search Console queries before choosing editorial topics.

Snapshots contain query totals only. They never imply a query-page join,
market search volume, or permission to create a competing article.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo


ROOT = Path(__file__).resolve().parents[2]
POLICY_START = dt.date(2026, 10, 29)
PROPERTY = "https://won0322.tistory.com/"
MAX_AGE_DAYS = 30
LIFE_START = dt.date(2026, 12, 17)


def private_snapshot_path(reference, *, root=ROOT):
    path = Path(str(reference))
    if len(path.parts) != 3 or path.parts[:2] != ('data', 'search_demand') or path.suffix != '.json':
        raise ValueError('Invalid search demand snapshot path')
    dt.date.fromisoformat(path.stem)
    target = (Path(root) / '.local-drafts/search-demand' / path.name).resolve()
    if not target.is_relative_to(Path(root).resolve() / '.local-drafts/search-demand'):
        raise ValueError('Private search snapshot leaves its local directory')
    return target


def snapshot_digest(snapshot):
    return hashlib.sha256(json.dumps(snapshot, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def load_snapshot(reference, *, root=ROOT, prefer_private=True):
    path = Path(str(reference))
    if (
        len(path.parts) != 3
        or path.parts[:2] != ("data", "search_demand")
        or path.suffix != ".json"
        or path.is_absolute()
    ):
        raise ValueError("Invalid search demand snapshot path")
    dt.date.fromisoformat(path.stem)
    resolved = (Path(root) / path).resolve()
    if not resolved.is_relative_to(Path(root).resolve()):
        raise ValueError("Search demand snapshot leaves repository")
    public = json.loads(resolved.read_text(encoding="utf-8"))
    private = private_snapshot_path(reference, root=root)
    if prefer_private and private.is_file():
        raw = json.loads(private.read_text(encoding='utf-8'))
        if public.get('metric_scope') != 'selected_query_presence' or snapshot_digest(raw) != public.get('private_snapshot_sha256'):
            raise ValueError('Local search data does not match its public evidence receipt')
        return raw
    return public


def validate_observation(snapshot, day, *, scope='query'):
    if (
        snapshot.get("source") != "Google Search Console"
        or snapshot.get("property") != PROPERTY
        or snapshot.get("metric_scope") != scope
        or snapshot.get("search_type") != "web"
    ):
        raise ValueError("Expected this site's observed web-search query totals")
    observed = dt.datetime.fromisoformat(snapshot["observed_at"].replace("Z", "+00:00"))
    if observed.tzinfo is None:
        raise ValueError("Observation needs a timezone")
    observed_day = observed.astimezone(ZoneInfo("Asia/Seoul")).date()
    current = snapshot["current_period"]
    previous = snapshot["previous_period"]
    start, end = (dt.date.fromisoformat(current[k]) for k in ("start", "end"))
    old_start, old_end = (dt.date.fromisoformat(previous[k]) for k in ("start", "end"))
    if (
        start > end or old_start > old_end
        or end - start != old_end - old_start
        or old_end >= start or end > observed_day
        or not 0 <= (day - observed_day).days <= MAX_AGE_DAYS
        or not 0 <= (day - end).days <= MAX_AGE_DAYS
    ):
        raise ValueError("Search observation is stale, future-dated or not comparable")


def observed_queries(snapshot, day):
    """Only a full local observation can drive exhaustive selection or ranking."""
    validate_observation(snapshot, day)
    rows = snapshot.get("queries")
    if not isinstance(rows, list):
        raise ValueError("Missing observed query rows")
    result, seen = [], set()
    metrics = ("current_clicks", "previous_clicks", "current_impressions", "previous_impressions")
    for row in rows:
        query = " ".join(str(row.get("query") or "").split())
        if not query or query.casefold() in seen:
            raise ValueError("Empty or duplicate observed query")
        seen.add(query.casefold())
        if any(type(row.get(k)) is not int or row[k] < 0 for k in metrics):
            raise ValueError("Query metrics must be observed nonnegative integers")
        if any(row[f"{p}_clicks"] > row[f"{p}_impressions"] for p in ("current", "previous")):
            raise ValueError("Clicks cannot exceed impressions")
        if query.casefold().startswith("site:") or not row["current_impressions"]:
            continue
        result.append({"query": query, **{k: row[k] for k in metrics}})
    return sorted(result, key=lambda r: (r["current_clicks"], r["current_impressions"]), reverse=True)


def receipt_queries(snapshot, day):
    """Public receipts prove selected query presence, never numerical metrics."""
    validate_observation(snapshot, day, scope='selected_query_presence')
    allowed = {'source', 'property', 'metric_scope', 'search_type', 'observed_at',
               'current_period', 'previous_period', 'private_snapshot_sha256', 'queries'}
    if set(snapshot) != allowed or not re.fullmatch(r'[0-9a-f]{64}', snapshot.get('private_snapshot_sha256', '')):
        raise ValueError('Invalid privacy-safe query receipt')
    if any(set(snapshot[k]) != {'start', 'end'} for k in ('current_period', 'previous_period')):
        raise ValueError('A public receipt cannot contain extra period metrics')
    rows = snapshot.get('queries')
    if not isinstance(rows, list):
        raise ValueError('Missing selected query receipt')
    seen = set()
    for row in rows:
        if not isinstance(row, dict) or set(row) != {'query', 'observed'}:
            raise ValueError('A public receipt cannot contain raw metrics')
        query = row.get('query')
        if not isinstance(query, str) or not query.strip() or query.casefold() in seen or row['observed'] is not True or query.casefold().startswith('site:'):
            raise ValueError('Invalid selected query presence')
        seen.add(query.casefold())
    return rows


def public_privacy_reasons(*, root=ROOT):
    """Check all dated receipts and keep numerical metrics out of the plan."""
    reasons = []
    for path in sorted((Path(root) / 'data/search_demand').glob('*.json')):
        try:
            snapshot = json.loads(path.read_text())
            observed_day = dt.datetime.fromisoformat(snapshot['observed_at']).astimezone(ZoneInfo('Asia/Seoul')).date()
            receipt_queries(snapshot, observed_day)
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            reasons.append(f'private_search_data_in_public_snapshot:{path.name}')
    plan = Path(root) / 'config/content_growth_trial.json'
    if plan.is_file():
        try:
            data = json.loads(plan.read_text(encoding='utf-8'))
            entries = [data.get('baseline', {}), *data.get('refresh_queue', [])]
            if any(re.fullmatch(r'(current|previous)_(clicks|impressions|ctr_percent|position)', key)
                   for entry in entries for key in entry.keys()):
                reasons.append(f'private_search_data_in_public_plan:{plan.name}')
        except (OSError, ValueError, TypeError, AttributeError):
            reasons.append(f'invalid_public_plan:{plan.name}')
    return reasons


def demand_report(snapshot, day):
    rows = observed_queries(snapshot, day)
    observed = dt.datetime.fromisoformat(snapshot["observed_at"].replace("Z", "+00:00"))
    return {
        "status": "READY" if rows else "NO_OBSERVED_QUERIES",
        "observed_at": snapshot["observed_at"],
        "current_period": snapshot["current_period"],
        "metric_scope": "query",
        "refresh_due": (day - observed.astimezone(ZoneInfo("Asia/Seoul")).date()).days >= 7,
        "query_count": len(rows),
        "queries": rows,
        "selection_rule": "외부 질문을 조사한 뒤 같은 의도와 기존 글을 대조한다. 사이트 관측은 보조 신호다.",
        "limits": "표시된 검색어 일부의 사이트 내 합계다. 검색량·페이지별 검색어 성과·성장 보장이 아니다. 관련 없는 기술 발표에 검색어를 붙이지 않는다.",
    }


def evidence_host(url):
    """Require a public source link, not an aggregator, credential or search redirect."""
    if not isinstance(url, str) or re.search(r"\s", url):
        return None
    try:
        parsed = urlsplit(url)
        host = (parsed.hostname or "").removeprefix("www.")
        if (parsed.scheme == "https" and "." in host and parsed.username is None
                and host not in ("news.google.com", "google.com", "won0322.tistory.com")
                and parsed.path.strip("/")):
            return host
    except ValueError:
        pass
    return None


def external_demand_valid(evidence, day):
    """Validate provenance separately from GSC. The editor must still read both sources."""
    fields = {"basis", "checked_on", "question", "question_url", "official_url",
              "existing_page_urls", "intent_gap"}
    if (day < LIFE_START or not isinstance(evidence, dict) or set(evidence) != fields
            or evidence["basis"] != "external" or evidence["checked_on"] != day.isoformat()
            or not isinstance(evidence["question"], str) or len(evidence["question"].strip()) < 8
            or not isinstance(evidence["intent_gap"], str) or len(evidence["intent_gap"].strip()) < 20
            or not isinstance(evidence["existing_page_urls"], list)
            or any(not isinstance(u, str) or not re.fullmatch(r"https://won0322\.tistory\.com/[0-9]+/?", u)
                   for u in evidence["existing_page_urls"])):
        return False
    hosts = {evidence_host(evidence[k]) for k in ("question_url", "official_url")}
    return len(hosts) == 2 and None not in hosts


def source_demand_reasons(source, identity, *, root=ROOT):
    """Check observed queries or a separate, dated external question and official source."""
    day = dt.date.fromisoformat(identity.publish_date)
    if day < POLICY_START or identity.content_type not in {"daily_news", "automation_case"}:
        return []
    editorial = source.get("editorial")
    if not isinstance(editorial, dict) or not isinstance(editorial.get("search_demand"), dict):
        return ["quality_observed_search_demand"]
    evidence = editorial["search_demand"]
    if evidence.get("basis") == "external":
        news = source.get("news")
        if (external_demand_valid(evidence, day) and isinstance(news, list) and len(news) == 1
                and isinstance(news[0], dict) and isinstance(news[0].get("references"), list)
                and any(isinstance(r, dict) and r.get("url") == evidence["official_url"]
                        and r.get("kind") in ("official", "documentation") for r in news[0]["references"])):
            return []
        return ["quality_external_search_demand"]
    if day >= LIFE_START:
        return ["quality_external_search_demand"]
    try:
        snapshot = load_snapshot(evidence.get("snapshot"), root=root, prefer_private=False)
        rows = (receipt_queries(snapshot, day) if snapshot.get('metric_scope') == 'selected_query_presence'
                else observed_queries(snapshot, day))
        if snapshot.get('metric_scope') == 'selected_query_presence':
            local = load_snapshot(evidence.get('snapshot'), root=root)
            if local.get('metric_scope') == 'query' and evidence.get('query') not in {r['query'] for r in observed_queries(local, day)}:
                return ['quality_observed_search_demand']
        match = next((r for r in rows if r["query"] == evidence.get("query")), None)
        if (
            not match
            or evidence.get("relation") not in {"same_intent", "distinct_followup"}
            or len(str(evidence.get("intent_gap") or "").strip()) < 20
            or not isinstance(evidence.get("existing_page_urls"), list)
        ):
            return ["quality_observed_search_demand"]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return ["quality_observed_search_demand"]
    return []


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot")
    dates = parser.add_mutually_exclusive_group()
    dates.add_argument("--today", action="store_true")
    dates.add_argument("--day", type=dt.date.fromisoformat)
    args = parser.parse_args(argv)
    day = args.day or dt.datetime.now(ZoneInfo("Asia/Seoul")).date()
    try:
        reference = args.snapshot
        if not reference:
            reference = json.loads((ROOT / "config/content_growth_trial.json").read_text())["demand_snapshot"]
        report = demand_report(load_snapshot(reference), day)
        report["snapshot"] = reference
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        report = {"status": "REFRESH_REQUIRED", "reason": str(exc), "queries": []}
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
