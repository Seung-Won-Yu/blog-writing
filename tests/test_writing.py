import unittest

from blog_pipeline.publishing.writing import check_copy


class ReaderDecisionTests(unittest.TestCase):
    def setUp(self):
        self.proof = dict(track="experiment", input="회의 자료 한 장을", variable="사진 저장 품질을",
                          before="100 KB인 원본", after="50 KB인 사본", decision="원본을 보관하세요",
                          limits="이 자료에만 해당합니다", reader_check="가장 작은 숫자를 읽어 보세요")
        self.html = ('<p class="digest-lead">원본을 보관하세요.</p>'
                     '<p>회의 자료 한 장을 놓고 사진 저장 품질을 바꿨습니다.</p>'
                     '<p><b>100</b> KB인 원본과 50&nbsp;KB인 사본을 비교했습니다.</p>'
                     '<p>이 자료에만 해당합니다. 가장 작은 숫자를 읽어 보세요.</p>')

    def test_warm_intro_is_separate_from_the_decision_and_evidence(self):
        intro = dict(greeting="안녕하세요. 하루의 생활연구소입니다.", bridge="같은 쪽의 작은 숫자를 살펴볼까요?")
        greeting = '<p class="digest-greeting">' + intro["greeting"] + '</p>'
        bridge = '<p class="digest-bridge">' + intro["bridge"] + '</p>'
        html = greeting + self.html.replace("</p>", "</p>" + bridge, 1)
        check_copy(html, self.proof, intro=intro)
        check_copy(self.html.replace("</p>", "</p>" + greeting + bridge, 1), self.proof, intro=intro)
        for bad in (self.html.replace("</p>", "</p>" + bridge + greeting, 1), html.replace(greeting, ""), html.replace(bridge, ""),
                    html.replace(greeting, greeting.replace("<p ", "<p hidden ")),
                    html.replace(bridge, "").replace(greeting, greeting + bridge), greeting + html):
            with self.assertRaisesRegex(ValueError, "인사"):
                check_copy(bad, self.proof, intro=intro)
        check_copy(self.html.replace("</p>", "</p>" + bridge, 1), self.proof, intro=intro, answer_first=True)
        for bad in (html, self.html):  # a greeting came back, or the bridge is missing
            with self.assertRaises(ValueError):
                check_copy(bad, self.proof, intro=intro, answer_first=True)
        with self.assertRaisesRegex(ValueError, "before"):
            check_copy(html, dict(self.proof, before=intro["bridge"]), intro=intro)
        with self.assertRaisesRegex(ValueError, "bridge"):
            check_copy(html, self.proof, intro=dict(intro, bridge="가" * 131))

    def test_a_partial_number_is_not_a_result(self):
        check_copy(self.html, self.proof)
        for n in ("1100", "1,100", "0.100", "−100", "-100"):
            with self.subTest(n=n), self.assertRaisesRegex(ValueError, "before"):
                check_copy(self.html.replace("100", n), self.proof)
        for n in ("500", "50.1", "50,000"):
            with self.subTest(n=n), self.assertRaisesRegex(ValueError, "after"):
                check_copy(self.html + f"<p>저장 후 크기는 {n} KB</p>", dict(self.proof, after="저장 후 크기는 50"))

    def test_adjacent_measurements_are_not_one_number(self):
        html = self.html + "<table><tr><td>표본 크기는</td><td>10</td><td>20</td></tr></table>"
        check_copy(html, dict(self.proof, before="표본 크기는 10"))
        with self.assertRaisesRegex(ValueError, "before"):
            check_copy(html, dict(self.proof, before="표본 크기는 1020"))

    def test_check_the_premises_and_first_lead(self):
        for field in ("input", "variable"):
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, field):
                check_copy(self.html.replace(self.proof[field], ""), self.proof)
        with self.assertRaisesRegex(ValueError, "decision"):
            check_copy('<p class="digest-lead">제목만 반복</p>' + self.html, self.proof)
        with self.assertRaisesRegex(ValueError, "before"):
            check_copy(self.html, dict(self.proof, after="100 KB인 원본과"))

    def test_story_plan_requires_distinct_readings_and_visible_evidence(self):
        a = dict(url="https://site.org/guide", purpose="비교", flow="첫 결과 뒤에 조건", adapt="사본을 나란히 배치")
        b = dict(url="https://site.org/guide#section", purpose="설정", flow="동작 뒤에 예외", adapt="다음 설정을 안내")
        plan = dict(references=[a, b], outline="한도를 넘어서 사본 두 개를 비교", evidence=self.proof["before"])
        proof = dict(self.proof, story_plan=plan)
        with self.assertRaisesRegex(ValueError, "서로 다른"):
            check_copy(self.html, proof)
        b["url"] = "https://site.org/save"
        check_copy(self.html, proof)
        plan["evidence"] = "설정을 바꾼 결과"
        with self.assertRaisesRegex(ValueError, "evidence"):
            check_copy(self.html + "<p hidden>설정을 바꾼 결과</p>", proof)
