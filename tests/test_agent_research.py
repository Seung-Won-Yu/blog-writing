import datetime as dt
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock
from urllib.error import HTTPError

from blog_pipeline.collection import agent_research as agents, google_discovery as google
from blog_pipeline.publishing.life_followup import check_proof

FRIDAY = dt.date(2026, 12, 18)
NOW = dt.datetime.combine(FRIDAY, dt.time(9), google.KST)


class AgentEditionTest(unittest.TestCase):
    def test_four_fridays_and_six_different_labs(self):
        self.assertEqual([agents.focus(FRIDAY + dt.timedelta(weeks=i)) for i in range(4)],
                         ["skills", "models", "workflows", "evals"])
        labs = [seed for n in range(28) for topic, seed in google.discovery_seeds(
            google.ROOT, FRIDAY + dt.timedelta(days=n-1), "life") if topic == "생활 실험"]
        self.assertEqual(len(set(labs)), 6)

    def test_review_groups_preserve_observations(self):
        d = FRIDAY - dt.timedelta(days=1)
        rows = [("소비자 분쟁", "헬스장"), ("정기결제", "결제"), ("시간 절약", "PDF")]
        fetch = Mock(side_effect=[json.dumps([k+" ", [k+" "+v for v in values]]) for k, values in
                                  [("헬스장", ["환불", "참교육"]), ("결제", ["취소"]), ("PDF", ["용량"]) ]])
        result = google.collect(rows, d, "life", fetch)
        self.assertEqual(len(result["candidates"]), 4)
        self.assertEqual([r["family"] for r in result["review_groups"]], ["시간 절약", "취소·환불"])
        self.assertEqual(result["review_groups"][1]["related"], ["결제 취소"])

    def test_external_questions_and_papers_are_separate(self):
        issue = dict(created_at=NOW.isoformat(), title="Which skill gets called?",
                     html_url="https://github.com/openai/codex/issues/304")
        def fetch(url, **kwargs):
            if url in agents.PAPERS:
                return """<rss><channel><item><title>Evaluating agent skills</title>
                <link>https://arxiv.org/abs/2612.12345</link>
                <pubDate>Wed, 16 Dec 2026 00:00:00 GMT</pubDate></item></channel></rss>"""
            return json.dumps({"items": [dict(issue, html_url=issue["html_url"]+"1", title="Context menu"),
                                        dict(issue, html_url="https://example.org/issues/123"),
                                        dict(issue, html_url=issue["html_url"]+"2", pull_request={}),
                                        dict(issue, html_url=issue["html_url"]+"3", created_at="2024-01-01T00:00:00Z"),
                                        dict(issue, html_url=issue["html_url"]+"4", state_reason="duplicate"),
                                        issue]})
        report = agents.collect(NOW, fetch)
        self.assertEqual(len(report["questions"]), 1)
        self.assertEqual(len(report["papers"]), 1)
        self.assertEqual(report["questions"][0]["field"], "skills")
        self.assertTrue(report["papers"][0]["needs_review"])

    def test_rate_limit_does_not_trigger_repeat_search(self):
        fetch = Mock(side_effect=[HTTPError("url", 429, "slow", {}, None), OSError(), OSError()])
        report = agents.collect(NOW, fetch)
        self.assertEqual(fetch.call_count, 3)
        self.assertTrue(report["sources"]["skills"]["deferred"])
        self.assertEqual(report["status"], "DIRECT_RESEARCH_REQUIRED")

    def test_research_needs_visible_metric_and_citation_but_no_invented_command(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            folder = root / ".local-drafts/it-proof"
            folder.mkdir(parents=True)
            html = root / "docs/tistory/d.html"
            html.parent.mkdir(parents=True)
            market = dict(track="it", keyword="스킬", evidence_mode="research",
                          study_url="https://arxiv.org/abs/2603.15401")
            proof = dict(**market, draft_id="d", input="코드 리뷰용 요청", variable="스킬 활성화 여부", metric="총 호출 중 올바른 호출의 비율",
                         scope="두 작업의 공개 평가", artifact="요청별로 호출 여부를 기록한다", before="스킬 없이 실행한 결과", after="스킬이 있을 때의 결과",
                         decision="독립 테스트로 한 번 더 확인", limits="과제별로 결과가 달랐다")
            market["reader_case"] = dict(format="steps", deliverable="과제별 호출 점검")
            proof.update(steps=["전체 호출을 기록한다", "올바른 호출을 센다"], success="기대와 같으면 유지한다",
                         fallback="다르면 과제를 분리한다", deliverable="과제별 호출 점검")
            (folder / "d.json").write_text(json.dumps(proof))
            body = ('<p class="digest-lead">' + proof["decision"] + '</p>'
                    + "".join("<p>" + proof[k] + "</p>" for k in ("input", "variable", "before", "after", "limits", "scope", "artifact")))
            body += ("<h3>과제별 호출 점검</h3><ul><li>전체 호출을 기록한다</li><li>올바른 호출을 센다</li></ul>"
                     "<p>기대와 같으면 유지한다</p><p>다르면 과제를 분리한다</p>")
            citation = f'<a href="{market["study_url"]}">출처</a>'
            for suffix in [citation, proof["metric"]]:
                html.write_text(body + "<p>" + suffix + "</p>")
                with self.assertRaisesRegex(ValueError, "Cite|metric"):
                    check_proof(root, "d", market)
            html.write_text(body + citation + "<p>" + proof["metric"] + "</p>")
            check_proof(root, "d", market)
            with self.assertRaisesRegex(ValueError, "Match"):
                check_proof(root, "d", dict(market, evidence_mode="run"))
