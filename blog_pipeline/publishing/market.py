"""External discovery and editorial scoring. The numbers are judgements, not traffic forecasts."""
import datetime as dt
import json
import re
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

from ..collection.search_demand import evidence_host
from ..collection.google_discovery import read_inbox
from ..collection.collect_life import recurring_leads
from ..collection.market_observations import google_kr_chart, normalize_term, observations, technical_leads

IT_GROUP = "심화 IT"
TARGETS = {"생활 행정·서비스": 6, "생활비 절약": 5, "구매·소비 판단": 2, "디지털 생활": 2, "AI·업무 효율": 1, IT_GROUP: 4}
LIFETIMES = {"evergreen": 14, "seasonal": 4, "experiment": 2}
# Research these underrepresented reader needs before recurring tech topics.
PRIORITY_TOPICS = {
    "생활 행정·서비스": ("이사와 민원", "폐가전과 배출", "공공서비스"),
    "생활비 절약": ("생활요금", "정기결제", "통신비", "교통"),
    "구매·소비 판단": ("구매와 반품", "소비자 분쟁"),
    "디지털 생활": ("저장 공간", "휴대폰 사용", "계정 관리"),
    "AI·업무 효율": ("시간 절약",),
}


def research_order(mix):
    return sorted(
        (group for group in PRIORITY_TOPICS
         if mix[group]["published"] < mix[group]["target_per_20"]),
        key=lambda group: mix[group]["published"] / mix[group]["target_per_20"],
    )


WEIGHTS = {"demand": 25, "opportunity": 25, "gap": 15, "durability": 15, "proof": 10, "secondary": 10}


def trends(base, day):
    """Keep each four-week comparison on its own scale. Only use closed weeks."""
    for path in sorted((base / "market").glob("????-??-??.json"), reverse=True):
        try:
            observed = dt.date.fromisoformat(path.stem)
            if not 0 <= (day - observed).days <= 14:
                continue
            data = json.loads(path.read_text())
            week = dt.date.fromisoformat(data["week"])
            if (data["observed_on"] != path.stem or week.weekday() or (observed - week).days < 7
                    or (day - week).days > 20 or not data["groups"]):
                continue
            for group in data["groups"]:
                if not google_kr_chart(group["url"]):
                    raise ValueError
                series = group["series"]
                if not isinstance(series, dict) or not 2 <= len(series) <= 5:
                    raise ValueError
                for term, values in series.items():
                    if (not term.strip() or not isinstance(values, list) or len(values) != 4
                            or any(type(x) not in (int, float) or not 0 <= x <= 100 for x in values)):
                        raise ValueError
            return dict(data, refresh_due=(day - observed).days >= 7)
        except (OSError, KeyError, TypeError, ValueError):
            continue
    return {"refresh_due": True, "groups": []}


def market_report(root, day):
    base = Path(root) / ".local-drafts"
    try:
        records = json.loads((base / "followup.json").read_text())
        published = sorted((r for r in records.values() if r.get("published_on") and r["published_on"] <= str(day)),
                           key=lambda r: r["published_on"])[-20:]
        recent = [r["group"] for r in published]
    except (OSError, ValueError, AttributeError, KeyError, TypeError):
        recent, published = [], []
    mix = {k: {"target_per_20": n, "published": recent.count(k)} for k, n in TARGETS.items()}
    friday = day.weekday() == 4
    durations = {k: {"target_per_20": n, "published": sum(r.get("lifetime") == k for r in published)}
                 for k, n in LIFETIMES.items()}
    research = {}
    if friday:
        try:
            data = json.loads((base / "it-inbox/questions.json").read_text())
            if data["day"] == str(day):
                research = data
        except (OSError, TypeError, ValueError, KeyError):
            pass
    data = observations(base, day)
    return {"google": read_inbox(root, day, "it" if friday else "life"),
            "technical_research": research, "trends": trends(base, day), "weights": WEIGHTS.copy(), "mix": mix,
            "lifetimes": durations, "lane": "developer_insight" if friday else "life",
            "recurring": [] if friday else recurring_leads(data), "observations": data,
            "technical_leads": technical_leads(root, day) if friday else [],
            "research_first": [] if friday else [
                {"group": g, "topics": PRIORITY_TOPICS[g]} for g in research_order(mix)]}


def source_key(url):
    host = evidence_host(url)
    if not host:
        return None
    parts = urlsplit(url)
    if host == "stackoverflow.com":
        m = re.match(r"^/(?:questions|q)/(\d+)(?:/|$)", parts.path)
        if m:
            return (host, m[1])
    query = tuple(sorted((k, v) for k, v in parse_qsl(parts.query)
                         if not k.lower().startswith("utm_") and k.lower() not in {"srsltid", "gclid", "fbclid"}))
    return (host, parts.path.rstrip("/"), query)


def score(item, report):
    market = item.get("market")
    evidence = item.get("external_demand")
    if not isinstance(market, dict) or not isinstance(evidence, dict):
        raise ValueError("external_market_required")
    competitor = market.get("competitor_url")
    sources = [source_key(url) for url in (evidence.get("question_url"), evidence.get("official_url"),
                                          competitor, market.get("second_competitor_url"))]
    if None in sources or len(set(sources)) < 4:
        raise ValueError("distinct_market_sources_required")
    totals = market.get("scores")
    if (market.get("group") not in TARGETS or not evidence_host(competitor)
            or competitor in (evidence.get("question_url"), evidence.get("official_url"))
            or not isinstance(market.get("gap"), str) or len(market["gap"].strip()) < 20
            or not isinstance(totals, dict) or totals.keys() != WEIGHTS.keys()
            or any(type(totals[k]) is not int or not 0 <= totals[k] <= cap for k, cap in WEIGHTS.items())
            or not all(totals[k] for k in ("demand", "opportunity", "gap", "proof"))):
        raise ValueError("invalid_market_evidence")
    friday = dt.date.fromisoformat(report["selection_day"]).weekday() == 4
    if friday != (market["group"] == IT_GROUP):
        raise ValueError("friday_it_only" if friday else "weekday_life_only")
    if friday and (market.get("lifetime") != "evergreen" or not evidence_host(market.get("archive_url"))
                   or source_key(market["archive_url"]) in sources):
        raise ValueError("recurring_it_question_required")
    if friday:
        try:
            archive = dt.date.fromisoformat(market["archive_date"])
            recent = dt.date.fromisoformat(market["question_date"])
            day = dt.date.fromisoformat(report["selection_day"])
            if not (0 <= (day - recent).days <= 365 and (day - archive).days >= 730):
                raise ValueError
        except (ValueError, TypeError, KeyError):
            raise ValueError("verify_it_question_dates") from None
    if friday and not all(isinstance(market.get(key), str) and len(market[key].strip()) >= 10
                          for key in ("test_plan", "failure_case", "surprise", "lasting_principle")):
        raise ValueError("technical_comparison_required")
    term = market.get("keyword")
    lifetime = market.get("lifetime")
    if (not isinstance(term, str) or not term.strip() or lifetime not in LIFETIMES
            or not isinstance(market.get("cluster"), str) or not market["cluster"].strip()):
        raise ValueError("keyword_cluster_lifetime_required")
    second = market.get("second_competitor_url")
    if (not evidence_host(second) or evidence_host(second) == evidence_host(competitor)
            or second in (evidence.get("question_url"), evidence.get("official_url"))):
        raise ValueError("second_competitor_required")
    facts = report["market"].get("observations", {}).get("keywords", {}).get(normalize_term(term), {})
    annual = facts.get("google_annual", {})
    suggested = any(normalize_term(row["keyword"]) == normalize_term(term)
                    for row in report["market"].get("google", {}).get("candidates", []))
    points = totals.copy()
    if not annual.get("peak"):
        support = market.get("support_url")
        if (not evidence_host(support) or source_key(support) in sources
                or evidence_host(support) in {evidence_host(evidence.get("official_url")),
                                              evidence_host(competitor), evidence_host(second)}
                or not explanation(market.get("limitations"))):
            raise ValueError("additional_demand_evidence_required")
        points["demand"] = min(points["demand"], 17 if suggested else 12)
    persistent = annual.get("months_at_half_peak", 0) >= 8
    if lifetime == "evergreen" and not friday and annual.get("peak") and not persistent:
        raise ValueError("check_seasonality")
    if (not persistent and not friday) or lifetime != "evergreen":
        points["durability"] = min(points["durability"], 7)
    if (not all(explanation(market.get(k)) for k in ("comparison", "reader_result"))
            or market["comparison"].strip() == market["reader_result"].strip()):
        raise ValueError("original_comparison_and_takeaway_required")
    points["opportunity"] = min(points["opportunity"], opportunity_cap(market, report))
    if points["secondary"] and (market.get("secondary_engine") not in ("daum", "bing")
                                or not evidence_host(market.get("secondary_url"))
                                or not explanation(market.get("secondary_reason"))):
        raise ValueError("verify_secondary_result_or_score_zero")
    return sum(points.values()), points["opportunity"], points["demand"], points["gap"]


def explanation(value):
    return isinstance(value, str) and len(value.strip()) >= 20


def opportunity_cap(market, report):
    """Require a reason to click beyond the visible answers, even for popular topics."""
    search = market.get("google_serp")
    if (not isinstance(search, dict) or search.get("checked_on") != report["selection_day"]
            or search.get("query") != market["keyword"] or search.get("country") != "KR"
            or not explanation(search.get("click_reason"))):
        raise ValueError("inspect_google_kr_results")
    if search.get("covered") is not False or search.get("ai_overview") == "answers":
        raise ValueError("existing_answer_sufficient")
    if search.get("ai_overview") not in ("absent", "partial", "unknown"):
        raise ValueError("check_ai_overview")
    rows = search.get("results")
    if not isinstance(rows, list) or not 3 <= len(rows) <= 10:
        raise ValueError("review_organic_results")
    keys = set()
    for row in rows:
        if (not isinstance(row, dict) or row.get("type") not in ("publisher", "official", "community", "other")
                or not source_key(row.get("url"))):
            raise ValueError("invalid_organic_result")
        keys.add(source_key(row["url"]))
    if len(keys) != len(rows) or not all(source_key(market[k]) in keys for k in ("competitor_url", "second_competitor_url")):
        raise ValueError("read_two_distinct_google_results")
    top = rows[:5]
    if sum(r["type"] == "official" for r in top) >= 4:
        return 6
    if search["ai_overview"] == "unknown" or len(top) < 5:
        return 10
    if not any(r["type"] == "publisher" for r in top):
        return 12
    return 25
