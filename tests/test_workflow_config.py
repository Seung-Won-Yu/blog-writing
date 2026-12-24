import datetime
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path


ROOT = Path(__file__).parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "publish-drafts.yml"
HARU_BIBLE = ROOT / "editorial" / "curiosity" / "characters" / "HARU_CHARACTER_BIBLE.md"
HARU_SHEET = ROOT / "editorial" / "curiosity" / "characters" / "haru-character-sheet-v1.png"
HARU_SHA256 = "573f3b2e4d3785fa89cbdbd922248e5e1ce17d04ca88a251425dde9c6ed186da"


class WorkflowConfigTests(unittest.TestCase):
    def test_github_only_validates_builds_and_deploys_committed_results(self):
        workflow = WORKFLOW.read_text(encoding="utf-8")

        self.assertIn("name: Publish reviewed drafts", workflow)
        self.assertIn("python3 -m unittest discover -s tests", workflow)
        self.assertIn(
            "python3 -m blog_pipeline.publishing.optimize_images --check-all",
            workflow,
        )
        self.assertIn("python3 -m blog_pipeline.publishing.build_copy_page", workflow)
        self.assertIn(
            "python3 -m blog_pipeline.publishing.build_integration_page", workflow
        )
        self.assertIn("actions/upload-pages-artifact@v5", workflow)
        self.assertIn("actions/deploy-pages@v5", workflow)
        self.assertIn("blog_pipeline.publishing.pages_smoke", workflow)
        self.assertIn("steps.deployment.outputs.page_url", workflow)
        self.assertIn("REMOTE_PUSHED_VERIFY_PENDING", workflow)

    def test_pages_deploy_does_not_depend_on_runtime_apt_packages(self):
        workflow = WORKFLOW.read_text(encoding="utf-8")

        self.assertNotIn("apt-get", workflow)
        self.assertIn(
            "BLOG_FONT_PATH: /usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            workflow,
        )
        self.assertIn('test -r "$BLOG_FONT_PATH"', workflow)

    def test_pages_deploy_checks_every_future_publish_ready_draft(self):
        workflow = WORKFLOW.read_text(encoding="utf-8")

        guard = (
            "python3 -m blog_pipeline.publishing.daily_guard "
            "--all-publish-ready"
        )
        self.assertIn(guard, workflow)
        self.assertLess(
            workflow.index(guard), workflow.index("actions/upload-pages-artifact@v5")
        )

    def test_saved_drafts_match_the_current_export_format(self):
        """The deployment stops on stale drafts, so catch them before a push."""
        done = subprocess.run([sys.executable, "-m", "blog_pipeline.publishing.daily_guard", "--all-publish-ready"],
                              cwd=ROOT, capture_output=True, text=True)
        # The deployment rebuilds previews by itself, so an old preview alone does not count.
        stale = {f["draft_id"]: f["reasons"] for f in json.loads(done.stdout)["failures"]
                 if set(f["reasons"]) - {"stale_preview_artifact"}}
        self.assertEqual(stale, {}, "export_tistory --draft-id로 다시 만들 원고가 있습니다.")

    def test_pages_deploy_is_tried_twice(self):
        workflow = WORKFLOW.read_text(encoding="utf-8")

        self.assertEqual(workflow.count("uses: actions/deploy-pages@v5"), 2)
        self.assertEqual(workflow.count("if: steps.deployment.outcome == 'failure'"), 2)

    def test_github_does_not_collect_or_write_articles(self):
        workflow = WORKFLOW.read_text(encoding="utf-8")

        self.assertNotIn("schedule:", workflow)
        self.assertNotIn("collect_news", workflow)
        self.assertNotIn("generate_daily_draft", workflow)
        self.assertNotIn("GEMINI_API_KEY", workflow)
        self.assertNotIn("GITHUB_TOKEN", workflow)
        self.assertNotIn("git push", workflow)
        self.assertNotIn("contents: write", workflow)
        self.assertNotIn("models: read", workflow)

    def test_writing_starts_early_but_spends_nothing_outside_its_day(self):
        workflow = (ROOT / ".github/workflows/write-drafts.yml").read_text(encoding="utf-8")

        self.assertIn("- cron: '17 9,12,15 * * 0-4'", workflow)
        self.assertIn("- cron: '47 19 * * 0-4'", workflow)
        self.assertIn('group: content-main-writer', workflow)
        # Every step after the day is decided waits for it, directly or through the draft step.
        for step in workflow.split("      - name: ")[2:]:
            with self.subTest(step=step.splitlines()[0]):
                self.assertRegex(step, r"if: .*steps\.(day\.outputs\.go == 'true'|draft\.)")

        decide = workflow.split("        run: |\n", 1)[1].split("\n\n", 1)[0]
        cases = (("2030-01-06", "run", "false"), ("2030-01-07", "run", "true"), ("2030-01-11", "run", "true"),
                 ("2030-01-12", "run", "false"), ("2030-01-12", "check", "true"), ("2026-12-22", "run", "false"),
                 # An evening run is early for tomorrow. It must not pay for today again unless a person starts it.
                 ("2030-01-07", "run", "true", "schedule", "17"), ("2030-01-07", "run", "false", "schedule", "18"),
                 ("2030-01-07", "run", "true", "workflow_dispatch", "21"))
        for day, mode, expected, *late in cases:
            event, hour = late or ("schedule", "00")
            with self.subTest(day=day, mode=mode, event=event, hour=hour), tempfile.TemporaryDirectory() as folder:
                out = Path(folder) / "out"
                # The runner has GNU date. Give the script the same answer on a Mac.
                week = datetime.date.fromisoformat(day).isoweekday()
                script = f'date() {{ [[ "$*" == *%H* ]] && echo {hour} || echo {week}; }}\n' + textwrap.dedent(decide)
                subprocess.run(["bash", "-e", "-c", script], cwd=ROOT, check=True, capture_output=True,
                               env={"PATH": os.environ["PATH"], "HOME": str(Path.home()), "INPUT_DAY": day, "MODE": mode, "EVENT": event,
                                    "GITHUB_OUTPUT": str(out), "GITHUB_ENV": str(Path(folder) / "env")})
                self.assertIn(f"go={expected}", out.read_text(encoding="utf-8").splitlines())

    def test_a_finished_draft_is_shown_even_when_the_first_call_fails(self):
        workflow = (ROOT / ".github/workflows/write-drafts.yml").read_text(encoding="utf-8")
        self.assertIn("continue-on-error: true\n        run: python3 -m blog_pipeline.collection.sync_tistory_posts", workflow)
        for marker, command in (("          for wait in 10 30 0", "gh"), ("          for wait in 15 45 0", "sudo")):
            loop = textwrap.dedent(marker + workflow.split(marker, 1)[1].split("\n\n", 1)[0])
            for good_from, code, calls in ((1, 0, 1), (3, 0, 3), (9, 1, 3)):
                with self.subTest(command=command, good_from=good_from), tempfile.TemporaryDirectory() as folder:
                    script = f'sleep() {{ :; }}\n{command}() {{ [[ "$*" == *install* || "$*" == *workflow* ]] || return 0; echo x >> count; (( $(wc -l < count) >= {good_from} )); }}\n'
                    done = subprocess.run(["bash", "-e", "-c", script + loop], cwd=folder, capture_output=True, env={"PATH": os.environ["PATH"]})
                    self.assertEqual((code, calls), (done.returncode, len((Path(folder) / "count").read_text().splitlines())))

    def test_pages_deploy_has_a_bounded_runtime(self):
        workflow = WORKFLOW.read_text(encoding="utf-8")

        self.assertIn("timeout-minutes: 35", workflow)
        self.assertIn("paths-ignore:", workflow)
        self.assertIn("config/tistory_public_posts.json", workflow)

    def test_only_the_writing_and_publishing_workflows_exist(self):
        self.assertEqual({p.name for p in (ROOT / ".github/workflows").iterdir()}, {"publish-drafts.yml", "write-drafts.yml"})

    def test_every_module_named_in_a_workflow_or_guide_exists(self):
        texts = [*(ROOT / ".github/workflows").iterdir(), *(ROOT / "agent").glob("*.md"), ROOT / "OPERATIONS.md", ROOT / "README.md"]
        named = {m for path in texts for m in re.findall(r"-m (blog_pipeline\.[a-z_.]+)", path.read_text(encoding="utf-8"))}
        self.assertGreater(len(named), 8)
        for module in named:
            self.assertTrue((ROOT / (module.replace(".", "/") + ".py")).is_file(), module)

    def test_private_work_stays_out_of_git(self):
        self.assertIn("/.local-drafts/", (ROOT / ".gitignore").read_text(encoding="utf-8"))

    def test_tuesday_toon_uses_the_locked_male_haru_reference(self):
        bible = HARU_BIBLE.read_text(encoding="utf-8")

        self.assertTrue(HARU_SHEET.exists())
        self.assertEqual(
            hashlib.sha256(HARU_SHEET.read_bytes()).hexdigest(),
            HARU_SHA256,
        )
        self.assertIn("20대 후반 한국인 남성", bible)
        self.assertIn(HARU_SHA256, bible)
        self.assertIn("no speech bubbles", bible)

    def test_toon_styles_are_scoped_and_preview_mirrors_the_skin_source(self):
        skin_css = (ROOT / "design" / "tistory" / "style.css").read_text(
            encoding="utf-8"
        )
        preview_css = (
            ROOT / "docs" / "preview" / "tistory-style.css"
        ).read_text(encoding="utf-8")

        self.assertEqual(skin_css, preview_css)
        self.assertIn(
            ".daily-digest-post .digest-content-figure.digest-toon-panel",
            skin_css,
        )
        self.assertIn(".daily-digest-post .digest-toon-dialogue", skin_css)
        self.assertIn(".daily-digest-post .digest-toon-bubble p", skin_css)


if __name__ == "__main__":
    unittest.main()
