"""A dated editorial choice orders research. It never counts as observed demand."""
import json
from pathlib import Path
from .collection.market_observations import normalize_term

CALENDAR = Path(__file__).resolve().parents[1] / "config/editorial_assignments.json"


def assignment_for(day, lane):
    entry = json.loads(CALENDAR.read_text()).get(str(day))
    return entry if entry and entry["lane"] == lane else None


def matches_assignment(entry, item):
    if not entry:
        return True
    market = item["market"]
    question = item["external_demand"]["question"]
    subject = normalize_term(entry["subject"])
    return (subject in normalize_term(market["keyword"]) and subject in normalize_term(question)
            and normalize_term(entry["focus"]) in normalize_term(question)
            and all(url in item["official_evidence"] for url in entry["sources"]))


def check_assignment_copy(entry, html):
    if not entry:
        return
    from .publishing.writing import ReaderCopy

    page = ReaderCopy(html)
    body = normalize_term(" ".join(page.blocks))
    required = [entry["subject"], entry["focus"], *entry.get("models", [])]
    if (not page.links.issuperset(entry["sources"])
            or any(normalize_term(term) not in body for term in required)):
        raise ValueError("지정 주제와 비교 모델, 공식 출처를 본문에서 확인하세요.")
