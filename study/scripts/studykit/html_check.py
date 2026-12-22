"""Static checks of a built guide (``validate_study.py --html``).

The checks parse the HTML with the standard library; JavaScript behavior is
not exercised. Every problem is an ``html.*`` issue. ``field_path`` is a JSON
Pointer into the embedded payload (``/course/...``) or ``html:`` followed by
a CSS-like locator and the line number.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import re
from html.parser import HTMLParser

from . import TEMPLATE_VERSION
from .assemble import csp_hash
from .identity import BUILT_AT_RE, HASH_RE, MANIFEST_KEYS, content_hash
from .issues import Issue, ToolError

MAX_HTML_BYTES = 64 * 1024 * 1024
VOID = frozenset({"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track",
                  "wbr"})
FORBIDDEN_ELEMENTS = frozenset({"iframe", "frame", "frameset", "object", "embed", "base", "link", "applet", "portal"})
IMG_SRC_RE = re.compile(r"^data:image/(svg\+xml|png|jpeg|gif|webp);base64,([A-Za-z0-9+/=]*)$")
ID_RE = re.compile(r"^[a-z][a-z0-9_-]*$")
REVISION_RE = re.compile(r"^[1-9][0-9]{0,8}$")
SEMVER_RE = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+$")
PAGE_HOOKS = ("_s.top", "_s.toc", "_s.main", "_s.overview", "_s.final", "_s.progress", "_s.sources",
              "_s.feedback", "_s.saving", "_s.report", "_s.print", "_s.nojs", "_s.apperror", "_s.statusbar", "_s.status",
              "_s.timerbar", "_s.toc.h", "_s.announcer", "_s.alert", "_s.manifest", "_s.course")
PANEL_HOOKS = (("progress-summary", "_s.progress"), ("storage-panel", "_s.saving"), ("backup-panel", "_s.saving"),
               ("report-panel", "_s.report"), ("print-panel", "_s.print"))
REQUIRED_CSP = (("default-src", "'none'"), ("connect-src", "'none'"), ("img-src", "data:"))


class _Element:
    __slots__ = ("tag", "attrs", "line", "col", "ancestors", "text")

    def __init__(self, tag, attrs, line, col, ancestors):
        self.tag = tag
        self.attrs = attrs
        self.line = line
        self.col = col
        self.ancestors = ancestors
        self.text: list[str] | None = None

    def get(self, name, default=None):
        return self.attrs.get(name, default)

    def locator(self) -> str:
        loc = self.tag
        if self.attrs.get("id"):
            loc += f'#{self.attrs["id"]}'
        for key in ("data-task-id", "data-asset-id", "href", "src"):
            value = self.attrs.get(key)
            if value is not None and key != "id":
                shown = value if len(value) <= 60 else value[:57] + "..."
                loc += f'[{key}="{shown}"]'
                break
        return f"html:{loc}@line {self.line}"


class _Collector(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.doctype: str | None = None
        self.first_token: str | None = None
        self.elements: list[_Element] = []
        self.stack: list[_Element] = []
        self.parse_errors: list[str] = []
        self.raw_attr_dupes: list[tuple[_Element, str]] = []

    def _first(self, kind: str) -> None:
        if self.first_token is None:
            self.first_token = kind

    def handle_decl(self, decl):
        self._first("decl")
        if self.doctype is None:
            self.doctype = decl

    def handle_starttag(self, tag, attrs):
        self._start(tag, attrs, closed=False)

    def handle_startendtag(self, tag, attrs):
        self._start(tag, attrs, closed=True)

    def _start(self, tag, attrs, closed):
        self._first("tag")
        line, col = self.getpos()
        amap: dict[str, str] = {}
        el = _Element(tag, amap, line, col + 1, tuple(e.attrs.get("id") for e in self.stack if e.attrs.get("id")))
        for name, value in attrs:
            if name in amap:
                self.raw_attr_dupes.append((el, name))
            amap[name] = value if value is not None else ""
        self.elements.append(el)
        if tag in ("script", "style"):
            el.text = []
        if not closed and tag not in VOID:
            self.stack.append(el)

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                return
        line, col = self.getpos()
        self.parse_errors.append(f"unexpected end tag </{tag}> at line {line}")

    def handle_data(self, data):
        if data.strip():
            self._first("text")
        if self.stack and self.stack[-1].text is not None:
            self.stack[-1].text.append(data)

    def handle_comment(self, data):
        self._first("comment")

    def handle_pi(self, data):
        self._first("pi")


def check_html_text(text: str, *, content_validator, registry) -> tuple[list[Issue], dict]:
    """Validate the HTML text. Returns (issues, summary)."""
    from . import semantic
    from .jsonio import parse_json_text

    out: list[Issue] = []
    summary: dict = {"course_id": None, "content_hash": None, "modules": None, "tasks": None,
                     "note": "JavaScript behavior is not exercised by --html validation."}

    def add(code: str, where: str, message: str, oid: str | None = None) -> None:
        out.append(Issue(code, oid, where, message))

    p = _Collector()
    try:
        p.feed(text)
        p.close()
    except Exception as exc:  # noqa: BLE001 - HTMLParser rarely raises; report any failure as a parse error
        add("html.parse", "html:document", f"the HTML could not be parsed: {exc}")
        return out, summary
    for msg in p.parse_errors[:20]:
        add("html.parse", "html:document", msg)
    for el, name in p.raw_attr_dupes[:20]:
        add("html.parse", el.locator(), f"the attribute {name} appears twice on <{el.tag}>")

    # doctype, html lang, charset, CSP position
    if p.first_token != "decl" or (p.doctype or "").strip().lower() != "doctype html":
        add("html.doctype", "html:document", "the document must start with <!DOCTYPE html>")
    html_el = next((e for e in p.elements if e.tag == "html"), None)
    if html_el is None or not (html_el.get("lang") or "").strip():
        add("html.lang", "html:html", "<html> must have a non-empty lang attribute")
    head = next((e for e in p.elements if e.tag == "head"), None)
    head_children: list[_Element] = []
    if head is not None:
        for e in p.elements[p.elements.index(head) + 1:]:
            if e.tag == "body":
                break
            head_children.append(e)
    first = head_children[0] if head_children else None
    if first is None or first.tag != "meta" or (first.get("charset") or "").lower() != "utf-8":
        add("html.charset", "html:head", '<meta charset="utf-8"> must be the first element in <head>')
    second = head_children[1] if len(head_children) > 1 else None
    csp_metas = [e for e in p.elements if e.tag == "meta" and (e.get("http-equiv") or "").lower() == "content-security-policy"]
    if not csp_metas:
        add("html.csp", "html:head", "the Content-Security-Policy meta element is missing")
    elif len(csp_metas) > 1:
        add("html.csp", csp_metas[1].locator(), "there must be exactly one Content-Security-Policy meta element")
    if csp_metas and second is not csp_metas[0]:
        add("html.csp", csp_metas[0].locator(), "the Content-Security-Policy meta must directly follow <meta charset>")

    # scripts and styles
    exec_scripts, json_blocks = [], {}
    for e in p.elements:
        if e.tag != "script":
            continue
        if e.get("src") is not None:
            add("html.forbidden_element", e.locator(), "script elements must not have a src attribute (no external scripts)")
            continue
        stype = (e.get("type") or "").strip().lower()
        if stype in ("", "text/javascript", "module", "application/javascript"):
            exec_scripts.append(e)
        elif stype == "application/json" and e.get("id") in ("_s.manifest", "_s.course") and e.get("id") not in json_blocks:
            json_blocks[e.get("id")] = e
        else:
            add("html.script", e.locator(), f'unexpected script element (type "{stype or "none"}")')
    if len(exec_scripts) != 1:
        add("html.script", "html:script", f"exactly one inline executable script is expected; found {len(exec_scripts)}")
    for block in ("_s.manifest", "_s.course"):
        if block not in json_blocks:
            add("html.script", f"html:script#{block}", f'the JSON data block <script type="application/json" id="{block}"> is missing')
    styles = [e for e in p.elements if e.tag == "style"]
    if len(styles) != 1:
        add("html.style", "html:style", f"exactly one style element is expected; found {len(styles)}")

    # CSP directives and hashes
    if csp_metas:
        directives: dict[str, list[str]] = {}
        for part in (csp_metas[0].get("content") or "").split(";"):
            words = part.split()
            if words:
                directives.setdefault(words[0].lower(), words[1:])
        for name, value in REQUIRED_CSP:
            if directives.get(name) != [value]:
                add("html.csp", csp_metas[0].locator(), f"the CSP must contain {name} {value}")
        if len(exec_scripts) == 1:
            want = f"'{csp_hash(''.join(exec_scripts[0].text or []))}'"
            if directives.get("script-src") != [want]:
                add("html.csp_hash", csp_metas[0].locator(), "script-src does not hold exactly the SHA-256 hash of the inline script")
        if len(styles) == 1:
            want = f"'{csp_hash(''.join(styles[0].text or []))}'"
            if directives.get("style-src") != [want]:
                add("html.csp_hash", csp_metas[0].locator(), "style-src does not hold exactly the SHA-256 hash of the style element")
    for e in styles:
        css = "".join(e.text or [])
        if "@import" in css.lower():
            add("html.css", e.locator(), "the stylesheet must not use @import")
        for m in re.finditer(r"url\(\s*(['\"]?)([^'\")]*)", css, re.IGNORECASE):
            if not m.group(2).strip().lower().startswith("data:"):
                add("html.css", e.locator(), f"the stylesheet uses url({m.group(2)[:40]}); only data: URLs are allowed")
                break

    # elements and attributes
    ids: dict[str, _Element] = {}
    for e in p.elements:
        if e.tag in FORBIDDEN_ELEMENTS:
            add("html.forbidden_element", e.locator(), f"<{e.tag}> is not allowed in a self-contained guide")
        if e.tag == "meta" and (e.get("http-equiv") or "").lower() == "refresh":
            add("html.forbidden_element", e.locator(), "<meta http-equiv=refresh> is not allowed")
        if e.tag == "form" and e.get("action") is not None:
            add("html.forbidden_element", e.locator(), "<form action> is not allowed")
        for name in e.attrs:
            low = name.lower()
            if low.startswith("on") or low in ("style", "srcset", "formaction"):
                add("html.forbidden_attribute", e.locator(), f"the attribute {name} is not allowed (CSP forbids inline styles and handlers)")
        ident = e.get("id")
        if ident is not None:
            if ident in ids:
                add("html.duplicate_id", e.locator(), f'the id "{ident}" is used more than once')
            else:
                ids[ident] = e
        if e.tag == "img":
            src = e.get("src") or ""
            if not IMG_SRC_RE.match(src):
                add("html.img_src", e.locator(), "img src must be a base64 data: URI of image/svg+xml, png, jpeg, gif or webp")
    for e in p.elements:
        href = e.get("href")
        if href is None or e.tag != "a":
            continue
        if href.startswith("#"):
            if href[1:] not in ids:
                add("html.broken_anchor", e.locator(), f'the link {href[:80]} targets no element id in the page')
        elif re.match(r"^(https?:|mailto:)", href, re.IGNORECASE):
            if "noopener" not in (e.get("rel") or "").split():
                add("html.link", e.locator(), "external links need rel containing noopener")
        else:
            add("html.link", e.locator(), f'the link target "{href[:80]}" uses a scheme other than http, https, mailto or #')

    # manifest
    manifest = None
    if "_s.manifest" in json_blocks:
        raw = "".join(json_blocks["_s.manifest"].text or [])
        try:
            manifest = parse_json_text(raw, what="manifest")
        except ToolError as exc:
            add("html.manifest", "html:script#_s.manifest", "the manifest is not valid JSON: " + "; ".join(i.message for i in exc.issues))
        if manifest is not None:
            problems = []
            if set(manifest) != set(MANIFEST_KEYS):
                problems.append(f"fields must be exactly {', '.join(MANIFEST_KEYS)}")
            checks = (("course_id", ID_RE), ("course_revision", REVISION_RE), ("schema_version", SEMVER_RE),
                      ("content_hash", HASH_RE), ("template_version", SEMVER_RE), ("built_at", BUILT_AT_RE))
            for key, rx in checks:
                if not isinstance(manifest.get(key), str) or not rx.match(manifest.get(key)):
                    problems.append(f"{key} has a wrong format")
            renv = manifest.get("renderer_environment")
            if not isinstance(renv, str) or not renv.startswith("studykit "):
                problems.append("renderer_environment has a wrong format")
            if manifest.get("template_version") != TEMPLATE_VERSION:
                problems.append(f"template_version must be {TEMPLATE_VERSION}")
            for msg in problems:
                add("html.manifest", "html:script#_s.manifest", msg)
            if problems:
                manifest = None if set(manifest) != set(MANIFEST_KEYS) else manifest

    # payload
    payload = None
    course = None
    if "_s.course" in json_blocks:
        raw = "".join(json_blocks["_s.course"].text or [])
        try:
            payload = parse_json_text(raw, what="embedded course payload")
        except ToolError as exc:
            add("html.payload", "html:script#_s.course", "the payload is not valid JSON: " + "; ".join(i.message for i in exc.issues))
        if payload is not None:
            if set(payload) != {"course", "asset_sha256"} or not isinstance(payload.get("course"), dict) \
                    or not isinstance(payload.get("asset_sha256"), dict) \
                    or not all(isinstance(k, str) and isinstance(v, str) and HASH_RE.match(v)
                               for k, v in payload["asset_sha256"].items()):
                add("html.payload", "html:script#_s.course",
                    'the payload must be {"course": {...}, "asset_sha256": {asset_id: sha256 hex}}')
                payload = None
    if payload is not None:
        course = payload["course"]
        cid = course.get("course_id") if isinstance(course.get("course_id"), str) else None
        schema_issues = content_validator.validate(course)
        for i in schema_issues[:50]:
            add("html.payload", "/course" + i.field_path, f"the embedded course fails validation: {i.code}: {i.message}", i.object_id)
        sem = semantic.validate(course, registry, schema_ok=not schema_issues)
        for i in [x for x in sem if x.is_error][:50]:
            add("html.payload", "/course" + i.field_path, f"the embedded course fails validation: {i.code}: {i.message}", i.object_id)
        for k, asset in enumerate(course.get("assets", []) if isinstance(course.get("assets"), list) else []):
            if isinstance(asset, dict) and "path" in asset:
                add("html.payload", f"/course/assets/{k}/path", "embedded assets must not contain path (hash projection)", cid)
        summary.update(course_id=cid,
                       modules=len(course["modules"]) if isinstance(course.get("modules"), list) else None,
                       tasks=len(course["tasks"]) if isinstance(course.get("tasks"), list) else None)
        recomputed = content_hash(payload)
        summary["content_hash"] = recomputed
        if manifest is not None:
            for key in ("course_id", "course_revision", "schema_version"):
                if manifest.get(key) != course.get(key):
                    add("html.identity", "html:script#_s.manifest", f"manifest {key} {manifest.get(key)!r} differs from the embedded course ({course.get(key)!r})", cid)
            if manifest.get("content_hash") != recomputed:
                add("html.identity", "html:script#_s.manifest",
                    "the manifest content_hash does not match the hash recomputed from the embedded payload", cid)
        # asset digests
        digests = payload["asset_sha256"]
        seen_assets: set[str] = set()
        for e in p.elements:
            if e.tag != "img":
                continue
            aid = e.get("data-asset-id")
            if aid is None:
                continue
            m = IMG_SRC_RE.match(e.get("src") or "")
            if aid not in digests:
                add("html.asset_digest", e.locator(), f'image of unknown asset "{aid}" (not in asset_sha256)', aid)
                continue
            seen_assets.add(aid)
            if not m:
                continue
            try:
                blob = base64.b64decode(m.group(2), validate=True)
            except (binascii.Error, ValueError):
                add("html.asset_digest", e.locator(), "the image data is not valid base64", aid)
                continue
            if hashlib.sha256(blob).hexdigest() != digests[aid]:
                add("html.asset_digest", e.locator(), f'the embedded bytes of asset "{aid}" do not match asset_sha256', aid)
        for aid in digests:
            if aid not in seen_assets:
                add("html.asset_digest", "html:img", f'asset "{aid}" is listed in asset_sha256 but no image carries it', aid)
        course_assets = {a.get("id") for a in course.get("assets", []) if isinstance(a, dict)} \
            if isinstance(course.get("assets"), list) else set()
        if course_assets != set(digests):
            add("html.asset_digest", "/asset_sha256", "asset_sha256 must list exactly the course assets", cid)

    # hooks and object counts
    for hook in PAGE_HOOKS:
        if hook not in ids:
            add("html.missing_hook", f"html:#{hook}", f'the element with id "{hook}" is missing')
    by_js: dict[str, list[_Element]] = {}
    for e in p.elements:
        js = e.get("data-js")
        if js:
            by_js.setdefault(js, []).append(e)
    for js, container in PANEL_HOOKS:
        found = [e for e in by_js.get(js, []) if container in e.ancestors]
        if len(found) != 1:
            add("html.missing_hook", f'html:[data-js="{js}"]', f'exactly one data-js="{js}" element is required inside #{container}')
    if course is not None and _shape_ok(course):
        _check_objects(course, p, ids, by_js, add)
    return out, summary


def _shape_ok(course: dict) -> bool:
    try:
        for key in ("modules", "tasks", "objectives", "sources", "assessments"):
            if not isinstance(course[key], list):
                return False
        return True
    except (KeyError, TypeError):
        return False


def _check_objects(course: dict, p: _Collector, ids: dict, by_js: dict, add) -> None:
    def count(tag: str, cls: str, attr: str) -> dict[str, int]:
        out: dict[str, int] = {}
        for e in p.elements:
            if e.tag == tag and cls in (e.get("class") or "").split() and e.get(attr) is not None:
                out[e.get(attr)] = out.get(e.get(attr), 0) + 1
        return out

    misrendered: set[str] = set()  # objects already reported as rendered zero or several times

    def expect(kind: str, wanted: list[str], counts: dict[str, int], with_heading: bool) -> None:
        for ident in wanted:
            n = counts.get(ident, 0)
            if n != 1:
                misrendered.add(ident)
                add("html.object_count", f"html:#{ident}", f'{kind} "{ident}" is rendered {n} times; exactly once is required', ident)
            elif with_heading and f"_h.{ident}" not in ids:
                add("html.missing_hook", f"html:#_h.{ident}", f'the heading _h.{ident} of {kind} "{ident}" is missing', ident)
        for ident in counts:
            if ident not in wanted:
                add("html.object_count", f"html:#{ident}", f'{kind} "{ident}" is rendered but not in the embedded course', ident)

    def ids_of(items) -> list[str]:
        return [x["id"] for x in items if isinstance(x, dict) and isinstance(x.get("id"), str)]

    modules = [m for m in course["modules"] if isinstance(m, dict)]
    sections = [s for m in modules for s in m.get("theory_sections", []) if isinstance(s, dict)]
    teach = [t for m in modules for t in m.get("teach_back_items", []) if isinstance(t, dict)]
    expect("module", ids_of(modules), count("section", "module", "data-module-id"), True)
    expect("theory section", ids_of(sections), count("section", "theory", "data-section-id"), True)
    expect("teach-back item", ids_of(teach), count("article", "teach-back", "data-teach-back-id"), True)
    expect("task", ids_of(course["tasks"]), count("article", "task", "data-task-id"), True)
    expect("assessment", ids_of(course["assessments"]), count("section", "assessment", "data-assessment-id"), True)
    expect("source", ids_of(course["sources"]), count("li", "source", "id"), False)

    for m in ids_of(modules):
        if m in misrendered:
            continue
        for n in (1, 2, 3):
            if f"_st{n}.{m}" not in ids:
                add("html.missing_hook", f"html:#_st{n}.{m}", f"the stage {n} section of module {m} is missing", m)

    def per_object(js: str, attr: str, wanted: list[str], kind: str) -> None:
        have: dict[str, int] = {}
        for e in by_js.get(js, []):
            have[e.get(attr)] = have.get(e.get(attr), 0) + 1
        for ident in wanted:
            if ident not in misrendered and have.get(ident, 0) != 1:
                add("html.missing_hook", f'html:[data-js="{js}"][{attr}="{ident}"]',
                    f'{kind} "{ident}" needs exactly one data-js="{js}" element', ident)

    per_object("task-controls", "data-task-id", ids_of(course["tasks"]), "task")
    for js in ("assessment-controls", "assessment-tasks", "assessment-results"):
        per_object(js, "data-assessment-id", ids_of(course["assessments"]), "assessment")
    mode = course.get("metadata", {}).get("practice_mode") if isinstance(course.get("metadata"), dict) else None
    if mode == "project":
        for hook in ("_s.project", "_s.coverage"):
            if hook not in ids:
                add("html.missing_hook", f"html:#{hook}", f'the element with id "{hook}" is missing (project mode)')
        if not any("_s.project" in e.ancestors for e in by_js.get("project-plan", [])):
            add("html.missing_hook", 'html:[data-js="project-plan"]', 'a data-js="project-plan" element is required inside #_s.project')
