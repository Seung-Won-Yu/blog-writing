"""Public developer problems, research leads and methods for the Friday edition."""
import datetime as dt
from http.client import HTTPException
import json
import re
from urllib.error import HTTPError
from urllib.parse import urlencode
from xml.etree.ElementTree import ParseError

from .collect_news import fetch_url, parse_feed
from .search_demand import LIFE_START


NOISE = re.compile(r"context menu|usage credits|billing|subscription|rate limit|usage limit|pricing|outage|sign[- ]?in|login|api flagging|quota|reimbursement", re.I)

# Keywords are editorial inputs, never personal history, private code or incoming issue text.
FIELDS = {
    "skills": ("skill", "스킬이 필요한 요청과 불필요한 요청에서 각각 어떤 오호출과 누락이 생기는가?",
               "https://developers.openai.com/blog/eval-skills", "https://arxiv.org/abs/2603.15401"),
    "models": ("model", "같은 과제·도구·예산에서 모델을 바꾸면 검증된 성공 한 건에 드는 비용은?",
               "https://www.tbench.ai/?version=2.0", "https://arxiv.org/abs/2602.12670"),
    "workflows": ("context", "코드 변경과 리뷰를 나눴을 때 어떤 결함을 놓치고 얼마나 재작업하는가?",
                  "https://www.anthropic.com/engineering/equipping-agents-for-the-real-world-with-agent-skills",
                  "https://agentskills.io/specification"),
    "evals": ("benchmark", "한 번 성공하는 에이전트와 반복해서 성공하는 에이전트를 어떻게 구분하는가?",
              "https://www.anthropic.com/research/demystifying-evals-for-ai-agents",
              "https://www.skillsbench.ai/"),
}
ERRORS = (OSError, HTTPException, ValueError, LookupError, TypeError, ParseError, OverflowError)
REPOS = ("openai/codex", "anthropics/claude-code", "google-gemini/gemini-cli", "promptfoo/promptfoo")
PAPERS = ("https://rss.arxiv.org/rss/cs.SE", "https://rss.arxiv.org/rss/cs.AI")
AGENT = re.compile(r"coding agents?|agentic (coding|software)|agent skills?|tool[- ](?:use|using|calling)|"
                   r"software engineering agents?|code agents?|SWE[- ]|agent (benchmarks?|eval|harness)", re.I)


def focus(day):
    return tuple(FIELDS)[((day - LIFE_START).days // 7) % len(FIELDS)]


def recent(stamp, now, days):
    date = dt.datetime.fromisoformat(stamp)
    return date.tzinfo is not None and now - dt.timedelta(days=days) <= date <= now


def collect(now, fetch=fetch_url, *, edition=None, channel="all"):
    day = now.date()
    lead = focus(edition or day)
    topics = sorted(FIELDS, key=lambda field: field != lead)
    briefs = [dict(field=k, question=FIELDS[k][1], references=FIELDS[k][2:], needs_review=True)
              for k in topics]
    health, questions, papers = {}, {}, {}
    repos = " ".join("repo:" + repo for repo in REPOS)
    for field in topics if channel in ("all", "issues") else ():
        query = f"is:issue {repos} in:title {FIELDS[field][0]} created:>={day - dt.timedelta(days=180)}"
        url = "https://api.github.com/search/issues?" + urlencode(dict(q=query, sort="comments", per_page=15))
        health[field] = {"count": 0}
        try:
            items = json.loads(fetch(url, timeout=6, max_attempts=1))["items"]
            for row in items:
                try:
                    link = row["html_url"]
                    if (not any(re.fullmatch(rf"https://github.com/{re.escape(repo)}/issues/[1-9]\d*", link)
                                for repo in REPOS)
                            or "pull_request" in row or link in questions or row.get("state_reason") == "duplicate"
                            or not recent(row["created_at"], now, 180)
                            or not isinstance(row["title"], str) or not row["title"].strip()
                            or NOISE.search(row["title"])):
                        continue
                    questions[link] = dict(title=row["title"][:220], url=link, published_at=row["created_at"],
                                           field=field, needs_review=True)
                    health[field]["count"] += 1
                    if health[field]["count"] == 5:
                        break
                except ERRORS:
                    continue
        except ERRORS as exc:
            health[field]["error"] = type(exc).__name__
            if isinstance(exc, HTTPError) and exc.code in (403, 429):
                health[field]["deferred"] = True
                break
    for url in PAPERS if channel in ("all", "papers") else ():
        health[url] = {"count": 0}
        try:
            for row in parse_feed(fetch(url, timeout=8, max_attempts=1), url):
                try:
                    link = row["url"]
                    if (not re.fullmatch(r"https://arxiv.org/abs/\d{4}\.\d{4,5}(?:v\d+)?", link)
                            or link in papers or not AGENT.search(row["title"])
                            or not recent(row["published_at"], now, 14)):
                        continue
                    papers[link] = dict(title=row["title"][:220], url=link, announced_at=row["published_at"],
                                        needs_review=True)
                    health[url]["count"] += 1
                    if health[url]["count"] == 10:
                        break
                except ERRORS:
                    continue
        except ERRORS as exc:
            health[url]["error"] = type(exc).__name__
            if isinstance(exc, HTTPError) and exc.code in (403, 429):
                health[url]["deferred"] = True
                break
    return dict(day=str(day), focus=lead, briefs=briefs, questions=list(questions.values()),
                papers=list(papers.values()), sources=health,
                status="REVIEW_REQUIRED" if questions else "DIRECT_RESEARCH_REQUIRED")
