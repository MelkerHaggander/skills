"""assemble_course.py: base file plus part files, baseline labels and validation."""
from __future__ import annotations

import json

import pytest

from conftest import ASSETS, EPOCH, FIXTURES, load_fixture, run_cli, write_course
from studykit import package


def split_exam(tmp_path):
    """exam-en split into a base file and two part files whose items, appended in order, give the fixture back."""
    course = load_fixture("exam-en")
    tasks, assessments = course["tasks"], course["assessments"]
    base = dict(course, objectives=course["objectives"][:3], modules=course["modules"][:1], tasks=tasks[:7],
                assessments=assessments[:1])
    part1 = {"objectives": course["objectives"][3:], "modules": course["modules"][1:], "tasks": tasks[7:15],
             "assessments": assessments[1:2]}
    part2 = {"tasks": tasks[15:], "assessments": assessments[2:]}
    return (write_course(tmp_path, base, "base.json"), write_course(tmp_path, part1, "part-networks.json"),
            write_course(tmp_path, part2, "part-final.json"))


def test_parts_are_appended_in_order(tmp_path):
    base, p1, p2 = split_exam(tmp_path)
    out = tmp_path / "course.json"
    report = tmp_path / "r.json"
    proc = run_cli("assemble_course.py", "--base", str(base), "--part", str(p1), "--part", str(p2),
                   "--output", str(out), "--report", str(report))
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout == f"OK wrote {out} (course_id dc-circuits-exam, 2 modules, 17 tasks; valid)\n"
    assert json.loads(out.read_text(encoding="utf-8")) == load_fixture("exam-en")
    rep = json.loads(report.read_text(encoding="utf-8"))
    assert rep["tool"] == "assemble_course" and rep["mode"] == "assemble" and rep["ok"] is True
    assert rep["input"] == str(base) and rep["output"] == str(out)
    # the assembled file builds to the same content hash as the original
    built = run_cli("build_study.py", "--input", str(out), "--output", str(tmp_path / "a.html"), "--assets-dir",
                    str(ASSETS), env={"SOURCE_DATE_EPOCH": EPOCH})
    original = run_cli("build_study.py", "--input", str(FIXTURES / "exam-en.json"), "--output",
                       str(tmp_path / "b.html"), "--assets-dir", str(ASSETS), env={"SOURCE_DATE_EPOCH": EPOCH})
    assert built.returncode == original.returncode == 0
    assert (tmp_path / "a.html").read_bytes() == (tmp_path / "b.html").read_bytes()


def test_assembled_course_without_assets_reports_its_hash(tmp_path):
    report = tmp_path / "r.json"
    proc = run_cli("assemble_course.py", "--base", str(FIXTURES / "project-en.json"), "--output",
                   str(tmp_path / "c.json"), "--report", str(report))
    assert proc.returncode == 0
    rep = json.loads(report.read_text(encoding="utf-8"))
    assert len(rep["summary"]["content_hash"]) == 64


def test_baseline_labels_are_inserted(tmp_path):
    course = load_fixture("slice-sv")
    del course["ui_labels"]
    base = write_course(tmp_path, course, "base.json")
    out = tmp_path / "course.json"
    proc = run_cli("assemble_course.py", "--base", str(base), "--labels", "sv", "--output", str(out))
    assert proc.returncode == 0, proc.stderr
    assert proc.stderr == ""
    assert json.loads(out.read_text(encoding="utf-8"))["ui_labels"] == package.baseline_labels("sv")


def test_labels_for_another_language_warn(tmp_path):
    out = tmp_path / "course.json"
    proc = run_cli("assemble_course.py", "--base", str(FIXTURES / "slice-sv.json"), "--labels", "en",
                   "--output", str(out))
    assert proc.returncode == 0
    assert "warning assemble.labels_language at /ui_labels [ohms-lag-sv]" in proc.stderr
    # one cause, one warning: the semantic check on the same labels is not repeated by assemble_course.py
    assert "semantic.labels_language" not in proc.stderr
    assert proc.stdout == f"OK wrote {out} (course_id ohms-lag-sv, 1 module, 4 tasks; valid)\n"
    assert json.loads(out.read_text(encoding="utf-8"))["ui_labels"] == package.baseline_labels("en")
    # validating the written file later reports the label language through the semantic check
    proc = run_cli("validate_study.py", "--content", str(out))
    assert proc.returncode == 0
    assert "warning semantic.labels_language at /ui_labels [ohms-lag-sv]" in proc.stderr


@pytest.mark.parametrize("language, code", [("sv", 0), ("sv-FI", 0), ("de", 1)])
def test_labels_may_be_left_out_only_in_a_language_with_a_baseline(tmp_path, language, code):
    course = load_fixture("slice-sv")
    del course["ui_labels"]
    course["metadata"]["language"] = language
    base = write_course(tmp_path, course, "base.json")
    proc = run_cli("assemble_course.py", "--base", str(base), "--output", str(tmp_path / "course.json"))
    assert proc.returncode == code, proc.stderr
    assert ("error schema.required at /ui_labels" in proc.stderr) is (code == 1)


def test_part_with_a_base_only_key_is_rejected_and_nothing_is_written(tmp_path):
    base, p1, _ = split_exam(tmp_path)
    bad = write_course(tmp_path, {"metadata": {"title": "x"}, "tasks": []}, "bad-part.json")
    out = tmp_path / "course.json"
    proc = run_cli("assemble_course.py", "--base", str(base), "--part", str(p1), "--part", str(bad),
                   "--output", str(out))
    assert proc.returncode == 1
    assert "error assemble.part_key at /metadata" in proc.stderr and "bad-part.json" in proc.stderr
    assert not out.exists()


def test_part_value_must_be_an_array(tmp_path):
    base, _, _ = split_exam(tmp_path)
    bad = write_course(tmp_path, {"tasks": {"id": "task-x"}}, "bad-part.json")
    proc = run_cli("assemble_course.py", "--base", str(base), "--part", str(bad), "--output",
                   str(tmp_path / "course.json"))
    assert proc.returncode == 1
    assert "error assemble.part_type at /tasks" in proc.stderr


def test_errors_in_part_items_name_their_origin(tmp_path):
    base, p1, p2 = split_exam(tmp_path)
    part = json.loads(p1.read_text(encoding="utf-8"))
    part["tasks"][2]["kind"] = "essay"  # task-parallel-mc, merged at /tasks/9
    p1.write_text(json.dumps(part), encoding="utf-8")
    out = tmp_path / "course.json"
    proc = run_cli("assemble_course.py", "--base", str(base), "--part", str(p1), "--part", str(p2),
                   "--output", str(out))
    assert proc.returncode == 1
    line = next(x for x in proc.stderr.splitlines() if "/tasks/9/kind" in x)
    assert line.startswith("error schema.enum at /tasks/9/kind [task-parallel-mc]: ")
    assert line.endswith(f"(from {p1} tasks[2])")
    assert out.is_file()  # the merged file is written so that it can be inspected and repaired


def test_invalid_json_in_a_part_is_reported_with_its_file(tmp_path):
    base, _, _ = split_exam(tmp_path)
    bad = tmp_path / "broken.json"
    bad.write_text('{"tasks": [1, 2,]}', encoding="utf-8")
    proc = run_cli("assemble_course.py", "--base", str(base), "--part", str(bad), "--output",
                   str(tmp_path / "course.json"))
    assert proc.returncode == 1
    assert "error json.syntax" in proc.stderr and str(bad) in proc.stderr


def test_missing_part_file_is_an_io_error(tmp_path):
    base, _, _ = split_exam(tmp_path)
    proc = run_cli("assemble_course.py", "--base", str(base), "--part", str(tmp_path / "nope.json"), "--output",
                   str(tmp_path / "course.json"))
    assert proc.returncode == 4
    assert "error io.read_failed" in proc.stderr
