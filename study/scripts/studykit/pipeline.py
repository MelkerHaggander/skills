"""The three operations behind the command-line tools: content validation, build and HTML validation.

Validation stages (each later stage runs only when the earlier ones found no errors):

A. strict JSON parsing (``json.*``);
B. schema (``schema.*``) and semantic (``semantic.*``) validation; semantic
   checks also run on schema-invalid input where they can;
C. asset files (``asset.*``, only with an assets directory) and Markdown
   (``markdown.*``, by rendering the guide body exactly as the builder does).

When stage C is skipped because of earlier errors, a ``validation.incomplete``
warning says so.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from . import package, semantic
from .assets import load_assets
from .issues import EXIT_VALIDATION, Issue, ToolError, dedupe
from .jsonio import MAX_JSON_BYTES, atomic_write_bytes, decode_utf8, load_json_file, read_file_bytes


@dataclass
class Result:
    issues: list[Issue] = field(default_factory=list)
    summary: dict = field(default_factory=lambda: {"course_id": None, "content_hash": None, "modules": None, "tasks": None})
    output: str | None = None
    bytes_written: int | None = None
    course: dict | None = None

    @property
    def errors(self) -> list[Issue]:
        return [i for i in self.issues if i.is_error]

    @property
    def warnings(self) -> list[Issue]:
        return [i for i in self.issues if not i.is_error]


def _summarize(result: Result, course: dict) -> None:
    result.summary["course_id"] = course.get("course_id") if isinstance(course.get("course_id"), str) else None
    if isinstance(course.get("modules"), list):
        result.summary["modules"] = len(course["modules"])
    if isinstance(course.get("tasks"), list):
        result.summary["tasks"] = len(course["tasks"])


def default_labels(course: dict) -> None:
    """A course whose metadata.language is English or Swedish (en, sv or a regional tag of them) may leave out
    ui_labels: the baseline dictionary of that language from assets/ui-labels.json is used."""
    if not isinstance(course, dict) or "ui_labels" in course:
        return
    meta = course.get("metadata")
    lang = meta.get("language") if isinstance(meta, dict) else None
    base = lang.split("-")[0].lower() if isinstance(lang, str) else ""
    baseline = package.ui_labels()["baseline"]
    if base in baseline:
        course["ui_labels"] = dict(baseline[base])


def check_course(course: dict, *, assets_dir, assets_required: bool, result: Result) -> tuple[dict, dict | None]:
    """Stages B and C. Returns (asset bytes, rendered parts or None). Issues go to ``result``."""
    from . import render

    default_labels(course)
    _summarize(result, course)
    schema_issues = package.content_validator().validate(course)
    result.issues.extend(schema_issues)
    result.issues.extend(semantic.validate(course, package.label_registry(), schema_ok=not schema_issues))
    if result.errors:
        result.issues.append(Issue("validation.incomplete", result.summary["course_id"], "",
                                   "asset files and Markdown were not checked because of the errors above"))
        return {}, None
    asset_data, asset_issues = load_assets(course, assets_dir, required=assets_required)
    result.issues.extend(asset_issues)
    md_issues: list[Issue] = []
    parts = render.render(course, asset_data, md_issues)
    result.issues.extend(md_issues)
    return asset_data, parts


def validate_content(path: str, assets_dir: str | None) -> Result:
    result = Result()
    try:
        course = load_json_file(path, what="course JSON file")
    except ToolError as exc:
        if exc.exit_code != EXIT_VALIDATION:
            raise
        result.issues.extend(exc.issues)
        return result
    result.course = course
    asset_data, parts = check_course(course, assets_dir=assets_dir, assets_required=False, result=result)
    if not result.errors:
        has_assets = bool(course.get("assets"))
        if not has_assets or assets_dir is not None:
            from .identity import content_hash, make_payload

            result.summary["content_hash"] = content_hash(make_payload(course, asset_data))
    result.issues = dedupe(result.issues)
    return result


def build(input_path: str, output_path: str, assets_dir: str | None) -> Result:
    from . import assemble, identity
    from .deps import renderer_environment
    from .html_check import check_html_text

    result = Result(output=output_path)
    # package files first: a broken skill package is an environment error (exit 3) whatever the course
    template = package.template_text()
    app = package.app_text()
    styles = package.styles_text()
    registry = package.label_registry()
    assemble.check_template(template, registry)
    env_text = renderer_environment()
    try:
        course = load_json_file(input_path, what="course JSON file")
    except ToolError as exc:
        if exc.exit_code != EXIT_VALIDATION:
            raise
        result.issues.extend(exc.issues)
        return result
    result.course = course
    asset_data, parts = check_course(course, assets_dir=assets_dir, assets_required=True, result=result)
    if result.errors or parts is None:
        result.issues = dedupe(result.issues)
        return result
    payload = identity.make_payload(course, asset_data)
    chash = identity.content_hash(payload)
    result.summary["content_hash"] = chash
    manifest = identity.make_manifest(course, chash, identity.built_at(), env_text)
    language = course["metadata"]["language"]
    values = {
        "lang": assemble.esc(language),
        "dir": assemble.text_direction(language),
        "csp": assemble.esc(assemble.csp(app, styles)),
        "title": assemble.esc(course["metadata"]["title"]),
        "template_version": identity.TEMPLATE_VERSION,
        "styles": styles,
        "header": parts["header"],
        "toc": parts["toc"],
        "content": parts["content"],
        "manifest_json": assemble.safe_json(manifest),
        "course_json": assemble.safe_json(payload),
        "app": app,
    }
    html_text = assemble.fill(template, values, course["ui_labels"], registry)
    check_issues, _ = check_html_text(html_text, content_validator=package.content_validator(waive_asset_path=True),
                                      registry=registry)
    for i in check_issues:
        result.issues.append(Issue(i.code, i.object_id, i.field_path,
                                   "the built guide failed its self-check: " + i.message))
    if result.errors:
        result.issues = dedupe(result.issues)
        return result
    data = html_text.encode("utf-8")
    atomic_write_bytes(output_path, data)
    result.bytes_written = len(data)
    result.issues = dedupe(result.issues)
    return result


def validate_html(path: str) -> Result:
    from .html_check import MAX_HTML_BYTES, check_html_text

    result = Result()
    try:
        data = read_file_bytes(path, MAX_HTML_BYTES, too_large_code="html.too_large", what="HTML file")
        text = decode_utf8(data, what="HTML file")
    except ToolError as exc:
        if exc.exit_code != EXIT_VALIDATION:
            raise
        result.issues.extend(Issue("html.parse" if i.code == "json.encoding" else i.code, i.object_id, i.field_path,
                                   i.message) for i in exc.issues)
        return result
    issues, summary = check_html_text(text, content_validator=package.content_validator(waive_asset_path=True),
                                      registry=package.label_registry())
    result.issues.extend(issues)
    result.summary.update(summary)
    result.issues = dedupe(result.issues)
    return result


def ensure_parent(path: str) -> None:
    """Fail with io.write_failed (exit 4) when the output directory does not exist."""
    from .issues import io_error

    parent = Path(path).parent
    if str(parent) and not parent.is_dir():
        raise io_error("io.write_failed", f"cannot write {path}: the directory {parent} does not exist")


__all__ = ["Result", "build", "validate_content", "validate_html", "check_course", "MAX_JSON_BYTES"]
