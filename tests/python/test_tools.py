"""The development tools: generated files, examples and dist/study-skill.zip are up to date, and faults are found."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import zipfile

import pytest

from conftest import REPO
from studykit import STUDYKIT_VERSION


def run(repo, tool, *args):
    return subprocess.run([sys.executable, str(repo / "tools" / tool), *args], capture_output=True, text=True, timeout=60)


@pytest.mark.parametrize("tool", ["sync_generated.py", "build_examples.py", "package_skill.py"])
def test_the_committed_files_are_up_to_date(tool):
    proc = run(REPO, tool, "--check")
    assert proc.returncode == 0, proc.stdout + proc.stderr


@pytest.fixture
def copy(tmp_path):
    """A copy of the skill and the tools to change freely."""
    for name in ("study", "tools"):
        shutil.copytree(REPO / name, tmp_path / name, ignore=shutil.ignore_patterns("__pycache__"))
    return tmp_path


def test_generated_files_follow_their_sources(copy):
    labels = copy / "study" / "assets" / "ui-labels.json"
    data = json.loads(labels.read_text(encoding="utf-8"))
    data["keys"]["new_label"] = []
    labels.write_text(json.dumps(data), encoding="utf-8")
    proc = run(copy, "sync_generated.py", "--check")
    assert proc.returncode == 1 and "content-schema.json is out of date" in proc.stdout
    assert run(copy, "sync_generated.py").returncode == 0
    assert '"new_label"' in (copy / "study" / "assets" / "content-schema.json").read_text(encoding="utf-8")
    assert run(copy, "sync_generated.py", "--check").returncode == 0


def test_the_zip_holds_the_skill_folder_without_caches(copy):
    (copy / "study" / "scripts" / "__pycache__").mkdir()
    (copy / "study" / "scripts" / "__pycache__" / "author.pyc").write_bytes(b"x")
    (copy / "study" / ".DS_Store").write_bytes(b"x")
    assert run(copy, "package_skill.py", "--check").returncode == 1, "no ZIP yet"
    assert run(copy, "package_skill.py").returncode == 0
    with zipfile.ZipFile(copy / "dist" / "study-skill.zip") as archive:
        names = archive.namelist()
    assert "study/SKILL.md" in names and all(n.startswith("study/") for n in names)
    assert not [n for n in names if "__pycache__" in n or ".DS_Store" in n]
    first = (copy / "dist" / "study-skill.zip").read_bytes()
    (copy / "dist" / "study-skill.zip").unlink()
    run(copy, "package_skill.py")
    assert (copy / "dist" / "study-skill.zip").read_bytes() == first, "the same files give the same ZIP"


def test_the_plugin_describes_the_same_skill():
    plugin = json.loads((REPO / "study" / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    assert f"name: {plugin['name']}\n" in (REPO / "study" / "SKILL.md").read_text(encoding="utf-8")
    assert plugin["version"] == STUDYKIT_VERSION
    with zipfile.ZipFile(REPO / "dist" / "study-skill.zip") as archive:
        names = archive.namelist()
    assert not [n for n in names if ".claude-plugin" in n or n == "study/README.md"], "the ZIP holds only the skill"


@pytest.mark.parametrize("old, new, fault", [
    ("name: study\n", "name: Study\n", "the name must be the folder name"),
    ("description: ", "description: " + "x" * 1024, "the description must have 1 to 1024 characters"),
    ("references/pedagogy.md", "references/teaching.md", "study/SKILL.md names references/teaching.md"),
])
def test_a_faulty_skill_is_not_packed(copy, old, new, fault):
    main = copy / "study" / "SKILL.md"
    main.write_text(main.read_text(encoding="utf-8").replace(old, new, 1), encoding="utf-8")
    proc = run(copy, "package_skill.py")
    assert proc.returncode == 1 and fault in proc.stdout
    assert not (copy / "dist").exists()
