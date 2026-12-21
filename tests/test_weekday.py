from datetime import datetime, timedelta
from io import StringIO
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

from blog_pipeline.collection import collect_it, collect_life, weekday, google_discovery as google
from blog_pipeline.collection.inbox_io import previous
from blog_pipeline.publishing.market import market_report


class CollectorCLI(unittest.TestCase):
    def test_help_and_invalid_arguments_never_collect(self):
        for module in (collect_life, collect_it):
            for arg, code in (("-h", 0), ("--help", 0), ("--typo", 2), ("unexpected", 2)):
                with (
                    self.subTest(module=module.__name__, arg=arg),
                    patch("sys.argv", [module.__name__, arg]),
                    patch("sys.stdout", new_callable=StringIO) as out,
                    patch("sys.stderr", new_callable=StringIO) as err,
                    patch.object(weekday, "run", return_value={}) as run,
                ):
                    with self.assertRaises(SystemExit) as exit_info:
                        module.main()
                    run.assert_not_called()
                    self.assertEqual(exit_info.exception.code, code)
                    self.assertIn("--help" if code == 0 else arg, (out if code == 0 else err).getvalue())

    def test_scheduled_command_without_options_still_collects_once(self):
        for module, lane in ((collect_life, "life"), (collect_it, "it")):
            with (
                self.subTest(lane=lane),
                patch("sys.argv", [module.__name__]),
                patch("sys.stdout", new_callable=StringIO) as out,
                patch.object(weekday, "run", return_value={"lane": lane}) as run,
            ):
                module.main()
                run.assert_called_once()
                self.assertEqual(run.call_args.args[0], lane)
                self.assertEqual(run.call_args.args[1].tzinfo, module.KST)
                self.assertEqual(json.loads(out.getvalue()), {"lane": lane})


class ScheduledCollection(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.now = datetime(2026, 12, 18, 9, tzinfo=google.KST)

    def test_queue_separates_unverified_queries_from_observations(self):
        keyword = "pdf 압축 용량 줄이기"
        observed = dict(candidates=[dict(keyword=keyword, seed="pdf 압축")],
                        review_groups=[dict(keyword=keyword, family="시간 절약")])
        leads = [dict(title="PDF 압축 제출 가이드", url="https://example.org/a"),
                 dict(title="동영상 압축 규격", url="https://example.org/b")]
        queue = google.research_queue(observed, leads, "life", [("시간 절약", "pdf 압축"), ("교통", "K패스")])
        self.assertEqual(queue[0]["origin"], "suggestion")
        self.assertEqual(queue[0]["related_leads"], leads[:1])
        fallback = google.research_queue({}, [], "life", [("교통", "K패스")])
        self.assertEqual(fallback[0]["origin"], "catalog")
        self.assertIn("화질", queue[0]["competitor_query"])
        self.assertIn("제출", queue[0]["case_query"])
        self.assertEqual(len(observed["candidates"]), 1)
        issue = google.research_queue({}, [dict(title="Agent skills failing", url="https://x.org/1")], "it")[0]
        self.assertIn("benchmark", issue["competitor_query"])
        self.assertIn("github.com", issue["case_query"])

    def test_timed_out_process_and_unusable_output(self):
        with patch.object(subprocess, "run", side_effect=[
            subprocess.TimeoutExpired("test", 2), subprocess.CompletedProcess([], 2),
            subprocess.CompletedProcess([], 0, b"not json"),
            subprocess.CompletedProcess([], 0, b'{"day":"2026-12-17"}')
        ]) as process:
            for err in ("TimeoutExpired", "exit_2", "JSONDecodeError", "ValueError"):
                self.assertEqual(weekday.request("feeds", "life", self.now, timeout=2)["error"], err)
            self.assertEqual(process.call_args.kwargs["timeout"], 2)

    def test_it_channels_fail_independently_and_keep_only_same_day(self):
        calls = []
        def collect(name, lane, now):
            calls.append(name)
            if name == "issues":
                return dict(questions=[dict(title="Skill skipped", url="https://example.com/1")],
                            sources={"models":dict(error="HTTPError", deferred=True)})
            if name == "papers":
                raise TimeoutError
            return dict(error="exit_2")
        first = weekday.run("it", self.now, root=self.root, fetch=collect)
        self.assertEqual(first["counts"]["questions"], 1)
        self.assertEqual(first["status"], "REVIEW_REQUIRED")
        self.assertEqual(first["failures"]["papers"], "TimeoutError")
        self.assertTrue(first["manual"])
        second = weekday.run("it", self.now, root=self.root, fetch=collect)
        self.assertEqual(calls.count("issues"), 1)
        self.assertEqual(second["retained_today"], ["questions"])
        report = market_report(self.root, self.now.date())
        self.assertEqual(report["collection"], second)
        self.assertEqual(report["technical_research"]["questions"][0]["title"], "Skill skipped")
        empty = weekday.run("it", self.now + timedelta(days=7), root=self.root,
                            fetch=Mock(side_effect=TimeoutError))
        self.assertEqual(empty["status"], "DIRECT_RESEARCH_REQUIRED")
        self.assertFalse(empty["retained_today"])
        self.assertGreater(len(empty["manual"]), 1)

    def test_old_collection_format_cannot_supply_agent_questions(self):
        target = self.root / ".local-drafts/it-inbox/questions.json"
        target.parent.mkdir(parents=True)
        target.write_text(json.dumps(dict(day=str(self.now.date()), questions=[
            dict(title="unrelated", url="https://example.com/old")])))
        report = weekday.run("it", self.now, root=self.root, fetch=Mock(side_effect=TimeoutError))
        self.assertEqual(report["counts"]["questions"], 0)
        self.assertFalse(report["retained_today"])

    def test_feed_failure_preserves_google_and_does_not_create_weekend_work(self):
        def collect(name, lane, now):
            if name == "feeds":
                raise ValueError
            return dict(status="REVIEW_REQUIRED", candidates=[dict(keyword="인쇄 잘림")])
        day = self.now - timedelta(days=1)
        summary = weekday.run("life", day, root=self.root, fetch=collect)
        self.assertEqual(summary["counts"]["google"], 1)
        self.assertEqual(summary["status"], "REVIEW_REQUIRED")
        self.assertEqual(previous(self.root/".local-drafts/life-inbox/2026-12-17.json", day.date())["collection"], summary)
        off = weekday.run("life", self.now + timedelta(days=1), root=self.root, fetch=None)
        self.assertEqual(off["status"], "OFF")

    def test_google_retry_only_failed_seeds_and_respect_deferred(self):
        day = self.now.date()
        def run(first_error):
            seeds = [("스킬 호출", "skill"), ("모델 선택", "model")]
            def fetch(url, **kw):
                if "model" in url:
                    raise first_error
                return json.dumps(["skill ", ["skill 추천", "skill 사용법"]])
            actual = google.collect
            with patch.object(google, "discovery_seeds", return_value=seeds), patch.object(
                    google, "collect", side_effect=lambda a,b,c: actual(a,b,c,fetch)) as capture:
                first = google.run("it", day, self.root)
                second = google.run("it", day, self.root)
                google.run("it", day, self.root)
                self.assertEqual(first["candidates"], second["candidates"])
                self.assertEqual(second["review_groups"][0]["keyword"], "skill 사용법")
                return capture.call_args_list
        calls = run(TimeoutError())
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[1].args[0], [("모델 선택", "model")])
        day += timedelta(days=7)
        with google.HTTPError("url", 429, "pause", {}, None) as error:
            self.assertEqual(len(run(error)), 1)
