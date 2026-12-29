"""Offline checks for the shared visual system and bundled assets (not a browser test)."""
import ast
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
        self.assertEqual(THEME["theme"]["baseFontSize"],16)
        faces=THEME["theme"]["fontFaces"]
        self.assertEqual({(f["weight"],f["style"]) for f in faces},{("400","normal"),("700","normal"),("400","italic"),("700","italic")})
        for f in faces:
            self.assertTrue(f["url"].startswith("app/static/fonts/"))
            p=ROOT/f["url"].removeprefix("app/")
            self.assertEqual(p.read_bytes()[:4],b"wOFF")
        self.assertIn("SIL OPEN FONT LICENSE",(ROOT/"static/fonts/OFL.txt").read_text().upper())

    def test_type_scale_and_no_blur(self):
        self.assertIn("--rf-font-step:0pt",CSS)
        self.assertIn("--rf-min-readable:12px",CSS)
        self.assertIn("font-size:calc(16px + var(--rf-font-step))",CSS)
        self.assertNotRegex(CSS,r"\b(?:backdrop-filter|filter)\s*:\s*blur\(")
        self.assertGreater(CSS.count("+ var(--rf-font-step)"),170)
        # Every explicitly sized text element participates in the shared
        # scale or uses the one-point reduction for legacy fixed-size text.
        for size in re.findall(r"font-size\s*:\s*([^;}]+)",CSS):
            self.assertTrue("--rf-font-step" in size or "--rf-font-reduction" in size,size)
        self.assertIn("--rf-font-reduction:1pt",CSS)

        stripped=re.sub(r"/\*.*?\*/","",CSS,flags=re.S)
        self.assertEqual(stripped.count("{"),stripped.count("}"))
        self.assertEqual(stripped.count("("),stripped.count(")"))

    def test_main_text_color_contrast(self):
        # Validate primary/secondary text and active phase accents.
        for fg,bg in [(THEME["theme"]["textColor"],THEME["theme"]["backgroundColor"]),
                      ("#4b5c65","#ffffff"),("#4b5c65","#f2f5f6"),
                      (THEME["theme"]["primaryColor"],"#ffffff"),
                      ("#326594","#ffffff"),("#6b5091","#ffffff"),
                      ("#075e58","#dff2ed"),("#28557e","#e5eef8"),
                      ("#17694e","#e1f3e8"),("#604582","#eee8f6"),
                      ("#192a32","#e9f1f2"),("#825410","#fff2d7"),
                      ("#a63446","#fce7eb"),("#405f61","#ffffff"),("#815418","#fbf1db")]:
            self.assertGreaterEqual(contrast(fg,bg),4.5,(fg,bg))

    def test_shared_grid_and_chart_readability(self):
        for module in ("app.py","lending_portal.py"):
            s=(ROOT/module).read_text(encoding="utf-8")
            self.assertIn("row_height=40",s)
            self.assertIn('family="Inter, Segoe UI, Arial, sans-serif",size=13',s)
            self.assertIn("tickfont=dict(size=12)",s)
            self.assertNotIn("size=14.33",s)
            self.assertNotIn("size=13.33",s)


    def test_nested_tab_selection_and_filter_scopes(self):
        app=(ROOT/"app.py").read_text(encoding="utf-8")
        for key in ("expense_workspace","intelligence_workspace","finance_workspace",
                    "ledger_workstreams","ledger_scope","payment_filters","expense_filters",
                    "audit_filters","reconciliation_filters","reconciliation_trip_filter"):
            self.assertIn(f'key="{key}"',app)
            self.assertIn(f".st-key-{key}",CSS)
        self.assertIn('[role="tab"][aria-selected="true"]',CSS)
        self.assertIn("background:var(--tab-tint)!important",CSS)
        self.assertIn("box-shadow:inset 0 -3px 0 var(--tab-accent)!important",CSS)
        for n in (2,3,4):
            self.assertIn(f'.st-key-ledger_workstreams .stTabs [role="tab"]:nth-child({n} of [role="tab"])',CSS)
        self.assertIn("background:var(--filter-surface)!important",CSS)
        self.assertIn("border-color:var(--control-border)",CSS)
        self.assertIn("button:disabled",CSS)
        self.assertNotIn("font-size:0",CSS)

    def test_tab_cards_have_separate_surfaces_and_spacing(self):
        # Major phases and all native subtabs share a card-based hierarchy.
        nav=CSS[CSS.index("/* Native tab groups"):CSS.index("/* Section hierarchy.")]
        self.assertIn("gap:12px!important",nav)
        self.assertIn("flex-wrap:wrap!important",nav)
        self.assertIn("background:#f8fafb!important",nav)
        self.assertIn("border:1px solid #c8d6db!important",nav)
        self.assertIn("padding-top:24px!important",nav)
        phase=CSS[CSS.index("/* Top-level tabs"):CSS.index("/* Keep the brand")]
        self.assertIn("gap:18px!important",phase)
        self.assertIn("min-height:82px!important",phase)
        self.assertIn("background:var(--phase-surface)!important",phase)
        self.assertIn("background:var(--phase-accent)!important",phase)
        for fg,bg in [("#ffffff","#075e58"),("#ffffff","#28557e"),
                      ("#ffffff","#604582"),("#ffffff","#40566c"),
                      ("#374c58","#f8fafb"),("#192a32","#e4f1ee"),
                      ("#192a32","#e7eef6"),("#192a32","#eee8f6")]:
            self.assertGreaterEqual(contrast(fg,bg),4.5,(fg,bg))

    def test_react_aria_tab_compatibility(self):
        # Verified against the deployed app: Streamlit renders tab controls as
        # div[data-testid=stTab][role=tab], not BaseWeb buttons. All card rules
        # and their selected/focus states must match either element tag.
        self.assertNotRegex(CSS,r'button\[role="tab"\]')
        self.assertNotIn('button:is([role="tab"]',CSS)
        rail=':is([data-baseweb="tab-list"],[role="tablist"])'
        card=rail+'>[role="tab"]'
        self.assertIn(card+'{',CSS)
        self.assertIn(card+'[aria-selected="true"]',CSS)
        self.assertIn(card+':focus-visible',CSS)
        self.assertIn('[role="tab"]>.react-aria-SelectionIndicator{display:none!important}',CSS)
        self.assertIn(rail+'::after{',CSS)
        self.assertIn('content:none!important;display:none!important;',CSS)
        self.assertIn('display:flex!important;box-sizing:border-box!important;cursor:pointer!important',CSS)
        self.assertIn('[role="tab"] [data-testid="stMarkdownContainer"]',CSS)

    def test_audit_reference_uses_column_access_not_pandas_item_method(self):
        app=(ROOT/"app.py").read_text(encoding="utf-8")
        self.assertIn('ev["item"]',app)
        self.assertNotRegex(app,r"\bev\.item\b")
        self.assertIn("ev.related_record",app)

    def test_brand_banner_has_light_gradient_and_readable_text(self):
        rule=re.search(r"(?m)^\.hero\{([^}]+)\}",CSS).group(1)
        self.assertIn("linear-gradient(118deg,#f9fcfb",rule)
        for bg in ("#f9fcfb","#eaf6f2","#dcefe9","#cceae2"):
            for fg in ("#192a32","#4b5c65","#075e58"):
                self.assertGreaterEqual(contrast(fg,bg),4.5,(fg,bg))

    def test_public_capabilities_are_not_development_phases(self):
        landing=(ROOT/"landing.py").read_text(encoding="utf-8")
        for name in ("Fleet Expense Management","Fleet Financial Intelligence","Fleet Embedded Finance"):
            self.assertIn(name,landing)
        self.assertNotRegex(landing,r"(?i)phase\s+[123]|product phases")
        self.assertNotIn("Proof of concept · Fictional business data · No regulated payment or lending service.",landing)
        self.assertIn("Payment and lending workflows are simulated.",landing)

    def test_consistent_brand_and_slogan_placement(self):
        import branding
        tree=ast.parse((ROOT/"landing.py").read_text(encoding="utf-8"))
        assignments=[n for n in tree.body if isinstance(n,ast.Assign) and
                     any(isinstance(t,ast.Name) and t.id in {"BRAND","LANDING"} for t in n.targets)]
        ns={"DESCRIPTION_HTML":branding.DESCRIPTION_HTML,"SLOGAN_HTML":branding.SLOGAN_HTML}
        exec(compile(ast.Module(body=assignments,type_ignores=[]),"landing.py","exec"),ns)
        self.assertEqual(branding.DESCRIPTION,"Trip expenses & transport finance")
        self.assertIn(branding.DESCRIPTION_HTML,ns["BRAND"])
        self.assertIn(branding.DESCRIPTION_HTML,ns["LANDING"])
        self.assertIn(branding.SLOGAN_HTML,ns["BRAND"])
        self.assertNotIn(branding.SLOGAN_HTML,ns["LANDING"])
        for path in ("app.py","lending_portal.py"):
            src=(ROOT/path).read_text(encoding="utf-8")
            self.assertIn("from branding import",src)
            self.assertIn('{SLOGAN_HTML}',src)
            self.assertIn('DESCRIPTION_HTML',src)
        self.assertIn(".rf-public-brand-slogan",CSS)

    def test_landing_intro_and_preview_are_top_aligned(self):
        rule=re.search(r"(?m)^\.rf-hero-layout\s*\{([^}]+)\}",CSS).group(1)
        self.assertIn("align-items:start",rule)
        self.assertNotIn("align-items:center",rule)
        for name in ("rf-public-hero","rf-showcase"):
            rule=re.search(r"(?m)^\."+name+r"\{([^}]+)\}",CSS).group(1)
            self.assertIn("align-self:start",rule)
        self.assertIn("@container rf-preview (min-width:621px) and (max-width:840px)",CSS)
        landing=(ROOT/"landing.py").read_text(encoding="utf-8")
        self.assertIn("Financial clarity for every trip.<span>Confidence for every mile.</span>",landing)

if __name__=="__main__":unittest.main()
