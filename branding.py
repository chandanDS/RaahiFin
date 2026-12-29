"""Canonical RaahiFin brand copy shared by all public and signed-in pages."""
from html import escape

NAME = "RaahiFin"
DESCRIPTION = "Trip expenses & transport finance"
SLOGAN = "Har safar ka financial saathi."
DESCRIPTION_HTML = escape(DESCRIPTION)
SLOGAN_HTML = escape(SLOGAN)
PAGE_TITLE = f"{NAME} | {DESCRIPTION}"
