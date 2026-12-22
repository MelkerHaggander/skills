"""tests/fixtures/large_course.py writes a deterministic, valid large course that builds without skipped checks."""
from __future__ import annotations

import json
import re
import subprocess
import sys
import time

import pytest

from conftest import EPOCH, FIXTURES, run_cli

TOOL = FIXTURES / "large_course.py"


def make(path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-I", str(TOOL), str(path), *args], capture_output=True, text=True,
                          timeout=120)


def report(path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def large(tmp_path_factory):
    folder = tmp_path_factory.mktemp("large")
    course = folder / "large.json"
    proc = make(course)
    assert proc.returncode == 0, proc.stderr
    return folder, course


def test_generator_is_deterministic(large, tmp_path):
    _, course = large
    again = tmp_path / "again.json"
    assert make(again).returncode == 0
    assert again.read_bytes() == course.read_bytes()


def test_default_shape(large):
    _, path = large
    course = json.loads(path.read_text(encoding="utf-8"))
    assert course["metadata"]["practice_mode"] == "exercises"
    assert len(course["modules"]) == 12
    assert len(course["tasks"]) == 264  # 22 per module
    kinds = {t["kind"] for t in course["tasks"]}
    assert kinds == {"numeric", "single_choice", "multiple_choice", "open_response", "code_submission",
                     "practical_evidence"}
    for k, module in enumerate(course["modules"]):
        assert len(module["theory_sections"]) == 3
        for section in module["theory_sections"]:
            assert "```python\n" in section["body_md"] and "\n|---:|---:|---:|\n" in section["body_md"]
        assert module["teach_back_items"]
        # recall retrieves earlier modules, so the first module opens with a warm-up microcheck instead
        assert bool(module["recall_task_ids"]) is (k > 0)
    assert course["modules"][0]["theory_sections"][0]["microcheck_task_ids"][0] == "t-01-warmup"
    assert course["sources"]


def test_large_course_validates_and_builds_without_skipped_checks(large):
    folder, course = large
    proc = run_cli("validate_study.py", "--content", str(course), "--report", str(folder / "content.json"))
    assert proc.returncode == 0, proc.stdout + proc.stderr
    content = report(folder / "content.json")
    assert content["ok"] and content["errors"] == [] and content["warnings"] == []  # no semantic.skipped etc.

    guide = folder / "large.html"
    started = time.perf_counter()
    proc = run_cli("build_study.py", "--input", str(course), "--output", str(guide), "--report",
                   str(folder / "build.json"), env={"SOURCE_DATE_EPOCH": EPOCH})
    seconds = time.perf_counter() - started
    assert proc.returncode == 0, proc.stdout + proc.stderr
    build = report(folder / "build.json")
    assert build["ok"] and build["errors"] == [] and build["warnings"] == []
    assert build["summary"]["modules"] == 12 and build["summary"]["tasks"] == 264
    size = guide.stat().st_size
    print(f"large course: build {seconds:.2f} s, guide {size} bytes")
    assert seconds < 120 and 500_000 < size < 16_000_000

    html = guide.read_text(encoding="utf-8")
    assert html.count('<article class="task"') == 264
    assert html.count('class="code-wrap"') >= 36 and html.count('class="table-wrap"') >= 36
    assert 'aria-label="Code: python"' in html and 'aria-label="Table 1"' in html
    # The table regions are numbered in page order, so no two share a label
    tables = re.findall(r'class="table-wrap" tabindex="0" role="region" aria-label="(Table \d+)"', html)
    assert tables == [f"Table {i}" for i in range(1, len(tables) + 1)]

    proc = run_cli("validate_study.py", "--html", str(guide), "--report", str(folder / "html.json"))
    assert proc.returncode == 0, proc.stdout + proc.stderr
    checked = report(folder / "html.json")
    assert checked["ok"] and checked["errors"] == [] and checked["warnings"] == []


def test_smaller_variants_are_valid(tmp_path):
    course = tmp_path / "small.json"
    assert make(course, "--modules", "2", "--sections", "1", "--applications", "1").returncode == 0
    proc = run_cli("validate_study.py", "--content", str(course), "--report", str(tmp_path / "r.json"))
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert report(tmp_path / "r.json")["warnings"] == []


@pytest.mark.parametrize("args", [["--modules", "0"], ["--modules", "51"], ["--sections", "4", "--applications", "3"],
                                  ["--sections", "13"]])
def test_bad_options_are_usage_errors(tmp_path, args):
    proc = make(tmp_path / "x.json", *args)
    assert proc.returncode == 2
    assert not (tmp_path / "x.json").exists()
