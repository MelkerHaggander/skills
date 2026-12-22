#!/usr/bin/env python3
"""Update the two parts of the skill that are generated from other files.

    python3 tools/sync_generated.py            write them
    python3 tools/sync_generated.py --check    exit 1 when one of them is out of date

- study/references/error-codes.md comes from study/scripts/studykit/codes.py.
- The label names in study/assets/content-schema.json come from study/assets/ui-labels.json.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent / "study"
CODES = SKILL / "references" / "error-codes.md"
SCHEMA = SKILL / "assets" / "content-schema.json"
LABELS = SKILL / "assets" / "ui-labels.json"
WIDTH = 110

INTRO = """\
# Error and warning codes

`scripts/validate_study.py`, `scripts/build_study.py` and `scripts/assemble_course.py` report each problem with four
fields:

- `code` names the rule that failed, as a family and a rule name (`semantic.broken_reference`).
- `field_path` is a JSON Pointer to the value in the input file: `/tasks/3/kind` is the `kind` of the fourth task, `""`
  is the whole file, and `--html` checks point into the guide's embedded course (`/course/...`) or use an `html:`
  locator.
- `object_id` is the ID of the nearest enclosing course object (the `course_id` at the top level), or null.
- `message` says what is wrong and how to fix it.

Errors block the build and make validation fail; warnings never block, but each one deserves a look. Repair `json.*`
first, then `schema.*`, then the rest: while earlier errors remain, some later checks are skipped (`semantic.skipped`,
`validation.incomplete`). The tables below list every code by family with its severity, its meaning and the repair.
"""


def error_codes() -> str:
    sys.path.insert(0, str(SKILL / "scripts"))
    sys.dont_write_bytecode = True
    from studykit import codes

    errors = sum(severity == codes.ERROR for severity, _, _ in codes.CODES.values())
    counts = f"{len(codes.CODES)} codes: {errors} errors and {len(codes.CODES) - errors} warnings."
    return f"{INTRO}\n{counts}\n\n{codes.markdown_table()}"


def content_schema() -> str:
    names = list(json.loads(LABELS.read_text(encoding="utf-8"))["keys"])
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    schema["$defs"]["UiLabels"].update(required=names, propertyNames={"enum": names})
    return layout(schema) + "\n"


def layout(value, indent: int = 0) -> str:
    """JSON with short objects and lists on one line and lists of strings wrapped like text."""
    def inline(v):
        return json.dumps(v, ensure_ascii=False)

    if not isinstance(value, (dict, list)) or not value:
        return inline(value)
    if isinstance(value, dict):
        parts = [f"{inline(k)}: {inline(v)}" for k, v in value.items()]
        one, brackets = "{ " + ", ".join(parts) + " }", "{}"
    else:
        one, brackets = inline(value), "[]"
    if len(one) + indent <= WIDTH:
        return one
    if isinstance(value, dict):
        parts = [f"{inline(k)}: {layout(v, indent + 2)}" for k, v in value.items()]
    elif all(isinstance(v, str) for v in value):
        parts = [""]
        for word in map(inline, value):
            longer = f"{parts[-1]}, {word}" if parts[-1] else word
            if parts[-1] and len(longer) + indent + 2 > WIDTH:
                parts.append(word)
            else:
                parts[-1] = longer
    else:
        parts = [layout(v, indent + 2) for v in value]
    pad = " " * (indent + 2)
    return brackets[0] + "\n" + ",\n".join(pad + p for p in parts) + "\n" + " " * indent + brackets[1]


def main(argv: list[str]) -> int:
    stale = 0
    for path, content in ((CODES, error_codes()), (SCHEMA, content_schema())):
        name = path.relative_to(SKILL.parent)
        if path.is_file() and path.read_text(encoding="utf-8") == content:
            print(f"{name} is up to date")
        elif "--check" in argv:
            print(f"{name} is out of date: run python3 tools/sync_generated.py")
            stale = 1
        else:
            path.write_text(content, encoding="utf-8", newline="\n")
            print(f"wrote {name}")
    return stale


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
