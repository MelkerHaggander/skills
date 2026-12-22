"""Shared command-line behavior: exit codes, console lines and the JSON report.

Exit codes: 0 success, 1 validation failed, 2 usage error, 3 environment or
dependency error, 4 I/O error. Success prints exactly one ``OK ...`` line on
stdout (warnings go to stderr). Failure prints at most 50 issue lines and a
count line on stderr. The course content is never printed.
"""
from __future__ import annotations

import argparse
import sys
import traceback
from typing import Callable

from . import TOOL_VERSION
from .issues import EXIT_ENV, EXIT_IO, EXIT_OK, EXIT_USAGE, EXIT_VALIDATION, Issue, ToolError

MAX_CONSOLE_LINES = 50


class UsageError(Exception):
    pass


class ArgumentParser(argparse.ArgumentParser):
    """argparse with exit code 2 and a short hint, never a traceback."""

    def error(self, message):  # noqa: D401 - argparse API
        self.print_usage(sys.stderr)
        sys.stderr.write(f"{self.prog}: usage error: {message}\n")
        raise SystemExit(EXIT_USAGE)


def make_report(tool: str, mode: str, ok: bool, input_path: str | None, output: str | None,
                issues: list[Issue], summary: dict) -> dict:
    errors = [i.to_dict() for i in issues if i.is_error]
    warnings = [i.to_dict() for i in issues if not i.is_error]
    return {
        "tool": tool,
        "tool_version": TOOL_VERSION,
        "mode": mode,
        "ok": ok,
        "input": input_path,
        "output": output,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
        "summary": summary,
    }


def write_report(path: str | None, report: dict) -> int | None:
    """Write the report; return EXIT_IO on failure (after printing why), else None."""
    if not path:
        return None
    from .jsonio import atomic_write_text, pretty_dumps

    try:
        atomic_write_text(path, pretty_dumps(report))
    except ToolError as exc:
        for i in exc.issues:
            print(i.line(), file=sys.stderr)
        return EXIT_IO
    return None


def print_issues(issues: list[Issue], *, failed: bool) -> None:
    errors = [i for i in issues if i.is_error]
    warnings = [i for i in issues if not i.is_error]
    shown = 0
    for i in errors + warnings:
        if shown >= MAX_CONSOLE_LINES:
            break
        print(i.line(), file=sys.stderr)
        shown += 1
    if failed:
        hidden = len(errors) + len(warnings) - shown
        more = f"; {hidden} more in the report (--report)" if hidden > 0 else ""
        print(f"FAILED: {len(errors)} error(s), {len(warnings)} warning(s){more}", file=sys.stderr)


def run(tool: str, mode: str, body: Callable[[], tuple[int, str, list[Issue], dict, str | None]],
        report_path: str | None, input_path: str | None, output: str | None) -> int:
    """Run ``body`` and turn its outcome or exception into console output, a report and an exit code.

    ``body`` returns (exit_code, ok_line, issues, summary, output_written_or_None).
    """
    summary = {"course_id": None, "content_hash": None, "modules": None, "tasks": None}
    try:
        code, ok_line, issues, summary, out = body()
    except ToolError as exc:
        code, ok_line, issues, out = exc.exit_code, "", exc.issues, None
    except KeyboardInterrupt:
        print("interrupted", file=sys.stderr)
        return 130
    except Exception as exc:  # noqa: BLE001 - last resort: never a bare traceback
        detail = "".join(traceback.format_exception_only(type(exc), exc)).strip()
        where = traceback.extract_tb(exc.__traceback__)[-1] if exc.__traceback__ else None
        loc = f" ({where.filename.rsplit('/', 1)[-1]}:{where.lineno})" if where else ""
        code, ok_line, out = EXIT_ENV, "", None
        issues = [Issue("env.internal_error", None, "", f"{detail}{loc}")]
    ok = code == EXIT_OK
    rep = make_report(tool, mode, ok, input_path, out if out is not None else (output if ok else None), issues, summary)
    io_code = write_report(report_path, rep)
    if ok:
        for i in issues:
            print(i.line(), file=sys.stderr)
        print(ok_line)
        return io_code if io_code is not None else EXIT_OK
    print_issues(issues, failed=True)
    return code


__all__ = ["ArgumentParser", "run", "EXIT_OK", "EXIT_VALIDATION", "EXIT_USAGE", "EXIT_ENV", "EXIT_IO"]
