"""Friday discovery. Pair recent public questions with older, independent problems."""
import datetime as dt
import gzip
from html import unescape
from http.client import HTTPException
import json
import re
from urllib.parse import urlencode, urlsplit
from urllib.request import urlopen
from xml.etree import ElementTree as ET
from zoneinfo import ZoneInfo

from . import collect_automation, google_discovery
from .collect_news import fetch_url, parse_feed
from .search_demand import ROOT, evidence_host

KST = ZoneInfo("Asia/Seoul")
# Each experiment is an editorial hypothesis. Never count one as a user question.
EXPERIMENTS = (
    ("docker", "localhost", (r"localhost|127\.0\.0\.1", r"access|connect|unreachable|reach|refused|unable to open", r"from (a |the )?(docker )?container|inside (a |the )?(docker )?container"),
     "내 컴퓨터와 컨테이너에서 같은 localhost를 열었을 때 도착하는 곳이 왜 다를까?"),
    ("github-actions", "schedule", (r"cron|schedul", r"skip|not run|never|not trigger|doesn.t|delay"),
     "커밋을 바꾸지 않았는데 예약 작업만 건너뛰는 이유를 어디서 구분할까?"),
    ("typescript", "undefined", (r"undefined", r"\bnull\b", r"object|json|type", r"convert|replac|transform|map\b"),
     "undefined를 null로 바꿀 때 타입 선언과 실제 전송값은 어떻게 달라질까?"),
    ("python", "tuple", (r"tuple", r"\+=|augmented assignment|in.place add"),
     "튜플 안의 리스트에 +=를 썼더니 오류가 났다. 그런데 왜 값은 바뀌었을까?"),
    ("ollama", "seed", (r"seed|determin", r"output|response|reproduc|different|same"),
     "같은 모델과 시드를 쓰면 다른 컴퓨터에서도 같은 답이 나올까?"),
    ("playwright", "headed", (r"headed", r"display server|xvfb|no display|x server|without a display"),
     "자동 테스트에서 창 모드만 실패할 때 디스플레이와 렌더링 차이를 어떻게 구분할까?"),
    ("docker", "volume", (r"volume|bind mount", r"miss|empty|hid|disappear|not (found|visible)|overwrit"),
     "이미지에 복사한 파일이 볼륨을 연결하자마자 사라진 이유는?"),
    ("git", "ignored", (r"ignor", r"\btracked|already (added|committed)|still (show|track)"),
     "gitignore에 적었는데 왜 이미 올린 파일은 계속 변경 목록에 뜰까?"),
    ("sql", "left join", (r"left (outer )?join", r"where", r"null|missing|inner|filter"),
     "LEFT JOIN의 조건을 WHERE로 옮겼더니 왜 일부 행이 사라질까?"),
    ("javascript", "forEach", (r"foreach", r"async|await", r"wait|order|before|promise"),
     "await를 붙여도 forEach 바깥 코드가 먼저 끝나는 이유는?"),
    ("python", "rounding", (r"round", r"float|decimal|precision|sum|incorrect"),
     "계산기를 바꿨더니 합계가 달라진다. 반올림 순서와 표현 오차를 가려낼 수 있을까?"),
)


def related(title, patterns):
    return all(re.search(p, title, re.I) for p in patterns) and not re.search(
        r"access denied for user|authentication failed|password|authorization failed", title, re.I)


ERRORS = (OSError, HTTPException, ValueError, LookupError, ET.ParseError, EOFError, OverflowError)


def search(tag, title, before, after):
    query = urlencode(dict(site="stackoverflow", tagged=tag, title=title, sort="votes", pagesize=75,
                           todate=int(before.timestamp()), fromdate=int(after.timestamp())))
    with urlopen("https://api.stackexchange.com/2.3/search/advanced?" + query, timeout=7) as reply:
        raw = reply.read()
    return json.loads(gzip.decompress(raw) if raw.startswith(b"\x1f\x8b") else raw)


def feed_questions(text, url):
    # Stack Overflow may bring an old question to the top after an edit.
    root = ET.fromstring(text)
    if root.tag.split("}")[-1] == "feed":
        for entry in root:
            if entry.tag.split("}")[-1] == "entry":
                for child in list(entry):
                    if child.tag.split("}")[-1] == "updated":
                        entry.remove(child)
        text = ET.tostring(root, encoding="unicode")
    return parse_feed(text, url)


def discovery_queue(questions, comparisons):
    """Reserve a separate inspection list for questions outside the predefined examples."""
    paired = {p["recent"]["url"] for p in comparisons}
    queue = {}
    for row in questions:
        if row["url"] in paired:
            continue
        title = row["title"]
        score = int(bool(re.search(r"\b(why|without|instead|versus|vs|but|still|only|difference)\b", title, re.I)))
        score -= int(bool(re.search(r"\bv?\d+\.\d+\b|\b(upgrade|release)\b", title, re.I)))
        if row["tag"] not in queue or score > queue[row["tag"]][0]:
            queue[row["tag"]] = (score, row)
    return [dict(row, needs_review=True) for _, row in sorted(queue.values(), key=lambda pair: -pair[0])]


def archive_entries(path, now):
    """Previously read issue reports from other sites. Never count them as recent demand."""
    if not path.exists():
        return []
    rows = json.loads(path.read_text())
    if not isinstance(rows, list):
        raise ValueError("expected a list of archive entries")
    result = []
    for row in rows:
        stamp = dt.datetime.fromisoformat(row["published_at"])
        if (not stamp.tzinfo or not evidence_host(row["url"]) or not row["title"].strip()
                or not row["tag"].strip() or stamp > now - dt.timedelta(days=730)):
            raise ValueError("check archived question metadata")
        result.append(row)
    return result


def collect_questions(now, fetch=fetch_url, lookup=search, archive=()):
    questions, health, pairs = {}, {}, []
    for tag in dict.fromkeys([e[0] for e in EXPERIMENTS] + ["git", "sql", "javascript", "linux"]):
        url = "https://stackoverflow.com/feeds/tag/" + tag
        health[tag] = {"recent": 0}
        try:
            rows = feed_questions(fetch(url), url)
        except ERRORS as exc:
            health[tag]["error"] = type(exc).__name__
            continue
        for item in rows:
            try:
                stamp = dt.datetime.fromisoformat(item["published_at"])
                link = urlsplit(item["url"])
                if (not stamp.tzinfo or not now - dt.timedelta(days=90) <= stamp <= now
                        or link.scheme != "https" or link.netloc != "stackoverflow.com"
                        or not re.match(r"^/questions/[1-9]\d*(?:/|$)", link.path)
                        or re.search(r"\[(closed|duplicate|migrated)\]", item["title"], re.I)):
                    continue
            except (TypeError, ValueError, KeyError):
                continue
            health[tag]["recent"] += 1
            questions.setdefault(link.path.split("/")[2], dict(title=item["title"][:240], url=item["url"], tag=tag,
                                                    published_at=stamp.astimezone(KST).isoformat()))
    # Search two non-overlapping time windows. Stop API requests immediately on backoff.
    api = "ok"
    # Prioritize patterns actually seen in today's feed when the API budget runs low.
    def found(entry):
        return any(q["tag"] == entry[0] and related(q["title"], entry[2]) for q in questions.values())

    for tag, title, patterns, hypothesis in sorted(EXPERIMENTS, key=found, reverse=True):
        if api != "ok":
            break
        recent, older = now - dt.timedelta(days=365), now - dt.timedelta(days=730)
        matches = [r for r in questions.values() if r["tag"] == tag and related(r["title"], patterns)]
        pair = []
        for start, end in [(recent, now), (dt.datetime(2008, 1, 1, tzinfo=KST), older)]:
            if pair:
                saved = next((r for r in archive if r["tag"] == tag and related(r["title"], patterns)
                              and start <= dt.datetime.fromisoformat(r["published_at"]) <= end
                              and urlsplit(r["url"]).hostname != urlsplit(pair[0]["url"]).hostname), None)
                if saved:
                    pair.append(saved)
                    break
            if not pair and matches:
                pair.append(matches[0])
                continue
            try:
                data = lookup(tag, title, end, start)
                if data.get("backoff") or data.get("quota_remaining", 100) < 10:
                    api = "deferred"
                    break
                hits = []
                for item in data["items"]:
                    name = unescape(item["title"])
                    stamp = dt.datetime.fromtimestamp(item["creation_date"], KST)
                    if ("closed_date" not in item and start <= stamp <= end and tag in item["tags"]
                            and related(name, patterns) and type(item["question_id"]) is int):
                        hits.append(dict(title=name[:240], tag=tag, published_at=stamp.isoformat(),
                                         url=f"https://stackoverflow.com/questions/{item['question_id']}"))
                if not hits:
                    break
                pair.append(hits[0])
                if len(pair) == 1:
                    questions.setdefault(pair[0]["url"].split("/")[4], pair[0])
            except ERRORS + (TypeError, AttributeError) as exc:
                api = type(exc).__name__
                break
        if len(pair) == 2 and (urlsplit(pair[1]["url"]).hostname != "stackoverflow.com"
                               or pair[0]["url"].split("/")[4] != pair[1]["url"].split("/")[4]):
            pairs.append(dict(hypothesis=hypothesis, recent=pair[0], older=pair[1], needs_review=True))
    return dict(day=str(now.astimezone(KST).date()), sources=health, archive_status=api,
                questions=list(questions.values()), comparisons=pairs,
                discovery=discovery_queue(questions.values(), pairs))


def main():
    target = ROOT / ".local-drafts/it-inbox"
    target.mkdir(parents=True, exist_ok=True)
    now = dt.datetime.now(KST)
    google = google_discovery.run("it", now.date())
    try:
        archive = archive_entries(target / "archive.json", now)
        status = "ok" if archive else "empty"
    except ERRORS + (TypeError, AttributeError):
        archive, status = [], "invalid"
    result = collect_questions(now, archive=archive)
    result["local_archive"] = status
    result["google_count"] = len(google["candidates"])
    tmp = target / "questions.tmp"
    tmp.write_text(json.dumps(result, ensure_ascii=False, indent=2))
    tmp.replace(target / "questions.json")
    print(json.dumps(dict(day=result["day"], google_count=result["google_count"], questions=len(result["questions"]), sources=result["sources"],
                          discovery=len(result["discovery"]), comparisons=len(result["comparisons"]),
                          archive_status=result["archive_status"], local_archive=result["local_archive"])))
    return collect_automation.main(["--today", "--output-dir", str(target)])


if __name__ == "__main__":
    raise SystemExit(main())
