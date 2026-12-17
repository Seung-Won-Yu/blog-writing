import datetime as dt
import json
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest

from blog_pipeline.collection.collect_life import collect, KST, sources
from blog_pipeline.collection.search_demand import ROOT, source_demand_reasons
from blog_pipeline.publishing.selection_worklist import worklist, review_result, life_shortlist


DAY = dt.date(2026, 12, 17)
NOW = dt.datetime.combine(DAY, dt.time(9), tzinfo=KST)
CONFIG = json.loads((ROOT / "config/life_sources.json").read_text())


def feed(entries):
    return "<rss><channel>" + "".join(
        f"<item><title>{title}</title><link>https://test.org/{i}</link><pubDate>{date}</pubDate></item>"
        for i, (title, date) in enumerate(entries)) + "</channel></rss>"


class TestLife(unittest.TestCase):
    def test_weekend_off_and_weekday_focus(self):
        self.assertEqual(collect(CONFIG, NOW + dt.timedelta(days=2), self.fail)["status"], "OFF")
        self.assertEqual(len(dict(sources(CONFIG))), 22)
        for i in range(5):
            now = NOW + dt.timedelta(days=i-3)
            result = collect(CONFIG, now, lambda url: "<rss/>")
            self.assertEqual(result["focus"], CONFIG["focus"][i])
            self.assertEqual(result["status"], "DIRECT_RESEARCH_REQUIRED")

    def test_one_failure_noise_duplicates_and_expired_items(self):
        def fetch(url):
            if url == CONFIG["feeds"]["정책브리핑"]:
                return '<a href="/news/policyNewsView.do?newsId=123"><strong>정책 소식</strong><span>2026.12.16</span></a>'
            if url == CONFIG["feeds"]["Apple 한국"]:
                raise OSError("offline")
            if url == CONFIG["feeds"]["삼성전자 뉴스룸"]:
                return "<bad"
            return feed([("반품 배송비 확인 - A", DAY), ("반품 배송비 확인 - B", DAY),
                         ("학교 전기요금", DAY), ("battery earbuds", DAY),
                         ("사진 용량 특가", DAY), ("통신비", "2026-11-30"),
                         ("교통카드", "2026-12-18"), ("월간 구독 취소", DAY)])
        inbox = collect(CONFIG, NOW, fetch)
        self.assertEqual([r["topic"] for r in inbox["candidates"]], ["구매와 반품", "정기결제"])
        self.assertEqual(sum(bool(v["error"]) for v in inbox["sources"].values()), 2)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root/"config").mkdir()
            (root/"config/life_sources.json").write_text(json.dumps(CONFIG))
            path = root/".local-drafts/life-inbox/2026-12-17.json"
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps(inbox))
            status, rows = life_shortlist(root, DAY, [{"query":"반품", "current_clicks":1}], [])
            self.assertEqual(status, "REVIEW_REQUIRED")
            self.assertTrue(all("topic_signal" not in r for r in rows))
            self.assertNotIn("query", rows[0])
            self.assertEqual(life_shortlist(root, DAY+dt.timedelta(days=1), [], [])[1], [])
            path.write_text(json.dumps(dict(inbox, day="2026-12-15")))
            self.assertEqual(life_shortlist(root, DAY, [], [])[1], [])

    def test_tracking_variants_and_publishers_across_feeds(self):
        def fetch(url):
            if "news.google.com" not in url:
                return "<rss/>"
            return feed([("반품 배송비 확인 - 매체 A", DAY), ("통신비 지원 신청 - 매체 B", DAY),
                         ("반품 수거 날짜 - 매체 C", DAY), ("반품 배송비 확인 - 매체 D", DAY)]
                        ).replace("/0</link>", "/0?utm_source=abc</link>").replace("/2</link>", "/0#part</link>")
        result = collect(CONFIG, NOW, fetch)
        self.assertEqual({r["publisher"] for r in result["candidates"]}, {"매체 A", "매체 B"})
        self.assertTrue(any("utm_source=abc" in r["url"] for r in result["candidates"]))
        self.assertTrue(all(" - " not in r["title"] for r in result["candidates"]))
        self.assertGreater(sum(v["duplicates"] for v in result["sources"].values()), 0)

    def setUp(self):
        self.evidence = dict(basis="external", checked_on=str(DAY), question="반품 배송비는 언제 면제되나요?",
            question_url="https://community.example.org/question", official_url="https://example.com/policy",
            intent_gap="기존 주문 안내에는 빠진 반품 비용 부담 조건을 비교해 판별한다.", existing_page_urls=[])
        self.new = dict(queries=[], decision="gap_confirmed", action="new_article", source="data/days/2026-12-17.json",
            reason=self.evidence["intent_gap"], existing_page_urls=[], distinct_outcome=self.evidence["intent_gap"],
            public_evidence="catalog.json", official_evidence=[self.evidence["official_url"]], external_demand=self.evidence)
        self.new["market"] = dict(group="구매·소비 판단", competitor_url="https://shop.org/post",
            second_competitor_url="https://shop2.org/post", keyword="반품 비용", lifetime="evergreen",
            cluster="쇼핑", support_url="https://help.org/return",
            limitations="월간 관측을 확보하지 못해 독립적인 추가 질문을 확인했습니다.",
            gap="배송비 부담 주체별로 소비자가 대조할 증빙 항목이 빠져 있다.",
            scores=dict(demand=22, gap=19, proof=18, durability=13, engineering=10, series=0),
            track="experiment", test_plan="같은 판매자 배송비 기준의 양쪽에서 최종 부담을 계산한다.",
            engineering_method="정수 금액으로 경계 바로 아래와 위의 주문을 자동 검산한다.",
            comparison="같은 주문을 전체 취소한 경우와 한 상품만 취소한 경우로 비교한다.",
            reader_result="예상 환불액을 주문 내역과 대조할 수 있는 계산표를 남긴다.",
            google_serp=dict(country="KR", checked_on=str(DAY), query="반품 비용", covered=False,
                click_reason="구매자가 주문 내역을 대입해 비용을 나눌 수 있는 계산표가 없다.",
                ai_overview="partial", results=[dict(type="publisher", url=f"https://{h}.org/post",
                             finding={"shop":"배송비 조건은 있지만 부분 취소한 사례가 빠져 있다.",
                                      "shop2":"전체 환불 금액을 계산했지만 쿠폰 회수는 다루지 않았다."}.get(h))
                                               for h in ("shop","shop2","a","b","c")]))
        self.new["market"].update(
            reader_case=dict(checked_on=str(DAY), context="KR", url="https://shop.co.kr/help/return",
                             constraint="반품을 신청하기 전에 쿠폰 회수와 배송비를 함께 확인해야 한다.",
                             format="steps", deliverable="반품 비용 확인 순서"),
            counter_search=dict(checked_on=str(DAY), query="부분 반품 배송료 계산", covered=False,
                                url="https://shop3.org/help", finding="전체 반품 시 배송비와 예외 조건만 비교했다.",
                                missing=self.new["market"]["gap"]))
        self.rejected = [dict(question=q, url=f"https://community.example.org/q/{i}", reason=self.new["reason"])
                         for i, q in enumerate(("통신비 할인 가능 여부", "사진 저장공간 부족"))]
        from blog_pipeline.publishing.market import market_report
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.report = dict(selection_day=str(DAY), snapshot="ref", queries=[dict(query="구독 환불")],
                           market=market_report(folder.name, DAY))
        self.report["market"]["observations"]["keywords"] = {"반품비용": {
            "google_annual": {"months_at_half_peak": 12, "peak": 60}, "volume": {"naver_30d":[220,220]}}}

    def test_life_check_before_images_then_export(self):
        from blog_pipeline.publishing.export_tistory import render_post
        from blog_pipeline.publishing.life_followup import check_selected, prepare

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            def save(path, payload):
                path = root / path
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(payload))
            save("config/content_growth_trial.json", dict(demand_snapshot="none.json"))
            review = dict(snapshot="none.json", reviews=[self.new], rejected_new=self.rejected)
            day, group = str(DAY), self.new["market"]["group"]
            result = review_result(worklist(dict(demand_snapshot="none.json"), DAY, root=root), review)
            self.assertEqual(result["writing_brief"]["reader_tool"], self.new["market"]["reader_result"])
            proof = dict(draft_id=day, track="experiment", keyword="반품 비용", input="가상 주문 한 건",
                         variable="상품 취소 범위", before="모두 취소하면 3만 원", after="한 건만 취소하면 1만 원",
                         decision="부분 취소라면 배송비부터 확인하세요", limits="한 판매자의 예시입니다",
                         reader_check="주문 내역에서 배송비를 찾아보세요", environment="fixture",
                         steps=["주문 내역에서 상품을 고르세요", "회수할 쿠폰 금액을 빼세요"],
                         success="예상액과 실제 환불액이 일치하면 됩니다", fallback="다르면 판매자에게 문의하세요",
                         deliverable="반품 비용 확인 순서", command="compare", output="30000/10000")
            save(f".local-drafts/life-proof/{day}.json", proof)
            source = dict(draft_id=day, publish_date=day, content_type="daily_news", format="lead-story-v1",
                          editorial=dict(search_demand=self.evidence, market_group=group, opening=proof["decision"]),
                          news=[dict(content=[dict(t="p", text=proof[k]) for k in
                                    ("input", "variable", "before", "after", "limits", "reader_check", "deliverable", "success", "fallback")]
                                    + [dict(t="ul", items=proof["steps"])],
                                     references=[dict(title="공식", url=self.evidence["official_url"])])])
            save(self.new["source"], source)
            with self.assertRaisesRegex(ValueError, "story_heading"):
                check_selected(root, DAY, day, group, review, source_only=True)
            source["editorial"]["story_heading"] = "한 개만 돌려보내면 얼마가 남을까?"
            save(self.new["source"], source)
            check_selected(root, DAY, day, group, review, source_only=True)
            self.assertFalse((root / "docs").exists())
            save(f"docs/tistory/{day}.json", dict(draft_id=day, title="반품 배송비", publish_date=day,
                                                 publish_ready=True, tistory_category="똑똑한 소비"))
            html = root / f"docs/tistory/{day}.html"
            rendered = render_post(day, source)
            for bad in (rendered.replace(proof["steps"][0], "누락"),
                        rendered.replace(proof["fallback"], '<b hidden>'+proof["fallback"]+'</b>'),
                        rendered.replace(proof["success"], ""), rendered.replace(proof["deliverable"], ""),
                        rendered.replace("<li>", "<p>").replace("</li>", "</p>")):
                html.write_text(bad)
                with self.assertRaisesRegex(ValueError, "steps|deliverable"):
                    prepare(root, {}, day, group, review)
            quote = proof["reader_check"]
            for replacement in ['<span hidden>'+quote+'</span>', '<script>'+quote+'</script>',
                                '<span style="display: none">'+quote+'</span>', '<!--'+quote+'-->',
                                '<span class="digest-references">'+quote+'</span>',
                                '<span class="digest-related-posts">'+quote+'</span>']:
                html.write_text(rendered.replace(quote, replacement))
                with self.subTest(replacement=replacement), self.assertRaisesRegex(ValueError, "reader_check"):
                    prepare(root, {}, day, group, review)
            html.write_text(rendered.replace("digest-lead", "other"))
            with self.assertRaisesRegex(ValueError, "decision"):
                prepare(root, {}, day, group, review)
            html.write_text(rendered.replace("href=", "data-href="))
            with self.assertRaisesRegex(ValueError, "공식"):
                prepare(root, {}, day, group, review)
            html.write_text(rendered.replace(quote, "주문 내역에서 <strong>배송비</strong>를 찾아보세요"))
            records = {}
            prepare(root, records, day, group, review)
            self.assertEqual(records[day]["track"], "experiment")

    def test_external_demand_independent_of_snapshot_and_traceable_to_cited_source(self):
        with tempfile.TemporaryDirectory() as folder:
            ref = "data/search_demand/2026-12-15.json"
            report = worklist({"demand_snapshot":ref}, DAY, root=folder)
            self.assertTrue(report["refresh_due"])
            self.assertEqual(review_result(report, dict(snapshot=ref, reviews=[self.new], rejected_new=self.rejected))["status"], "SELECTED")
        identity = SimpleNamespace(publish_date=str(DAY), content_type="daily_news")
        source = dict(editorial=dict(search_demand=self.evidence),
                      news=[dict(references=[dict(kind="official",url=self.evidence["official_url"])])])
        self.assertEqual(source_demand_reasons(source, identity), [])
        for bad in [dict(query="구독 환불"), dict(current_clicks=10), dict(checked_on="2026-12-16"),
                    dict(question_url="https://example.com/q"), dict(question_url="https://news.google.com/articles/x"),
                    dict(question_url=""), dict(existing_page_urls=["https://external.org/1"])]:
            evidence = dict(self.evidence, **bad)
            source["editorial"]["search_demand"] = evidence
            self.assertTrue(source_demand_reasons(source, identity))
            review = dict(snapshot="ref", reviews=[dict(self.new, external_demand=evidence)], rejected_new=self.rejected)
            self.assertEqual(review_result(self.report, review)["status"], "RESEARCH_REQUIRED")
        source["editorial"]["search_demand"] = self.evidence
        source["news"][0]["references"] = []
        self.assertTrue(source_demand_reasons(source, identity))

    def test_new_beats_earlier_refresh_and_fallback_requires_three_distinct_rejections(self):
        refresh = dict(action="refresh_existing", page_url="https://won0322.tistory.com/226",
                       queries=["구독 환불"], decision="gap_confirmed", source="data/days/2026-10-02.json",
                       reason=self.new["reason"], public_evidence="public.json",official_evidence=self.new["official_evidence"])
        review = dict(snapshot="ref", reviews=[refresh, self.new], rejected_new=self.rejected)
        self.assertEqual(review_result(self.report, review)["target"], self.new)
        review["reviews"] = [refresh]
        rejected = [dict(question=q, url=f"https://example.com/why/{i}", reason=self.new["reason"])
                    for i, q in enumerate(["통신비 할인 가능 여부", "사진 저장공간 부족", "교통카드 할인 조건"])]
        review["rejected_new"] = rejected[:2] + [rejected[0]]
        self.assertEqual(review_result(self.report, review)["reason"], "three_new_questions_required")
        review["rejected_new"] = rejected
        self.assertEqual(review_result(self.report, review)["target"], refresh)

    def test_research_priority_looks_beyond_first_page_and_breaks_only_ties(self):
        from blog_pipeline.publishing.market import market_report
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root/"config").mkdir()
            (root/"config/life_sources.json").write_text(json.dumps(CONFIG))
            path = root/".local-drafts/life-inbox/2026-12-17.json"
            path.parent.mkdir(parents=True)
            leads = [dict(topic="저장 공간", title=str(i)) for i in range(20)]
            leads += [dict(topic=t) for t in ["구매와 반품", "공공서비스", "생활요금"]]
            path.write_text(json.dumps(dict(day=str(DAY), candidates=leads)))
            market = market_report(root, DAY)
            _, rows = life_shortlist(root, DAY, [], [], research_first=market["research_first"])
            self.assertEqual(len(rows), 18)
            self.assertEqual([r["topic"] for r in rows[:3]], ["구매와 반품","공공서비스","생활요금"])
        other = dict(self.new, external_demand=dict(self.evidence, question_url="https://community.example.org/second", question="사진 저장 공간이 왜 그대로인가요?"),
                     market=dict(self.new["market"], group="디지털 생활", scores=self.new["market"]["scores"].copy()))
        review = dict(snapshot="ref", reviews=[other, self.new], rejected_new=self.rejected[:1])
        market["observations"] = self.report["market"]["observations"]
        report = dict(self.report, market=market)
        self.assertEqual(review_result(report, review)["target"], self.new)
        other["market"]["scores"]["demand"] += 1
        self.assertEqual(review_result(report, review)["target"], other)

    def test_ranking_ignores_blog_signal_and_checks_all_candidates(self):
        other = dict(self.new, external_demand=dict(self.evidence, question_url="https://community.example.org/second", question="구독을 중단하면 잔여 기간도 환불되나요?"),
                     market=dict(self.new["market"], observed_query="구독 환불",
                                 scores=dict(self.new["market"]["scores"], demand=15)))
        review = dict(snapshot="ref", reviews=[other, self.new], rejected_new=self.rejected[:1])
        result = review_result(self.report, review)
        self.assertEqual(result["target"], self.new)
        self.assertEqual([r["total"] for r in result["ranking"]], [82, 75])
        other["market"]["scores"]["demand"] = 21
        self.assertEqual(review_result(self.report, review)["target"], self.new)
        other["market"]["scores"]["demand"] = 25
        self.assertEqual(review_result(self.report, review)["target"], other)
        other["market"]["observed_query"] = "unverified"
        self.assertNotIn("blog", review_result(self.report, review)["ranking"][0])
        for value in (26, -1, True, "10", 2.2):
            other["market"]["scores"]["demand"] = value
            self.assertEqual(review_result(self.report, review)["status"], "RESEARCH_REQUIRED")
        other["market"]["scores"]["demand"] = 20
        other["market"]["competitor_url"] = self.evidence["official_url"]
        self.assertEqual(review_result(self.report, review)["status"], "RESEARCH_REQUIRED")

    def test_no_blog_only_selection_or_repetition(self):
        review = dict(snapshot="ref", reviews=[self.new], rejected_new=self.rejected[:1])
        self.assertEqual(review_result(self.report, review)["status"], "RESEARCH_REQUIRED")
        review["reviews"].append(self.new)
        self.assertEqual(review_result(self.report, review)["status"], "RESEARCH_REQUIRED")
        blog_only = dict(self.new, queries=["구독 환불"])
        del blog_only["external_demand"]
        self.assertEqual(review_result(self.report, dict(snapshot="ref", reviews=[blog_only]))["status"],
                         "RESEARCH_REQUIRED")

    def test_substantive_competition_and_distinct_questions(self):
        review = dict(snapshot="ref", reviews=[self.new], rejected_new=self.rejected)
        result = review_result(self.report, review)
        self.assertEqual(len(result["writing_brief"]["competition"]), 2)
        duplicate = dict(self.rejected[1], url=self.rejected[0]["url"] + "?utm_source=repost")
        result = review_result(self.report, dict(review, rejected_new=[self.rejected[0], duplicate]))
        self.assertEqual(result["reason"], "three_new_questions_required")
        market = self.new["market"]
        market["google_serp"]["results"][0].pop("finding")
        self.assertEqual(review_result(self.report, review)["reason"], "record_two_competitor_findings")

    def test_missing_reader_or_strong_competitor_holds_only_that_candidate(self):
        market = self.new["market"]
        counter = market["counter_search"]
        case = market["reader_case"]
        for change in (dict(reader_case=None), dict(reader_case=dict(case, url="https://forum.org/t/1")),
                       dict(counter_search=dict(counter, checked_on="2026-12-16")),
                       dict(counter_search=dict(counter, covered=True)),
                       dict(counter_search=dict(counter, query="비용 반품")),
                       dict(counter_search=dict(counter, url=market["competitor_url"]+"?utm_source=abc"))):
            weak = dict(self.new, external_demand=dict(self.evidence, question_url="https://community.org/2",
                        question="쿠폰으로 결제한 상품도 반품할 수 있나요?"), market=dict(market, **change))
            review = dict(snapshot="ref", reviews=[weak, self.new], rejected_new=self.rejected[:1])
            result = review_result(self.report, review)
            self.assertEqual(result["target"], self.new)
            self.assertEqual(len(result["held"]), 1)
            self.assertEqual(review_result(self.report, dict(review, reviews=[weak],
                             rejected_new=self.rejected))["reason"], "weak_reader_value")

    def test_weak_topic_cannot_buy_a_win_with_popularity(self):
        market = self.new["market"]
        weak = dict(self.new, external_demand=dict(self.evidence, question_url="https://community.example.org/other",
                                                 question="배송비를 결제한 뒤 쿠폰을 쓰면 환불되나요?"),
                    market=dict(market, scores=dict(demand=25, gap=20, proof=11, durability=20, engineering=10, series=5),
                                followup_question="다음 주문에서 남은 쿠폰의 유효기간은 어떤 규칙으로 계산할까?"))
        review = dict(snapshot="ref", reviews=[weak, self.new], rejected_new=self.rejected[:1])
        result = review_result(self.report, review)
        self.assertEqual(result["target"], self.new)
        self.assertEqual(result["held"][0]["weak"], ["proof"])
        result = review_result(self.report, dict(review, reviews=[weak], rejected_new=self.rejected))
        self.assertEqual(result["reason"], "weak_reader_value")
        weak["market"]["test_plan"] = market["comparison"]
        self.assertEqual(review_result(self.report, review)["reason"], "distinct_gap_comparison_result_and_test_required")
