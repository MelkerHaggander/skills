#!/usr/bin/env python3
"""Assemble one course JSON file from a base file and module part files, then validate it.

Usage:
  python3 scripts/assemble_course.py --base base.json [--part part.json ...] [--labels en|sv] --output course.json [--report report.json]

Part files may contain only the arrays objectives, sources, assets, modules,
tasks and assessments; their items are appended in the order given.
--labels inserts the complete baseline ui_labels dictionary for English or
Swedish. The output is written atomically and then validated like
validate_study.py --content (asset files are not checked here).
Exit codes: 0 valid, 1 invalid (the output is still written when the merge
itself succeeded), 2 usage error, 3 environment or dependency error, 4 I/O error.
"""
from __future__ import annotations

import sys
from pathlib import Path

# The installed skill folder may be read-only and must stay unchanged: write no bytecode caches into it.
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from studykit.cli import ArgumentParser, run  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = ArgumentParser(prog="assemble_course.py", description="Assemble and validate course JSON.")
    parser.add_argument("--base", required=True, help="base course JSON file")
    parser.add_argument("--part", action="append", default=[], help="part file to append (repeatable)")
    parser.add_argument("--labels", choices=["en", "sv"], help="insert the baseline ui_labels for this language")
    parser.add_argument("--output", required=True, help="course JSON file to write")
    parser.add_argument("--report", help="write a JSON report to this file")
    args = parser.parse_args(argv)

    def body():
        from studykit import package
        from studykit.deps import ensure_dependencies
        from studykit.issues import Issue, ToolError
        from studykit.jsonio import atomic_write_text, load_json_file, pretty_dumps
        from studykit.merge import merge, with_origin
        from studykit.pipeline import Result, check_course, ensure_parent

        ensure_dependencies()
        ensure_parent(args.output)
        issues: list[Issue] = []
        loaded = []
        for role, path in [("base", args.base)] + [("part", p) for p in args.part]:
            try:
                loaded.append((path, load_json_file(path, what=f"{role} file")))
            except ToolError as exc:
                if exc.exit_code != 1:
                    raise
                issues.extend(Issue(i.code, i.object_id, i.field_path, f"{path}: {i.message}") for i in exc.issues)
        summary = {"course_id": None, "content_hash": None, "modules": None, "tasks": None}
        if issues:
            return 1, "", issues, summary, None
        labels = package.baseline_labels(args.labels) if args.labels else None
        course, merge_issues, origin = merge(loaded[0][1], loaded[1:], labels, args.labels, args.base)
        if any(i.is_error for i in merge_issues):
            return 1, "", merge_issues, summary, None
        atomic_write_text(args.output, pretty_dumps(course))
        result = Result()
        result.issues.extend(merge_issues)
        check_course(course, assets_dir=None, assets_required=False, result=result)
        if any(i.code == "assemble.labels_language" for i in merge_issues):
            # assemble.labels_language already names the cause (the inserted dictionary); do not report it twice
            result.issues = [i for i in result.issues if i.code != "semantic.labels_language"]
        if not result.errors and not course.get("assets"):
            from studykit.identity import content_hash, make_payload

            result.summary["content_hash"] = content_hash(make_payload(course, {}))
        issues = [with_origin(i, origin, args.base) for i in result.issues]
        if result.errors:
            return 1, "", issues, result.summary, args.output
        s = result.summary
        line = (f"OK wrote {args.output} (course_id {s['course_id']}, {s['modules']} "
                f"module{'' if s['modules'] == 1 else 's'}, {s['tasks']} task{'' if s['tasks'] == 1 else 's'}; valid)")
        return 0, line, issues, result.summary, args.output

    return run("assemble_course", "assemble", body, args.report, args.base, args.output)


if __name__ == "__main__":
    sys.exit(main())
