"""Prose rendering with markdown-it-py.

Dialect: CommonMark plus tables and strikethrough. Raw HTML is shown as text.
Images are an error (``markdown.image_not_allowed``). Links: ``http(s)://``
and ``mailto:`` are allowed; ``#anchor`` must name an anchor of the built
guide (``markdown.broken_anchor``); anything else is
``markdown.link_not_allowed``. Problems are collected as issues; the
rendered HTML of a rejected construct is plain text, so nothing executes even
when rendering continues for validation.

Output details (CSP forbids style attributes):

* external http(s) links: ``class="ext" target="_blank" rel="noopener noreferrer"``
  followed by ``<span class="ext-note">(online_resource)</span>``; mailto links
  get ``rel="noopener noreferrer"`` only.
* table cells: markdown-it's ``style="text-align:..."`` becomes
  ``class="align-left|align-center|align-right"``; header cells get
  ``scope="col"``; tables are wrapped in a scrollable region
  ``<div class="table-wrap" tabindex="0" role="region" aria-label="region_table">``, where
  ``{n}`` in the label is the table's number in rendering order (page order), so each region
  label stands alone ("Table 3").
* code blocks: ``<div class="code-wrap" tabindex="0" role="region"
  aria-label="region_code: LANG"><pre><code class="language-LANG">``; without a
  language the label is ``region_code`` alone.
* prose headings: shifted below the container heading level, keeping their
  relative structure (the highest prose heading becomes container + 1), clamped
  to h6, without IDs.

Every visible or announced word comes from the course ``ui_labels`` (the
``online_resource``, ``region_code`` and ``region_table`` keys), so a
localized guide contains no English region names.
"""
from __future__ import annotations

import difflib
import re
from typing import Iterable, Mapping

from .deps import ensure_dependencies
from .issues import Issue, pointer

_ALIGN = {"text-align:left": "align-left", "text-align:center": "align-center", "text-align:right": "align-right"}
_EXTERNAL = re.compile(r"^https?://[^\s]+$", re.IGNORECASE)
_MAILTO = re.compile(r"^mailto:[^\s]+$", re.IGNORECASE)
_LANG_CLEAN = re.compile(r"[^a-z0-9_+-]")


def esc(text: str) -> str:
    """Escape text for HTML element content and double-quoted attributes (single quotes stay readable)."""
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


class Prose:
    """Renderer for the Markdown fields of one course."""

    def __init__(self, anchors: Iterable[str], labels: Mapping[str, str], issues: list[Issue] | None = None):
        """``labels`` is the course ``ui_labels`` object (only ``online_resource``,
        ``region_code`` and ``region_table`` are read)."""
        ensure_dependencies()
        from markdown_it import MarkdownIt

        self.anchors = set(anchors)
        self.ext_note = f'<span class="ext-note">({esc(labels["online_resource"])})</span>'
        code_label = labels["region_code"]
        table_label = labels["region_table"]
        # Prose tables are numbered in rendering order, which is page order: "Table 3".
        self.table_count = 0
        self.issues = issues if issues is not None else []
        md = MarkdownIt("commonmark", {"html": False, "linkify": False, "typographer": False})
        md.enable(["table", "strikethrough"])
        md.validateLink = lambda url: True  # links are checked by our own policy below, never silently dropped
        ext_note = self.ext_note

        # markdown-it binds each rule to the renderer: rule(renderer, tokens, idx, options, env)
        def fence(renderer, tokens, idx, options, env):
            return _code_wrap(tokens[idx].content, tokens[idx].info or "", code_label)

        def code_block(renderer, tokens, idx, options, env):
            return _code_wrap(tokens[idx].content, "", code_label)

        def table_open(renderer, tokens, idx, options, env):
            self.table_count += 1
            label = esc(table_label.replace("{n}", str(self.table_count)))
            return f'<div class="table-wrap" tabindex="0" role="region" aria-label="{label}"><table>\n'

        def table_close(renderer, tokens, idx, options, env):
            return "</table></div>\n"

        def image(renderer, tokens, idx, options, env):
            return esc(renderer.renderInlineAsText(tokens[idx].children or [], options, env))

        def link_open(renderer, tokens, idx, options, env):
            if (tokens[idx].meta or {}).get("link_mode") == "dropped":
                return ""
            return renderer.renderToken(tokens, idx, options, env)

        def link_close(renderer, tokens, idx, options, env):
            mode = (tokens[idx].meta or {}).get("link_mode")
            if mode == "dropped":
                return ""
            if mode == "external":
                return "</a> " + ext_note
            return "</a>"

        for name, rule in (("fence", fence), ("code_block", code_block), ("table_open", table_open),
                           ("table_close", table_close), ("image", image), ("link_open", link_open),
                           ("link_close", link_close)):
            md.add_render_rule(name, rule)
        self.md = md

    # ------------------------------------------------------------- public
    def block(self, text: str, *, path, object_id: str | None, level: int) -> str:
        """Render block Markdown. ``level`` is the heading level of the container."""
        tokens = self.md.parse(text, {})
        self._prepare(tokens, path, object_id, level)
        return self.md.renderer.render(tokens, self.md.options, {})

    def inline(self, text: str, *, path, object_id: str | None) -> str:
        """Render inline Markdown (option labels and rubric cells)."""
        tokens = self.md.parseInline(text, {})
        self._prepare(tokens, path, object_id, 6)
        return self.md.renderer.render(tokens, self.md.options, {})

    # ------------------------------------------------------------ helpers
    def _issue(self, code: str, path, message: str, object_id: str | None) -> None:
        fp = path if isinstance(path, str) else pointer(path)
        self.issues.append(Issue(code, object_id, fp, message))

    def _prepare(self, tokens, path, object_id: str | None, level: int) -> None:
        heading_levels = [int(t.tag[1:]) for t in tokens if t.type == "heading_open"]
        top = min(heading_levels) if heading_levels else 1
        for t in tokens:
            if t.type in ("heading_open", "heading_close"):
                new = min(6, level + int(t.tag[1:]) - top + 1)
                t.tag = f"h{new}"
            elif t.type in ("th_open", "td_open"):
                style = t.attrGet("style")
                attrs = {}
                if t.type == "th_open":
                    attrs["scope"] = "col"
                if style in _ALIGN:
                    attrs["class"] = _ALIGN[style]
                t.attrs = attrs
            if t.children:
                self._inline_children(t.children, path, object_id)

    def _inline_children(self, children, path, object_id: str | None) -> None:
        pending_close: list[str] = []
        for t in children:
            if t.type == "link_open":
                href = (t.attrGet("href") or "").strip()
                mode = self._classify(href, path, object_id)
                t.meta = dict(t.meta or {}, link_mode=mode)
                pending_close.append(mode)
                if mode == "external":
                    t.attrSet("class", "ext")
                    t.attrSet("target", "_blank")
                    t.attrSet("rel", "noopener noreferrer")
                elif mode == "mailto":
                    t.attrSet("rel", "noopener noreferrer")
            elif t.type == "link_close":
                mode = pending_close.pop() if pending_close else "internal"
                t.meta = dict(t.meta or {}, link_mode=mode)
            elif t.type == "image":
                src = t.attrGet("src") or ""
                self._issue("markdown.image_not_allowed", path,
                            f'Markdown image "{src[:80]}" is not allowed in prose; add the picture as an asset and list its ID '
                            "in a theory section's asset_ids", object_id)

    def _classify(self, href: str, path, object_id: str | None) -> str:
        if href.startswith("#"):
            target = href[1:]
            if target in self.anchors:
                return "internal"
            close = difflib.get_close_matches(target, sorted(self.anchors), n=1, cutoff=0.6)
            hint = f' (did you mean "#{close[0]}"?)' if close else ""
            self._issue("markdown.broken_anchor", path,
                        f'the link "{href[:80]}" targets nothing in the guide{hint}; link to the ID of a module, '
                        "theory section, teach-back item, task, assessment, source, rubric criterion or asset",
                        object_id)
            return "dropped"
        if _EXTERNAL.match(href):
            return "external"
        if _MAILTO.match(href):
            return "mailto"
        shown = href[:80] if href else "(empty)"
        self._issue("markdown.link_not_allowed", path,
                    f'the link target "{shown}" is not allowed; use an absolute http:// or https:// URL, a mailto: address '
                    "or a #anchor to an object in this guide (relative paths and other schemes do not work in a standalone guide)",
                    object_id)
        return "dropped"


def _code_wrap(content: str, info: str, code_label: str) -> str:
    """Wrap a code block in a focusable, labelled region.

    The language is the first word of the fence info string, lower-cased and
    reduced to ``[a-z0-9_+-]``; the label is ``"{code_label}: {lang}"``, or
    ``code_label`` alone when there is no usable language."""
    lang = _LANG_CLEAN.sub("", (info.strip().split() or [""])[0].lower()) if info else ""
    label = esc(f"{code_label}: {lang}" if lang else code_label)
    cls = f' class="language-{lang}"' if lang else ""
    return (f'<div class="code-wrap" tabindex="0" role="region" aria-label="{label}">'
            f"<pre><code{cls}>{esc(content)}</code></pre></div>\n")
