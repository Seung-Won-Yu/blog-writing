"""Let Claude write the reader-facing copy from a checked draft.

cloud_draft saves the research, the experiment, the image plan and a factual draft.
This step sends that material to the Claude API (paid), checks the returned copy
against the same quoting rules, and only then replaces the draft's prose. The proof
record quotes the finished article, never the other way round.

  run ID [--note TEXT]  pack, write and apply. A note corrects the last copy.
  pack ID | apply ID    single steps, without an API call
  restore ID            put the draft's prose from before the first copy back
  key-check             confirm that a key is available (no charge)

Exit codes: 0 applied, 3 no key, 4 the API call failed or gave no copy, 5 copy still failed the checks after the last try.
"""
import argparse
import datetime as dt
import difflib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from statistics import mean, pstdev

from .draft_identity import resolve_draft_identity
from .editorial_quality import (READ_PER_MINUTE, ad_position_ok, article_length, depth_policy_for, editorial_length_rules, reader_access_scores,
                                source_authoring_reasons, stock_phrases)
from .writing import check_copy, compact, excerpt_pattern

ROOT = Path(__file__).resolve().parents[2]
STYLE = Path("agent/CLAUDE_STYLE.md")
OUT = Path(".local-drafts/claude-writer/out")
USAGE = Path(".local-drafts/claude-writer/usage.csv")
KEYCHAIN = "blog-writing-claude"
PROVIDER = "claude-api"
MODEL, RESEARCH_MODEL = "claude-opus-5-6", "claude-sonnet-5-6"  # prose and judgement, and the notes that code can check
RATES = {MODEL: (4.0, 20.0, 0.2, 5.0), RESEARCH_MODEL: (2.0, 10.0, 0.1, 2.5)}  # USD per million tokens: input, output, cache read, cache write
SEARCH = 0.01  # USD per search
PAUSE = 30  # seconds before the one repeat after a failed connection
MAX_CALLS = 6  # paid calls per draft ID, revisions included

QUOTES = {
    "input": "비교에 쓴 원본이나 출발 조건", "variable": "두 경우에 다르게 둔 것 하나",
    "before": "첫 번째 경우의 결과", "after": "두 번째 경우의 결과",
    "decision": "opening 안에 있는 핵심 판단", "limits": "이 글로 알 수 없는 것",
    "reader_check": "독자가 직접 확인할 것", "step1": "독자가 할 첫 단계(목록 항목이나 본문)",
    "step2": "그다음 단계. step1보다 뒤에 나와야 함", "success": "다 됐다고 판단하는 기준",
    "fallback": "안 될 때의 대안", "evidence": "content의 문단·목록·표에서 첫 비교나 증거가 보이는 구절",
}
IT_QUOTES = {"metric": "무엇을 쟀고 값이 얼마인지", "scope": "비교한 대상과 규모", "artifact": "독자가 가져다 쓸 자료를 설명한 구절"}
RECORD = {"environment": "환경", "command": "한 일", "output": "나온 결과", "failure": "막힌 일", "recovery": "푼 방법"}
PROOF_KEYS = ("input", "variable", "before", "after", "decision", "limits", "success", "fallback")
LEVELS = {"general": "전문가가 아닌 일반 독자", "practitioner": "그 프로그램이나 서비스를 쓰는 사람. 개발자는 아님",
          "developer": "현업 개발자. 기본 용어는 풀이 없이 써도 됨", "mixed": "개발자와 일반 독자가 섞여 있음"}
LIMITS = {"opening": (35, 110), "bridge": (1, 130)}
HINTS = {
    "quality_reader_path": "따라 할 순서는 12~140자 항목 2~5개짜리 목록 하나로 모으고, 다 됐는지 확인하는 문장은 글의 마지막 3분의 1이나 closing에 둡니다.",
    "quality_search_conversion": "headline은 자료의 '검색어'로 시작해야 합니다.",
    "quality_search_metadata": "headline에 검색어와 함께 방법, 이유, 차이, 기준, 확인, 왜, 어떻게 가운데 하나를 넣어 주세요.",
    "quality_repetition": "같은 문장이 되풀이됩니다. 한 번만 남겨 주세요.",
    "quality_natural_voice": "보고서 같은 소제목과 '이번 글은' 식의 시작, 한 문장으로 끊긴 구성을 피해 주세요.",
    "quality_toon_contract": "그림은 visual_1부터 번호 순서대로 한 번씩 둡니다.",
    "quality_reader_hook": "opening에 검색어와 독자가 겪는 일을 넣어 주세요.",
    "quality_revisit_value": "독자가 가져갈 자료 하나에만 reusable을 true로 해 주세요.",
}
TEXT = {"type": "string"}
KEEP = {"h": ("text",), "p": ("text",), "ul": ("items",), "table": ("caption", "headers", "rows"),
        "code": ("language", "text"), "visual": ("image",), "ad_break": ()}
PARAGRAPH = 220  # longest paragraph the reading rules accept, spaces included
MEASURED = {"quality_editorial", "quality_readability", "quality_reader_access", "quality_depth"}  # reported with the exact place and size
COPY = ("headline", "meta_description", "opening", "bridge", "story_heading", "closing")
CORRECT = """## 돌려줄 것
글 전체를 다시 쓰지 않고 의견과 관련된 곳만 돌려줍니다. 돌려주지 않은 곳은 지난 원고가 그대로 남습니다.
- fields: 고친 칸만. blocks: 고친 번호만, 번호마다 한 번. new에는 그 자리에 들어갈 블록을 통째로 차례대로 적습니다. 블록을 나누거나 더할 때는 여러 개를 적고, 지울 때는 비웁니다.
- 고친 문장이 quotes에 있던 구절이면 quotes도 새 문장에서 글자 그대로 옮깁니다. quick_summary는 고칠 때만 세 문장을 모두 적습니다. needs에는 새로 생긴 것만 적습니다.
- 고친 자리가 앞뒤 문단과 말이 이어지는지 확인합니다."""


class WriterError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


class BadForm(WriterError):
    """A paid answer that does not follow the requested form. Asking once more can succeed."""


def obj(props):
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


def arr(item):
    return {"type": "array", "items": item}


def quotes_for(track):
    return {**QUOTES, **IT_QUOTES} if track == "it" else QUOTES


def schema(track, lengths=None):
    """The whole article. Each field says how long it may be, because that is where a wrong length is written."""
    say = lambda text: {**TEXT, "description": text}
    block = obj({"t": {"type": "string", "enum": list(KEEP)}, "text": say(f"문단이면 공백 포함 {PARAGRAPH}자 이내"), "items": arr(TEXT),
                 "caption": TEXT, "headers": arr(TEXT), "rows": arr(arr(TEXT)), "language": TEXT, "image": TEXT,
                 "reusable": {"type": "boolean"}})
    room = {**(lengths or {}), **LIMITS}
    fields = {key: say("공백 포함 {}~{}자".format(*room[key])) if key in room else TEXT for key in COPY}
    return obj({**fields, "blurb": TEXT, "content": arr(block), "quick_summary": arr(say("20~110자 문장. 모두 세 개")),
                "quotes": obj({key: say("본문 한 문단 안에 있는 구절을 글자 그대로") for key in quotes_for(track)}), "needs": arr(TEXT)})


def fix_schema(track, lengths=None):
    """Only what changes. A correction that returns the whole article costs as much as a new one and can break what was right."""
    whole = schema(track, lengths)["properties"]
    name = lambda options: {"type": "string", "enum": list(options)}
    return obj({"fields": arr(obj({"name": name([*COPY, "blurb"]), "text": TEXT})),
                "blocks": arr(obj({"number": {"type": "integer"}, "new": whole["content"]})),
                "quotes": arr(obj({"name": name(quotes_for(track)), "text": TEXT})),
                "quick_summary": whole["quick_summary"], "needs": arr(TEXT)})


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def paths(root, draft):
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}(?:-automation)?", draft):
        raise WriterError(2, "신규 평일 원고 ID(YYYY-MM-DD 또는 YYYY-MM-DD-automation)를 넣으세요.")
    folder = "automation_cases" if draft.endswith("-automation") else "days"
    source = root / "data" / folder / (draft[:10] + ".json")
    found = [p for p in (root / ".local-drafts" / f / (draft + ".json") for f in ("life-proof", "it-proof")) if p.exists()]
    if not source.exists() or len(found) != 1:
        raise WriterError(2, "원고와 조사 기록이 없습니다. cloud_draft로 만든 글의 날짜인지 확인하세요.")
    return source, found[0]


def visuals(source):
    return {b["image"]: b for b in source["news"][0]["content"] if b["t"] == "visual"}


def deliverable_format(source, proof):
    """The promised take-away is a table, code or steps. The draft already shows which."""
    title = compact(proof["deliverable"])
    kinds = {b["t"] for b in source["news"][0]["content"] if title in compact(b.get("caption") or "")}
    if "table" in kinds or any(b.get("reusable") and b["t"] == "table" for b in source["news"][0]["content"]):
        return "table"
    return "code" if any(b["t"] == "code" for b in source["news"][0]["content"]) else "steps"


def pack(root, draft):
    """Collect the checked facts. Remember the first prose so that it can be restored."""
    source_path, proof_path = paths(root, draft)
    d, proof = read(source_path), read(proof_path)
    if d["generation"].get("provider") == PROVIDER:
        raise WriterError(2, "이미 클로드가 쓴 원고입니다. 고칠 점은 run ID --note, 처음부터는 restore 후 run을 쓰세요.")
    if len(d["news"]) != 1:
        raise WriterError(2, "글 한 편짜리 원고만 다룹니다.")
    save(root / OUT / f"{draft}.before.json", {"source": d, "proof": proof})
    e, n = d["editorial"], d["news"][0]
    value = e.get("original_value", {})
    line = lambda key, text: f"- {key}: {text}\n" if text else ""
    bullets = lambda rows: "".join(f"- {row}\n" for row in rows)
    size = depth_policy_for(resolve_draft_identity(draft, d), e.get("article_shape", ""))
    need = " · ".join(name for key, name in (("ul", "목록"), ("table", "표")) if key in size["required_block_types"])
    kind = {"table": "표", "code": "코드", "steps": "순서 목록"}[deliverable_format(d, proof)]
    s = "# 자료 묶음\n\n## 주제\n" + line("검색어", d.get("primary_query")) + line("독자의 질문", e.get("reader_question"))
    s += line("독자 수준", LEVELS.get(e.get("reader_path", {}).get("reader_level")))
    s += line("독자의 상황", e.get("audience_problem")) + line("다른 글에 없는 것", value.get("source_gap"))
    s += line("이 글이 주는 것", value.get("contribution")) + line("한계", value.get("limits"))
    s += line("독자가 가져갈 자료", f"'{proof['deliverable']}' ({kind}). 이 이름을 글자 그대로 붙인다") + line("분류", d.get("category")) + line("태그", ", ".join(d.get("tags", [])))
    s += line("분량", f"content의 소제목 {size['minimum_headings']}~{size['maximum_headings']}개, 본문 공백 포함 {size['minimum_minutes'] * 360:,}~{size['minimum_minutes'] * 600:,}자, {need} 필수. 소제목·그림·목록·표 없이 이어지는 문단은 네 개까지")
    s += line("칸 길이", ", ".join(f"{k} {a}~{b}자" for k, (a, b) in editorial_length_rules(d).items() if k in COPY))
    dates = proof.get("source_dates", {})
    number = {r["url"]: i for i, r in enumerate(n["references"], 1)}
    s += "\n## 출처\n" + line("자료를 확인한 날", e.get("search_demand", {}).get("checked_on"))
    for r in n["references"]:
        about = " · ".join(filter(None, [r.get("publisher"), dates and (f"페이지 날짜 {dates[r['url']]}" if dates.get(r["url"]) else "페이지에 날짜 없음")]))
        s += f"{number[r['url']]}. [{r['kind']}] {r['title']}{f' ({about})' if about else ''} {r['url']}\n"
    if proof.get("facts"):
        s += "\n## 확인한 사실(괄호는 출처 번호)\n" + bullets(f"{f['text']} ({number.get(f['url'], f['url'])})" for f in proof["facts"])
    s += "\n## 비교와 판단\n" + "".join(line(QUOTES[k], proof.get(k)) for k in ("input", "variable", "before", "after", "success", "fallback"))
    record = "".join(line(name, proof.get(k)) for k, name in RECORD.items())
    verified = "".join(line(k, d.get("verification", {}).get(k)) for k in ("mode", "scope", "method", "limitations"))
    s += "\n## 실행 기록\n" + (record or "없음. 직접 해 봤다고 쓰지 않는다.\n")
    s += "\n## 검증 방식\n" + verified if verified else ""
    said = {k: " / ".join(x["text"] for x in b.get("dialogue", [])) for k, b in visuals(d).items()}
    s += "\n## 그림(키: 담긴 내용)\n" + bullets(
        f"{k}: {d['images'].get(k, {}).get('steps') or d['images'].get(k, {}).get('teaching_claim') or d['images'].get(k, {}).get('alt') or b.get('caption')}"
        + (f" (그림 속 말풍선 '{said[k]}')" if said[k] else "")
        + (f" (그림 속 이름표: {', '.join(d['images'].get(k, {}).get('korean_labels') or [])})" if not said[k] and d["images"].get(k, {}).get("korean_labels") else "") + (f" 그림 아래 설명: {b['caption']}" if b.get("caption") else "") for k, b in visuals(d).items())
    s += "\n## 용어\n" + bullets(f"{g['term']}: {g['meaning']}" for g in d.get("reader_access", {}).get("glossary", []))
    s += "\n## 초안 메모(사실 확인용, 문장 재사용 금지)\n" + "\n".join(filter(None, [e["opening"], e.get("bridge"), n.get("blurb_kr")])) + "\n"
    for b in n["content"]:
        if b["t"] == "h":
            s += f"\n### {b['text']}\n"
        elif b["t"] == "p":
            s += b["text"] + "\n"
        elif b["t"] == "code":
            s += f"```{b.get('language', '')}\n{b['text']}\n```\n"
        elif b["t"] == "ul":
            s += bullets(b["items"])
        elif b["t"] == "table":
            s += f"[표] {b['caption']}\n" + "".join(" | ".join(r) + "\n" for r in [b["headers"], *b["rows"]])
    s += (e.get("closing") or "") + "\n\n## quotes 칸의 뜻\n" + bullets(f"{k}: {v}" for k, v in quotes_for(proof["track"]).items())
    path = root / OUT / f"{draft}.pack.md"
    path.write_text(s.replace(str(Path.home()), "~"), encoding="utf-8")  # no local account name in the request
    return path


def api_key():
    """Environment first, then the macOS keychain. Never print or store the value."""
    if os.environ.get("ANTHROPIC_API_KEY"):
        return os.environ["ANTHROPIC_API_KEY"]
    try:
        found = subprocess.run(["security", "find-generic-password", "-s", KEYCHAIN, "-w"], capture_output=True, text=True)
    except FileNotFoundError:
        found = None
    if found is None or found.returncode or not found.stdout.strip():
        raise WriterError(3, "KEY_MISSING 클로드 API 키가 없습니다. 등록 방법은 OPERATIONS.md에 있습니다.")
    return found.stdout.strip()


def client():
    key = api_key()
    try:
        import anthropic
    except ImportError:
        raise WriterError(4, "anthropic 패키지가 없습니다. requirements-writer.txt를 .venv에 설치하세요.")
    return anthropic.Anthropic(api_key=key, max_retries=5)  # a refused request costs nothing, so wait out a busy server


def calls(root, draft):
    path = root / USAGE
    return sum(row.split(",")[1] == draft for row in path.read_text(encoding="utf-8").splitlines()[1:]) if path.exists() else 0


class Dropped(WriterError):
    """The server or the connection failed, so the same question may be asked again."""


def price(usage, model=MODEL):
    """Estimated dollars and searches for one response.

    A first attempt that was declined appears only under `iterations`, so take the larger of the two totals."""
    def tokens(row):
        get = lambda name: getattr(row, name, None) or 0
        rates = RATES.get(model, RATES[MODEL])  # an unknown name counts at the higher price
        return sum(get(name) * usd for name, usd in zip(
            ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"), rates)) / 1e6

    searches = getattr(getattr(usage, "server_tool_use", None), "web_search_requests", 0) or 0
    return max(tokens(usage), sum(map(tokens, getattr(usage, "iterations", None) or []))) + searches * SEARCH, searches


def send(api, paid, model=MODEL, **options):
    """One streamed request. `paid(usd, response, note)` also hears about an answer that broke off halfway."""
    import anthropic
    import httpx2  # the SDK's own transport; it does not wrap errors that come in the middle of a stream
    stream = None
    try:
        with api.beta.messages.stream(model=model, thinking={"type": "adaptive"}, betas=["server-side-fallback-2026-07-01"],
                                      fallbacks="default", **options) as stream:
            r = stream.get_final_message()
    except (anthropic.APIError, httpx2.HTTPError, ValueError) as error:
        try:
            half = stream.current_message_snapshot
        except (AssertionError, AttributeError):  # nothing had arrived yet
            half = None
        if half is not None:
            paid(price(half.usage, half.model)[0], half, "응답이 끊김, 출력 비용은 일부만 계산")
        detail = f"{error.status_code} {type(error).__name__}: {error.message}" if isinstance(error, anthropic.APIStatusError) else type(error).__name__
        detail = re.sub(r"[0-9a-f]{8}-[0-9a-f-]{27}", "…", detail)  # the run page is public, and some messages name the account
        ours = isinstance(error, anthropic.APIStatusError) and error.status_code in (400, 401, 403, 404, 413, 422)
        raise (WriterError if ours else Dropped)(4, f"API_ERROR {detail}") from None
    paid(price(r.usage, r.model)[0], r, "")
    return r


def parsed(r, code):
    """The JSON answer, or a plain reason why there is none."""
    if r.stop_reason == "schema_enforcement_failed":
        raise BadForm(4, f"{code}: {r.stop_reason}")
    if r.stop_reason != "end_turn":
        raise WriterError(4, f"{code}: {r.stop_reason}")
    try:
        return json.loads(next(b.text for b in reversed(r.content) if b.type == "text"))
    except (StopIteration, ValueError):
        raise BadForm(4, f"{code}: 답이 정해진 형식이 아닙니다.") from None


def request(root, draft, user, form, guard=None, paid=None):
    """One answer in the given form. Record what each call cost before looking at it, and ask once more when only the form is wrong or the connection failed."""
    def log(usd, r, note):
        path = root / USAGE
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            path.write_text("at,draft,model,input,output,usd_estimate,stop\n", encoding="utf-8")
        with path.open("a", encoding="utf-8") as rows:
            rows.write(f"{dt.datetime.now().isoformat(timespec='seconds')},{draft},{r.model},{r.usage.input_tokens},{r.usage.output_tokens},{usd:.3f},{r.stop_reason or 'broken'}\n")
        detail = f"{r.model} 입력 {r.usage.input_tokens} 출력 {r.usage.output_tokens} {note}".strip()
        print(f"{detail} 약 ${usd:.2f}")
        if paid:
            paid(usd, detail)

    for last in (False, True):
        if calls(root, draft) >= MAX_CALLS:
            raise WriterError(4, f"CALL_LIMIT {draft}에 이미 {MAX_CALLS}번 호출했습니다. 사용자에게 확인하세요.")
        if guard:
            guard()
        try:
            r = send(client(), log, max_tokens=32000, system=(root / STYLE).read_text(encoding="utf-8"), messages=[{"role": "user", "content": user}],
                     output_config={"effort": "medium", "format": {"type": "json_schema", "schema": form}})
            return {**parsed(r, "NO_COPY 원고를 받지 못했습니다"), "model": r.model}
        except (BadForm, Dropped) as error:
            if last:
                raise
            if isinstance(error, Dropped):
                time.sleep(PAUSE)


def sentence(answer, quote):
    """The whole sentence around a quote, from paragraphs and list items first."""
    texts = [x for b in answer["content"] for x in ([b["text"]] if b["t"] == "p" else b["items"] if b["t"] == "ul" else [])]
    for text in [*texts, answer["bridge"], answer["blurb"], answer["opening"], answer["closing"]]:
        for part in re.split(r"(?<=[.!?])\s+", text):
            if compact(quote) in compact(part):
                return part
    return quote


def steps_list(blocks, quotes):
    """The whole list that holds both quoted steps."""
    for b in blocks:
        if b["t"] == "ul" and all(any(compact(quotes[k]) in compact(x) for x in b["items"]) for k in ("step1", "step2")):
            return b["items"][:5]
    return []


def completion(blocks, answer):
    """How the reader knows it worked, as shown near the end of the article."""
    tail = [b["text"] for b in blocks[-(len(blocks) * 3 // 10):] if b["t"] == "p"]
    wanted = sentence(answer, answer["quotes"]["success"])
    options = [wanted, *re.split(r"(?<=[.!?])\s+", answer["closing"]), answer["closing"]]
    return next((s for s in options if 30 <= len(s) <= 220 and any(s in x for x in [answer["closing"], *tail])), wanted)


def heal(answer):
    """Put a quote back on the sentence it was taken from when a few letters differ. Free, and every number has to match."""
    blocks, quotes = answer["content"], dict(answer["quotes"])
    parts = lambda texts: [s for t in texts for s in re.split(r"(?<=[.!?])\s+", " ".join(t.split())) if len(compact(s)) > 5]
    items, prose = [x for b in blocks for x in b["items"]], [b["text"] for b in blocks if b["t"] == "p"]
    pools = {"decision": [answer["opening"]], "evidence": [*prose, *items], "step1": items, "step2": items}
    numbers = lambda text: re.findall(r"\d+(?:\.\d+)?", text.replace(",", ""))
    shared = lambda quote, text: sum(m.size for m in difflib.SequenceMatcher(None, quote, text, autojunk=False).get_matching_blocks() if m.size > 2)
    for key, quote in quotes.items():
        pool, wanted = pools.get(key, [*prose, *items, answer["opening"], answer["blurb"], answer["closing"]]), compact(quote)
        shown = [*pool, *(" ".join(r) for b in blocks for r in b["rows"]), *(b["caption"] for b in blocks)]
        if len(wanted) < 6 or any(excerpt_pattern(wanted).search(compact(t)) for t in shown):
            continue
        near = [s for s in parts(pool) if set(numbers(quote)) <= set(numbers(s)) and s not in quotes.values()]
        best = max(near, key=lambda s: shared(wanted, compact(s)), default="")
        if best and shared(wanted, compact(best)) >= 0.8 * len(wanted):
            quotes[key] = best
    if not steps_list(blocks, quotes):  # two steps of one list: the one that was named and the one next to it
        for b in blocks:
            named = [i for i, x in enumerate(b["items"]) if any(compact(quotes[k]) in compact(x) for k in ("step1", "step2") if quotes[k].strip())]
            if named and len(b["items"]) > 1:
                i = min(named[0], len(b["items"]) - 2)
                quotes.update(step1=b["items"][i], step2=b["items"][i + 1])
                break
    return {**answer, "quotes": quotes}


def split_long(blocks, quotes):
    """Break a paragraph that is too long for a phone at the sentence end nearest its middle. Never inside a quote."""
    kept = [compact(q) for q in quotes.values()]
    out = []
    for b in blocks:
        text = " ".join(b["text"].split()) if b["t"] == "p" else ""
        ends = [m.start() for m in re.finditer(r"(?<=[.!?]) ", text)]
        whole = [q for q in kept if q and q in compact(text)]
        ends = [i for i in ends if all(q in compact(text[:i]) or q in compact(text[i:]) for q in whole)]
        if len(text) <= PARAGRAPH or not ends:
            out.append(b)
            continue
        i = min(ends, key=lambda i: abs(i - len(text) / 2))
        out += split_long([{**b, "text": text[:i]}, {**b, "text": text[i + 1:]}], quotes)
    return out


def last_words(answer):
    """The end of the closing, long enough for the 'action' field. The page prints it once, inside the closing."""
    parts = re.split(r"(?<=[.!?])\s+", " ".join(answer["closing"].split()))
    tails = [" ".join(parts[-n:]) for n in range(1, len(parts))]
    return next((t for t in tails if len(t) >= 30), sentence(answer, answer["quotes"]["reader_check"]))


def place_ad(blocks):
    """Move the single ad slot in front of the heading nearest to 40% of the article."""
    blocks = [b for b in blocks if b["t"] != "ad_break"]
    ends = {"p", "table", "ul", "code", "quote"}
    spots = [i for i, b in enumerate(blocks) if b["t"] == "h" and i and blocks[i - 1]["t"] in ends]
    if not spots:
        return blocks
    i = min(spots, key=lambda i: abs(i / len(blocks) - 0.4))
    return [*blocks[:i], {"t": "ad_break"}, *blocks[i:]]


def merge(source, proof, answer):
    """Return a new source and proof. Keep the facts, images, links and identifiers of the draft."""
    d, proof = json.loads(json.dumps(source)), json.loads(json.dumps(proof))
    e, n, q = d["editorial"], d["news"][0], answer["quotes"]
    before = visuals(d)
    label = next((b.get("reuse_label") for b in n["content"] if b.get("reusable")), None)
    blocks = []
    for b in answer["content"]:
        new = {"t": b["t"], **{k: b[k] for k in KEEP[b["t"]]}}
        if b["t"] == "visual":  # the caption states the image's checked claim, so it stays with the image
            new = before.get(b["image"], new)
        if b["t"] == "table" and b.get("reusable"):
            new.update(reusable=True, reuse_label=label or b["caption"])
        blocks.append(new)
    n["content"] = place_ad(blocks)
    e.update({key: answer[key] for key in COPY})
    n["blurb_kr"] = answer["blurb"]
    d.setdefault("reader_access", {})["quick_summary"] = answer["quick_summary"]
    heads = [b["text"] for b in blocks if b["t"] == "h"] or [answer["story_heading"]]
    path = e.setdefault("reader_path", {})
    path.update(entry_heading=heads[0], immediate_answer=answer["opening"],
                action_steps=steps_list(blocks, q) or [q["step1"], q["step2"]], completion_check=completion(blocks, answer))
    if path.get("advanced_heading"):
        last = max((i for i, b in enumerate(blocks) if b["t"] == "ul"), default=0)
        path["advanced_heading"] = next((b["text"] for i, b in enumerate(blocks) if b["t"] == "h" and i > last), heads[-1])
    prose = [x for b in blocks for x in ([b["text"]] if b["t"] == "p" else b.get("items", []))]
    shown = next((s for s in (sentence(answer, q[k]) for k in ("evidence", "after", "before", "input", "variable"))
                  if len(s) >= 12 and any(s in x for x in prose)), q["evidence"])
    for row in e.get("value_review", {}).get("contributions", []):
        row.update(excerpt=shown, limit_excerpt=sentence(answer, q["limits"]))
    if "reader_hook" in e:
        e["reader_hook"]["scene"] = answer["opening"]
    if "revisit" in e:
        e["revisit"]["quick_answer"] = answer["opening"]
    if e.get("action"):
        e["action"] = last_words(answer)
    d["generation"].update(provider=PROVIDER, model=answer.get("model") or MODEL)
    proof.update({k: q[k] for k in PROOF_KEYS}, steps=[q["step1"], q["step2"]])
    proof.update({k: q[k] for k in (IT_QUOTES if proof["track"] == "it" else ("reader_check",))})
    if "story_plan" in proof:
        proof["story_plan"]["evidence"] = q["evidence"]
    return d, proof


def depth_gaps(source, identity):
    """Which part of the 분량 line is off, and by how much."""
    content = source["news"][0]["content"]
    size = depth_policy_for(identity, source["editorial"].get("article_shape", ""))
    kinds = [b["t"] for b in content]
    heads, length = kinds.count("h"), article_length(source)
    low, high = size["minimum_headings"], size["maximum_headings"]
    found = []
    if not low <= heads <= high:
        found.append(f"content의 소제목은 {low}~{high}개여야 합니다. 지금 {heads}개입니다.")
    short, over = (size["minimum_minutes"] - 1) * READ_PER_MINUTE + 1 - length, length - size["maximum_minutes"] * READ_PER_MINUTE
    if short > 0:
        found.append(f"글 전체가 {short:,}자 모자랍니다. 이유나 이어지는 예를 {short + 200:,}자쯤 더 써 주세요.")
    if over > 0:
        found.append(f"글 전체가 {over:,}자 넘칩니다. 되풀이한 설명부터 {over + 200:,}자쯤 줄여 주세요.")
    found += [f"content에 {name}가 하나 있어야 합니다." for kind, name in (("ul", "목록(ul)"), ("table", "표(table)"))
              if kind in size["required_block_types"] and kind not in kinds]
    if len(kinds) < size["minimum_blocks"]:
        found.append(f"content의 문단·소제목·목록·그림을 합쳐 {size['minimum_blocks']}개 이상이어야 합니다. 지금 {len(kinds)}개입니다.")
    spot = kinds.index("ad_break") / max(1, len(kinds) - 1) if "ad_break" in kinds else 0
    if not found and not ad_position_ok(source, spot):
        found.append("글의 가운데쯤에 소제목이 없습니다. 긴 부분을 소제목 하나로 나누거나 소제목의 자리를 옮겨 주세요.")
    return found


def measured(source, identity):
    """Length and layout rules, each with the place and the size, so one rewrite is enough."""
    e, content = source["editorial"], source["news"][0]["content"]
    found = []
    for key, (low, high) in editorial_length_rules(source).items():
        size = len(" ".join(str(e.get(key) or "").split()))
        if key in COPY and key not in LIMITS and not low <= size <= high:
            found.append(f"{key}는 공백 포함 {low}~{high}자여야 합니다. 지금 {size}자입니다.")
    if not 30 <= len(e.get("action") or "") <= 500:
        found.append("closing의 마지막 한두 문장이 너무 짧습니다. 합쳐서 30자가 넘게 이어 써 주세요.")
    found += depth_gaps(source, identity)
    for b in content:
        if b["t"] == "p" and len(" ".join(b["text"].split())) > PARAGRAPH:
            found.append(f"‘{b['text'][:24]}…’ 문단이 {len(b['text'])}자입니다. 내용은 줄이지 말고 {PARAGRAPH}자 안에서 문장을 끝내 두 문단으로 나눠 주세요.")
    scores = reader_access_scores(source, identity) or {}
    if scores.get("public_readability", 10) < 8.5 and not any("문단이" in x for x in found):
        found.append("소제목이나 그림 없이 문단이 다섯 개 이상 이어지거나, 표가 네 칸을 넘거나, 코드가 20줄을 넘습니다. 그 자리를 나눠 주세요.")
    return found


def problems(draft, source, proof, answer, strict=False):
    """Reasons that Claude can act on. An empty list means the copy can be applied.

    Strict also reports rules that the notes already missed, because no editor follows on GitHub.
    """
    from .export_tistory import ANSWER_FIRST_FROM, render_post
    found = []
    for key, (low, high) in LIMITS.items():
        size = len(" ".join(answer[key].split()))
        if not low <= size <= high:
            found.append(f"{key}는 공백 포함 {low}~{high}자여야 합니다. 지금 {size}자입니다.")
    used, wanted = [b["image"] for b in answer["content"] if b["t"] == "visual"], list(visuals(source))
    if sorted(used) != sorted(wanted):
        found.append(f"그림 키 {', '.join(wanted)}를 한 번씩 써야 합니다. 지금은 {', '.join(used) or '없음'}입니다.")
    if len(answer["quick_summary"]) != 3 or any(not 20 <= len(s) <= 110 for s in answer["quick_summary"]):
        found.append("quick_summary는 20~110자 문장 세 개여야 합니다.")
    wide = [b["caption"] for b in answer["content"] if b["t"] == "table" and any(len(r) != len(b["headers"]) for r in b["rows"])]
    if wide:
        found.append(f"표의 칸 수가 제목 줄과 다릅니다: {', '.join(wide)}")
    if len([b for b in answer["content"] if b["t"] == "h"]) < 2:
        found.append("content에 소제목이 부족합니다.")
    places = [compact(x) for b in answer["content"] for x in
              ([b["text"], *b["items"], *(" ".join(r) for r in b["rows"]), b["caption"]])]
    places += [compact(answer[k]) for k in ("opening", "blurb", "closing")]  # the checker does not read the bridge
    quotes = {k: compact(v) for k, v in answer["quotes"].items()}
    lost = [k for k, v in quotes.items() if len(v) < 6 or not any(excerpt_pattern(v).search(p) for p in places)]
    if lost:
        found.append(f"quotes의 {', '.join(lost)}가 본문 한 문단 안에 글자 그대로 없습니다. bridge는 세지 않습니다. 본문은 두고 quotes를 고쳐 옮기세요.")
    groups = (("input", "variable", "before", "after", "decision", "limits", "reader_check", *IT_QUOTES), ("step1", "step2", "success", "fallback"))
    for group in groups:
        values = [quotes[k] for k in group if k in quotes]
        same = [k for k in group if k in quotes and values.count(quotes[k]) > 1]
        if same:
            found.append(f"quotes의 {', '.join(same)}가 서로 같은 구절입니다.")
    if not lost and not steps_list(answer["content"], answer["quotes"]):
        found.append("step1과 step2는 같은 목록(ul)의 항목이어야 합니다.")
    d, checked = merge(source, proof, answer)
    identity = resolve_draft_identity(draft, d)
    if not identity:
        return ["원고 ID를 확인할 수 없습니다."]
    known = [] if strict else source_authoring_reasons(source, identity)  # the draft's own gaps are not the writer's to fix
    codes = [code for code in source_authoring_reasons(d, identity) if code not in known]
    sizes = measured(d, identity) if MEASURED & set(codes) else []
    if found:  # the rules below need sound quotes and images, but sizes can be fixed in the same rewrite
        return found + sizes
    try:
        check_copy(render_post(draft, d), checked, reader_case={"format": deliverable_format(source, proof), "deliverable": proof["deliverable"]},
                   require_plan="story_plan" in proof, intro=d["editorial"], answer_first=draft[:10] >= ANSWER_FIRST_FROM)
    except ValueError as error:
        found.append(str(error))
    found += sizes + [HINTS.get(code, f"편집 규칙 {code}") for code in codes if code not in MEASURED]
    if MEASURED & set(codes) and not found:  # the way in for a general reader, not a size
        found.append("quick_summary 세 문장마다 검색어나 소제목에 나온 낱말을 넣고, 핵심 용어는 처음 나올 때 풀어 주세요." if "quality_reader_access" in codes
                     else "content의 소제목 수, 길이, 목록과 표를 자료 묶음의 '분량'에 맞춰 주세요." if "quality_depth" in codes
                     else "편집 규칙 quality_editorial")
    stock = [x for x in stock_phrases(d) if strict or x not in stock_phrases(source)]
    if stock:
        found.append(f"이 말을 다른 말로 바꾸거나 빼 주세요: {', '.join(stock)}")
    return found


def sentences(text):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if len(s.strip()) > 5]


def voice(answer):
    """Habits that make copy read as machine-written. The limits come from the public posts of December 2026."""
    prose = [s for t in [answer["opening"], answer["bridge"], answer["blurb"],
                         *(b["text"] for b in answer["content"] if b["t"] == "p"), answer["closing"]] for s in sentences(t)]
    notes = []
    orders = [s for s in prose if re.search(r"(세요|십시오)[^가-힣]*$", s)]
    if len(orders) > 3 and len(orders) > len(prose) * 0.1:
        notes.append(f"본문 문장 {len(prose)}개 가운데 {len(orders)}개가 '~하세요'로 끝납니다. 따라 할 순서는 목록에만 두고, "
                     f"본문의 지시는 이유나 결과를 들려주는 문장으로 바꿔 주세요. 예: {orders[len(orders) // 2]}")
    ends = [m[1] for m in (re.search(r"(다|요)[^가-힣]*$", s) for s in prose) if m]
    if len(ends) > 19 and max(ends.count("다"), ends.count("요")) > len(ends) * 0.85:
        notes.append(f"문장 끝이 거의 모두 '~{max('다요', key=ends.count)}'입니다. 사실과 결과는 '~합니다'로, 말을 거는 설명은 '~해요'로 자연스럽게 섞어 주세요.")
    rows = prose + [x for b in answer["content"] for x in [*b["items"], *(c for r in b["rows"] for c in r)]]
    rows = [x for x in rows if len(x) > 14 and re.search(r"(다|요|오)[.!?]?$", x)]  # names and values may repeat
    parts = [{w[i:i + 3] for w in [re.sub(r"\W", "", x)] for i in range(len(w) - 2)} for x in rows]
    twins = [(rows[i], rows[j]) for i in range(len(rows)) for j in range(i + 1, len(rows))
             if len(parts[i] & parts[j]) > 0.65 * max(len(parts[i]), len(parts[j]), 1)]
    if twins:
        notes.append("거의 같은 말이 두 번 나옵니다. 한쪽을 지우거나 새 내용으로 바꿔 주세요: "
                     + " / ".join(f"{a} = {b}" for a, b in twins[:3]))
    sizes = [len(s) for s in prose]
    if len(sizes) > 19 and pstdev(sizes) < 0.28 * mean(sizes):
        notes.append("문장 길이가 거의 똑같아 기계처럼 읽힙니다. 짧게 끊을 말과 길게 이어 설명할 말을 섞어 주세요.")
    heads = [answer["story_heading"], *(b["text"] for b in answer["content"] if b["t"] == "h")]
    asked = [h for h in heads if re.search(r"(\?|까요?|나요|은가요?|는가)\s*$", h)]
    if len(heads) > 2 and len(asked) > len(heads) / 2:
        notes.append(f"소제목 {len(heads)}개 가운데 {len(asked)}개가 질문입니다. 알게 된 내용을 말해 주는 소제목을 섞어 주세요.")
    return notes


def readable(answer):
    """A plain copy for the person who reviews the article."""
    s = f"# {answer['headline']}\n\n{answer['opening']}\n\n{answer['bridge']}\n\n## {answer['story_heading']}\n\n{answer['blurb']}\n"
    for b in answer["content"]:
        if b["t"] == "h":
            s += f"\n## {b['text']}\n"
        elif b["t"] == "p":
            s += f"\n{b['text']}\n"
        elif b["t"] == "ul":
            s += "\n" + "".join(f"- {item}\n" for item in b["items"])
        elif b["t"] == "code":
            s += f"\n```{b['language']}\n{b['text']}\n```\n"
        elif b["t"] == "visual":
            s += f"\n[그림 {b['image']}]\n"
        elif b["t"] == "table":
            rows = [b["headers"], ["---"] * len(b["headers"]), *b["rows"]]
            s += f"\n{b['caption']}\n\n" + "".join("| " + " | ".join(r) + " |\n" for r in rows)
    return s + f"\n{answer['closing']}\n\n더 확인할 것\n" + "".join(f"- {x}\n" for x in answer["needs"] or ["없음"])


def apply(root, draft):
    source_path, proof_path = paths(root, draft)
    source, proof = read(source_path), read(proof_path)
    answer = read(root / OUT / f"{draft}.json")
    found = problems(draft, source, proof, answer)
    if found:
        raise WriterError(5, "COPY_REJECTED " + " / ".join(found))
    d, proof = merge(source, proof, answer)
    save(source_path, d)
    save(proof_path, proof)


def tidy(answer):
    """Everything that can be put right without another paid call."""
    answer = heal({**answer, "quick_summary": answer["quick_summary"][:3]})
    return {**answer, "content": split_long(answer["content"], answer["quotes"])}


def numbered(answer):
    """The copy as it goes back for corrections: one numbered block per line, without the empty cells."""
    line = lambda value: json.dumps(value, ensure_ascii=False)
    rows = [f"{key}: {answer[key]}" for key in [*COPY, "blurb"]]
    rows += [f"[{i}] {line({k: v for k, v in b.items() if v})}" for i, b in enumerate(answer["content"], 1)]
    return "\n".join([*rows, f"quick_summary: {line(answer['quick_summary'])}", f"quotes: {line(answer['quotes'])}"])


def patched(answer, fix):
    """The last copy with the returned corrections. Whatever is not mentioned stays exactly as it was."""
    new, last = {}, len(answer["content"])
    for row in fix["blocks"]:  # a repeated number continues the same place, and a number past the end adds to it
        new.setdefault(min(row["number"], last + 1), []).extend(row["new"])
    filled = lambda rows: {row["name"]: row["text"] for row in rows if row["text"].strip()}
    return {**answer, **filled(fix["fields"]), "quotes": {**answer["quotes"], **filled(fix["quotes"])},
            "content": [b for i, old in enumerate(answer["content"], 1) for b in new.get(i, [old])] + new.get(last + 1, []),
            "quick_summary": fix["quick_summary"] if len(fix["quick_summary"]) >= 3 else answer["quick_summary"],
            "needs": list(dict.fromkeys([*answer["needs"], *fix["needs"]])), "model": fix.get("model") or answer.get("model")}


def run(root, draft, note="", strict=False, **hooks):
    """`hooks` are the guard and paid callbacks of `request`."""
    source_path, proof_path = paths(root, draft)
    source, proof = read(source_path), read(proof_path)
    packed, last = root / OUT / f"{draft}.pack.md", root / OUT / f"{draft}.json"
    written = source["generation"].get("provider") == PROVIDER
    if note and not (written and packed.exists() and last.exists()):
        raise WriterError(2, "--note는 클로드가 쓴 원고를 고칠 때만 씁니다.")
    before = root / OUT / f"{draft}.before.json"
    unchanged = before.exists() and read(before) == {"source": source, "proof": proof}
    if not note:
        packed = pack(root, draft)
    base = packed.read_text(encoding="utf-8")
    lengths = {k: v for k, v in editorial_length_rules(source).items() if k in COPY}
    old, text, usable = (read(last), note, None) if note else (None, "", None)
    left = root / OUT / f"{draft}.rejected.json"
    if strict and not note and unchanged and left.exists():  # paid for in an earlier run, so start from it
        answer = tidy(read(left))
        found = problems(draft, source, proof, answer, strict)
        print("지난 실행에서 멈춘 원고를 이어서 고칩니다." if found else "지난 실행의 원고가 검사를 통과해 새로 쓰지 않습니다.")
        old, text, usable = (answer, "\n".join(found), None) if found else (None, "", answer)
    for attempt in range(3 if strict else 2):  # no editor follows on GitHub, so it gets one more try
        if usable and not attempt:
            answer = usable
            break
        try:
            if old:
                user = f"{base}\n\n## 지난 원고\n{numbered(old)}\n\n## 검토 의견\n{text}\n\n{CORRECT}"
                answer = tidy(patched(old, request(root, draft, user, fix_schema(proof["track"], lengths), **hooks)))
            else:
                answer = tidy(request(root, draft, base, schema(proof["track"], lengths), **hooks))
            found = problems(draft, source, proof, answer, strict)
        except WriterError:
            if not usable:
                raise
            answer, found = usable, []
        if found and usable:  # the rewrite for tone broke a rule, so keep the copy that passed
            answer, found = usable, []
        elif not found and not attempt and not note:  # tone gets one more try but never costs the draft
            found, usable = voice(answer), answer
        if not found:
            break
        print("다시 고칠 점: " + " / ".join(found))
        old, text = answer, "\n".join([note, *found]).strip()
    else:
        save(left, answer)
        raise WriterError(5, "COPY_REJECTED 원고는 바꾸지 않았습니다. " + " / ".join(found))
    save(last, answer)
    left.unlink(missing_ok=True)
    (root / OUT / f"{draft}.md").write_text(readable(answer), encoding="utf-8")
    apply(root, draft)
    print(f"APPLIED {draft} · 읽기용 {OUT / (draft + '.md')}")
    for item in answer["needs"]:
        print(f"확인할 것: {item}")


def restore(root, draft):
    """Return the first prose. Keep image records that were added afterwards."""
    source_path, proof_path = paths(root, draft)
    d, saved = read(source_path), read(root / OUT / f"{draft}.before.json")
    old = saved["source"]
    d["editorial"], d["news"] = old["editorial"], old["news"]
    if "reader_access" in old:
        d["reader_access"] = old["reader_access"]
    d["generation"].update({k: old["generation"][k] for k in ("provider", "model")})
    save(source_path, d)
    save(proof_path, saved["proof"])
    print(f"RESTORED {draft}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["run", "pack", "apply", "restore", "key-check"])
    parser.add_argument("draft", nargs="?", default="")
    parser.add_argument("--note", default="")
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args(argv)
    try:
        if args.command == "key-check":
            import anthropic
            try:
                for model in RATES:
                    client().models.retrieve(model)
            except anthropic.APIStatusError as error:
                raise WriterError(4, f"KEY_REJECTED {error.status_code} {type(error).__name__}") from None
            except anthropic.APIConnectionError:
                raise WriterError(4, "API_ERROR 연결하지 못했습니다.") from None
            print("KEY_OK " + " ".join(RATES))
        elif args.command == "run":
            run(args.root, args.draft, args.note)
        elif args.command == "pack":
            print(pack(args.root, args.draft))
        else:
            {"apply": apply, "restore": restore}[args.command](args.root, args.draft)
    except WriterError as error:
        print(error, file=sys.stderr)
        return error.code
    return 0


if __name__ == "__main__":
    sys.exit(main())
