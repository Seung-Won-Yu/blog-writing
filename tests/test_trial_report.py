import datetime as dt
import json
from collections import Counter
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile

from blog_pipeline.collection.google_discovery import discovery_seeds
from blog_pipeline.publishing.life_followup import check_proof
from blog_pipeline.publishing.market import WEIGHTS
from blog_pipeline.publishing.trial_report import (
    PROPERTY, ROOT, WINDOWS, ONE, build_report, archive_export, read_export,
)
from blog_pipeline.trial import LIFE_START, REVIEW, TARGETS, slot


class TrialTest(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.base = Path(home.name)
        self.url = PROPERTY + "999"
        self.post = dict(track="experiment", draft_date=str(LIFE_START),
                         published_on=str(LIFE_START + ONE), url=self.url)

    def test_calendar_and_collector(self):
        tracks = Counter()
        for offset in range(28):
            day = LIFE_START + offset * ONE
            brief = slot(day)
            if day.weekday() >= 5:
                self.assertIsNone(brief)
                continue
            self.assertTrue(brief["in_trial"])
            tracks[brief["track"]] += 1
            lane = "it" if day.weekday() == 4 else "life"
            self.assertTrue(discovery_seeds(ROOT, day, lane))
            if day.weekday() == 2:
                self.assertEqual(brief["track"], "experiment")
        self.assertEqual(tracks, TARGETS)
        self.assertEqual(sum(WEIGHTS.values()), 100)
        self.assertFalse(slot(REVIEW)["in_trial"])
        self.assertIsNone(slot(LIFE_START - ONE))

    def export(self, name, start, clicks, missing=0, host=PROPERTY):
        path = self.base / (name + ".zip")
        with ZipFile(path, "w") as archive:
            archive.writestr("날짜.csv", "날짜,클릭수,노출\n" + "".join(
                f"{start + i * ONE},{clicks},10\n" for i in range(28 - missing)))
            archive.writestr("Queries.csv", f"Top queries,Clicks,Impressions\n{name},1,1\nzero,0,0")
            archive.writestr("Pages.csv", f"Top pages,Clicks,Impressions\n{host}999,0,2")
        return path

    def test_full_windows_and_visible_queries(self):
        exports = {}
        for index, (name, start) in enumerate(WINDOWS.items()):
            path = self.export(name, start, index + 1)
            archive_export(self.base, name, path, REVIEW)
            exports[name] = json.loads((self.base / (name + ".json")).read_text())
        result = build_report({"draft": self.post}, exports, REVIEW)
        self.assertEqual(result["delta"]["clicks"], 28)
        self.assertEqual(result["delta"]["ctr_pct"], 10)
        self.assertEqual(result["new_visible_queries"], 1)
        self.assertEqual(result["pages"][self.url]["window_metrics"]["clicks"], 0)
        self.assertIsNone(result["delta"]["github_clicks"])
        with self.assertRaises(ValueError):
            archive_export(self.base, "trial", self.export("changed", LIFE_START, 4), REVIEW)

    def test_no_shifted_incomplete_or_foreign_exports(self):
        for path in (self.export("short", LIFE_START, 1, missing=1),
                     self.export("shift", LIFE_START - ONE, 1),
                     self.export("other", LIFE_START, 1, host="https://example.org/")):
            with self.assertRaises(ValueError):
                read_export(path, LIFE_START, REVIEW)
        with self.assertRaises(ValueError):
            read_export(self.export("early", LIFE_START, 1), LIFE_START, REVIEW - ONE)

    def test_publication_and_matched_age(self):
        posts = {"new": self.post, "waiting": dict(self.post, published_on=None),
                 "late": dict(self.post, published_on=str(REVIEW)), "old": dict(self.post, draft_date="2026-11-30")}
        early = build_report(posts, {}, LIFE_START + 7*ONE)
        self.assertEqual(early["tracks"]["experiment"]["ages"]["7"]["due"], 0)
        result = build_report(posts, {}, REVIEW)
        self.assertEqual(result["waiting"], ["waiting"])
        self.assertEqual(result["late"], ["late"])
        self.assertEqual(result["status"], "PENDING")
        rows = result["tracks"]["experiment"]
        self.assertEqual((rows["published"], rows["prepared"]), (1, 3))
        self.assertIsNone(rows["ages"]["7"]["median_clicks"])
        self.assertEqual(rows["ages"]["28"]["due"], 0)
        obs = dict(source="GSC", url=self.url, start=self.post["published_on"],
                   end=str(LIFE_START + 7*ONE), clicks=0, impressions=10)
        self.post["measurements"] = {"7": obs}
        self.assertEqual(build_report(posts, {}, REVIEW)["tracks"]["experiment"]["ages"]["7"]["median_clicks"], 0)
        obs["url"] = PROPERTY + "1000"
        with self.assertRaises(ValueError):
            build_report(posts, {}, REVIEW)

    def test_proof_cannot_reuse_an_unrelated_result(self):
        folder = self.base / ".local-drafts/life-proof"
        folder.mkdir(parents=True)
        html = self.base / "docs/tistory/d.html"
        html.parent.mkdir(parents=True)
        market = dict(track="experiment", keyword="화질")
        proof = dict(**market, draft_id="d", input="합성 이미지 한 장", variable="사진 압축 옵션", before="기본 설정 100 KB",
                     after="변경 설정 200 KB", decision="용량이 작아야 할 때 기본값", limits="한 장씩만 측정함",
                     environment="local", command="compare", output="100/200", reader_check="저장한 파일 속성을 여세요")
        market["reader_case"] = dict(format="table", deliverable="이미지 크기 비교표")
        proof.update(steps=["다른 이름으로 사본을 저장한다", "원본과 크기를 대조한다"], success="용량이 작으면 유지한다",
                     fallback="크면 다시 설정한다", deliverable="이미지 크기 비교표")
        html.write_text('<p class="digest-lead">' + proof["decision"] + '</p>'
                        + '<p>다른 이름으로 사본을 저장한다</p><p>원본과 크기를 대조한다</p><p>용량이 작으면 유지한다</p><p>크면 다시 설정한다</p>'
                        + '<h3>이미지 크기 비교표</h3><table><tr><td>100 KB</td><td>200 KB</td></tr></table>'
                        + "".join("<p>" + proof[k] + "</p>" for k in ("input", "variable", "before", "after", "limits", "reader_check")))
        (folder / "d.json").write_text(json.dumps(proof))
        check_proof(self.base, "d", market)
        for bad in [dict(keyword="기타"), dict(after=proof["before"]), dict(command=""), dict(limits="본문에 없는 한계")]:
            (folder / "d.json").write_text(json.dumps(dict(proof, **bad)))
            with self.assertRaises(ValueError):
                check_proof(self.base, "d", market)
