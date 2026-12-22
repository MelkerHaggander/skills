#!/usr/bin/env python3
"""Build the guides in examples/ from the course scripts in examples/source/.

    python3 tools/build_examples.py [--check]

--check builds them in a temporary folder and fails when a guide in examples/ differs.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = ROOT / "examples"
BUILT_AT = "1797897600"  # 2026-12-22, so that the same course always gives the same file
PYTHON = re.compile(rb"; Python [\d.]+;")  # a guide records the Python version that built it


def same(one: Path, other: Path) -> bool:
    """Whether two guides are equal, apart from the Python version that built them."""
    return one.is_file() and PYTHON.sub(b"", one.read_bytes()) == PYTHON.sub(b"", other.read_bytes())


def main(argv: list[str]) -> int:
    failed = False
    for script in sorted((EXAMPLES / "source").glob("*.py")):
        with tempfile.TemporaryDirectory() as work, tempfile.TemporaryDirectory() as out:
            result = subprocess.run([sys.executable, str(script), work, out], cwd=work, capture_output=True, text=True,
                                    env={**os.environ, "SOURCE_DATE_EPOCH": BUILT_AT})
            if result.returncode:
                print(f"{script.name} failed:\n{result.stdout}{result.stderr}")
                failed = True
                continue
            for guide in Path(out).glob("*.html"):
                target = EXAMPLES / guide.name
                if same(target, guide):
                    print(f"examples/{guide.name} is up to date")
                elif "--check" in argv:
                    print(f"examples/{guide.name} is out of date: run tools/build_examples.py")
                    failed = True
                else:
                    target.write_bytes(guide.read_bytes())
                    print(f"wrote examples/{guide.name}")
    return int(failed)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
