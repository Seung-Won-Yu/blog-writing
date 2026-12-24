import contextlib
import io
import json
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path
from types import SimpleNamespace
import unittest.mock
from unittest.mock import patch

from PIL import Image

from blog_pipeline.publishing import claude_writer as writer
from blog_pipeline.publishing import cloud_draft as cloud
from blog_pipeline.publishing import cloud_images as pictures
from blog_pipeline.publishing import editorial_quality as rules

ROOT = Path(__file__).resolve().parents[1]
URLS = ["https://maker.example.com/spec", "https://lab.example.org/test", "https://news.example.net/power"]
ASK = "https://community.example.kr/q/1"


def fit(limits):
    """Text that contains the subject and sits inside every limit."""
    return {k: ("보조배터리 " + "가나다라 " * 200)[: (low + high) // 2].strip() + "요" for k, (low, high, _) in limits.items()}


def notes(weekday):
    lane = rules.SELECTION_EVALUATION_POLICIES[cloud.lane_of(weekday)]
    toon = weekday == 1
    labels = ["앞면을 보는 손", "속을 가른 단면", "뒷면을 읽는 책상", "무선으로 옮긴 자리"]
    found = {
        "verdict": "write", "skip_reason": "", "keyword": "보조배터리 정격 용량", "topic_key": "power-bank", "market_group": "디지털 생활",
        **fit(cloud.BOUNDS), "scores": dict(lane["criteria"]),
        "references": [{"kind": k, "title": k, "publisher": k, "url": u, "published_on": "2026-01-02"}
                       for k, u in zip(("official", "independent", "research"), URLS)],
        "official_url": URLS[0], "question_url": ASK, "facts": [{"text": "사실", "url": URLS[0]}] * 6,
        "entities": ["보조배터리", "정격 용량"], "tags": ["하나", "둘", "셋", "넷"], "subject_terms": ["보조배터리", "정격 용량"],
        "update_triggers": ["사양 변경", "표기 변경"], "glossary": [{"term": "정격 용량", "meaning": "제조사가 정한 출력 조건에서 쓸 수 있는 양이에요."}] * 2,
        "steps": ["제품을 뒤집어 정격 용량을 찾아 적으세요."] * 3, "outline": [{"heading": "제목", "points": ["내용"]}] * 5,
        "table": {"title": "뒷면 1분 판별표", "headers": ["표시", "할 일"], "rows": [["가", "나"]] * 3},
        "run": {"did_run": not toon, "title": "같은 조건의 에너지", "claim": "보조배터리 두 대가 내보내는 양은 2.5Wh 달라요.",
                "method": "정격 용량에 5V를 곱하고 1,000으로 나눴다.", "output": "가 27.5\n나 30\n다 37", "unit": "Wh",
                "points": [{"label": n, "value": v} for n, v in (("가", 27.5), ("나", 30), ("다", 37))]},
        "related": [{"url": u, "reason": "같은 문제를 다른 조건에서 확인할 수 있는 앞선 글이에요."} for u, _ in cloud.public_posts(ROOT)[:2]],
        "cover": {**fit(cloud.COVER), "label": "두 대를 뒤집는 장면"},
        "panels": [{**fit(cloud.PANEL), "label": label, "texts": ["괄호부터 봐요."] if toon else ["저장한 양", "꺼낸 양"]}
                   for label in labels[: 4 if toon else 2]],
    }
    return found


PROOF = {"seen": [*URLS, ASK], "opened": URLS, "output": ["가 27.5\n나 30\n다 37\n"]}
ROWS = [{"keyword": "보조배터리 정격 용량"}]
TUE, THU = "2026-12-29", "2026-12-31"
WEEK = ("2026-12-25", "2026-12-28", TUE, "2026-12-30", THU, "2027-01-01")


class ResearchTests(unittest.TestCase):
    def problems(self, day, change=None, proof=PROOF):
        found = notes(cloud.dt.date.fromisoformat(day).weekday())
        if change:
            change(found)
        with patch.object(cloud, "recent_entities", return_value={"시크릿 모드"}):  # not the repository's own recent posts
            return cloud.research_problems(ROOT, day, found, proof, ROWS)

    def test_recent_topics_are_not_repeated(self):
        self.assertTrue(any("최근 사흘" in b for b in self.problems(TUE, lambda f: f.update(entities=["시크릿 모드", "브라우저"]))))

    def test_complete_notes_have_no_problem(self):
        for day in WEEK:
            with self.subTest(day=day):
                self.assertEqual([], self.problems(day))

    def test_unread_or_invented_sources_are_rejected(self):
        self.assertTrue(any("열어서 읽지 않은" in b for b in self.problems(TUE, proof={**PROOF, "opened": URLS[:2]})))
        self.assertTrue(any("question_url" in b for b in self.problems(TUE, lambda f: f.update(question_url="https://made.example.up/1"))))
        self.assertTrue(any("후보 검색어" in b for b in self.problems(TUE, lambda f: f.update(keyword="아무도 찾지 않는 말"))))

    def test_stock_phrases_in_related_reasons_are_named_before_writing(self):
        reason = "결론적으로 같은 문제를 다른 조건에서 확인할 수 있는 앞선 글이에요."
        self.assertTrue(any("결론적으로" in b for b in self.problems(TUE, lambda f: f["related"][0].update(reason=reason))))

    def test_measured_values_must_come_from_the_program_output(self):
        self.assertTrue(any("같은 줄" in b for b in self.problems(THU, lambda f: f["run"]["points"][0].update(value=99))))
        self.assertTrue(any("run.output" in b for b in self.problems(THU, lambda f: f["run"].update(output="가 28"))))
        # Part of a number, another row's number and an invented tail are not measurements.
        self.assertTrue(any("같은 줄" in b for b in self.problems(THU, lambda f: f["run"]["points"][0].update(value=7))))
        self.assertTrue(any("같은 줄" in b for b in self.problems(THU, lambda f: f["run"]["points"][0].update(value=30))))
        long = "\n".join(f"줄 {i}" for i in range(100))
        self.assertTrue(any("run.output" in b for b in self.problems(
            THU, lambda f: f["run"].update(output=long + "\n가 27.5\n나 30\n다 37\n지어낸 줄"), {**PROOF, "output": [long + "\n가 27.5\n나 30\n다 37\n"]})))

    def test_house_rules_go_back_as_advice_and_others_stop_the_spending(self):
        found = notes(1)
        source, _ = cloud.assemble(ROOT, TUE, found)
        twin = lambda reason: patch.object(cloud.daily_guard, "find_recent_draft_duplicates", return_value=[{"reason": reason}])
        with twin("same_topic_key"):
            self.assertTrue(any("same_topic_key" in b for b in cloud.rule_problems(ROOT, TUE, source)))
        with twin("recent_render_family"), self.assertRaises(writer.WriterError):
            cloud.rule_problems(ROOT, TUE, source)

    def week(self, days):
        """Assemble these days one after another. Returns every rule that two neighbours broke."""
        root, broken = Path(tempfile.mkdtemp()), {}
        (root / "config").mkdir()
        (root / "config/tistory_public_posts.json").write_bytes((ROOT / "config/tistory_public_posts.json").read_bytes())
        for i, day in enumerate(days):
            found = notes(cloud.dt.date.fromisoformat(day).weekday())
            subject = ("전기밥솥", "공유기", "자전거", "냉장고", "우산", "커튼")[i]
            found.update(keyword=f"{subject} 고르기", topic_key=f"topic-{i}", entities=[subject, f"{subject} 부품"], reader_question=f"{subject}{'가나다라마바'[i] * 30}",
                         references=[{**r, "url": f"{r['url']}/{i}"} for r in found["references"]], official_url=f"{URLS[0]}/{i}")
            found.update(subject_terms=[subject, f"{subject} 부품"], tags=[f"{subject} {word}" for word in ("크기", "수명", "청소", "보관")])
            found["cover"].update(composition_type=f"layout_{i}", claim=f"{subject} 두 대를 나란히 놓고 같은 조건으로 견줘요.")
            for panel in found["panels"]:
                panel["claim"] = f"{subject}의 {panel['label']}에서 달라지는 곳을 짚어 봐요."
            found["run"]["claim"] = f"{subject} 세 대가 쓰는 양은 조건에 따라 달라요."
            source, _ = cloud.assemble(root, day, found)
            path = root / "data/days" / f"{day}.json"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(source, ensure_ascii=False), encoding="utf-8")
            try:
                broken[day] = cloud.rule_problems(root, day, source)
            except writer.WriterError as stop:
                broken[day] = str(stop)
        return broken

    def test_every_weekday_fits_next_to_the_days_before_it(self):
        self.assertEqual({day: [] for day in WEEK}, self.week(WEEK))
        for skipped in range(1, 5):  # a day without a draft changes the neighbours
            days = [d for i, d in enumerate(WEEK) if i != skipped]
            with self.subTest(skipped=WEEK[skipped]):
                self.assertEqual({day: [] for day in days}, self.week(days))

    def test_a_tag_that_the_article_never_explains_is_left_out(self):
        source = {"editorial": {"headline": "USB 포맷할 때 할당 단위 크기 고르는 방법", "entities": ["exFAT", "NTFS"]}, "primary_query": "usb 포맷 할당 단위 크기", "tags": ["usb 포맷 할당 단위 크기", "exFAT", "FAT32", "ntfs", "클러스터 크기", "USB 포맷"]}
        copy = "USB를 포맷할 때 할당 단위 크기를 고릅니다. exFAT와 NTFS는 클러스터의 크기가 다릅니다."
        self.assertEqual(["usb 포맷 할당 단위 크기", "exFAT", "ntfs", "클러스터 크기", "USB 포맷"], cloud.kept_tags(THU, source, copy))
        few = {**source, "tags": source["tags"][:5]}  # the publishing check wants five
        self.assertEqual(few["tags"], cloud.kept_tags(THU, few, copy))
        self.assertEqual(source["tags"], cloud.kept_tags(THU, {**source, "editorial": {"headline": "제목", "entities": []}}, copy))

    def test_rules_about_the_prose_do_not_stop_the_notes(self):
        source, _ = cloud.assemble(ROOT, THU, notes(3))  # its headline and closing are still placeholders
        codes = {*writer.HINTS, *writer.MEASURED}
        with patch.object(cloud.rules, "source_authoring_reasons", return_value=sorted(codes)), \
                patch.object(cloud.daily_guard, "find_recent_draft_duplicates", return_value=[]):
            self.assertEqual([], cloud.rule_problems(ROOT, THU, source))

    def test_a_stopped_copy_is_kept_with_the_run_and_named_in_the_report(self):
        root = Path(tempfile.mkdtemp())
        left = root / writer.OUT / f"{THU}.rejected.json"

        def stop(*args, **options):
            writer.save(left, {"headline": "멈춘 제목"})
            raise writer.WriterError(5, "COPY_REJECTED closing는 100자가 필요합니다.")

        with patch.object(writer, "run", stop), patch.object(writer, "readable", lambda answer: answer["headline"]), \
                self.assertRaises(writer.WriterError):
            cloud.compose(root, THU, "집필")
        self.assertIn("멈춘 제목", (root / cloud.WORK / THU / "멈춘-원고.md").read_text(encoding="utf-8"))
        self.assertIn("COPY_REJECTED closing", cloud.summary(root, THU))
        with patch.object(writer, "run"):
            cloud.compose(root, THU, "집필")
        self.assertNotIn("멈췄습니다", cloud.summary(root, THU))

    def test_notes_are_corrected_without_tools_until_they_pass(self):
        root, bad = Path(tempfile.mkdtemp()), notes(1)
        bad["steps"] = ["짧음"]
        answers, seen, asked = [bad, {"steps": ["짧음"]}, {"steps": ["짧음"]}, {"steps": notes(1)["steps"]}], [], []

        def ask(root, day, step, **options):
            seen.append((step, bool(options.get("tools"))))
            asked.append(options)
            return answers.pop(0), []

        with patch.object(cloud, "ask", ask), patch.object(cloud, "candidates", return_value=ROWS * 3), \
                patch.object(cloud, "evidence", return_value=PROOF), patch.object(cloud, "brief", return_value=""), \
                patch.object(cloud, "public_posts", return_value=cloud.public_posts(ROOT)), patch.object(cloud, "rule_problems", return_value=[]), \
                contextlib.redirect_stdout(io.StringIO()):
            (root / cloud.GUIDE).parent.mkdir(parents=True)
            (root / cloud.GUIDE).write_text("지침", encoding="utf-8")
            found = cloud.research(root, TUE)
            self.assertEqual(found, cloud.research(root, TUE))
        self.assertEqual([("조사", True)] + [("조사 고치기", False)] * 3, seen)
        # The cheaper model gathers and corrects. The last chance goes to the one that writes.
        self.assertEqual([writer.RESEARCH_MODEL] * 3 + [writer.MODEL], [o["model"] for o in asked])
        self.assertEqual(3, len(found["steps"]))
        self.assertEqual(["steps"], list(asked[1]["schema"]["properties"]))  # the rest is neither sent back nor paid for
        self.assertNotIn("이미 있는 글", asked[1]["content"])
        self.assertEqual({**notes(1), "steps": 0}, {**found, "steps": 0})

    def test_only_the_named_fields_are_written_again(self):
        fields = cloud.research_schema(1)["properties"]
        self.assertEqual(["cover", "panels"], cloud.faulty(fields, ["cover.steps는 8~60자여야 합니다.", "panels 2.claim는 20~70자여야 합니다."]))
        self.assertEqual(["references", "official_url", "facts"], cloud.faulty(fields, self.problems(TUE, proof={**PROOF, "opened": URLS[:2]})))
        for text in ("keyword는 후보 검색어여야 합니다.", cloud.ADVICE["similar_primary_query"] + " (similar_primary_query)", "이름 없는 문제"):
            self.assertIsNone(cloud.faulty(fields, ["steps가 짧습니다.", text]))

    def test_dependent_fields_come_back_together(self):
        fields = cloud.research_schema(3)["properties"]
        found = {**notes(3), "subject_terms": ["보조배터리", "배터리 상자"]}
        asked = cloud.faulty(fields, self.problems(THU, lambda n: n.update(subject_terms=found["subject_terms"])))
        self.assertEqual({"subject_terms", "reader_question", "cover", "panels", "run"}, set(asked))
        self.assertEqual({"references", "official_url", "facts"}, set(cloud.faulty(fields, ["references는 3~5개여야 합니다. 지금 2개입니다."])))
        self.assertEqual(["cover"], cloud.faulty(fields, ["cover의 claim에 subject_terms 가운데 하나가 들어가야 합니다."]))
        self.assertEqual(["run"], cloud.faulty(fields, ["run의 title은 6~20자, claim은 subject_terms가 들어간 20~70자 문장이어야 합니다."]))

    def test_every_correction_names_its_fields(self):
        fields = cloud.research_schema(1)["properties"]
        for code, text in cloud.ADVICE.items():
            if code != "similar_primary_query":
                self.assertTrue(cloud.faulty(fields, [text]), code)

    def test_a_line_that_only_has_to_go_costs_nothing(self):
        found = notes(3)
        found["facts"] = [{"text": f"사실 {i}", "url": URLS[0]} for i in range(6)] + [{"text": "목록에 없는 자료의 사실", "url": ASK}]
        found["tags"] = [f"말 {i}" for i in range(9)]
        found["entities"] = ["시크릿 모드", *found["entities"]]
        with patch.object(cloud, "recent_entities", return_value={"시크릿 모드"}):
            self.assertEqual(3, len(cloud.research_problems(ROOT, THU, found, PROOF, ROWS)))
            kept = cloud.trim(ROOT, THU, found, PROOF)
            self.assertEqual([], cloud.research_problems(ROOT, THU, kept, PROOF, ROWS))
            self.assertEqual((6, 6, notes(3)["entities"]), (len(kept["facts"]), len(kept["tags"]), kept["entities"]))
            few = {**found, "facts": found["facts"][-6:]}  # five would be too few, so Claude has to look again
            self.assertEqual(few["facts"], cloud.trim(ROOT, THU, few, PROOF)["facts"])
            unread = cloud.trim(ROOT, THU, notes(3), {**PROOF, "opened": URLS[1:]})
            self.assertEqual(notes(3)["references"], unread["references"])  # the official page is not dropped

    def test_tool_blocks_become_evidence(self):
        blocks = [
            {"type": "server_tool_use", "id": "t1", "input": {"url": URLS[0]}},
            {"type": "web_fetch_tool_result", "tool_use_id": "t1", "content": {"type": "web_fetch_result", "url": URLS[0] + "/ko"}},
            {"type": "web_fetch_tool_result", "tool_use_id": "t2", "content": {"type": "web_fetch_tool_result_error", "error_code": "x"}},
            {"type": "web_search_tool_result", "content": [{"url": ASK}]},
            {"type": "bash_code_execution_tool_result", "content": {"stdout": "1\n", "return_code": 0}},
            {"type": "bash_code_execution_tool_result", "content": {"stdout": "실패", "return_code": 1}},
        ]
        self.assertEqual({"seen": sorted([URLS[0], URLS[0] + "/ko", ASK]), "opened": [URLS[0], URLS[0] + "/ko"], "output": ["1\n"]},
                         cloud.evidence(blocks))


class SpendingTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())

    def test_a_removed_post_is_not_suggested_again(self):
        row = lambda k: {"keyword": k, "topic": "life", "condition": True}
        found = {"candidates": [row("Java JSON 파싱"), row("전자레인지 뚜껑 덮는 이유")]}
        with patch.object(cloud.google, "run", return_value=found), patch.object(cloud, "past_queries", return_value=[]):
            self.assertEqual(["전자레인지 뚜껑 덮는 이유"], [r["keyword"] for r in cloud.candidates(ROOT, TUE)])

    def test_a_phone_number_or_a_place_is_not_a_topic(self):
        words = ["도시가스 이사 정산 전화번호", "폐가전 수거 예약", "무인민원발급기 위치", "부분 반품 뜻", "사진 텍스트 추출'",
                 "사진 위치 정보 삭제", "메일 예약 발송 취소", "스팸 전화 차단 안됨", "보조배터리 충전 시간 차이", "도시가스 이사 정산 방법"]
        found = {"candidates": [{"keyword": k, "topic": "life", "condition": True} for k in words]}
        with patch.object(cloud.google, "run", return_value=found), patch.object(cloud, "past_queries", return_value=[]), \
                patch.object(cloud, "public_posts", return_value=[]), patch.object(cloud, "removed_titles", return_value=[]):
            self.assertEqual(words[5:], [r["keyword"] for r in cloud.candidates(ROOT, TUE)])

    def test_no_candidates_and_a_skipped_day_cost_nothing(self):
        with patch.object(cloud, "ask") as paid, patch.object(cloud, "candidates", return_value=[]):
            with self.assertRaises(writer.WriterError) as stop:
                cloud.research(self.root, TUE)
            self.assertEqual(0, stop.exception.code)
            cloud.say(self.root / cloud.WORK / TUE / "skipped.json", "SKIPPED")
            with self.assertRaises(writer.WriterError):
                cloud.research(self.root, TUE)
        paid.assert_not_called()

    def test_cost_limit_stops_before_the_next_call(self):
        cloud.spend(self.root, TUE, "그림", cloud.MAX_USD)
        with patch.object(writer, "client") as client, self.assertRaises(writer.WriterError) as stop:
            cloud.ask(self.root, TUE, "그림 검수", system="", content="", schema={})
        client.assert_not_called()
        self.assertIn("COST_LIMIT", str(stop.exception))

    def test_cost_counts_cache_and_searches(self):
        self.assertAlmostEqual(6, writer.price(SimpleNamespace(input_tokens=1, output_tokens=1, iterations=[
            SimpleNamespace(input_tokens=1_000_000, output_tokens=0), SimpleNamespace(input_tokens=0, output_tokens=100_000)]))[0])
        usage = SimpleNamespace(input_tokens=1_000_000, output_tokens=100_000, cache_read_input_tokens=1_000_000,
                                cache_creation_input_tokens=100_000, server_tool_use=SimpleNamespace(web_search_requests=5))
        cost, searches = writer.price(usage)
        self.assertEqual(5, searches)
        self.assertAlmostEqual(4 + 2 + 0.2 + 0.5 + 0.05, cost)
        self.assertAlmostEqual((4 + 2 + 0.2 + 0.5) / 2 + 0.05, writer.price(usage, writer.RESEARCH_MODEL)[0])
        self.assertEqual(cost, writer.price(usage, "a-name-we-do-not-know")[0])

    def reply(self, text='{"a": 1}', stop="end_turn", usd=1_000_000):
        usage = SimpleNamespace(input_tokens=usd, output_tokens=0)  # four dollars
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=text, model_dump=lambda **k: {"type": "text", "text": text})],
                               stop_reason=stop, usage=usage, model="m", container=None)

    def client(self, *replies):
        """A stand-in for the SDK that streams these replies in order."""
        api, left = unittest.mock.MagicMock(), list(replies)
        api.beta.messages.stream.return_value.__enter__.return_value.get_final_message.side_effect = lambda: left.pop(0)
        return api

    def ask(self, api, **options):
        with patch.object(writer, "client", return_value=api):
            return cloud.ask(self.root, TUE, "조사", system="", content="", schema={}, **options)

    @unittest.skipUnless(find_spec("anthropic"), "The publishing job runs without the Claude SDK.")
    def test_cost_limit_also_stops_paused_turns(self):
        api = self.client(*[self.reply(stop="pause_turn")] * 6)
        with self.assertRaises(writer.WriterError) as stop:
            self.ask(api, tools=[{}])
        self.assertIn("COST_LIMIT", str(stop.exception))
        self.assertEqual(2, api.beta.messages.stream.call_count)

    @unittest.skipUnless(find_spec("anthropic"), "The publishing job runs without the Claude SDK.")
    def test_a_malformed_answer_is_asked_once_more(self):
        small = dict(usd=1000)
        api = self.client(self.reply("{", **small), self.reply(**small))
        self.assertEqual({"a": 1}, self.ask(api)[0])
        api = self.client(self.reply(stop="schema_enforcement_failed", **small), self.reply("{", **small))
        with self.assertRaises(writer.BadForm):
            self.ask(api)
        self.assertEqual(4, len(writer.read(self.root / cloud.WORK / TUE / "cost.json")))

    def test_a_dropped_connection_is_asked_once_more_within_the_budget(self):
        good, gone = self.reply(usd=1000), writer.Dropped(4, "API_ERROR APIConnectionError")
        with patch.object(writer, "client"), patch.object(cloud.time, "sleep") as pause:
            with patch.object(writer, "send", side_effect=[gone, good]):
                self.assertEqual({"a": 1}, cloud.ask(self.root, TUE, "조사", system="", content="", schema={}, tools=[{}])[0])
            with patch.object(writer, "send", side_effect=[gone, gone, good]) as sent, self.assertRaises(writer.Dropped):
                cloud.ask(self.root, TUE, "조사", system="", content="", schema={})
            self.assertEqual((2, 2), (sent.call_count, pause.call_count))
            cloud.spend(self.root, TUE, "조사", cloud.MAX_USD)
            with patch.object(writer, "send") as sent, self.assertRaises(writer.WriterError):
                cloud.ask(self.root, TUE, "조사", system="", content="", schema={})
            sent.assert_not_called()

    def test_the_run_page_says_why_it_stopped_and_what_to_do(self):
        def attempt(error):
            with patch.object(cloud, "run", side_effect=error), contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
                cloud.main(["run", "--day", TUE, "--root", str(self.root)])
            return cloud.summary(self.root, TUE)

        for error, advice in (("API_ERROR 400 BadRequestError: Your credit balance is too low", "Claude 잔액"),
                              ("OPENAI_ERROR 429 You exceeded your current quota", "OpenAI 잔액"), ("OPENAI_KEY_REJECTED 401", "API 키"),
                              ("API_ERROR APIConnectionError", "다음 예약이 이어서"), ("IMAGE_REJECTED cover", "멈췄을 때")):
            with self.subTest(error=error):
                page = attempt(writer.WriterError(4, error))
                self.assertIn(f"- 멈춘 이유: {error}", page)
                self.assertIn(advice, page)
        self.assertIn("고장이 아닙니다", attempt(writer.WriterError(0, "SKIPPED 알맞은 글감이 없습니다.")))
        with self.assertRaises(KeyError):
            attempt(KeyError("private"))
        self.assertIn("프로그램 오류 KeyError", cloud.summary(self.root, TUE))
        self.assertNotIn("private", cloud.summary(self.root, TUE))
        self.assertNotIn("멈춘 이유", attempt(None))
        for step, usd in (("조사", 0.8), ("그림", 0.1), ("그림 검수", 0.05), ("그림", 0.06)):
            cloud.spend(self.root, TUE, step, usd)
        self.assertIn("약 $1.01 (Claude $0.85, OpenAI 그림 $0.16)", cloud.summary(self.root, TUE))

    def test_paid_search_is_not_bought_again(self):
        found = {"notes": True}
        kept = self.root / cloud.WORK / TUE / "research.blocks.json"
        page = lambda u: {"type": "web_fetch_tool_result", "content": {
            "type": "web_fetch_result", "url": u, "content": {"source": {"type": "text", "data": "읽은 내용"}}}}
        asked = []

        def ask(root, day, step, **options):
            asked.append((step, options["content"]))
            if step == "조사":
                cloud.say(kept, [page(u) for u in URLS])
            if len(asked) < 3:
                raise writer.WriterError(4, "API_ERROR 529")
            return found, []

        with patch.object(cloud, "ask", ask), contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(writer.WriterError):
                cloud.gather(self.root, TUE, "자료", {}, "")
            notes_, proof = cloud.gather(self.root, TUE, "자료", {}, "")
        self.assertEqual(["조사", "조사 정리", "조사 정리"], [step for step, _ in asked])
        self.assertIn("읽은 내용", asked[2][1])
        self.assertEqual((found, sorted(URLS)), (notes_, proof["opened"]))

    def test_research_that_the_cheaper_model_cannot_finish_goes_to_the_stronger_one(self):
        def gather(*replies):
            with patch.object(cloud, "ask", side_effect=replies) as asked, contextlib.redirect_stdout(io.StringIO()):
                try:
                    found = cloud.gather(self.root, TUE, "자료", {}, "")[0]
                except writer.WriterError as error:
                    found = str(error)
            return found, [call.kwargs["model"] for call in asked.call_args_list]

        both = [writer.RESEARCH_MODEL, writer.MODEL]
        self.assertEqual(("자료", both[:1]), gather(("자료", [])))
        self.assertEqual(("자료", both), gather(writer.WriterError(4, "NO_ANSWER 조사: max_tokens"), ("자료", [])))
        self.assertEqual(("NO_ANSWER 2", both), gather(writer.WriterError(4, "NO_ANSWER 1"), writer.WriterError(4, "NO_ANSWER 2")))
        self.assertEqual(("API_ERROR", both[:1]), gather(writer.Dropped(4, "API_ERROR")))

    @unittest.skipUnless(find_spec("anthropic"), "The publishing job runs without the Claude SDK.")
    def test_only_research_uses_the_cheaper_model(self):
        with patch.object(writer, "client", return_value=self.client(self.reply(usd=10))) as made:
            cloud.ask(self.root, TUE, "사실 검토", system="", content="", schema={})
        self.assertEqual(writer.MODEL, made.return_value.beta.messages.stream.call_args.kwargs["model"])

    def finished_copy(self):
        """A passed draft: the packed facts, Claude's answer and the source file."""
        copy = {"headline": "제목", "opening": "답이에요.", "bridge": "이유예요.", "story_heading": "장면", "blurb": "첫 문단이에요.",
                "content": [{"t": "p", "text": "전압은 9V로 고정됩니다."}], "closing": "끝이에요.", "needs": ["가격은 올리는 날 다시 보세요."]}
        cloud.say(self.root / writer.OUT / f"{TUE}.json", copy)
        (self.root / writer.OUT / f"{TUE}.pack.md").write_text("전압은 5V", encoding="utf-8")
        cloud.say(self.root / "data/days" / f"{TUE}.json", {"generation": {"provider": writer.PROVIDER}, "primary_query": "정격 전압", "tags": ["정격 전압"]})
        (self.root / "agent").mkdir()
        (self.root / cloud.REVIEW).write_text("대조", encoding="utf-8")

    def corrected(self, *_, **__):
        path = self.root / writer.OUT / f"{TUE}.json"
        copy = writer.read(path)
        copy["content"][0]["text"] = "전압은 5V로 고정됩니다."
        cloud.say(path, copy)

    def reread(self, answer, correction=None):
        with patch.object(cloud, "ask", side_effect=answer if isinstance(answer, Exception) else [(answer, [])]) as asked, \
                patch.object(writer, "run", side_effect=correction) as rewrite, contextlib.redirect_stdout(io.StringIO()):
            cloud.write(self.root, TUE)
        return asked, rewrite, writer.read(self.root / "data/days" / f"{TUE}.json")["editor_notes"]

    def test_second_reading_corrects_once_and_leaves_open_points_for_the_person(self):
        self.finished_copy()
        point = lambda level, quote: {"level": level, "quote": quote, "why": "자료에는 5V예요.", "how": "5V로 고쳐요."}
        found = {"problems": [point("fix", "전압은 9V로"), point("check", "답이에요"), point("fix", "원고에 없는 말")]}
        asked, rewrite, left = self.reread(found, self.corrected)
        self.assertIn("전압은 5V", asked.call_args.kwargs["content"])
        self.assertEqual(1, rewrite.call_count)
        self.assertIn("전압은 9V로", rewrite.call_args.args[2])
        self.assertNotIn("원고에 없는 말", rewrite.call_args.args[2])
        self.assertEqual(2, len(left))
        self.assertIn("답이에요", left[0])
        path = self.root / "data/days" / f"{TUE}.json"
        writer.save(path, {**writer.read(path), "editorial": {"headline": "제목"}, "primary_query": "검색어"})
        report = cloud.summary(self.root, TUE)
        self.assertIn("고칠 곳 1개, 고침 1개, 남음 0개", report)
        self.assertIn("가격은 올리는 날", report)
        asked, rewrite, again = self.reread(found)  # a later run must not pay for it again
        self.assertEqual((0, 0, left), (asked.call_count, rewrite.call_count, again))

    def test_a_failed_second_reading_never_costs_the_draft(self):
        self.finished_copy()
        _, rewrite, left = self.reread(writer.WriterError(4, "API_ERROR 529"))
        rewrite.assert_not_called()
        self.assertIn("대조하지 못했습니다", left[0])  # say so instead of looking checked
        self.assertEqual("가격은 올리는 날 다시 보세요.", left[1])
        for error in (writer.WriterError(5, "COPY_REJECTED"), TypeError("x")):
            with self.subTest(error=error):
                (self.root / cloud.WORK / TUE / "review.json").unlink(missing_ok=True)
                _, rewrite, left = self.reread(self.WRONG, error)
                self.assertEqual(1, rewrite.call_count)
                self.assertIn("전압은 9V로", left[0])

    WRONG = {"problems": [{"level": "fix", "quote": "전압은 9V로", "why": "자료에는 5V예요.", "how": "5V로 고쳐요."}]}

    def test_a_correction_that_was_ignored_stays_open(self):
        self.finished_copy()
        _, rewrite, left = self.reread(self.WRONG)  # the rewrite returns the same copy
        self.assertEqual(1, rewrite.call_count)
        self.assertIn("전압은 9V로", left[0])

    def test_second_reading_leaves_money_for_the_pictures(self):
        self.finished_copy()
        cloud.spend(self.root, TUE, "조사", cloud.MAX_USD - cloud.PICTURES_USD)
        asked, rewrite, left = self.reread(self.WRONG)
        self.assertEqual((0, 0), (asked.call_count, rewrite.call_count))
        self.assertIn("대조하지 못했습니다", left[0])

    def test_new_work_starts_only_on_its_own_day(self):
        with patch.object(cloud, "today", return_value="2026-12-24"), patch.object(cloud, "write") as write, \
                self.assertRaises(writer.WriterError) as stop:
            cloud.run(self.root, TUE)
        write.assert_not_called()
        self.assertIn("당일", str(stop.exception))

    def test_starting_over_keeps_the_cost_and_the_old_work(self):
        folder = self.root / cloud.WORK / TUE
        cloud.spend(self.root, TUE, "조사", 1)
        for name in ("research.json", "pictures.json"):
            cloud.say(folder / name, {})
        (folder / "cover-1.png").write_bytes(b"x")
        cloud.restart(self.root, TUE, "pictures")
        self.assertEqual({"cost.json", "research.json", "previous-1"}, {p.name for p in folder.iterdir()})
        cloud.restart(self.root, TUE, "all")
        self.assertEqual({"cost.json", "previous-1", "previous-2"}, {p.name for p in folder.iterdir()})
        self.assertTrue((folder / "previous-1/cover-1.png").exists())

    def test_another_draft_for_the_day_is_left_alone(self):
        cloud.say(self.root / "data/days" / f"{TUE}.json", {"generation": {"provider": "claude-api"}})
        with patch.object(cloud, "write") as write, self.assertRaises(writer.WriterError) as stop:
            cloud.run(self.root, TUE)
        write.assert_not_called()
        self.assertEqual(0, stop.exception.code)


class PictureTests(unittest.TestCase):
    def png(self):
        out = io.BytesIO()
        Image.new("RGB", (1216, 640), "#ccbb99").save(out, "PNG")
        return out.getvalue()

    def seen(self, **change):
        flags = (*pictures.QA, "haru_present", "haru_match", "print_match", "object_first", "crops_clear", "anatomy_ok", "brand_free")
        return {**{k: True for k in flags}, "large_text": ["괄호부터 봐요."], "phone_text": ["괄호부터 봐요."], "fix": "", **change}

    def look(self, answer, kind="visual_1", wanted=("괄호부터 봐요.",)):
        return pictures.look(ROOT, TUE, lambda *a, **k: (answer, []), self.png(), kind,
                             {"teaching_claim": "설명", "korean_labels": list(wanted)}, "주제")

    def test_wrong_lettering_is_drawn_again(self):
        self.assertEqual([], self.look(self.seen())[1])
        self.assertIn("text", self.look(self.seen(large_text=["괄호부더 봐요."]))[1])
        self.assertIn("text", self.look(self.seen(), "cover", ())[1])
        self.assertIn("haru_match", self.look(self.seen(haru_match=False))[1])
        # Two lines on a large picture and one on a phone are the same lettering.
        self.assertEqual([], self.look(self.seen(large_text=["지금", "바로 봐요"], phone_text=["지금 바로 봐요"]), wanted=("지금 바로 봐요",))[1])

    def test_a_comic_panel_needs_haru_himself(self):
        record = {"teaching_claim": "설명", "korean_labels": ["괄호부터 봐요."], "character_id": "haru"}
        found = pictures.look(ROOT, TUE, lambda *a, **k: (self.seen(haru_present=False), []), self.png(), "visual_1", record, "주제")[1]
        self.assertEqual(["haru_present"], found)

    def test_the_chart_is_read_against_its_own_words(self):
        plan = {"origin": "measured_chart", "teaching_claim": "설명", "label": "같은 조건", "unit": "Wh", "data_points": notes(3)["run"]["points"]}
        asked = []

        def ask(*a, **options):
            asked.append(options["content"][2]["text"])
            return self.seen(large_text=["같은 조건", "가 27.5Wh", "나 30Wh", "다 37Wh", "직접 계산한 값 3개"], phone_text=[]), []

        self.assertEqual([], pictures.look(ROOT, TUE, ask, self.png(), "visual_3", plan, "주제")[1])
        self.assertIn("27.5Wh", asked[0])
        plan["data_points"][0]["value"] = 99
        self.assertEqual(["text"], pictures.look(ROOT, TUE, ask, self.png(), "visual_3", plan, "주제")[1])

    def test_a_rejected_picture_is_never_saved_as_final(self):
        found = notes(1)
        identity = cloud.resolve_draft_identity(TUE)
        visual, images = pictures.briefs(TUE, found, identity, rules.WEEKLY_VISUAL_PROFILES["curiosity_mechanism"], cloud.COMIC, "ink_drawing")
        root = Path(tempfile.mkdtemp())
        path = root / "data/days" / f"{TUE}.json"
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps({"visual": visual, "images": images, "editorial": {"reader_question": "주제"}}), encoding="utf-8")
        (root / ".local-drafts/cloud" / TUE).mkdir(parents=True)
        tries = []
        paint = lambda prompt, refs, quality: (tries.append((prompt, quality)), (self.png(), 0.05, ""))[1]
        ask = lambda *a, **k: (self.seen(topic_match=False, large_text=[], fix="Show the label side."), [])
        with patch.object(pictures, "paint", paint), patch.object(pictures.haru_print, "pixel_reasons", return_value=[]):
            with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(writer.WriterError):
                pictures.draw(root, TUE, ask, lambda *a: None, lambda: None)
            with self.assertRaises(writer.WriterError):  # the next run does not buy three more
                pictures.draw(root, TUE, ask, lambda *a: None, lambda: None)
        self.assertEqual([pictures.QUALITY] + [pictures.RETRY_QUALITY] * (pictures.TRIES - 1), [q for _, q in tries])
        self.assertIn("Show the label side.", tries[1][0])
        self.assertFalse((root / images["cover"]["path"]).exists())

    def test_a_paid_drawing_survives_a_failed_review(self):
        root, bought = Path(tempfile.mkdtemp()), []
        plan, record = {"generation_prompt": "x"}, {"teaching_claim": "설명", "korean_labels": ["괄호부터 봐요."]}
        paint = lambda *a: (bought.append(a), (self.png(), 0.05, ""))[1]
        broken = unittest.mock.Mock(side_effect=writer.WriterError(4, "API_ERROR 529"))
        make = lambda ask, guard=lambda: None: pictures.drawn(root, TUE, ask, lambda *a: None, guard, "visual_1", plan, record, [], "주제")
        with patch.object(pictures, "paint", paint):
            with self.assertRaises(writer.WriterError):
                make(broken)
            self.assertEqual(self.png(), make(lambda *a, **k: (self.seen(), []))[0])
        self.assertEqual(1, len(bought))

    def test_a_lost_drawing_is_drawn_once_more_in_the_same_run(self):
        paint = unittest.mock.Mock(side_effect=[pictures.LostAnswer(4, "OPENAI_LOST"), (self.png(), 0.05, "")])
        with patch.object(pictures, "paint", paint):
            picture = pictures.drawn(Path(tempfile.mkdtemp()), TUE, lambda *a, **k: (self.seen(), []), lambda *a: None, lambda: None, "visual_1",
                                     {"generation_prompt": "x"}, {"teaching_claim": "설명", "korean_labels": ["괄호부터 봐요."]}, [], "주제")[0]
        self.assertEqual((self.png(), 2), (picture, paint.call_count))

    def test_lost_answers_are_counted_and_an_outage_waits_for_the_next_run(self):
        root, costs = Path(tempfile.mkdtemp()), []
        with patch.dict(pictures.os.environ, {"OPENAI_API_KEY": "x"}), patch.object(pictures.time, "sleep"), \
                patch.object(pictures.urllib.request, "urlopen", side_effect=TimeoutError()) as sent:
            with self.assertRaises(pictures.LostAnswer):
                pictures.drawn(root, TUE, None, lambda *a: costs.append(a[3]), lambda: None, "cover", {"generation_prompt": "x"}, {}, [], "주제")
            self.assertEqual(2, sent.call_count)
            sent.side_effect = pictures.urllib.error.URLError(ConnectionRefusedError())
            with self.assertRaises(writer.WriterError):
                pictures.send("request")
        self.assertEqual((5, [pictures.LOST_USD] * 2), (sent.call_count, costs))

    def test_chart_refuses_labels_that_do_not_fit(self):
        plan = {"label": "비교", "unit": "Wh", "data_points": notes(3)["run"]["points"]}
        self.assertEqual(1200, pictures.chart(plan).width)
        with self.assertRaises(writer.WriterError):
            pictures.chart({**plan, "unit": "아주 긴 단위 이름 " * 12})

    def test_key_never_reaches_an_error_message(self):
        error = pictures.urllib.error.HTTPError("u", 401, "no", {}, io.BytesIO(json.dumps({"error": {"message": "bad key sk-abc123DEF"}}).encode()))
        with patch.object(pictures.urllib.request, "urlopen", side_effect=error), self.assertRaises(writer.WriterError) as stop:
            pictures.send("request")
        self.assertNotIn("abc123", str(stop.exception))


if __name__ == "__main__":
    unittest.main()
