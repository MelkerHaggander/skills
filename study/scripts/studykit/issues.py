"""Error objects, JSON Pointers and the exception that carries them to the CLI."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Sequence

from . import codes

EXIT_OK = 0
EXIT_VALIDATION = 1
EXIT_USAGE = 2
EXIT_ENV = 3
EXIT_IO = 4


def pointer(tokens: Sequence[object]) -> str:
    """RFC 6901 JSON Pointer for a path of keys and indexes ('' for the root)."""
    out = []
    for tok in tokens:
        text = str(tok).replace("~", "~0").replace("/", "~1")
        out.append("/" + text)
    return "".join(out)


@dataclass(frozen=True)
class Issue:
    code: str
    object_id: str | None
    field_path: str
    message: str

    def __post_init__(self) -> None:
        if not codes.is_known(self.code):  # programming error, caught by tests
            raise ValueError(f"unregistered issue code {self.code!r}")

    @property
    def severity(self) -> str:
        return codes.severity(self.code)

    @property
    def is_error(self) -> bool:
        return self.severity == codes.ERROR

    def to_dict(self) -> dict:
        return {
            "code": self.code,
            "object_id": self.object_id,
            "field_path": self.field_path,
            "message": self.message,
        }

    def line(self) -> str:
        where = self.field_path if self.field_path else "(document)"
        oid = f" [{self.object_id}]" if self.object_id else ""
        return f"{self.severity} {self.code} at {where}{oid}: {self.message}"


def issue(code: str, path: Sequence[object] | str, message: str, object_id: str | None = None) -> Issue:
    fp = path if isinstance(path, str) else pointer(path)
    return Issue(code, object_id, fp, message)


def split(items: Iterable[Issue]) -> tuple[list[Issue], list[Issue]]:
    errors, warnings = [], []
    for it in items:
        (errors if it.is_error else warnings).append(it)
    return errors, warnings


def dedupe(items: Iterable[Issue]) -> list[Issue]:
    seen = set()
    out = []
    for it in items:
        key = (it.code, it.field_path, it.message, it.object_id)
        if key in seen:
            continue
        seen.add(key)
        out.append(it)
    return out


class ToolError(Exception):
    """Stops a tool run with an exit code and the issues that explain it."""

    def __init__(self, exit_code: int, issues: Sequence[Issue]):
        super().__init__("; ".join(i.message for i in issues) or f"exit {exit_code}")
        self.exit_code = exit_code
        self.issues = list(issues)


def env_error(code: str, message: str, path: str = "") -> ToolError:
    return ToolError(EXIT_ENV, [Issue(code, None, path, message)])


def io_error(code: str, message: str, path: str = "") -> ToolError:
    return ToolError(EXIT_IO, [Issue(code, None, path, message)])


def short(value: object, limit: int = 60) -> str:
    """Short, quoted representation of a value for messages."""
    import json

    try:
        text = json.dumps(value, ensure_ascii=False)
    except (TypeError, ValueError):
        text = repr(value)
    if len(text) > limit:
        text = text[: limit - 3] + "..."
    return text
