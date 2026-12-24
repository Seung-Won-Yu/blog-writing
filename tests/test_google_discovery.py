import datetime as dt
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

from blog_pipeline.collection import google_discovery as google

ROOT = Path(__file__).resolve().parents[1]
THURSDAY, TUESDAY = dt.date(2026, 12, 24), dt.date(2026, 12, 29)
MONTH = [THURSDAY + dt.timedelta(days=n) for n in range(28)]


def answer(url, *endings):
    prefix = parse_qs(urlsplit(url).query)["q"][0]
    return json.dumps([prefix, [prefix + e for e in endings]], ensure_ascii=False)


class SeedTests(unittest.TestCase):
    def test_followups_lead_on_tuesday_and_thursday_and_use_every_proven_post(self):
        seeds = google.discovery_seeds(ROOT, THURSDAY)
        self.assertEqual(seeds[:2], google.followup_seeds(ROOT, THURSDAY))
        self.assertNotEqual(google.followup_seeds(ROOT, THURSDAY), google.followup_seeds(ROOT, TUESDAY))
        for day in MONTH:
            self.assertEqual(len(google.followup_seeds(ROOT, day)), 2 if day.weekday() in (1, 3) else 0)
        used = {topic for day in MONTH for topic in google.followup_topics(ROOT, day)}
        self.assertEqual(used, {t["topic"] for t in google.proven_topics(ROOT)})

    def test_public_list_of_proven_posts_has_no_traffic_numbers(self):
        for row in json.loads((ROOT / "config/proven_topics.json").read_text(encoding="utf-8"))["topics"]:
            self.assertEqual(set(row), {"topic", "url", "seeds"})

    def test_every_weekday_has_seeds_and_a_month_does_not_repeat_an_experiment(self):
        labs = []
        for day in MONTH:
            seeds = google.discovery_seeds(ROOT, day)
            self.assertEqual(len(dict(seeds)), len(seeds), day)
            lab = [seed for topic, seed in seeds if topic == "생활 실험"]
            self.assertEqual(bool(lab), google.track(day) == "experiment" and day.weekday() < 5, day)
            labs += lab
            if day.weekday() < 5:
                self.assertTrue(seeds, day)
            if day.weekday() == 2:
                self.assertEqual(google.track(day), "experiment")
        self.assertEqual((len(labs), len(set(labs))), (6, 6))


class CollectTests(unittest.TestCase):
    def test_keeps_only_new_continuations_of_the_seed_and_puts_conditions_first(self):
        def fetch(url, **options):
            self.assertEqual(options, dict(timeout=5, max_attempts=1))
            return answer(url, "앱", "용량 차이", "용량  차이", "")
        result = google.collect([("사진", "사진 압축")], THURSDAY, fetch=fetch)
        self.assertEqual([r["keyword"] for r in result["candidates"]], ["사진 압축 용량 차이", "사진 압축 앱"])
        self.assertEqual(result["sources"]["사진"], dict(seed="사진 압축", count=2))
        for body in ("[]", "not json", json.dumps(["다른 말", ["다른 말 뜻"]])):
            result = google.collect([("사진", "사진 압축")], THURSDAY, fetch=lambda *a, **k: body)
            self.assertEqual(result["candidates"], [])
            self.assertIn("error", result["sources"]["사진"])

    def test_stops_asking_as_soon_as_google_refuses(self):
        asked = []
        def refuse(url, **options):
            asked.append(url)
            raise HTTPError(url, 429, "slow down", {}, None)
        result = google.collect([("가", "사진"), ("나", "배터리")], THURSDAY, fetch=refuse)
        self.assertEqual(len(asked), 1)
        self.assertTrue(result["sources"]["가"]["deferred"])


class RunTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def run_day(self, seeds, answers):
        """Run once. An answer is a list of endings, or an error to raise."""
        asked = []
        def collect(pending, day):
            def fetch(url, **options):
                seed = parse_qs(urlsplit(url).query)["q"][0].strip()
                asked.append(seed)
                if isinstance(answers[seed], Exception):
                    raise answers[seed]
                return answer(url, *answers[seed])
            return original(pending, day, fetch=fetch)
        original = google.collect
        with patch.object(google, "discovery_seeds", return_value=seeds), patch.object(google, "collect", collect):
            return google.run(THURSDAY, self.root), asked

    def test_a_failed_seed_is_asked_once_more_and_good_answers_are_kept(self):
        seeds = [("가", "사진"), ("나", "배터리")]
        result, asked = self.run_day(seeds, {"사진": ["용량"], "배터리": TimeoutError()})
        self.assertEqual(asked, ["사진", "배터리"])
        for expected in (["배터리"], []):
            result, asked = self.run_day(seeds, {"배터리": TimeoutError()})
            self.assertEqual(asked, expected)
            self.assertEqual([r["keyword"] for r in result["candidates"]], ["사진 용량"])

    def test_a_refused_day_is_not_asked_again(self):
        seeds = [("가", "사진"), ("나", "배터리")]
        refused = HTTPError("https://example.org", 403, "no", {}, None)
        self.assertEqual(self.run_day(seeds, {"사진": refused})[1], ["사진"])
        self.assertEqual(self.run_day(seeds, {})[1], [])

    def test_damaged_or_other_days_answers_are_not_used(self):
        target = self.root / google.INBOX / f"{THURSDAY}.json"
        good = dict(day=str(THURSDAY), sources={}, candidates=[
            dict(topic="가", seed="사진", keyword="사진 용량", signal="google_kr_suggestion")])
        google.save(target, good)
        self.assertEqual(google.read_inbox(self.root, THURSDAY), good)
        for bad in (dict(good, day=str(TUESDAY)), dict(good, candidates=[{}]), dict(good, sources=[]), []):
            google.save(target, bad)
            self.assertEqual(google.read_inbox(self.root, THURSDAY), {"candidates": []})
        target.write_text("{", encoding="utf-8")
        self.assertEqual(google.read_inbox(self.root, THURSDAY), {"candidates": []})


if __name__ == "__main__":
    unittest.main()
