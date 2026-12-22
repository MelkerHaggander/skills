#!/usr/bin/env python3
"""Validate Study course JSON or a built Study guide.

Usage:
  python3 scripts/validate_study.py --content course.json [--assets-dir DIR] [--report report.json]
  python3 scripts/validate_study.py --html guide.html [--report report.json]

--content checks JSON syntax, the schema, the semantic rules, asset files (with
--assets-dir) and Markdown. --html runs the static checks of a built guide
(JavaScript behavior is not exercised).
Exit codes: 0 valid, 1 invalid, 2 usage error, 3 environment or dependency
error, 4 I/O error.
"""
from __future__ import annotations

import sys
from pathlib import Path

# The installed skill folder may be read-only and must stay unchanged: write no bytecode caches into it.
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from studykit.cli import ArgumentParser, run  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = ArgumentParser(prog="validate_study.py", description="Validate Study course JSON or a built guide.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--content", help="course JSON file to validate")
    group.add_argument("--html", help="built HTML guide to check")
    parser.add_argument("--assets-dir", help="directory that asset paths are relative to (with --content)")
    parser.add_argument("--report", help="write a JSON report to this file")
    args = parser.parse_args(argv)
    if args.html and args.assets_dir:
        parser.error("--assets-dir is only used with --content")

    if args.content:
        def body():
            from studykit.deps import ensure_dependencies
            from studykit.pipeline import validate_content

            ensure_dependencies()
            result = validate_content(args.content, args.assets_dir)
            if result.errors:
                return 1, "", result.issues, result.summary, None
            s = result.summary
            line = (f"OK {args.content} is valid (course_id {s['course_id']}, {s['modules']} "
                    f"module{'' if s['modules'] == 1 else 's'}, {s['tasks']} task{'' if s['tasks'] == 1 else 's'})")
            return 0, line, result.issues, result.summary, None

        return run("validate_study", "content", body, args.report, args.content, None)

    def body_html():
        from studykit.deps import ensure_dependencies
        from studykit.pipeline import validate_html

        ensure_dependencies()
        result = validate_html(args.html)
        if result.errors:
            return 1, "", result.issues, result.summary, None
        line = (f"OK {args.html} passed the static checks (content_hash {result.summary['content_hash']}; "
                "JavaScript behavior is not exercised)")
        return 0, line, result.issues, result.summary, None

    return run("validate_study", "html", body_html, args.report, args.html, None)


if __name__ == "__main__":
    sys.exit(main())
