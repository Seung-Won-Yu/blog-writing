"""Shared print direction for new work. Old publications keep their original assets."""
from datetime import date
from hashlib import sha256
from pathlib import Path

START = "2026-12-22"
REFERENCE = "editorial/haru/haru-print.png"
REFERENCE_SHA = "8e8bc4b2cdb0c23c3c14bf154dc6ff9a9cfc3f365f5ae988bebea89a50b7c226"
FAMILIES = ("flat_illustration", "ink_drawing", "tactile_paper", "macro_object")
ANCHOR = (
    "Haru print. Korean editorial illustration on ivory stock, deep ink navy or pine shadows. "
    "Three to four saturated spot inks per scene, with a single sun-yellow, vermilion or mint accent. "
    "Hand-pulled print, toothy colored-pencil strokes and subtle uneven pigment on broad shapes. "
    "One recognizable silhouette, directional light. Keep text and diagram paths crisp. "
    "No glossy 3D, vector icon sets, stock photos or synthetic gradients."
)
COVER = (
    "Use case: stylized-concept. Asset intent: editorial-scene. " + ANCHOR +
    " Use supplied reference solely as a print texture and style reference. "
    "Make ONE standalone full-bleed horizontal 1.91:1 illustration, no grid, collage, labels, "
    "lettering, border, or watermark. Center action within central 55% width and 70% height "
    "so it survives thumbnail cropping. No letters, digits or captions, only clear physical objects, "
    "no multi panel."
)
OBJECT_FIRST = "Keep the object central and large. Haru is a secondary observer at the edge."
REVIEW_KEYS = ("print_match", "no_text", "object_first", "crops_clear")


def active(identity):
    return identity.publish_date >= START and identity.content_type in {
        "daily_news", "automation_case", "evergreen_guide"
    }


def cover_prefix(identity):
    if identity.content_type == "daily_news" and date.fromisoformat(identity.publish_date).weekday() == 1:
        from .editorial_quality import HARU_CHARACTER_ANCHOR

        return (f"{COVER} {OBJECT_FIRST} Character anchor: {HARU_CHARACTER_ANCHOR}. "
                "No text, no letters, no labels, no speech bubbles.")
    return COVER


def _record(value):
    return value if isinstance(value, dict) else {}


def print_reasons(source, identity, *, final=False):
    if not active(identity):
        return []
    visual = _record(source.get("visual"))
    images = _record(source.get("images"))
    plan = _record(visual.get("cover"))
    prefix = cover_prefix(identity) + " "
    prompt = plan.get("generation_prompt")
    issues = []
    if (plan.get("render_family") not in FAMILIES or plan.get("korean_labels", []) != []
            or plan.get("origin") != "imagegen" or not isinstance(prompt, str)
            or not prompt.startswith(prefix) or not prompt[len(prefix):].strip()):
        issues.append("haru_cover_brief")
    if final:
        cover = _record(images.get("cover"))
        if (cover.get("origin") != "imagegen" or cover.get("generation_prompt") != prompt
                or cover.get("render_family") != plan.get("render_family")
                or cover.get("korean_labels", []) != []):
            issues.append("haru_cover_mismatch")
    for n, item in enumerate(visual.get("assets") or [], 1):
        brief = _record(item)
        image = _record(images.get(f"visual_{n}"))
        if brief.get("origin") == "imagegen" or (final and image.get("origin") == "imagegen"):
            text = brief.get("generation_prompt")
            if (not isinstance(text, str) or ANCHOR not in text
                    or (final and text != image.get("generation_prompt"))):
                issues.append(f"haru_body_prompt:visual_{n}")
    return issues


def reference_ok(root):
    ref = Path(root) / REFERENCE
    return ref.is_file() and sha256(ref.read_bytes()).hexdigest() == REFERENCE_SHA


def pixel_reasons(image):
    """Reject gross outliers, not a classifier for subject, lettering or medium."""
    from PIL import ImageChops, ImageFilter, ImageOps, ImageStat

    small = image.convert("RGB").resize((600, 315))
    saturation = small.convert("HSV").getchannel("S").histogram()
    gray = small.convert("L")
    grain = ImageChops.difference(gray, gray.filter(ImageFilter.GaussianBlur(1))).histogram()
    center = ImageOps.fit(gray, (66, 66))
    # Allow headroom below the approved series minima (17.9%, 29%, 36).
    issues = []
    if sum(saturation[96:]) < 0.12 * sum(saturation):
        issues.append("haru_muted_cover")
    if sum(grain[2:17]) < 0.20 * sum(grain):
        issues.append("haru_flat_surface")
    if ImageStat.Stat(center).stddev[0] < 26:
        issues.append("haru_low_crop_contrast")
    return issues


def review_reasons(source, digest):
    review = _record(_record(source.get("visual")).get("print_review"))
    if (review.get("cover_sha256") != digest
            or review.get("reference_sha256") != REFERENCE_SHA
            or any(review.get(k) is not True for k in REVIEW_KEYS)):
        return ["haru_visual_review_required"]
    return []
