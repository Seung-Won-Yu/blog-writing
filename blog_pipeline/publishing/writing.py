"""Reader decisions for newly selected stories and checks on rendered copy."""
from html.parser import HTMLParser
import re

from .public_article import VOID


# The prompts guide investigation. They are not headings or boilerplate for the article.
ANGLES = {
    "practical": "같은 조건에서 선택이 바뀌는 경계를 찾는다. 가정한 비용·시간과 실제 기록을 구분하고 독자의 값으로 바꾸는 법을 보여 준다.",
    "experiment": "원본을 남기고 한 조건만 바꾼다. 같은 단위로 두 결과를 보여 주고, 이득을 상쇄하는 손실과 원래대로 되돌리는 법을 확인한다.",
    "skills": "스킬이 필요한 요청과 필요 없는 요청을 함께 본다. 누락·오호출과 실제 작업 성공을 따로 채점한다.",
    "models": "같은 과제·도구·예산에서 검증된 성공 수와 실패 비용을 함께 본다. 성공이 0이면 성공당 비용을 계산하지 않는다.",
    "workflows": "같은 변경을 단독 작업과 역할 분리로 비교한다. 인계 누락, 재작업, 사람이 검토할 지점을 찾는다.",
    "evals": "같은 과제의 시도 횟수와 채점 규칙을 밝힌다. 한 번이라도 성공한 과제와 매번 통과한 과제를 구분한다.",
}


def writing_brief(item):
    market = item["market"]
    evidence = item["external_demand"]
    angle = market.get("agent_field") if market["track"] == "it" else market["track"]
    brief = dict(question=evidence["question"], missing_answer=market["gap"],
                 comparison=market["comparison"], verify=market["test_plan"],
                 reader_tool=market["reader_result"], angle=ANGLES[angle],
                 official_url=evidence["official_url"])
    if market["track"] == "it":
        brief.update({key: market[key] for key in (
            "developer_task", "metric", "controls", "failure_case", "study_url", "evidence_mode")})
    return brief


def compact(text):
    return "".join(text.split())


class ReaderCopy(HTMLParser):
    """Extract evidence from the export template, keeping separate blocks separate."""

    def __init__(self, html):
        super().__init__()
        self.stack = []
        self.blocks = []
        self.lead = []
        self.links = set()
        self.feed(html)
        self.close()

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
            if "digest-references" in classes:
                role = "references"
            elif "digest-lead" in classes:
                role = "lead"
        if tag not in VOID:
            self.stack.append((tag, role, attrs.get("href") if tag == "a" else None))
        if tag in {"p", "li", "h2", "h3", "h4", "tr", "pre", "section", "br", "blockquote", "figure"}:
            self.blocks.append("")

    def handle_endtag(self, tag):
        if self.stack and self.stack[-1][0] == tag:
            self.stack.pop()

    def handle_data(self, data):
        if not self.stack or not compact(data):
            return
        role = self.stack[-1][1]
        if role == "ignore":
            return
        self.links.update(href for _, _, href in self.stack if href)
        if role == "references":
            return
        if role == "lead":
            self.lead.append(data)
        if not self.blocks:
            self.blocks.append("")
        self.blocks[-1] += compact(data)


def check_copy(html, proof, official_url=None):
    copy = ReaderCopy(html)
    if official_url and official_url not in copy.links:
        raise ValueError("공식 근거를 실제 링크로 추가하세요.")
    if proof["track"] == "it" and proof["study_url"] not in copy.links:
        raise ValueError("Cite the original study in the exported article")
    if compact(proof["decision"]) not in compact("".join(copy.lead)):
        raise ValueError("decision을 첫 문단(digest-lead)에서 인용하세요.")
    fields = ["before", "after", "decision", "limits"]
    if proof["track"] == "it":
        fields += ["metric", "scope", "artifact"]
    else:
        fields.append("reader_check")
    seen = set()
    errors = []
    for key in fields:
        quote = compact(proof[key])
        if len(quote) < 6 or quote in seen or not any(quote in block for block in copy.blocks):
            errors.append(key)
        seen.add(quote)
    if errors:
        raise ValueError("본문의 서로 다른 구절을 각 6자 이상 인용하세요. 확인할 항목 " + ", ".join(errors))
