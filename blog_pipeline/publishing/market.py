"""External discovery and editorial scoring. The numbers are judgements, not traffic forecasts."""
import datetime as dt
import json
from pathlib import Path
from urllib.parse import urlsplit
import re

from ..collection.search_demand import evidence_host
from ..collection.collect_life import recurring_leads
from ..collection.market_observations import normalize_term, observations, technical_leads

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


WEIGHTS = {"demand": 30, "gap": 20, "problem": 20, "proof": 15, "durability": 15}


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
                if evidence_host(group["url"]) not in {"datalab.naver.com", "trends.google.com"}:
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
    return {"technical_research": research, "trends": trends(base, day), "weights": WEIGHTS.copy(), "mix": mix,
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
    return (host, parts.path.rstrip("/"), parts.query)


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
            or not all(totals[k] for k in ("demand", "gap", "problem", "proof"))):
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
    annual = facts.get("annual", {})
    volume = facts.get("volume", {}).get("naver_30d")
    support = market.get("support_url")
    if not annual or not volume or volume[1] < 20 or annual["peak"] == 0:
        # Sparse Korean queries (especially technical topics) need independent corroboration.
        if (not evidence_host(support) or source_key(support) in sources or evidence_host(support) in {
                evidence_host(evidence.get("official_url")),
                evidence_host(competitor), evidence_host(second)}
                or not isinstance(market.get("limitations"), str) or len(market["limitations"].strip()) < 20):
            raise ValueError("additional_demand_evidence_required")
    persistent = annual.get("months_at_half_peak", 0) >= 8
    if lifetime == "evergreen" and not friday and annual.get("peak") and not persistent:
        raise ValueError("check_seasonality")
    points = totals.copy()
    if not volume or volume[1] < 20:
        points["demand"] = min(points["demand"], 15)
    if (not persistent and not friday) or lifetime != "evergreen":
        points["durability"] = min(points["durability"], 7)
    return sum(points.values()), points["demand"], points["gap"]
