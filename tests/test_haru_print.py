import hashlib
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from blog_pipeline.publishing import haru_print as art
from blog_pipeline.publishing.draft_identity import resolve_draft_identity
from blog_pipeline.publishing.editorial_quality import (
    _toon_reasons, _weekly_visual_reasons, source_authoring_reasons, source_quality_reasons,
)
from blog_pipeline.publishing.optimize_images import ROOT, inspect_draft_images
from blog_pipeline.publishing.print_check import brief, proof
from test_editorial_quality import valid_curiosity_source


TUESDAY = resolve_draft_identity("2026-12-22")


def sample():
    # Adapt the existing four-panel fixture without creating a scheduled article.
    s = json.loads(json.dumps(valid_curiosity_source(TUESDAY.draft_id), ensure_ascii=False)
                   .replace("QR코드", "보조배터리").replace("오류 정정", "정격 용량"))
    scene = " 보조배터리 정격 용량 비교. 하루가 두 배터리의 뒷면을 나란히 살핀다."
    for record in (s["visual"]["cover"], s["images"]["cover"]):
        record.update(origin="imagegen", render_family="flat_illustration",
                      generation_prompt=art.cover_prefix(TUESDAY) + scene)
    for n, plan in enumerate(s["visual"]["assets"], 1):
        plan["generation_prompt"] += " " + art.ANCHOR
        s["images"][f"visual_{n}"]["generation_prompt"] = plan["generation_prompt"]
    return s


class HaruPrintTests(unittest.TestCase):
    def test_weekday_briefs_and_tuesday_character(self):
        for key in ("2026-12-22", "2026-12-23", "2026-12-24", "2026-12-25-automation", "2026-12-28"):
            identity = resolve_draft_identity(key)
            b = brief(identity)
            self.assertTrue(b["options"])
            self.assertFalse(set(b["options"]).intersection(b["recent"]))
            self.assertTrue(b["cover_prefix"].startswith(art.COVER))
            self.assertEqual(art.OBJECT_FIRST in b["cover_prefix"], identity == TUESDAY)
            self.assertEqual(len(b["references"]), 2 if identity == TUESDAY else 1)

    def test_no_character_or_text_leak_into_other_days(self):
        fri = resolve_draft_identity("2026-12-25-automation")
        for family in art.FAMILIES:
            plan = dict(origin="imagegen", render_family=family, generation_prompt=art.COVER + " 스킬 검증")
            source = {"visual": {"cover": plan}, "images": {"cover": plan.copy()}}
            self.assertEqual(art.print_reasons(source, fri, final=True), [])
            self.assertIn("haru_cover_brief", art.print_reasons(source, TUESDAY))
            source["images"]["cover"]["korean_labels"] = ["제목"]
            self.assertIn("haru_cover_mismatch", art.print_reasons(source, fri, final=True))

    def test_tuesday_article_keeps_four_speech_panels(self):
        s = sample()
        self.assertEqual(_toon_reasons(s, TUESDAY), [])
        self.assertEqual(_weekly_visual_reasons(s, TUESDAY), [])
        self.assertEqual(art.print_reasons(s, TUESDAY, final=True), [])
        self.assertFalse([r for r in source_quality_reasons(s, TUESDAY) if r.startswith("haru_")])
        s["images"]["cover"]["generation_prompt"] += " change"
        self.assertIn("haru_cover_mismatch", source_quality_reasons(s, TUESDAY))
        s["visual"]["assets"][0]["generation_prompt"] = "no anchor"
        self.assertIn("haru_body_prompt:visual_1", source_authoring_reasons(s, TUESDAY))

    def test_rejects_old_styles_at_source_gate_only_for_new_articles(self):
        for field, value in (("generation_prompt", art.ANCHOR), ("korean_labels", ["글자"]),
                             ("render_family", "photorealistic_natural"),
                             ("render_family", "editorial_collage"), ("render_family", "isometric_model")):
            s = sample()
            s["visual"]["cover"][field] = value
            self.assertIn("haru_cover_brief", source_authoring_reasons(s, TUESDAY))
            self.assertEqual(art.print_reasons(s, resolve_draft_identity("2026-12-17")), [])

    def test_preserves_evidence(self):
        s = sample()
        for kind in ("capture", "annotated_capture", "measured_chart"):
            s["visual"]["assets"][0] = s["images"]["visual_1"] = {"origin": kind}
            self.assertEqual(art.print_reasons(s, TUESDAY, final=True), [])

    def test_outliers_and_approved_examples(self):
        for post_id in (139, 144, 170, 244):
            with Image.open(ROOT / f"docs/tistory/assets/haru-covers/{post_id}.webp") as im:
                self.assertEqual(art.pixel_reasons(im), [])
        blank = Image.new("RGB", (1200, 630), "white")
        self.assertEqual(set(art.pixel_reasons(blank)), {
            "haru_muted_cover", "haru_flat_surface", "haru_low_crop_contrast"})

    def test_review_bound_to_final_bytes_and_tracked_reference(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            ref = root / art.REFERENCE
            ref.parent.mkdir(parents=True)
            shutil.copy(ROOT / art.REFERENCE, ref)
            s = sample()
            s["generation"]["image_policy"] = "webp-v2"
            source = root / TUESDAY.source
            source.parent.mkdir(parents=True)
            for key, number in zip(["cover", "visual_1", "visual_2", "visual_3", "visual_4"],
                                   [139, 144, 170, 244, 214]):
                path = f"docs/tistory/assets/{TUESDAY.draft_id}/테스트-{number}.webp"
                (root / path).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(ROOT / f"docs/tistory/assets/haru-covers/{number}.webp", root / path)
                data = (root / path).read_bytes()
                s["images"][key].update(path=path, url="https://example.org/" + path,
                    format="webp", width=1200, height=630, bytes=len(data),
                    alt="검수 전용 원고에 연결한 예시 삽화의 작은 화면 검사",
                    sha256=hashlib.sha256(data).hexdigest())

            def issues():
                source.write_text(json.dumps(s), encoding="utf-8")
                return inspect_draft_images(TUESDAY.draft_id, root=root)["reasons"]

            self.assertEqual(issues(), ["haru_visual_review_required"])
            result = proof(TUESDAY, root)
            self.assertTrue((root / result["inspect"]).is_file())
            review = s["visual"]["print_review"] = result["review_template"]
            self.assertEqual(issues(), ["haru_visual_review_required"])
            review.update(dict.fromkeys(art.REVIEW_KEYS, True))
            self.assertEqual(issues(), [])
            s["images"]["cover"]["korean_labels"] = ["금지"]
            self.assertIn("haru_cover_mismatch", issues())
            s["images"]["cover"]["korean_labels"] = []
            ref.write_bytes(b"wrong reference")
            self.assertIn("haru_reference_invalid", issues())
            review["cover_sha256"] = "0" * 64
            self.assertIn("haru_visual_review_required", issues())
