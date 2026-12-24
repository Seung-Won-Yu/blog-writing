import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class LabTests(unittest.TestCase):
    def test_home_targets_and_public_samples(self):
        home = (ROOT / "design/haru/lab-entry.html").read_text()
        lab = ROOT / "docs/lab"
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


if __name__ == "__main__":
    unittest.main()
