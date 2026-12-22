#!/usr/bin/env python3
"""Run all tests and show the output of those that fail. They include whether the generated files are up to date.

    python3 tools/check.py [--no-browser]

Needs Python 3.10 or newer, Node.js 22 or newer and the packages in requirements-dev.txt and package.json.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def run(name: str, command: list[str]) -> bool:
    started = time.monotonic()
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True,
                            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    ok = result.returncode == 0
    passed = re.search(r"(\d+) passed|^\S pass (\d+)$", result.stdout, re.M)
    count = (passed[1] or passed[2]) if passed else "0"
    print(f"{'ok    ' if ok else 'FAILED'} {name}: {count} passed in {time.monotonic() - started:.0f} s", flush=True)
    if not ok:
        print(result.stdout[-20000:] + result.stderr[-5000:], flush=True)
    return ok


def node_tests(folder: str) -> list[str]:
    return ["node", "--test", *sorted(str(p.relative_to(ROOT)) for p in (ROOT / "tests" / folder).glob("*.test.js"))]


def main(argv: list[str]) -> int:
    results = [
        run("Python tests", [sys.executable, "-m", "pytest", "-q", "-n", "auto", "tests/python"]),
        run("app tests", node_tests("app")),
    ]
    if "--no-browser" not in argv:
        results.append(run("browser tests", node_tests("browser")))
    return int(not all(results))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
