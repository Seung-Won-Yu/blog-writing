"""Prepare one review-ready draft on GitHub.

Claude picks a phrase that people really type, reads sources, computes and writes.
OpenAI draws the pictures and Claude checks each one. Nothing is posted to Tistory.

  plan      list today's candidate phrases (free)
  check     confirm that both keys work (free)
  run       every step that is not finished yet; paid
  finish    WebP, HTML and the publishing checks (free)

Exit codes: 0 done or nothing to do, 3 no key, 4 an API call failed, 5 the draft did not pass.
"""
import argparse
import datetime as dt
import json
import math
import re
import subprocess
import sys
import time
from pathlib import Path

from ..collection import google_discovery as google
from ..collection.search_demand import evidence_host
from . import claude_writer as writer
from . import cloud_images as pictures
from . import daily_guard, haru_print, scenes
from . import editorial_quality as rules
from .draft_identity import (category_for_identity, publication_mode_for_identity,
                             regular_schedule_for_identity, resolve_draft_identity)
from .writing import compact

ROOT = Path(__file__).resolve().parents[2]
GUIDE = Path("agent/CLOUD_RESEARCH.md")
REVIEW = Path("agent/CLOUD_REVIEW.md")
WORK = Path(".local-drafts/cloud")
WORKFLOW = "github-cloud-draft"
TERM = re.compile(r"[가-힣A-Za-z0-9]{2,}")
NUMBER = re.compile(r"(?<![A-Za-z0-9_.])-?\d+(?:\.\d+)?")
REPAIRS = 3  # corrections without tools. Only the wrong fields come back
MAX_USD = 5.0  # no further paid request once one draft has cost this much
PICTURES_USD = 1.5  # kept back for the pictures, so a second reading never uses up their share
SHAPES = ("research_interpretation", "decision_guide")
COVERAGE = sorted(rules.CURIOSITY_COVERAGE)
GROUPS = ("디지털 생활", "생활비 절약", "구매·소비 판단", "생활 행정·서비스", "AI·업무 효율")
# What the body pictures have to teach. Tuesday is a comic, the other weekdays get two drawings and a measured chart.
COMIC = (("everyday_scene", "comparison", "막힌 순간이 보이는 장면"),
         ("mechanism_cutaway", "flow", "속에서 일어나는 일을 물건의 단면이나 흐름으로"),
         ("one_minute_check", "evidence", "독자가 1분 안에 해 볼 확인"),
         ("misconception_boundary", "conditional", "그 답이 통하지 않는 예외"))
DRAWINGS = ((("myth_fact_boundary", "comparison", "흔한 믿음과 실제를 나란히"),
             ("mechanism_context", "flow", "왜 그렇게 되는지 흐름으로")),
            (("myth_fact_boundary", "conditional", "그 말이 맞는 조건과 틀리는 조건을 한 장면에"),
             ("mechanism_context", "architecture", "속에 무엇이 어떻게 놓여 있는지 구조로")))
# The kind of question that fits the seeds of each weekday.
ANGLE = {0: "돈이나 사용량을 직접 계산해, 어떤 조건에서 어느 쪽이 유리해지는지 가르는 글입니다.",
         2: "같은 파일이나 설정에서 하나만 바꿔, 실제 결과가 어떻게 달라지는지 보여 주는 글입니다.",
         3: "흔한 믿음 하나를 실제로 확인해 어디까지 맞는지 가르는 글입니다.",
         4: "흔히 하는 선택 하나가 손해로 바뀌는 경계를 직접 계산하거나 확인해 찾는 글입니다."}
CRITERIA = {
    "evergreen_question": "1년 뒤에도 같은 답이 통하는 질문인가", "verifiable_sources": "공식 자료와 독립 자료로 확인되는가",
    "simple_explanation": "처음 듣는 사람도 따라올 수 있는가", "cluster_depth": "이미 있는 글과 자연스럽게 이어지는가",
    "everyday_scene": "일상에서 겪는 장면이 떠오르는가", "surprising_mechanism": "속사정이 뜻밖이고 답과 이어지는가",
    "one_minute_check": "독자가 1분 안에 확인할 수 있는가", "belief_fact_boundary": "흔히 아는 것과 실제가 갈리는 지점이 뚜렷한가",
    "historical_evidence": "왜 그렇게 정해졌는지 보여 주는 규격, 공식 기록, 계산 근거가 있는가",
    "direct_check": "독자가 자기 숫자나 화면으로 직접 확인할 수 있는가",
}
# Character limits, spaces included. The same table builds the request and checks the answer.
BOUNDS = {
    "reader_question": (30, 79, "독자가 실제로 던질 질문 한 문장"),
    "audience_problem": (40, 79, "어떤 사람이 어디서 막혔는지"),
    "reader_takeaway": (40, 79, "읽고 나면 할 수 있게 되는 것"),
    "why_now": (40, 79, "왜 지금도 자주 막히는지"),
    "source_gap": (30, 79, "상위 글이 빠뜨린 조건"),
    "contribution": (30, 79, "이 글이 새로 보여 주는 비교나 계산"),
    "limits": (20, 79, "이 자료로는 알 수 없는 것"),
    "stakes": (20, 79, "모르고 지나가면 생기는 일"),
    "action": (30, 79, "글을 덮고 바로 할 일 한 문장"),
    "answer": (35, 79, "질문의 답. 검색어가 들어간 한 문장"),
    "input": (12, 79, "비교의 출발 조건"),
    "variable": (12, 79, "다르게 둔 조건 하나"),
    "before": (12, 79, "첫 번째 경우의 결과"),
    "after": (12, 79, "두 번째 경우의 결과"),
    "success": (30, 79, "다 됐다고 판단하는 기준"),
    "fallback": (20, 79, "안 될 때의 대안"),
    "subject": (10, 60, "그림 전체의 소재"),
    "motif": (6, 60, "그림에 나오는 물건들"),
}
COVER = {
    "scene": (80, 600, "영어 장면 지시"), "claim": (15, 70, "그림이 말하는 내용. subject_terms 포함"),
    "label": (8, 40, "장면 이름"), "steps": (8, 60, "장면에서 하는 일"),
    "focal_subject": (6, 40, "가장 크게 보이는 물건"), "texture_cue": (6, 40, "인쇄 질감"),
    "authenticity_cue": (6, 60, "실물을 알아보게 하는 특징"), "art_direction": (6, 40, "분위기"),
    "composition_type": (6, 40, "영어 구도 이름, snake_case"), "palette_family": (6, 40, "영어 색 조합 이름, snake_case"),
}
PANEL = {
    "scene": (80, 600, "영어 장면 지시"), "claim": (20, 70, "그림 아래 설명 한 문장. subject_terms 포함"),
    "label": (8, 40, "장면 이름"), "steps": (8, 60, "그림이 설명하는 내용"),
}


def say(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def spend(root, day, step, usd, detail=""):
    path = root / WORK / day / "cost.json"
    rows = writer.read(path) if path.exists() else []
    say(path, [*rows, {"step": step, "usd": round(usd, 4), "detail": detail}])


def total_cost(root, day):
    path = root / WORK / day / "cost.json"
    return round(sum(r["usd"] for r in (writer.read(path) if path.exists() else [])), 2)


def check_budget(root, day):
    """Ask before every paid request, to either company."""
    if total_cost(root, day) >= MAX_USD:
        raise writer.WriterError(4, f"COST_LIMIT {day} 글에 이미 ${total_cost(root, day):.2f}를 써서 멈췄습니다.")


def today():
    return str(dt.datetime.now(google.KST).date())


# --- 1. candidates -------------------------------------------------------------------------

def past_queries(root, day):
    """Every main query and public title, so that the same answer is not written twice."""
    rows = []
    for folder in ("data/days", "data/days/extra", "data/automation_cases"):
        for path in sorted((root / folder).glob("*.json")):
            d = writer.read(path)
            if path.stem[:10] < day and isinstance(d, dict) and d.get("primary_query"):
                rows.append(d["primary_query"])
    return rows


def public_posts(root):
    return [(p["url"], p["title"]) for p in writer.read(root / "config/tistory_public_posts.json")["posts"]
            if p.get("title") and not p.get("title_pending")]


def removed_titles(root):
    """Subjects we took down on purpose. Their drafts are gone, so the titles stand in for them."""
    return [p["title"] for p in writer.read(root / "config/tistory_removed_posts.json")["posts"]]


def overlaps(phrase, known):
    return any(daily_guard._primary_queries_overlap(phrase, other) for other in known)


# A phone number, a place, a shop or a review answers these, not an explanation.
ERRAND = re.compile(r"전화(?:번호)?$|고객센터|예약(?:센터)?$|후기|업체|동사무소|주민센터|사다리차|영어로|뜻$|할인|측정기|고소|발급기 (?:위치|시간)|['\"]")


def candidates(root, day, limit=30):
    """Phrases that Google completes today, two follow-up themes first."""
    found = google.run(dt.date.fromisoformat(day), root)
    known = [*past_queries(root, day), *(title for _, title in public_posts(root)), *removed_titles(root)]
    first = google.followup_topics(root, dt.date.fromisoformat(day))
    rows = []
    for row in found.get("candidates", []):
        term = row["keyword"]
        if (2 <= len(term) <= 24 and not google.NOISE.search(term) and not google.LIST_ONLY.search(term)
                and not google.TOOL_INTENT.search(term) and not ERRAND.search(term) and not overlaps(term, known)):
            rows.append(dict(keyword=term, topic=row["topic"], followup=row["topic"] in first, condition=row["condition"]))
    rows.sort(key=lambda r: (not r["followup"], not r["condition"]))
    return rows[:limit]


# --- 2. research ---------------------------------------------------------------------------

def bounded(limits):
    return writer.obj({k: {"type": "string", "description": f"{text}. {low}~{high}자"} for k, (low, high, text) in limits.items()})


def research_schema(weekday):
    text, arr, obj = writer.TEXT, writer.arr, writer.obj
    props = {"verdict": {"type": "string", "enum": ["write", "skip"]}, "skip_reason": text, "keyword": text,
             "topic_key": {"type": "string", "description": "영어 소문자와 붙임표로 쓴 주제 이름"},
             "market_group": {"type": "string", "enum": list(GROUPS)}}
    props.update(bounded(BOUNDS)["properties"])
    policy = rules.SELECTION_EVALUATION_POLICIES[lane_of(weekday)]["criteria"]
    props["scores"] = obj({k: {"type": "integer", "description": f"{CRITERIA[k]}. 0~{cap}점"} for k, cap in policy.items()})
    link = obj({"kind": {"type": "string", "enum": ["official", "documentation", "independent", "research", "reference"]},
                "title": text, "publisher": text, "url": text, "published_on": {"type": "string", "description": "YYYY-MM-DD. 페이지에 날짜가 없으면 빈 문자열"}})
    props.update({
        "references": arr(link), "official_url": text, "question_url": text,
        "facts": arr(obj({"text": text, "url": text})),
        "entities": arr(text), "tags": arr(text), "subject_terms": arr(text), "update_triggers": arr(text),
        "glossary": arr(obj({"term": text, "meaning": text})),
        "steps": arr(text), "outline": arr(obj({"heading": text, "points": arr(text)})),
        "table": obj({"title": text, "headers": arr(text), "rows": arr(arr(text))}),
        "run": obj({"did_run": {"type": "boolean"}, "title": {"type": "string", "description": "도표 제목. 6~20자"},
                    "claim": {"type": "string", "description": "도표가 보여 주는 결과 한 문장. subject_terms 포함. 20~70자"}, "method": text,
                    "output": {"type": "string", "description": "실행 도구가 출력한 글자 그대로. 1,500자 이내"}, "unit": text,
                    "points": arr(obj({"label": text, "value": {"type": "number"}}))}),
        "related": arr(obj({"url": text, "reason": text})),
        "cover": bounded(COVER),
        "panels": arr(obj({**bounded(PANEL)["properties"], "texts": {**arr(text), "description": "그림에 들어갈 한글. 본문에서 쓰는 뜻 그대로"}})),
    })
    return obj(props)


def is_comic(weekday):
    return weekday == 1


def lane_of(weekday):
    return "curiosity_mechanism" if is_comic(weekday) else "curiosity_myth_history"


def drawings(root, day):
    """What each body picture teaches. Two articles in a row may not explain in the same order, whichever days were skipped."""
    if is_comic(dt.date.fromisoformat(day).weekday()):
        return COMIC
    last = previous_days(root, day)[:1]
    used = daily_guard._body_logic_signature(last[0]) if last else ()
    return next(d for d in DRAWINGS if (*(logic for _, logic, _ in d), "evidence") != used)


def counts(weekday):
    """List sizes shown to Claude and enforced afterwards."""
    return {"references": (3, 5), "facts": (6, 18), "entities": (2, 5), "tags": (4, 6), "subject_terms": (2, 3),
            "update_triggers": (2, 4), "glossary": (2, 4), "steps": (3, 5), "outline": (5, 6), "related": (2, 2),
            "panels": (len(COMIC if is_comic(weekday) else DRAWINGS[0]),) * 2}


def recent_entities(root, day):
    """Names used in the last three days. The rotation rule does not allow them again."""
    names = set()
    for back in range(1, 4):
        path = root / "data/days" / f"{dt.date.fromisoformat(day) - dt.timedelta(days=back)}.json"
        if path.exists():
            names |= {v.strip().casefold() for v in writer.read(path)["editorial"].get("entities", [])}
    return names


def listed(items):
    return "".join(f"- {x}\n" for x in items)


def posts_list(root):
    return "\n## 이미 있는 글(제목 주소)\n" + listed(f"{title} {url}" for url, title in public_posts(root))


def brief(root, day, rows):
    text = f"# 오늘 자료\n날짜 {day}\n\n## 후보 검색어(오늘 구글 자동완성에서 확인)\n"
    text += listed(f"{r['keyword']} ({r['topic']}{', 반응 있던 글의 후속' if r['followup'] else ''})" for r in rows)
    return text + posts_list(root) + conditions(root, day)


def conditions(root, day):
    """What the notes of this weekday must look like. Corrections need this part again, not the list of 100 posts."""
    weekday = dt.date.fromisoformat(day).weekday()
    toon = is_comic(weekday)
    text = "\n## 최근 사흘에 쓴 소재(entities에 넣지 않기)\n" + listed(sorted(recent_entities(root, day)) or ["없음"])
    text += "\n## 이 요일의 조건\n"
    if toon:
        text += listed(["네 컷 만화로 원리를 설명하는 글입니다. 본문 그림은 컷마다 하루가 나오고 말풍선이 하나 있습니다.",
                        "`texts`에는 하루의 말풍선 대사 하나만 넣습니다. 6~16자의 짧은 말입니다.",
                        "`run`은 필요할 때만 씁니다. `points`는 비워도 됩니다."])
    else:
        text += listed([ANGLE[weekday],
                        "`run`이 꼭 있어야 합니다. 코드 실행 도구로 계산하거나 실험하고, 비교한 값 3~6개를 `points`에 넣습니다. 이 값으로 도표를 그립니다. 값의 이름은 12자 안쪽입니다.",
                        "프로그램이 마지막에 `이름 값`을 한 줄에 하나씩 출력하게 하세요. `points`의 이름과 값은 그 줄과 같아야 합니다. 반올림도 프로그램에서 합니다.",
                        "`texts`에는 그림 안 물건에 붙일 한글 이름표 2~4개를 넣습니다. 이름표는 2~8자입니다."])
    text += listed(f"그림 {i}: {what}" for i, (_, _, what) in enumerate(drawings(root, day), 1))
    text += "\n## 개수\n" + listed(f"{k}: {low}개" if low == high else f"{k}: {low}~{high}개" for k, (low, high) in counts(weekday).items())
    text += listed(["steps의 한 항목은 15~120자", "glossary의 meaning은 20~110자", "related의 reason은 25~75자이고 주소는 위 목록에서 고르기",
                    "table의 title은 6~30자이고 headers는 두 칸, rows는 3~5줄",
                    "subject_terms는 keyword나 reader_question에 글자 그대로 있는 2자 이상의 물건·기능 이름",
                    "references 가운데 적어도 하나는 published_on이 있어야 함"])
    return text


def as_dict(block):
    return block if isinstance(block, dict) else block.model_dump(mode="json")


def evidence(blocks):
    """What the tools really returned: result links, opened pages and program output."""
    seen, opened, output, asked = set(), set(), [], {}
    for block in map(as_dict, blocks):
        kind, content = block.get("type"), block.get("content")
        if kind == "server_tool_use":
            asked[block.get("id")] = (block.get("input") or {}).get("url")
        elif kind == "web_search_tool_result" and isinstance(content, list):
            seen |= {row.get("url") for row in content if row.get("url")}
        elif kind == "web_fetch_tool_result" and isinstance(content, dict) and content.get("type") == "web_fetch_result":
            opened |= {u for u in (content.get("url"), asked.get(block.get("tool_use_id"))) if u}
        elif kind in ("bash_code_execution_tool_result", "code_execution_tool_result") and isinstance(content, dict):
            if content.get("return_code") == 0 and content.get("stdout"):
                output.append(content["stdout"])
    return {"seen": sorted(seen | opened), "opened": sorted(opened), "output": output}


def pages(blocks):
    """Text of the opened pages, for writing the notes again without paying for a new search."""
    text = []
    for block in map(as_dict, blocks):
        content = block.get("content")
        if block.get("type") == "web_fetch_tool_result" and isinstance(content, dict) and content.get("type") == "web_fetch_result":
            body = ((content.get("content") or {}).get("source") or {})
            text.append(f"### {content.get('url')}\n{body.get('data', '')[:12000] if body.get('type') == 'text' else ''}")
    return "\n\n".join(text)


def ask(root, day, step, *, system, content, schema, tools=(), effort="medium", max_tokens=32000, keep=None, model=writer.MODEL):
    """One structured answer. Resumes paused tool turns and records the cost of each request.

    `keep` is a file for the raw blocks, so that paid tool results survive a later failure."""
    def paid(usd, r, note):
        searches, cached = writer.price(r.usage)[1], [getattr(r.usage, f"cache_{k}_input_tokens", None) or 0 for k in ("creation", "read")]
        kept = f" 캐시 쓰기 {cached[0]} 읽기 {cached[1]}" if any(cached) else ""
        spend(root, day, step, usd, f"{r.model} 입력 {r.usage.input_tokens}{kept} 출력 {r.usage.output_tokens} 검색 {searches} {note}".strip())

    messages, blocks, extra, again, dropped = [{"role": "user", "content": content}], [], {}, not tools, False
    if tools:
        extra = {"tools": list(tools), "cache_control": {"type": "ephemeral"}}
    for _ in range(6):
        check_budget(root, day)
        try:
            r = writer.send(writer.client(), paid, model=model, max_tokens=max_tokens, system=system, messages=messages,
                            output_config={"effort": effort, "format": {"type": "json_schema", "schema": schema}}, **extra)
        except writer.Dropped:
            if dropped:
                raise
            dropped = True
            time.sleep(writer.PAUSE)
            continue
        blocks += r.content
        if keep:
            say(keep, [as_dict(b) for b in blocks])
        if r.stop_reason == "pause_turn":
            messages = [*messages, {"role": "assistant", "content": r.content}]
            if getattr(r, "container", None):
                extra["container"] = r.container.id
            continue
        try:
            return writer.parsed(r, f"NO_ANSWER {step}"), blocks
        except writer.BadForm:
            if not again:
                raise
            again = False
    raise writer.WriterError(4, f"NO_ANSWER {step}: 도구 사용이 끝나지 않았습니다.")


def tools(weekday):
    # Direct results keep every opened address checkable. Code execution is for the comparison itself.
    return [{"type": "web_search_20260318", "name": "web_search", "max_uses": 5, "allowed_callers": ["direct"],
             "user_location": {"type": "approximate", "country": "KR", "timezone": "Asia/Seoul"}},
            {"type": "web_fetch_20260318", "name": "web_fetch", "max_uses": 7, "max_content_tokens": 5000, "allowed_callers": ["direct"]},
            {"type": "code_execution_20260521", "name": "code_execution"}]


def research_problems(root, day, found, proof, rows):
    """Plain sentences that Claude can act on. An empty list means the notes can be used."""
    weekday = dt.date.fromisoformat(day).weekday()
    bad = []

    def sizes(record, limits, where=""):
        for key, (low, high, _) in limits.items():
            size = len(" ".join(record[key].split()))
            if not low <= size <= high:
                bad.append(f"{where}{key}는 {low}~{high}자여야 합니다. 지금 {size}자입니다.")

    if found["keyword"] not in {r["keyword"] for r in rows}:
        bad.append("keyword는 후보 검색어 가운데 하나를 글자 그대로 옮겨야 합니다.")
    sizes(found, BOUNDS)
    sizes(found["cover"], COVER, "cover.")
    for i, panel in enumerate(found["panels"], 1):
        sizes(panel, PANEL, f"panels {i}.")
    for key, (low, high) in counts(weekday).items():
        if not low <= len(found[key]) <= high:
            bad.append(f"{key}는 {low}~{high}개여야 합니다. 지금 {len(found[key])}개입니다.")
    policy = rules.SELECTION_EVALUATION_POLICIES[lane_of(weekday)]
    if any(not 0 < found["scores"][k] <= cap for k, cap in policy["criteria"].items()):
        bad.append("scores의 점수는 0보다 크고 항목별 만점을 넘지 않아야 합니다.")
    links = [r["url"] for r in found["references"]]
    kinds = {r["kind"] for r in found["references"]}
    unread = [u for u in links if u not in proof["opened"]]
    if unread:
        bad.append(f"references에 열어서 읽지 않은 자료가 있습니다. 빼거나 읽은 페이지로 바꾸고 facts와 official_url도 맞추세요: {', '.join(unread)}")
    if len(set(links)) != len(links) or not kinds & {"official", "documentation"} or not kinds & {"independent", "research", "reference"}:
        bad.append("references에는 서로 다른 공식 자료와 독립 자료가 각각 있어야 합니다. 바꾸면 facts도 맞추세요.")
    official = [r["url"] for r in found["references"] if r["kind"] in ("official", "documentation")]
    hosts = [evidence_host(found[k]) for k in ("official_url", "question_url")]
    if found["official_url"] not in official or None in hosts or hosts[0] == hosts[1]:
        bad.append("official_url은 references의 공식 자료 주소, question_url은 그와 다른 사이트의 주소여야 합니다.")
    if found["question_url"] not in proof["seen"]:
        bad.append("question_url은 검색이나 열람으로 실제로 본 주소여야 합니다.")
    if [f for f in found["facts"] if f["url"] not in links]:
        bad.append("facts의 url은 references에 있는 주소여야 합니다.")
    if not any(iso(r["published_on"], day) for r in found["references"]):
        bad.append("references 가운데 하나 이상에 발행일(YYYY-MM-DD)이 필요합니다.")
    if [u for u in links if not u.startswith("https://")]:
        bad.append("references의 주소는 https여야 합니다.")
    if any(len(t.strip()) < 4 for t in found["update_triggers"]) or len(set(found["update_triggers"])) != len(found["update_triggers"]):
        bad.append("update_triggers는 서로 다른 4자 이상의 말이어야 합니다.")
    terms = [compact(t) for t in found["subject_terms"]]
    corpus = compact(found["keyword"] + found["reader_question"])
    if any(len(t) < 2 or t not in corpus or t in rules.GENERIC_VISUAL_SUBJECT_TERMS for t in terms) or len(set(terms)) != len(terms):
        bad.append("subject_terms는 keyword나 reader_question에 있는 구체적인 이름이어야 합니다.")
    if not any(t in compact(found["reader_question"]) for t in terms):
        bad.append("reader_question에 subject_terms 가운데 하나가 들어가야 합니다.")
    for where, claim in [("cover", found["cover"]["claim"]), *((f"panels {i}", p["claim"]) for i, p in enumerate(found["panels"], 1))]:
        if not any(t in compact(claim) for t in terms):
            bad.append(f"{where}의 claim에 subject_terms 가운데 하나가 들어가야 합니다.")
    if len(TERM.findall(found["answer"])) and not set(TERM.findall(found["keyword"])) & set(TERM.findall(found["answer"])):
        bad.append("answer에 검색어의 낱말이 들어가야 합니다.")
    clash = recent_entities(root, day) & {e.strip().casefold() for e in found["entities"]}
    if clash:
        bad.append(f"최근 사흘에 쓴 소재라 entities에서 빼야 합니다: {', '.join(sorted(clash))}")
    posts = {url.rstrip("/") for url, _ in public_posts(root)}
    if len({r["url"].rstrip("/") for r in found["related"]} & posts) != 2 or any(not 25 <= len(r["reason"]) <= 79 for r in found["related"]):
        bad.append("related는 이미 있는 글 목록의 서로 다른 주소 두 개와 25~75자 이유여야 합니다.")
    stock = [x for r in found["related"] for x in rules.unnatural_phrases(r["reason"])]
    if stock:  # the writer cannot change these sentences later
        bad.append(f"related의 reason에서 이 말을 다른 말로 바꾸세요: {', '.join(dict.fromkeys(stock))}")
    if any(not 15 <= len(s) <= 120 for s in found["steps"]):
        bad.append("steps의 한 항목은 15~120자여야 합니다.")
    if any(not 2 <= len(g["term"]) <= 30 or not 15 <= len(g["meaning"]) <= 120 for g in found["glossary"]):
        bad.append("glossary의 term은 2~30자, meaning은 15~120자여야 합니다.")
    table = found["table"]
    if len(table["headers"]) != 2 or not 3 <= len(table["rows"]) <= 5 or any(len(r) != 2 for r in table["rows"]) or not 6 <= len(table["title"]) <= 30:
        bad.append("table은 제목 6~30자, 두 칸, 3~5줄이어야 합니다.")
    for i, panel in enumerate(found["panels"], 1):
        low, high, few, many = (6, 16, 1, 1) if is_comic(weekday) else (2, 8, 2, 4)
        if not few <= len(panel["texts"]) <= many or any(not low <= len(t) <= high or not re.search("[가-힣]", t) for t in panel["texts"]):
            bad.append(f"panels {i}의 texts는 {low}~{high}자 한글 {few}~{many}개여야 합니다.")
    labels = [set(TERM.findall(x["label"])) for x in [found["cover"], *found["panels"]]]
    if any(not a or not b or len(a & b) / min(len(a), len(b)) >= 0.75 for i, a in enumerate(labels) for b in labels[i + 1:]):
        bad.append("cover와 panels의 label이 서로 너무 비슷합니다. 장면마다 다른 말로 쓰세요.")
    run = found["run"]
    if not is_comic(weekday) or run["did_run"]:
        copied = compact(run["output"])
        if not run["did_run"] or not copied or len(run["output"]) > 1500 or not any(copied in compact(text) for text in proof["output"]):
            bad.append("run.output은 코드 실행 도구가 실제로 출력한 글자를 1,500자 안에서 이어진 그대로 옮긴 것이어야 합니다.")
    if not is_comic(weekday):
        points = run["points"]
        if (not 3 <= len(points) <= 6 or len({p["label"] for p in points}) != len(points) or any(not 1 <= len(p["label"]) <= 14 for p in points)
                or not run["unit"].strip() or len(run["method"].strip()) < 20):
            bad.append("run에는 20자 이상의 method, 단위, 서로 다른 값 3~6개가 필요합니다.")
        if not 6 <= len(run["title"]) <= 20 or not 20 <= len(run["claim"]) <= 70 or not any(t in compact(run["claim"]) for t in terms):
            bad.append("run의 title은 6~20자, claim은 subject_terms가 들어간 20~70자 문장이어야 합니다.")
        if any(p["value"] < 0 for p in points):
            bad.append("run의 points 값은 0 이상이어야 합니다.")
        lost = [p["label"] for p in points if not measured(p, run["output"])]
        if lost:
            bad.append(f"points의 이름과 값은 run.output의 같은 줄에 있어야 합니다: {', '.join(lost)}")
    return bad


def trim(root, day, found, proof):
    """Leave out what the rules do not accept, as long as enough remains. Asking Claude to delete one line costs a whole answer."""
    found = {**found}

    def keep(key, fits, same=lambda x: str(x).strip().casefold()):
        low, high = counts(dt.date.fromisoformat(day).weekday())[key]
        rows = {}
        for x in filter(fits, found[key]):
            rows.setdefault(same(x), x)
        if len(rows) >= low:
            found[key] = list(rows.values())[:high]

    before = found["references"]
    keep("references", lambda r: r["url"] in proof["opened"] and r["url"].startswith("https://"), lambda r: r["url"])
    links, kinds = {r["url"] for r in found["references"]}, {r["kind"] for r in found["references"]}
    if found["official_url"] not in links or not kinds & {"official", "documentation"} or not kinds & {"independent", "research", "reference"}:
        found["references"], links = before, {r["url"] for r in before}
    corpus, recent, posts = compact(found["keyword"] + found["reader_question"]), recent_entities(root, day), {u.rstrip("/") for u, _ in public_posts(root)}
    keep("facts", lambda f: f["url"] in links, lambda f: f["text"])
    keep("entities", lambda e: len(e.strip()) > 1 and e.strip().casefold() not in recent)
    keep("tags", lambda t: t.strip())
    keep("subject_terms", lambda t: len(compact(t)) > 1 and compact(t) in corpus and compact(t) not in rules.GENERIC_VISUAL_SUBJECT_TERMS, compact)
    keep("update_triggers", lambda t: len(t.strip()) > 3)
    keep("glossary", lambda g: 2 <= len(g["term"]) <= 30 and 15 <= len(g["meaning"]) <= 120, lambda g: g["term"])
    keep("related", lambda r: r["url"].rstrip("/") in posts and 25 <= len(r["reason"]) <= 79 and not rules.unnatural_phrases(r["reason"]),
         lambda r: r["url"].rstrip("/"))
    return found


# Fields that have to follow when this one changes, or the next check fails on them.
FOLLOW = {"subject_terms": ("reader_question", "cover", "panels", "run"), "references": ("official_url", "facts")}


def faulty(fields, bad):
    """The fields to write again: the named ones and those that depend on them.

    None when only complete notes help, because another keyword changes everything."""
    names = set()
    for text in bad:
        named = {k for k in fields if re.search(rf"(?<![A-Za-z_.]){k}(?![A-Za-z_])", text)}
        if not named or text.startswith("keyword") or "similar_primary_query" in text:
            return None
        if re.search("subject_terms(?: 가운데|가 들어간)", text):  # the terms are right, the sentence has to use one
            named.discard("subject_terms")
        names |= named.union(*(FOLLOW.get(k, ()) for k in named))
    return [k for k in fields if k in names - {"keyword", "verdict", "skip_reason"}]


def measured(point, output):
    """The program printed this name and this number on one line."""
    for line in output.splitlines():
        before, found, after = line.partition(point["label"])
        if found and any(math.isclose(float(n), point["value"], rel_tol=1e-9) for n in NUMBER.findall(f"{before} {after}".replace(",", ""))):
            return True
    return False


def iso(value, day):
    try:
        return dt.date.fromisoformat(value) <= dt.date.fromisoformat(day)
    except ValueError:
        return False


def skip(folder, reason):
    say(folder / "skipped.json", reason)
    raise writer.WriterError(0, reason)


def gather(root, day, request, schema, system):
    """The paid search. When its answer is unusable, write the notes again from the pages that were already opened.

    The cheaper model searches. Whatever it cannot finish goes to the stronger one, so a saved dollar never costs the day."""
    weekday, kept = dt.date.fromisoformat(day).weekday(), root / WORK / day / "research.blocks.json"

    def usable():
        proof = evidence(writer.read(kept)) if kept.exists() else {"opened": [], "output": []}
        return len(proof["opened"]) >= 3 and (is_comic(weekday) or proof["output"])

    for model in (writer.RESEARCH_MODEL, writer.MODEL):
        if usable():
            break
        try:
            found, blocks = ask(root, day, "조사", system=system, content=request, schema=schema, tools=tools(weekday), keep=kept, model=model)
            return found, evidence(blocks)
        except writer.WriterError as error:
            if not usable() and (model == writer.MODEL or isinstance(error, writer.Dropped)):  # an outage is the same for both
                raise
            print(f"{error} {'이미 읽은 자료로 정리만' if usable() else writer.MODEL + '로 조사를'} 다시 합니다.")
    blocks = writer.read(kept)
    found, _ = ask(root, day, "조사 정리", system=system, schema=schema,
                   content=f"{request}{notebook(evidence(blocks))}\n\n## 연 페이지의 내용\n{pages(blocks)}\n\n새로 조사하지 말고 위 자료만으로 정리합니다.")
    return found, evidence(blocks)


def notebook(proof):
    return ("\n\n## 실제로 연 페이지\n" + "\n".join(proof["opened"]) + "\n\n## 검색에서 본 주소\n" + "\n".join(proof["seen"][:60])
            + "\n\n## 실행 도구의 출력\n" + "\n".join(proof["output"])[-4000:])


def research(root, day):
    """Checked notes. Every paid answer is saved first, so a later run continues instead of buying it again."""
    folder = root / WORK / day
    if (folder / "research.json").exists():
        return writer.read(folder / "research.json")
    if (folder / "skipped.json").exists():  # the second run of the day must not pay for the same answer
        raise writer.WriterError(0, writer.read(folder / "skipped.json"))
    if (folder / "candidates.json").exists():
        rows = writer.read(folder / "candidates.json")
    else:
        rows = candidates(root, day)
        if len(rows) < 3:
            raise writer.WriterError(0, "NO_CANDIDATES 오늘 구글 자동완성에서 쓸 만한 검색어를 얻지 못했습니다. 유료 호출은 하지 않았습니다.")
        say(folder / "candidates.json", rows)
    weekday = dt.date.fromisoformat(day).weekday()
    schema, system = research_schema(weekday), (root / GUIDE).read_text(encoding="utf-8")
    request, progress = brief(root, day, rows), folder / "research.progress.json"
    if progress.exists():
        state = writer.read(progress)
    else:
        found, proof = gather(root, day, request, schema, system)
        state = {"repairs": 0, "notes": found, "proof": proof}
        say(progress, state)
    while True:
        found, proof = state["notes"], state["proof"]
        if found["verdict"] == "skip":
            return skip(folder, f"SKIPPED 알맞은 글감이 없어 쓰지 않았습니다. {found['skip_reason']}")
        found = trim(root, day, found, proof)
        bad = research_problems(root, day, found, proof, rows) or rule_problems(root, day, assemble(root, day, found)[0])
        if not bad:
            break
        if state["repairs"] >= REPAIRS:
            raise writer.WriterError(5, "RESEARCH_REJECTED " + " / ".join(bad))
        print("조사 자료를 다시 고칩니다: " + " / ".join(bad))
        fields = faulty(schema["properties"], bad)
        asked = f"# 오늘 자료\n날짜 {day}\n{posts_list(root) if 'related' in fields else ''}{conditions(root, day)}" if fields else request
        fix = (f"{asked}\n\n## 지난 조사 결과\n{json.dumps(found, ensure_ascii=False)}{notebook(proof)}"
               + "\n\n## 고칠 점\n" + "\n".join(bad) + "\n\n새로 조사하지 말고 위 자료 안에서 고칠 점만 바로잡습니다."
               + (f" 다시 적을 칸은 {', '.join(fields)}입니다. 나머지는 지난 결과가 그대로 남습니다." if fields else ""))
        last = state["repairs"] == REPAIRS - 1
        fixed, _ = ask(root, day, "조사 고치기", system=system, content=fix, model=writer.MODEL if last else writer.RESEARCH_MODEL,
                       schema=writer.obj({k: schema["properties"][k] for k in fields}) if fields else schema)
        state = {"repairs": state["repairs"] + 1, "notes": {**found, **fixed}, "proof": proof}
        say(progress, state)
    total = sum(found["scores"].values())
    if total < rules.SELECTION_EVALUATION_POLICIES[lane_of(weekday)]["threshold"]:
        return skip(folder, f"SKIPPED 스스로 매긴 글감 점수가 {total}점이라 쓰지 않았습니다.")
    say(folder / "research.json", found)
    return found


# --- 3. source file ------------------------------------------------------------------------

def previous_days(root, day):
    paths = [p for p in sorted((root / "data/days").glob("????-??-??.json"), reverse=True) if p.stem < day]
    return [writer.read(p) for p in paths[:3]]


def assemble(root, day, found):
    """Turn checked notes into the same source and proof files that the publishing checks read."""
    when = dt.date.fromisoformat(day)
    identity = resolve_draft_identity(day)
    weekday, lane = when.weekday(), lane_of(when.weekday())
    policy, profile = rules.SELECTION_EVALUATION_POLICIES[lane], rules.WEEKLY_VISUAL_PROFILES[lane]
    recent = previous_days(root, day)
    last_shape = recent[0]["editorial"].get("article_shape") if recent else ""
    used = {d["visual"]["cover"].get("render_family") for d in recent}
    family = next(f for f in haru_print.FAMILIES if f not in used)
    titles = {url.rstrip("/"): title for url, title in public_posts(root)}
    dated = sorted((r for r in found["references"] if iso(r["published_on"], day)), key=lambda r: r["url"] != found["official_url"])[0]
    official = [r["url"] for r in found["references"] if r["kind"] in ("official", "documentation")]
    run = found["run"]
    executed = run["did_run"]
    steps, table = found["steps"], found["table"]
    visual, images = pictures.briefs(day, found, identity, profile, drawings(root, day), family)
    keys = [k for k in images if k != "cover"]
    captions = {k: images[k]["teaching_claim"] for k in keys}

    def picture(key):
        block = {"t": "visual", "image": key, "caption": captions[key]}
        if is_comic(weekday):
            i = int(key[-1])
            block.update(toon_panel=i, dialogue=[{"speaker": "하루", "text": t} for t in found["panels"][i - 1]["texts"]])
        return block

    # A factual draft for the writer. Claude replaces every sentence of it.
    blocks, waiting = [], list(keys)
    for n, part in enumerate(found["outline"]):
        blocks.append({"t": "h", "text": part["heading"]})
        blocks += [{"t": "p", "text": p} for p in part["points"]]
        if n == 1:
            blocks.append({"t": "table", "caption": table["title"], "headers": table["headers"], "rows": table["rows"],
                           "reusable": True, "reuse_label": table["title"]})
        if n == 2:
            blocks.append({"t": "ul", "items": steps})
        if waiting:
            blocks.append(picture(waiting.pop(0)))
    blocks += [picture(k) for k in waiting]
    question = found["reader_question"]
    source = {
        "schema_version": 3, "format": "lead-story-v1", "draft_id": day, "publish_date": day,
        "date_label": f"{when.year}. {when.month}. {when.day}", "weekday": "월화수목금토일"[weekday],
        "content_type": identity.content_type, "content_label": identity.content_label, "category": category_for_identity(identity),
        "publication_mode": publication_mode_for_identity(identity), "scheduled_at": regular_schedule_for_identity(identity),
        "primary_query": found["keyword"], "tags": tags(found), "visual": visual,
        "editorial": {
            "headline": f"{found['keyword']}, 확인할 기준", "meta_description": found["answer"],
            "opening": found["answer"], "bridge": found["contribution"], "story_heading": found["outline"][0]["heading"], "closing": found["action"],
            **{k: found[k] for k in ("action", "audience_problem", "reader_takeaway", "why_now", "topic_key", "reader_question", "entities", "market_group")},
            "coverage": COVERAGE, "article_shape": next(s for s in SHAPES if s != last_shape), "weekly_lane": lane,
            "selection_evaluation": {
                "policy": policy["policy"], "criteria": found["scores"], "total": sum(found["scores"].values()), "threshold": policy["threshold"],
                "hard_gates": {k: True for k in policy["hard_gates"]}, "decision": "selected", "rejected_reasons": []},
            "reader_hook": {"scene": found["answer"], "stakes": found["stakes"], "payoff": found["reader_takeaway"], "open_question": question},
            "reader_path": {"reader_level": "general", "entry_heading": found["outline"][0]["heading"], "immediate_answer": found["answer"],
                            "action_steps": steps, "completion_check": found["success"], "advanced_heading": found["outline"][-1]["heading"]},
            "revisit": {"quick_answer": found["answer"], "reuse_case": found["reader_takeaway"], "failure_case": found["fallback"],
                        "artifact_type": "decision_matrix", "update_triggers": found["update_triggers"]},
            "search_intent": {"query": found["keyword"], "reader_need": found["audience_problem"], "answer_format": f"{table['title']}와 따라 할 순서"},
            "original_value": {"durable_question": question, "source_gap": found["source_gap"], "contribution": found["contribution"],
                               "proof_method": "measured_comparison" if executed else "source_triangulation",
                               "reader_outcome": found["reader_takeaway"], "limits": found["limits"]},
            "value_review": {"primary_reader": found["audience_problem"], "reader_question": question, "source_gap": found["source_gap"],
                             "selection_reason": "오늘 구글 자동완성에서 확인한 검색어이고, 공식 자료와 독립 자료를 직접 열어 대조했다.",
                             "contributions": [{"basis": "observed" if executed else "documented", "excerpt": found["after"],
                                                "limit_excerpt": found["limits"], "source_urls": official,
                                                **({"observation_record": run["output"].strip()[:1500]} if executed else {})}]},
            "search_demand": {"basis": "external", "checked_on": day, "question": question, "question_url": found["question_url"],
                              "official_url": found["official_url"], "existing_page_urls": [], "intent_gap": found["source_gap"]},
        },
        "reader_access": {"quick_summary": [found["answer"], found["contribution"], found["limits"]], "glossary": found["glossary"]},
        "generation": {"provider": "claude-research", "model": writer.MODEL, "revision": 7, "workflow": WORKFLOW, "image_policy": "webp-v2",
                       "image_provider": "mixed" if any(i["origin"] != "imagegen" for i in images.values()) else pictures.PROVIDER},
        "images": images,
        "related_posts": [{"title": titles[r["url"].rstrip("/")], "url": r["url"].rstrip("/"), "reason": r["reason"], "role": role}
                          for r, role in zip(found["related"], ("foundation", "next_step"))],
        "news": [{"title_kr": f"{found['keyword']}, 확인할 기준", "blurb_kr": found["input"], "source": dated["publisher"] or dated["title"],
                  "url": dated["url"], "published_at": f"{dated['published_on']}T00:00:00+00:00",
                  "references": [{k: r[k] for k in ("kind", "title", "url", "publisher") if r[k]} for r in found["references"]], "content": blocks}],
    }
    proof = {"draft_id": day, "track": google.track(when), "keyword": found["keyword"], "deliverable": table["title"],
             **{k: found[k] for k in ("input", "variable", "before", "after", "limits", "success", "fallback")},
             "decision": found["answer"], "reader_check": found["action"], "steps": steps[:2],
             "facts": found["facts"], "source_dates": {r["url"]: r["published_on"] for r in found["references"]}}
    if executed:
        proof.update(environment="클로드 코드 실행 도구(리눅스 컨테이너)", command=run["method"], output=run["output"])
    return source, proof


def tags(found):
    rows = [found["keyword"], *found["entities"], *found["tags"]]
    unique = {t.casefold(): t for t in (" ".join(t.lstrip("#").split()) for t in reversed(rows))}
    return [t for t in reversed(unique.values()) if 2 <= len(t) <= 30 and t.casefold() not in rules.GENERIC_TAGS][:8]


# Reasons that disappear once Claude rewrites the prose, so the notes may still show them.
PROSE = {*writer.HINTS, *writer.MEASURED, "quality_generation", "quality_style", "quality_value_review", "quality_reader_hook"}
# What Claude can change when a house rule still fails.
ADVICE = {
    "quality_editorial": "audience_problem, reader_takeaway, why_now를 정해진 길이로 쓰고 entities는 서로 다른 2자 이상의 이름으로 적으세요.",
    "quality_tags": "tags에 서로 다른 구체적인 말을 더 넣으세요. 'IT', '꿀팁'처럼 넓은 말은 세지 않습니다.",
    "quality_search_metadata": "entities와 tags에 검색어와 같은 낱말이 들어간 말을 넣으세요.",
    "quality_reference_mix": "references에 서로 다른 공식 자료와 독립 자료가 3개 이상 필요합니다. 바꾸면 facts도 맞추세요.",
    "quality_source_freshness": "references의 published_on은 발행일보다 늦을 수 없습니다.",
    "quality_weekly_visual": "cover와 panels의 claim, 그리고 subject_terms에 검색어의 구체적인 이름을 넣으세요.",
    "quality_visual_roles": "cover와 panels의 label을 서로 다른 낱말로 쓰세요.",
    "quality_visual_variety": "cover의 composition_type을 물건 하나가 크게 보이는 구도로 바꾸세요. 표, 카드, 흐름도 구도는 쓰지 않습니다.",
    "quality_reader_access": "glossary에 이 글의 핵심 용어를 넣고, reader_takeaway와 answer에 검색어를 넣으세요.",
    "same_topic_key": "이미 쓴 topic_key입니다. 이 글만의 질문이 드러나는 이름으로 바꾸세요.",
    "similar_primary_query": "이미 쓴 검색어와 겹칩니다. 같은 조사 자료로 답할 수 있는 다른 후보 검색어를 고르세요. 없으면 verdict를 skip으로 하세요.",
    "recent_entity": "최근 사흘에 쓴 소재가 entities에 있습니다. 더 구체적인 이름으로 바꾸세요.",
    "same_cover_style_signature": "이번 주에 쓴 대표 그림과 분위기, 구도, 색이 모두 같습니다. cover의 composition_type과 palette_family를 다른 것으로 바꾸세요.",
    "same_url": "최근 글의 대표 출처와 같은 주소입니다. references에서 그 자료를 빼고 facts도 맞추거나, 날짜를 확인한 다른 자료의 published_on을 적으세요.",
}


def rule_problems(root, day, source):
    """House rules that rewriting the prose cannot fix, as sentences for Claude."""
    codes = [r for r in rules.source_authoring_reasons(source, resolve_draft_identity(day, source)) if r not in PROSE]
    near = daily_guard.find_recent_draft_duplicates(day, source, root=root)
    year = [t for t in daily_guard.find_recent_draft_duplicates(day, source, root=root, window_days=365)
            if t["reason"] in ("same_topic_key", "similar_primary_query")]
    codes += [t["reason"] for t in [*near, *year] if t["reason"] != "similar_title"]  # the title is still a placeholder
    codes = list(dict.fromkeys(codes))
    if set(codes) - set(ADVICE):  # not something that Claude's notes can change, so do not pay for corrections
        raise writer.WriterError(5, "NOTES_REJECTED " + " / ".join(codes))
    return [f"{ADVICE[c]} ({c})" for c in codes]


def save_draft(root, day, found):
    """Stop before the second paid call when a rule fails that rewriting cannot fix."""
    source, proof = assemble(root, day, found)
    identity = resolve_draft_identity(day, source)
    fixed = rule_problems(root, day, source)
    if fixed:
        raise writer.WriterError(5, "NOTES_REJECTED " + " / ".join(fixed))
    writer.save(root / identity.source, source)
    writer.save(root / ".local-drafts/life-proof" / f"{day}.json", proof)


# --- 4. run --------------------------------------------------------------------------------

def written(root, day):
    path = root / "data/days" / f"{day}.json"
    return path.exists() and writer.read(path)["generation"].get("provider") == writer.PROVIDER


def compose(root, day, step, note=""):
    stopped, left = root / WORK / day / "멈춘-원고.md", root / writer.OUT / f"{day}.rejected.json"
    stopped.unlink(missing_ok=True)
    try:
        writer.run(root, day, note, strict=True, guard=lambda: check_budget(root, day),
                   paid=lambda usd, detail: spend(root, day, step, usd, detail))
    except writer.WriterError as error:
        if not note and left.exists():  # kept with the run, so that a person can read what stopped
            stopped.parent.mkdir(parents=True, exist_ok=True)
            stopped.write_text(f"{error}\n\n{writer.readable(writer.read(left))}", encoding="utf-8")
        raise


def still_open(state, copy):
    """Points for the person who publishes. A wrong fact counts as corrected only when its words are gone."""
    text = compact(copy)
    return [r for r in state["problems"] if r["level"] == "check" or (r["level"] == "flow" and not state["fixed"])
            or (r["level"] == "fix" and compact(r["quote"]) in text)]


def short_of_money(root, day):
    if total_cost(root, day) < MAX_USD - PICTURES_USD:
        return False
    print("그림에 쓸 금액을 남기려고 사실 검토나 고쳐 쓰기를 건너뜁니다.")
    return True


def second_reading(root, day):
    """Compare the finished copy with the evidence once, and let the writer correct it once.

    The draft has already passed its checks, so nothing that goes wrong here may cost it.
    Returns the points that are still open, or None when nobody has compared the copy."""
    folder = root / WORK / day
    kept, packed, last = folder / "review.json", root / writer.OUT / f"{day}.pack.md", root / writer.OUT / f"{day}.json"
    copy = writer.readable(writer.read(last)) if last.exists() else ""
    if kept.exists():  # paid for once
        return still_open(writer.read(kept), copy)
    if not packed.exists() or not copy or short_of_money(root, day):
        return None
    blocks = folder / "research.blocks.json"
    row = writer.obj({"level": {"type": "string", "enum": ["fix", "flow", "check"]}, "quote": writer.TEXT, "why": writer.TEXT, "how": writer.TEXT})
    try:
        found, _ = ask(root, day, "사실 검토", system=(root / REVIEW).read_text(encoding="utf-8"), schema=writer.obj({"problems": writer.arr(row)}),
                       content=f"{packed.read_text(encoding='utf-8')}\n\n# 연 페이지의 내용\n{pages(writer.read(blocks)) if blocks.exists() else '없음'}\n\n# 원고\n{copy}")
    except Exception as error:
        print(f"사실 검토를 하지 못해 원고를 그대로 씁니다. {error if isinstance(error, writer.WriterError) else type(error).__name__}")
        return None
    rows = [r for r in found["problems"] if compact(r["quote"]) and compact(r["quote"]) in compact(copy)][:8]
    state, wrong = {"problems": rows, "fixed": False}, [r for r in rows if r["level"] != "check"]
    say(kept, state)
    if wrong and not short_of_money(root, day):
        try:
            compose(root, day, "고쳐 쓰기", "\n".join(f"- “{r['quote']}” {r['why']} {r['how']}" for r in wrong))
        except Exception as error:
            print(f"검토에서 나온 곳을 고치지 못해 확인할 곳으로 남깁니다. {error if isinstance(error, writer.WriterError) else type(error).__name__}")
        after = writer.readable(writer.read(last))
        state["fixed"], copy = after != copy, after
        say(kept, state)
    return still_open(state, copy)


def kept_tags(day, source, copy):
    """A tag promises that the article explains it. Leave out the ones that the finished copy never mentions."""
    text = compact(copy).casefold()
    kept = [t for t in source["tags"] if t == source["primary_query"] or all(w.casefold() in text for w in TERM.findall(t))]
    identity = resolve_draft_identity(day)
    # The publishing check wants five, and two of them have to name the subject. Never lose a paid draft over a tag.
    fits = len(kept) >= 5 and not rules._search_metadata_reasons({**source, "tags": kept}, identity)
    return kept if fits else source["tags"]


def write(root, day):
    if not written(root, day):
        save_draft(root, day, research(root, day))
        compose(root, day, "집필")
    rows = second_reading(root, day)
    answer, path = writer.read(root / writer.OUT / f"{day}.json"), root / "data/days" / f"{day}.json"
    source = writer.read(path)
    unread = ["이 원고는 조사 자료와 다시 대조하지 못했습니다. 숫자, 메뉴 이름, 조건을 참고 자료와 한 번 맞춰 보세요."] if rows is None else []
    source["editor_notes"] = [*unread, *(f"“{r['quote']}” {r['why']} {r['how']}" for r in rows or []), *answer["needs"]][:10]
    source["tags"] = kept_tags(day, source, writer.readable(answer))
    writer.save(path, source)
    (root / WORK / day).mkdir(parents=True, exist_ok=True)
    (root / WORK / day / "원고.md").write_text(writer.readable(answer), encoding="utf-8")


def finish(root, day):
    """Build the pages people copy from, then run the same gate as every other draft."""
    path = root / "data/days" / f"{day}.json"
    source = writer.read(path)
    if any(not (root / i["path"]).exists() for i in source["images"].values()):
        raise writer.WriterError(5, "IMAGES_MISSING 그림이 아직 없습니다.")
    from .optimize_images import optimize_draft_images
    optimize_draft_images(day, root=root)
    source = writer.read(path)
    pictures.sign_cover(source)
    writer.save(path, source)
    for module, *args in (("export_tistory", "--day", day), ("old_pages", "--day", day), ("build_copy_page",)):
        subprocess.run([sys.executable, "-m", f"blog_pipeline.publishing.{module}", *args], cwd=root, check=True, stdout=subprocess.DEVNULL)
    state = daily_guard.inspect_draft_state(day, root=root)
    if state["status"] != "COMPLETE":
        raise writer.WriterError(5, f"GUARD {state['status']} {' / '.join(state['reasons'])}")
    scenes.add(root, source)


def restart(root, day, scope):
    """Set earlier work aside and keep the cost record. `pictures` keeps the text, `all` starts over."""
    folder = root / WORK / day
    aside = folder / f"previous-{len(list(folder.glob('previous-*'))) + 1}"
    aside.mkdir(parents=True)
    for path in list(folder.iterdir()):
        drawing = path.suffix == ".png" or path.name == "pictures.json"
        if path.name != "cost.json" and not path.name.startswith("previous-") and (scope == "all" or drawing):
            path.rename(aside / path.name)
    source, assets = root / "data/days" / f"{day}.json", root / "docs/tistory/assets" / day
    if scope == "all":
        for path in (source, assets):
            if path.exists():
                path.rename(aside / path.name)


def run(root, day, again=None):
    if dt.date.fromisoformat(day).weekday() > 4:
        raise writer.WriterError(0, "NOT_TODAY 평일 글만 만듭니다.")
    if (root / "docs/tistory" / f"{day}.json").exists():
        raise writer.WriterError(0, f"EXISTS {day} 원고가 이미 있습니다.")
    path = root / "data/days" / f"{day}.json"
    if path.exists() and writer.read(path)["generation"].get("workflow") != WORKFLOW:
        raise writer.WriterError(0, f"EXISTS {day} 원고를 다른 작업이 쓰고 있어 건드리지 않았습니다.")
    started = (root / WORK / day / "candidates.json").exists()
    if day != today() and (again == "all" or not started):  # the search evidence carries the publishing day
        raise writer.WriterError(0, f"NOT_TODAY 검색어를 그날 확인해야 해서 새 글은 발행일 당일에만 시작합니다. 오늘은 {today()}입니다.")
    if again:
        restart(root, day, again)
    write(root, day)
    print(f"TEXT_READY {day}")
    if not pictures.key():
        raise writer.WriterError(0, "TEXT_ONLY OPENAI_API_KEY가 없어 글과 그림 지시문까지만 만들었습니다.")
    pictures.draw(root, day, ask, spend, lambda: check_budget(root, day))
    finish(root, day)
    print(f"READY {day}")


HELP = (  # the first match says what a person can do
    (r"^API_ERROR.*(credit|billing|usage limit)", "Claude 잔액이나 사용 한도 문제입니다. Claude Console의 Billing에서 잔액과 한도를 확인하세요."),
    (r"^OPENAI_ERROR.*(quota|billing)", "OpenAI 잔액이나 사용 한도 문제입니다. OpenAI의 Billing과 Limits를 확인하세요."),
    (r"KEY_|^API_ERROR 40[13]", "API 키 문제입니다. GitHub Secrets의 키와 권한을 확인하세요."),
    (r"^(API_ERROR|OPENAI_ERROR|OPENAI_LOST)", "상대 서버나 연결 문제입니다. 다음 예약이 이어서 합니다. 아침까지 글이 없으면 Run workflow에서 mode를 run, again을 continue로 실행하세요."),
    (r"^(SKIPPED|NO_CANDIDATES)", "고장이 아닙니다. 쓸 만한 글감이 없어 오늘은 쉽니다."),
    (r"", "오류 이름별 뜻은 agent/CLOUD_DRAFT.md의 '멈췄을 때'에 있습니다."),
)


def keep_reason(root, day, reason):
    """Why the last run stopped, for the run page. An empty reason clears it."""
    path = root / WORK / day / "stopped.json"
    if reason:
        say(path, reason)
    else:
        path.unlink(missing_ok=True)


def summary(root, day):
    """Markdown for the GitHub run page. No keys, no private numbers."""
    folder, lines = root / WORK / day, [f"## {day} 글 준비"]
    if (folder / "stopped.json").exists():
        reason = " ".join(writer.read(folder / "stopped.json").split())
        lines += [f"- 멈춘 이유: {reason}", f"  - {next(text for pattern, text in HELP if re.search(pattern, reason))}"]
    path = root / "data/days" / f"{day}.json"
    if path.exists():
        d = writer.read(path)
        lines += [f"- 제목: {d['editorial']['headline']}", f"- 검색어: {d['primary_query']}"]
        if d.get("editor_notes"):
            lines += ["- 올리기 전에 볼 곳", *(f"  - {note}" for note in d["editor_notes"])]
    last = root / writer.OUT / f"{day}.json"
    if (folder / "멈춘-원고.md").exists():
        lines += ["- 본문이 검사에서 멈췄습니다. Run workflow에서 mode를 run, again을 continue로 두면 이 원고부터 이어서 고칩니다.",
                  f"  - {(folder / '멈춘-원고.md').read_text(encoding='utf-8').splitlines()[0]}"]
    if (folder / "review.json").exists() and last.exists():
        state = writer.read(folder / "review.json")
        wrong = [r for r in state["problems"] if r["level"] != "check"]
        left = [r for r in still_open(state, writer.readable(writer.read(last))) if r["level"] != "check"]
        lines.append(f"- 사실 검토: 고칠 곳 {len(wrong)}개" + (f", 고침 {len(wrong) - len(left)}개, 남음 {len(left)}개" if wrong else ""))
    elif path.exists():
        lines.append("- 사실 검토: 하지 못함")
    if (folder / "cost.json").exists():
        steps = {}
        for r in writer.read(folder / "cost.json"):
            steps[r["step"]] = steps.get(r["step"], 0) + r["usd"]
        openai = steps.get("그림", 0)
        lines += [f"- 쓴 금액(계산값): 약 ${total_cost(root, day):.2f} (Claude ${sum(steps.values()) - openai:.2f}, OpenAI 그림 ${openai:.2f})"] + [f"  - {k}: ${v:.2f}" for k, v in steps.items()]
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["plan", "check", "run", "finish", "summary"])
    parser.add_argument("--day", default=today())
    parser.add_argument("--again", choices=["pictures", "all"], help="run: set earlier work aside and pay for it again")
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args(argv)
    try:
        dt.date.fromisoformat(args.day)
        if args.command == "plan":
            for row in candidates(args.root, args.day):
                print(f"{row['keyword']} · {row['topic']}{' · 후속' if row['followup'] else ''}")
        elif args.command == "check":
            code = writer.main(["key-check"])
            print("OPENAI " + pictures.check())
            return code or (0 if pictures.key() else 3)
        elif args.command == "summary":
            print(summary(args.root, args.day))
        elif args.command == "run":
            try:
                run(args.root, args.day, args.again)
                keep_reason(args.root, args.day, "")
            except Exception as error:
                if not str(error).startswith(("EXISTS", "NOT_TODAY")):
                    keep_reason(args.root, args.day, str(error) if isinstance(error, writer.WriterError) else f"프로그램 오류 {type(error).__name__}")
                raise
        else:
            finish(args.root, args.day)
    except writer.WriterError as error:
        print(error, file=sys.stderr if error.code else sys.stdout)
        return error.code
    return 0


if __name__ == "__main__":
    sys.exit(main())
