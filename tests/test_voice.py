import datetime as dt
import json
from pathlib import Path
import tempfile
import unittest

from blog_pipeline.publishing.voice import START, check_voice, greeting_notes
from blog_pipeline.publishing.writing import editing_notes


class VoiceTest(unittest.TestCase):
    def test_only_recent_repeated_prose_blocks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            current = dict(draft_id=str(START), editorial=dict(greeting="안녕하세요.",
                           opening="이름 한 글자만 물었는데 파일 네 개가 바뀌었습니다."))
            for offset in (-3, -2, -1, 1):
                day = str(START + dt.timedelta(days=offset))
                folder = root / "data" / ("days" if offset == -2 else "automation_cases")
                folder.mkdir(parents=True, exist_ok=True)
                old = dict(current, draft_id=day)
                if offset in (-2, -1):
                    old["editorial"] = dict(greeting="안녕하세요.", opening="다른 내용이에요.")
                (folder / (day + ".json")).write_text(json.dumps(old))
            check_voice(root, START, current)
            self.assertEqual(len(greeting_notes(root, START, current)), 1)
            current["editorial"]["greeting"] = "안녕하세요. 오늘은 개발 이야기를 씁니다."
            self.assertEqual(greeting_notes(root, START, current), [])
            current["editorial"]["closing"] = "영수증 메일 한 건으로 돌아가 볼게요."
            self.assertTrue(any("돌아가" in n for n in editing_notes(current)))
            check_voice(root, START, current)
            current["editorial"]["closing"] = "휴대폰 화면이 돌아가는 원리예요."
            self.assertFalse(any("돌아가" in n for n in editing_notes(current)))
            current["editorial"]["closing"] = "처음 질문으로 돌아가 볼게요."
            check_voice(root, START - dt.timedelta(days=1), current)
            with self.assertRaisesRegex(ValueError, "맺음말"):
                check_voice(root, START, current)
            current["editorial"]["closing"] = "테스트 코드는 그대로 두었습니다."
            (folder / "2026-12-21.json").write_text(json.dumps(dict(current, draft_id="other")))
            with self.assertRaisesRegex(ValueError, "other"):
                check_voice(root, START, current)

    def test_advice_does_not_police_polite_endings_or_code(self):
        source = dict(editorial=dict(opening="내일 옮길까요? 저는 오늘 받겠습니다."),
                      news=[dict(content=[dict(t="code", text="인정 데이터"),
                                          dict(t="p", text="입력하세요. 저장하세요. 확인하세요.")])])
        advice = editing_notes(source)
        self.assertEqual(len(advice), 2)
        self.assertTrue(all("본문 1-2" in line for line in advice))
