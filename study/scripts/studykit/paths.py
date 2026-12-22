"""Locations of package files, resolved from this file, never from the working directory."""
from __future__ import annotations

from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent.parent
SKILL_DIR = SCRIPTS_DIR.parent
VENDOR_DIR = SCRIPTS_DIR / "_vendor"
ASSETS_DIR = SKILL_DIR / "assets"

TEMPLATE = ASSETS_DIR / "study-template.html"
APP_JS = ASSETS_DIR / "app.js"
STYLES_CSS = ASSETS_DIR / "styles.css"
CONTENT_SCHEMA = ASSETS_DIR / "content-schema.json"
UI_LABELS = ASSETS_DIR / "ui-labels.json"


def display(path: Path) -> str:
    """Path relative to the skill folder when possible (for messages)."""
    try:
        return str(path.relative_to(SKILL_DIR))
    except ValueError:
        return str(path)
