"""Reader decisions for newly selected stories and checks on rendered copy."""
from datetime import date
from html.parser import HTMLParser
import re
from urllib.parse import urlsplit

from .editorial_format import story_heading
from .public_article import VOID
from .voice import voice_notes


# The prompts guide investigation. They are not headings or boilerplate for the article.
ANGLES = {
    "practical": "같은 조건에서 선택이 바뀌는 경계를 찾는다. 가정한 비용·시간과 실제 기록을 구분하고 독자의 값으로 바꾸는 법을 보여 준다.",
    "experiment": "원본을 남기고 한 조건만 바꾼다. 같은 단위로 두 결과를 보여 주고, 이득을 상쇄하는 손실과 원래대로 되돌리는 법을 확인한다.",
    "skills": "스킬이 필요한 요청과 필요 없는 요청을 함께 본다. 누락·오호출과 실제 작업 성공을 따로 채점한다.",
    "models": "같은 과제·도구·예산에서 검증된 성공 수와 실패 비용을 함께 본다. 성공이 0이면 성공당 비용을 계산하지 않는다.",
    "workflows": "같은 변경을 단독 작업과 역할 분리로 비교한다. 인계 누락, 재작업, 사람이 검토할 지점을 찾는다.",
    "evals": "같은 과제의 시도 횟수와 채점 규칙을 밝힌다. 한 번이라도 성공한 과제와 매번 통과한 과제를 구분한다.",
}


LIFE_QUESTIONS = (
    "기준을 조금 넘거나 모자라면 최종 지출이 어떻게 달라질까? 한 번 드는 비용과 매달 드는 비용을 분리한다.",
    "독자가 지금 눈앞에서 확인할 수 있는 신호는 무엇인가? 같은 현상이라도 원인이 다른 경우를 짚는다.",
    "설정을 바꾸기 전과 후에 무엇을 재면 될까? 크기·시간이 줄면서 품질이나 기능을 잃지 않았는지 본다.",
    "흔히 듣는 조언이 맞을 때와 손해를 볼 때를 가르는 조건은 무엇인가? 확인할 항목과 예외를 짝짓는다.",
)


def story_prompt(market):
    """Vary the route into the evidence. Do not supply sentences to paste."""
    if market["track"] == "experiment":
        return "독자가 하던 일과 막힌 조건을 먼저 쓴다. 첫 행동을 알려 주고 같은 조건의 결과를 한 화면에서 비교한다. 한계를 만났을 때 바꿀 변수를 직접 시험한다."
    if market["track"] == "it":
        if market["evidence_mode"] == "research":
            return "연구의 지표와 개발자의 실제 판단이 갈리는 과제를 연다. 원문의 조건을 보여 주고 팀에서 확인할 반례로 끝낸다."
        return "로그에는 성공으로 남았지만 결과가 달랐던 사례 등 실제 과제로 시작한다. 재현 과정과 다음 실행의 판정법을 연결한다."
    return "독자가 멈춘 화면에서 바로 취할 행동을 먼저 짚고, 조건 하나가 바뀌면 선택이 달라지는 사례를 이어 간다."


def writing_brief(item):
    market = item["market"]
    evidence = item["external_demand"]
    angle = market.get("agent_field") if market["track"] == "it" else market["track"]
    brief = dict(question=evidence["question"], missing_answer=market["gap"],
                 comparison=market["comparison"], verify=market["test_plan"],
                 reader_tool=market["reader_result"], angle=ANGLES[angle], story_prompt=story_prompt(market),
                 official_url=evidence["official_url"])
    brief["author_voice"] = (
        "editorial.opening에 독자가 막힌 상황과 첫 판단(글의 첫 문장이며 검색 설명에도 보인다), "
        "bridge에 왜 이 근거를 골랐는지 쓴다. 인사말은 넣지 않고 답에서 이유로 바로 이어 간다. 첫 판단은 독자가 바로 고를 수 있는 선택지나 한 줄의 질문으로 보여 줘도 된다. 해요체와 합니다체를 섞어 옆에서 설명하듯 쓴다. "
        "직전 두 글의 진행 순서와 결말을 비교한다. 형식적인 장면 전환과 안내 멘트를 덜고, 생활 글은 손에 든 물건과 금액을, 개발 글은 실제 입력과 예상 결과를 먼저 보여 준다. "
        + ("연구진의 관찰과 개발자로서 권할 검증을 구별한다. 직접 사용한 경험을 꾸미지 않는다."
           if market.get("evidence_mode") == "research" else
           "직접 해 본 일은 기록이 있는 범위에서만 1인칭으로 설명한다. 가정한 상황은 예시로 밝힌다.")
    )
    brief["competition"] = [{"url": row["url"], "finding": row["finding"]}
                            for row in market["google_serp"]["results"] if row.get("finding")]
    brief["story_plan"] = {
        "references": "읽은 글 두 편마다 url, purpose(독자가 해결할 일), flow(장면·근거·행동 순서), adapt(우리 자료에 적용할 구조)를 기록한다.",
        "outline": "독자가 던질 질문과 답이 보이는 지점을 정한다. 결과부터 보여 주거나, 두 선택을 맞붙이거나, 대화 한 줄에서 시작한다. 매번 같은 순서를 강제하지 않는다.",
        "evidence": "완성 후 첫 비교나 증거의 본문 문구를 인용한다. 이미지 설명이나 표도 가능하다.",
        "layout": "모바일에서 증거와 설명을 같이 읽을 수 있는지, 비교할 대상의 순서·배율·단위가 맞는지 확인한다.",
    }
    if "reader_case" in market and "counter_search" in market:
        brief.update(reader_case=market["reader_case"], counter_search=market["counter_search"],
                     handoff="독자가 수행할 두 단계, 성공 판정, 실패 시 대안과 약속한 결과물을 본문에 넣으세요.")
    brief["lab_notes"] = {
        "reader_action": "처음 막힌 상황에서 바로 확인할 한 곳을 짚고, 조건을 바꾸면 결론이 뒤집히는 사례를 보여 주세요.",
        "reuse": "글 밖에서도 다시 쓸 자료에 입력·절차·기대 결과·실패 시 대안을 함께 남기세요. 개인정보는 가상 값으로 바꾸세요.",
        "proof": "공식 자료와 직접 관찰한 결과, 가상 예시를 구분하고 버전·단위·조건을 결과 바로 곁에 붙이세요.",
        "next": market.get("followup_question") or "자연스럽게 이어질 별도 과제가 있는지 확인하세요.",
    }
    brief["click_reason"] = market["google_serp"]["click_reason"]
    if market["track"] == "it":
        brief.update({key: market[key] for key in (
            "developer_task", "metric", "controls", "failure_case", "study_url", "evidence_mode")})
        brief["editor_question"] = (
            "원논문에 실제로 나온 결과와 우리 팀에 적용하자는 제안을 독자가 구분할 수 있나?"
            if market["evidence_mode"] == "research" else
            "같은 입력으로 다시 실행해도 비교할 수 있나? 실패한 시도와 복구에 쓴 시간도 확인한다.")
    else:
        brief["editor_question"] = LIFE_QUESTIONS[date.fromisoformat(evidence["checked_on"]).weekday()]
    return brief


def compact(text):
    # Preserve a boundary between adjacent values (including neighboring table cells).
    return re.sub(r"(?<=\d)(\s+)(?=\d)|\s+", lambda m: " " if m[1] else "", text)


def excerpt_pattern(quote):
    """Do not cite 100 KB from 1100 KB, 1,100 KB, 0.100 KB or −100 KB."""
    left = r"(?<![\d+−-])(?<!\d[.,])" if quote[:1].isdigit() else ""
    right = r"(?!\d|[.,]\d)" if quote[-1:].isdigit() else ""
    return re.compile(left + re.escape(quote) + right)


def editing_notes(source, market=None):
    """Non-blocking prompts for the editor. Do not impose a fixed voice or length."""
    editorial = source["editorial"]
    opening = editorial.get("opening") or ""
    headline = editorial.get("headline") or ""
    notes = voice_notes(source)
    if headline and compact(opening).startswith(compact(headline)):
        notes.append("첫 문장이 제목을 반복합니다. 답이나 선택 조건부터 시작해 보세요.")
    parts = [editorial.get("greeting", ""), opening, editorial.get("bridge", ""),
             editorial.get("closing", "")]
    if (editorial.get("action") or "") not in parts[-1]:  # an action inside the closing is printed once
        parts.append(editorial["action"])
    seen = set()
    for part in parts:
        for sentence in re.split(r"(?<=[.!?。！？])\s+", part or ""):
            key = compact(sentence).rstrip(".!?。！？")
            if len(key) >= 14 and key in seen:
                notes.append(f"도입과 마무리에서 같은 문장이 반복됩니다. 예외나 다음 행동으로 바꿀지 검토하세요. ‘{sentence[:45]}’")
            seen.add(key)
    if any(len(compact(s)) > 65 for s in re.split(r"(?<=[.!?。！？])\s+", opening)):
        notes.append("첫 문단에 긴 문장이 있습니다. 선택과 이유를 모바일에서 한 호흡씩 읽을 수 있게 나눠 보세요.")
    scene = story_heading(source)
    if scene:
        if editorial.get("greeting") and re.match(r"안녕|반갑습니다", opening):
            notes.append("인사가 겹칩니다. opening은 바로 독자의 상황으로 이어 주세요.")
        if re.search(r"(?:기껏|애써|굳이).{1,65}(?:골랐|택했|선택했|버렸)", opening):
            notes.append("작성자의 선택만으로 시작합니다. 독자가 무슨 일을 하다 어떤 조건에 막혔는지 인사 다음 문장만 읽고 알 수 있는지 확인하세요.")
        if len(re.findall(r"\d+(?:[.,]\d+)*", opening)) >= 4:
            notes.append("도입에 숫자가 몰렸습니다. 선택을 바꾸는 값만 남기고 나머지 설정과 측정값은 비교 장면으로 옮기세요.")
        if compact(scene).rstrip("?!。") in {compact(headline).rstrip("?!。"), compact(opening).rstrip("?!。")}:
            notes.append("첫 소제목이 제목이나 도입과 겹칩니다. 독자가 다음에 볼 구체적인 단서를 짚어 주세요.")
    if market:
        promise = compact(headline + market["reader_result"])
        blocks = [block for article in source.get("news", []) for block in article.get("content", [])]
        if re.search(r"비교표|계산표|결과표|판정표|평가표|판별표|조건표", promise):
            if not any(b.get("t") == "table" and b.get("headers") and b.get("rows") for b in blocks):
                notes.append("비교에 쓸 표를 약속했습니다. 값과 단위를 복사할 수 있는 표를 넣거나 실제 제공하는 자료에 맞게 약속을 바꾸세요.")
        if re.search(r"예제코드|실행코드|코드예제|테스트스크립트", promise):
            if not any(b.get("t") == "code" and (b.get("text") or "").strip() for b in blocks):
                notes.append("실행 예제를 약속했습니다. 복사할 코드와 예상 출력을 확인하세요.")
        case = market.get("reader_case") or {}
        if case.get("format") == "code" and not any(
                b.get("t") == "code" and (b.get("text") or "").strip() for b in blocks):
            notes.append("재사용할 코드가 빠졌습니다. 예제 입력과 정상·실패 결과를 확인하세요.")
        if blocks and market.get("track") == "experiment" and not any(
                b.get("t") in {"table", "visual", "code"} for b in blocks[:max(4, len(blocks)//3)]):
            notes.append("처음 3분의 1 안에 직접 비교할 증거가 없습니다. 같은 입력의 전후 화면을 먼저 보여 주세요.")
        if market.get("track") == "it" and market.get("evidence_mode") == "research":
            prose = " ".join(filter(None, parts + [b.get("text") for b in blocks if b.get("t") == "p"]))
            if re.search(r"직접\s*(?:돌려|실행|실험|측정|테스트)|(?:제가|저는)\s*(?:돌린|실행한|측정한|돌려|실험해|측정해|써\s*봤)", prose):
                notes.append("연구 해설입니다. 누가 측정했는지 밝히고 연구 결과와 독자에게 제안하는 실험을 구분하세요.")
    return notes


class ReaderCopy(HTMLParser):
    """Extract evidence from the export template, keeping separate blocks separate."""

    def __init__(self, html):
        super().__init__()
        self.stack = []
        self.blocks = []
        self.intro = []
        self.lead = []
        self.has_lead = False
        self.links = set()
        self.actions = {}
        self.formats = {"table": set(), "steps": set(), "code": set()}
        self.body = {}
        self.feed(html)
        self.close()
        self.blocks = [compact(block) for block in self.blocks if block.strip()]

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = (attrs.get("class") or "").split()
        role = self.stack[-1][1] if self.stack else "body"
        if (tag in {"script", "style", "template", "noscript", "svg"} or "hidden" in attrs
                or attrs.get("aria-hidden") == "true"
                or re.search(r"(?:display:none|visibility:hidden)", compact(attrs.get("style") or "").lower())
                or "digest-related-posts" in classes):
            role = "ignore"
        elif role == "body":
            if "digest-project-aid" in classes:
                role = "summary"
            elif "digest-references" in classes:
                role = "references"
            elif tag == "p" and ("digest-greeting" in classes or "digest-bridge" in classes):
                role = "greeting" if "digest-greeting" in classes else "bridge"
                self.intro.append((role, []))
            elif tag == "p" and "digest-lead" in classes and not self.has_lead:
                self.intro.append(("lead", self.lead))
                role = "lead"
                self.has_lead = True
        if tag not in VOID:
            self.stack.append((tag, role, attrs.get("href") if tag == "a" else None))
        if tag in {"td", "th"} and self.blocks:
            self.blocks[-1] += " "
        if tag in {"p", "li", "h2", "h3", "h4", "tr", "pre", "section", "br", "blockquote", "figure"}:
            self.blocks.append("")

    def handle_endtag(self, tag):
        if self.stack and self.stack[-1][0] == tag:
            self.stack.pop()

    def handle_data(self, data):
        if not self.stack:
            return
        role = self.stack[-1][1]
        if role == "ignore":
            return
        if data.strip():
            self.links.update(href for _, _, href in self.stack if href)
        if role == "references":
            return
        if role == "body" and data.strip():
            tags = {tag for tag, _, _ in self.stack}
            self.body.setdefault(len(self.blocks), []).append(data)
            if tags & {"li", "p", "td", "pre"}:
                self.actions.setdefault(len(self.blocks), []).append(data)
            if {"table", "td"} <= tags:
                self.formats["table"].add(len(self.blocks))
            if "li" in tags:
                self.formats["steps"].add(len(self.blocks))
            if {"pre", "code"} <= tags:
                self.formats["code"].add(len(self.blocks))
        if role in {"greeting", "bridge"}:
            self.intro[-1][1].append(data)
            return
        if role == "lead":
            self.lead.append(data)
        if not self.blocks:
            self.blocks.append("")
        self.blocks[-1] += data


def check_story_plan(copy, plan):
    """Keep private reading notes separate from the evidence shown to readers."""
    if not isinstance(plan, dict) or not isinstance(plan.get("references"), list):
        raise ValueError("LAB_MONTH의 story_plan에 실제로 읽은 두 글과 구성안을 기록하세요.")
    urls, takeaways = set(), set()
    for row in plan["references"]:
        if not isinstance(row, dict) or not all(isinstance(row.get(k), str) and row[k].strip()
                                               for k in ("url", "purpose", "flow", "adapt")):
            raise ValueError("story_plan.references 각 항목에 url, purpose, flow, adapt가 필요합니다.")
        url = urlsplit(row["url"].strip())
        if url.scheme not in {"http", "https"} or not url.hostname:
            raise ValueError("story_plan의 참고 글 주소를 확인하세요.")
        urls.add((url.hostname, url.path.rstrip("/"), url.query))
        takeaways.add(compact(row["adapt"]))
    if len(urls) < 2 or len(takeaways) < 2:
        raise ValueError("story_plan에는 서로 다른 두 글과 각각에서 가져올 구체적인 장점이 필요합니다.")
    if not isinstance(plan.get("outline"), str) or not plan["outline"].strip():
        raise ValueError("story_plan.outline에 이번 글에서 독자의 판단이 달라지는 흐름을 적으세요.")
    quote = plan.get("evidence")
    if not isinstance(quote, str) or len(compact(quote)) < 6 or not any(
            excerpt_pattern(compact(quote)).search(compact("".join(parts))) for parts in copy.body.values()):
        raise ValueError("story_plan.evidence에는 본문에 보이는 비교·증거 구절을 그대로 인용하세요.")


def check_reader_path(copy, proof, case):
    steps = proof.get("steps")
    if not isinstance(steps, list) or len(steps) != 2:
        raise ValueError("steps에 독자가 따라 할 두 단계를 순서대로 인용하세요.")
    quotes = [*steps, proof.get("success"), proof.get("fallback"), proof.get("deliverable")]
    if (any(not isinstance(q, str) or len(compact(q)) < 6 for q in quotes)
            or len(set(map(compact, quotes))) != len(quotes)):
        raise ValueError("steps, success, fallback, deliverable에 서로 다른 본문 구절을 인용하세요.")
    actions = {i: compact("".join(parts)) for i, parts in copy.actions.items()}
    matches = [{i for i, text in actions.items() if excerpt_pattern(compact(q)).search(text)}
               for q in quotes[:4]]
    if not all(matches) or min(matches[0]) >= max(matches[1]):
        raise ValueError("본문에서 steps 두 단계를 순서대로 나누고 success와 fallback을 확인하세요.")
    title = compact(quotes[-1])
    labels = [i for i, parts in copy.body.items() if excerpt_pattern(title).search(compact("".join(parts)))]
    artifacts = copy.formats[case["format"]]
    minimum = 2 if case["format"] == "steps" else 1
    if (title != compact(case["deliverable"]) or not labels
            or sum(i >= min(labels) for i in artifacts) < minimum):
        raise ValueError("선정한 deliverable의 문구와 형식을 본문에 포함하세요.")


def check_intro(copy, editorial, answer_first=False):
    """Check presence and order without prescribing a stock greeting or judging tone.

    Posts from 2026-12-24 open with the answer and carry no greeting; earlier ones keep it.
    """
    expected = []
    for key, limit in (("bridge", 130),) if answer_first else (("greeting", 60), ("bridge", 130)):
        value = editorial.get(key)
        if not isinstance(value, str) or not value.strip() or len(" ".join(value.split())) > limit:
            raise ValueError(f"editorial.{key}에 {limit}자 이내의 짧은 문단을 작성하세요.")
        expected.append(compact(value))
    orders = (["lead", "bridge"],) if answer_first else (["lead", "greeting", "bridge"], ["greeting", "lead", "bridge"])
    if [role for role, _ in copy.intro] not in orders:
        raise ValueError("독자의 상황과 첫 판단, 인사, 근거로 이어지는 문단 순서를 확인하세요.")
    found = {role: compact("".join(text)) for role, text in copy.intro}
    shown = [found[role] for role in ("greeting", "bridge") if role in found]
    if shown != expected or len(set(found.values())) != len(found):
        raise ValueError("인사와 비교 이유가 원고와 일치하고 서로 다른 문단인지 확인하세요.")


def check_copy(html, proof, official_url=None, *, reader_case=None, require_plan=False, intro=None, answer_first=False):
    copy = ReaderCopy(html)
    if intro is not None:
        check_intro(copy, intro, answer_first)
    if official_url and official_url not in copy.links:
        raise ValueError("공식 근거를 실제 링크로 추가하세요.")
    if proof["track"] == "it" and proof["study_url"] not in copy.links:
        raise ValueError("Cite the original study in the exported article")
    if not excerpt_pattern(compact(proof["decision"])).search(compact("".join(copy.lead))):
        raise ValueError("decision을 첫 문단(digest-lead)에서 인용하세요.")
    fields = ["input", "variable", "before", "after", "decision", "limits"]
    if proof["track"] == "it":
        fields += ["metric", "scope", "artifact"]
    else:
        fields.append("reader_check")
    seen = set()
    errors = []
    for key in fields:
        quote = compact(proof[key])
        pattern = excerpt_pattern(quote)
        if len(quote) < 6 or quote in seen or not any(pattern.search(block) for block in copy.blocks):
            errors.append(key)
        seen.add(quote)
    if not errors:
        before, after = sorted((compact(proof[k]) for k in ("before", "after")), key=len)
        if before in after and not any(excerpt_pattern(before).search(block.replace(after, " "))
                                       for block in copy.blocks):
            raise ValueError("before와 after가 겹칩니다. 각 조건과 결과가 드러나는 서로 다른 구절을 인용하세요.")
    if errors:
        raise ValueError("본문의 서로 다른 구절을 각 6자 이상 인용하세요. 확인할 항목 " + ", ".join(errors))
    if reader_case is not None:
        check_reader_path(copy, proof, reader_case)
    if require_plan or "story_plan" in proof:
        check_story_plan(copy, proof.get("story_plan"))
