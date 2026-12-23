"""Reader-facing Tistory categories, independent of internal editorial roles."""
import json
from pathlib import Path

from ..collection.search_demand import LIFE_START

# On 2026-12-23 two shelves held one post each. Their topics moved to the shelves readers already use.
CATEGORIES = {
    "생활비 절약": "똑똑한 소비",
    "생활 행정·서비스": "디지털 생활",
    "디지털 생활": "디지털 생활",
    "구매·소비 판단": "똑똑한 소비",
    "AI·업무 효율": "업무 효율",
    "심화 IT": "실전 IT/AI·개발 도구",
}
LEGACY = json.loads((Path(__file__).resolve().parents[2] / "config/tistory_legacy_categories.json").read_text())


def publication_category(day):
    """Require the selected group on new weekday articles, including Friday cases."""
    if (str(day.get("publish_date") or "") >= LIFE_START.isoformat()
            and day.get("content_type") in {"daily_news", "automation_case"}):
        group = (day.get("editorial") or {}).get("market_group")
        if not isinstance(group, str) or group not in CATEGORIES:
            raise ValueError("editorial.market_group must match a selected market group")
        if (day["content_type"] == "automation_case") != (group == "심화 IT"):
            raise ValueError("Only Friday technical articles use 심화 IT")
        return CATEGORIES[group]
    return LEGACY.get(day.get("draft_id") or day.get("revision_of"))


def display_category(meta, draft_id):
    return (LEGACY.get(draft_id) or LEGACY.get(meta.get("revision_of"))
            or meta.get("tistory_category") or meta.get("category") or "")


def checklist_label(category):
    return f"태그 입력 후 카테고리 지정하기 — {category}"
