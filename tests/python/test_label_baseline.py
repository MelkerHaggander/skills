"""Every course file in the repository carries the current baseline labels.

The guide shows the labels a course carries, so a changed baseline text must reach the course files:
study/scripts/upgrade_course.py does that. The one exception is the invalid course whose label is broken on purpose.
"""
from __future__ import annotations

import json

from conftest import FIXTURES, INVALID, REPO

REGISTRY = json.loads((REPO / "study" / "assets" / "ui-labels.json").read_text(encoding="utf-8"))
# file name -> keys that differ from the baseline on purpose
EXCEPTIONS = {"label-placeholders.json": {"module_n"}}


def course_files():
    for path in sorted(FIXTURES.glob("*.json")) + sorted(INVALID.glob("*.json")):
        try:
            course = json.loads(path.read_text(encoding="utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            continue  # invalid fixtures that test encoding and syntax errors
        if isinstance(course, dict) and isinstance(course.get("ui_labels"), dict):
            yield path, course


def test_course_labels_equal_the_baseline():
    checked = 0
    for path, course in course_files():
        lang = course.get("metadata", {}).get("language")
        baseline = REGISTRY["baseline"].get(lang)
        assert baseline is not None, f"{path}: no baseline for {lang!r}"
        labels = course["ui_labels"]
        assert list(labels) == list(REGISTRY["keys"]), f"{path}: keys differ from the registry or its order"
        differ = {k for k in labels if labels[k] != baseline[k]}
        assert differ == EXCEPTIONS.get(path.name, set()), f"{path}: labels differ from the {lang} baseline: {differ}"
        checked += 1
    assert checked >= 30
