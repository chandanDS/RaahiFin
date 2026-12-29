"""Offline checks for the shared visual system and bundled assets (not a browser test)."""
import re
import unittest
from pathlib import Path
import tomllib

ROOT=Path(__file__).resolve().parents[1]
CSS=(ROOT/"ui.css").read_text(encoding="utf-8")
THEME=tomllib.loads((ROOT/".streamlit/config.toml").read_text(encoding="utf-8"))

def contrast(fg,bg):
    def luminance(color):
        channels=[int(color[i:i+2],16)/255 for i in (1,3,5)]
        linear=[v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4 for v in channels]
        return sum(w*v for w,v in zip((.2126,.7152,.0722),linear))
    a,b=sorted((luminance(fg),luminance(bg)))
    return (b+.05)/(a+.05)

class VisualThemeTests(unittest.TestCase):
    def test_offline_fonts_and_native_theme(self):
        self.assertTrue(THEME["server"]["enableStaticServing"])
        self.assertEqual(THEME["theme"]["font"],"Inter, sans-serif")
        self.assertEqual(THEME["theme"]["baseFontSize"],17)
        faces=THEME["theme"]["fontFaces"]
        self.assertEqual({(f["weight"],f["style"]) for f in faces},{("400","normal"),("700","normal"),("400","italic"),("700","italic")})
        for f in faces:
            self.assertTrue(f["url"].startswith("app/static/fonts/"))
            p=ROOT/f["url"].removeprefix("app/")
            self.assertEqual(p.read_bytes()[:4],b"wOFF")
        self.assertIn("SIL OPEN FONT LICENSE",(ROOT/"static/fonts/OFL.txt").read_text().upper())

    def test_type_scale_and_no_blur(self):
        self.assertIn("--rf-font-step:1pt",CSS)
        self.assertIn("--rf-min-readable:13px",CSS)
        self.assertIn("font-size:calc(16px + var(--rf-font-step))",CSS)
        self.assertNotRegex(CSS,r"\b(?:backdrop-filter|filter)\s*:\s*blur\(")
        self.assertGreater(CSS.count("+ var(--rf-font-step)"),170)
        stripped=re.sub(r"/\*.*?\*/","",CSS,flags=re.S)
        self.assertEqual(stripped.count("{"),stripped.count("}"))
        self.assertEqual(stripped.count("("),stripped.count(")"))

    def test_main_text_color_contrast(self):
        # Validate primary/secondary text and active phase accents.
        for fg,bg in [("#162c43","#ffffff"),("#475c71","#ffffff"),("#475d73","#f4f7fa"),
                      ("#087f78","#ffffff"),("#376eae","#ffffff"),("#7558aa","#ffffff"),
                      ("#405f61","#ffffff"),("#815418","#fbf1db")]:
            self.assertGreaterEqual(contrast(fg,bg),4.5,(fg,bg))

    def test_shared_grid_and_chart_readability(self):
        for module in ("app.py","lending_portal.py"):
            s=(ROOT/module).read_text(encoding="utf-8")
            self.assertIn("row_height=40",s)
            self.assertIn('family="Inter, Segoe UI, Arial, sans-serif",size=13.33',s)

if __name__=="__main__":unittest.main()
