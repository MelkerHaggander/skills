"""Every key of the label registry is shown by the guide.

A course must translate every registry key, so a key that nothing uses is dead weight for every
generated language. A key counts as used when app.js, the template or the renderer names it as a
quoted literal (or a template token), or when the code builds it from a prefix and a value of the
content or state schema (mode_, level_, policy_, status_).
"""
from __future__ import annotations

import json
import re

from conftest import REPO

SKILL = REPO / "study"
REGISTRY = json.loads((SKILL / "assets" / "ui-labels.json").read_text(encoding="utf-8"))
CONTENT = json.loads((SKILL / "assets" / "content-schema.json").read_text(encoding="utf-8"))
STATE = json.loads((REPO / "docs" / "state-schema.json").read_text(encoding="utf-8"))
SOURCES = [SKILL / "assets" / "app.js", SKILL / "assets" / "study-template.html",
           *sorted((SKILL / "scripts" / "studykit").glob("*.py"))]
TEXT = "\n".join(p.read_text(encoding="utf-8") for p in SOURCES)

META = CONTENT["$defs"]["Metadata"]["properties"]
STATE_DEFS = STATE["$defs"]
# prefix -> the values the code appends to it
BUILT = {
    "mode_": META["practice_mode"]["enum"],
    "level_": META["learner_level"]["enum"],
    "policy_": META["material_policy"]["enum"],
    "status_": STATE_DEFS["AssessmentAttempt"]["properties"]["status"]["enum"],
}


def literal_use(key: str) -> bool:
    return re.search(r"""(['"])%s\1|\{\{study:label:%s\}\}""" % (re.escape(key), re.escape(key)), TEXT) is not None


def built_use(key: str) -> bool:
    for prefix, values in BUILT.items():
        quoted = re.search(r"""(['"])%s\1""" % re.escape(prefix), TEXT) is not None
        if quoted and key.startswith(prefix) and key[len(prefix):] in values:
            return True
    return False


def test_every_registry_key_is_used():
    unused = [k for k in REGISTRY["keys"] if not literal_use(k) and not built_use(k)]
    assert unused == []


def test_every_built_key_exists():
    missing = [p + v for p, values in BUILT.items() for v in values if p + v not in REGISTRY["keys"]]
    assert missing == []
