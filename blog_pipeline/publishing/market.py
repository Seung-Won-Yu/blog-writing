"""External discovery and editorial scoring. The numbers are judgements, not traffic forecasts."""
import datetime as dt
import json
from pathlib import Path

from ..collection.search_demand import evidence_host

TARGETS = {"생활비 절약": 6, "생활 행정·서비스": 5, "디지털 생활": 4, "구매·소비 판단": 3, "AI·업무 효율": 2}
# Research these underrepresented reader needs before recurring tech topics.
PRIORITY_TOPICS = {
    "생활비 절약": ("생활요금", "정기결제", "통신비", "교통"),
    "생활 행정·서비스": ("이사와 민원", "폐가전과 배출", "공공서비스"),
    "구매·소비 판단": ("구매와 반품", "소비자 분쟁"),
}


def research_order(mix):
    return sorted(
        (group for group in PRIORITY_TOPICS
         if mix[group]["published"] < mix[group]["target_per_20"]),
        key=lambda group: mix[group]["published"] / mix[group]["target_per_20"],
    )


WEIGHTS = {"demand": 30, "gap": 20, "problem": 20, "proof": 15, "durability": 10}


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
        recent = []
    mix = {k: {"target_per_20": n, "published": recent.count(k)} for k, n in TARGETS.items()}
    return {"trends": trends(base, day), "weights": dict(WEIGHTS, blog=5), "mix": mix,
            "research_first": [{"group": g, "topics": PRIORITY_TOPICS[g]} for g in research_order(mix)]}


def score(item, observed):
    market = item.get("market")
    evidence = item.get("external_demand")
    if not isinstance(market, dict) or not isinstance(evidence, dict):
        raise ValueError("external_market_required")
    competitor = market.get("competitor_url")
    totals = market.get("scores")
    if (market.get("group") not in TARGETS or not evidence_host(competitor)
            or competitor in (evidence.get("question_url"), evidence.get("official_url"))
            or not isinstance(market.get("gap"), str) or len(market["gap"].strip()) < 20
            or not isinstance(totals, dict) or totals.keys() != WEIGHTS.keys()
            or any(type(totals[k]) is not int or not 0 <= totals[k] <= cap for k, cap in WEIGHTS.items())
            or not all(totals[k] for k in ("demand", "gap", "problem", "proof"))):
        raise ValueError("invalid_market_evidence")
    query = market.get("observed_query")
    bonus = 5 if isinstance(query, str) and query in observed else 0
    return (sum(totals.values()) + bonus, totals["demand"], totals["gap"], bonus)
