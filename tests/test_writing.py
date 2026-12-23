import unittest

from blog_pipeline.publishing.writing import check_copy, editing_notes, writing_brief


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

    def test_research_voice_catches_an_unverified_first_person_transition(self):
        source = dict(editorial=dict(bridge="제가 써 봤어요."))
        self.assertTrue(editing_notes(source, dict(reader_result="실험", track="it", evidence_mode="research")))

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

    def test_writing_prompts_change_by_day_and_mode(self):
        market = dict(gap="비교 없음", comparison="두 조건", test_plan="검산", reader_result="계산표",
                      google_serp=dict(results=[], click_reason="대조"))
        def brief(day, track, **values):
            return writing_brief(dict(market=dict(market, track=track, **values),
                                external_demand=dict(question="선택 기준", official_url="https://example.org",
                                                     checked_on=day)))["editor_question"]
        prompts = [brief(f"2026-12-{n}", lane)
                   for n, lane in zip(range(21, 25), ["practical", "practical", "experiment", "practical"])]
        self.assertEqual(len(set(prompts)), 4)
        args = dict(agent_field="skills", developer_task="리뷰", metric="검출률", controls="입력",
                    failure_case="누락", study_url="https://example.org/paper")
        for mode, term in (("research", "원논문"), ("run", "다시 실행")):
            self.assertIn(term, brief("2026-12-18", "it", evidence_mode=mode, **args))

    def test_editing_notes_advise_without_changing_the_draft(self):
        sentence = "설정을 바꾸려면 먼저 복사본을 만들어 주세요."
        clean = dict(headline="원본을 유지하는 방법", opening=sentence, closing="이미지의 작은 글자를 확인하세요.")
        self.assertEqual(editing_notes(dict(editorial=clean)), [])
        repeated = dict(clean, headline=sentence, action=sentence, opening=sentence + " " + "긴 문장" * 25)
        self.assertEqual(len(editing_notes(dict(editorial=repeated))), 3)
        self.assertEqual(repeated["action"], sentence)

    def test_story_flags_repeated_heading_and_crowded_settings(self):
        editorial = dict(headline="작은 숫자가 보일까요?", story_heading="작은 숫자가 보일까요",
                         opening="총 26쪽을 300dpi 품질 80으로 저장하니 10.29MB가 4.78MB가 됐어요.")
        source = dict(format="lead-story-v1", editorial=editorial)
        self.assertEqual(len(editing_notes(source)), 2)
        editorial.update(story_heading="금액을 읽어 보세요", opening="0.76MB와 4.78MB 모두 5MB 안에 들어왔어요.")
        self.assertEqual(editing_notes(source), [])
        editorial["opening"] = "기껏 줄인 PDF를 두고 저는 더 큰 파일을 골랐어요."
        self.assertIn("작성자의 선택", editing_notes(source)[0])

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

    def test_review_the_actual_reader_promise(self):
        market = dict(reader_result="결과표와 예제 코드를 함께 싣는다.", track="it", evidence_mode="research")
        blocks = []
        source = dict(editorial=dict(opening="직접 측정한 결과입니다."), news=[dict(content=blocks)])
        self.assertEqual(len(editing_notes(source, market)), 3)
        source["editorial"]["opening"] = "논문 저자가 측정한 결과입니다."
        blocks.extend([dict(t="table", headers=["항목"], rows=[["호출"]]), dict(t="code", text="print(1)")])
        self.assertFalse(editing_notes(source, market))
