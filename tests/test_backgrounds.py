"""Role-specific photographic backgrounds: local assets and safe role scoping."""
import re
import unittest
from pathlib import Path
from PIL import Image

from branding import WORKSPACE_HERO_CLASSES, workspace_hero_class

ROOT = Path(__file__).resolve().parents[1]
CSS = (ROOT / "ui.css").read_text(encoding="utf-8")


class BackgroundTests(unittest.TestCase):
    def test_known_roles_match_one_static_background_each(self):
        expected = {
            "Transport Owner": "hero--owner",
            "Driver": "hero--driver",
            "OurAdmin": "hero--admin",
            "Lender": "hero--lender",
        }
        self.assertEqual(WORKSPACE_HERO_CLASSES, expected)
        for role, selector in expected.items():
            self.assertEqual(workspace_hero_class(role), selector)
            name = selector.removeprefix("hero--")
            rule = re.search(rf'\[data-testid="stAppViewContainer"\]:has\(\.{selector}\)\s*\{{([^}}]+)\}}', CSS).group(1)
            self.assertIn(f'url("app/static/backgrounds/{name}.jpg")', rule)
        self.assertEqual(workspace_hero_class("unsupported"), "")
        self.assertEqual(workspace_hero_class('"><script>'), "")

    def test_all_five_assets_are_independent_and_optimized(self):
        files = [ROOT / "static" / "backgrounds" / f"{name}.jpg"
                 for name in ("landing", "owner", "driver", "admin", "lender")]
        self.assertEqual(len({f.read_bytes() for f in files}), 5)
        for file in files:
            with Image.open(file) as image:
                self.assertEqual(image.format, "JPEG")
                self.assertGreaterEqual(image.width, 1000)
                image.verify()
            self.assertLess(file.stat().st_size, 600_000)

    def test_wide_landing_photo_is_right_aligned_and_responsive(self):
        layout = re.search(r"(?m)^\.rf-hero-layout\s*\{([^}]+)\}", CSS).group(1)
        self.assertIn('grid-template-areas:"showcase intro"', layout)
        self.assertIn('grid-template-areas:"intro" "showcase"', CSS)
        self.assertIn(".rf-showcase{grid-area:showcase;", CSS)
        self.assertIn(".rf-public-hero{grid-area:intro;", CSS)
        photo_rule = re.search(r"(?m)^\.st-key-public_landing \.rf-public-hero \{([^}]+)\}", CSS).group(1)
        self.assertIn("min-height:clamp(610px,76svh,820px)", photo_rule)
        self.assertIn("background-size:100% 100%,cover", photo_rule)
        self.assertIn('url("app/static/backgrounds/landing.jpg")', photo_rule)

    def test_only_public_hero_and_signed_in_workspace_shell_use_photos(self):
        self.assertIn('.st-key-public_landing .rf-public-hero {', CSS)
        self.assertIn('url("app/static/backgrounds/landing.jpg")', CSS)
        shell = '[data-testid="stAppViewContainer"]:has(.hero:is(.hero--owner,.hero--driver,.hero--admin,.hero--lender))'
        rule = re.search(re.escape(shell) + r"\s*\{([^}]+)\}", CSS).group(1)
        self.assertIn("var(--rf-workspace-photo)", rule)
        self.assertIn("background-attachment:fixed,fixed", rule)
        self.assertIn("background-size:cover,cover", rule)
        header = re.search(r"(?m)^\.hero:is\(\.hero--owner,\.hero--driver,\.hero--admin,\.hero--lender\)\s*\{([^}]+)\}", CSS).group(1)
        self.assertIn("min-height:0", header)
        self.assertNotIn("var(--rf-workspace-photo)", header)
        self.assertIn("padding:12px", header)
        for module in ("app.py", "lending_portal.py"):
            source = (ROOT / module).read_text(encoding="utf-8")
            self.assertIn('class="hero {workspace_hero_class(role)}"', source)
        photo_css = CSS.split("/* Photographic brand treatment", 1)[1]
        self.assertNotIn("http://", photo_css)
        self.assertNotIn("https://", photo_css)
        self.assertIn("@media(max-width:700px)", photo_css)
        self.assertIn("@media print", photo_css)


if __name__ == "__main__":
    unittest.main()
