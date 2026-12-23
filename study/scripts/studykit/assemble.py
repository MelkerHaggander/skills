"""Template filling, CSP and safe JSON embedding.

The template's ``{{study:NAME}}`` tokens are replaced in one pass over the
original template, so inserted content that contains ``{{study:`` is never
expanded again. Every non-label token must occur exactly once; label tokens
``{{study:label:KEY}}`` may occur any number of times and only for keys
without placeholders. Unknown, missing or repeated tokens raise
``env.template`` (exit 3).
"""
from __future__ import annotations

import base64
import hashlib
import json
import re

from .issues import env_error
from .markdown import esc

TOKENS = ("lang", "dir", "csp", "title", "template_version", "styles", "header", "toc", "content", "manifest_json",
          "course_json")
TOKEN_RE = re.compile(r"\{\{study:([^{}]*)\}\}")
RTL_LANGUAGES = frozenset({"ar", "he", "fa", "ur", "yi", "dv", "ps", "ckb", "sd", "ug"})

_JSON_ESCAPES = {"<": "\\u003c", ">": "\\u003e", "&": "\\u0026", " ": "\\u2028", " ": "\\u2029"}
_JSON_ESCAPE_RE = re.compile("[<>&  ]")


def safe_json(value) -> str:
    """JSON for a <script type="application/json"> block: cannot end the element or the script data state."""
    text = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return _JSON_ESCAPE_RE.sub(lambda m: _JSON_ESCAPES[m.group(0)], text)


def csp_hash(text: str) -> str:
    return "sha256-" + base64.b64encode(hashlib.sha256(text.encode("utf-8")).digest()).decode("ascii")


def csp(program: str, styles: str) -> str:
    return ("default-src 'none'; "
            f"script-src '{csp_hash(program)}'; "
            f"style-src '{csp_hash(styles)}'; "
            "img-src data:; connect-src 'none'; font-src 'none'; media-src 'none'; object-src 'none'; "
            "frame-src 'none'; worker-src 'none'; manifest-src 'none'; form-action 'none'; base-uri 'none'")


def text_direction(language: str) -> str:
    primary = language.split("-", 1)[0].lower()
    return "rtl" if primary in RTL_LANGUAGES else "ltr"


def check_template(template: str, registry: dict) -> None:
    """Raise env.template unless every non-label token occurs exactly once and all tokens are known."""
    counts: dict[str, int] = {}
    for m in TOKEN_RE.finditer(template):
        name = m.group(1)
        if name.startswith("label:"):
            key = name[6:]
            if key not in registry:
                raise env_error("env.template", f"the template uses the unknown label token {m.group(0)}")
            if registry[key]:
                raise env_error("env.template", f"the template token {m.group(0)} names a label with placeholders")
            continue
        if name not in TOKENS:
            raise env_error("env.template", f"the template contains the unknown token {m.group(0)}")
        counts[name] = counts.get(name, 0) + 1
    for name in TOKENS:
        n = counts.get(name, 0)
        if n != 1:
            raise env_error("env.template", f"the template must contain {{{{study:{name}}}}} exactly once; found it {n} times")
    stray = template.count("{{study:") - len(TOKEN_RE.findall(template))
    if stray:
        raise env_error("env.template", "the template contains a malformed {{study:...}} token")


def fill(template: str, values: dict[str, str], labels: dict, registry: dict) -> str:
    """Replace all tokens in one pass. ``values`` holds the final (already escaped) text per token."""
    check_template(template, registry)
    missing = [t for t in TOKENS if t not in values]
    if missing:
        raise ValueError(f"missing template values: {missing}")

    def repl(m: re.Match) -> str:
        name = m.group(1)
        if name.startswith("label:"):
            return esc(labels[name[6:]])
        return values[name]

    return TOKEN_RE.sub(repl, template)
