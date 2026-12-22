"""Asset loading and checks.

* ``asset.path`` resolves against the assets directory; the real path
  (symlinks resolved) must stay inside the real assets directory
  (``asset.path_escape``). Missing directory or file: ``asset.not_found``.
* Size limits: 2 MiB per asset, 10 MiB for all assets (``asset.too_large``).
* Raster files: the magic bytes must match ``mime_type`` (PNG, JPEG, GIF, WebP),
  otherwise ``asset.mime_mismatch``.
* SVG files: UTF-8 XML without DOCTYPE or ENTITY declarations
  (``asset.svg_doctype``), root ``svg`` in the SVG namespace
  (``asset.svg_invalid``), and only allowlisted elements and attributes
  (``asset.svg_forbidden``). Nothing is stripped: a file passes unchanged or
  is rejected, and the embedded bytes are the checked original bytes.

SVG attribute allowlist (any element of the element allowlist):

* core: id, class, lang, role, version, viewBox, preserveAspectRatio, transform,
  xml:space, xml:lang, every ``aria-*`` attribute;
* geometry: x, y, x1, y1, x2, y2, cx, cy, r, rx, ry, fx, fy, fr, width, height,
  d, points, pathLength, dx, dy, rotate, textLength, lengthAdjust,
  startOffset, method, spacing, side, refX, refY, markerWidth, markerHeight,
  markerUnits, orient, offset, gradientUnits, gradientTransform,
  spreadMethod, patternUnits, patternContentUnits, patternTransform,
  clipPathUnits, maskUnits, maskContentUnits;
* presentation: fill, fill-opacity, fill-rule, stroke, stroke-width,
  stroke-opacity, stroke-linecap, stroke-linejoin, stroke-miterlimit,
  stroke-dasharray, stroke-dashoffset, opacity, color, display, visibility,
  overflow, font-family, font-size, font-style, font-weight, font-variant,
  font-stretch, text-anchor, dominant-baseline, alignment-baseline,
  baseline-shift, letter-spacing, word-spacing, text-decoration,
  writing-mode, direction, unicode-bidi, white-space, stop-color,
  stop-opacity, clip-path, clip-rule, mask, marker-start, marker-mid,
  marker-end, vector-effect, shape-rendering, text-rendering, paint-order,
  color-interpolation, style (checked like other values, and without
  backslashes, ``@import`` or ``expression(``);
* ``href`` and ``xlink:href`` only on use, textPath, linearGradient,
  radialGradient and pattern, and only as a local ``#id`` reference.

Every attribute value is rejected when it contains ``url(`` other than
``url(#id)``, or ``javascript:``, ``data:`` or ``vbscript:``. Attributes
starting with ``on`` (event handlers), attributes in other namespaces and
processing instructions are rejected.
"""
from __future__ import annotations

import os
import re
import stat
import xml.etree.ElementTree as ET
from pathlib import Path

from .issues import Issue, pointer

MAX_ASSET_BYTES = 2 * 1024 * 1024
MAX_TOTAL_ASSET_BYTES = 10 * 1024 * 1024

SVG_NS = "http://www.w3.org/2000/svg"
XLINK_NS = "http://www.w3.org/1999/xlink"
XML_NS = "http://www.w3.org/XML/1998/namespace"

ALLOWED_ELEMENTS = frozenset({
    "svg", "g", "defs", "symbol", "use", "title", "desc", "path", "rect", "circle", "ellipse", "line", "polyline",
    "polygon", "text", "tspan", "textPath", "linearGradient", "radialGradient", "stop", "marker", "clipPath", "mask",
    "pattern",
})
HREF_ELEMENTS = frozenset({"use", "textPath", "linearGradient", "radialGradient", "pattern"})
ALLOWED_ATTRIBUTES = frozenset({
    # core
    "id", "class", "lang", "role", "version", "viewBox", "preserveAspectRatio", "transform",
    # geometry
    "x", "y", "x1", "y1", "x2", "y2", "cx", "cy", "r", "rx", "ry", "fx", "fy", "fr", "width", "height", "d", "points",
    "pathLength", "dx", "dy", "rotate", "textLength", "lengthAdjust", "startOffset", "method", "spacing", "side",
    "refX", "refY", "markerWidth", "markerHeight", "markerUnits", "orient", "offset", "gradientUnits",
    "gradientTransform", "spreadMethod", "patternUnits", "patternContentUnits", "patternTransform", "clipPathUnits",
    "maskUnits", "maskContentUnits",
    # presentation
    "fill", "fill-opacity", "fill-rule", "stroke", "stroke-width", "stroke-opacity", "stroke-linecap",
    "stroke-linejoin", "stroke-miterlimit", "stroke-dasharray", "stroke-dashoffset", "opacity", "color", "display",
    "visibility", "overflow", "font-family", "font-size", "font-style", "font-weight", "font-variant", "font-stretch",
    "text-anchor", "dominant-baseline", "alignment-baseline", "baseline-shift", "letter-spacing", "word-spacing",
    "text-decoration", "writing-mode", "direction", "unicode-bidi", "white-space", "stop-color", "stop-opacity",
    "clip-path", "clip-rule", "mask", "marker-start", "marker-mid", "marker-end", "vector-effect", "shape-rendering",
    "text-rendering", "paint-order", "color-interpolation", "style",
})
_LOCAL_REF = re.compile(r"^#[A-Za-z_][A-Za-z0-9_.:-]*$")
_URL_CALL = re.compile(r"url\s*\(", re.IGNORECASE)
_LOCAL_URL = re.compile(r"url\(\s*(['\"]?)#[A-Za-z_][A-Za-z0-9_.:-]*\1\s*\)", re.IGNORECASE)
_BAD_SCHEME = re.compile(r"(?:java|vb)script\s*:|data\s*:", re.IGNORECASE)
_DECL = re.compile(r"<!\s*(DOCTYPE|ENTITY)", re.IGNORECASE)

RASTER_SIGNATURES = {
    "image/png": lambda b: b.startswith(b"\x89PNG\r\n\x1a\n"),
    "image/jpeg": lambda b: b.startswith(b"\xff\xd8\xff"),
    "image/gif": lambda b: b.startswith(b"GIF87a") or b.startswith(b"GIF89a"),
    "image/webp": lambda b: len(b) >= 12 and b.startswith(b"RIFF") and b[8:12] == b"WEBP",
}


def sniff(data: bytes) -> str | None:
    for mime, test in RASTER_SIGNATURES.items():
        if test(data):
            return mime
    head = data[:512].lstrip(b"\xef\xbb\xbf \t\r\n")
    if head.startswith(b"<?xml") or head.startswith(b"<svg") or head.startswith(b"<!--"):
        return "image/svg+xml"
    return None


def _local(tag: str) -> tuple[str | None, str]:
    if tag.startswith("{"):
        ns, _, name = tag[1:].partition("}")
        return ns, name
    return None, tag


class _Target:
    """XMLParser target: builds the element tree and records every processing instruction.

    ``TreeBuilder(insert_pis=True)`` drops instructions outside the root element
    (for example ``<?xml-stylesheet?>`` before ``<svg>``), so they are recorded here.
    The XML declaration is not a processing instruction and is never reported.
    """

    def __init__(self) -> None:
        self._builder = ET.TreeBuilder()
        self.pis: list[str] = []

    def start(self, tag, attrib):
        return self._builder.start(tag, attrib)

    def end(self, tag):
        return self._builder.end(tag)

    def data(self, text):
        return self._builder.data(text)

    def pi(self, target, text=None):
        self.pis.append(str(target)[:40])

    def close(self):
        return self._builder.close()


def check_svg(data: bytes) -> list[tuple[str, str]]:
    """Return (code, message) problems of an SVG file; empty when it is acceptable."""
    if data.startswith(b"\xef\xbb\xbf"):
        data = data[3:]
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        return [("asset.svg_invalid", f"the SVG is not valid UTF-8 (byte {exc.start})")]
    m = _DECL.search(text)
    if m:
        return [("asset.svg_doctype", f"the SVG contains a <!{m.group(1).upper()} declaration; remove it (plain SVG needs none)")]
    target = _Target()
    parser = ET.XMLParser(target=target)
    try:
        parser.feed(text)
        root = parser.close()
    except ET.ParseError as exc:
        line, col = exc.position if getattr(exc, "position", None) else (0, 0)
        return [("asset.svg_invalid", f"the SVG is not well-formed XML (line {line}, column {col})")]
    ns, name = _local(root.tag) if isinstance(root.tag, str) else (None, "")
    if ns != SVG_NS or name != "svg":
        return [("asset.svg_invalid",
                 f'the root element must be <svg xmlns="{SVG_NS}">; found <{name or "?"}>'
                 + ("" if ns == SVG_NS else " without the SVG namespace"))]
    problems: list[tuple[str, str]] = []

    def forbid(msg: str) -> None:
        if len(problems) < 20 and ("asset.svg_forbidden", msg) not in problems:
            problems.append(("asset.svg_forbidden", msg))

    for pi_target in target.pis:
        forbid(f"processing instructions such as <?{pi_target}?> are not allowed")
    for el in root.iter():
        ens, ename = _local(el.tag)
        if ens != SVG_NS:
            forbid(f"the element <{ename}> is not in the SVG namespace (foreign content is not allowed)")
            continue
        if ename not in ALLOWED_ELEMENTS:
            forbid(f"the element <{ename}> is not allowed")
            continue
        for attr, value in el.attrib.items():
            ans, aname = _local(attr)
            shown = f"{'xlink:' if ans == XLINK_NS else 'xml:' if ans == XML_NS else ''}{aname}"
            if aname.lower().startswith("on"):
                forbid(f'the event handler attribute {shown} on <{ename}> is not allowed')
                continue
            if aname == "href" and ans in (None, XLINK_NS):
                if ename not in HREF_ELEMENTS:
                    forbid(f"{shown} is not allowed on <{ename}>")
                elif not _LOCAL_REF.match(value.strip()):
                    forbid(f'{shown}="{value[:60]}" on <{ename}> must be a local "#id" reference (external and data: references are not allowed)')
                continue
            if ans == XML_NS and aname in ("space", "lang"):
                pass
            elif ans is not None:
                forbid(f"the attribute {{{ans}}}{aname} on <{ename}> is not allowed (only SVG, xml:space, xml:lang and xlink:href)")
                continue
            elif aname not in ALLOWED_ATTRIBUTES and not aname.startswith("aria-"):
                forbid(f"the attribute {aname} on <{ename}> is not allowed")
                continue
            if _BAD_SCHEME.search(value):
                forbid(f'the value of {shown} on <{ename}> contains a javascript:, vbscript: or data: reference')
                continue
            urls = len(_URL_CALL.findall(value))
            if urls and urls != len(_LOCAL_URL.findall(value)):
                forbid(f'the value of {shown} on <{ename}> uses url() with something other than a local "#id"')
                continue
            if aname == "style" and ("\\" in value or "@import" in value.lower() or "expression(" in value.lower()):
                forbid(f"the style attribute on <{ename}> contains a backslash escape, @import or expression()")
    return problems


def check_raster(data: bytes, mime: str) -> str | None:
    test = RASTER_SIGNATURES.get(mime)
    if test is None:
        return f"{mime} is not a supported raster type"
    if test(data):
        return None
    found = sniff(data)
    return f"the file content is {found or 'not a recognized image format'}, not {mime}; set mime_type to the real format or convert the file"


def load_assets(course: dict, assets_dir: str | os.PathLike | None, *, required: bool) -> tuple[dict[str, bytes], list[Issue]]:
    """Read and check every asset. Returns ({asset_id: bytes}, issues).

    ``required`` False (content validation without --assets-dir) skips file
    checks and returns an ``asset.not_checked`` warning when assets exist.
    """
    assets = [a for a in course.get("assets", []) if isinstance(a, dict)]
    data: dict[str, bytes] = {}
    issues: list[Issue] = []
    cid = course.get("course_id") if isinstance(course.get("course_id"), str) else None
    if not assets:
        return data, issues
    if assets_dir is None:
        if required:
            issues.append(Issue("asset.not_found", cid, "/assets",
                                f"the course has {len(assets)} asset(s) but no assets directory was given; pass --assets-dir DIR "
                                "with asset paths relative to DIR"))
        else:
            issues.append(Issue("asset.not_checked", cid, "/assets",
                                f"{len(assets)} asset file(s) were not checked because no --assets-dir was given"))
        return data, issues
    base = Path(assets_dir)
    try:
        real_base = base.resolve(strict=True)
    except (FileNotFoundError, NotADirectoryError, RuntimeError, OSError):
        issues.append(Issue("asset.not_found", cid, "/assets", f"the assets directory {assets_dir} does not exist"))
        return data, issues
    if not real_base.is_dir():
        issues.append(Issue("asset.not_found", cid, "/assets", f"{assets_dir} is not a directory"))
        return data, issues
    total = 0
    for i, asset in enumerate(course.get("assets", [])):
        if not isinstance(asset, dict):
            continue
        aid = asset.get("id") if isinstance(asset.get("id"), str) else None
        rel = asset.get("path")
        path = pointer(["assets", i, "path"])
        if not isinstance(rel, str) or not rel:
            continue
        if rel.startswith(("/", "\\")) or "\\" in rel or ".." in rel.split("/") or re.match(r"^[A-Za-z]:", rel):
            issues.append(Issue("asset.path_escape", aid, path,
                                f'"{rel}" must be a relative path inside the assets directory without ".." or backslashes'))
            continue
        candidate = real_base / rel
        try:
            real = candidate.resolve(strict=True)
        except (FileNotFoundError, NotADirectoryError):
            issues.append(Issue("asset.not_found", aid, path, f'"{rel}" does not exist in the assets directory {assets_dir}'))
            continue
        except (RuntimeError, OSError) as exc:  # symlink loop and similar
            issues.append(Issue("asset.path_escape", aid, path, f'"{rel}" cannot be resolved safely: {exc}'))
            continue
        if real != real_base and real_base not in real.parents:
            issues.append(Issue("asset.path_escape", aid, path,
                                f'"{rel}" resolves to a file outside the assets directory (through a symbolic link); '
                                "copy the file into the assets directory"))
            continue
        try:
            st = real.stat()
        except OSError as exc:
            issues.append(Issue("asset.not_found", aid, path, f'"{rel}" cannot be read: {exc.strerror or exc}'))
            continue
        if not stat.S_ISREG(st.st_mode):
            issues.append(Issue("asset.not_found", aid, path, f'"{rel}" is not a regular file'))
            continue
        if st.st_size > MAX_ASSET_BYTES:
            issues.append(Issue("asset.too_large", aid, path,
                                f'"{rel}" is {st.st_size} bytes; the limit is {MAX_ASSET_BYTES} bytes (2 MiB) per asset'))
            continue
        try:
            with open(real, "rb") as fh:
                blob = fh.read(MAX_ASSET_BYTES + 1)
        except OSError as exc:
            issues.append(Issue("asset.not_found", aid, path, f'"{rel}" cannot be read: {exc.strerror or exc}'))
            continue
        if len(blob) > MAX_ASSET_BYTES:
            issues.append(Issue("asset.too_large", aid, path, f'"{rel}" is larger than 2 MiB'))
            continue
        total += len(blob)
        mime = asset.get("mime_type")
        kind = asset.get("kind")
        mime_path = pointer(["assets", i, "mime_type"])
        if mime == "image/svg+xml" or kind == "svg":
            if sniff(blob) in RASTER_SIGNATURES:
                issues.append(Issue("asset.mime_mismatch", aid, mime_path,
                                    f'"{rel}" is a {sniff(blob)} file, not image/svg+xml'))
                continue
            problems = check_svg(blob)
            for code, msg in problems:
                issues.append(Issue(code, aid, path, f'"{rel}": {msg}'))
            if problems:
                continue
        elif isinstance(mime, str):
            problem = check_raster(blob, mime)
            if problem:
                issues.append(Issue("asset.mime_mismatch", aid, mime_path, f'"{rel}": {problem}'))
                continue
        if aid is not None:
            data[aid] = blob
    if total > MAX_TOTAL_ASSET_BYTES:
        issues.append(Issue("asset.too_large", cid, "/assets",
                            f"all assets together are {total} bytes; the limit is {MAX_TOTAL_ASSET_BYTES} bytes (10 MiB)"))
    return data, issues
