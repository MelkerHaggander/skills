"""Shared helpers for the Python tests.

Run from the repository root:  python3 -m pytest tests/python -q
"""
from __future__ import annotations

import atexit
import copy
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
SKILL = REPO / "study"
SCRIPTS = SKILL / "scripts"
FIXTURES = REPO / "tests" / "fixtures"
ASSETS = FIXTURES / "assets"

# The invalid courses and hostile image files are generated from the valid fixtures into a temporary folder.
_GENERATED = Path(tempfile.mkdtemp(prefix="study-fixtures-"))
atexit.register(shutil.rmtree, _GENERATED, ignore_errors=True)
subprocess.run([sys.executable, "-I", str(FIXTURES / "invalid_cases.py"), "--out", str(_GENERATED)], check=True)
INVALID = _GENERATED / "invalid"
HOSTILE = _GENERATED / "assets-hostile"

EPOCH = "1767225600"
VALID_FIXTURES = ("slice-sv", "exam-en", "project-en")

if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from studykit.deps import ensure_dependencies  # noqa: E402

ensure_dependencies()

from studykit import package  # noqa: E402
from studykit.pipeline import Result, check_course  # noqa: E402

_CACHE: dict[str, dict] = {}


def load_fixture(name: str) -> dict:
    """A fresh deep copy of a valid fixture course."""
    if name not in _CACHE:
        _CACHE[name] = json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))
    return copy.deepcopy(_CACHE[name])


def check(course, *, assets_dir=ASSETS, required: bool = True) -> Result:
    """Run schema, semantic, asset and Markdown checks in-process, like validate_study.py --content."""
    result = Result()
    check_course(course, assets_dir=assets_dir, assets_required=required, result=result)
    return result


def error_codes(result_or_issues) -> set[str]:
    issues = result_or_issues.issues if isinstance(result_or_issues, Result) else result_or_issues
    return {i.code for i in issues if i.is_error}


def warning_codes(result_or_issues) -> set[str]:
    issues = result_or_issues.issues if isinstance(result_or_issues, Result) else result_or_issues
    return {i.code for i in issues if not i.is_error}


def find(course: dict, kind: str, oid: str) -> dict:
    """Find an object by ID: kind is task, objective, module, section, teach_back, assessment, source or asset."""
    if kind in ("task", "objective", "assessment", "source", "asset", "module"):
        key = {"task": "tasks", "objective": "objectives", "assessment": "assessments", "source": "sources",
               "asset": "assets", "module": "modules"}[kind]
        return next(o for o in course[key] if o["id"] == oid)
    for m in course["modules"]:
        items = m["theory_sections"] if kind == "section" else m["teach_back_items"]
        for o in items:
            if o["id"] == oid:
                return o
    raise KeyError(oid)


def run_cli(script: str, *args: str, env: dict | None = None, cwd: Path | None = None,
            python_flags: tuple[str, ...] = ()) -> subprocess.CompletedProcess:
    """Run one of the CLIs as a separate process."""
    full_env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    if env:
        full_env.update(env)
    path = script if os.path.isabs(script) else str(SCRIPTS / script)
    return subprocess.run([sys.executable, *python_flags, path, *args], cwd=cwd or REPO, env=full_env,
                          capture_output=True, text=True, timeout=120)


def write_course(tmp_path: Path, course, name: str = "course.json") -> Path:
    path = tmp_path / name
    path.write_text(json.dumps(course, ensure_ascii=False, indent=1), encoding="utf-8")
    return path


@pytest.fixture(scope="session")
def built(tmp_path_factory) -> dict[str, Path]:
    """Build the three valid fixtures once (in-process) and return {name: html path}."""
    from studykit.pipeline import build

    out = tmp_path_factory.mktemp("built")
    old = os.environ.get("SOURCE_DATE_EPOCH")
    os.environ["SOURCE_DATE_EPOCH"] = EPOCH
    try:
        paths = {}
        for name in VALID_FIXTURES:
            target = out / f"{name}.html"
            result = build(str(FIXTURES / f"{name}.json"), str(target), str(ASSETS))
            assert not result.errors, [i.line() for i in result.errors]
            paths[name] = target
        return paths
    finally:
        if old is None:
            os.environ.pop("SOURCE_DATE_EPOCH", None)
        else:
            os.environ["SOURCE_DATE_EPOCH"] = old


@pytest.fixture
def registry() -> dict:
    return package.label_registry()
