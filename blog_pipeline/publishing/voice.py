"""Check reader-facing Korean prose without scoring a particular speech level."""
from datetime import date
import json
from pathlib import Path
import re

START = date(2026, 12, 22)
RETURN = re.compile(r"처음[^.!?。]{0,55}(?:상황|순간|장면|질문)(?:으)?로\s*돌아가\s*(?:볼게요|보겠습니다)")
FORMAL = re.compile(r"인정 데이터|사용이 일어난 회선|미측정이에요|셀 분모|합성 PR|비대상 요청|승인 범위가 확보|경계를 계산")
END = re.compile(r"(?<=[.!?。])\s+")


def passages(source):
    editorial = source.get("editorial", {})
    for key in ("opening", "bridge"):
        yield key, editorial.get(key, "")
    for i, item in enumerate(source.get("news", []), 1):
        for j, block in enumerate(item.get("content", []), 1):
            if block.get("t") == "p":
                yield f"본문 {i}-{j}", block.get("text", "")
    for key in ("closing", "action"):
        yield key, editorial.get(key, "")


def voice_notes(source):
    """Advisories require editorial judgment, so don't block a technical term or quotation."""
    notes = []
    for key, paragraph in passages(source):
        if not paragraph:
            continue
        if key in ("closing", "action") and re.search(r"돌아가\s*(?:볼게요|보겠습니다)", paragraph):
            notes.append(f"{key} ‘돌아가 볼게요’로 장면을 다시 소개할 필요가 있는지 살펴보세요. 실제 이동 안내라면 유지하세요.")
        phrase = FORMAL.search(paragraph)
        if phrase:
            notes.append(f"{key} ‘{phrase[0]}’에서 누가 무엇을 했는지 일상어로 풀어 보세요.")
        if len(re.findall(r"(?:하세요|보세요|주세요|두세요)[.!?。]", paragraph)) >= 3:
            notes.append(f"{key} 지시가 이어집니다. 한 동작만 남기고 그 결과를 보여 주세요.")
        sentences = END.split(paragraph)
        if len(sentences) >= 3 and len({s.rstrip('.!?。')[-3:] for s in sentences}) == 1:
            notes.append(f"{key} 같은 어미가 연달아 나옵니다. 짧게 답하거나 두 문장을 이어 보세요.")
    return notes


def framing(source):
    return {re.sub(r"\s+", "", s) for k, p in passages(source) if k in ("opening", "bridge", "closing", "action")
            for s in END.split(p or "") if len(re.sub(r"\s+", "", s)) >= 18}


def recent_drafts(root, day, source):
    """Both desks share the same audience. Skip the current file and future drafts."""
    paths = [p for folder in ("days", "automation_cases")
             for p in (Path(root) / "data" / folder).glob("????-??-??.json") if p.stem <= str(day)]
    checked = 0
    for path in sorted(paths, key=lambda p: p.stem, reverse=True):
        old = json.loads(path.read_text())
        if old.get("draft_id") == source["draft_id"] or not old.get("editorial"):
            continue
        yield old
        checked += 1
        if checked == 2:
            break


def greeting_notes(root, day, source):
    greeting = (source["editorial"].get("greeting") or "").strip()
    if day >= START and greeting:
        for old in recent_drafts(root, day, source):
            if greeting == (old["editorial"].get("greeting") or "").strip():
                return [f"{old.get('draft_id', '최근 글')}에서 쓴 인사입니다. 인사 뒤에 이 글만의 장면이 바로 이어지는지 읽어 보세요."]
    return []


def check_voice(root, day, source):
    """Only high-confidence template reuse stops a new handoff. Never read future drafts."""
    if day < START:
        return
    if any(RETURN.search(source["editorial"].get(key) or "") for key in ("closing", "action")):
        raise ValueError("맺음말의 ‘처음 상황으로 돌아가 볼게요’를 삭제하고 사례의 선택과 이유로 바로 끝내세요.")
    current = framing(source)
    for old in recent_drafts(root, day, source):
        repeated = current.intersection(framing(old))
        if repeated:
            raise ValueError(f"{old.get('draft_id', '최근 글')}에서 쓴 문장입니다. 이 글의 사례로 고쳐 주세요. ‘{min(repeated)[:32]}’")
