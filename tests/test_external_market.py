import datetime as dt
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

from blog_pipeline.collection.collect_it import collect_questions, archive_entries, KST
from blog_pipeline.collection.market_observations import observations, technical_leads
from blog_pipeline.collection.collect_life import recurring_leads
from blog_pipeline.collection import google_discovery as google
from blog_pipeline.publishing.market import score, WEIGHTS
from blog_pipeline.publishing.life_followup import check_selected, prepare
from blog_pipeline.publishing.selection_worklist import worklist, review_result

DAY = dt.date(2026, 12, 18)
NOW = dt.datetime.combine(DAY, dt.time(9), KST)
OLD = dict(title="Why does += change a list inside a tuple?", url="https://bugs.python.org/issue11562",
           tag="python", published_at="2011-03-15T22:20:00Z")


class MarketTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.base = self.root / ".local-drafts"
        self.plan = dict(demand_snapshot="missing.json")

    def save(self, name, obj):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(obj))
        return path

    def test_masked_and_stale_measurements(self):
        self.save(".local-drafts/market/demand/2026-12-16.json", dict(observed_on="2026-12-16",
            volume=[dict(url="https://app.mgunexcel.com/keyword",
                         series={"A B": ["<10", 20], "cd": ["<10", "<10"], "bad": [False, 1]})],
            annual=[dict(url="https://datalab.naver.com/keyword/trendResult.naver", end_month="2026-11",
                         series={"ab": [50]*7 + [100] + [0]*4, "cd": [0]*12, "ef": [90]*11})]))
        data = observations(self.base, DAY)
        self.assertEqual(len(data["invalid"]), 2)
        self.assertEqual(data["keywords"]["ab"]["volume"]["naver_30d"], [20, 29])
        self.assertEqual(data["keywords"]["cd"]["volume"]["naver_30d"], [0, 18])
        self.assertEqual(recurring_leads(data), [])
        self.assertFalse(observations(self.base, DAY - dt.timedelta(days=3))["keywords"])
        self.assertNotIn("volume", observations(self.base, dt.date(2027, 1, 16))["keywords"]["ab"])
        self.assertFalse(observations(self.base, dt.date(2027, 2, 1))["keywords"])

    def test_new_topics_and_edits_of_old_questions(self):
        def feed(url):
            if not url.endswith("/git"):
                return "<rss/>"
            def entry(i, title, date):
                return (f'<entry><title>{title}</title><link href="https://stackoverflow.com/questions/{i}/title"/>'
                        f'<updated>2026-12-17T10:00:00Z</updated><published>{date}T10:00:00Z</published></entry>')
            return ("<feed>" + entry(1, "Edited today", "2014-10-01")
                    + entry(2, "Release v2.0", "2026-12-16")
                    + entry(3, "Why is the log different after a merge?", "2026-12-16") + "</feed>")
        result = collect_questions(NOW, feed, Mock(return_value={"items": []}))
        self.assertEqual(len(result["questions"]), 2)
        self.assertEqual(len(result["discovery"]), 1)
        self.assertIn("/3/", result["discovery"][0]["url"])
        self.assertFalse(result["comparisons"])

    def test_backoff_and_unavailable_feeds(self):
        api = Mock(return_value={"backoff": 33})
        result = collect_questions(NOW, Mock(side_effect=OSError()), api)
        api.assert_called_once()
        self.assertEqual(result["archive_status"], "deferred")
        self.assertFalse(result["comparisons"])
        self.assertTrue(all(row.get("error") for row in result["sources"].values()))

    def test_real_issue_archive_and_unrelated_hits(self):
        path = self.save(".local-drafts/it-inbox/archive.json", [OLD])
        archive = archive_entries(path, NOW)
        def lookup(tag, title, end, start):
            name = {"tuple": "Why does += on a tuple raise TypeError?",
                    "localhost": "Access denied for user at localhost from container",
                    "headed": "Playwright headed vs headless screenshots",
                    "undefined": "Angular object prototype null or undefined"}.get(title)
            if not name:
                return {"items": []}
            row = dict(creation_date=int(end.timestamp())-1, question_id=1 if end == NOW else 2,
                       title=name, tags=[tag])
            return {"items": [dict(row, closed_date=1, question_id=3), row]}
        result = collect_questions(NOW, lambda url: "<rss/>", lookup, archive)
        self.assertEqual(len(result["comparisons"]), 1)
        self.assertEqual(result["comparisons"][0]["older"], OLD)
        self.assertTrue(result["comparisons"][0]["recent"]["url"].endswith("/1"))
        self.assertTrue(result["comparisons"][0]["needs_review"])
        self.save(".local-drafts/it-inbox/questions.json", result)
        self.assertFalse(worklist(self.plan, DAY, root=self.root, market_only=True)["market"]["technical_research"])
        self.save(".local-drafts/it-inbox/questions.json", dict(day=str(DAY), focus="skills", questions=[]))
        self.assertEqual(worklist(self.plan, DAY, root=self.root, market_only=True)["market"]["technical_research"]["focus"], "skills")
        next_week = worklist(self.plan, DAY + dt.timedelta(days=7), root=self.root, market_only=True)
        self.assertFalse(next_week["market"]["technical_research"])
        self.assertNotIn("queries", next_week)
        self.assertEqual(next_week["life_status"], "NOT_APPLICABLE")
        self.assertEqual(technical_leads(self.root, DAY), [])

    def candidate(self, day=DAY):
        gap = "같은 과제에서 스킬을 활성화했을 때 발생하는 호출 오류를 비교한다."
        evidence = dict(question="코딩 스킬을 등록해도 호출되지 않는 이유는 뭔가요?", basis="external",
                        question_url="https://stackoverflow.com/questions/79883573/title",
                        checked_on=str(day), existing_page_urls=[], intent_gap=gap,
                        official_url="https://agentskills.io/specification")
        market = dict(group="심화 IT", lifetime="evergreen", cluster="스킬 검증", keyword="skills",
                      competitor_url="https://one.org/article", second_competitor_url="https://two.org/article",
                      gap=gap, scores=WEIGHTS.copy(), comparison="같은 모델의 동일한 요청에서 스킬 사용 여부만 바꾼다.", track="it",
                      engineering_method="기준 요청과 비대상 요청을 함께 입력해 혼동 행렬로 검산한다.",
                      followup_question="작업 설명을 바꾸면 과거 성공한 요청이 여전히 통과하는가?",
                      reader_result="기대 호출과 실제 호출을 대조하는 과제별 평가표를 작성한다.",
                      google_serp=dict(country="KR", checked_on=str(day), query="skills",
                          click_reason=gap, ai_overview="partial", covered=False,
                          results=[dict(type="publisher", url=f"https://{h}.org/article",
                                        finding={"one":"적용 단계와 로그 조회 방법은 설명했지만 오호출 비교가 없다.",
                                                 "two":"성공한 작업은 소개하지만 스킬이 빠진 과제의 결과가 없다."}.get(h))
                                   for h in ("one", "two", "three", "four", "five")]), limitations=gap, test_plan="스킬을 불러야 하는 요청과 무관한 요청의 로그를 대조한다.", surprise=gap,
                      lasting_principle=gap, failure_case=gap, agent_field="skills",
                      developer_task=gap, controls=gap, metric="실제 호출 중 올바른 호출의 비율인 정밀도를 측정한다.",
                      evidence_mode="run", checked_on=str(day), study_url="https://arxiv.org/abs/2603.15401",
                      question_date="2026-11-05", support_url="https://forum.example.org/skills")
        market.update(reader_case=dict(context="developer", checked_on=str(day), url=evidence["question_url"],
                           constraint="같은 스킬이 언제 불필요하게 실행되는지 구별해야 한다.",
                           format="steps", deliverable="호출 결과 확인 순서"),
                      counter_search=dict(checked_on=str(day), query="agent skill invocation evaluation",
                           url="https://another.org/benchmark", covered=False, finding="도구별 속도만 비교하고 실제 호출 여부는 기록하지 않았다.",
                           missing=gap))
        return dict(market=market, external_demand=evidence, queries=[], action="new_article",
                    decision="gap_confirmed", reason=gap, distinct_outcome=gap, existing_page_urls=[],
                    official_evidence=[evidence["official_url"]], public_evidence="catalog.json",
                    source=f"data/automation_cases/{day}.json")

    def test_friday_requires_independent_sources_and_experiment(self):
        report = worklist(self.plan, DAY, root=self.root)
        item = self.candidate()
        self.assertEqual(score(item, report), (87, 20, 12, 20))
        for field, bad in [("checked_on", "2026-01-01"), ("question_date", "2026-12-19"),
                           ("question_date", "2024-01-01"), ("controls", ""), ("metric", ""), ("agent_field","python"), ("evidence_mode","summary"), ("test_plan", ""),
                           ("study_url", "https://stackoverflow.com/q/79883573?ref=1"),
                           ("support_url", ""), ("group", "생활비 절약"), ("lifetime", "seasonal"),
                           ("second_competitor_url", "https://one.org/other")]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                score(dict(item, market=dict(item["market"], **{field:bad})), report)
        report["selection_day"] = "2026-12-17"
        with self.assertRaisesRegex(ValueError, "weekday_life_only"):
            score(item, report)
        item["market"]["group"] = "생활비 절약"
        report["market"]["observations"]["keywords"]["skills"] = dict(google_annual=dict(peak=100, months_at_half_peak=4))
        with self.assertRaisesRegex(ValueError, "check_seasonality"):
            score(item, report)

    def test_friday_handoff_uses_source_id_and_actual_proof(self):
        self.check_developer_handoff(DAY)

    def test_explicit_extra_uses_current_date_and_developer_evidence(self):
        day = DAY + dt.timedelta(days=3)
        self.assertEqual(worklist(self.plan, day, root=self.root)["market"]["trial"]["track"], "practical")
        report = worklist(self.plan, day, root=self.root, market_only=True, manual_it=True)
        self.assertEqual(report["selection_day"], str(day))
        self.assertEqual(report["market"]["trial"]["track"], "it")
        self.assertEqual(report["market"]["trial"]["agent_focus"], "skills")
        with self.assertRaisesRegex(ValueError, "independent_agent_evaluation_required"):
            item = self.candidate(day)
            item["market"]["study_url"] = item["external_demand"]["official_url"]
            score(item, report)
        self.check_developer_handoff(day, manual_it=True)

    def check_developer_handoff(self, day, *, manual_it=False):
        draft = f"{day}-automation"
        self.save("config/content_growth_trial.json", self.plan)
        item = self.candidate(day)
        review = dict(snapshot=self.plan["demand_snapshot"], reviews=[item], rejected_new=[
            dict(question=q, reason=item["reason"], url=f"https://example.org/{i}") for i, q in
            enumerate(["깃에 이미 올린 파일은 왜 추적되나요?", "비동기 반복문은 왜 먼저 끝나나요?"])])
        if manual_it:
            ordinary = review_result(worklist(self.plan, day, root=self.root), review)
            self.assertEqual(ordinary["reason"], "weekday_life_only")
        result = review_result(worklist(self.plan, day, root=self.root, manual_it=manual_it), review)
        self.assertEqual(result["status"], "SELECTED")
        self.assertIn("오호출", result["writing_brief"]["angle"])
        self.assertIn("인사말은 넣지 않고", result["writing_brief"]["author_voice"])
        self.assertEqual(result["writing_brief"]["metric"], item["market"]["metric"])
        self.save(f"docs/tistory/{draft}.json", dict(draft_id=draft, title="테스트", publish_date=str(day),
                                                   publish_ready=True, tistory_category="실전 IT/AI·개발 도구"))
        proof = dict(draft_id=draft, evidence_mode="run", study_url=item["market"]["study_url"],
                     metric="정밀도는 전체 호출 중 올바른 호출의 비율", scope="합성 요청 두 건만 사용했다",
                     artifact="각 요청에 기대한 호출과 실제 호출을 적는다", environment="fixture",
                     input="두 개의 리뷰 요청", command="test", output="same", failure="same", recovery="다시 실행",
                     steps=["기대 호출을 먼저 적으세요", "실제 호출 로그와 비교하세요"],
                     deliverable="호출 결과 확인 순서", success="두 요청 모두 기대와 일치해야 합니다",
                     fallback="오호출이면 설명을 수정하고 재실행하세요",
                     decision="호출 로그와 검출 결과를 따로 보세요", track="it", keyword="skills",
                     variable="리뷰 스킬 사용 여부", before="기본 설정에서 결함 한 건을 찾았다",
                     after="스킬을 켜도 한 건만 찾았다", limits="요청 유형이 달라지면 결과도 달라진다")
        path = self.save(f".local-drafts/it-proof/{draft}.json", proof)
        source = dict(draft_id=draft, publish_date=str(day), content_type="automation_case",
                      content_label="개발·AI 인사이트", format="lead-story-v1",
                      editorial=dict(search_demand=item["external_demand"], opening=proof["decision"],
                                     market_group="심화 IT", story_heading="호출 기록에 빠진 요청"),
                      verification=dict(mode="executed", source_urls=[proof["study_url"]]),
                      news=[dict(content=[dict(t="p", text=proof[k]) for k in
                                ("input", "variable", "before", "after", "metric", "scope", "artifact", "limits", "deliverable", "success", "fallback")]
                                + [dict(t="ul", items=proof["steps"])],
                                 references=[dict(title="공식", url=item["external_demand"]["official_url"]),
                                             dict(title="논문", url=proof["study_url"])])])
        self.save(item["source"], source)
        if manual_it:
            with self.assertRaisesRegex(ValueError, "weekday_life_only"):
                check_selected(self.root, day, draft, "심화 IT", review, source_only=True)
            source.update(publication_mode="manual_extra",
                          manual_extra_reason="사용자가 같은 날짜의 개발 글 추가 제작을 승인했다.",
                          scheduled_at=f"{day}T09:00:00+09:00")
            self.save(item["source"], source)
        records = {}
        with self.assertRaisesRegex(ValueError, "technical results"):
            check_selected(self.root, day, draft, "심화 IT", review, source_only=True)
        proof["failure"] = "오호출"
        path.write_text(json.dumps(proof))
        with self.assertRaisesRegex(ValueError, "greeting"):
            check_selected(self.root, day, draft, "심화 IT", review, source_only=True)
        source["editorial"].update(greeting="안녕하세요. 하루의 생활연구소입니다.",
                                   bridge="스킬이 호출됐는데도 놓친 결함이 있는지 로그를 같이 볼까요?")
        self.save(item["source"], source)
        with self.assertRaisesRegex(ValueError, "story_plan"):
            check_selected(self.root, day, draft, "심화 IT", review, source_only=True)
        proof["story_plan"] = dict(
            references=[dict(url="https://example.org/guide", purpose="호출 진단", flow="문제 뒤에 기록", adapt="첫 요청을 로그와 대조"),
                        dict(url="https://example.org/test", purpose="누락 발견", flow="예제 뒤에 실패", adapt="최종 검출 수를 비교")],
            outline="같은 요청에서 호출과 검출을 나눠 팀의 사용 기준을 정한다", evidence=proof["before"])
        path.write_text(json.dumps(proof))
        check_selected(self.root, day, draft, "심화 IT", review, source_only=True)
        from blog_pipeline.publishing.export_tistory import render_post
        html = self.root / f"docs/tistory/{draft}.html"
        rendered = render_post(draft, source)
        html.write_text(rendered.replace(source["editorial"]["bridge"], "잘못된 버전"))
        with self.assertRaisesRegex(ValueError, "비교 이유"):
            prepare(self.root, records, draft, "심화 IT", review)
        html.write_text(rendered.replace(proof["after"], ""))
        with self.assertRaisesRegex(ValueError, "after"):
            prepare(self.root, records, draft, "심화 IT", review)
        self.assertFalse(records)
        html.write_text(rendered)
        prepare(self.root, records, draft, "심화 IT", review)
        prepare(self.root, records, draft, "심화 IT")
        html.write_text(rendered.replace(proof["scope"], ""))
        with self.assertRaisesRegex(ValueError, "review"):
            prepare(self.root, records, draft, "심화 IT")
        for bad, error in [(dict(verification=dict(mode="source_research")), "verification"),
                           (dict(editorial=dict(source["editorial"], search_demand={})), "search_demand")]:
            self.save(item["source"], dict(source, **bad))
            with self.assertRaisesRegex(ValueError, error):
                check_selected(self.root, day, draft, "심화 IT", review, source_only=True)
        self.assertEqual(records[draft]["lifetime"], "evergreen")

    def test_no_old_scores_or_unsupported_technical_bonus(self):
        report = worklist(self.plan, DAY, root=self.root)
        item = self.candidate()
        for bad in (dict(track="practical"), dict(scores=dict(WEIGHTS, engineering=0)),
                    dict(engineering_method=""), dict(followup_question=""),
                    dict(scores=dict(WEIGHTS, opportunity=10)), dict(scores=dict(WEIGHTS, proof=21))):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                score(dict(item, market=dict(item["market"], **bad)), report)

    def test_google_only_no_naver_dependency(self):
        report = worklist(self.plan, DAY, root=self.root)
        item = self.candidate()
        base = score(item, report)
        terms = report["market"]["observations"]["keywords"]
        terms["skills"] = dict(annual={"peak": 100, "months_at_half_peak": 1},
                              volume={"naver_30d": [100000, 100000]})
        self.assertEqual(score(item, report), base)
        report["market"]["google"]["candidates"] = [dict(keyword="Skills")]
        self.assertEqual(score(item, report)[2], 17)
        terms["skills"]["google_annual"] = dict(peak=40, months_at_half_peak=10)
        item["market"].pop("support_url")
        self.assertEqual(score(item, report)[2], 25)
        item["market"]["scores"]["secondary"] = 10
        with self.assertRaisesRegex(ValueError, "invalid_market_evidence"):
            score(item, report)

    def test_organic_competition_and_click_reason(self):
        report = worklist(self.plan, DAY, root=self.root)
        item = self.candidate()
        search = item["market"]["google_serp"]
        for changes in [dict(ai_overview="answers"), dict(covered=True), dict(country="US"),
                        dict(query="list"), dict(click_reason=""), dict(checked_on="2026-12-17"),
                        dict(results=search["results"][:1]*5),
                        dict(results=search["results"][:2] + [dict(search["results"][0], url="https://one.org/article?utm_source=x")]), dict(results=search["results"][1:])]:
            with self.assertRaises(ValueError):
                score(dict(item, market=dict(item["market"], google_serp=dict(search, **changes))), report)
        for r in search["results"][:4]:
            r["type"] = "official"
        self.assertEqual(score(item, report)[1], 6)
        item["market"]["reader_result"] = item["market"]["comparison"]
        with self.assertRaisesRegex(ValueError, "original"):
            score(item, report)

    def test_suggestions_are_fresh_separated_and_not_counts(self):
        from urllib.error import HTTPError
        reply = json.dumps(["Git ", ["git stash", "git  stash", "git stash 복구", "not git", 99]])
        fetch = Mock(return_value=reply)
        rows = google.collect([("개발", "Git")], DAY, "it", fetch)
        self.assertIn("gl=kr", fetch.call_args.args[0])
        self.assertEqual([r["keyword"] for r in rows["candidates"]], ["git stash 복구", "git stash"])
        self.save(f".local-drafts/google-inbox/{DAY}-it.json", rows)
        self.assertEqual(worklist(self.plan, DAY, root=self.root, market_only=True)["market"]["google"], rows)
        self.assertFalse(google.read_inbox(self.root, DAY, "life")["candidates"])
        self.assertFalse(google.read_inbox(self.root, DAY + dt.timedelta(days=1), "it")["candidates"])
        fetch = Mock(side_effect=HTTPError("url", 429, "slow", {}, None))
        report = google.collect([("a", "a"), ("b", "b")], DAY, "it", fetch)
        self.assertEqual(report["status"], "DIRECT_RESEARCH_REQUIRED")
        fetch.assert_called_once()

    def test_annual_google_korea_and_naver_are_separate(self):
        groups = [dict(url=u, end_month="2026-11", series={"abc": [v]*12}) for u,v in [
            ("https://datalab.naver.com/keyword/trendResult.naver", 90),
            ("https://trends.google.com/trends/explore?geo=US", 40),
            ("https://trends.google.com/trends/explore?geo=KR", 15)]]
        self.save(f".local-drafts/market/demand/{DAY}.json", dict(observed_on=str(DAY), annual=groups))
        data = observations(self.base, DAY)
        self.assertEqual(data["keywords"]["abc"]["google_annual"]["peak"], 15)
        self.assertEqual(data["keywords"]["abc"]["annual"]["peak"], 90)
        self.assertEqual(len(data["invalid"]), 1)
        self.assertEqual(recurring_leads(data)[0]["months"], 12)
