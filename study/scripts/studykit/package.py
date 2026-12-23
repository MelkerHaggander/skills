"""Loading of the skill's own package files (schemas, label registry, template with its program, styles).

Problems with these files are environment errors (exit 3): the course author
cannot repair them, the skill package must be restored.
"""
from __future__ import annotations

import functools
import json
import re
from pathlib import Path

from . import TEMPLATE_VERSION, paths
from .issues import env_error


def _read_text(path: Path) -> str:
    try:
        data = path.read_bytes()
    except FileNotFoundError:
        raise env_error("env.package_file_missing",
                        f"The package file {paths.display(path)} is missing. Restore the complete skill package.") from None
    except OSError as exc:
        raise env_error("env.package_file_missing",
                        f"The package file {paths.display(path)} cannot be read: {exc.strerror or exc}.") from None
    if data.startswith(b"\xef\xbb\xbf"):
        data = data[3:]
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        raise env_error("env.package_file_invalid",
                        f"The package file {paths.display(path)} is not valid UTF-8. Restore it from the skill package.") from None


def _load_json(path: Path) -> dict:
    text = _read_text(path)
    try:
        value = json.loads(text)
    except json.JSONDecodeError as exc:
        raise env_error("env.package_file_invalid",
                        f"The package file {paths.display(path)} is not valid JSON (line {exc.lineno} column {exc.colno}: "
                        f"{exc.msg}). Restore it from the skill package.") from None
    if not isinstance(value, dict):
        raise env_error("env.package_file_invalid", f"The package file {paths.display(path)} must contain a JSON object.")
    return value


@functools.lru_cache(maxsize=None)
def content_schema() -> dict:
    return _load_json(paths.CONTENT_SCHEMA)


@functools.lru_cache(maxsize=None)
def content_validator(waive_asset_path: bool = False):
    """Validator for the content schema (optionally without the Asset.path requirement)."""
    from .schema import SchemaUnsupported, Validator, without_asset_path_requirement

    schema = content_schema()
    if waive_asset_path:
        schema = without_asset_path_requirement(schema)
    try:
        return Validator(schema, name=paths.display(paths.CONTENT_SCHEMA))
    except SchemaUnsupported as exc:
        raise env_error("env.package_file_invalid", f"{exc}. Restore the schema from the skill package.") from None


@functools.lru_cache(maxsize=None)
def ui_labels() -> dict:
    """The label registry: {"keys": {key: [placeholders]}, "baseline": {"en": {...}, "sv": {...}}, ...}."""
    reg = _load_json(paths.UI_LABELS)
    where = paths.display(paths.UI_LABELS)
    keys = reg.get("keys")
    baseline = reg.get("baseline")
    if not isinstance(keys, dict) or not keys or not all(
            isinstance(k, str) and isinstance(v, list) and all(isinstance(p, str) for p in v) for k, v in keys.items()):
        raise env_error("env.package_file_invalid", f"{where}: 'keys' must map each label key to a list of placeholder names.")
    if not isinstance(baseline, dict) or not all(isinstance(v, dict) for v in baseline.values()):
        raise env_error("env.package_file_invalid", f"{where}: 'baseline' must map language codes to label dictionaries.")
    for lang, labels in baseline.items():
        if set(labels) != set(keys):
            raise env_error("env.package_file_invalid", f"{where}: baseline '{lang}' does not contain exactly the registry keys.")
    if reg.get("template_version") != TEMPLATE_VERSION:
        raise env_error("env.package_file_invalid",
                        f"{where}: template_version is {reg.get('template_version')!r}, but the renderer is {TEMPLATE_VERSION}. "
                        "Restore matching package files.")
    return reg


def label_registry() -> dict:
    return ui_labels()["keys"]


def baseline_labels(language: str) -> dict:
    """A copy of the baseline dictionary for ``language``."""
    base = ui_labels()["baseline"]
    if language not in base:
        raise ValueError(f"no baseline labels for {language!r}")
    return dict(base[language])


def _normalize_text(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def template_text() -> str:
    return _normalize_text(_read_text(paths.TEMPLATE))


def program_text(template: str) -> str:
    """The guide's program: the last script element of the template. It must not be able to end its element."""
    m = re.search(r"\n<script>(.*)</script>\n</body>\n</html>\n\Z", template, re.S)
    if m is None or "</script" in m[1].lower() or "<!--" in m[1]:
        raise env_error("env.package_file_invalid",
                        f"{paths.display(paths.TEMPLATE)} must end with one script element, and the program in it must not "
                        "contain '</script' or '<!--'.")
    return m[1]


def styles_text() -> str:
    text = _normalize_text(_read_text(paths.STYLES_CSS))
    if "</style" in text.lower():
        raise env_error("env.package_file_invalid",
                        f"{paths.display(paths.STYLES_CSS)} contains '</style', which would end the style element early.")
    return text
