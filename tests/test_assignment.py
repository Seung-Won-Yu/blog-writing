import datetime as dt
from pathlib import Path
import tempfile
import unittest

import test_external_market as fixtures
from blog_pipeline.collection import google_discovery as google, weekday
from blog_pipeline.editorial_assignment import assignment_for, check_assignment_copy
from blog_pipeline.publishing.market import reader_evidence_issues, weights_for
from blog_pipeline.publishing.selection_worklist import review_result, worklist


DAY = dt.date(2026, 12, 22)


class AssignmentTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.plan = dict(demand_snapshot="missing.json")
        self.report = worklist(self.plan, DAY, root=self.root)
        self.entry = self.report["market"]["assignment"]

    def candidate(self, battery=True):
        item = fixtures.MarketTest().candidate(DAY)
        entry = self.entry
        item.update(source=f"data/days/{DAY}.json", official_evidence=entry["sources"].copy())
        item["external_demand"].update(question=entry["question"], official_url=entry["sources"][0])
        market = item["market"]
        market.update(group="디지털 생활", track="practical", scores=weights_for(DAY).copy(),
                      keyword=entry["keyword"])
        if not battery:
            market["keyword"] = "사진 용량 줄이기"
            item["external_demand"].update(question="사진을 압축해도 파일이 너무 커요", question_url="https://example.org/photo")
        market["google_serp"]["query"] = market["keyword"]
        for row in market["google_serp"]["results"]:
            row["solves_task"] = False
        market["reader_case"].update(context="KR", local_excerpt="보조배터리 정격 용량을 읽는 방법을 알려주세요")
        market["counter_search"]["kind"] = "article"
        return item

    def review(self, *items):
        rejected = [dict(question=q, reason="공식 설명에서 독자가 찾는 해결 순서를 바로 제시한다.",
                         url=f"https://example.org/{i}") for i, q in enumerate(
                             ["정부24 인쇄 오류 확인 방법", "폐가전 수거 비용은 얼마인가요", "환불 기준이 어떻게 되나요"])]
        return review_result(self.report, dict(snapshot=self.plan["demand_snapshot"],
                                               reviews=list(items), rejected_new=rejected[:3-len(items)]))

    def test_one_day_not_other_slots(self):
        self.assertIsNone(assignment_for(DAY + dt.timedelta(days=1), "life"))
        self.assertIsNone(worklist(self.plan, DAY, root=self.root, manual_it=True)["market"]["assignment"])
        self.assertEqual(google.discovery_seeds(Path(__file__).resolve().parents[1], DAY, "life")[0],
                         ("휴대폰 사용", "보조배터리 용량"))
        item = self.candidate()
        item["market"]["scores"]["series"] = 0
        result = self.review(self.candidate(False), item)
        self.assertEqual(result["status"], "SELECTED", result.get("reason"))
        self.assertEqual(result["target"], item)
        self.assertEqual(result["writing_brief"]["assignment"], self.entry)
        self.assertEqual(self.review()["reason"], "verify_assigned_topic")
        item["official_evidence"].pop()
        self.assertEqual(self.review(item)["reason"], "verify_assigned_topic")

    def test_assignment_does_not_count_as_search_demand(self):
        now = dt.datetime.combine(DAY, dt.time(9), google.KST)
        empty = weekday.run("life", now, root=self.root, fetch=lambda *args: dict(error="timeout"))
        self.assertEqual(empty["status"], "DIRECT_RESEARCH_REQUIRED")
        self.assertFalse(any(empty["counts"].values()))
        self.assertEqual(empty["research_queue"][0]["observed_keywords"], [])
        def fetch(channel, *_):
            if channel == "feeds":
                return dict(candidates=[])
            rows = [dict(topic="휴대폰 사용", keyword=self.entry["keyword"])]
            return dict(candidates=rows, review_groups=google.review_groups(rows, None))
        result = weekday.run("life", now, root=self.root, fetch=fetch)
        self.assertEqual(result["counts"]["google"], 1)
        queue = result["research_queue"]
        self.assertEqual(len(queue), 1)
        self.assertEqual(queue[0]["observed_keywords"], [self.entry["keyword"]])

    def test_avoid_repeating_an_answer(self):
        item = self.candidate()
        row = item["market"]["google_serp"]["results"][4]
        row["solves_task"] = "false"
        self.assertIn("inspect_direct_answers", self.review(item)["held"][0]["weak"])
        row["solves_task"] = True
        self.assertIn("task_already_solved", self.review(item)["held"][0]["weak"])
        other = self.candidate(False)
        other["market"]["google_serp"]["covered"] = True
        self.assertEqual(self.review(other, self.candidate())["status"], "SELECTED")

    def test_competing_tool_needs_real_comparison_even_on_friday(self):
        day = dt.date(2026, 12, 25)
        item = fixtures.MarketTest().candidate(day)
        market = item["market"]
        market["scores"] = weights_for(day)
        for row in market["google_serp"]["results"]:
            row["solves_task"] = False
        market["google_serp"]["results"][0]["type"] = "tool"
        counter = market["counter_search"]
        counter["kind"] = "tool"
        report = worklist(self.plan, day, root=self.root)
        self.assertIn("tool_input_output", reader_evidence_issues(item, report))
        counter.update(sample_input="리뷰가 필요한 요청과 무관한 요청 한 쌍을 넣었다.",
                       actual_output="선택된 스킬 이름만 남고 과제 결과는 남지 않았다.")
        self.assertEqual(reader_evidence_issues(item, report), [])

    def test_copy_and_priority(self):
        terms = ["사진 줄이기 무료", "사진 줄이기 50KB"]
        group = google.review_groups([dict(topic="저장 공간", keyword=t) for t in terms], None)[0]
        self.assertEqual(group["keyword"], terms[1])
        html = "<p>보조배터리 정격용량 P15ZM PLM11ZM</p>"
        links = "".join(f'<a href="{url}">사양</a>' for url in self.entry["sources"])
        check_assignment_copy(self.entry, html + links)
        for incomplete in (html, html.replace("PLM11ZM", "<span hidden>PLM11ZM</span>") + links):
            with self.assertRaises(ValueError):
                check_assignment_copy(self.entry, incomplete)
