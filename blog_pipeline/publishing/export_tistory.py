# -*- coding: utf-8 -*-
"""
Tistory-ready post exporter.

Official Tistory Open API publishing has been retired, so this script generates
reviewable HTML that can be pasted into the Tistory editor's HTML mode.

usage:
  python -m blog_pipeline.publishing.export_tistory --today
  python -m blog_pipeline.publishing.export_tistory --latest
  python -m blog_pipeline.publishing.export_tistory --day 2026-07-01
  python -m blog_pipeline.publishing.export_tistory --draft-id 2026-07-04-automation
  python -m blog_pipeline.publishing.export_tistory --all
"""
import argparse
import datetime
import glob
import hashlib
import html
import json
import os
import re
from pathlib import Path
from urllib.parse import urlsplit

from .tistory_category import CATEGORIES, checklist_label, publication_category
from .draft_identity import (
    category_for_content_type,
    category_for_identity,
    editorial_lane_for_identity,
    publication_mode_for_identity,
    regular_schedule_for_identity,
    resolve_draft_identity,
)
from .editorial_format import image_kinds_for_day, is_lead_story, story_heading
from .editorial_quality import (
    estimate_read_minutes as estimate_editorial_read_minutes,
    policy_active,
    project_reader_scores,
    reader_access_scores,
    source_quality_reasons,
)

HERE = Path(__file__).resolve().parents[2]
DAYS_DIR = HERE / "data" / "days"
AUTOMATION_CASES_DIR = HERE / "data" / "automation_cases"
GUIDES_DIR = HERE / "data" / "guides"
PROJECT_LOGS_DIR = HERE / "data" / "project_logs"
OUT_DIR = HERE / "docs" / "tistory"

DEFAULT_BLOG_URL = "https://won0322.tistory.com"
DEFAULT_CATEGORY = category_for_content_type("daily_news")
DEFAULT_TAGS = ["AI", "IT뉴스", "개발뉴스", "정처기", "개발용어", "데일리다이제스트"]
REFERENCE_KIND_LABELS = {
    "official": "공식",
    "documentation": "공식 문서",
    "independent": "독립 자료",
    "reference": "참고 자료",
    "research": "연구",
}
MIN_PUBLISH_REVISION = 7
# From this day a post opens with its answer and goes straight into the story, without a greeting
# or a recap box. Earlier posts are already public in the older shape; exporting them again must
# not change that.
ANSWER_FIRST_FROM = "2026-12-24"
TISTORY_ADFIT_MARKER = (
    '<figure class="ad-wp" contenteditable="false" data-ke-type="revenue" '
    'data-ad-vendor="adfit" data-ad-id-pc="713977" '
    'data-ad-id-mobile="713980"></figure>'
)
AD_BREAK_MARKER = '<div class="digest-ad-break" data-digest-ad-break="true"></div>'
CURIOSITY_RENDER_LANES = {"curiosity_mechanism", "curiosity_myth_history"}


def esc(value):
    return html.escape(html.unescape(str(value or "")), quote=True)


def inline_markup(value):
    """Render only backtick-delimited inline code after escaping every segment."""
    source = html.unescape(str(value or ""))
    parts = re.split(r"(`[^`\n]+`)", source)
    return "".join(
        f"<code>{esc(part[1:-1])}</code>"
        if len(part) >= 2 and part.startswith("`") and part.endswith("`")
        else esc(part)
        for part in parts
    )


def plain(value):
    return " ".join(str(value or "").split())


def safe_http_url(value):
    text = plain(value)
    try:
        parsed = urlsplit(text)
    except ValueError:
        return ""
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
        return ""
    return text


def file_sha256(path):
    try:
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    except OSError:
        return ""


def safe_int(value):
    try:
        return int(value or 0)
    except (TypeError, ValueError, OverflowError):
        return 0


def source_date_label(value):
    text = plain(value)
    if not text:
        return ""
    try:
        published = datetime.datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return ""
    if published.tzinfo is not None:
        published = published.astimezone(
            datetime.timezone(datetime.timedelta(hours=9))
        )
    return f"{published.year}. {published.month}. {published.day}"


def slugify(text):
    text = re.sub(r"[^0-9A-Za-z가-힣._-]+", "-", text.strip())
    return re.sub(r"-{2,}", "-", text).strip("-") or "daily-digest"


def day_files():
    return sorted(DAYS_DIR.glob("*.json"))


def draft_files(
    days_dir=None,
    automation_cases_dir=None,
    guides_dir=None,
    project_logs_dir=None,
):
    """Return every supported source with its collision-safe draft identity."""
    daily_root = Path(days_dir) if days_dir is not None else DAYS_DIR
    automation_root = (
        Path(automation_cases_dir)
        if automation_cases_dir is not None
        else AUTOMATION_CASES_DIR
    )
    guide_root = Path(guides_dir) if guides_dir is not None else GUIDES_DIR
    project_root = (
        Path(project_logs_dir)
        if project_logs_dir is not None
        else PROJECT_LOGS_DIR
    )
    discovered = [
        (resolve_draft_identity(path.stem), path)
        for path in daily_root.glob("*.json")
    ]
    discovered.extend(
        (resolve_draft_identity(f"{path.stem}-extra"), path)
        for path in (daily_root / "extra").glob("*.json")
    )
    discovered.extend(
        (resolve_draft_identity(f"{path.stem}-automation"), path)
        for path in automation_root.glob("*.json")
    )
    discovered.extend(
        (resolve_draft_identity(f"{path.stem}-guide"), path)
        for path in guide_root.glob("*.json")
    )
    discovered.extend(
        (resolve_draft_identity(f"{path.stem}-project"), path)
        for path in project_root.glob("*.json")
    )
    return sorted(discovered, key=lambda item: item[0].draft_id)


def load_day(day_id):
    path = DAYS_DIR / f"{day_id}.json"
    if not path.exists():
        raise SystemExit(f"day not found: {path}")
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def load_draft(draft_id):
    identity = resolve_draft_identity(draft_id)
    path = HERE / identity.source
    if not path.exists():
        raise SystemExit(f"draft not found: {path}")
    with path.open("r", encoding="utf-8") as f:
        day = json.load(f)
    resolve_draft_identity(draft_id, day)
    return day


def latest_day_id():
    files = day_files()
    if not files:
        raise SystemExit(f"no day json files in {DAYS_DIR}")
    return files[-1].stem


def today_day_id():
    return datetime.date.today().isoformat()


def latest_or_today():
    latest = latest_day_id()
    today = today_day_id()
    if latest != today:
        raise SystemExit(
            f"today's data is missing: expected data/days/{today}.json, latest is {latest}. "
            f"Run pipeline_gemini.py first or pass --day {latest} explicitly."
        )
    return latest


def render_content_blocks(blocks, images=None):
    rows = []
    images = images if isinstance(images, dict) else {}
    for block in blocks or []:
        if not isinstance(block, dict):
            continue
        block_type = plain(block.get("t")).lower()
        if block_type == "ad_break":
            rows.append(AD_BREAK_MARKER)
            continue
        if block_type == "visual":
            asset = images.get(plain(block.get("image")))
            visual = build_content_visual(
                asset,
                block.get("caption"),
                dialogue=block.get("dialogue"),
                toon_panel=block.get("toon_panel"),
            )
            if visual:
                rows.append(visual)
            continue
        if block_type == "table":
            headers = block.get("headers") if isinstance(block.get("headers"), list) else []
            table_rows = block.get("rows") if isinstance(block.get("rows"), list) else []
            if not headers or not table_rows:
                continue
            caption = plain(block.get("caption"))
            head_html = "".join(f'<th scope="col">{inline_markup(value)}</th>' for value in headers)
            body_html = "".join(
                "<tr>"
                + "".join(
                    f"<td>{inline_markup(value)}</td>" for value in row
                )
                + "</tr>"
                for row in table_rows
                if isinstance(row, list)
            )
            if not body_html:
                continue
            caption_html = f"<caption>{esc(caption)}</caption>" if caption else ""
            aria = f' aria-label="{esc(caption)}"' if caption else ""
            table_class = "digest-compact-table" if len(headers) <= 2 else "digest-data-table"
            rows.append(
                f'<div class="digest-table-wrap" role="region"{aria} tabindex="0">'
                f'<table class="{table_class}">{caption_html}'
                f"<thead><tr>{head_html}</tr></thead><tbody>{body_html}</tbody></table></div>"
            )
            continue
        if block_type in {"ul", "list"}:
            items = block.get("items") if isinstance(block.get("items"), list) else []
            item_html = "".join(f"<li>{inline_markup(item)}</li>" for item in items if plain(item))
            if item_html:
                rows.append(f'<ul class="digest-bullet-list">{item_html}</ul>')
            continue
        if block_type == "code":
            code = str(block.get("text") or "").strip("\n")
            if not code:
                continue
            language = re.sub(r"[^a-z0-9_-]+", "", plain(block.get("language")).lower())
            language_class = f" language-{language}" if language else ""
            code_html = (
                f'<pre class="digest-code-block{language_class}"><code>{esc(code)}</code></pre>'
            )
            if block.get("collapsed") is True:
                summary = plain(block.get("summary")) or "전체 코드 보기"
                rows.append(
                    '<details class="digest-code-details">'
                    f'<summary>{esc(summary)}</summary>{code_html}</details>'
                )
            else:
                rows.append(code_html)
            continue
        text = plain(block.get("text"))
        if not text:
            continue
        if block_type == "h":
            rows.append(f'<h4 class="digest-subheading">{inline_markup(text)}</h4>')
        elif block_type == "quote":
            rows.append(f'<blockquote class="digest-evidence-quote">{inline_markup(text)}</blockquote>')
        else:
            rows.append(f'<p>{inline_markup(text)}</p>')
    if not rows:
        return ""
    return '<div class="digest-full-content">' + "".join(rows) + "</div>"


def post_title(day):
    editorial = day.get("editorial") or {}
    headline = plain(editorial.get("headline"))
    if headline:
        return trim_text(headline, 70)
    titles = news_titles(day, 1)
    if titles:
        return trim_text(titles[0], 70)
    return "오늘 확인할 AI·개발 소식"


def news_titles(day, limit=None):
    titles = [plain(item.get("title_kr")) for item in day.get("news", [])]
    titles = [title for title in titles if title]
    return titles[:limit] if limit else titles


def estimate_read_minutes(day):
    return estimate_editorial_read_minutes(day)


def trim_text(text, limit):
    value = plain(text)
    if len(value) <= limit:
        return value
    return value[: limit - 1].rstrip() + "…"


def title_keyword(text, limit=28):
    value = plain(text)
    if " - " in value:
        left, right = value.split(" - ", 1)
        if len(left) <= 18:
            value = right

    korean_terms = re.findall(r"[가-힣][가-힣0-9]*", value)
    if korean_terms:
        korean = " ".join(korean_terms[:5])
        return trim_text(korean, limit)

    english_terms = []
    for term in re.findall(r"[A-Za-z][A-Za-z0-9+._/-]*", value):
        normalized = term.strip(".,:;()[]{}")
        if len(normalized) < 2:
            continue
        if normalized.lower() in {"the", "and", "with", "for", "from"}:
            continue
        if normalized not in english_terms:
            english_terms.append(normalized)
    if english_terms:
        return " ".join(english_terms[:3])

    value = re.split(r"[,·:;|()]", value)[0].strip()
    if len(value) > limit:
        return value[:limit].rstrip()
    return value


def build_title_candidates(day):
    label = plain(day.get("date_label"))
    titles = news_titles(day, 3)
    headline = post_title(day)
    visual = day.get("visual") or {}
    subject = plain(visual.get("subject"))
    hook = plain(visual.get("hook"))
    candidates = [headline]
    if titles:
        count_suffix = f" 외 {len(titles) - 1}건" if len(titles) > 1 else ""
        candidates.append(trim_text(f"{titles[0]}{count_suffix}", 68))
    alternative = plain((day.get("editorial") or {}).get("alternate_headline"))
    if alternative and len(alternative) <= 68:
        candidates.append(alternative)
    elif subject and hook:
        candidates.append(trim_text(f"{subject}: {hook}", 68))
    elif hook:
        candidates.append(trim_text(hook, 68))
    if label and not is_lead_story(day):
        candidates.append(trim_text(f"{headline} ({label})", 70))

    unique = []
    for candidate in candidates:
        if candidate and candidate not in unique:
            unique.append(candidate)
    return unique[:4]


def build_meta_description(day):
    editorial = day.get("editorial") or {}
    description = plain(editorial.get("meta_description"))
    if description and len(description) <= 160:
        return description
    opening = plain(editorial.get("opening"))
    first_blurb = ""
    if day.get("news"):
        first_blurb = plain(day["news"][0].get("blurb_kr"))
    parts = [trim_text(opening or first_blurb or post_title(day), 112)]
    quiz = day.get("quiz") or {}
    if quiz:
        quiz_category = plain(quiz.get("category")) or "정보처리기사"
        parts.append(f"{quiz_category} 문제로 개념도 확인합니다.")
    elif first_blurb and first_blurb not in parts[0]:
        parts.append(trim_text(first_blurb, 62))
    return trim_text(" ".join(parts), 160)


def build_key_summary(day):
    titles = news_titles(day, 3)
    quiz = day.get("quiz") or {}
    terms = [plain(item.get("term")) for item in day.get("terms", []) if item.get("term")]

    rows = [f"{index}. {trim_text(title, 72)}" for index, title in enumerate(titles, 1)]
    if quiz.get("question"):
        rows.append(f"정처기 포인트: {plain(quiz.get('category')) or '기초상식'} 문제로 개념을 점검합니다.")
    elif terms:
        rows.append("함께 익힐 용어: " + ", ".join(terms[:4]))
    elif not rows:
        rows.append("오늘 수집된 뉴스가 없습니다.")
    elif is_lead_story(day):
        editorial = day.get("editorial") if isinstance(day.get("editorial"), dict) else {}
        takeaway = plain(editorial.get("reader_takeaway"))
        if takeaway:
            rows.append("직접 얻는 결과: " + trim_text(takeaway, 96))
    elif len(rows) < 4:
        rows.append("각 소식의 핵심을 확인한 뒤 궁금한 내용은 원문에서 이어서 살펴보세요.")
    return rows[:4]


def build_publish_checklist(day):
    titles = build_title_candidates(day)
    category = plain(day.get("category")) or category_for_content_type(
        day.get("content_type"),
        day.get("publish_date"),
    )
    checklist = [
        "제목 후보 중 검색 키워드가 가장 자연스러운 제목을 선택하기",
        "원문 링크와 핵심 사실을 직접 대조해 확인하기",
        "직접 확인한 내용과 내 판단/경험을 각각 2문장 이상 추가하기",
        checklist_label(publication_category(day) or category),
        f"추천 제목: {titles[0]}" if titles else "추천 제목 확인하기",
    ]
    if is_lead_story(day):
        checklist.insert(4, "본문의 표·차트·관련 글 링크가 내용과 맞는지 확인하기")
    else:
        checklist.insert(4, "관련된 정처기/개발일지 글이 있으면 본문 하단에 내부 링크 1개 추가하기")
    if day.get("images") or any(
        item.get("image_url") or item.get("image") for item in day.get("news", [])
    ):
        checklist.insert(1, "본문 이미지가 정상 표시되는지 확인하기")
    return checklist


def build_image_assets(day):
    """Build the canonical image manifest consumed by the copy UI and guard."""
    images = day.get("images") if isinstance(day.get("images"), dict) else {}
    image_titles = {
        "cover": "대표 이미지",
        "story_1": "본문 1번 이미지",
        "story_2": "본문 2번 이미지",
        "story_3": "본문 3번 이미지",
        "flow": "오늘의 흐름 이미지",
    }
    image_kinds = image_kinds_for_day(day)
    if not is_lead_story(day):
        image_kinds.append("flow")
    assets = [
        {
            "kind": kind,
            "title": image_titles.get(
                kind, f"본문 이해 이미지 {kind.removeprefix('visual_')}"
            ),
            "url": plain(asset.get("url")),
            "path": plain(asset.get("path")),
            "original_url": "",
            "alt": plain(asset.get("alt")),
            "width": safe_int(asset.get("width")),
            "height": safe_int(asset.get("height")),
        }
        for kind in image_kinds
        for asset in [images.get(kind)]
        if isinstance(asset, dict) and asset.get("url")
    ]
    news = day.get("news") if isinstance(day.get("news"), list) else []
    assets.extend(
        {
            "kind": "source",
            "title": plain(item.get("title_kr")),
            "url": plain(item.get("image_url")),
            "path": plain(item.get("saved_image_path")),
            "original_url": plain(item.get("original_image_url")),
        }
        for item in news
        if isinstance(item, dict) and item.get("saved_image_path")
    )
    return assets


def build_recommended_tags(day):
    custom_tags = day.get("tags") if isinstance(day.get("tags"), list) else []
    if is_lead_story(day) and custom_tags:
        unique = []
        for value in custom_tags:
            tag = plain(value).lstrip("#")
            if tag and tag not in unique:
                unique.append(tag)
        return unique[:12]
    tags = list(DEFAULT_TAGS)
    for item in day.get("news", []):
        source = plain(item.get("source"))
        if source and source not in tags:
            tags.append(source)
    for term in day.get("terms", [])[:3]:
        value = plain(term.get("term"))
        if value and value not in tags:
            tags.append(value)
    return tags[:12]


def build_throughline_section(editorial):
    throughline = plain((editorial or {}).get("throughline"))
    if not throughline:
        return ""
    return f"""
<section class="digest-throughline">
  <p class="digest-section-label">오늘의 관점</p>
  <h2>세 소식을 함께 보면</h2>
  <p>{esc(throughline)}</p>
</section>""".strip()


def build_reading_guide(news):
    if not news:
        return ""
    rows = []
    for index, item in enumerate(news, 1):
        rows.append(
            '<div class="digest-reading-item" role="listitem">'
            f'<a href="#digest-news-{index}">'
            f'<span class="digest-reading-index">{index:02d}</span>'
            f'{esc(item.get("title_kr"))}</a></div>'
        )
    return f"""
<nav class="digest-reading-guide" aria-label="글 순서">
  <p class="digest-reading-title">글 순서</p>
  <div class="digest-reading-list" role="list">{''.join(rows)}</div>
</nav>""".strip()


def build_editorial_image(asset, kind):
    if not isinstance(asset, dict) or not plain(asset.get("url")):
        return ""
    width = int(asset.get("width") or 1200)
    is_story = str(kind).startswith("story")
    class_name = "story" if is_story else kind
    default_height = 630 if kind == "cover" or is_story else 675
    height = int(asset.get("height") or default_height)
    loading = "eager" if kind == "cover" else "lazy"
    return (
        f'<figure class="digest-{class_name}-figure">'
        f'<img class="digest-{class_name}-image" src="{esc(asset.get("url"))}" '
        f'alt="{esc(asset.get("alt"))}" width="{width}" height="{height}" '
        f'loading="{loading}">'
        "</figure>"
    )


def build_content_visual(asset, caption="", dialogue=None, toon_panel=None):
    if not isinstance(asset, dict) or not plain(asset.get("url")):
        return ""
    width = int(asset.get("width") or 1200)
    height = int(asset.get("height") or 630)
    caption_text = plain(caption)
    caption_html = (
        f'<figcaption>{inline_markup(caption_text)}</figcaption>' if caption_text else ""
    )
    dialogue_rows = []
    if isinstance(dialogue, list):
        for line in dialogue:
            if not isinstance(line, dict):
                continue
            speaker = plain(line.get("speaker"))
            text = plain(line.get("text"))
            if not speaker or not text:
                continue
            dialogue_rows.append(
                '<li class="digest-toon-bubble">'
                f'<span class="digest-toon-speaker">{esc(speaker)}</span>'
                f'<p>{inline_markup(text)}</p></li>'
            )
    is_toon = bool(dialogue_rows)
    embedded = asset.get("dialogue_mode") == "image_bubbles"
    alt_text = plain(asset.get("alt"))
    if embedded and isinstance(dialogue, list):
        transcript = " ".join(
            f'{plain(line.get("speaker"))}: {plain(line.get("text"))}'
            for line in dialogue if isinstance(line, dict)
        )
        alt_text = f"{alt_text} 대사: {transcript}"
    dialogue_html = (
        '<ul class="digest-toon-dialogue" aria-label="하루의 대화">'
        f'{"".join(dialogue_rows)}</ul>'
        if is_toon and not embedded
        else ""
    )
    figure_class = "digest-content-figure"
    panel_attr = ""
    if is_toon:
        figure_class += " digest-toon-panel"
        if isinstance(toon_panel, int) and not isinstance(toon_panel, bool):
            panel_attr = f' data-toon-panel="{toon_panel}"'
    return (
        f'<figure class="{figure_class}"{panel_attr}>'
        f'<img class="digest-content-image" src="{esc(asset.get("url"))}" '
        f'alt="{esc(alt_text)}" width="{width}" height="{height}" loading="lazy">'
        f"{dialogue_html}{caption_html}</figure>"
    )


def build_reference_section(references):
    rows = []
    for reference in references or []:
        if not isinstance(reference, dict):
            continue
        title = plain(reference.get("title"))
        url = safe_http_url(reference.get("url"))
        if not title or not url:
            continue
        kind = plain(reference.get("kind"))
        kind_label = REFERENCE_KIND_LABELS.get(kind.lower(), kind)
        label = f'<span>{esc(kind_label)}</span>' if kind_label else ""
        rows.append(
            f'<li><a href="{esc(url)}" target="_blank" rel="noopener">{esc(title)}</a>{label}</li>'
        )
    if not rows:
        return ""
    return (
        '<section class="digest-references" aria-label="참고한 자료">'
        '<h4>참고한 자료</h4>'
        f'<ul class="digest-reference-list">{"".join(rows)}</ul></section>'
    )


def build_related_posts(related_posts):
    rows = []
    for item in related_posts or []:
        if not isinstance(item, dict):
            continue
        title = plain(item.get("title"))
        url = safe_http_url(item.get("url"))
        reason = plain(item.get("reason"))
        if not title or not url:
            continue
        reason_html = f"<span>{esc(reason)}</span>" if reason else ""
        rows.append(f'<li><a href="{esc(url)}"><b>{esc(title)}</b>{reason_html}</a></li>')
    if not rows:
        return ""
    return f"""
<section class="digest-related-posts">
  <p class="digest-section-label">함께 읽기</p>
  <h2>이어서 보면 좋은 글</h2>
  <ul>{''.join(rows)}</ul>
</section>""".strip()


def build_project_reader_aid(day):
    """Render the plain-language summary and glossary, placed by the article layout."""
    access = day.get("reader_access") if isinstance(day.get("reader_access"), dict) else {}
    quick_summary = access.get("quick_summary") if isinstance(access.get("quick_summary"), list) else []
    glossary = access.get("glossary") if isinstance(access.get("glossary"), list) else []
    quick_rows = "".join(
        f"<li>{inline_markup(item)}</li>" for item in quick_summary if plain(item)
    )
    glossary_rows = "".join(
        # The Tistory editor drops dl, dt and dd, which glues the term to its meaning.
        f"<div><strong>{esc(item.get('term'))}</strong> <span>{inline_markup(item.get('meaning'))}</span></div>"
        for item in glossary
        if isinstance(item, dict)
        and plain(item.get("term"))
        and plain(item.get("meaning"))
    )
    if not quick_rows:
        return ""
    if story_heading(day) and plain(day.get("draft_id") or day.get("publish_date"))[:10] >= ANSWER_FIRST_FROM:
        # The skin opens each meaning from the first mention in the story, so only the terms stay.
        return (
            '<section class="digest-project-aid" aria-label="용어 풀이">\n'
            f'  <div class="digest-project-glossary"><h3>용어 풀이</h3>{glossary_rows}</div>\n'
            "</section>"
            if glossary_rows
            else ""
        )
    category = publication_category(day)
    series = (
        (category if category in CATEGORIES.values()
         and (category != CATEGORIES["심화 IT"] or (day.get("editorial") or {}).get("market_group") == "심화 IT")
         else "")
        or plain(day.get("series"))
        or plain(day.get("content_label"))
        or "이 글의 핵심"
    )
    episode = day.get("episode")
    episode_label = f" · {episode}편" if isinstance(episode, int) and episode > 0 else ""
    glossary_title = "용어 풀이" if story_heading(day) else "먼저 알아둘 말"
    glossary_html = (
        '<div class="digest-project-glossary">'
        f'<h3>{glossary_title}</h3>'
        f"{glossary_rows}</div>"
        if glossary_rows
        else ""
    )
    return f"""
<section class="digest-project-aid" aria-label="30초 요약">
  <p class="digest-section-label">{esc(series)}{esc(episode_label)}</p>
  <h2>30초 요약</h2>
  <ul class="digest-bullet-list">{quick_rows}</ul>
  {glossary_html}
</section>""".strip()


def build_project_log_section(item, images):
    """Render the project body without repeating Tistory's title and date."""
    if not isinstance(item, dict):
        return '<p class="digest-empty">프로젝트 기록이 없습니다.</p>'
    content = item.get("content") if isinstance(item.get("content"), list) else []
    break_indexes = [
        index
        for index, block in enumerate(content)
        if isinstance(block, dict) and block.get("t") == "ad_break"
    ]
    if break_indexes:
        split_at = break_indexes[0]
        before_blocks = content[:split_at]
        after_blocks = content[split_at + 1 :]
        break_html = AD_BREAK_MARKER
    else:
        before_blocks = content
        after_blocks = []
        break_html = ""

    before_content = render_content_blocks(before_blocks, images)
    after_content = render_content_blocks(after_blocks, images)
    references = build_reference_section(item.get("references"))
    continuation = ""
    if after_content or references:
        continuation = (
            '<section class="digest-lead-continuation">'
            f'<div class="digest-news-copy">{after_content}{references}</div></section>'
        )
    return f"""
<h2 class="digest-news-heading">실제 구현과 확인 결과</h2>
<section id="digest-news-1" class="digest-news-card digest-lead-story digest-project-story">
  <div class="digest-news-copy">{before_content}</div>
</section>
{break_html}
{continuation}""".strip()


def build_lead_news_section(
    item,
    images,
    analysis_label="심층 분석",
    *,
    show_source_meta=True,
    show_item_title=True,
):
    if not isinstance(item, dict):
        return '<p class="digest-empty">오늘 수집된 뉴스가 없습니다.</p>'
    content = item.get("content") if isinstance(item.get("content"), list) else []
    break_indexes = [
        index
        for index, block in enumerate(content)
        if isinstance(block, dict) and block.get("t") == "ad_break"
    ]
    if break_indexes:
        split_at = break_indexes[0]
        before_blocks = content[:split_at]
        after_blocks = content[split_at + 1 :]
        break_html = AD_BREAK_MARKER
    else:
        before_blocks = content
        after_blocks = []
        break_html = ""

    source = plain(item.get("source")) if show_source_meta else ""
    published = source_date_label(item.get("published_at")) if show_source_meta else ""
    source_meta = " · ".join(value for value in (source, published) if value)
    source_line = " · ".join(
        value for value in (plain(analysis_label), source_meta) if value
    )
    source_html = (
        f'<p class="digest-source">{esc(source_line)}</p>' if source_line else ""
    )
    item_title_html = (
        f"<h3>{esc(item.get('title_kr'))}</h3>" if show_item_title else ""
    )
    blurb = plain(item.get("blurb_kr"))
    summary_html = f'<p class="digest-blurb">{inline_markup(blurb)}</p>' if blurb else ""
    before_content = render_content_blocks(before_blocks, images)
    after_content = render_content_blocks(after_blocks, images)
    references = build_reference_section(item.get("references"))
    continuation = ""
    if after_content or references:
        continuation = (
            '<section class="digest-lead-continuation">'
            f'<div class="digest-news-copy">{after_content}{references}</div></section>'
        )
    lead_parts = [
        part for part in (source_html, item_title_html, summary_html, before_content) if part
    ]
    lead_copy = "\n    ".join(lead_parts)
    return f"""
<section id="digest-news-1" class="digest-news-card digest-lead-story">
  <div class="digest-news-copy">
    {lead_copy}
  </div>
</section>
{break_html}
{continuation}""".strip()


def build_news_section(news, flow_image=None, story_images=None):
    if not news:
        return '<p class="digest-empty">오늘 수집된 뉴스가 없습니다.</p>'

    parts = []
    story_images = story_images or []
    has_story_images = any(
        isinstance(asset, dict) and asset.get("url") for asset in story_images
    )
    for idx, item in enumerate(news, 1):
        title = plain(item.get("title_kr"))
        source = plain(item.get("source"))
        published = source_date_label(item.get("published_at"))
        url = plain(item.get("url"))
        blurb = plain(item.get("blurb_kr"))
        image = plain(item.get("image_url") or item.get("image"))
        full_content = render_content_blocks(item.get("content"))

        story_asset = story_images[idx - 1] if idx <= len(story_images) else None
        if isinstance(story_asset, dict) and story_asset.get("url"):
            image_html = build_editorial_image(story_asset, f"story_{idx}")
        else:
            image_html = (
                f'<img class="digest-news-image" src="{esc(image)}" alt="" loading="lazy">'
                if image
                else ""
            )
        summary_html = (
            f'<p class="digest-blurb">{inline_markup(blurb)}</p>'
            if blurb
            else ""
        )

        source_link = (
            f'<p class="digest-source-link"><a href="{esc(url)}" target="_blank" rel="noopener">원문 보기</a></p>'
            if url
            else ""
        )
        source_meta = " · ".join(
            value for value in (source, published) if value
        )
        parts.append(
            f"""
<section id="digest-news-{idx}" class="digest-news-card">
  {image_html}
  <div class="digest-news-copy">
    <p class="digest-source">NEWS {idx:02d}{' · ' + esc(source_meta) if source_meta else ''}</p>
    <h3>{esc(title)}</h3>
    {summary_html}
    {full_content}
    {source_link}
  </div>
</section>""".strip()
        )
        if idx == 1 and flow_image and not has_story_images:
            parts.append(build_editorial_image(flow_image, "flow"))
    return "\n".join(parts)


def build_quiz_section(quiz):
    if not quiz:
        return ""
    options = quiz.get("options") or []
    try:
        answer = int(quiz.get("answer", -1))
    except (TypeError, ValueError):
        answer = -1
    option_html = "".join(
        (
            '<li class="digest-option">'
            f'<span class="digest-option-number">{index}.</span>'
            f'<span>{esc(opt)}</span></li>'
        )
        for index, opt in enumerate(options, 1)
    )
    answer_text = options[answer] if 0 <= answer < len(options) else ""
    answer_html = (
        f"<b>정답</b> {answer + 1}번 · {esc(answer_text)}"
        if answer_text
        else "<b>정답 확인 필요</b> 저장된 정답 번호가 올바르지 않습니다."
    )
    return f"""
<section class="digest-quiz">
  <p class="digest-source">기초상식 · {esc(quiz.get("category", "정보처리기사"))}</p>
  <h2>오늘의 정처기 문제</h2>
  <p class="digest-question">{esc(quiz.get("question"))}</p>
  <ol class="digest-options" role="list">{option_html}</ol>
  <details class="digest-answer">
    <summary>정답과 해설 보기</summary>
    <p class="digest-answer-line">{answer_html}</p>
    <p class="digest-explain"><b>해설</b> {esc(quiz.get("explain_kr"))}</p>
  </details>
</section>""".strip()


def build_terms_section(terms):
    if not terms:
        return ""
    rows = "".join(
        f"""
<li>
  <b>{esc(t.get("term"))}</b>
  <span>{esc(t.get("kind"))}</span>
  <em>{esc(t.get("meaning_kr"))}</em>
</li>""".strip()
        for t in terms
    )
    return f"""
<section class="digest-terms">
  <h2>오늘의 IT · 개발 · 기획 용어</h2>
  <ul>{rows}</ul>
</section>""".strip()


def build_closing_section(editorial):
    editorial = editorial or {}
    closing = plain(editorial.get("closing"))
    action = plain(editorial.get("action"))
    if not closing and not action:
        return ""
    if action in closing:  # the closing already ends with it
        action = ""
    closing_copy = " ".join(value for value in (closing, action) if value)
    return f"""
<section class="digest-closing">
  <p class="digest-closing-copy">{inline_markup(closing_copy)}</p>
</section>""".strip()


def render_post(draft_id, day):
    identity = resolve_draft_identity(draft_id, day)
    label = plain(day.get("date_label"))
    weekday = plain(day.get("weekday"))
    date_text = f"{label} ({weekday})" if weekday else label
    news = day.get("news") or []
    editorial = day.get("editorial") or {}
    images = day.get("images") if isinstance(day.get("images"), dict) else {}
    title_flow = " / ".join(plain(item.get("title_kr")) for item in news[:3])
    lead = plain(editorial.get("opening")) or f"오늘은 {title_flow} 흐름을 중심으로 읽어봅니다."
    if is_lead_story(day):
        lead_story = news[0] if news else {}
        content_type = plain(day.get("content_type"))
        weekly_lane = editorial_lane_for_identity(identity)
        lead_options = {}
        if content_type == "automation_case":
            category = publication_category(day)
            section_heading = (
                "활용 방법과 선택 기준"
                if category in CATEGORIES.values() and category != CATEGORIES["심화 IT"]
                and identity.content_label == "개발·AI 인사이트"
                else identity.content_label
            )
            analysis_label = (
                "근거와 해설"
                if editorial_lane_for_identity(identity) == "developer_insight"
                else "실행 기록"
            )
        elif content_type == "evergreen_guide":
            section_heading = "개발 가이드"
            analysis_label = "최신 기준"
        elif content_type == "project_log":
            section_heading = ""
            analysis_label = "개발 기록"
        elif weekly_lane in CURIOSITY_RENDER_LANES:
            section_heading = "원리를 쉽게 풀어보면"
            analysis_label = ""
            lead_options = {
                "show_source_meta": False,
                "show_item_title": False,
            }
        else:
            current_label = identity.content_label in {
                "IT 트렌드 해설",
                "개발 가이드",
            }
            section_heading = "" if current_label else "오늘의 핵심뉴스"
            analysis_label = {
                "IT 트렌드 해설": "핵심 해설",
                "개발 가이드": "실전 가이드",
            }.get(identity.content_label, "심층 분석")
        kicker_html = (
            ""
            if identity.content_label in {"IT 트렌드 해설", "개발 가이드"}
            or weekly_lane in CURIOSITY_RENDER_LANES
            or content_type == "project_log"
            else f'    <p class="digest-kicker">{esc(date_text)} · 약 {estimate_read_minutes(day)}분</p>\n'
        )
        scene = story_heading(day)
        greeting = bridge = ""
        if scene:
            if content_type == "automation_case" or kicker_html:
                # The skin dates the post. Keep the sources together after the story.
                kicker_html = ""
                if lead_story.get("references"):
                    analysis_label = ""
                    lead_options.update(show_source_meta=False)
            # Keep the author's voice out of search descriptions and the decision paragraph.
            if plain(editorial.get("greeting")) and str(draft_id)[:10] < ANSWER_FIRST_FROM:
                # The skin styles a direct first <p> as a category label.
                greeting = f'    <div class="digest-author"><p class="digest-greeting">{esc(plain(editorial["greeting"]))}</p></div>\n'
            if plain(editorial.get("bridge")):
                bridge = f'\n    <p class="digest-bridge">{esc(plain(editorial["bridge"]))}</p>'
            section_heading = scene
            lead_options.update(show_item_title=False)
            if analysis_label and str(draft_id)[:10] >= ANSWER_FIRST_FROM:
                # The skin already dates the post; the line only has to say what was checked.
                analysis_label = "확인한 자료"
                lead_story = dict(lead_story, published_at="")
        section_heading_html = (
            f'  <h2 class="digest-news-heading">{esc(section_heading)}</h2>\n'
            if section_heading
            else ""
        )
        reader_aid_html = build_project_reader_aid(day)
        if scene:
            # Keep the closing next to the story, before recap, citations and related links.
            detail_html = "\n\n".join(part for part in (
                section_heading_html.rstrip(),
                build_lead_news_section(dict(lead_story, references=[]), images, analysis_label, **lead_options),
                build_closing_section(editorial), reader_aid_html,
                build_reference_section(lead_story.get("references")),
            ) if part)
        elif content_type == "project_log":
            detail_html = (
                f"  {reader_aid_html}\n\n  "
                f"{build_project_log_section(lead_story, images)}"
            )
        else:
            lead_html = (
                f"{section_heading_html}  "
                f"{build_lead_news_section(lead_story, images, analysis_label, **lead_options)}"
            )
            detail_html = (
                f"  {reader_aid_html}\n\n{lead_html}"
                if reader_aid_html
                else lead_html
            )
        closing_html = "" if scene or content_type == "project_log" else build_closing_section(editorial)
        rendered = f"""<article class="daily-digest-post" data-digest-version="3">
  <section class="digest-hero" aria-label="글 소개">
{kicker_html}{greeting}    <p class="digest-lead">{inline_markup(lead)}</p>{bridge}
  </section>

  {build_editorial_image(images.get("cover"), "cover")}

{detail_html}

  {build_related_posts(day.get("related_posts"))}

  {closing_html}
</article>
"""
        if scene or content_type == "project_log":
            return rendered.replace("\n  \n</article>\n", "\n\n</article>\n")
        return rendered
    return f"""<article class="daily-digest-post" data-digest-version="2">
  <section class="digest-hero" aria-label="글 소개">
    <p class="digest-kicker">{esc(date_text)} · 약 {estimate_read_minutes(day)}분</p>
    <p class="digest-lead">{inline_markup(lead)}</p>
  </section>

  {build_editorial_image(images.get("cover"), "cover")}

  {build_throughline_section(editorial)}

  {build_reading_guide(news)}

  <h2 class="digest-news-heading">오늘 고른 뉴스</h2>
  {build_news_section(
      news,
      images.get("flow"),
      [images.get(f"story_{index}") for index in range(1, 4)],
  )}

  {build_quiz_section(day.get("quiz"))}

  {build_terms_section(day.get("terms") or [])}

  {build_closing_section(editorial)}
</article>
"""


def split_post_around_first_story(post_html):
    """Return valid fragments for Tistory's editor-only mid-article ad flow."""
    marker = AD_BREAK_MARKER if AD_BREAK_MARKER in post_html else '<section id="digest-news-2"'
    split_at = post_html.find(marker)
    if split_at < 0:
        return post_html, ""

    before_ad = post_html[:split_at].rstrip() + "\n</article>\n"
    after_body = post_html[split_at + (len(marker) if marker == AD_BREAK_MARKER else 0) :].strip()
    closing = "</article>"
    if not after_body.endswith(closing):
        raise ValueError("Tistory post fragment is missing the article closing tag")
    after_body = after_body[: -len(closing)].rstrip()
    after_ad = f'<div class="daily-digest-continuation daily-digest-post">\n{after_body}\n</div>\n'
    return before_ad, after_ad


def build_adfit_ready_html(post_html):
    """Return one-paste Tistory HTML with AdFit after NEWS 01."""
    if AD_BREAK_MARKER in post_html:
        return post_html.replace(
            AD_BREAK_MARKER,
            TISTORY_ADFIT_MARKER + '\n<p data-ke-size="size16">&nbsp;</p>',
            1,
        )
    marker = '<section id="digest-news-2"'
    split_at = post_html.find(marker)
    if split_at < 0:
        return post_html
    return (
        post_html[:split_at].rstrip()
        + "\n"
        + TISTORY_ADFIT_MARKER
        + '\n<p data-ke-size="size16">&nbsp;</p>\n'
        + post_html[split_at:].lstrip()
    )


def write_post(
    draft_id,
    day=None,
    source_page=None,
):
    day = day or load_draft(draft_id)
    identity = resolve_draft_identity(draft_id, day)
    canonical_source_sha256 = ""
    if policy_active(identity):
        source_path = HERE / identity.source
        try:
            source_bytes = source_path.read_bytes()
            canonical_day = json.loads(source_bytes.decode("utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("canonical source is missing or invalid") from exc
        resolve_draft_identity(draft_id, canonical_day)
        if canonical_day != day:
            raise ValueError(
                "in-memory draft differs from canonical source; save JSON before export"
            )
        day = canonical_day
        canonical_source_sha256 = hashlib.sha256(source_bytes).hexdigest()
    publication_category(day)  # Validate before writing any artifacts.
    publish_date = identity.publish_date
    content_type = identity.content_type
    content_label = identity.content_label
    if content_type == "automation_case":
        category = plain(day.get("category"))
        expected_category = category_for_identity(identity)
        if category != expected_category:
            raise ValueError(
                f"automation category must be {expected_category}"
            )
        scheduled_at = plain(day.get("scheduled_at"))
        expected_publication_mode = publication_mode_for_identity(identity)
        publication_mode = plain(day.get("publication_mode")) or expected_publication_mode
        if publication_mode == "manual_extra":
            try:
                manual_time = datetime.datetime.fromisoformat(scheduled_at)
            except ValueError as exc:
                raise ValueError("manual extra scheduled_at must be valid KST") from exc
            if not (
                manual_time.tzinfo is not None
                and manual_time.date().isoformat() == publish_date
                and manual_time.utcoffset() == datetime.timedelta(hours=9)
                and len(plain(day.get("manual_extra_reason"))) >= 20
            ):
                raise ValueError(
                    "manual extra requires same-day KST scheduled_at and explicit reason"
                )
        elif publication_mode == expected_publication_mode:
            expected_schedule = regular_schedule_for_identity(identity)
            if scheduled_at != expected_schedule:
                raise ValueError(
                    f"automation scheduled_at must be {expected_schedule}"
                )
        else:
            raise ValueError("unsupported automation publication_mode")
    elif content_type == "evergreen_guide":
        category = plain(day.get("category"))
        expected_category = category_for_identity(identity)
        if category != expected_category:
            raise ValueError(
                f"evergreen guide category must be {expected_category}"
            )
        publication_mode = plain(day.get("publication_mode"))
        scheduled_at = plain(day.get("scheduled_at"))
        if publication_mode == "manual_extra":
            try:
                manual_time = datetime.datetime.fromisoformat(scheduled_at)
            except ValueError as exc:
                raise ValueError(
                    "evergreen guide scheduled_at must be valid KST"
                ) from exc
            if not (
                manual_time.tzinfo is not None
                and manual_time.date().isoformat() == publish_date
                and manual_time.utcoffset() == datetime.timedelta(hours=9)
            ):
                raise ValueError(
                    "evergreen guide requires a same-day KST manual schedule"
                )
        elif publication_mode == "scheduled":
            expected_schedule = regular_schedule_for_identity(identity)
            if not expected_schedule or scheduled_at != expected_schedule:
                raise ValueError(
                    "evergreen guide scheduled publication requires Wednesday 18:00 KST"
                )
        else:
            raise ValueError("unsupported evergreen guide publication_mode")
    elif content_type == "project_log":
        category = plain(day.get("category"))
        expected_category = category_for_identity(identity)
        if category != expected_category:
            raise ValueError(f"project log category must be {expected_category}")
        expected_publication_mode = publication_mode_for_identity(identity)
        publication_mode = plain(day.get("publication_mode")) or expected_publication_mode
        scheduled_at = plain(day.get("scheduled_at"))
        expected_schedule = regular_schedule_for_identity(identity)
        if publication_mode != expected_publication_mode:
            raise ValueError("unsupported project log publication_mode")
        if not expected_schedule or scheduled_at != expected_schedule:
            raise ValueError(
                "project log production requires Saturday 09:00 KST"
            )
    else:
        category = plain(day.get("category")) or category_for_identity(identity)
        expected_publication_mode = publication_mode_for_identity(identity)
        publication_mode = plain(day.get("publication_mode")) or expected_publication_mode
        expected_schedule = regular_schedule_for_identity(identity)
        scheduled_at = plain(day.get("scheduled_at")) or expected_schedule
        if publication_mode != expected_publication_mode:
            raise ValueError("unsupported daily publication_mode")
        if not expected_schedule or scheduled_at != expected_schedule:
            raise ValueError("daily production requires the canonical 09:00 KST time")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    image_assets = build_image_assets(day)

    html_path = OUT_DIR / f"{draft_id}.html"
    meta_path = OUT_DIR / f"{draft_id}.json"
    generation = day.get("generation") if isinstance(day.get("generation"), dict) else {}
    generation_provider = plain(generation.get("provider"))
    try:
        generation_revision = int(generation.get("revision") or 0)
    except (TypeError, ValueError):
        generation_revision = 0
    allowed_generation_providers = (
        {"codex-agent", "claude-api"}
        if policy_active(identity)
        else {"codex-agent", "github-models", "gemini"}
    )
    base_publish_ready = (
        generation_provider in allowed_generation_providers
        and generation_revision >= MIN_PUBLISH_REVISION
    )

    post_html = render_post(draft_id, day)
    before_ad_html, after_ad_html = split_post_around_first_story(post_html)
    before_ad_path = OUT_DIR / f"{draft_id}-before-ad.html"
    after_ad_path = OUT_DIR / f"{draft_id}-after-ad.html"
    adfit_path = OUT_DIR / f"{draft_id}-adfit.html"
    html_path.write_text(post_html, encoding="utf-8")
    before_ad_path.write_text(before_ad_html, encoding="utf-8")
    after_ad_path.write_text(after_ad_html, encoding="utf-8")
    adfit_path.write_text(build_adfit_ready_html(post_html), encoding="utf-8")
    quality_reasons = source_quality_reasons(day, identity)
    source_path = HERE / identity.source
    source_sha256 = canonical_source_sha256 or file_sha256(source_path)
    if policy_active(identity):
        if not source_sha256:
            quality_reasons.append("missing_source_digest")
        else:
            from .optimize_images import inspect_draft_images

            try:
                image_check = inspect_draft_images(identity.draft_id, root=HERE)
            except (OSError, TypeError, ValueError):
                quality_reasons.append("invalid_image_manifest")
            else:
                quality_reasons.extend(image_check["reasons"])
    quality_reasons = list(dict.fromkeys(quality_reasons))
    publish_ready = base_publish_ready and (
        not policy_active(identity) or not quality_reasons
    )
    meta_path.write_text(
        json.dumps(
            {
                "title": post_title(day),
                "title_candidates": build_title_candidates(day),
                "category": category,
                "tistory_category": publication_category(day) or category,
                "draft_id": draft_id,
                "publish_date": publish_date,
                "content_type": content_type,
                "content_label": content_label,
                "publication_mode": publication_mode,
                "scheduled_at": scheduled_at,
                "tags": build_recommended_tags(day),
                "meta_description": build_meta_description(day),
                "key_summary": build_key_summary(day),
                "publish_checklist": build_publish_checklist(day),
                # What the writer and the second reader could not settle. The helper page shows it.
                **({"editor_notes": [plain(note) for note in day["editor_notes"]]} if day.get("editor_notes") else {}),
                "generation_provider": generation_provider,
                "estimated_read_minutes": estimate_read_minutes(day),
                "reader_scores": reader_access_scores(day, identity),
                "quality_reasons": quality_reasons,
                "publish_ready": publish_ready,
                "source": identity.source,
                "source_page": source_page,
                "html": f"docs/tistory/{draft_id}.html",
                "before_ad_html": f"docs/tistory/{draft_id}-before-ad.html",
                "after_ad_html": f"docs/tistory/{draft_id}-after-ad.html",
                "adfit_html": f"docs/tistory/{draft_id}-adfit.html",
                "source_sha256": source_sha256,
                "html_sha256": file_sha256(html_path),
                "adfit_sha256": file_sha256(adfit_path),
                "image_assets": image_assets,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"exported: {html_path}")


def write_published_project_revision(publish_date):
    """Build a copy-ready replacement body for an already published episode."""
    source_path = PROJECT_LOGS_DIR / "published" / f"{publish_date}.json"
    try:
        day = json.loads(source_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError("published project source is missing or invalid") from exc

    original_draft_id = plain(day.get("draft_id"))
    identity = resolve_draft_identity(original_draft_id, day)
    if identity.content_type != "project_log" or identity.publish_date != publish_date:
        raise ValueError("published project revision must match its source date")

    artifact_id = f"{publish_date}-project-revision"
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    html_path = OUT_DIR / f"{artifact_id}.html"
    meta_path = OUT_DIR / f"{artifact_id}.json"
    before_ad_path = OUT_DIR / f"{artifact_id}-before-ad.html"
    after_ad_path = OUT_DIR / f"{artifact_id}-after-ad.html"
    adfit_path = OUT_DIR / f"{artifact_id}-adfit.html"

    post_html = render_post(original_draft_id, day)
    before_ad_html, after_ad_html = split_post_around_first_story(post_html)
    html_path.write_text(post_html, encoding="utf-8")
    before_ad_path.write_text(before_ad_html, encoding="utf-8")
    after_ad_path.write_text(after_ad_html, encoding="utf-8")
    adfit_path.write_text(build_adfit_ready_html(post_html), encoding="utf-8")

    reader_scores = project_reader_scores(day, identity)
    quality_reasons = (
        []
        if reader_scores and min(reader_scores.values()) >= 8.5
        else ["quality_reader_access"]
    )
    source_relative = source_path.relative_to(HERE).as_posix()
    meta_path.write_text(
        json.dumps(
            {
                "artifact_type": "published_revision",
                "draft_id": artifact_id,
                "revision_of": original_draft_id,
                "publish_date": publish_date,
                "content_type": identity.content_type,
                "content_label": "프로젝트 제작기 수정본",
                "publication_mode": "published_revision",
                "scheduled_at": plain(day.get("actual_published_at")),
                "published_url": safe_http_url(day.get("published_url")),
                "title": post_title(day),
                "title_candidates": build_title_candidates(day),
                "category": plain(day.get("category")),
                "tags": build_recommended_tags(day),
                "meta_description": build_meta_description(day),
                "key_summary": build_key_summary(day),
                "publish_checklist": [
                    "기존 공개 글의 제목과 본문을 이 수정본으로 교체한다.",
                    "카테고리와 기존 공개 주소는 그대로 유지한다.",
                    "데스크톱과 모바일 미리보기에서 30초 요약과 용어 풀이를 확인한다.",
                ],
                "generation_provider": plain(
                    (day.get("generation") or {}).get("provider")
                    if isinstance(day.get("generation"), dict)
                    else ""
                ),
                "estimated_read_minutes": estimate_read_minutes(day),
                "reader_scores": reader_scores,
                "quality_reasons": quality_reasons,
                "publish_ready": not quality_reasons,
                "source": source_relative,
                "source_page": safe_http_url(day.get("published_url")),
                "html": f"docs/tistory/{artifact_id}.html",
                "before_ad_html": f"docs/tistory/{artifact_id}-before-ad.html",
                "after_ad_html": f"docs/tistory/{artifact_id}-after-ad.html",
                "adfit_html": f"docs/tistory/{artifact_id}-adfit.html",
                "source_sha256": file_sha256(source_path),
                "html_sha256": file_sha256(html_path),
                "adfit_sha256": file_sha256(adfit_path),
                "image_assets": build_image_assets(day),
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"exported published revision: {html_path}")


def read_export(day_id):
    html_path = OUT_DIR / f"{day_id}.html"
    meta_path = OUT_DIR / f"{day_id}.json"

    if not html_path.exists() or not meta_path.exists():
        write_post(day_id)

    with meta_path.open("r", encoding="utf-8") as f:
        meta = json.load(f)
    body = html_path.read_text(encoding="utf-8")
    return meta, body, html_path, meta_path


def should_preserve_published_export(day_id, output_dir=None):
    """Protect manually reviewed output when a bulk rebuild is requested."""
    output = Path(output_dir) if output_dir is not None else OUT_DIR
    html_path = output / f"{day_id}.html"
    meta_path = output / f"{day_id}.json"
    if not html_path.exists() or not meta_path.exists():
        return False
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False
    return bool(plain(meta.get("source_page")))


def main():
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--today", action="store_true", help="export today's day")
    group.add_argument("--latest", action="store_true", help="export the newest day only when it is today")
    group.add_argument("--day", help="export one YYYY-MM-DD day")
    group.add_argument(
        "--draft-id",
        help="export one daily, automation, evergreen guide, or project draft",
    )
    group.add_argument(
        "--published-project-revision",
        help="export a replacement body for one published project date",
    )
    group.add_argument("--all", action="store_true", help="export every draft")
    args = parser.parse_args()

    if args.today:
        write_post(today_day_id())
    elif args.latest:
        write_post(latest_or_today())
    elif args.day:
        write_post(args.day)
    elif args.draft_id:
        write_post(args.draft_id)
    elif args.published_project_revision:
        write_published_project_revision(args.published_project_revision)
    else:
        for identity, _ in draft_files():
            if should_preserve_published_export(identity.draft_id):
                print(f"preserved published export: {identity.draft_id}")
                continue
            write_post(identity.draft_id)


if __name__ == "__main__":
    main()
