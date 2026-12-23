#!/usr/bin/env python3
"""Pack the study/ folder into dist/study-skill.zip, the file that people upload to Claude.

    python3 tools/package_skill.py            check the skill and write the ZIP
    python3 tools/package_skill.py --check    exit 1 when the skill has a fault or the ZIP is out of date

The checks follow the Agent Skills format (https://agentskills.io/specification): the name and the description, the
length of SKILL.md, and that every file the instructions name exists.
"""
from __future__ import annotations

import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "study"
ZIP = ROOT / "dist" / "study-skill.zip"
DATE = (1980, 1, 1, 0, 0, 0)  # a fixed date: the same files always give the same ZIP
LISTING = "study/README.md"  # the plugin's page in Claude's directory, which the skill itself does not need
FILE_NAME = re.compile(r"(?<![\w./-])(?:references|assets|scripts)/[\w./-]*\w")


def skill_files() -> dict[str, bytes]:
    """Every file of the skill by its path in the ZIP, without caches, hidden files and the plugin's own files."""
    files = {}
    for path in sorted(SKILL.rglob("*")):
        name = path.relative_to(ROOT)
        hidden = any(p.startswith(".") or p == "__pycache__" for p in name.parts)
        if path.is_file() and not hidden and name.as_posix() != LISTING:
            files[name.as_posix()] = path.read_bytes()
    return files


def faults(files: dict[str, bytes]) -> list[str]:
    main = files["study/SKILL.md"].decode("utf-8")
    head = re.match(r"---\n(.*?)\n---\n", main, re.S)
    if not head:
        return ["SKILL.md does not start with frontmatter"]
    fields = dict(line.split(": ", 1) for line in head.group(1).splitlines())
    description = fields.get("description", "")
    found = []
    if fields.get("name") != SKILL.name:
        found.append(f"the name must be the folder name, {SKILL.name}")
    if not 1 <= len(description) <= 1024 or "<" in description:
        found.append("the description must have 1 to 1024 characters and no tags")
    if len(main.splitlines()) > 500:
        found.append("SKILL.md is longer than 500 lines")
    for name in files:
        if name == "study/SKILL.md" or name.startswith("study/references/"):
            for target in sorted(set(FILE_NAME.findall(files[name].decode("utf-8")))):
                if not (SKILL / target).exists():
                    found.append(f"{name} names {target}, which does not exist")
    return found


def zip_is_current(files: dict[str, bytes]) -> bool:
    if not ZIP.is_file():
        return False
    with zipfile.ZipFile(ZIP) as archive:
        return {name: archive.read(name) for name in archive.namelist()} == files


def write_zip(files: dict[str, bytes]) -> None:
    ZIP.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(ZIP, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for name, data in files.items():
            info = zipfile.ZipInfo(name, DATE)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3  # Unix, on every machine
            info.external_attr = 0o100644 << 16
            archive.writestr(info, data)


def main(argv: list[str]) -> int:
    files = skill_files()
    found = faults(files)
    if not found and not zip_is_current(files):
        if "--check" in argv:
            found.append("dist/study-skill.zip is out of date: run python3 tools/package_skill.py")
        else:
            write_zip(files)
    for fault in found:
        print("fault:", fault)
    if not found:
        print(f"dist/study-skill.zip holds the current skill: {len(files)} files, {ZIP.stat().st_size // 1024} kB")
    return int(bool(found))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
