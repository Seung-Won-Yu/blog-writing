"""Public Korean autocomplete leads. No personal queries, SERP scraping or volume estimates."""
import argparse
import datetime as dt
from http.client import HTTPException
import json
from itertools import zip_longest
from pathlib import Path
import re
from urllib.error import HTTPError
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from ..trial import LIFE_START, slot
from ..editorial_assignment import assignment_for
from .collect_news import fetch_url
from .inbox_io import save
from .agent_research import focus
from .market_observations import normalize_term
from .search_demand import ROOT

KST = ZoneInfo("Asia/Seoul")
CONDITION = re.compile(r"압축|화질|원본|복원|줄이기|잘림|손실|왜|환급|취소|안됨|안될|차이|오류|계산|경우|사라|실패|초과|없이|중복|기준|불가|부분|복구|한개|1개|깨짐|변경|때|이유|전후|환불|비교|적용|안되|안돼|안되는|다른")


EVIDENCE_START = dt.date(2026, 12, 24)


def proven_topics(root):
    """Posts that readers already found. Public titles and seeds only, never the counts."""
    try:
        return json.loads((Path(root) / "config/proven_topics.json").read_text(encoding="utf-8"))["topics"]
    except (OSError, ValueError, KeyError):
        return []


def followup_seeds(root, day):
    """Two follow-up seeds on Tuesday and Thursday, rotating through every proven post."""
    topics = proven_topics(root)
    if day < EVIDENCE_START or day.weekday() not in (1, 3) or not topics:
        return []
    turn = 2 * (2 * ((day - EVIDENCE_START).days // 7) + (day.weekday() == 1))
    picks = [divmod(n, len(topics)) for n in (turn, turn + 1)]
    return [(topics[i]["topic"], topics[i]["seeds"][lap % len(topics[i]["seeds"])]) for lap, i in picks]


def followup_topics(root, day, lane):
    return [topic for topic, _ in followup_seeds(root, day)] if lane == "life" else []


def discovery_seeds(root, day, lane):
    # Only versioned public topic phrases may leave the machine.
    catalog = json.loads((root / "config/google_discovery.json").read_text())
    config = catalog[lane]
    if lane == "life":
        focus = json.loads((root / "config/life_sources.json").read_text())["focus"]
        topics = focus[day.weekday()] if day.weekday() < len(focus) else list(config)
    else:
        topics = list(config)
    week = day.toordinal() // 7
    # Rotate across adjacent days too, so Tuesday through Thursday do not reuse the same leads.
    offset = day.weekday() if lane == "life" else 0
    seeds = [(topic, config[topic][(week + offset) % len(config[topic])]) for topic in topics]
    if lane == "life" and (slot(day) or {}).get("track") == "experiment" and catalog.get("lab"):
        # Each fortnight has one Thursday and two Wednesday experiments.
        fortnight, offset = divmod((day - LIFE_START).days, 14)
        index = 3 * fortnight + (0 if offset == 0 else 1 if offset == 6 else 2)
        seeds.insert(0, ("생활 실험", catalog["lab"][index % len(catalog["lab"])]))
    if lane == "life":
        seeds = followup_seeds(root, day) + seeds
    assignment = assignment_for(day, lane)
    if assignment:
        seeds = [(assignment["family"], assignment["seed"])] + [
            pair for pair in seeds if pair[0] != assignment["family"]]
    return seeds


# Choose questions for investigation, never infer popularity from completion order.
NOISE = re.compile(r"디시|참교육|쿠폰|크랙|갤러리 추천|불법 다운로드|할인코드|프로모션 코드")
TASK = re.compile(r"사용법|설정|방법|검증|측정|예시|실험|자동화|테스트|잘리|metrics?|example|testing|compar", re.I)
LIST_ONLY = re.compile(r"추천|모음|순위|베스트|사이트|다운로드|초기화|갤러리|reddit", re.I)
FOCUS_ORDER = {"skills": "스킬 호출", "models": "모델 선택", "workflows": "개발 과제", "evals": "평가와 재현"}


TOOL_INTENT = re.compile(r"무료|어플|앱$|프로그램|계산기|변환기|사이트|다운로드|템플릿|온라인 도구")
CONCRETE = re.compile(r"\d+\s*(?:kb|mb|gb|wh|mah|원|개|장|분)|정격|안됨|오류|실패|차이|깨짐|초과", re.I)


def review_groups(rows, brief, day=None, first=()):
    """Keep the raw observations separate from question-first editorial ordering."""
    families = {}
    for row in rows:
        topic = row["topic"]
        family = "취소·환불" if topic in ("구매와 반품", "소비자 분쟁", "정기결제") else topic
        if NOISE.search(row["keyword"]):
            continue
        families.setdefault(family, []).append(row)
    order = []
    if brief and brief["track"] == "experiment":
        order = ["생활 실험", "시간 절약", "저장 공간"]
    if brief and brief["track"] == "practical" and day:
        order = {
            0: ["통신비", "취소·환불", "생활요금"],
            1: ["저장 공간", "휴대폰 사용", "계정 관리"],
            3: ["취소·환불", "통신비", "공공서비스"],
        }.get(day.weekday(), [])
    if brief and brief["track"] == "it" and day:
        order = [FOCUS_ORDER[focus(day)]]
    order = [*first, *order]

    def priority(row):
        term = row["keyword"]
        return (bool(LIST_ONLY.search(term)), bool(TOOL_INTENT.search(term)) and not row.get("condition"),
                not row.get("condition"), not CONCRETE.search(term), not TASK.search(term))

    groups = []
    for family, candidates in families.items():
        ranked = sorted(candidates, key=priority)
        groups.append(dict(family=family, keyword=ranked[0]["keyword"],
                           related=[r["keyword"] for r in ranked[1:]], needs_review=True))
    return sorted(groups, key=lambda r: (bool(LIST_ONLY.search(r["keyword"])),
                                        order.index(r["family"]) if r["family"] in order else len(order)))


def lab_prompt(family, seed, lane):
    """Investigation instructions, not observations or invented measurements."""
    if lane == "it":
        return {
            "스킬 호출": "동일한 요청 쌍에서 스킬 누락과 오호출을 나눠 세고 채점표로 남긴다.",
            "모델 선택": "같은 입력·도구·예산에서 검증된 성공 한 건당 비용을 계산한다.",
            "평가와 재현": "시도 횟수에 따른 성공률 차이를 같은 원자료로 다시 계산한다.",
        }.get(family, "같은 변경의 전후 테스트와 실패 사례, 사람이 확인할 항목을 남긴다.")
    if "보조배터리" in seed:
        return "같은 셀 에너지와 같은 출력 전압·전류 조건에서 정격 용량을 Wh로 환산하고 실제 충전 횟수와 구분한다."
    if re.search("결제|요금|환불|배송|위약금|환급", seed):
        return "합성 청구서에서 조건 하나를 바꿔 총액이 역전되는 지점과 독자용 계산식을 보여 준다."
    if re.search("사진|문서|영상|스캔|pdf|csv|엑셀|파일", seed, re.I):
        return "같은 가상 파일에 설정 하나만 바꿔 크기와 잃은 정보를 대조한다. 원본과 판독 샘플을 준비한다."
    return "처음 막힌 화면과 정상 화면의 차이를 한 가지로 좁힌다. 되돌리는 절차와 예외를 짝짓는다."


def research_queue(google, leads, lane, seeds=()):
    """Pair a broad competitor check with a real-world constraint. No new demand signals."""
    terms = {r["keyword"]: r.get("seed") for r in google.get("candidates", []) if r.get("keyword")}
    queue = []
    seen = set()

    def add(family, keyword, seed, origin):
        key = normalize_term(seed)
        if not key or key in seen or NOISE.search(keyword) or LIST_ONLY.search(keyword):
            return
        seen.add(key)
        if lane == "it":
            case = f'site:github.com "issues" {seed} failure reproduction'
            comparison = f"{seed} evaluation baseline failure cases benchmark"
        elif re.search("pdf|스캔", seed, re.I) and re.search("압축|용량", keyword):
            case = "PDF 제출 파일 용량 제한 MB 식별 가능 site:ac.kr"
            comparison = "PDF 용량 줄이기 압축 화질 비교 글씨 깨짐"
        elif family in ("생활 실험", "저장 공간", "시간 절약", "휴대폰 사용", "계정 관리"):
            case = f"{seed} 문제 해결 고객센터 한국"
            comparison = f"{seed} 원본 설정 차이 직접 테스트"
        elif family in ("생활요금", "통신비", "교통", "취소·환불"):
            case = f"{seed} 적용 기준 예외 소비자 상담"
            comparison = f"{seed} 계산 실제 사례 비교"
        else:
            case = f"{seed} 조건 제한 안내 site:go.kr"
            comparison = f"{seed} 실제 신청 실패 해결 후기"
        # Keep feed headlines as pointers only. A single shared generic word is too weak.
        terms = set(re.findall(r"[가-힣a-z0-9]{2,}", seed.casefold()))
        nearby = []
        for row in leads:
            title = row.get("title")
            if not isinstance(title, str) or not row.get("url"):
                continue
            matches = sum(term in title.casefold() for term in terms)
            if (matches >= 2 or (matches and len(terms) == 1 and len(seed) >= 4)
                    or (origin == "feed" and title == keyword)):
                nearby.append(dict(title=title, url=row["url"]))
            if len(nearby) == 2:
                break
        queue.append(dict(family=family, lead=keyword, origin=origin, related_leads=nearby,
                          case_query=case, competitor_query=comparison,
                          lab_prompt=lab_prompt(family, seed, lane),
                          answer_query=f"{seed} " + ("공식 문서 예제 평가 도구" if lane == "it" else "공식 안내 무료 도구"),
                          check_direct_answer=True, needs_review=True))

    for group in google.get("review_groups", []):
        keyword = group["keyword"]
        add(group["family"], keyword, terms.get(keyword) or keyword, "suggestion")
    # Keep public feed leads and catalog fallbacks distinct from observed autocomplete.
    for row in leads:
        if len(queue) >= 6:
            break
        title = row.get("title")
        if isinstance(title, str) and title.strip() and row.get("url"):
            words = re.findall(r"[가-힣a-zA-Z0-9]{2,}", title)
            if words:
                add(row.get("topic") or lane, title, " ".join(words[:5]), "feed")
    # A popular feed can otherwise occupy every slot with one product.
    for topic, seed in seeds:
        if len({q["family"] for q in queue}) >= 3:
            break
        if topic not in {q["family"] for q in queue}:
            add(topic, seed, seed, "catalog")
    first = {}
    for lead in queue:
        first.setdefault(lead["family"], lead)
    return list(first.values()) + [q for q in queue if first[q["family"]] is not q]


def collect(seeds, day, lane, fetch=fetch_url):
    health, groups, seen = {}, [], set()
    for topic, seed in seeds:
        prefix = seed.strip() + " "
        key_prefix = normalize_term(prefix)
        url = "https://suggestqueries.google.com/complete/search?" + urlencode(
            dict(client="firefox", hl="ko", gl="kr", q=prefix))
        health[topic] = dict(seed=seed, count=0)
        try:
            data = json.loads(fetch(url, timeout=5, max_attempts=1))
            if (not isinstance(data, list) or len(data) < 2 or data[0] != prefix
                    or not isinstance(data[1], list)):
                raise ValueError
        except (OSError, HTTPException, ValueError, LookupError) as exc:
            health[topic]["error"] = type(exc).__name__
            if isinstance(exc, HTTPError) and exc.code in (403, 429):
                health[topic]["deferred"] = True
                break
            continue
        candidates = []
        for text in data[1][:10]:
            if not isinstance(text, str) or len(text) > 100:
                continue
            term = " ".join(text.split())
            key = normalize_term(term)
            if key in seen or not key.startswith(key_prefix) or key == key_prefix:
                continue
            seen.add(key)
            candidates.append(dict(keyword=term, topic=topic, seed=seed, signal="google_kr_suggestion",
                                   needs_review=True, condition=bool(CONDITION.search(key[len(key_prefix):]))))
        candidates.sort(key=lambda row: not row["condition"])
        health[topic]["count"] = len(candidates)
        groups.append(candidates)
    # Interleave topics. Autocomplete position is not a measure of monthly demand.
    rows = [row for group in zip_longest(*groups) for row in group if row]
    brief = slot(day)
    if brief and (lane == "it") != (brief["track"] == "it"):
        brief = None
    return dict(day=str(day), lane=lane, brief=brief, sources=health, candidates=rows,
                review_groups=review_groups(rows, brief, day),
                status="REVIEW_REQUIRED" if rows else "DIRECT_RESEARCH_REQUIRED")


def read_inbox(root, day, lane):
    path = Path(root) / ".local-drafts/google-inbox" / f"{day}-{lane}.json"
    try:
        data = json.loads(path.read_text())
        if (data["day"] == str(day) and data["lane"] == lane and isinstance(data["candidates"], list)
                and all(isinstance(r, dict) and isinstance(r.get("topic"), str) and isinstance(r.get("keyword"), str) and isinstance(r.get("seed", ""), str) and r.get("signal") == "google_kr_suggestion"
                        for r in data["candidates"])
                and isinstance(data["sources"], dict) and all(isinstance(v, dict) for v in data["sources"].values())):
            data["status"] = "REVIEW_REQUIRED" if data["candidates"] else "DIRECT_RESEARCH_REQUIRED"
            data["review_groups"] = review_groups(data["candidates"], slot(day), day, followup_topics(root, day, lane))
            return data
    except (OSError, ValueError, TypeError, KeyError):
        pass
    return dict(status="DIRECT_RESEARCH_REQUIRED", candidates=[])


def checks_path(root, day):
    return Path(root) / ".local-drafts/google-inbox" / f"{day}-checks.json"


def read_checks(root, day):
    """Phrases that were looked up directly today and really appear in Korean autocomplete."""
    try:
        rows = json.loads(checks_path(root, day).read_text(encoding="utf-8"))
        return [k for k, seen in rows.items() if seen is True]
    except (OSError, ValueError, AttributeError):
        return []


def check(phrase, day, root=ROOT, fetch=fetch_url):
    """Does Google complete this phrase as typed? Presence only, not search volume."""
    term = " ".join(phrase.split())
    url = "https://suggestqueries.google.com/complete/search?" + urlencode(dict(client="firefox", hl="ko", gl="kr", q=term))
    data = json.loads(fetch(url, timeout=5, max_attempts=1))
    if not isinstance(data, list) or len(data) < 2 or not isinstance(data[1], list):
        raise ValueError("unexpected_autocomplete_response")
    related = [r for r in data[1] if isinstance(r, str) and normalize_term(r).startswith(normalize_term(term))]
    path = checks_path(root, day)
    try:
        rows = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        rows = {}
    rows[term] = bool(related)
    save(path, rows)
    return dict(keyword=term, observed=bool(related), related=related[:10])


def run(lane, day, root=ROOT):
    target = root / ".local-drafts/google-inbox" / f"{day}-{lane}.json"
    current = read_inbox(root, day, lane)
    health = current.get("sources", {})
    if any(s.get("deferred") for s in health.values()):
        return current
    seeds = discovery_seeds(root, day, lane)
    active = dict(seeds)
    health = {k: v for k, v in health.items() if k in active and active[k] == v.get("seed")}
    pending = [(topic, seed) for topic, seed in seeds
               if topic not in health or (health[topic].get("error") and not health[topic].get("retried"))]
    if not pending and len(health) == len(current.get("sources", {})):
        return current
    result = collect(pending, day, lane)
    for topic, state in result["sources"].items():
        if topic in health:
            state["retried"] = True
    result["sources"] = {**health, **result["sources"]}
    existing = [r for r in current["candidates"] if r["topic"] in health and active[r["topic"]] == r.get("seed")]
    seen = {normalize_term(r["keyword"]) for r in existing}
    result["candidates"] = existing + [r for r in result["candidates"] if normalize_term(r["keyword"]) not in seen]
    result["review_groups"] = review_groups(result["candidates"], result["brief"], day, followup_topics(root, day, lane))
    result["status"] = "REVIEW_REQUIRED" if result["candidates"] else "DIRECT_RESEARCH_REQUIRED"
    save(target, result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--lane", choices=("life", "it"))
    action.add_argument("--check", metavar="검색어", help="이 문구가 오늘 구글 자동완성에 나오는지 확인")
    opts = parser.parse_args()
    today = dt.datetime.now(KST).date()
    print(json.dumps(check(opts.check, today) if opts.check else run(opts.lane, today), ensure_ascii=False, indent=2))
