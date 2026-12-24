"""Public Korean autocomplete leads. No personal queries, SERP scraping or volume estimates."""
import datetime as dt
from http.client import HTTPException
import json
from itertools import zip_longest
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from urllib.error import HTTPError
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from .search_demand import LIFE_START, ROOT
from .web import fetch_url

KST = ZoneInfo("Asia/Seoul")
INBOX = ".local-drafts/google-inbox"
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


def followup_topics(root, day):
    return [topic for topic, _ in followup_seeds(root, day)]


def normalize_term(term):
    return re.sub(r"\s+", "", term).casefold()


def track(day):
    """Wednesday and every other Thursday change one setting and compare. Other days weigh a choice."""
    week = (day - LIFE_START).days // 7
    return "experiment" if day.weekday() == 2 or (day.weekday() == 3 and week % 2 == 0) else "practical"


def discovery_seeds(root, day):
    # Only versioned public topic phrases may leave the machine.
    catalog = json.loads((Path(root) / "config/google_discovery.json").read_text(encoding="utf-8"))
    config, focus = catalog["life"], catalog["focus"]
    topics = focus[day.weekday()] if day.weekday() < len(focus) else list(config)
    week = day.toordinal() // 7
    # Rotate across adjacent days too, so Tuesday through Thursday do not reuse the same leads.
    seeds = [(topic, config[topic][(week + day.weekday()) % len(config[topic])]) for topic in topics]
    if day.weekday() < 5 and track(day) == "experiment":
        # Each fortnight has one Thursday and two Wednesday experiments.
        fortnight, offset = divmod((day - LIFE_START).days, 14)
        index = 3 * fortnight + (0 if offset == 0 else 1 if offset == 6 else 2)
        seeds.insert(0, ("생활 실험", catalog["lab"][index % len(catalog["lab"])]))
    return followup_seeds(root, day) + seeds


NOISE = re.compile(r"디시|참교육|쿠폰|크랙|갤러리 추천|불법 다운로드|할인코드|프로모션 코드")
LIST_ONLY = re.compile(r"추천|모음|순위|베스트|사이트|다운로드|초기화|갤러리|reddit", re.I)
TOOL_INTENT = re.compile(r"무료|어플|앱$|프로그램|계산기|변환기|사이트|다운로드|템플릿|온라인 도구")


def collect(seeds, day, fetch=fetch_url):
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
    return dict(day=str(day), sources=health, candidates=rows)


def read_inbox(root, day):
    """Today's saved answers. A damaged file counts as no answers."""
    try:
        data = json.loads((Path(root) / INBOX / f"{day}.json").read_text(encoding="utf-8"))
        if (data["day"] == str(day) and isinstance(data["candidates"], list)
                and all(isinstance(r, dict) and isinstance(r.get("topic"), str) and isinstance(r.get("keyword"), str) and isinstance(r.get("seed", ""), str) and r.get("signal") == "google_kr_suggestion"
                        for r in data["candidates"])
                and isinstance(data["sources"], dict) and all(isinstance(v, dict) for v in data["sources"].values())):
            return data
    except (OSError, ValueError, TypeError, KeyError):
        pass
    return dict(candidates=[])


def save(target, data):
    """Replace the file in one step, so an interrupted run never leaves half of it."""
    target.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=target.parent, mode="w", encoding="utf-8", delete=False) as tmp:
        json.dump(data, tmp, ensure_ascii=False, indent=2)
        tmp.write("\n")
    Path(tmp.name).replace(target)


def run(day, root=ROOT):
    """Ask each seed once a day, and a failed one once more. Stop for the day when Google says no."""
    current = read_inbox(root, day)
    health = current.get("sources", {})
    if any(s.get("deferred") for s in health.values()):
        return current
    seeds = discovery_seeds(root, day)
    active = dict(seeds)
    health = {k: v for k, v in health.items() if k in active and active[k] == v.get("seed")}
    pending = [(topic, seed) for topic, seed in seeds
               if topic not in health or (health[topic].get("error") and not health[topic].get("retried"))]
    if not pending and len(health) == len(current.get("sources", {})):
        return current
    result = collect(pending, day)
    for topic, state in result["sources"].items():
        if topic in health:
            state["retried"] = True
    result["sources"] = {**health, **result["sources"]}
    existing = [r for r in current["candidates"] if r["topic"] in health and active[r["topic"]] == r.get("seed")]
    seen = {normalize_term(r["keyword"]) for r in existing}
    result["candidates"] = existing + [r for r in result["candidates"] if normalize_term(r["keyword"]) not in seen]
    save(Path(root) / INBOX / f"{day}.json", result)
    return result
