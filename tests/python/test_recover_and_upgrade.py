"""scripts/recover_course.py gets the course back from a built guide, scripts/upgrade_course.py updates an old one."""
from __future__ import annotations

import copy
import json

import pytest

from conftest import ASSETS, EPOCH, FIXTURES, load_fixture, run_cli

EPOCH_ENV = {"SOURCE_DATE_EPOCH": EPOCH}


def build(source, output, assets) -> dict:
    report = output.with_suffix(".report.json")
    proc = run_cli("build_study.py", "--input", str(source), "--output", str(output), "--assets-dir", str(assets),
                   "--report", str(report), env=EPOCH_ENV)
    assert proc.returncode == 0, proc.stderr
    return json.loads(report.read_text(encoding="utf-8"))["summary"]


def without_paths(course: dict) -> dict:
    course = copy.deepcopy(course)
    for asset in course["assets"]:
        del asset["path"]
    return course


@pytest.mark.parametrize("name", ["exam-en", "slice-sv", "project-en"])
def test_a_built_guide_gives_its_course_and_images_back(tmp_path, name):
    guide = tmp_path / "guide.html"
    summary = build(FIXTURES / f"{name}.json", guide, ASSETS)
    work = tmp_path / "work"
    proc = run_cli("recover_course.py", str(guide), str(work))
    assert proc.returncode == 0, proc.stderr
    course = json.loads((work / "course.json").read_text(encoding="utf-8"))
    original = load_fixture(name)
    assert without_paths(course) == without_paths(original)
    paths = {a["id"]: a["path"] for a in original["assets"]}
    for asset in course["assets"]:
        assert (work / "figures" / asset["path"]).read_bytes() == (ASSETS / paths[asset["id"]]).read_bytes()
    rebuilt = build(work / "course.json", tmp_path / "again.html", work / "figures")
    assert rebuilt["content_hash"] == summary["content_hash"]


def test_recovering_from_something_else_is_refused(tmp_path):
    page = tmp_path / "page.html"
    page.write_text("<!DOCTYPE html><title>Not a guide</title>", encoding="utf-8")
    proc = run_cli("recover_course.py", str(page), str(tmp_path / "work"))
    assert proc.returncode == 2 and "no embedded course" in proc.stderr
    assert run_cli("recover_course.py", str(tmp_path / "missing.html"), str(tmp_path / "work")).returncode == 4


def old_course() -> dict:
    """The exam fixture as an older version of the skill wrote it."""
    course = load_fixture("exam-en")
    course["review_plan"] = {"instructions_md": "Review.", "sessions": [{"id": "rev-1", "task_ids": ["task-old"]}]}
    course["modules"][0]["recovery_task_ids"] = ["task-old"]
    course["modules"][0]["teach_back_items"][0]["checklist"] = ["Names the two quantities"]
    old = copy.deepcopy(next(t for t in course["tasks"] if t["id"] == "task-ohm-mc1"))
    old.update(id="task-old", role="recovery")
    course["tasks"].append(old)
    for task in course["tasks"]:
        task["recovery_task_ids"] = ["task-old"] if task["id"] == "task-ohm-mc1" else []
    course["ui_labels"] = {"app_name": "Study guide", "gone": "A label that no longer exists"}
    return course


def test_an_old_course_is_brought_up_to_date(tmp_path):
    source, target = tmp_path / "old.json", tmp_path / "new.json"
    source.write_text(json.dumps(old_course()), encoding="utf-8")
    assert run_cli("validate_study.py", "--content", str(source)).returncode == 1
    proc = run_cli("upgrade_course.py", "--input", str(source), "--output", str(target))
    assert proc.returncode == 0, proc.stderr
    for note in ("removed review_plan", "removed 1 teach-back checklists", "task-old", "current en baseline"):
        assert note in proc.stdout
    assert json.loads(target.read_text(encoding="utf-8")) == load_fixture("exam-en")


def test_labels_of_another_language_are_kept_and_the_gaps_are_named(tmp_path):
    course = load_fixture("exam-en")
    course["metadata"]["language"] = "de"
    labels = course["ui_labels"]
    labels["overview"], labels["gone"] = "Überblick", "Alt"
    del labels["contents"]
    source, target = tmp_path / "old.json", tmp_path / "new.json"
    source.write_text(json.dumps(course), encoding="utf-8")
    proc = run_cli("upgrade_course.py", "--input", str(source), "--output", str(target))
    assert proc.returncode == 0, proc.stderr
    new = json.loads(target.read_text(encoding="utf-8"))["ui_labels"]
    assert new["overview"] == "Überblick" and new["contents"] == "Contents" and "gone" not in new
    assert "translate these new ui_labels (English text inserted): contents" in proc.stdout
    assert "removed ui_labels that no longer exist: gone" in proc.stdout
