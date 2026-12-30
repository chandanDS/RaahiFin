"""Canonical RaahiFin brand copy shared by all public and signed-in pages."""
from html import escape

NAME = "RaahiFin"
DESCRIPTION = "Trip expenses & transport finance"
SLOGAN = "Har safar ka financial saathi."
DESCRIPTION_HTML = escape(DESCRIPTION)
SLOGAN_HTML = escape(SLOGAN)
PAGE_TITLE = f"{NAME} | {DESCRIPTION}"


# Fixed role-to-class mapping: use only trusted local theme names, never user
# input as a CSS selector, filename or URL.
WORKSPACE_HERO_CLASSES = {
    "Transport Owner": "hero--owner",
    "Driver": "hero--driver",
    "OurAdmin": "hero--admin",
    "Lender": "hero--lender",
}


def workspace_hero_class(role):
    """Return the workspace's decorative background theme (safe fallback)."""
    return WORKSPACE_HERO_CLASSES.get(role, "")
