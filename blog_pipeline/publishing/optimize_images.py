"""Normalize daily editorial images before they enter Git history."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import io
import json
import re
import shutil
import tempfile
import unicodedata
from pathlib import Path
from urllib.parse import unquote, urlsplit, urlunsplit
from zoneinfo import ZoneInfo

from PIL import Image, ImageChops, ImageOps

from blog_pipeline.collection.news_pipeline import validate_day_id
from . import haru_print
from .draft_identity import resolve_draft_identity
from .editorial_format import image_kinds_for_day, is_lead_story
from .editorial_quality import measurement_digest


ROOT = Path(__file__).resolve().parents[2]
IMAGE_SIZE = (1200, 630)
IMAGE_FILE_BUDGET = 256 * 1024
IMAGE_SET_BUDGET = 1024 * 1024
LEAD_IMAGE_SET_BUDGET = 2 * 1024 * 1024
IMAGE_POLICY = "webp-v1"
NATIVE_IMAGE_POLICY = "webp-v2"
NATIVE_IMAGE_POLICY_START = dt.date(2026, 10, 26)
MIN_COVER_RETAINED_AREA = 0.80
IMAGE_POLICY_START = dt.date(2026, 7, 16)
IMAGE_CONTENT_POLICY_START = dt.date(2026, 7, 19)
QUALITY_STEPS = tuple(range(82, 9, -4))
# Drawings are saved light: every published picture stays in the git history for good.
# Below LIGHT_QUALITY_FLOOR the pencil texture smears, so only the hard budget may go lower.
LIGHT_IMAGE_TARGET = 90 * 1024
LIGHT_QUALITY_START = 74
LIGHT_QUALITY_FLOOR = 62
SHARP_ORIGINS = {"capture", "annotated_capture", "measured_chart"}  # small text must stay crisp
MIN_CAPTURE_CONTENT_WIDTH_RATIO = 0.18


def _atomic_write_json(path, value):
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    temporary.replace(path)


def _safe_asset_path(root, value):
    root = Path(root).resolve()
    path = (root / str(value or "")).resolve()
    try:
        path.relative_to(root)
    except ValueError as exc:
        raise ValueError(f"asset path escapes repository: {value}") from exc
    return path


def _draft_asset_path(root, draft_id, value):
    path = _safe_asset_path(root, value)
    expected = (
        Path(root).resolve()
        / "docs"
        / "tistory"
        / "assets"
        / str(draft_id)
    ).resolve()
    try:
        path.relative_to(expected)
    except ValueError as exc:
        raise ValueError(
            f"image is outside draft asset namespace {draft_id}: {value}"
        ) from exc
    return path


def _webp_url(value):
    parts = urlsplit(str(value or ""))
    path = str(Path(parts.path).with_suffix(".webp"))
    return urlunsplit((parts.scheme, parts.netloc, path, parts.query, parts.fragment))


def _file_sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _path_collision_key(path):
    return unicodedata.normalize("NFC", str(Path(path).resolve())).casefold()


def _as_int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _capture_content_width_ratio(image):
    """Estimate whether a capture is a thin full-page sliver on a blank canvas."""
    rgb = image.convert("RGB")
    corner_size = max(1, min(rgb.size) // 50)
    corner_boxes = (
        (0, 0, corner_size, corner_size),
        (rgb.width - corner_size, 0, rgb.width, corner_size),
        (0, rgb.height - corner_size, corner_size, rgb.height),
        (
            rgb.width - corner_size,
            rgb.height - corner_size,
            rgb.width,
            rgb.height,
        ),
    )
    samples = []
    for box in corner_boxes:
        resized = rgb.crop(box).resize((1, 1), Image.Resampling.BOX)
        samples.append(resized.getpixel((0, 0)))
    background = tuple(
        sorted(sample[channel] for sample in samples)[len(samples) // 2]
        for channel in range(3)
    )
    difference = ImageChops.difference(rgb, Image.new("RGB", rgb.size, background))
    mask = difference.convert("L").point(lambda value: 255 if value >= 18 else 0)
    bounds = mask.getbbox()
    if not bounds:
        return 0.0
    return (bounds[2] - bounds[0]) / rgb.width


def save_bounded_webp(
    image,
    target,
    max_bytes=IMAGE_FILE_BUDGET,
    *,
    preserve_full_frame=False,
    target_size=IMAGE_SIZE,
    light=False,
):
    """Write a bounded WebP without stretching the source proportions.

    ``light`` starts lower and keeps lowering the quality until the drawing meets
    LIGHT_IMAGE_TARGET, stopping at LIGHT_QUALITY_FLOOR.
    """
    source = image.convert("RGB")
    if preserve_full_frame:
        contained = ImageOps.contain(
            source, target_size, method=Image.Resampling.LANCZOS
        )
        normalized = Image.new("RGB", target_size, "#fcfbf7")
        normalized.paste(
            contained,
            ((target_size[0] - contained.width) // 2, (target_size[1] - contained.height) // 2),
        )
    else:
        normalized = ImageOps.fit(
            source, target_size, method=Image.Resampling.LANCZOS
        )
    payload = None
    selected_quality = None
    for quality in QUALITY_STEPS:
        if light and quality > LIGHT_QUALITY_START:
            continue
        buffer = io.BytesIO()
        normalized.save(buffer, "WEBP", quality=quality, method=6)
        candidate = buffer.getvalue()
        if len(candidate) <= max_bytes:
            payload = candidate
            selected_quality = quality
            if not light or len(candidate) <= LIGHT_IMAGE_TARGET or quality <= LIGHT_QUALITY_FLOOR:
                break
    if payload is None:
        raise ValueError(
            f"image cannot fit {max_bytes} byte budget at {target_size[0]}x{target_size[1]}"
        )

    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(target.name + ".tmp")
    temporary.write_bytes(payload)
    temporary.replace(target)
    return {"bytes": len(payload), "quality": selected_quality}


def native_target_size(kind, source_size):
    """Require a composed cover; keep explanation/capture aspect ratios."""
    width, height = source_size
    ratio = width / height
    if kind == "cover":
        target_ratio = IMAGE_SIZE[0] / IMAGE_SIZE[1]
        retained = min(ratio / target_ratio, target_ratio / ratio)
        if retained < MIN_COVER_RETAINED_AREA:
            raise ValueError("cover aspect ratio requires recomposition; do not add letterbox padding")
        return IMAGE_SIZE
    target_height = round(1200 / ratio)
    if not 480 <= target_height <= 1600:
        raise ValueError("body image aspect ratio is too thin or tall; recompose or split it")
    return (1200, target_height)


def _letterbox_fraction(image):
    """Detect flat full-width edge bands, not the subject's subjective quality."""
    rgb = image.convert("RGB")
    bands = 0
    for rows in (range(rgb.height), range(rgb.height - 1, -1, -1)):
        for y in rows:
            extrema = rgb.crop((0, y, rgb.width, y + 1)).getextrema()
            if any(high - low > 3 for low, high in extrema):
                break
            bands += 1
    return min(1.0, bands / rgb.height)


def optimize_draft_images(draft_id, *, root=ROOT, preserve_sources=False):
    """Convert one daily or weekly automation image set to bounded WebP files."""
    identity = resolve_draft_identity(draft_id)
    root = Path(root).resolve()
    day_path = root / identity.source
    if not day_path.is_file():
        raise FileNotFoundError(f"draft not found: {day_path}")
    day = json.loads(day_path.read_text(encoding="utf-8"))
    resolve_draft_identity(identity.draft_id, day)
    native_policy = (
        dt.date.fromisoformat(identity.publish_date) >= NATIVE_IMAGE_POLICY_START
        or day.get("generation", {}).get("image_policy") == NATIVE_IMAGE_POLICY
    )
    image_policy = NATIVE_IMAGE_POLICY if native_policy else IMAGE_POLICY
    images = day.get("images")
    if not isinstance(images, dict):
        raise ValueError("day images must be an object")

    original_paths = []
    total_bytes = 0
    required_image_kinds = image_kinds_for_day(day)
    source_paths = []
    target_paths = []
    source_digests = []
    for kind in required_image_kinds:
        asset = images.get(kind)
        if not isinstance(asset, dict):
            raise ValueError(f"missing image asset: {kind}")
        source = _draft_asset_path(root, identity.draft_id, asset.get("path"))
        if not source.is_file():
            raise FileNotFoundError(f"missing image file: {source}")
        source_paths.append(source)
        target_paths.append(source.with_suffix(".webp"))
        source_digests.append(_file_sha256(source))
    if (
        len({_path_collision_key(path) for path in source_paths}) != len(source_paths)
        or len({_path_collision_key(path) for path in target_paths}) != len(target_paths)
        or len(set(source_digests)) != len(source_digests)
    ):
        raise ValueError("image source, content, and WebP target must be unique")

    with tempfile.TemporaryDirectory(
        prefix=".image-optimize-", dir=root
    ) as temporary_directory:
        stage_root = Path(temporary_directory)
        staged_outputs = []
        for index, kind in enumerate(required_image_kinds):
            asset = images.get(kind)
            if not isinstance(asset, dict):
                raise ValueError(f"missing image asset: {kind}")
            source = _draft_asset_path(
                root, identity.draft_id, asset.get("path")
            )
            if not source.is_file():
                raise FileNotFoundError(f"missing image file: {source}")
            target = source.with_suffix(".webp")
            with Image.open(source) as opened:
                opened.load()
                target_size = native_target_size(kind, opened.size) if native_policy else IMAGE_SIZE
                if native_policy and kind == "cover" and _letterbox_fraction(opened) > 0.20:
                    raise ValueError("cover has excessive letterbox padding; recompose it")
                if native_policy and asset.get("origin") in {"capture", "annotated_capture"} and opened.width < 960:
                    raise ValueError("capture resolution is too small; recapture instead of enlarging text")
                is_compliant = (
                    source == target
                    and opened.format == "WEBP"
                    and opened.size == target_size
                    and source.stat().st_size <= IMAGE_FILE_BUDGET
                    and day.get("generation", {}).get("image_policy") == image_policy
                )
                source_image = None if is_compliant else opened.copy()
            if is_compliant:
                result = {
                    "bytes": source.stat().st_size,
                    "quality": asset.get("quality"),
                }
                digest_path = source
            else:
                staged_target = stage_root / f"{index:02d}-{target.name}"
                preserve_full_frame = (
                    not native_policy and is_lead_story(day)
                    and asset.get("origin") not in {"capture", "annotated_capture"}
                )
                result = save_bounded_webp(
                    source_image,
                    staged_target,
                    preserve_full_frame=preserve_full_frame,
                    target_size=target_size,
                    light=native_policy and asset.get("origin") not in SHARP_ORIGINS,
                )
                staged_outputs.append((staged_target, target))
                digest_path = staged_target
            total_bytes += result["bytes"]
            asset.update(
                {
                    "path": target.relative_to(root).as_posix(),
                    "url": _webp_url(asset.get("url")),
                    "width": target_size[0],
                    "height": target_size[1],
                    "format": "webp",
                    "bytes": result["bytes"],
                    "quality": result["quality"],
                    "sha256": _file_sha256(digest_path),
                }
            )
            if asset.get("origin") in {"capture", "annotated_capture"}:
                asset["capture_sha256"] = asset["sha256"]
            if asset.get("origin") == "measured_chart":
                visual = day.get("visual") if isinstance(day.get("visual"), dict) else {}
                briefs = visual.get("assets") if isinstance(visual.get("assets"), list) else []
                try:
                    visual_index = int(kind.removeprefix("visual_")) - 1
                    brief = briefs[visual_index]
                except (ValueError, IndexError, TypeError):
                    raise ValueError(f"missing measured chart brief: {kind}")
                asset["measurement_sha256"] = measurement_digest(brief)
            if source != target:
                original_paths.append(source)

        set_budget = LEAD_IMAGE_SET_BUDGET if is_lead_story(day) else IMAGE_SET_BUDGET
        output_digests = [
            str(images[kind].get("sha256") or "") for kind in required_image_kinds
        ]
        if len(set(output_digests)) != len(output_digests):
            raise ValueError("optimized image content must be unique")
        if total_bytes > set_budget:
            raise ValueError(
                f"draft image set exceeds {set_budget} bytes: {total_bytes}"
            )
        generation = day.setdefault("generation", {})
        generation["image_policy"] = image_policy

        backups = []
        created_targets = []
        try:
            for index, (staged_target, target) in enumerate(staged_outputs):
                target.parent.mkdir(parents=True, exist_ok=True)
                if target.exists():
                    backup = stage_root / f"backup-{index:02d}-{target.name}"
                    shutil.copy2(target, backup)
                    backups.append((backup, target))
                else:
                    created_targets.append(target)
                staged_target.replace(target)
            _atomic_write_json(day_path, day)
        except Exception:
            for target in created_targets:
                target.unlink(missing_ok=True)
            for backup, target in reversed(backups):
                shutil.copy2(backup, target)
            day_path.with_name(day_path.name + ".tmp").unlink(missing_ok=True)
            raise
    if not preserve_sources:
        for path in original_paths:
            path.unlink(missing_ok=True)
    return {
        "day": identity.publish_date,
        "draft_id": identity.draft_id,
        "publish_date": identity.publish_date,
        "total_bytes": total_bytes,
        "images": images,
    }


def optimize_day_images(day_id, *, root=ROOT, preserve_sources=False):
    """Backward-compatible strict daily image optimizer."""
    day_id = validate_day_id(day_id)
    return optimize_draft_images(
        day_id, root=root, preserve_sources=preserve_sources
    )


def inspect_draft_images(draft_id, *, root=ROOT):
    """Check one draft image policy using committed paths and file sizes."""
    identity = resolve_draft_identity(draft_id)
    root = Path(root).resolve()
    day_path = root / identity.source
    day = json.loads(day_path.read_text(encoding="utf-8"))
    resolve_draft_identity(identity.draft_id, day)
    reasons = haru_print.print_reasons(day, identity, final=True)
    strict_content = dt.date.fromisoformat(identity.publish_date) >= IMAGE_CONTENT_POLICY_START
    raw_generation = day.get("generation")
    generation = raw_generation if isinstance(raw_generation, dict) else {}
    if raw_generation is not None and not isinstance(raw_generation, dict):
        reasons.append("invalid_image_manifest")
    native_policy = generation.get("image_policy") == NATIVE_IMAGE_POLICY
    if generation.get("image_policy") not in {IMAGE_POLICY, NATIVE_IMAGE_POLICY}:
        reasons.append("missing_image_policy")
    if dt.date.fromisoformat(identity.publish_date) >= NATIVE_IMAGE_POLICY_START and not native_policy:
        reasons.append("missing_native_image_policy")
    images = day.get("images") if isinstance(day.get("images"), dict) else {}
    total_bytes = 0
    inspected_paths = []
    inspected_urls = []
    inspected_digests = []
    for kind in image_kinds_for_day(day):
        asset = images.get(kind)
        if not isinstance(asset, dict):
            reasons.append(f"missing_image:{kind}")
            continue
        try:
            path = _draft_asset_path(
                root, identity.draft_id, asset.get("path")
            )
        except ValueError:
            reasons.append(f"foreign_image_path:{kind}")
            continue
        if path.suffix.lower() != ".webp":
            reasons.append(f"non_webp_image:{kind}")
        if not path.is_file():
            reasons.append(f"missing_image_file:{kind}")
            continue
        size = path.stat().st_size
        total_bytes += size
        if size > IMAGE_FILE_BUDGET:
            reasons.append(f"oversized_image:{kind}")
        if strict_content:
            try:
                with Image.open(path) as opened:
                    opened.load()
                    actual_format = opened.format
                    actual_size = opened.size
                    if kind == "cover" and haru_print.active(identity):
                        if not haru_print.reference_ok(root):
                            reasons.append("haru_reference_invalid")
                        if actual_size == IMAGE_SIZE:
                            reasons.extend(haru_print.pixel_reasons(opened))
                    cover_padding = _letterbox_fraction(opened) if native_policy and kind == "cover" else 0.0
                    grayscale = opened.convert("L")
                    grayscale_extrema = grayscale.getextrema()
                    grayscale_entropy = grayscale.entropy()
                    capture_width_ratio = (
                        _capture_content_width_ratio(opened)
                        if asset.get("origin") in {"capture", "annotated_capture"}
                        else None
                    )
            except (OSError, ValueError):
                reasons.append(f"invalid_image_file:{kind}")
                continue
            if actual_format != "WEBP":
                reasons.append(f"invalid_image_format:{kind}")
            valid_dimensions = (
                actual_size == IMAGE_SIZE if kind == "cover" or not native_policy
                else actual_size[0] == 1200 and 480 <= actual_size[1] <= 1600
            )
            if not valid_dimensions:
                reasons.append(f"invalid_image_dimensions:{kind}")
            if cover_padding > 0.20:
                reasons.append(f"letterboxed_cover:{kind}")
            if (
                grayscale_extrema[1] - grayscale_extrema[0] < 12
                or grayscale_entropy < 0.2
            ):
                reasons.append(f"low_information_image:{kind}")
            if (
                capture_width_ratio is not None
                and capture_width_ratio < MIN_CAPTURE_CONTENT_WIDTH_RATIO
            ):
                reasons.append(f"narrow_capture_content:{kind}")
            if (
                str(asset.get("format") or "").casefold() != "webp"
                or _as_int(asset.get("width")) != actual_size[0]
                or _as_int(asset.get("height")) != actual_size[1]
                or _as_int(asset.get("bytes")) != size
            ):
                reasons.append(f"image_metadata_mismatch:{kind}")
            alt = " ".join(str(asset.get("alt") or "").split())
            if len(alt) < 20 or not re.search(r"[가-힣]", alt):
                reasons.append(f"missing_image_alt:{kind}")
            filename = path.name
            if not re.search(r"[가-힣]", filename):
                reasons.append(f"generic_image_filename:{kind}")
            parsed_url = urlsplit(str(asset.get("url") or ""))
            url_filename = Path(unquote(parsed_url.path)).name
            if (
                parsed_url.scheme.lower() not in {"http", "https"}
                or not parsed_url.netloc
                or url_filename != filename
            ):
                reasons.append(f"image_url_mismatch:{kind}")
            actual_digest = _file_sha256(path)
            if str(asset.get("sha256") or "").lower() != actual_digest:
                reasons.append(f"image_digest_mismatch:{kind}")
            inspected_paths.append(_path_collision_key(path))
            inspected_urls.append(
                unicodedata.normalize("NFC", str(asset.get("url") or "")).casefold()
            )
            if kind == "cover" and haru_print.active(identity):
                reasons.extend(haru_print.review_reasons(day, actual_digest))
            inspected_digests.append(actual_digest)
    if (
        len(set(inspected_paths)) != len(inspected_paths)
        or len(set(inspected_urls)) != len(inspected_urls)
        or len(set(inspected_digests)) != len(inspected_digests)
    ):
        reasons.append("duplicate_image_asset")
    set_budget = LEAD_IMAGE_SET_BUDGET if is_lead_story(day) else IMAGE_SET_BUDGET
    if total_bytes > set_budget:
        reasons.append("oversized_image_set")
    return {
        "day": identity.publish_date,
        "draft_id": identity.draft_id,
        "publish_date": identity.publish_date,
        "total_bytes": total_bytes,
        "reasons": list(dict.fromkeys(reasons)),
    }


def inspect_day_images(day_id, *, root=ROOT):
    """Backward-compatible strict daily image inspection."""
    day_id = validate_day_id(day_id)
    return inspect_draft_images(day_id, root=root)


def _check_all(root):
    failures = []
    checked = 0
    roots = (
        (Path(root) / "data" / "days", ""),
        (Path(root) / "data" / "days" / "extra", "-extra"),
        (Path(root) / "data" / "automation_cases", "-automation"),
        (Path(root) / "data" / "guides", "-guide"),
        (Path(root) / "data" / "project_logs", "-project"),
    )
    sources = []
    for source_root, suffix in roots:
        sources.extend(
            (path, f"{path.stem}{suffix}")
            for path in source_root.glob("*.json")
        )
    for path, draft_id in sorted(sources, key=lambda item: item[1]):
        try:
            day = json.loads(path.read_text(encoding="utf-8"))
            identity = resolve_draft_identity(draft_id, day)
            publish_date = dt.date.fromisoformat(identity.publish_date)
        except (OSError, TypeError, ValueError):
            failures.append(
                {
                    "day": path.stem,
                    "draft_id": draft_id,
                    "total_bytes": 0,
                    "reasons": ["invalid_draft_json"],
                }
            )
            continue
        generation = day.get("generation") if isinstance(day.get("generation"), dict) else {}
        if (
            publish_date < IMAGE_POLICY_START
            and generation.get("image_policy") not in {IMAGE_POLICY, NATIVE_IMAGE_POLICY}
        ):
            continue
        checked += 1
        try:
            result = inspect_draft_images(draft_id, root=root)
        except (
            OSError,
            AttributeError,
            KeyError,
            IndexError,
            TypeError,
            ValueError,
            OverflowError,
        ):
            result = {
                "day": identity.publish_date,
                "draft_id": identity.draft_id,
                "publish_date": identity.publish_date,
                "total_bytes": 0,
                "reasons": ["invalid_image_manifest"],
            }
        if result["reasons"]:
            failures.append(result)
    return {"checked": checked, "failures": failures}


def main(argv=None):
    parser = argparse.ArgumentParser(description="데일리 이미지를 WebP로 최적화합니다.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--today", action="store_true")
    group.add_argument("--day")
    group.add_argument("--draft-id")
    group.add_argument("--check-all", action="store_true")
    parser.add_argument("--preserve-sources", action="store_true")
    args = parser.parse_args(argv)

    if args.check_all:
        result = _check_all(ROOT)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 1 if result["failures"] else 0
    draft_id = (
        dt.datetime.now(ZoneInfo("Asia/Seoul")).date().isoformat()
        if args.today
        else (args.draft_id or args.day)
    )
    result = optimize_draft_images(
        draft_id, root=ROOT, preserve_sources=args.preserve_sources
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
