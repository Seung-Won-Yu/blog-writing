import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from blog_pipeline.publishing import scenes

ROOT = Path(__file__).resolve().parents[1]


def cover(folder, wall, desk=None, edge=126):
    image = Image.new("RGB", (1200, 630), wall)
    if desk:
        image.paste(desk, (0, edge * 3, 1200, 630))
    path = Path(folder) / "cover.png"
    image.save(path)
    return path


def draft(opening="같은 숫자인데 왜 다를까요? 뒷면의 정격 용량을 비교하세요. 이어지는 말이에요."):
    return {"editorial": {"headline": "첫 제목", "alternate_headline": "다른 제목", "opening": opening}, "images": {"cover": {"path": "cover.png"}}}


class SceneTests(unittest.TestCase):
    def test_answer_skips_the_question_and_is_not_rewritten(self):
        self.assertEqual(scenes.line(draft()), "뒷면의 정격 용량을 비교하세요.")
        self.assertEqual(scenes.line(draft("이건 왜 그럴까요?")), "")

    def test_wall_and_desk_meet_where_the_picture_changes(self):
        with tempfile.TemporaryDirectory() as folder:
            wall, desk, cut, white = scenes.tone(cover(folder, "#f7cd9b", "#ffd54a"))
            self.assertEqual((wall, desk, white), ("#f7cd9b", 0, 0))  # too close to be two colours
            wall, desk, cut, white = scenes.tone(cover(folder, "#a9c4e6", "#faba12"))
            self.assertEqual((wall, desk, cut, white), ("#a9c4e6", "#faba12", 60, 0))

    def test_text_is_readable_on_every_cover(self):
        with tempfile.TemporaryDirectory() as folder:
            for wall, desk in (("#7a7a7a", None), ("#101820", None), ("#fff8e8", "#0b2a5b"), ("#d4552f", None), ("#3f7f6f", "#e0463a")):
                a, b, _, white = scenes.tone(cover(folder, wall, desk))
                text = scenes.WHITE if white else scenes.INK
                for colour in (a, b or a):
                    self.assertGreaterEqual(scenes.contrast(colour, text), scenes.READABLE, (wall, desk))

    def test_both_titles_lead_to_the_scene_and_old_ones_leave(self):
        with tempfile.TemporaryDirectory() as folder:
            cover(folder, "#a9c4e6")
            path = Path(folder) / scenes.PATH
            path.parent.mkdir()
            path.write_text(json.dumps({"posts": {f"옛 글 {i}": ["답", "#ffffff", 0, 0, 0] for i in range(scenes.KEEP)}}), encoding="utf-8")
            scenes.add(folder, draft())
            scenes.add(folder, draft())
            posts = json.loads(path.read_text(encoding="utf-8"))["posts"]
            self.assertEqual(posts["첫 제목"], ["뒷면의 정격 용량을 비교하세요.", "#a9c4e6", 0, 0, 0])
            self.assertEqual(posts["첫 제목"], posts["다른 제목"])
            self.assertEqual(len(posts), scenes.KEEP)
            self.assertNotIn("옛 글 0", posts)

    def test_no_answer_leaves_no_scene(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertIsNone(scenes.add(folder, draft("왜 그럴까요?")))
            self.assertFalse((Path(folder) / scenes.PATH).exists())

    def test_repository_covers_get_the_colours_the_skin_already_uses(self):
        source = json.loads((ROOT / "data/days/2026-12-22.json").read_text(encoding="utf-8"))
        self.assertEqual(scenes.line(source), "실제로 꺼내 쓸 양을 비교하려면 뒷면에서 전압과 전류가 같은 정격 용량을 찾으세요.")
        self.assertRegex(scenes.tone(ROOT / source["images"]["cover"]["path"])[0], r"^#[0-9a-f]{6}$")


if __name__ == "__main__":
    unittest.main()
