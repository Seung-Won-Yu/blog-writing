# -*- coding: utf-8 -*-
"""Build a small GitHub Pages UI for copying Tistory draft HTML."""
import html
import json
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlsplit, unquote, quote

from .covers import load_covers
from .draft_identity import editorial_lane_for_identity, resolve_draft_identity
from .editorial_quality import PUBLISH_GATE_START
from .export_tistory import TISTORY_ADFIT_MARKER, safe_http_url
from .skin_contract import inspect_skin_contract
from .tistory_category import CATEGORIES, checklist_label, display_category


ROOT = Path(__file__).resolve().parents[2]
DOCS_DIR = ROOT / "docs"
TISTORY_DIR = DOCS_DIR / "tistory"
PREVIEW_DIR = DOCS_DIR / "preview"
OUT_PATH = DOCS_DIR / "index.html"
SKIN_CSS_PATH = ROOT / "design" / "tistory" / "style.css"
EDITOR_GUIDE_URL = (
    "https://github.com/Seung-Won-Yu/blog-writing/blob/main/agent/DAILY_EDITOR.md"
)


def desk_file(name):
    return (Path(__file__).parent / "desk" / name).read_text(encoding="utf-8").rstrip()


def desk_header(active):
    return desk_file("header.html").replace(f'href="{active}"', f'href="{active}" aria-current="page"')


def esc(value):
    return html.escape(str(value or ""), quote=True)


def json_for_script(value):
    """Encode JSON so untrusted feed text cannot close the script element."""
    return (
        json.dumps(value, ensure_ascii=False)
        .replace("&", "\\u0026")
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def is_allowed_source(source):
    path = Path(str(source or ""))
    if path.is_absolute() or ".." in path.parts:
        return False
    if path.parts[:2] not in {
        ("data", "days"),
        ("data", "automation_cases"),
        ("data", "guides"),
        ("data", "project_logs"),
    }:
        return False
    regular_source = len(path.parts) == 3
    nested_source = (
        len(path.parts) == 4
        and path.parts[:3] in {("data", "project_logs", "published"), ("data", "days", "extra")}
    )
    return (
        (regular_source or nested_source)
        and path.suffix == ".json"
        and (ROOT / path).is_file()
    )


def scheduled_label(value, *, publication_mode="scheduled"):
    if publication_mode == "published_revision":
        return "공개 글 수정본 · 티스토리에서 본문 교체"
    if publication_mode == "manual_review":
        return "1차 검수 완료 · 티스토리에서 직접 발행"
    text = str(value or "").strip()
    if not text:
        return ""
    try:
        scheduled = datetime.fromisoformat(text)
    except ValueError:
        return text
    weekdays = "월화수목금토일"
    label = (
        f"{scheduled.year}. {scheduled.month}. {scheduled.day}. "
        f"({weekdays[scheduled.weekday()]}) {scheduled:%H:%M}"
    )
    return f"즉시 발행 · {label}" if publication_mode == "manual_extra" else label


def safe_image_assets(values):
    assets = []
    for item in values if isinstance(values, list) else []:
        if not isinstance(item, dict):
            continue
        url = safe_http_url(item.get("url"))
        if not url:
            continue
        asset = {**item, "url": url}
        asset.pop("preview_src", None)
        parts = urlsplit(url)
        if (parts.scheme == "https" and parts.netloc == "seung-won-yu.github.io"
                and parts.path.startswith("/blog-writing/tistory/assets/")):
            relative = unquote(parts.path.removeprefix("/blog-writing/"))
            if ".." not in relative.split("/") and "\\" not in relative:
                asset["preview_src"] = quote(relative)
        assets.append(asset)
    return assets


def valid_refresh_date(value):
    """Accept only an explicit, canonical completion date, never a build time."""
    if not isinstance(value, str):
        return ""
    try:
        return value if date.fromisoformat(value).isoformat() == value else ""
    except ValueError:
        return ""


def draft_work_date(draft):
    refreshed_on = valid_refresh_date(draft.get("refreshed_on"))
    return refreshed_on or str(draft.get("publish_date") or draft.get("day") or "")


def sort_drafts(drafts):
    return sorted(
        drafts,
        key=lambda item: (
            draft_work_date(item),
            str(item.get("publish_date") or ""),
            str(item.get("scheduled_at") or ""),
            str(item.get("draft_id") or item.get("day") or ""),
        ),
        reverse=True,
    )


def load_drafts():
    drafts = []
    for meta_path in sorted(TISTORY_DIR.glob("*.json"), reverse=True):
        html_path = meta_path.with_suffix(".html")
        if not html_path.exists():
            continue
        with meta_path.open("r", encoding="utf-8") as f:
            meta = json.load(f)
        source = str(meta.get("source") or "")
        file_draft_id = meta_path.stem
        draft_id = str(meta.get("draft_id") or file_draft_id)
        if draft_id != file_draft_id:
            continue
        artifact_type = str(meta.get("artifact_type") or "")
        if artifact_type == "published_revision":
            if not is_allowed_source(source):
                continue
            try:
                source_payload = json.loads((ROOT / source).read_text(encoding="utf-8"))
                identity = resolve_draft_identity(meta.get("revision_of"), source_payload)
            except (OSError, json.JSONDecodeError, ValueError):
                continue
            if (
                identity.content_type != "project_log"
                or source_payload.get("draft_id") != meta.get("revision_of")
                or meta.get("publish_date") != identity.publish_date
            ):
                continue
        else:
            try:
                identity = resolve_draft_identity(draft_id, meta)
            except ValueError:
                continue
            if source != identity.source or not is_allowed_source(source):
                continue
        publish_date = identity.publish_date
        content_type = identity.content_type
        content_label = str(meta.get("content_label") or identity.content_label)
        scheduled_at = str(meta.get("scheduled_at") or "")
        publication_mode = str(meta.get("publication_mode") or "scheduled")
        category = display_category(meta, draft_id)
        checklist = [
            checklist_label(category) if line.startswith("태그 입력 후 카테고리")
            else f"기존 공개 주소와 카테고리 유지 — {category}"
            if line == "카테고리와 기존 공개 주소는 그대로 유지한다." else line
            for line in meta.get("publish_checklist") or []
        ]
        drafts.append(
            {
                "day": draft_id,
                "draft_id": draft_id,
                "publish_date": publish_date,
                "content_type": content_type,
                "content_label": content_label,
                "artifact_type": artifact_type,
                "publication_mode": publication_mode,
                "scheduled_at": scheduled_at,
                "scheduled_label": scheduled_label(
                    scheduled_at, publication_mode=publication_mode
                ),
                "title": meta.get("title") or draft_id,
                "title_candidates": meta.get("title_candidates") or [],
                "category": category,
                "tags": ", ".join(meta.get("tags") or []),
                "meta_description": meta.get("meta_description") or "",
                "key_summary": meta.get("key_summary") or [],
                "publish_checklist": checklist,
                **({"editor_notes": meta["editor_notes"]} if meta.get("editor_notes") else {}),
                "image_assets": safe_image_assets(meta.get("image_assets")),
                "generation_provider": meta.get("generation_provider") or "unknown",
                "reader_scores": dict(meta.get("reader_scores") or {}),
                "publish_ready": bool(meta.get("publish_ready")),
                "quality_reasons": list(meta.get("quality_reasons") or []),
                "source": source,
                "source_page": meta.get("source_page") or "",
                "html_path": f"tistory/{draft_id}.html",
                "before_ad_html_path": f"tistory/{draft_id}-before-ad.html",
                "after_ad_html_path": f"tistory/{draft_id}-after-ad.html",
                "adfit_html_path": f"tistory/{draft_id}-adfit.html",
                "preview_path": f"preview/{draft_id}.html",
                "meta_path": f"tistory/{draft_id}.json",
            }
        )
    return sort_drafts(drafts)


def apply_guard_results(drafts, *, root=ROOT):
    """Make the copy UI fail closed when a future full guard is partial."""
    from . import daily_guard

    checked = []
    for original in drafts:
        draft = dict(original)
        if draft.get("artifact_type") == "published_revision":
            checked.append(draft)
            continue
        try:
            publish_date = datetime.fromisoformat(
                str(draft.get("publish_date") or "")
            ).date()
        except ValueError:
            draft["publish_ready"] = False
            draft["quality_reasons"] = ["invalid_publish_date"]
            checked.append(draft)
            continue
        if publish_date >= PUBLISH_GATE_START and draft.get("publish_ready"):
            identity = resolve_draft_identity(draft.get("draft_id"), draft)
            curiosity_window = (
                365
                if editorial_lane_for_identity(identity)
                in {"curiosity_mechanism", "curiosity_myth_history"}
                else 60
            )
            result = daily_guard.inspect_draft_state(
                identity.draft_id,
                root=root,
                window_days=(
                    {
                        "automation_case": 90,
                        "evergreen_guide": 365,
                        "project_log": 365,
                    }.get(identity.content_type, curiosity_window)
                ),
            )
            draft["quality_reasons"] = list(result.get("reasons") or [])
            draft["publish_ready"] = result.get("status") == "COMPLETE"
        checked.append(draft)
    return checked


def apply_refresh_handoffs(drafts, plan):
    """Label completed replacements without changing identity or QA readiness."""
    targets = {}
    for item in plan.get("refresh_queue", []):
        if item.get("status") not in {"ready_for_review", "published"}:
            continue
        url = urlsplit(str(item.get("page_url") or ""))
        if (
            url.scheme == "https" and url.netloc == "won0322.tistory.com"
            and url.path.strip("/").isdigit() and not url.query and not url.fragment
        ):
            targets[(item.get("draft_id"), item.get("source"))] = item
    result = []
    for original in drafts:
        draft = dict(original)
        target = targets.get((draft.get("draft_id"), draft.get("source")))
        if target:
            draft["replacement_target_url"] = target["page_url"]
            draft["scheduled_label"] = "기존 공개 글 수정본 · 새 글 발행이 아닌 본문 교체"
            refreshed_on = valid_refresh_date(target.get("refreshed_on"))
            if refreshed_on:
                draft["refreshed_on"] = refreshed_on
        result.append(draft)
    return sort_drafts(result)


def render_preview_page(draft, fragment):
    """Render the canonical standalone preview bound to one final fragment."""
    # The release guard re-renders from raw metadata, while the desk uses loaded drafts.
    category = display_category(draft, draft.get("draft_id") or draft.get("day"))
    preview_fragment = str(fragment or "").replace(
        "https://seung-won-yu.github.io/blog-writing/tistory/assets/",
        "../tistory/assets/",
    )
    return f"""<!doctype html>
<html lang="ko">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="robots" content="noindex,nofollow,noarchive">
  <meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'none'; img-src 'self' https: data:; style-src 'self' 'unsafe-inline'; font-src data:; base-uri 'none'; form-action 'none'">
  <title>{esc(draft.get("title"))} · 본문 미리보기</title>
  <link rel="stylesheet" href="tistory-style.css">
  <style>
    html {{ height: auto; min-height: 100%; overflow-y: visible; background: #f5f7f9; }}
    body.preview-page {{ height: auto; min-height: 100vh; margin: 0; overflow-y: visible; overflow-wrap: anywhere; }}
    .preview-page #container .content-wrap {{ max-width: none; }}
    .preview-page #content {{
      float: none;
      width: min(740px, 100%);
      margin: 0 auto;
      padding-bottom: 56px;
    }}
    .preview-page img {{ max-width: 100%; height: auto; }}
  </style>
</head>
<body id="tt-body-page" class="layout-aside-right paging-number preview-page">
<div id="wrap">
  <section id="container">
    <div class="content-wrap">
      <article id="content">
        <div class="inner">
          <div class="post-cover">
            <div class="inner">
              <span class="category">{esc(category or "본문 미리보기")}</span>
              <h1>{esc(draft.get("title"))}</h1>
              <span class="meta"><span class="date">{esc(draft.get("publish_date"))}</span></span>
            </div>
          </div>
          <div class="entry-content" id="article-view">
            <div class="tt_article_useless_p_margin contents_style">
  {preview_fragment}
            </div>
          </div>
        </div>
      </article>
    </div>
  </section>
</div>
</body>
</html>
"""


def write_preview_pages(drafts):
    """Write UTF-8 standalone previews without changing copy-ready fragments."""
    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
    skin_css = SKIN_CSS_PATH.read_text(encoding="utf-8")
    (PREVIEW_DIR / "tistory-style.css").write_text(skin_css, encoding="utf-8")
    for draft in drafts:
        draft_id = str(draft.get("draft_id") or draft.get("day") or "")
        if not draft_id:
            raise ValueError("draft requires draft_id or day")
        adfit_path = TISTORY_DIR / f"{draft_id}-adfit.html"
        fragment_path = (
            adfit_path if adfit_path.is_file() else TISTORY_DIR / f"{draft_id}.html"
        )
        fragment = fragment_path.read_text(encoding="utf-8")
        page = render_preview_page(draft, fragment)
        (PREVIEW_DIR / f"{draft_id}.html").write_text(page, encoding="utf-8")


def render_draft_buttons(drafts):
    groups = []
    for draft in drafts:
        work_date = draft_work_date(draft)
        if not groups or groups[-1][0] != work_date:
            groups.append((work_date, []))
        groups[-1][1].append(draft)
    rendered = []
    for work_date, items in groups:
        rendered.append(
            f'<section class="draft-group"><h3 class="draft-group-title">'
            f'<time datetime="{esc(work_date)}">{esc(work_date)} · {len(items)}건</time></h3>'
        )
        for item in items:
            draft_id = str(item.get("draft_id") or item.get("day") or "")
            refreshed = valid_refresh_date(item.get("refreshed_on"))
            replacement = bool(refreshed or item.get("replacement_target_url")
                               or item.get("artifact_type") == "published_revision")
            kind = "보완" if replacement else "새 글"
            note = f'기존 글 보완 · 최초 발행 {item.get("publish_date")}' if refreshed else kind
            category = item.get("category") or item.get("content_label") or "뉴스 심층글"
            rendered.append(
                f'<button class="draft-btn" type="button" title="{esc(item.get("title"))}" '
                f'data-draft-id="{esc(draft_id)}" aria-pressed="false">'
                f'<span class="badge" data-kind="{kind}" title="{esc(note)}">{kind}</span>'
                f'<span class="sr-only">{esc(category)}</span>'
                f'<span class="draft-title">{esc(item.get("title"))}</span></button>'
            )
        rendered.append("</section>")
    return "\n".join(rendered)


def render_skin_contract_status(contract):
    contract = contract if isinstance(contract, dict) else {}
    ready = contract.get("status") == "COMPLETE"
    state_class = "is-ready" if ready else "is-error"
    title = "발행 스킨 준비 완료" if ready else "발행 중지 · 스킨 계약 확인 필요"
    version = str(contract.get("version") or "unknown")
    digest = str(contract.get("sha256") or "")[:12]
    reasons = ", ".join(str(item) for item in contract.get("reasons", []) if item)
    if ready:
        detail = f"{version} · CSS {digest} · 스킨 변경 시 티스토리에 다시 적용"
    else:
        detail = reasons or "스킨 CSS와 미리보기 파일을 확인하세요."
    return (
        f'<p class="skin-contract {state_class}">'
        f'<strong>{esc(title)}</strong><span>{esc(detail)}</span></p>'
    )


def link_archived_drafts(drafts, revisions):
    """Route superseded exports to the verified Tistory paragraph editor."""
    by_draft = {}
    for post in revisions:
        key = post.get("archived_draft")
        if not key:
            continue
        if key in by_draft or type(post["id"]) is not int or post["id"] <= 0:
            raise ValueError("기존 원고와 공개 글 연결을 확인하세요.")
        by_draft[key] = post
    for draft in drafts:
        post = by_draft.get(draft.get("draft_id"))
        if not post or draft.get("replacement_target_url"):
            continue
        if draft["title"] != post["title"]:
            raise ValueError(f"교정 대상과 보관 원고의 제목이 다릅니다. {draft['draft_id']}")
        draft["revision_id"] = post["id"]
        draft["replacement_target_url"] = f"https://won0322.tistory.com/{post['id']}"


def render(drafts, skin_contract=None):
    drafts = sort_drafts(drafts)
    if skin_contract is None:
        skin_contract = inspect_skin_contract(ROOT)
    payload = json_for_script(drafts)
    latest = str((drafts[0].get("draft_id") or drafts[0].get("day") or "")) if drafts else ""
    buttons = render_draft_buttons(drafts)
    skin_status = render_skin_contract_status(skin_contract)
    guide_open = "" if (skin_contract or {}).get("status") == "COMPLETE" else "open"
    copy_icon = '<svg class="icon" aria-hidden="true"><use href="#copy"/></svg>'
    category_options = "".join(f"<option>{esc(label)}</option>" for label in dict.fromkeys(CATEGORIES.values()))
    return f"""<!doctype html>
<html lang="ko">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="robots" content="noindex,nofollow,noarchive">
  <link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'%3E%3Crect width='64' height='64' rx='12' fill='%2328745a'/%3E%3Cpath d='M18 18h28v8H26v20h-8z' fill='white'/%3E%3C/svg%3E">
  <title>티스토리 발행 준비</title>
  <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/pretendard@1.3.9/dist/web/variable/pretendardvariable-dynamic-subset.min.css">
  <style>
    {desk_file("header.css")}
    {desk_file("desk.css")}
  </style>
</head>
<body>
  {desk_header("./")}
  <svg width="0" height="0" style="position:absolute" aria-hidden="true">
    <symbol id="copy" viewBox="0 0 24 24"><rect x="8" y="8" width="12" height="13" rx="2"/><path d="M15 5V3H4v13h1"/></symbol>
    <symbol id="download" viewBox="0 0 24 24"><path d="M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5"/></symbol>
  </svg>
  <div class="workspace">
    <aside class="library">
      <div class="library-head">
        <h2>원고함 <span id="count">{len(drafts)}</span></h2>
        <button type="button" id="latestButton">최신 글</button>
        <button type="button" id="toggleLibrary" aria-controls="archive" aria-expanded="false">목록 열기</button>
      </div>
      <div id="archive">
        <div class="filters">
          <label class="search">
            <svg class="icon" aria-hidden="true" viewBox="0 0 24 24"><circle cx="10" cy="10" r="6.8"/><path d="m15 15 6 6"/></svg>
            <input id="search" type="search" aria-label="제목, 날짜, 태그 검색" placeholder="제목, 날짜, 태그 검색">
          </label>
          <select aria-label="카테고리 필터" id="categoryFilter">
            <option value="">전체 카테고리</option>
            <optgroup label="새 글 카테고리">{category_options}</optgroup>
            <option value="archive">기존 IT·자격증 보관 글</option>
          </select>
        </div>
        <div class="drafts" id="drafts">{buttons or '<p>아직 생성된 초안이 없습니다.</p>'}</div>
        <p id="noMatch" hidden>일치하는 원고가 없습니다. <button type="button" id="resetSearch">필터 지우기</button></p>
      </div>
    </aside>
    <main>
      <div class="section-head">
        <h1 class="sr-only" id="deskTitle">오늘 글 발행 준비</h1>
        <span id="mode" class="badge"></span>
        <span id="workDate"></span>
        <details class="guide" {guide_open}>
          <summary>발행 안내</summary>
          <div>
            <p>월~금은 새 글을 우선합니다. 화요일은 생활 속 원리, 목요일은 생활 속 오해 검증입니다. 이전 토요일 프로젝트 글은 기록으로 남아 있습니다.</p>
            <p>티스토리에서 제목, 카테고리, 태그를 지정하세요. 최종 HTML을 HTML 모드에 한 번 붙여넣고 기본모드로 다시 전환하지 마세요. 발행 전 이미지와 광고 위치를 확인하세요.</p>
            <a href="https://github.com/Seung-Won-Yu/blog-writing/blob/main/agent/CONTENT_GROWTH_TRIAL.md">요일별 주제와 새 글 선정 기준 ↗</a>
            {skin_status}
          </div>
        </details>
      </div>
      <section id="revisionDesk" hidden aria-labelledby="revisionTitle">
        <h2 id="revisionTitle"></h2>
        <p>티스토리에 교정본을 반영했습니다. 다시 수정할 때는 공개 글의 HTML을 가져오면 이미지와 광고 위치를 유지할 수 있습니다.</p>
        <a id="revisionLink" class="btn primary">교정 문단 확인하기 →</a>
      </section>
      <div id="copyDesk">
      <p class="notice" id="replacementNotice" hidden>기존 글 교체용입니다. <a id="replacementTarget" target="_blank" rel="noopener">수정할 공개 글 확인 ↗</a></p>
      <section class="notice" id="editorNotes" aria-labelledby="editorNotesTitle" hidden>
        <h2 id="editorNotesTitle">올리기 전에 볼 곳</h2>
        <ul></ul>
      </section>
      <section class="sheet" aria-label="티스토리 붙여넣기">
        <div class="fields">
          <div class="field headline">
            <h2 id="title">원고를 선택하세요</h2>
            <button type="button" class="copy" data-copy="title" aria-label="추천 제목 복사" title="제목 복사">{copy_icon}<span>제목 복사</span></button>
          </div>
          <div class="field">
            <span class="label">카테고리</span>
            <span id="category"></span>
            <button type="button" class="copy" data-copy="category" aria-label="카테고리 복사" title="카테고리 복사">{copy_icon}</button>
          </div>
          <div class="field">
            <span class="label">태그</span>
            <span id="tags"></span>
            <button type="button" class="copy" data-copy="tags" aria-label="태그 복사" title="태그 복사">{copy_icon}</button>
          </div>
          <section class="field pictures" id="imageCard" aria-label="원고 이미지" hidden>
            <div class="gallery-heading">
              <span id="imageState" role="status"></span>
              <button type="button" id="retry" hidden>다시 확인</button>
              <a id="quickDownload" download><svg class="icon" aria-hidden="true"><use href="#download"/></svg>대표 저장</a>
            </div>
            <div id="strip" aria-label="이미지 확대"></div>
          </section>
        </div>
      </section>
      <div class="action-row">
        <p class="review-gate" id="reviewGateStatus" data-ready="false">초안을 선택해 주세요.</p>
        <button class="btn" type="button" id="previewButton" aria-expanded="false" aria-controls="previewPane" disabled>본문 미리보기</button>
        <button class="btn primary" type="button" id="finalCopyButton" data-copy="final" disabled>{copy_icon}최종 HTML 복사</button>
      </div>
      <div class="status" id="status" role="status" aria-live="polite"></div>
      <div class="preview-heading">
      <h2 id="viewTitle">본문 미리보기</h2>
      <a id="fullPreview" target="_blank" rel="noopener" hidden>새 창에서 보기 ↗</a>
      <details class="options" id="options">
        <summary>발행 설정</summary>
        <div class="option-body">
          <p><b>발행 방식</b> <span id="schedule"></span></p>
          <p><b>독자 품질</b> <span id="readerScores"></span></p>
          <label for="adMarkup">광고 HTML 태그</label>
          <p>티스토리에서 만든 광고 태그를 바꾸면 아래 버튼으로 본문을 다시 만드세요.</p>
          <textarea class="ad-input" id="adMarkup" spellcheck="false"></textarea>
          <button class="btn" type="button" id="buildFinalButton" disabled>최종 HTML 만들기</button>
        </div>
      </details>
      </div>
      <label class="sr-only" for="htmlCode">최종 블로그 본문 HTML</label>
      <textarea class="code-output" id="htmlCode" spellcheck="false" readonly></textarea>
      <section class="preview-pane" id="previewPane" aria-label="블로그 본문 미리보기" hidden>
        <iframe class="preview-frame" id="previewFrame" title="블로그 본문 미리보기" sandbox="allow-same-origin" referrerpolicy="no-referrer"></iframe>
      </section>
      </div>
    </main>
  </div>
  <dialog id="imageViewer" aria-labelledby="imageLabel">
    <div class="viewer-head">
      <h2 id="imageLabel">대표 이미지</h2>
      <span id="position"></span>
      <form method="dialog"><button type="submit" class="btn" autofocus>닫기</button></form>
    </div>
    <div class="art"><img id="coverPreview" alt="대표 이미지 미리보기"></div>
    <div class="viewer-actions">
      <button type="button" id="previousImage" aria-label="이전 이미지">←</button>
      <button type="button" id="nextImage" aria-label="다음 이미지">→</button>
      <span id="coverTitle"></span>
      <a id="coverDownload" download><svg class="icon" aria-hidden="true"><use href="#download"/></svg>다운로드</a>
    </div>
  </dialog>
  <script>
    const drafts = {payload};
    const latest = {json_for_script(latest)};
    const defaultAdMarkup = {json_for_script(TISTORY_ADFIT_MARKER)};
    const revenueMarkerPattern = /<figure\\b(?=[^>]*data-ke-type=["']revenue["'])[^>]*><\\/figure>/gi;
    let current = null;
    let currentPreviewPath = "";
    let currentBaseHtml = "";
    let currentAdfitHtml = "";
    let currentFinalHtml = "";
    let structuralError = false;
    let selectionRevision = 0;
    const byId = new Map(drafts.map((item) => [item.draft_id, item]));

    const els = {{
      title: document.getElementById("title"),
      workDate: document.getElementById("workDate"),
      category: document.getElementById("category"),
      tags: document.getElementById("tags"),
      schedule: document.getElementById("schedule"),
      replacementNotice: document.getElementById("replacementNotice"),
      replacementTarget: document.getElementById("replacementTarget"),
      readerScores: document.getElementById("readerScores"),
      imageCard: document.getElementById("imageCard"),
      coverPreview: document.getElementById("coverPreview"),
      coverTitle: document.getElementById("coverTitle"),
      coverDownload: document.getElementById("coverDownload"),
      adMarkup: document.getElementById("adMarkup"),
      buildFinalButton: document.getElementById("buildFinalButton"),
      finalCopyButton: document.getElementById("finalCopyButton"),
      htmlCode: document.getElementById("htmlCode"),
      status: document.getElementById("status"),
      previewButton: document.getElementById("previewButton"),
      previewPane: document.getElementById("previewPane"),
      previewFrame: document.getElementById("previewFrame"),
      reviewGateStatus: document.getElementById("reviewGateStatus"),
    }};

    function setStatus(text, kind = "success") {{
      els.status.textContent = text;
      els.status.dataset.kind = kind;
      if (text && kind !== "error") setTimeout(() => {{
        if (els.status.textContent === text) els.status.textContent = "";
      }}, 2200);
    }}

    function isDraftCopyReady() {{
      return Boolean(current && current.publish_ready && currentBaseHtml && currentAdfitHtml);
    }}

    function reviewGateMessage() {{
      if (!current) return "초안을 선택해 주세요.";
      if (loadFailed) return "원고 연결 실패";
      if (!current.publish_ready) {{
        const reasons = (current.quality_reasons || []).join(", ");
        return "발행 보류 · " + (reasons || "품질 검사를 통과한 초안이 아닙니다.");
      }}
      if (!currentBaseHtml) return "원고 확인 중…";
      if (structuralError) return "본문 구조 또는 이미지 주소 불일치";
      if (!currentFinalHtml) return "광고 태그 확인 후 최종 HTML을 만들어 주세요.";
      if (!imagesReady) return "이미지 확인 후 복사 가능";
      return "최종 HTML 준비 완료 · " + currentFinalHtml.length.toLocaleString() + "자";
    }}

    function updateCopyState() {{
      const ready = isDraftCopyReady();
      els.buildFinalButton.disabled = !ready;
      els.finalCopyButton.disabled = !ready || !currentFinalHtml || !imagesReady;
      els.reviewGateStatus.textContent = reviewGateMessage();
      els.reviewGateStatus.dataset.ready = String(Boolean(ready && currentFinalHtml && imagesReady));
    }}

    function selectCoverAsset(assets) {{
      const validAssets = (assets || []).filter(
        (asset) => asset && safeImageUrl(asset.url)
      );
      return validAssets.find((asset) => asset.kind === "cover") || validAssets[0];
    }}

    function safeImageUrl(value) {{
      try {{
        const url = new URL(value, window.location.href);
        return ["http:", "https:"].includes(url.protocol) ? url.href : "";
      }} catch (error) {{
        return "";
      }}
    }}

    function renderReaderScores(scores) {{
      const understanding = Number(scores && scores.general_reader_understanding);
      const readability = Number(scores && scores.public_readability);
      if (!Number.isFinite(understanding) || !Number.isFinite(readability)) {{
        els.readerScores.textContent = "정책 적용 전 기록";
        els.readerScores.removeAttribute("data-ready");
        return;
      }}
      const ready = understanding >= 8.5 && readability >= 8.5;
      els.readerScores.textContent =
        "이해도 " + understanding.toFixed(1) + " · 가독성 " + readability.toFixed(1);
      els.readerScores.dataset.ready = String(ready);
    }}

    function filenameFromUrl(url) {{
      try {{
        const pathname = new URL(url).pathname;
        return decodeURIComponent(pathname.split("/").filter(Boolean).pop() || "cover-image.png");
      }} catch (error) {{
        return "cover-image.png";
      }}
    }}

    {desk_file("library.js")}

    function extractRevenueMarkup(value) {{
      const matches = String(value || "").match(revenueMarkerPattern) || [];
      return matches.length === 1 ? matches[0] : "";
    }}

    function isFinalHtmlStructurallyValid(value) {{
      if (!value || value.length < 1000) return false;
      const parsed = new DOMParser().parseFromString(value, "text/html");
      const actualImages = Array.from(parsed.querySelectorAll("img"), img => img.getAttribute("src")).sort();
      const expectedImages = current.image_assets.map(asset => asset.url).sort();
      if (!expectedImages.length || actualImages.length !== expectedImages.length ||
          actualImages.some((url, index) => url !== expectedImages[index])) return false;
      const articles = parsed.querySelectorAll(".daily-digest-post");
      const news = parsed.querySelectorAll(".digest-news-card");
      const ads = parsed.querySelectorAll('[data-ad-vendor="adfit"]');
      const nextSection = parsed.querySelector(".digest-lead-continuation") || news[1];
      if (articles.length !== 1 || news.length < 1 || ads.length !== 1 || !nextSection) return false;
      const firstBeforeAd = Boolean(news[0].compareDocumentPosition(ads[0]) & 4);
      const adBeforeNext = Boolean(ads[0].compareDocumentPosition(nextSection) & 4);
      return firstBeforeAd && adBeforeNext;
    }}

    function buildFinalHtml(showMessage = true) {{
      if (!isDraftCopyReady()) {{
        if (showMessage) setStatus(reviewGateMessage(), "error");
        return false;
      }}
      structuralError = false;
      const markup = extractRevenueMarkup(els.adMarkup.value);
      if (!markup) {{
        currentFinalHtml = "";
        els.htmlCode.value = currentAdfitHtml;
        updateCopyState();
        if (showMessage) setStatus("AdFit 광고 태그 1개를 찾을 수 없습니다.", "error");
        return false;
      }}
      const markers = currentAdfitHtml.match(revenueMarkerPattern) || [];
      if (markers.length !== 1) {{
        currentFinalHtml = "";
        updateCopyState();
        if (showMessage) setStatus("광고 위치가 1개인지 확인할 수 없습니다.", "error");
        return false;
      }}
      currentFinalHtml = currentAdfitHtml.replace(revenueMarkerPattern, markup);
      if (!isFinalHtmlStructurallyValid(currentFinalHtml)) {{
        structuralError = true;
        currentFinalHtml = "";
        els.htmlCode.value = currentAdfitHtml;
        updateCopyState();
        if (showMessage) setStatus("최종 본문 구조 검사에 실패했습니다. 복사하지 않았습니다.", "error");
        return false;
      }}
      els.adMarkup.value = markup;
      els.htmlCode.value = currentFinalHtml;
      try {{ window.localStorage.setItem("tistory-ad-markup", markup); }} catch {{ /* Private browsing */ }}
      updateCopyState();
      if (showMessage) setStatus("최종 HTML 생성 완료");
      return true;
    }}

    // Measure the article, not the iframe viewport. Let the desk own scrolling.
    let previewSize;
    els.previewFrame.addEventListener("load", () => {{
      previewSize?.disconnect();
      const doc = els.previewFrame.contentDocument;
      const content = doc?.getElementById("content");
      if (!content) return;
      doc?.querySelector("#content > .inner > .post-cover")?.remove();
      content.style.paddingTop = "12px";
      if (!window.ResizeObserver) return;
      doc.body.style.minHeight = "0";
      doc.documentElement.style.minHeight = "0";
      previewSize = new ResizeObserver(() => {{
        if (els.previewPane.hidden || doc !== els.previewFrame.contentDocument) return;
        const height = Math.ceil(content.getBoundingClientRect().bottom + doc.documentElement.scrollTop);
        if (height > 0) els.previewFrame.style.height = height + "px";
      }});
      previewSize.observe(content);
    }});

    function setPreviewMode(showingPreview) {{
      get("viewTitle").textContent = showingPreview ? "본문 미리보기" : "최종 HTML";
      els.previewPane.hidden = !showingPreview;
      els.htmlCode.hidden = showingPreview;
      els.previewButton.setAttribute("aria-expanded", String(showingPreview));
      els.previewButton.textContent = showingPreview ? "HTML 코드 보기" : "본문 미리보기";
    }}

    async function selectDraft(draftId, retry = false) {{
      const draft = byId.get(draftId);
      if (!draft) return;
      if (current && !retry) window.scrollTo(0, 0);
      if (get("archive").contains(document.activeElement) && get("toggleLibrary").offsetWidth) {{
        get("toggleLibrary").focus({{preventScroll: true}});
      }}
      const revision = ++selectionRevision;
      current = draft;
      loadFailed = false;
      structuralError = false;
      get("retry").hidden = true;
      get("options").open = false;
      get("fullPreview").hidden = true;
      setStatus("");
      expandLibrary(false);
      get("deskTitle").textContent = (draft.refreshed_on || draft.publish_date) === today ? "오늘 글 발행 준비" : "글 발행 준비";
      const replacement = draft.replacement_target_url || draft.refreshed_on || draft.artifact_type === "published_revision";
      const writeLink = document.querySelector(".write");
      writeLink.href = draft.replacement_target_url || "https://won0322.tistory.com/manage/newpost/";
      writeLink.firstChild.textContent = draft.replacement_target_url ? "기존 글 열기" : "티스토리 글쓰기";
      get("mode").dataset.kind = replacement ? "보완" : "새 글";
      get("mode").textContent = replacement ? "기존 글 보완" : "새 글";
      const address = new URL(location.href);
      if (draftId === latest) address.searchParams.delete("draft");
      else address.searchParams.set("draft", draftId);
      history.replaceState(null, "", address);
      document.querySelectorAll(".draft-btn").forEach((button) => {{
        const selected = button.dataset.draftId === draftId;
        button.classList.toggle("is-active", selected);
        button.setAttribute("aria-pressed", String(selected));
      }});
      els.title.textContent = draft.title || "";
      els.workDate.textContent = draft.refreshed_on
        ? draft.refreshed_on + " · 최초 " + draft.publish_date
        : draft.publish_date || "";
      els.category.textContent = draft.category || "";
      els.tags.textContent = draft.tags || "";
      els.schedule.textContent = draft.scheduled_label || draft.scheduled_at || "직접 지정";
      els.replacementNotice.hidden = !draft.replacement_target_url;
      if (draft.replacement_target_url) {{
        els.replacementTarget.href = draft.replacement_target_url;
      }} else {{
        els.replacementTarget.removeAttribute("href");
      }}
      get("editorNotes").hidden = !draft.editor_notes;
      get("editorNotes").querySelector("ul").replaceChildren(...(draft.editor_notes || []).map((note) => {{
        const item = document.createElement("li");
        item.textContent = note;
        return item;
      }}));
      renderReaderScores(draft.reader_scores);
      currentBaseHtml = "";
      currentAdfitHtml = "";
      currentFinalHtml = "";
      get("copyDesk").hidden = Boolean(draft.revision_id);
      get("revisionDesk").hidden = !draft.revision_id;
      setPreviewMode(false);
      els.previewButton.disabled = true;
      previewSize?.disconnect();
      els.previewFrame.style.removeProperty("height");
      els.previewFrame.removeAttribute("src");
      currentPreviewPath = "";
      els.htmlCode.value = "";
      if (draft.revision_id) {{
        get("revisionTitle").textContent = draft.title;
        get("revisionLink").href = "integration.html?revision=" + draft.revision_id;
        updateCopyState();
        return;
      }}
      renderCover(draft.image_assets, revision, retry);
      els.htmlCode.value = "불러오는 중...";
      updateCopyState();
      try {{
        const cacheBust = "?v=" + Date.now();
        const responses = await Promise.all([
          fetch(draft.html_path + cacheBust),
          fetch(draft.adfit_html_path + cacheBust),
        ]);
        if (!responses[0].ok || !responses[1].ok) throw new Error("HTML fetch failed");
        const bodies = await Promise.all([responses[0].text(), responses[1].text()]);
        if (revision !== selectionRevision) return;
        currentBaseHtml = bodies[0];
        currentAdfitHtml = bodies[1];
        currentPreviewPath = draft.preview_path + "?v=" + Date.now();
        get("fullPreview").href = currentPreviewPath;
        get("fullPreview").hidden = false;
        els.previewButton.disabled = false;
        buildFinalHtml(false);
        els.previewFrame.setAttribute("src", currentPreviewPath);
        setPreviewMode(true);
        updateCopyState();
        if (!currentFinalHtml && current.publish_ready) get("options").open = true;
      }} catch (error) {{
        if (revision !== selectionRevision) return;
        currentBaseHtml = "";
        currentAdfitHtml = "";
        currentFinalHtml = "";
        loadFailed = true;
        get("retry").hidden = false;
        updateCopyState();
        els.htmlCode.value = "초안을 불러오지 못했습니다.";
        setStatus("초안을 불러오지 못했습니다. 잠시 뒤 새로고침해 주세요.", "error");
      }}
    }}

    async function copyText(text, label) {{
      if (!text) {{
        setStatus("복사할 내용이 없습니다.", "error");
        return false;
      }}
      let copied = false;
      try {{
        if (navigator.clipboard && window.isSecureContext) {{
          await navigator.clipboard.writeText(text);
          copied = true;
        }}
      }} catch (error) {{
        copied = false;
      }}
      if (!copied) {{
        const helper = document.createElement("textarea");
        helper.value = text;
        helper.setAttribute("readonly", "");
        helper.style.position = "fixed";
        helper.style.left = "-9999px";
        helper.style.top = "0";
        document.body.appendChild(helper);
        helper.focus();
        helper.select();
        helper.setSelectionRange(0, helper.value.length);
        copied = document.execCommand("copy");
        helper.remove();
      }}
      if (!copied) {{
        setStatus("복사에 실패했습니다. HTML 코드 보기에서 전체 코드를 직접 복사해 주세요.", "error");
        return false;
      }}
      setStatus(label + " 복사 완료 · " + text.length.toLocaleString() + "자");
      return true;
    }}

    els.adMarkup.value = defaultAdMarkup;
    try {{ els.adMarkup.value = window.localStorage.getItem("tistory-ad-markup") || defaultAdMarkup; }} catch {{ /* Private browsing */ }}

    els.adMarkup.addEventListener("input", () => {{
      currentFinalHtml = "";
      if (currentAdfitHtml) els.htmlCode.value = currentAdfitHtml;
      updateCopyState();
      setStatus("광고 태그 변경됨 · 최종 HTML 만들기를 눌러 주세요.");
    }});

    els.buildFinalButton.addEventListener("click", () => buildFinalHtml(true));

    els.previewButton.addEventListener("click", () => {{
      const showingPreview = els.previewButton.getAttribute("aria-expanded") !== "true";
      if (showingPreview && !els.previewFrame.hasAttribute("src")) {{
        els.previewFrame.setAttribute("src", currentPreviewPath);
      }}
      setPreviewMode(showingPreview);
      get("viewTitle").scrollIntoView({{block: "start"}});
    }});

    document.getElementById("drafts").addEventListener("click", (event) => {{
      const button = event.target.closest(".draft-btn");
      if (button) selectDraft(button.dataset.draftId);
    }});

    document.addEventListener("click", (event) => {{
      const button = event.target.closest("[data-copy]");
      if (!button || !current) return;
      const type = button.dataset.copy;
      if (type === "final") {{
        if (!imagesReady || !isDraftCopyReady() || !isFinalHtmlStructurallyValid(currentFinalHtml)) {{
          setStatus("전체 본문 구조가 확인되지 않아 복사하지 않았습니다.", "error");
          return;
        }}
        copyText(currentFinalHtml, "최종 HTML");
      }}
      if (type === "title") copyText(current.title, "추천 제목");
      if (type === "category") copyText(current.category, "카테고리");
      if (type === "tags") copyText(current.tags, "태그");
    }});

    const requestedDraft = new URLSearchParams(window.location.search).get("draft");
    const initialDraft = byId.has(requestedDraft) ? requestedDraft : latest;
    if (initialDraft) {{
      selectDraft(initialDraft);
      const active = document.querySelector(".draft-btn.is-active");
      if (active && requestedDraft) scrollToSelection(active);
    }}
  </script>
</body>
</html>
"""

def main():
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    TISTORY_DIR.mkdir(parents=True, exist_ok=True)
    drafts = load_drafts()
    write_preview_pages(drafts)
    drafts = apply_guard_results(drafts, root=ROOT)
    plan_path = ROOT / "config/content_growth_trial.json"
    if plan_path.is_file():
        drafts = apply_refresh_handoffs(
            drafts, json.loads(plan_path.read_text(encoding="utf-8"))
        )
    revisions = ROOT / "data/integrated_posts/revisions.json"
    link_archived_drafts(drafts, json.loads(revisions.read_text(encoding="utf-8")))
    _, covers = load_covers()
    for draft in drafts:
        if draft["draft_id"] in covers:
            draft["thumbnail"] = covers[draft["draft_id"]]
    OUT_PATH.write_text(render(drafts), encoding="utf-8")
    print(f"built: {OUT_PATH}")


if __name__ == "__main__":
    main()
