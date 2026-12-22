"""Course assembly from a base file and part files (``assemble_course.py``).

A part file is a JSON object that may contain only the arrays ``objectives``,
``sources``, ``assets``, ``modules``, ``tasks`` and ``assessments``. Their
items are appended, in command-line order, to the arrays of the base file.
``--labels en|sv`` replaces ``ui_labels`` with the baseline dictionary from
``assets/ui-labels.json``. Every other field is edited in the base file.
"""
from __future__ import annotations

import re

from .issues import Issue, pointer

PART_KEYS = ("objectives", "sources", "assets", "modules", "tasks", "assessments")
_ITEM_PATH = re.compile(r"^/(objectives|sources|assets|modules|tasks|assessments)/(\d+)(?=/|$)")


def merge(base: dict, parts: list[tuple[str, dict]], labels: dict | None, labels_language: str | None,
          base_name: str) -> tuple[dict, list[Issue], dict]:
    """Return (course, issues, origin). ``origin`` maps (key, merged index) to (file, index in that file)."""
    issues: list[Issue] = []
    course = dict(base)
    origin: dict[tuple[str, int], tuple[str, int]] = {}
    for key in PART_KEYS:
        if isinstance(course.get(key), list):
            course[key] = list(course[key])
            for i in range(len(course[key])):
                origin[(key, i)] = (base_name, i)
    for name, part in parts:
        for key, value in part.items():
            if key not in PART_KEYS:
                issues.append(Issue("assemble.part_key", None, pointer([key]),
                                    f'{name}: part files may only contain {", ".join(PART_KEYS)}; "{key}" belongs in the base file'))
                continue
            if not isinstance(value, list):
                issues.append(Issue("assemble.part_type", None, pointer([key]), f"{name}: {key} must be an array"))
                continue
            if key not in course:
                course[key] = []
            if not isinstance(course[key], list):
                issues.append(Issue("assemble.part_type", None, pointer([key]),
                                    f"{base_name}: {key} must be an array to receive items from {name}"))
                continue
            for i, item in enumerate(value):
                origin[(key, len(course[key]))] = (name, i)
                course[key].append(item)
    if labels is not None:
        course["ui_labels"] = labels
        meta = course.get("metadata")
        language = meta.get("language") if isinstance(meta, dict) else None
        if isinstance(language, str) and language.split("-", 1)[0].lower() != labels_language:
            issues.append(Issue("assemble.labels_language", course.get("course_id") if isinstance(course.get("course_id"), str) else None,
                                "/ui_labels", f'--labels {labels_language} was inserted, but metadata.language is "{language}"'))
    return course, issues, origin


def with_origin(issue: Issue, origin: dict, base_name: str) -> Issue:
    """Add "(from FILE key[i])" to issues that point into an item that came from a part file."""
    m = _ITEM_PATH.match(issue.field_path)
    if not m:
        return issue
    src = origin.get((m.group(1), int(m.group(2))))
    if src is None or src[0] == base_name:
        return issue
    return Issue(issue.code, issue.object_id, issue.field_path, f"{issue.message} (from {src[0]} {m.group(1)}[{src[1]}])")
