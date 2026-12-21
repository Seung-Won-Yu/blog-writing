"""Compare external questions before checking blog history; lexical hints are not query-page metrics."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
from pathlib import Path
from zoneinfo import ZoneInfo

from .schedule_audit import audit
from ..editorial_assignment import matches_assignment
from .market import market_report, reader_evidence_issues, score, source_key
from .writing import writing_brief
from .tistory_category import CATEGORIES
from ..collection.search_demand import (
    ROOT, LIFE_START, load_snapshot, demand_report, external_demand_valid, evidence_host,
)

GENERIC = {"사용법", "설치", "방법", "오류", "기록", "보는", "선택", "차이", "대체", "하기"}


def compact(value):
    return re.sub(r"[^a-z0-9가-힣]", "", str(value).casefold())


def life_shortlist(root, day, queries, sources, *, research_first=()):
    """Only join broad topics locally. Never send observed queries to a feed."""
    if day.weekday() >= 5:
        return "OFF", []
    try:
        inbox = json.loads((Path(root) / ".local-drafts/life-inbox" / f"{day}.json").read_text())
        config = json.loads((Path(root) / "config/life_sources.json").read_text())
        if inbox["day"] != str(day) or not inbox["candidates"]:
            return "DIRECT_RESEARCH_REQUIRED", []
        result = []
        rows = inbox["candidates"]
        first = []
        for group in research_first:
            lead = next((row for row in rows if row["topic"] in group["topics"]), None)
            if lead:
                first.append(lead)
        for row in (first + [row for row in rows[:18] if row not in first])[:18]:
            pattern = re.compile(config["topics"][row["topic"]][1], re.I)
            nearby = [identity for identity, title, _, _ in sources if pattern.search(title)]
            result.append(dict(row, compare_drafts=nearby[-4:]))
        return "REVIEW_REQUIRED", result
    except (ValueError, OSError, KeyError, TypeError, IndexError, re.error):
        return "DIRECT_RESEARCH_REQUIRED", []


def worklist(plan, day, *, root=ROOT, market_only=False, manual_it=False):
    if manual_it and (day < LIFE_START or day.weekday() >= 4):
        raise ValueError("manual_it_requires_a_monday_through_thursday_edition")
    selection_mode = {"manual_it": True} if manual_it else {}
    developer_edition = day.weekday() == 4 or manual_it
    if market_only and day >= LIFE_START:
        market = market_report(root, day, manual_it=manual_it)
        status, candidates = ("NOT_APPLICABLE", []) if developer_edition else life_shortlist(
            root, day, [], [], research_first=market["research_first"])
        return dict(status="REVIEW_REQUIRED", selection_day=str(day), snapshot=plan["demand_snapshot"],
                    market=market, life_status=status, life_candidates=candidates, **selection_mode)

    try:
        report = demand_report(load_snapshot(plan["demand_snapshot"], root=root), day)
    except (FileNotFoundError, ValueError) as exc:
        if day < LIFE_START:
            raise
        report = dict(queries=[], query_count=0, refresh_due=True, observation_unavailable=str(exc))
    queued = {i["draft_id"]: i for i in plan.get("refresh_queue", [])}
    sources = []
    for folder in ("days", "automation_cases", "guides"):
        for path in sorted((Path(root) / "data" / folder).glob("*.json")):
            data = json.loads(path.read_text())
            identity = data.get("draft_id")
            title = data.get("editorial", {}).get("headline") or data.get("title", "")
            if not identity or not title:
                continue
            fields = [title, data.get("primary_query", ""), *data.get("tags", [])]
            sources.append((identity, title, path.relative_to(root).as_posix(), [compact(f) for f in fields]))
    for row in report["queries"]:
        terms = [compact(t) for t in re.findall(r"[a-z0-9]{3,}|[가-힣]{2,}", row["query"].casefold()) if t not in GENERIC]
        hints = []
        for identity, title, path, fields in sources:
            score = sum(min(len(t), 10) for t in terms if any(t in f for f in fields))
            if len(compact(row["query"])) >= 4 and any(compact(row["query"]) in f for f in fields):
                score += 20
            if not score:
                continue
            entry = queued.get(identity, {})
            hints.append({"draft_id": identity, "source": path, "title": title,
                          "page_url": entry.get("page_url"), "queue_status": entry.get("status"),
                          "refresh_eligible": entry.get("status") != "ready_for_review", "lexical_score": score})
        row["source_hints"] = sorted(hints, key=lambda h: (-h["lexical_score"], h["draft_id"]))[:3]
    report.update({"status": "REVIEW_REQUIRED", "snapshot": plan["demand_snapshot"], "selection_day": day.isoformat()})
    report.update(selection_mode)
    report["market"] = market_report(root, day, manual_it=manual_it)
    report["life_status"], report["life_candidates"] = ("NOT_APPLICABLE", []) if day >= LIFE_START and developer_edition else life_shortlist(
        root, day, report["queries"], sources,
        research_first=report["market"]["research_first"] if day >= LIFE_START else (),
    )
    report["protected_handoffs"] = [i["source"] for i in plan.get("refresh_queue", []) if i.get("status") == "ready_for_review"]
    report["published_handoffs"] = [i["page_url"] for i in plan.get("refresh_queue", []) if i.get("status") == "published"]
    report["handoff_reconcile_command"] = "sh scripts/blog-env python3 -m blog_pipeline.publishing.reconcile_handoffs --apply"
    report["limits"] = "보존한 유효 검색어 전체다. 어휘 힌트는 의미·공개 URL·검색어별 페이지 성과의 증거가 아니다. URL은 실제 공개 본문으로 확인한다."
    report["next_action"] = "검수 대기본을 제외하고 다음 검색어/별도 후속 과제를 조사한다. 공개 조회 실패 시 public_article을 사용한다. 후보를 선택하거나 --check-review가 EXHAUSTED를 반환하기 전에 종료하지 않는다."
    if day >= LIFE_START:
        report["selection_rule"] = "외부 수요와 경쟁 결과의 공백을 먼저 확인한다. 기존 유입은 신규 선정에서 제외한다."
        report["next_action"] = "금요일은 심화 IT, 월~목은 생활 질문을 조사한다. 피드가 비면 직접 검색한다. 외부 질문 3개 이상을 비교하고 모두 탈락한 경우에만 기존 글을 보완한다."
        if report["market"].get("assignment"):
            report["next_action"] = "지정 질문과 다른 두 질문을 검토한다. 지정 주제의 검증이 부족하면 같은 주제에서 근거를 보완한다."
    return report


def rejected_questions(review):
    seen = {}
    for row in review.get("rejected_new", []):
        if (isinstance(row, dict) and isinstance(row.get("reason"), str) and len(row["reason"].strip()) >= 20
                and isinstance(row.get("question"), str) and len(compact(row["question"])) >= 6
                and evidence_host(row.get("url"))):
            key = source_key(row["url"])
            if key not in seen.values():
                seen.setdefault(compact(row["question"]), key)
    return seen


def review_result(report, review):
    """A selected gap can stop discovery; an empty selection needs full coverage + research."""
    if review.get("snapshot") != report["snapshot"]:
        return {"status": "RESEARCH_REQUIRED", "reason": "snapshot_mismatch"}
    actual = {r["query"] for r in report["queries"]}
    covered = set()
    allowed = {"already_answered", "pending_handoff", "unrelated", "source_unavailable", "gap_confirmed"}
    reviews = review.get("reviews", [])
    new_first = report.get("selection_day", "") >= LIFE_START.isoformat()
    rejected = rejected_questions(review)
    ranked = []
    assignment = report.get("market", {}).get("assignment")
    if new_first:
        seen = set(rejected)
        links = set(rejected.values())
        for item in reviews:
            if item.get("action") == "new_article" and item.get("decision") == "gap_confirmed":
                try:
                    key = score(item, report)
                except ValueError as exc:
                    return {"status": "RESEARCH_REQUIRED", "reason": str(exc)}
                question = compact(item["external_demand"].get("question", ""))
                if len(question) < 6 or question in seen:
                    return {"status": "RESEARCH_REQUIRED", "reason": "duplicate_or_short_question"}
                link = source_key(item["external_demand"].get("question_url"))
                if link in links:
                    return {"status": "RESEARCH_REQUIRED", "reason": "duplicate_question_source"}
                links.add(link)
                seen.add(question)
                ranked.append((key, item))
        if len(seen) < 3:
            return {"status": "RESEARCH_REQUIRED", "reason": "three_new_questions_required"}
        priority = report.get("market", {}).get("research_first", [])
        tie_break = {entry["group"]: len(priority) - i for i, entry in enumerate(priority)}
        def rank(pair):
            key, item = pair
            market = item["market"]
            focus = (report["market"].get("trial") or {}).get("agent_focus")
            return (*key, market["lifetime"] == "evergreen", bool(focus and market.get("agent_field") == focus),
                    tie_break.get(market["group"], 0))

        ranked.sort(key=rank, reverse=True)
        if ranked:
            reviews = [item for _, item in ranked]

    for item in reviews:
        queries = set(item.get("queries", []))
        if "external_demand" in item:
            evidence = item["external_demand"]
            if (not new_first or queries or item.get("action") != "new_article"
                    or item.get("decision") != "gap_confirmed"
                    or not external_demand_valid(evidence, dt.date.fromisoformat(report["selection_day"]))
                    or evidence["existing_page_urls"] != item.get("existing_page_urls")
                    or not isinstance(item.get("official_evidence"), list)
                    or evidence["official_url"] not in item["official_evidence"]):
                return {"status": "RESEARCH_REQUIRED", "reason": "invalid_external_demand"}
        elif not queries or not queries <= actual:
            return {"status": "RESEARCH_REQUIRED", "reason": "invalid_review"}
        if item.get("decision") not in allowed or len(item.get("reason", "").strip()) < 20:
            return {"status": "RESEARCH_REQUIRED", "reason": "invalid_review"}
        covered.update(queries)
        if item["decision"] == "pending_handoff" and item.get("page_url") in report.get("published_handoffs", []):
            return {"status": "RESEARCH_REQUIRED", "reason": "handoff_already_published",
                    "page_url": item["page_url"]}
        if item["decision"] == "gap_confirmed":
            from .public_article import validate_url
            try:
                if item.get("action", "refresh_existing") == "new_article":
                    if not isinstance(item.get("existing_page_urls"), list) or len(item.get("distinct_outcome", "")) < 20:
                        raise ValueError("distinct task required")
                    for url in item["existing_page_urls"]:
                        validate_url(url)
                else:
                    if new_first and len(rejected) < 3:
                        return {"status": "RESEARCH_REQUIRED", "reason": "three_new_questions_required"}
                    validate_url(item.get("page_url", ""))
            except ValueError:
                return {"status": "RESEARCH_REQUIRED", "reason": "public_url_required"}
            if not item.get("source") or not item.get("public_evidence") or not item.get("official_evidence"):
                return {"status": "RESEARCH_REQUIRED", "reason": "gap_evidence_required"}
            blocked = set(report.get("protected_handoffs", []))
            if item["source"] in blocked:
                return {"status": "RESEARCH_REQUIRED", "reason": "pending_handoff_protected"}
            if not ranked and not assignment:
                return {"status": "SELECTED", "target": item}
    if ranked:
        # Apply after evidence caps. A large headline demand cannot hide a missing experiment.
        held = []
        eligible = []
        for key, item in ranked:
            _, gap, demand, proof = key
            weak = [k for k, value, minimum in (("gap", gap, 8), ("demand", demand, 8), ("proof", proof, 12))
                    if value < minimum]
            weak.extend(reader_evidence_issues(item, report))
            if not matches_assignment(assignment, item):
                weak.append("outside_editorial_assignment")
            if weak:
                held.append(dict(question=item["external_demand"]["question"], weak=weak))
            else:
                eligible.append((key, item))
        if not eligible and assignment:
            return {"status": "RESEARCH_REQUIRED", "reason": "verify_assigned_topic",
                    "assignment": assignment, "held": held}
        if not eligible:
            return {"status": "RESEARCH_REQUIRED", "reason": "weak_reader_value", "held": held}
        ranked = eligible
        brief = writing_brief(ranked[0][1])
        if assignment:
            brief["assignment"] = assignment
        return {"status": "SELECTED", "target": ranked[0][1], "held": held,
                "writing_brief": brief,
                "tistory_category": CATEGORIES[ranked[0][1]["market"]["group"]],
                "score_note": "근거에 따라 상한을 적용한 후보 비교 점수입니다. 검색량·유입 예측이나 원고 자체 평가와 구분하세요.",
                "ranking": [dict(question=i["external_demand"]["question"], total=k[0], gap=k[1], proof=k[3],
                                 demand=k[2], lifetime=i["market"]["lifetime"])
                            for k, i in ranked]}
    if assignment:
        return {"status": "RESEARCH_REQUIRED", "reason": "verify_assigned_topic", "assignment": assignment}
    if new_first:
        return {"status": "EXHAUSTED", "rejected_new": len(rejected), "note": "외부 질문 검토 결과. 발행 완료를 뜻하지 않는다."}
    missing = sorted(actual - covered)
    research = review.get("direct_research", [])
    if missing or len({r.get("url") for r in research if r.get("url", "").startswith("https://") and len(r.get("finding", "")) >= 20}) < 3:
        return {"status": "RESEARCH_REQUIRED", "unreviewed_queries": missing, "reason": "full_review_and_three_research_sources_required"}
    if report.get("refresh_due"):
        attempt = review.get("search_refresh_attempt", {})
        try:
            checked = dt.datetime.fromisoformat(attempt['checked_at'].replace('Z', '+00:00'))
            valid = (checked.tzinfo is not None and attempt.get('status') == 'unavailable'
                     and len(attempt.get('reason', '').strip()) >= 20
                     and checked.astimezone(ZoneInfo('Asia/Seoul')).date().isoformat() == report['selection_day'])
        except (KeyError, ValueError, TypeError, AttributeError):
            valid = False
        if not valid:
            return {"status": "RESEARCH_REQUIRED", "reason": "search_refresh_attempt_required",
                    "next_action": "Try the actual Search Console comparison export; if unavailable, record the checked time and concrete access reason. Do not relabel the cached observation."}
    return {"status": "EXHAUSTED", "reviewed_queries": len(covered), "note": "편집 검토 기록이며 품질/배포 완료가 아니다."}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--today", action="store_true")
    parser.add_argument("--day", type=dt.date.fromisoformat)
    parser.add_argument("--manual-it", action="store_true",
                        help="Evaluate a user-requested additional developer article dated Monday through Thursday.")
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--check-review", type=Path)
    options.add_argument("--market-only", action="store_true")
    args = parser.parse_args(argv)
    day = args.day or dt.datetime.now(ZoneInfo("Asia/Seoul")).date()
    try:
        plan = json.loads((ROOT / "config/content_growth_trial.json").read_text())
        report = worklist(plan, day, market_only=args.market_only, manual_it=args.manual_it)
        if args.market_only and day < LIFE_START:
            report = {k: report[k] for k in ("status", "selection_day", "snapshot", "market", "life_status", "life_candidates", "refresh_due")}
        if args.check_review:
            report = review_result(report, json.loads(args.check_review.read_text()))
        elif day >= LIFE_START:
            # Reconcile only at handoff. An audit must not affect ranking or historical replay.
            report["market"]["previous_slots"] = audit(ROOT, day)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        report = {"status": "RESEARCH_REQUIRED", "reason": str(exc)}
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 1 if report["status"] == "RESEARCH_REQUIRED" else 0


if __name__ == "__main__":
    raise SystemExit(main())
