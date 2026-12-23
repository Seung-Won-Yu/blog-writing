"""External discovery and editorial scoring. The numbers are judgements, not traffic forecasts."""
import datetime as dt
import json
import re
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

from ..collection.search_demand import evidence_host
from ..trial import slot, LIFE_START, REVIEW
from ..editorial_assignment import assignment_for
from ..collection.google_discovery import EVIDENCE_START, proven_topics, read_checks, read_inbox
from ..collection.inbox_io import previous
from ..collection.agent_research import FIELDS, focus
from ..collection.collect_life import recurring_leads
from ..collection.market_observations import google_kr_chart, normalize_term, observations, technical_leads

IT_GROUP = "심화 IT"
TARGETS = ("생활 행정·서비스", "생활비 절약", "구매·소비 판단", "디지털 생활", "AI·업무 효율", IT_GROUP)
LIFETIMES = ("evergreen", "seasonal", "experiment")
# Map publishing categories to public feed topics, independent of the experiment track.
PRIORITY_TOPICS = {
    "생활 행정·서비스": ("이사와 민원", "폐가전과 배출", "공공서비스"),
    "생활비 절약": ("생활요금", "정기결제", "통신비", "교통"),
    "구매·소비 판단": ("구매와 반품", "소비자 분쟁"),
    "디지털 생활": ("저장 공간", "휴대폰 사용", "계정 관리"),
    "AI·업무 효율": ("시간 절약",),
}


WEIGHTS = {"demand": 25, "gap": 20, "durability": 20, "proof": 20, "engineering": 10, "series": 5}


LAB_START = dt.date(2026, 12, 22)
LAB_WEIGHTS = dict(demand=20, gap=20, durability=15, proof=20, takeaway=10, series=10, engineering=5)


def weights_for(day):
    # Keep historical selections and in-flight handoffs reproducible.
    return LAB_WEIGHTS if day >= LAB_START else WEIGHTS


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


def market_report(root, day, *, manual_it=False):
    base = Path(root) / ".local-drafts"
    weights = weights_for(day)
    try:
        records = json.loads((base / "followup.json").read_text())
        published = [r for r in records.values() if r.get("published_on")
                     and str(LIFE_START) <= r.get("draft_date", "") <= r["published_on"] <= str(day)
                     and r["published_on"] < str(REVIEW)]
        recent = [r["group"] for r in published]
    except (OSError, ValueError, AttributeError, KeyError, TypeError):
        recent, published = [], []
    brief = slot(day, manual_it=manual_it)
    if brief:
        brief["published"] = {k: sum(r.get("track") == k for r in published) for k in brief["target_per_20"]}
    developer_edition = bool(brief and brief["track"] == "it") or day.weekday() == 4
    groups = list(PRIORITY_TOPICS)
    if brief:
        focus_group = ("생활비 절약", "디지털 생활", "AI·업무 효율", "구매·소비 판단", IT_GROUP)[day.weekday()]
        groups.sort(key=lambda group: (group != focus_group, recent.count(group)))
    research = {}
    if developer_edition and brief:
        brief["agent_focus"] = focus(day)
        brief["agent_fields"] = list(FIELDS)
    inbox = previous(base / ("it-inbox/questions.json" if developer_edition else f"life-inbox/{day}.json"), day)
    if developer_edition and inbox.get("focus") == focus(day):
        research = inbox
    collection = inbox.get("collection") or {"status": "DIRECT_RESEARCH_REQUIRED",
                                              "manual": ["당일 수집 상태를 확인하고 공개 자료에서 질문을 직접 찾는다."]}
    data = observations(base, day)
    return {"assignment": assignment_for(day, "it" if developer_edition else "life"),
            "collection": collection, "google": read_inbox(root, day, "it" if developer_edition else "life"),
            "proven": [] if developer_edition else proven_topics(root), "checked_phrases": read_checks(root, day),
            "technical_research": research, "trends": trends(base, day), "weights": weights.copy(), "trial": brief,
            "lane": "developer_insight" if developer_edition else "life",
            "recurring": [] if developer_edition else recurring_leads(data), "observations": data,
            "technical_leads": technical_leads(root, day) if developer_edition else [],
            "research_first": [] if developer_edition else [
                {"group": g, "topics": PRIORITY_TOPICS[g]} for g in groups]}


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
    if host == "github.com" and re.fullmatch(r"/[^/]+/[^/]+/issues/[0-9]+/?", parts.path):
        return (host, parts.path.rstrip("/").casefold())
    return (host, parts.path.rstrip("/"), query)


def follows_proven(market, report):
    """A next question for a post that already earned search visits, named by its public URL."""
    words = set(re.findall(r"[가-힣a-z0-9]{2,}", str(market.get("keyword")).casefold()))
    return any(row["url"] == market.get("proven_url")
               and words & {w for seed in row["seeds"] for w in re.findall(r"[가-힣a-z0-9]{2,}", seed.casefold())}
               for row in report["market"].get("proven", []))


def demand_cap(market, report, day, suggested):
    """Points a phrase may keep without a yearly Google Trends series."""
    if suggested:
        return 17
    if day < EVIDENCE_START or market["group"] == IT_GROUP:
        return 12
    # Below the minimum of 8 on purpose: no trace of real searches means another topic.
    return 14 if follows_proven(market, report) else 5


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
    day = dt.date.fromisoformat(report["selection_day"])
    weights = weights_for(day)
    if (market.get("group") not in TARGETS or not evidence_host(competitor)
            or competitor in (evidence.get("question_url"), evidence.get("official_url"))
            or not isinstance(market.get("gap"), str) or len(market["gap"].strip()) < 20
            or not isinstance(totals, dict) or totals.keys() != weights.keys()
            or any(type(totals[k]) is not int or not 0 <= totals[k] <= cap for k, cap in weights.items())
            or not all(totals[k] for k in ("demand", "durability", "gap", "proof"))):
        raise ValueError("invalid_market_evidence")
    brief = slot(day, manual_it=report.get("manual_it") is True)
    developer_edition = bool(brief and brief["track"] == "it")
    if developer_edition != (market["group"] == IT_GROUP):
        raise ValueError("friday_it_only" if developer_edition else "weekday_life_only")
    if developer_edition:
        if (market.get("lifetime") != "evergreen" or market.get("agent_field") not in tuple(FIELDS)
                or market.get("evidence_mode") not in ("research", "run")):
            raise ValueError("agent_development_task_required")
        study = source_key(market.get("study_url"))
        if not study or study in sources or study == source_key(market.get("support_url")):
            raise ValueError("independent_agent_evaluation_required")
        try:
            question = dt.date.fromisoformat(market["question_date"])
            if not 0 <= (day - question).days <= 180 or market.get("checked_on") != str(day):
                raise ValueError
        except (ValueError, TypeError, KeyError):
            raise ValueError("verify_agent_question_and_sources") from None
        if not all(explanation(market.get(k)) for k in ("developer_task", "metric", "controls",
                                                        "failure_case", "lasting_principle")):
            raise ValueError("agent_evaluation_plan_required")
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
    suggested = suggested or normalize_term(term) in map(normalize_term, report["market"].get("checked_phrases", []))
    points = totals.copy()
    if not annual.get("peak"):
        support = market.get("support_url")
        if (not evidence_host(support) or source_key(support) in sources
                or evidence_host(support) in {evidence_host(evidence.get("official_url")),
                                              evidence_host(competitor), evidence_host(second)}
                or not explanation(market.get("limitations"))):
            raise ValueError("additional_demand_evidence_required")
        points["demand"] = min(points["demand"], demand_cap(market, report, day, suggested))
    persistent = annual.get("months_at_half_peak", 0) >= 8
    if lifetime == "evergreen" and not developer_edition and annual.get("peak") and not persistent:
        raise ValueError("check_seasonality")
    if (not persistent and not developer_edition) or lifetime != "evergreen":
        points["durability"] = min(points["durability"], 7)
    if (not all(explanation(market.get(k)) for k in ("comparison", "reader_result"))
            or market["comparison"].strip() == market["reader_result"].strip()):
        raise ValueError("original_comparison_and_takeaway_required")
    points["gap"] = min(points["gap"], opportunity_cap(market, report))
    if not brief or market.get("track") != brief["track"]:
        raise ValueError("check_trial_track")
    if not explanation(market.get("test_plan")):
        raise ValueError("reproduction_plan_required")
    if points["engineering"] and not explanation(market.get("engineering_method")):
        raise ValueError("engineering_method_required")
    if points["series"] and not explanation(market.get("followup_question")):
        raise ValueError("distinct_followup_required")
    if brief["track"] in ("experiment", "it") and not points["engineering"]:
        raise ValueError("experiment_method_required")
    claims = [market[k] for k in ("gap", "comparison", "reader_result", "test_plan")]
    if len({normalize_term(text).rstrip(".!?") for text in claims}) != len(claims):
        raise ValueError("distinct_gap_comparison_result_and_test_required")
    if "takeaway" in weights:
        # No bonus for an unspecified template or an unrelated next article.
        case = market.get("reader_case")
        if not isinstance(case, dict) or not case.get("deliverable"):
            points["takeaway"] = 0
        if points["series"] and normalize_term(market["followup_question"]) in {
                normalize_term(v) for v in [*claims, evidence.get("question", "")]}:
            points["series"] = 0
    return sum(points.values()), points["gap"], points["demand"], points["proof"]


def explanation(value):
    return isinstance(value, str) and len(value.strip()) >= 20


def reader_evidence_issues(item, report):
    """Hold this question without discarding better researched alternatives."""
    market = item["market"]
    case = market.get("reader_case")
    counter = market.get("counter_search")
    day = report["selection_day"]
    competitors = {source_key(market[k]) for k in ("competitor_url", "second_competitor_url")}
    issues = []
    developer = market["group"] == IT_GROUP
    if day >= str(LAB_START) and market["scores"].get("takeaway", 0) < 6:
        issues.append("reusable_material")
    case = case if isinstance(case, dict) else {}
    host = evidence_host(case.get("url"))
    deliverable = case.get("deliverable")
    if (case.get("checked_on") != day or not host or source_key(case.get("url")) in competitors
            or case.get("context") != ("developer" if developer else "KR")
            or not explanation(case.get("constraint"))
            or not isinstance(deliverable, str) or len(normalize_term(deliverable)) < 6
            or case.get("format") not in ("table", "steps", "code")):
        issues.append("reader_case")
    elif not developer and not host.endswith(".kr"):
        excerpt = case.get("local_excerpt")
        if not isinstance(excerpt, str) or len(re.findall("[가-힣]", excerpt)) < 8:
            issues.append("korean_case_excerpt")

    counter = counter if isinstance(counter, dict) else {}
    query = counter.get("query")
    reserved = competitors | {source_key(case.get("url")), source_key(market.get("study_url")),
                              source_key(market.get("support_url")),
                              source_key(item["external_demand"]["question_url"]),
                              source_key(item["external_demand"]["official_url"])}
    if (counter.get("checked_on") != day or not source_key(counter.get("url"))
            or source_key(counter["url"]) in reserved or not isinstance(query, str)
            or not set(re.findall(r"\w{2,}", query.casefold())).difference(
                re.findall(r"\w{2,}", market["keyword"].casefold()))
            or normalize_term(query) == normalize_term(market["keyword"])
            or not explanation(counter.get("finding")) or not explanation(counter.get("missing"))
            or normalize_term(counter["finding"]) == normalize_term(counter["missing"])):
        issues.append("counter_search")
    if day >= str(LAB_START):
        # Only explicit editorial observations can establish that a tool finishes a task.
        top = market["google_serp"]["results"][:5]
        if any(type(r.get("solves_task")) is not bool for r in top):
            issues.append("inspect_direct_answers")
        if any(r.get("solves_task") is True for r in top):
            issues.append("task_already_solved")
        if counter.get("kind") not in ("tool", "article", "official", "community"):
            issues.append("classify_alternative")
        if any(r["type"] == "tool" for r in top):
            if not any(r["type"] == "tool" and explanation(r.get("finding")) for r in top):
                issues.append("test_tool_with_reader_input")
        if counter.get("kind") == "tool" or any(r["type"] == "tool" for r in top):
            if (not explanation(counter.get("sample_input")) or not explanation(counter.get("actual_output"))
                    or normalize_term(counter["sample_input"]) == normalize_term(counter["actual_output"])):
                issues.append("tool_input_output")
    if counter.get("covered") is not False:
        issues.append("counter_answer_unresolved")
    return issues


def opportunity_cap(market, report):
    """Require a reason to click beyond the visible answers, even for popular topics."""
    search = market.get("google_serp")
    if (not isinstance(search, dict) or search.get("checked_on") != report["selection_day"]
            or search.get("query") != market["keyword"] or search.get("country") != "KR"
            or not explanation(search.get("click_reason"))):
        raise ValueError("inspect_google_kr_results")
    answered = search.get("covered") is True or search.get("ai_overview") == "answers"
    if type(search.get("covered")) is not bool or (answered and report["selection_day"] < str(LAB_START)):
        raise ValueError("existing_answer_sufficient")
    if search.get("ai_overview") not in ("absent", "partial", "unknown", "answers"):
        raise ValueError("check_ai_overview")
    rows = search.get("results")
    if not isinstance(rows, list) or not 3 <= len(rows) <= 10:
        raise ValueError("review_organic_results")
    keys = set()
    for row in rows:
        if (not isinstance(row, dict) or row.get("type") not in ("publisher", "official", "community", "other", "tool")
                or not source_key(row.get("url"))):
            raise ValueError("invalid_organic_result")
        keys.add(source_key(row["url"]))
    if len(keys) != len(rows) or not all(source_key(market[k]) in keys for k in ("competitor_url", "second_competitor_url")):
        raise ValueError("read_two_distinct_google_results")
    competitors = {source_key(market[k]) for k in ("competitor_url", "second_competitor_url")}
    findings = [row.get("finding") for row in rows if source_key(row["url"]) in competitors]
    if (not all(explanation(text) for text in findings)
            or len({normalize_term(text).rstrip(".!?") for text in findings}) != 2):
        raise ValueError("record_two_competitor_findings")
    if answered:
        return 0  # Hold only this candidate and continue comparing the rest.
    top = rows[:5]
    if sum(r["type"] == "official" for r in top) >= 4:
        return 6
    if search["ai_overview"] == "unknown" or len(top) < 5:
        return 10
    if not any(r["type"] == "publisher" for r in top):
        return 12
    return WEIGHTS["gap"]
