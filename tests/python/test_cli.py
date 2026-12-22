"""Command-line contract: exit codes 0 to 4, console output and the JSON report."""
from __future__ import annotations

import json
import re

import pytest

from conftest import ASSETS, EPOCH, FIXTURES, INVALID, find, load_fixture, run_cli, write_course

REPORT_KEYS = {"tool", "tool_version", "mode", "ok", "input", "output", "error_count", "warning_count", "errors",
               "warnings", "summary"}
SUMMARY_KEYS = {"course_id", "content_hash", "modules", "tasks"}
ISSUE_KEYS = {"code", "object_id", "field_path", "message"}


def read_report(path) -> dict:
    rep = json.loads(path.read_text(encoding="utf-8"))
    assert set(rep) == REPORT_KEYS
    assert isinstance(rep["tool"], str) and rep["tool_version"] == "1.0.0"
    assert isinstance(rep["ok"], bool)
    assert rep["error_count"] == len(rep["errors"]) and rep["warning_count"] == len(rep["warnings"])
    assert SUMMARY_KEYS <= set(rep["summary"])
    for item in rep["errors"] + rep["warnings"]:
        assert set(item) == ISSUE_KEYS
        assert isinstance(item["message"], str) and item["message"]
        assert item["field_path"] == "" or item["field_path"].startswith("/")
    return rep


# ------------------------------------------------------------------ exit 0

def test_build_success(tmp_path):
    out = tmp_path / "guide.html"
    report = tmp_path / "report.json"
    proc = run_cli("build_study.py", "--input", str(FIXTURES / "exam-en.json"), "--output", str(out),
                   "--assets-dir", str(ASSETS), "--report", str(report), env={"SOURCE_DATE_EPOCH": EPOCH})
    assert proc.returncode == 0, proc.stderr
    lines = proc.stdout.splitlines()
    assert len(lines) == 1 and lines[0].startswith(f"OK wrote {out} (")
    assert proc.stderr == ""
    rep = read_report(report)
    assert rep["tool"] == "build_study" and rep["mode"] == "build" and rep["ok"] is True
    assert rep["input"] == str(FIXTURES / "exam-en.json") and rep["output"] == str(out)
    assert rep["errors"] == [] and rep["warnings"] == []
    assert rep["summary"] == {"course_id": "dc-circuits-exam", "content_hash": rep["summary"]["content_hash"],
                              "modules": 2, "tasks": 17}
    assert re.fullmatch(r"[0-9a-f]{64}", rep["summary"]["content_hash"])
    assert rep["summary"]["content_hash"] in lines[0]


def test_validate_content_success(tmp_path):
    report = tmp_path / "r.json"
    proc = run_cli("validate_study.py", "--content", str(FIXTURES / "slice-sv.json"), "--report", str(report))
    assert proc.returncode == 0
    assert proc.stdout == f"OK {FIXTURES / 'slice-sv.json'} is valid (course_id ohms-lag-sv, 1 module, 4 tasks)\n"
    rep = read_report(report)
    assert rep["mode"] == "content" and rep["output"] is None and rep["summary"]["course_id"] == "ohms-lag-sv"
    assert rep["summary"]["content_hash"]  # no assets in this course, so the hash is known


def test_validate_content_without_assets_dir_warns(tmp_path):
    report = tmp_path / "r.json"
    proc = run_cli("validate_study.py", "--content", str(FIXTURES / "exam-en.json"), "--report", str(report))
    assert proc.returncode == 0
    assert proc.stdout.startswith("OK ")
    assert "warning asset.not_checked" in proc.stderr
    rep = read_report(report)
    assert [w["code"] for w in rep["warnings"]] == ["asset.not_checked"]
    assert rep["summary"]["content_hash"] is None  # it depends on the asset bytes, which were not read


def test_validate_html_success(tmp_path, built):
    report = tmp_path / "r.json"
    proc = run_cli("validate_study.py", "--html", str(built["exam-en"]), "--report", str(report))
    assert proc.returncode == 0, proc.stderr
    assert "passed the static checks" in proc.stdout and "JavaScript behavior is not exercised" in proc.stdout
    rep = read_report(report)
    assert rep["mode"] == "html" and rep["summary"]["course_id"] == "dc-circuits-exam"
    assert "note" in rep["summary"]


# ------------------------------------------------------------------ exit 1

def test_validation_failure_lines_and_report(tmp_path):
    report = tmp_path / "r.json"
    proc = run_cli("validate_study.py", "--content", str(INVALID / "module-cycle.json"), "--report", str(report))
    assert proc.returncode == 1
    assert proc.stdout == ""
    lines = proc.stderr.splitlines()
    assert lines[0].startswith("error semantic.prerequisite_cycle at /modules/0/prerequisite_module_ids/0 [mod-ohm]: ")
    assert lines[-1] == "FAILED: 1 error(s), 1 warning(s)"
    rep = read_report(report)
    assert rep["ok"] is False and rep["error_count"] == 1
    assert rep["errors"][0] == {"code": "semantic.prerequisite_cycle", "object_id": "mod-ohm",
                                "field_path": "/modules/0/prerequisite_module_ids/0",
                                "message": rep["errors"][0]["message"]}


def test_console_shows_at_most_50_issues(tmp_path):
    course = load_fixture("exam-en")
    for task in course["tasks"]:
        task["theory_section_ids"] = [f"th-missing-{k}" for k in range(5)]
    src = write_course(tmp_path, course)
    report = tmp_path / "r.json"
    proc = run_cli("validate_study.py", "--content", str(src), "--report", str(report))
    assert proc.returncode == 1
    lines = proc.stderr.splitlines()
    rep = read_report(report)
    assert rep["error_count"] >= 80
    assert len(lines) == 51
    hidden = rep["error_count"] + rep["warning_count"] - 50
    assert lines[-1] == f"FAILED: {rep['error_count']} error(s), {rep['warning_count']} warning(s); {hidden} more in " \
                        "the report (--report)"


def test_course_content_is_not_printed(tmp_path):
    secret = "Zebra-mnemonic-4711 is the private study hint"
    course = load_fixture("exam-en")
    find(course, "section", "th-power")["body_md"] += "\n\n" + secret
    find(course, "task", "task-ohm-mc1")["solution_md"] += " " + secret
    course["metadata"]["practice_mode"] = "quiz"  # one unrelated error
    src = write_course(tmp_path, course)
    proc = run_cli("validate_study.py", "--content", str(src))
    assert proc.returncode == 1
    assert "schema.enum" in proc.stderr
    assert "Zebra" not in proc.stderr + proc.stdout


@pytest.mark.parametrize("name", ["nan-value.json", "duplicate-key.json", "not-an-object.json", "bad-encoding.json"])
def test_json_errors_exit_1(name):
    proc = run_cli("validate_study.py", "--content", str(INVALID / name))
    assert proc.returncode == 1
    assert re.search(r"^error json\.[a-z_]+ at ", proc.stderr, re.M)


# ------------------------------------------------------------------ exit 2

@pytest.mark.parametrize("script, args, needle", [
    ("validate_study.py", (), "one of the arguments --content --html is required"),
    ("validate_study.py", ("--content", "a.json", "--html", "b.html"), "not allowed with argument"),
    ("validate_study.py", ("--html", "b.html", "--assets-dir", "x"), "--assets-dir is only used with --content"),
    ("validate_study.py", ("--content", "a.json", "--bogus"), "unrecognized arguments"),
    ("build_study.py", ("--input", "a.json"), "the following arguments are required: --output"),
    ("build_study.py", (), "the following arguments are required"),
    ("assemble_course.py", ("--base", "a.json", "--output", "b.json", "--labels", "de"), "invalid choice"),
])
def test_usage_errors_exit_2(script, args, needle, tmp_path):
    proc = run_cli(script, *args, cwd=tmp_path)
    assert proc.returncode == 2
    assert needle in proc.stderr and "usage error" in proc.stderr
    assert proc.stdout == "" and "Traceback" not in proc.stderr
    assert list(tmp_path.iterdir()) == []


def test_help_exits_0():
    proc = run_cli("build_study.py", "--help")
    assert proc.returncode == 0 and "--assets-dir" in proc.stdout


# ------------------------------------------------------------------ exit 3

def test_bad_source_date_epoch_exits_3(tmp_path):
    out = tmp_path / "guide.html"
    proc = run_cli("build_study.py", "--input", str(FIXTURES / "slice-sv.json"), "--output", str(out),
                   env={"SOURCE_DATE_EPOCH": "yesterday"})
    assert proc.returncode == 3
    assert "error env.source_date_epoch" in proc.stderr
    assert not out.exists()


# ------------------------------------------------------------------ exit 4

@pytest.mark.parametrize("args, code, needle", [
    (("validate_study.py", "--content", "{tmp}/nope.json"), "io.read_failed", "input file not found"),
    (("validate_study.py", "--content", "{tmp}"), "io.read_failed", "is a directory"),
    (("validate_study.py", "--html", "{tmp}/nope.html"), "io.read_failed", "input file not found"),
    (("build_study.py", "--input", "{tmp}/nope.json", "--output", "{tmp}/g.html"), "io.read_failed", "not found"),
    (("build_study.py", "--input", str(FIXTURES / "slice-sv.json"), "--output", "{tmp}/no/g.html"), "io.write_failed",
     "does not exist"),
    (("assemble_course.py", "--base", "{tmp}/nope.json", "--output", "{tmp}/c.json"), "io.read_failed", "not found"),
])
def test_io_errors_exit_4(args, code, needle, tmp_path):
    script, *rest = args
    rest = [a.replace("{tmp}", str(tmp_path)) for a in rest]
    proc = run_cli(script, *rest)
    assert proc.returncode == 4, proc.stderr
    assert f"error {code}" in proc.stderr and needle in proc.stderr


def test_report_write_failure_exits_4(tmp_path):
    out = tmp_path / "guide.html"
    proc = run_cli("build_study.py", "--input", str(FIXTURES / "slice-sv.json"), "--output", str(out),
                   "--report", str(tmp_path / "missing" / "r.json"))
    assert proc.returncode == 4
    assert "error io.write_failed" in proc.stderr


def test_report_is_written_for_io_errors(tmp_path):
    report = tmp_path / "r.json"
    proc = run_cli("validate_study.py", "--content", str(tmp_path / "nope.json"), "--report", str(report))
    assert proc.returncode == 4
    rep = read_report(report)
    assert rep["ok"] is False and [e["code"] for e in rep["errors"]] == ["io.read_failed"]


def test_issue_lines_have_the_documented_format():
    proc = run_cli("validate_study.py", "--content", str(INVALID / "exercises-with-assessments.json"))
    assert proc.returncode == 1
    lines = proc.stderr.splitlines()
    assert lines[-1].startswith("FAILED: ")
    for line in lines[:-1]:
        assert re.match(r"^(error|warning) [a-z]+\.[a-z_]+ at (\(document\)|/[^ ]*)( \[[^\]]+\])?: \S", line), line
