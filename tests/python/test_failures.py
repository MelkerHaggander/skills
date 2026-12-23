"""Failure behavior.

A missing or wrong vendored dependency is an environment error (exit 3) with an
actionable message; invalid input never replaces an existing output; a failed
write (exit 4) leaves the old output intact and no temporary files behind.
"""
from __future__ import annotations

import errno
import importlib.util
import json
import os
import shutil

import pytest

from conftest import ASSETS, FIXTURES, INVALID, SCRIPTS, SKILL, run_cli

OLD = b"<!doctype html><title>previous guide</title>"


def copy_skill(tmp_path, *, drop=("_vendor",)):
    target = tmp_path / "skill"
    shutil.copytree(SKILL, target, ignore=shutil.ignore_patterns("__pycache__", *drop))
    return target


def load_cli(name: str):
    spec = importlib.util.spec_from_file_location(f"_cli_{name}", SCRIPTS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def cli_cases(tmp_path, built):
    out = tmp_path / "out"
    out.mkdir()
    return {
        "build": ("build_study.py", "--input", str(FIXTURES / "slice-sv.json"), "--output", str(out / "guide.html")),
        "content": ("validate_study.py", "--content", str(FIXTURES / "exam-en.json"), "--assets-dir", str(ASSETS)),
        "html": ("validate_study.py", "--html", str(built["slice-sv"])),
        "assemble": ("assemble_course.py", "--base", str(FIXTURES / "project-en.json"), "--output",
                     str(out / "course.json")),
    }


@pytest.mark.parametrize("case", ["build", "content", "html", "assemble"])
def test_missing_vendored_dependencies_exit_3(case, tmp_path, built):
    skill = copy_skill(tmp_path)
    assert not (skill / "scripts" / "_vendor").exists()
    script, *args = cli_cases(tmp_path, built)[case]
    report = tmp_path / "report.json"
    # -I -S: no user or system site-packages, so only the (missing) vendored copy could provide the packages
    proc = run_cli(str(skill / "scripts" / script), *args, "--report", str(report), python_flags=("-I", "-S"))
    assert proc.returncode == 3, proc.stderr
    assert proc.stdout == ""
    assert "error env.dependency_missing" in proc.stderr
    assert "scripts/_vendor" in proc.stderr and "pip install markdown-it-py==4.3.0 mdurl==0.1.2" in proc.stderr
    assert "Traceback" not in proc.stderr
    rep = json.loads(report.read_text(encoding="utf-8"))
    assert rep["ok"] is False and rep["error_count"] == 1 and rep["errors"][0]["code"] == "env.dependency_missing"
    assert not (tmp_path / "out" / "guide.html").exists() and not (tmp_path / "out" / "course.json").exists()


def test_one_missing_package_is_named(tmp_path):
    skill = copy_skill(tmp_path, drop=("markdown_it",))
    assert (skill / "scripts" / "_vendor" / "mdurl").is_dir()
    proc = run_cli(str(skill / "scripts" / "validate_study.py"), "--content", str(FIXTURES / "slice-sv.json"),
                   python_flags=("-I", "-S"))
    assert proc.returncode == 3
    assert "markdown-it-py 4.3.0 cannot be imported" in proc.stderr


def test_wrong_vendored_version_exits_3(tmp_path):
    skill = copy_skill(tmp_path, drop=())
    init = skill / "scripts" / "_vendor" / "markdown_it" / "__init__.py"
    init.write_text(init.read_text(encoding="utf-8").replace('__version__ = "4.3.0"', '__version__ = "3.0.0"'),
                    encoding="utf-8")
    out = tmp_path / "guide.html"
    out.write_bytes(OLD)
    proc = run_cli(str(skill / "scripts" / "build_study.py"), "--input", str(FIXTURES / "slice-sv.json"),
                   "--output", str(out), python_flags=("-I", "-S"))
    assert proc.returncode == 3
    assert "error env.dependency_version" in proc.stderr and "3.0.0" in proc.stderr
    assert out.read_bytes() == OLD


def test_complete_copy_with_vendor_works_isolated(tmp_path):
    """The vendored packages are enough: no site-packages needed."""
    skill = copy_skill(tmp_path, drop=())
    out = tmp_path / "guide.html"
    proc = run_cli(str(skill / "scripts" / "build_study.py"), "--input", str(FIXTURES / "exam-en.json"),
                   "--output", str(out), "--assets-dir", str(ASSETS), python_flags=("-I", "-S"),
                   env={"SOURCE_DATE_EPOCH": "1767225600"})
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.startswith("OK wrote ") and out.is_file()


@pytest.mark.parametrize("name", ["duplicate-key.json", "syntax-error.json", "bad-encoding.json",
                                  "module-cycle.json", "markdown-javascript-link.json", "missing-required-field.json"])
def test_invalid_input_never_replaces_existing_output(name, tmp_path):
    out = tmp_path / "guide.html"
    out.write_bytes(OLD)
    proc = run_cli("build_study.py", "--input", str(INVALID / name), "--output", str(out), "--assets-dir", str(ASSETS))
    assert proc.returncode == 1, proc.stderr
    assert proc.stdout == ""
    assert out.read_bytes() == OLD
    assert sorted(p.name for p in tmp_path.iterdir()) == ["guide.html"]


def test_invalid_input_creates_no_output(tmp_path):
    out = tmp_path / "guide.html"
    proc = run_cli("build_study.py", "--input", str(INVALID / "module-cycle.json"), "--output", str(out))
    assert proc.returncode == 1
    assert list(tmp_path.iterdir()) == []


def test_missing_asset_never_replaces_existing_output(tmp_path):
    out = tmp_path / "guide.html"
    out.write_bytes(OLD)
    proc = run_cli("build_study.py", "--input", str(FIXTURES / "exam-en.json"), "--output", str(out),
                   "--assets-dir", str(tmp_path))
    assert proc.returncode == 1
    assert "error asset.not_found" in proc.stderr
    assert out.read_bytes() == OLD


@pytest.mark.parametrize("failing", ["replace", "fsync"])
def test_failed_write_leaves_old_output_intact(failing, tmp_path, monkeypatch, capsys):
    out = tmp_path / "guide.html"
    out.write_bytes(OLD)
    report = tmp_path / "report.json"

    def boom(*args, **kwargs):
        raise OSError(errno.ENOSPC, "No space left on device")

    real_fsync = os.fsync
    if failing == "replace":
        real_replace = os.replace

        def fake_replace(src, dst, *a, **kw):
            if os.fspath(dst) == str(out):
                boom()
            return real_replace(src, dst, *a, **kw)

        monkeypatch.setattr(os, "replace", fake_replace)
    else:
        calls = {"n": 0}

        def fake_fsync(fd):
            calls["n"] += 1
            if calls["n"] == 1:  # the first fsync is the guide's temporary file
                boom()
            return real_fsync(fd)

        monkeypatch.setattr(os, "fsync", fake_fsync)
    code = load_cli("build_study").main(["--input", str(FIXTURES / "slice-sv.json"), "--output", str(out),
                                         "--report", str(report)])
    captured = capsys.readouterr()
    assert code == 4
    assert captured.out == ""
    assert "error io.write_failed" in captured.err and "No space left on device" in captured.err
    assert "was not changed" in captured.err
    assert out.read_bytes() == OLD
    assert sorted(p.name for p in tmp_path.iterdir()) == ["guide.html", "report.json"]  # no temporary files
    rep = json.loads(report.read_text(encoding="utf-8"))
    assert rep["ok"] is False and [e["code"] for e in rep["errors"]] == ["io.write_failed"] and rep["output"] is None


def test_existing_output_keeps_its_permissions(tmp_path, monkeypatch):
    monkeypatch.setenv("SOURCE_DATE_EPOCH", "1767225600")
    out = tmp_path / "guide.html"
    out.write_bytes(OLD)
    os.chmod(out, 0o640)
    code = load_cli("build_study").main(["--input", str(FIXTURES / "slice-sv.json"), "--output", str(out)])
    assert code == 0
    assert out.read_bytes() != OLD and (os.stat(out).st_mode & 0o777) == 0o640


def test_output_directory_missing_is_an_io_error(tmp_path):
    out = tmp_path / "missing" / "guide.html"
    proc = run_cli("build_study.py", "--input", str(FIXTURES / "slice-sv.json"), "--output", str(out))
    assert proc.returncode == 4
    assert "error io.write_failed" in proc.stderr and "does not exist" in proc.stderr
    assert not out.parent.exists()


def test_output_that_is_a_directory_is_an_io_error(tmp_path):
    proc = run_cli("build_study.py", "--input", str(FIXTURES / "slice-sv.json"), "--output", str(tmp_path))
    assert proc.returncode == 4
    assert "error io.write_failed" in proc.stderr and "is a directory" in proc.stderr


def test_unexpected_exception_is_reported_without_traceback(tmp_path, monkeypatch, capsys):
    from studykit import pipeline

    def explode(*args, **kwargs):
        raise RuntimeError("simulated defect")

    monkeypatch.setattr(pipeline, "build", explode)
    out = tmp_path / "guide.html"
    out.write_bytes(OLD)
    code = load_cli("build_study").main(["--input", str(FIXTURES / "slice-sv.json"), "--output", str(out)])
    err = capsys.readouterr().err
    assert code == 3
    assert "error env.internal_error" in err and "simulated defect" in err and "Traceback" not in err
    assert out.read_bytes() == OLD


# ----------------------------------------------------------------- broken skill package (exit 3)

def _break_template_token(skill):
    t = skill / "assets" / "study-template.html"
    t.write_text(t.read_text(encoding="utf-8").replace("{{study:toc}}", "{{study:tocx}}", 1), encoding="utf-8")


def _drop_template(skill):
    (skill / "assets" / "study-template.html").unlink()


def _corrupt_schema(skill):
    (skill / "assets" / "content-schema.json").write_text("{ not json", encoding="utf-8")


def _unsupported_schema_keyword(skill):
    path = skill / "assets" / "content-schema.json"
    schema = json.loads(path.read_text(encoding="utf-8"))
    schema["dependentSchemas"] = {"x": {"required": ["y"]}}
    path.write_text(json.dumps(schema), encoding="utf-8")


def _script_end_in_app(skill):
    t = skill / "assets" / "study-template.html"
    t.write_text(t.read_text(encoding="utf-8").replace("'use strict';", "'use strict'; // </script>", 1), encoding="utf-8")


def _second_script_after_app(skill):
    t = skill / "assets" / "study-template.html"
    t.write_text(t.read_text(encoding="utf-8").replace("</body>", "<script>void 0;</script>\n</body>", 1), encoding="utf-8")


def _label_registry_version(skill):
    path = skill / "assets" / "ui-labels.json"
    reg = json.loads(path.read_text(encoding="utf-8"))
    reg["template_version"] = "0.9.0"
    path.write_text(json.dumps(reg), encoding="utf-8")


@pytest.mark.parametrize("damage, code", [
    (_break_template_token, "env.template"),
    (_drop_template, "env.package_file_missing"),
    (_corrupt_schema, "env.package_file_invalid"),
    (_unsupported_schema_keyword, "env.package_file_invalid"),
    (_script_end_in_app, "env.package_file_invalid"),
    (_second_script_after_app, "env.package_file_invalid"),
    (_label_registry_version, "env.package_file_invalid"),
], ids=lambda v: v.__name__.lstrip("_") if callable(v) else v)
def test_broken_package_files_exit_3_and_keep_the_output(damage, code, tmp_path):
    skill = copy_skill(tmp_path, drop=())
    damage(skill)
    out = tmp_path / "guide.html"
    out.write_bytes(OLD)
    proc = run_cli(str(skill / "scripts" / "build_study.py"), "--input", str(FIXTURES / "slice-sv.json"),
                   "--output", str(out), python_flags=("-I", "-S"))
    assert proc.returncode == 3, proc.stderr
    assert f"error {code}" in proc.stderr and "Traceback" not in proc.stderr
    assert out.read_bytes() == OLD


def test_old_python_is_an_environment_error(monkeypatch):
    import sys

    from studykit import deps
    from studykit.issues import ToolError

    monkeypatch.setattr(deps, "_checked", None)
    monkeypatch.setattr(sys, "version_info", (3, 9, 18, "final", 0))
    with pytest.raises(ToolError) as info:
        deps.ensure_dependencies()
    assert info.value.exit_code == 3
    assert [i.code for i in info.value.issues] == ["env.python_version"]
    assert "3.10" in info.value.issues[0].message and "3.9.18" in info.value.issues[0].message
