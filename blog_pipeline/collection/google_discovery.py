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
from .collect_news import fetch_url
from .market_observations import normalize_term
from .search_demand import ROOT

KST = ZoneInfo("Asia/Seoul")
CONDITION = re.compile(r"압축|화질|원본|복원|줄이기|잘림|손실|왜|환급|취소|안됨|안될|차이|오류|계산|경우|사라|실패|초과|없이|중복|기준|불가|부분|복구|한개|1개|깨짐|변경|때|이유|전후|환불|비교|적용|안되|안돼|안되는|다른")


def discovery_seeds(root, day, lane):
    # Only versioned public topic phrases may leave the machine.
    catalog = json.loads((root / "config/google_discovery.json").read_text())
    config = catalog[lane]
    if lane == "life":
        focus = json.loads((root / "config/life_sources.json").read_text())["focus"]
        topics = focus[day.weekday()] if day.weekday() < 4 else list(config)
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
    return seeds


def review_groups(rows, brief):
    """Offer one starting question per task family, preserving the raw demand evidence."""
    families = {}
    for row in rows:
        topic = row["topic"]
        family = "취소·환불" if topic in ("구매와 반품", "소비자 분쟁", "정기결제") else topic
        if re.search(r"디시|참교육|쿠폰 받|크랙|갤러리 추천", row["keyword"]):
            continue
        families.setdefault(family, []).append(row["keyword"])
    order = []
    if brief and brief["track"] == "experiment":
        order = ["생활 실험", "시간 절약", "저장 공간"]
    keys = sorted(families, key=lambda key: order.index(key) if key in order else len(order))
    return [dict(family=k, keyword=families[k][0], related=families[k][1:], needs_review=True) for k in keys]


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
                review_groups=review_groups(rows, brief),
                status="REVIEW_REQUIRED" if rows else "DIRECT_RESEARCH_REQUIRED")


def read_inbox(root, day, lane):
    path = Path(root) / ".local-drafts/google-inbox" / f"{day}-{lane}.json"
    try:
        data = json.loads(path.read_text())
        if (data["day"] == str(day) and data["lane"] == lane and isinstance(data["candidates"], list)
                and all(isinstance(r, dict) and isinstance(r.get("keyword"), str) and r.get("signal") == "google_kr_suggestion"
                        for r in data["candidates"])
                and isinstance(data["sources"], dict) and all(isinstance(v, dict) for v in data["sources"].values())):
            return data
    except (OSError, ValueError, TypeError, KeyError):
        pass
    return dict(status="DIRECT_RESEARCH_REQUIRED", candidates=[])


def run(lane, day, root=ROOT):
    target = root / ".local-drafts/google-inbox" / f"{day}-{lane}.json"
    current = read_inbox(root, day, lane)
    if current.get("candidates") or any(s.get("deferred") for s in current.get("sources", {}).values()):
        return current
    result = collect(discovery_seeds(root, day, lane), day, lane)
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_suffix(".tmp")
    temp.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    temp.replace(target)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lane", choices=("life", "it"), required=True)
    opts = parser.parse_args()
    print(json.dumps(run(opts.lane, dt.datetime.now(KST).date()), ensure_ascii=False, indent=2))
