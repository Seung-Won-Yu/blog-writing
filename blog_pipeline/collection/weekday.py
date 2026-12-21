"""Isolate slow public feeds and keep same-day evidence for scheduled editors."""
from concurrent.futures import ThreadPoolExecutor
import datetime as dt
import json
import subprocess
import sys

from . import agent_research, google_discovery
from ..editorial_assignment import assignment_for
from .collect_news import fetch_url
from .inbox_io import previous, save
from .search_demand import ROOT


def worker(channel, lane, now):
    if channel == "google":
        return google_discovery.run(lane, now.date())
    if channel == "feeds":
        from .collect_life import collect
        config = json.loads((ROOT / "config/life_sources.json").read_text())
        return collect(config, now, lambda url: fetch_url(url, timeout=6, max_attempts=1))
    return agent_research.collect(now, channel=channel)


def request(channel, lane, now, *, timeout=45):
    # A socket timeout alone cannot bound DNS, trickling responses or executor shutdown.
    if channel == "supplement":
        args = ["blog_pipeline.collection.collect_automation", "--day", str(now.date()),
                "--output-dir", str(ROOT / ".local-drafts/it-inbox")]
    else:
        args = ["blog_pipeline.collection.weekday", channel, lane, now.isoformat()]
    try:
        proc = subprocess.run([sys.executable, "-m", *args], cwd=ROOT, capture_output=True,
                              timeout=timeout, check=False)
        if proc.returncode:
            return {"error": f"exit_{proc.returncode}"}
        if channel == "supplement":
            return {"status": "READY"}
        data = json.loads(proc.stdout)
        if not isinstance(data, dict) or data.get("day") != str(now.date()):
            raise ValueError
        return data
    except (OSError, subprocess.TimeoutExpired, ValueError) as exc:
        return {"error": type(exc).__name__}


def validated_part(channel, data):
    """A corrupt optional channel must not take down the editors' other sources."""
    if not isinstance(data, dict):
        return {"error": "invalid_channel"}
    if "error" in data:
        return {"error": str(data["error"])}
    sources = data.get("sources", {})
    if not isinstance(sources, dict) or any(not isinstance(s, dict) for s in sources.values()):
        return {"error": "invalid_sources"}
    if channel == "supplement":
        return data
    key = {"issues": "questions", "papers": "papers"}.get(channel, "candidates")
    rows = data.get(key)
    required = ("keyword",) if channel == "google" else ("title", "url")
    if not isinstance(rows, list) or not all(
            isinstance(row, dict) and all(isinstance(row.get(k), str) and row[k].strip() for k in required)
            for row in rows):
        return {"error": "invalid_rows"}
    if any(not isinstance(row.get(k, ""), str) for row in rows for k in ("seed", "topic")):
        return {"error": "invalid_labels"}
    if channel == "google":
        if not isinstance(data.get("review_groups", []), list) or not all(
                isinstance(g, dict) and isinstance(g.get("family"), str) and isinstance(g.get("keyword"), str)
                for g in data.get("review_groups", [])):
            return {"error": "invalid_groups"}
        return {"status": "REVIEW_REQUIRED" if rows else "DIRECT_RESEARCH_REQUIRED", **data}
    return data


def run(lane, now, *, root=ROOT, fetch=request):
    day = now.date()
    if lane not in ("life", "it"):
        raise ValueError("Unsupported weekday lane")
    if day.weekday() >= 5:
        return {"day": str(day), "status": "OFF"}
    base = root / ".local-drafts"
    life = lane == "life"
    target = base / (f"life-inbox/{day}.json" if life else "it-inbox/questions.json")
    prior = previous(target, day)
    if not life and prior.get('focus') != agent_research.focus(day):
        prior = {}
    channels = ("google", "feeds") if life else ("google", "issues", "papers", "supplement")
    deferred = {name for name in channels if name in prior["deferred"]} if isinstance(prior.get("deferred"), list) else set()
    parts = {}
    with ThreadPoolExecutor(max_workers=len(channels)) as pool:
        jobs = {name: pool.submit(fetch, name, lane, now) for name in channels if name not in deferred}
        for name in channels:
            if name in deferred:
                parts[name] = {"error": "deferred"}
                continue
            try:
                parts[name] = validated_part(name, jobs[name].result())
            except (OSError, ValueError, TypeError, KeyError, subprocess.TimeoutExpired) as exc:
                parts[name] = {"error": type(exc).__name__}
    failures = {k: v["error"] for k, v in parts.items() if "error" in v}
    for name, part in parts.items():
        errors = sum(bool(x.get("error")) for x in part.get("sources", {}).values())
        if any(x.get("deferred") for x in part.get("sources", {}).values()):
            deferred.add(name)
        if errors:
            failures[name] = f"{errors} source errors"
    google = parts["google"]
    if "error" in google:
        google = google_discovery.read_inbox(root, day, lane)
    if life:
        from .collect_life import recurring_leads
        from .market_observations import observations
        result = dict(day=str(day), candidates=[], sources={})
        if "error" not in parts["feeds"]:
            result.update(parts["feeds"])
        result["recurring"] = recurring_leads(observations(base, day))
        fields = ("candidates",)
    else:
        result = agent_research.collect(now, channel="briefs")
        for channel, key in (("issues", "questions"), ("papers", "papers")):
            part = parts[channel]
            result[key] = part.get(key, [])
            result["sources"].update(part.get("sources", {}))
        fields = ("questions", "papers")
    retained = []
    for field in fields:
        cached = prior.get(field)
        if (not result[field] and isinstance(cached, list) and cached
                and all(isinstance(x, dict) and isinstance(x.get("topic", ""), str)
                        and all(isinstance(x.get(k), str) and x[k].strip() for k in ("title", "url"))
                        for x in cached)):
            result[field] = cached
            retained.append(field)
    counts = {field: len(result[field]) for field in fields}
    counts["google"] = len(google["candidates"])
    if life:
        counts["recurring"] = len(result["recurring"])
    status = "REVIEW_REQUIRED" if any(counts[k] for k in (fields[0], "google")) else "DIRECT_RESEARCH_REQUIRED"
    manual = []
    if len(google.get("review_groups", [])) < 3:
        manual.append("공개 검색에서 서로 다른 과제의 질문을 세 건 이상 확보한다.")
    if not life and not counts["questions"]:
        manual.append("최근 개발자 질문과 원문 해결 상태를 직접 조사한다.")
    if not life and not counts["papers"]:
        manual.append("공개 평가 원문과 테스트 자료를 직접 찾는다.")
    if life and not counts["candidates"]:
        manual.append("생활 분야별 공식 안내와 독자 질문을 직접 대조한다.")
    try:
        seeds = google_discovery.discovery_seeds(root, day, lane)
    except (OSError, KeyError, ValueError, IndexError, TypeError):
        seeds = []
    queue = google_discovery.research_queue(google, result[fields[0]], lane, seeds)
    assignment = assignment_for(day, lane)
    if assignment:
        # Keep the editorial angle separate from Google's actual wording and counts.
        family = assignment["family"]
        observed = [q["lead"] for q in queue if q["family"] == family and q["origin"] == "suggestion"]
        queue = [q for q in queue if q["family"] != family]
        queue.insert(0, dict(family=family, lead=assignment["question"], observed_keywords=observed,
                             origin="editorial_assignment", related_leads=[],
                             case_query=assignment["keyword"] + " " + assignment["focus"] + " 차이",
                             competitor_query=assignment["seed"] + " 비교 두 제품",
                             answer_query=assignment["keyword"] + " 계산기",
                             check_direct_answer=True, lab_prompt=assignment["method"], needs_review=True))
    if failures and not any(counts[k] for k in (fields[0], "google")):
        manual.append("질문 채널을 확인하세요. 네트워크 권한 오류라면 승인된 환경에서 같은 수집기를 실행합니다. 403·429 채널은 보류하고 직접 조사합니다.")
    summary = dict(research_queue=queue, day=str(day), lane=lane, status=status, counts=counts,
                   failures=failures, retained_today=retained, manual=manual)
    result.update(status=status, deferred=sorted(deferred), google_count=counts["google"], google_status=google["status"],
                  collection=summary)
    save(target, result)
    return summary


if __name__ == "__main__":
    channel, lane, stamp = sys.argv[1:]
    print(json.dumps(worker(channel, lane, dt.datetime.fromisoformat(stamp))))
