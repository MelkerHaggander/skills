"""The fixture courses: valid ones pass, every invalid case and hostile file is rejected with its own codes."""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest

from conftest import ASSETS, FIXTURES, HOSTILE, INVALID, REPO, VALID_FIXTURES, run_cli
from studykit.pipeline import validate_content

EXPECTED = json.loads((INVALID / "_expected.json").read_text(encoding="utf-8"))


def test_every_invalid_file_has_an_expectation():
    files = sorted(p.name for p in INVALID.glob("*.json") if p.name != "_expected.json")
    assert files == sorted(EXPECTED)
    assert len(files) >= 30


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_invalid_fixture_reports_exactly_the_expected_errors(name):
    spec = EXPECTED[name]
    result = validate_content(str(INVALID / name), str(ASSETS))
    assert {i.code for i in result.errors} == set(spec["errors"]), [i.line() for i in result.issues]
    assert (spec["base"] is None or spec["base"].removesuffix(".json") in VALID_FIXTURES) and spec["note"]


@pytest.mark.parametrize("name", ["missing-required-field.json", "module-cycle.json", "markdown-image.json",
                                  "nan-value.json"])
def test_invalid_fixture_fails_on_the_command_line(name):
    proc = run_cli("validate_study.py", "--content", str(INVALID / name), "--assets-dir", str(ASSETS))
    assert proc.returncode == 1
    for code in EXPECTED[name]["errors"]:
        assert f"error {code} at " in proc.stderr


@pytest.mark.parametrize("name", VALID_FIXTURES)
def test_valid_fixture_passes_with_assets(name):
    result = validate_content(str(FIXTURES / f"{name}.json"), str(ASSETS))
    assert result.issues == [], [i.line() for i in result.issues]


def test_hostile_assets_have_expectations():
    expected = json.loads((HOSTILE / "_expected.json").read_text(encoding="utf-8"))
    files = sorted(p.name for p in HOSTILE.iterdir() if p.name != "_expected.json")
    assert files == sorted(expected)
    covered = {spec["error"] for spec in expected.values()}
    assert covered == {"asset.svg_forbidden", "asset.svg_doctype", "asset.svg_invalid", "asset.mime_mismatch"}


FORBIDDEN_DASHES = re.compile("[" + chr(0x2013) + chr(0x2014) + "]")  # en dash and em dash


def text_files():
    """Every tracked text file of the repository except the vendored packages."""
    names = subprocess.run(["git", "-C", str(REPO), "ls-files"], capture_output=True, text=True, check=True).stdout
    return [REPO / n for n in names.splitlines() if "/_vendor/" not in n and Path(n).suffix in
            (".py", ".js", ".css", ".json", ".svg", ".txt", ".md", ".yml", "") and (REPO / n).is_file()]


def test_no_en_or_em_dashes():
    offenders = [str(p.relative_to(REPO)) for p in text_files()
                 if FORBIDDEN_DASHES.search(p.read_text(encoding="utf-8", errors="ignore"))]
    assert offenders == []


def test_swedish_fixture_uses_the_house_words():
    text = (FIXTURES / "slice-sv.json").read_text(encoding="utf-8")
    assert not re.search(r"\bska\b", text, re.IGNORECASE)
    assert not re.search(r"\bmejl", text, re.IGNORECASE)
