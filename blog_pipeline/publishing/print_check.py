"""Print briefing and local contact sheet. Neither command grants visual approval."""
import argparse
import hashlib
import json
from datetime import date
from pathlib import Path

from PIL import Image, ImageOps

from . import haru_print
from .draft_identity import resolve_draft_identity
from .editorial_format import image_kinds_for_day
from .editorial_quality import HARU_REFERENCE_ASSET, HARU_REFERENCE_SHA256
from .optimize_images import ROOT, _draft_asset_path, inspect_draft_images


def brief(identity, root=ROOT):
    if not haru_print.reference_ok(root):
        raise ValueError("haru_reference_invalid")
    refs = [haru_print.REFERENCE]
    if identity.content_type == "daily_news" and date.fromisoformat(identity.publish_date).weekday() == 1:
        if hashlib.sha256((root / HARU_REFERENCE_ASSET).read_bytes()).hexdigest() != HARU_REFERENCE_SHA256:
            raise ValueError("haru_character_reference_invalid")
        refs.append(HARU_REFERENCE_ASSET)
    folder = (root / identity.source).parent
    if folder.name == "extra":
        folder = folder.parent
    recent = []
    for path in sorted(folder.glob("????-??-??.json"), reverse=True):
        if path.stem >= identity.publish_date:
            continue
        item = json.loads(path.read_text(encoding="utf-8"))
        if identity.content_type == "automation_case":
            meta = root / "docs/tistory" / f"{path.stem}-automation.json"
            if not meta.exists() or not json.loads(meta.read_text(encoding="utf-8")).get("publish_ready"):
                continue
        recent.append(item.get("visual", {}).get("cover", {}).get("render_family"))
        if len(recent) == 3:
            break
    return {
        "references": refs, "cover_prefix": haru_print.cover_prefix(identity),
        "body_anchor": haru_print.ANCHOR, "recent": recent,
        "options": [family for family in haru_print.FAMILIES if family not in recent],
    }


def proof(identity, root=ROOT):
    source = json.loads((root / identity.source).read_text(encoding="utf-8"))
    report = inspect_draft_images(identity.draft_id, root=root)
    if not haru_print.active(identity):
        raise ValueError("기존 글은 최초 발행 당시의 이미지 기준으로 검사하세요.")
    paths = [_draft_asset_path(root, identity.draft_id, source["images"][k]["path"])
             for k in image_kinds_for_day(source)]
    # Render only disposable QA previews. Never rewrite the final artwork.
    layers = []
    with Image.open(root / haru_print.REFERENCE) as sheet:
        layers.append((sheet.resize((450, 302)), 12, 12))
    with Image.open(paths[0]) as cover:
        layers.append((cover.resize((576, 302)), 474, 12))
        for x, w, h in [(12, 365, 226), (392, 226, 119), (633, 98, 79),
                        (746, 93, 77), (854, 97, 97), (966, 66, 66)]:
            layers.append((ImageOps.fit(cover, (w, h)), x, 326))
    y = 566
    for index, path in enumerate(paths[1:]):
        with Image.open(path) as image:
            preview = ImageOps.contain(image, (390, 520))
        layers.append((preview, 12 + 530 * (index % 2), y + 534 * (index // 2)))
    canvas = Image.new("RGB", (1062, max(top + im.height for im, _, top in layers) + 12), "#f3f5f2")
    for image, x, top in layers:
        canvas.paste(image, (x, top))
    target = root / ".local-drafts/print-qa" / f"{identity.draft_id}.png"
    target.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(target)
    # The editor must inspect the crops and complete the checklist in the draft.
    return {
        "inspect": str(target.relative_to(root)), "reasons": report["reasons"],
        "review_template": {
            "cover_sha256": hashlib.sha256(paths[0].read_bytes()).hexdigest(),
            "reference_sha256": haru_print.REFERENCE_SHA,
            **dict.fromkeys(haru_print.REVIEW_KEYS, False),
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("brief", "proof", "check"))
    parser.add_argument("draft_id")
    args = parser.parse_args()
    try:
        identity = resolve_draft_identity(args.draft_id)
        if args.action == "brief":
            result = brief(identity)
        elif args.action == "proof":
            result = proof(identity)
        else:
            result = inspect_draft_images(identity.draft_id)
    except (OSError, TypeError, ValueError, KeyError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return int(any(r != "haru_visual_review_required" or args.action != "proof"
                   for r in result.get("reasons", [])))


if __name__ == "__main__":
    raise SystemExit(main())
