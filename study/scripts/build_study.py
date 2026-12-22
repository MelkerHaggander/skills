#!/usr/bin/env python3
"""Build a self-contained Study guide (one HTML file) from validated course JSON.

Usage:
  python3 scripts/build_study.py --input course.json --output guide.html [--assets-dir DIR] [--report report.json]

The course is validated first (schema, semantic rules, asset files, Markdown);
nothing is written unless everything passes, and an existing output file is
replaced atomically only after the built page has passed its own --html checks.
Exit codes: 0 success, 1 validation failed, 2 usage error, 3 environment or
dependency error, 4 I/O error.
"""
from __future__ import annotations

import sys
from pathlib import Path

# The installed skill folder may be read-only and must stay unchanged: write no bytecode caches into it.
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from studykit.cli import ArgumentParser, run  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = ArgumentParser(prog="build_study.py", description="Build a self-contained Study guide from course JSON.")
    parser.add_argument("--input", required=True, help="course JSON file")
    parser.add_argument("--output", required=True, help="HTML file to write (its directory must exist)")
    parser.add_argument("--assets-dir", help="directory that asset paths are relative to")
    parser.add_argument("--report", help="write a JSON report to this file")
    args = parser.parse_args(argv)

    def body():
        from studykit.deps import ensure_dependencies
        from studykit.pipeline import build, ensure_parent

        ensure_dependencies()
        ensure_parent(args.output)
        result = build(args.input, args.output, args.assets_dir)
        if result.errors:
            return 1, "", result.issues, result.summary, None
        line = (f"OK wrote {args.output} ({result.bytes_written} bytes, content_hash {result.summary['content_hash']})")
        return 0, line, result.issues, result.summary, args.output

    return run("build_study", "build", body, args.report, args.input, args.output)


if __name__ == "__main__":
    sys.exit(main())
