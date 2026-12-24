"""Pictures for the GitHub draft: OpenAI draws, Claude looks at each one, Pillow draws the chart."""
import base64
import http.client
import io
import json
import os
import re
import time
import urllib.error
import urllib.request
import uuid
from urllib.parse import quote

from . import claude_writer as writer
from . import editorial_quality as rules
from . import haru_print
from .writing import compact

API = "https://api.openai.com/v1"
MODEL, SIZE = "gpt-image-2.6-sunburst", "1216x640"
QUALITY, RETRY_QUALITY = "high", "xhigh"  # about $0.04 and $0.07 a picture, reference images not included
TEXT_IN, IMAGE_IN, IMAGE_OUT = 5.0, 8.0, 30.0  # USD per million tokens
PROVIDER = "openai-image-api"
PAGES = "https://seung-won-yu.github.io/blog-writing/tistory/assets"
TRIES = 5  # paid drawings per picture, counted across runs. Without its pictures the paid article is lost for the day
LOST_USD = 0.1  # assumed price of a drawing whose answer never arrived
INK, PAPER, MUTED, RULE, BAR = "#1f2a44", "#fcfbf7", "#5b6377", "#d9d5c8", "#2f6f5e"
QA = ("topic_match", "caption_match", "mobile_readable", "not_generic")
CHARACTER = {"character_id": rules.HARU_CHARACTER_ID, "character_version": rules.HARU_CHARACTER_VERSION,
             "character_reference_sha256": rules.HARU_REFERENCE_SHA256}
PIXEL_FIX = {
    "haru_muted_cover": "Use stronger saturated spot colors on at least a third of the picture.",
    "haru_flat_surface": "Show clearly visible print grain and colored-pencil strokes on every broad shape.",
    "haru_low_crop_contrast": "Give the central object strong light and dark contrast.",
}


# --- plan ----------------------------------------------------------------------------------

def slug(text):
    return re.sub(r"[^0-9A-Za-z가-힣]+", "-", text).strip("-")


def plain_scene(text):
    """The house prompts decide about lettering. Drop any second instruction inside the scene."""
    return " ".join(re.sub(r"(?i)[^.]*\b(?:no|without) (?:text|letters|labels|lettering|speech (?:bubbles|balloons))\b[^.]*\.?", " ", text).split())


def place(day, name):
    file = f"{name}.png"
    return {"path": f"docs/tistory/assets/{day}/{file}", "url": f"{PAGES}/{day}/{quote(file)}"}


def briefs(day, found, identity, profile, panels, family):
    """Every field that the house rules ask for, from one short set of notes."""
    toon = identity.content_type == "daily_news" and rules.editorial_lane_for_identity(identity) == "curiosity_mechanism"
    term, name = found["subject_terms"][0], slug(found["keyword"])
    if not re.search("[가-힣]", name):
        name += "-그림"
    hook, scene_words = found["reader_question"], found["subject_terms"][:3]
    c = found["cover"]
    style = {k: c[k] for k in ("focal_subject", "texture_cue", "authenticity_cue", "art_direction", "composition_type", "palette_family")}
    cover = {
        "content_role": "hook", "origin": "imagegen", "logic_type": "before_after", "weekday_profile": profile["profile"],
        "weekday_role": profile["cover_role"], "visual_claim": c["claim"], "label": c["label"], "scene_label": scene_words, "steps": c["steps"],
        "curiosity_hook": hook, "evidence_type": "diagram", "cover_kind": rules.REQUIRED_COVER_KIND, "render_family": family,
        "editorial_treatment": "playful_surrealism", **style, "generation_model": MODEL, "korean_labels": [], **(CHARACTER if toon else {}),
        "generation_prompt": f"{haru_print.cover_prefix(identity)} {term}: {plain_scene(c['scene'])}",
    }
    keep = ("origin", "generation_model", "generation_prompt", "korean_labels", "cover_kind", "render_family", "editorial_treatment",
            "weekday_profile", "weekday_role", "visual_claim", *style, *(CHARACTER if toon else ()))
    alt = f"{c['claim']}, {c['focal_subject']}"
    images = {"cover": {**{k: cover[k] for k in keep}, "alt": alt, **place(day, f"{name}-대표")}}
    assets = []
    for i, (panel, (role, logic, _)) in enumerate(zip(found["panels"], panels), 1):
        scene = plain_scene(panel["scene"])
        if toon:
            line = panel["texts"][0]
            prompt = (f"{haru_print.ANCHOR} Wide horizontal 1.91:1 standalone Korean educational comic panel. {rules.HARU_CHARACTER_ANCHOR}. {scene} "
                      f"Add one very large plain speech balloon with its tail to Haru, exactly this crisp Korean text in one or two large lines: \"{line}\". "
                      f"Nothing else is written anywhere. Topic: {term}. Preserve Haru from character reference.")
        else:
            tags = ", ".join(f'"{t}"' for t in panel["texts"])
            prompt = (f"{haru_print.ANCHOR} Wide horizontal 1.91:1 standalone Korean explanatory illustration, one coherent scene. {scene} "
                      f"Put these Korean name tags beside the matching objects, each exactly once in very large crisp letters: {tags}. "
                      f"Nothing else is written anywhere. Topic: {term}.")
        asset = {
            "content_role": "explanation", "origin": "imagegen", "logic_type": logic, "teaching_role": role, "teaching_claim": panel["claim"],
            "label": panel["label"], "scene_label": scene_words, "steps": panel["steps"], "curiosity_hook": hook, "evidence_type": "diagram",
            "generation_model": MODEL, "generation_prompt": prompt, "korean_labels": panel["texts"],
            **({"condition": panel["steps"]} if logic == "conditional" else {}),
            **({**CHARACTER, "toon_panel": i, "toon_beat": rules.TOON_BEATS[i - 1], "character_presence": "haru", "dialogue_mode": "image_bubbles"} if toon else {}),
        }
        assets.append(asset)
        images[f"visual_{i}"] = {
            **{k: asset[k] for k in ("origin", "generation_model", "generation_prompt", "korean_labels", "teaching_role", "teaching_claim", "steps",
                                     *((*CHARACTER, "dialogue_mode") if toon else ()))},
            "alt": f"{panel['claim']} {panel['label']}", **place(day, f"{name}-{i}컷" if toon else f"{name}-설명{i}")}
    if not toon:
        run = found["run"]
        asset = {
            "content_role": "explanation", "origin": "measured_chart", "logic_type": "evidence", "teaching_role": "history_or_direct_check",
            "teaching_claim": run["claim"], "label": run["title"], "scene_label": scene_words, "steps": found["variable"], "curiosity_hook": hook,
            "evidence_type": "chart", "data_points": run["points"], "unit": run["unit"], "sample_count": len(run["points"]),
            "measurement_source": f"{term} 비교 계산. {run['method']}", "measurement_environment": "클로드 코드 실행 도구의 리눅스 컨테이너",
        }
        assets.append(asset)
        images[f"visual_{len(assets)}"] = {
            **{k: asset[k] for k in ("origin", "teaching_role", "teaching_claim", "steps", "measurement_source")},
            "alt": f"{run['claim']} {run['title']} 막대 도표", **place(day, f"{name}-비교-도표")}
    visual = {"subject": found["subject"], "hook": hook, "motif": found["motif"], "weekday_profile": profile["profile"],
              "subject_terms": found["subject_terms"], "cover": cover, "assets": assets,
              "screenshot_unavailable_reason": "GitHub 실행 환경에서는 제품 화면을 직접 캡처할 수 없어 공식 문서의 절차를 글로 설명했다."}
    if toon:
        visual["toon"] = {
            "format": "it_explainer_comic", "series": "하루의 IT 원리툰", "character_id": rules.HARU_CHARACTER_ID,
            "character_version": rules.HARU_CHARACTER_VERSION, "character_name": rules.HARU_CHARACTER_NAME, "character_anchor": rules.HARU_CHARACTER_ANCHOR,
            "reference_asset": rules.HARU_REFERENCE_ASSET, "reference_sha256": rules.HARU_REFERENCE_SHA256, "panel_count": 4, "dialogue_mode": "image_bubbles"}
    return visual, images


# --- OpenAI --------------------------------------------------------------------------------

def key():
    return os.environ.get("OPENAI_API_KEY", "").strip()


class LostAnswer(writer.WriterError):
    """The request arrived but the answer did not, so the drawing may have been charged."""


def send(request, timeout=300):
    """Plain HTTP. Repeat only when nothing was made: a busy server, or a connection that failed before the request got through.
    Never print the key."""
    for wait in (5, 20, None):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return json.loads(response.read())
        except urllib.error.HTTPError as error:
            try:
                detail = json.loads(error.read())["error"]["message"]
            except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError):
                detail = ""
            detail = re.sub(r"\b(sk|org|proj)-[\w*-]+", r"\1-…", detail)[:300]
            if error.code in (401, 403):
                raise writer.WriterError(3, f"OPENAI_KEY_REJECTED {error.code} {detail}") from None
            if wait is None or (error.code != 429 and error.code < 500) or "quota" in detail or "billing" in detail:
                raise writer.WriterError(4, f"OPENAI_ERROR {error.code} {detail}") from None
        except urllib.error.URLError as error:  # urllib uses this only until the request has been sent
            if wait is None:
                raise writer.WriterError(4, f"OPENAI_ERROR {type(error.reason).__name__}") from None
        except (OSError, http.client.HTTPException, ValueError) as error:
            raise LostAnswer(4, f"OPENAI_LOST {type(error).__name__} 그림을 받기 전에 연결이 끊겼습니다.") from None
        time.sleep(wait)


def check():
    """Ask whether this key may use the image model. No drawing, no charge."""
    if not key():
        return "KEY_MISSING"
    send(urllib.request.Request(f"{API}/models/{MODEL}", headers={"Authorization": f"Bearer {key()}"}), timeout=30)
    return f"KEY_OK {MODEL}"


def multipart(fields, files):
    mark = uuid.uuid4().hex
    body = b"".join(f'--{mark}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in fields.items())
    for path in files:
        body += (f'--{mark}\r\nContent-Disposition: form-data; name="image[]"; filename="{path.name}"\r\n'
                 "Content-Type: image/png\r\n\r\n").encode() + path.read_bytes() + b"\r\n"
    return body + f"--{mark}--\r\n".encode(), f"multipart/form-data; boundary={mark}"


def paint(prompt, references, quality=QUALITY):
    """One paid drawing. Returns the PNG and what it cost."""
    body, kind = multipart({"model": MODEL, "prompt": prompt, "size": SIZE, "quality": quality, "output_format": "png", "n": 1}, references)
    answer = send(urllib.request.Request(f"{API}/images/edits", data=body, method="POST",
                                         headers={"Authorization": f"Bearer {key()}", "Content-Type": kind}))
    usage = answer.get("usage") or {}
    parts = usage.get("input_tokens_details") or {}
    image_in = parts.get("image_tokens", 0)
    text_in = parts.get("text_tokens", max(0, usage.get("input_tokens", 0) - image_in))
    cost = (text_in * TEXT_IN + image_in * IMAGE_IN + usage.get("output_tokens", 0) * IMAGE_OUT) / 1e6
    try:
        picture = base64.b64decode(answer["data"][0]["b64_json"])
    except (KeyError, IndexError, TypeError, ValueError):
        raise LostAnswer(4, "OPENAI_LOST 응답에 그림이 없습니다.") from None
    return picture, cost, f"입력 {usage.get('input_tokens', '?')} 출력 {usage.get('output_tokens', '?')}"


# --- review --------------------------------------------------------------------------------

def view(image, width):
    small = image.convert("RGB")
    small = small.resize((width, round(small.height * width / small.width)))
    out = io.BytesIO()
    small.save(out, "JPEG", quality=88)
    return {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": base64.b64encode(out.getvalue()).decode()}}


def review_schema():
    flag = {"type": "boolean"}
    return writer.obj({
        **{k: flag for k in QA}, "large_text": writer.arr(writer.TEXT), "phone_text": writer.arr(writer.TEXT), "haru_present": flag, "haru_match": flag, "print_match": flag,
        "object_first": flag, "crops_clear": flag, "anatomy_ok": flag, "brand_free": flag,
        "fix": {"type": "string", "description": "English. One sentence that tells the illustrator what to change. Empty when nothing is wrong."}})


REVIEW = """블로그 그림을 싣기 전에 검수합니다. 첫 그림은 원본, 둘째 그림은 휴대폰에서 보이는 크기입니다. 좋게 봐 주지 말고 보이는 대로 답합니다.
- topic_match: 그림의 물건과 행동이 주제를 말하는가
- caption_match: 그림이 설명 문장과 어긋나지 않는가. 물건의 개수, 방향, 순서가 반대이거나 이름표가 설명과 다른 물건에 붙어 있으면 false
- mobile_readable: 둘째 크기에서도 무엇을 하는 장면인지 보이는가
- not_generic: 다른 글에 그대로 써도 될 만큼 막연하면 false
- large_text, phone_text: 각 크기에서 읽히는 글자를 덩어리마다 그대로 옮긴다. 틀린 글자, 깨진 글자, 글자처럼 보이는 무늬도 보이는 대로 적는다. 없으면 빈 배열
- haru_present: 둥근 초록 안경을 쓴 성인 남성이 얼굴이 보이게 나오는가. 사람이 없거나 손만 보이면 false
- haru_match: 사람이 나오면 짧은 옆가르마 검은 머리, 둥근 초록 안경, 아이보리 겉옷의 성인 남성인가. 사람이 없으면 true
- print_match: 아이보리 종이에 색을 겹쳐 찍은 판화 질감인가. 매끈한 3D나 그라데이션이면 false
- object_first: 가장 먼저 보이는 것이 주제가 되는 물건인가
- crops_clear: 가운데를 정사각형으로 잘라도 물건을 알아볼 수 있는가
- anatomy_ok: 손가락, 팔, 물건의 구조가 이상하지 않은가
- brand_free: 실제 상표나 로고가 없는가"""


def same(a, b):
    """The same words, however the reader split or ordered the lines."""
    parts = lambda rows: sorted(compact(t) for t in rows if compact(t))
    return parts(a) == parts(b) or compact("".join(a)) == compact("".join(b))


def look(root, day, ask, picture, kind, record, topic, pixels=(), effort="low"):
    """Claude's honest reading of one drawing. Returns the flags and what still has to change."""
    from PIL import Image
    image = Image.open(io.BytesIO(picture))
    chart = record.get("origin") == "measured_chart"
    claim, wanted = record.get("teaching_claim") or record["visual_claim"], chart_texts(record) if chart else record.get("korean_labels", [])
    note = (f"주제: {topic}\n설명 문장: {claim}\n그림이 보여 줄 내용: {record.get('steps') or claim}\n그림 안에 있어야 할 글자: {' / '.join(wanted) or '없음. 글자가 하나도 없어야 함'}\n"
            f"그림의 쓰임: {'대표 그림' if kind == 'cover' else '계산한 값을 그린 막대 도표' if chart else '본문 그림'}")
    answer, _ = ask(root, day, "그림 검수", system=REVIEW, content=[view(image, 1216), view(image, 360), {"type": "text", "text": note}],
                    schema=review_schema(), effort=effort, max_tokens=4000 if effort == "low" else 8000)
    if chart:  # many short texts, so accept any grouping but miss none
        read = compact("".join(answer["large_text"]))
        text_ok, phone_ok = all(compact(t) in read for t in wanted), True
        need = [*QA]
    else:
        text_ok = same(answer["large_text"], wanted)
        phone_ok = not wanted or same(answer["phone_text"], answer["large_text"])
        need = [*QA, "print_match", "anatomy_ok", "brand_free"] + (["object_first", "crops_clear"] if kind == "cover" else ["haru_match"])
        if kind != "cover" and "character_id" in record:
            need.append("haru_present")
    wrong = [k for k in need if not answer[k]] + ([] if text_ok else ["text"]) + ([] if phone_ok else ["phone_text"])
    fixes = [PIXEL_FIX.get(code, "") for code in pixels]
    if not text_ok:
        fixes.append("Remove every letter, digit and letter-like mark." if not wanted else "Spell the Korean text exactly as given, once, and write nothing else.")
    if not phone_ok:
        fixes.append("Make the lettering twice as large.")
    if "haru_present" in wrong:
        fixes.append("Show Haru himself with his face visible.")
    if answer["fix"] and wrong:
        fixes.append(answer["fix"])
    return {**answer, "text_ok": text_ok, "phone_ok": phone_ok}, [*wrong, *pixels], " ".join(filter(None, fixes))


def with_fix(prompt, fix):
    fix = plain_scene(fix)
    return f"{prompt} Important: {fix}" if fix else prompt


def drawn(root, day, ask, spend, guard, name, plan, record, references, topic):
    """One accepted drawing. Each paid picture is saved before anyone judges it, and the tries are counted across runs."""
    from PIL import Image
    folder = root / ".local-drafts/cloud" / day
    path = folder / "pictures.json"
    log = writer.read(path) if path.exists() else {}
    tries, lost = log.setdefault(name, []), False
    while not tries or tries[-1].get("wrong", True):
        if not tries or "wrong" in tries[-1]:
            if len(tries) >= TRIES:
                raise writer.WriterError(5, f"IMAGE_REJECTED {name}을 {TRIES}번 그렸지만 검수를 통과하지 못했습니다: {', '.join(tries[-1]['wrong'])}")
            guard()
            fix, turn = tries[-1]["fix"] if tries else "", len(tries) + 1
            prompt = with_fix(plan["generation_prompt"], fix)
            try:
                picture, cost, detail = paint(prompt, references, RETRY_QUALITY if tries else QUALITY)
            except LostAnswer:
                spend(root, day, "그림", LOST_USD, f"{name} {turn}번째 응답 끊김, 금액은 가정")
                tries.append({"prompt": prompt, "wrong": ["lost"], "fix": fix})
                writer.save(path, log)
                if lost or len(tries) >= TRIES:  # twice in one run is an outage, so leave it to the next run
                    raise
                lost = True
                continue
            folder.mkdir(parents=True, exist_ok=True)
            (folder / f"{name}-{turn}.png").write_bytes(picture)
            spend(root, day, "그림", cost, f"{name} {turn}번째 {detail}")
            tries.append({"prompt": prompt})
            writer.save(path, log)
        picture = (folder / f"{name}-{len(tries)}.png").read_bytes()
        pixels = []
        if name == "cover":
            with Image.open(io.BytesIO(picture)) as opened:
                pixels = haru_print.pixel_reasons(opened)
        seen, wrong, fix = look(root, day, ask, picture, name, record, topic, pixels)
        tries[-1].update(seen=seen, wrong=wrong, fix=fix)
        writer.save(path, log)
        if wrong:
            print(f"{name} 다시 그려야 합니다: {', '.join(wrong)}")
    return (folder / f"{name}-{len(tries)}.png").read_bytes(), tries[-1]["prompt"], tries[-1]["seen"]


def draw(root, day, ask, spend, guard):
    """Make the missing pictures. Finished ones are kept, so a second run only pays for the rest."""
    path = root / "data/days" / f"{day}.json"
    source = writer.read(path)
    visual, images, topic = source["visual"], source["images"], source["editorial"]["reader_question"]
    haru, texture = root / rules.HARU_REFERENCE_ASSET, root / haru_print.REFERENCE
    toon = "toon" in visual
    for name, record in images.items():
        plan = visual["cover"] if name == "cover" else visual["assets"][int(name[7:]) - 1]
        target = root / record["path"]
        if target.exists() and record.get("qa"):
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        if record["origin"] == "measured_chart":
            out = io.BytesIO()
            chart(plan).save(out, "PNG")
            picture = out.getvalue()
            for last in (False, True):  # a second reading, because the first one may have misread a digit
                seen, wrong, _ = look(root, day, ask, picture, name, plan, topic, effort="medium" if last else "low")
                if not wrong:
                    break
                if last:  # the numbers and the sentence disagree, so drawing again would not help
                    raise writer.WriterError(5, f"CHART_REJECTED {name} 도표와 설명이 맞지 않습니다: {', '.join(wrong)} {seen['fix']}")
        else:
            references = [texture] if not toon else [haru, texture] if name != "cover" else [texture, haru]
            picture, prompt, seen = drawn(root, day, ask, spend, guard, name, plan, record, references, topic)
            plan["generation_prompt"] = record["generation_prompt"] = prompt
            if name == "cover":
                visual["print_review"] = {"print_match": seen["print_match"], "no_text": seen["text_ok"],
                                          "object_first": seen["object_first"], "crops_clear": seen["crops_clear"]}
            elif toon:
                record.update(dialogue_text_verified=seen["text_ok"], dialogue_mobile_verified=seen["phone_ok"])
        target.write_bytes(picture)
        plan["qa"] = record["qa"] = {**{k: seen[k] for k in QA}, "text_reviewed": seen["text_ok"]}
        writer.save(path, source)


def sign_cover(source):
    """Tie the recorded review to the exact cover file that was optimized."""
    source["visual"]["print_review"].update(cover_sha256=source["images"]["cover"]["sha256"], reference_sha256=haru_print.REFERENCE_SHA)


# --- chart ---------------------------------------------------------------------------------

def number(value):
    return f"{value:,.10g}"


def chart_texts(plan):
    """Everything that is written on the chart."""
    points = plan["data_points"]
    return [plan["label"], *(p["label"] for p in points), *(f"{number(p['value'])}{plan['unit']}" for p in points), f"직접 계산한 값 {len(points)}개"]


def chart(plan):
    """One series, one color, values at the bar ends. Large enough for a 360 px phone."""
    from PIL import Image, ImageDraw, ImageFont
    from .generate_editorial_images import find_font
    points = plan["data_points"]
    bold, regular = find_font(bold=True), find_font()
    title, label, note = ImageFont.truetype(bold, 52), ImageFont.truetype(bold, 42), ImageFont.truetype(regular, 32)
    row, top, margin = 104, 170, 56
    image = Image.new("RGB", (1200, max(560, top + row * len(points) + 96)), PAPER)
    pen = ImageDraw.Draw(image)
    pen.text((margin, 52), plan["label"], font=title, fill=INK)
    values = [f"{number(p['value'])}{plan['unit']}" for p in points]
    left = margin + max(pen.textlength(p["label"], font=label) for p in points) + 28
    room = 1200 - margin - max(pen.textlength(v, font=label) for v in values) - 24 - left
    if room < 220:
        raise writer.WriterError(5, "CHART_TOO_WIDE 도표의 이름이나 값이 너무 깁니다.")
    if min(p["value"] for p in points) < 0:
        raise writer.WriterError(5, "CHART_NEGATIVE 음수가 있는 값은 막대로 비교하지 않습니다.")
    most = max(p["value"] for p in points) or 1
    pen.line((left, top - 8, left, top + row * len(points) - 16), fill=RULE, width=3)
    for i, (point, value) in enumerate(zip(points, values)):
        y, width = top + row * i, max(4, room * point["value"] / most)
        pen.text((left - 28, y + 32), point["label"], font=label, fill=INK, anchor="rm")
        pen.rounded_rectangle((left, y + 4, left + width, y + 60), radius=8, fill=BAR, corners=(False, True, True, False))
        pen.text((left + width + 24, y + 32), value, font=label, fill=INK, anchor="lm")
    pen.text((margin, image.height - 72), chart_texts(plan)[-1], font=note, fill=MUTED)
    return image
