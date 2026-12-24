"""Check that the rendered copy really shows the promised decision, evidence and limits."""
from html.parser import HTMLParser
import re
from urllib.parse import urlsplit

from .public_article import VOID


def compact(text):
    # Preserve a boundary between adjacent values (including neighboring table cells).
    return re.sub(r"(?<=\d)(\s+)(?=\d)|\s+", lambda m: " " if m[1] else "", text)


def excerpt_pattern(quote):
    """Do not cite 100 KB from 1100 KB, 1,100 KB, 0.100 KB or −100 KB."""
    left = r"(?<![\d+−-])(?<!\d[.,])" if quote[:1].isdigit() else ""
    right = r"(?!\d|[.,]\d)" if quote[-1:].isdigit() else ""
    return re.compile(left + re.escape(quote) + right)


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
        raise ValueError("story_plan에 실제로 읽은 두 글과 구성안을 기록하세요.")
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
