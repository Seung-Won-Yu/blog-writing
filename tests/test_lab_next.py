import datetime as dt
import json
from pathlib import Path
import tempfile
import unittest

import test_external_market as fixtures
from blog_pipeline.collection import google_discovery, weekday
from blog_pipeline.publishing.market import weights_for, score, reader_evidence_issues
from blog_pipeline.publishing.schedule_audit import audit
from blog_pipeline.publishing.selection_worklist import worklist
from blog_pipeline.publishing.writing import editing_notes


class LabTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def save(self, name, data):
        target = self.root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(data))

    def test_friday_recovery_requires_separate_real_evidence(self):
        monday = dt.date(2026, 12, 21)
        result = lambda: audit(self.root, monday)
        self.assertEqual([r["day"] for r in result()], ["2026-12-17", "2026-12-18"])
        extra = "2026-12-21-automation"
        self.save(".local-drafts/2026-12-18.recovery.json", dict(approved=True, draft_id=extra))
        self.save(".local-drafts/2026-12-21.run.json", dict(status="COMPLETE", draft_id=str(monday)))
        self.assertEqual(result()[-1]["status"], "RECOVERY_PENDING")
        self.save(f".local-drafts/{extra}.run.json", dict(draft_id=extra, status="COMPLETE", final_guard="COMPLETE",
                  bundle="READY", visual_review="PASS", tests="PASS", commit="a"*40, actions="success", published_qa="PASS"))
        self.save(f"docs/tistory/{extra}.json", dict(publish_ready=True))
        self.assertEqual(result()[-1]["status"], "RECOVERY_PENDING")
        self.save("data/automation_cases/2026-12-21.json", dict(draft_id=extra, publication_mode="manual_extra"))
        self.assertEqual(result()[-1]["status"], "CHECK_TRACKING")
        self.save(".local-drafts/followup.json", {extra:dict(title="실험")})
        self.assertEqual([r["day"] for r in result()], ["2026-12-17"])

    def test_corrupt_receipt_never_prevents_today(self):
        self.save(".local-drafts/2026-12-17.run.json", dict(status=[], draft_id="2026-12-17"))
        self.assertEqual(audit(self.root, dt.date(2026,12,18))[0]["status"], "CONTINUE_REQUIRED")

    def test_unusable_channel_does_not_erase_other_evidence(self):
        row = dict(title="Agent skill fails", url="https://example.org/1")
        def collect(channel, *args):
            return dict(google=dict(candidates=[{}]), issues=dict(questions=[row]),
                        papers=dict(papers=[row]), supplement={})[channel]
        result = weekday.run("it", fixtures.NOW, root=self.root, fetch=collect)
        self.assertEqual(result["failures"]["google"], "invalid_rows")
        self.assertEqual(result["counts"]["questions"], 1)
        result = weekday.run("it", fixtures.NOW + dt.timedelta(days=7), root=self.root,
                             fetch=lambda *args: dict(papers=[row]))
        self.assertEqual(result["status"], "DIRECT_RESEARCH_REQUIRED")

    def test_new_score_and_reusable_material(self):
        day = dt.date(2026,12,25)
        old = fixtures.MarketTest().candidate()
        item = json.loads(json.dumps(old).replace("2026-12-18", str(day)))
        report = worklist(dict(demand_snapshot="missing.json"), day, root=self.root)
        self.assertNotIn("takeaway", weights_for(dt.date(2026,12,21)))
        item["market"]["scores"] = weights_for(day).copy()
        self.assertEqual(sum(item["market"]["scores"].values()), 100)
        self.assertEqual(score(item, report)[0], 92)
        item["market"]["scores"]["takeaway"] = 5
        self.assertIn("reusable_material", reader_evidence_issues(item, report))
        notes = editing_notes({"editorial":{}}, dict(item["market"], reader_case={"format":"code"}))
        self.assertTrue(any("재사용" in n for n in notes))

    def test_distinct_prompts_are_not_demand(self):
        sources = [("시간 절약", "pdf 압축"), ("시간 절약","csv 정리"), ("교통","K패스"), ("통신비","통신비 할인")]
        queue = google_discovery.research_queue({}, [], "life", sources)
        self.assertEqual(len({q["family"] for q in queue[:3]}), 3)
        self.assertTrue(all(q["origin"] == "catalog" and q["lab_prompt"] for q in queue))

    def test_home_targets_and_public_samples(self):
        import re
        root = Path(__file__).resolve().parents[1]
        home = (root / "design/haru/lab-entry.html").read_text()
        lab = root / "docs/lab"
        html = (lab / "index.html").read_text()
        links = set(re.findall(r'/lab/#([a-z]+)', home))
        self.assertEqual(links, {"csv", "skills", "pdf"})
        for key in links:
            self.assertIn(f'<section id="{key}"', html)
            self.assertIn(f'href="#{key}"', html)
        for f in re.findall(r'(?:src|href)="([^"]+)"', html):
            if not f.startswith(("#", "https://")):
                self.assertTrue((lab / f).is_file(), f)
        self.assertTrue((lab / "../tistory/assets/2026-12-17/숫자-판독-300.webp").is_file())
