"""Strict JSON loading, canonical serialization and atomic file writes.

Strict loading rejects, with JSON Pointer paths where possible:
duplicate object keys, NaN/Infinity and numbers that overflow to infinity,
a UTF-8 byte order mark, invalid UTF-8, unpaired surrogates and control
characters other than tab, line feed and carriage return, and (optionally) a
top level that is not an object. Size limit: 20 MiB.
"""
from __future__ import annotations

import json
import math
import os
import re
import stat
import tempfile
from pathlib import Path
from typing import Any

from .issues import EXIT_VALIDATION, Issue, ToolError, io_error, pointer

MAX_JSON_BYTES = 20 * 1024 * 1024
_MiB = 1024 * 1024

_CONTROL = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_SURROGATE = re.compile("[\ud800-\udfff]")


class _NonFinite:
    __slots__ = ("text",)

    def __init__(self, text: str):
        self.text = text


def _fail(code: str, message: str, path: str = "", object_id: str | None = None) -> ToolError:
    return ToolError(EXIT_VALIDATION, [Issue(code, object_id, path, message)])


def read_file_bytes(path: str | os.PathLike, limit: int, *, too_large_code: str = "json.too_large",
                    what: str = "JSON file") -> bytes:
    p = Path(path)
    try:
        st = p.stat()
    except FileNotFoundError:
        raise io_error("io.read_failed", f"input file not found: {path}") from None
    except OSError as exc:
        raise io_error("io.read_failed", f"cannot access {path}: {exc.strerror or exc}") from None
    if stat.S_ISDIR(st.st_mode):
        raise io_error("io.read_failed", f"{path} is a directory, not a file")
    if st.st_size > limit:
        raise _fail(too_large_code, f"{what} {path} is {st.st_size} bytes; the limit is {limit // _MiB} MiB ({limit} bytes)")
    try:
        with open(p, "rb") as fh:
            data = fh.read(limit + 1)
    except OSError as exc:
        raise io_error("io.read_failed", f"cannot read {path}: {exc.strerror or exc}") from None
    if len(data) > limit:
        raise _fail(too_large_code, f"{what} {path} is larger than the limit of {limit // _MiB} MiB")
    return data


def _line_col(text: str, index: int) -> tuple[int, int]:
    line = text.count("\n", 0, index) + 1
    col = index - (text.rfind("\n", 0, index) + 1) + 1
    return line, col


def decode_utf8(data: bytes, what: str = "file") -> str:
    if data.startswith(b"\xef\xbb\xbf"):
        raise _fail("json.encoding", f"The {what} starts with a UTF-8 byte order mark (BOM). Save it as UTF-8 without BOM.")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as exc:
        prefix = data[: exc.start].decode("utf-8", errors="replace")
        line, col = _line_col(prefix, len(prefix))
        bad = data[exc.start: exc.start + 1].hex()
        raise _fail("json.encoding", f"The {what} is not valid UTF-8: byte 0x{bad} at line {line} column {col} ({exc.reason}). Save the file as UTF-8.") from None


def _syntax_hint(msg: str) -> str:
    if msg.startswith("Expecting property name enclosed in double quotes"):
        return " (common causes: a trailing comma before }, or a key in single quotes)"
    if msg.startswith("Expecting value"):
        return " (common causes: a trailing comma before ], a missing value, or a comment; JSON has no comments)"
    if msg.startswith("Extra data"):
        return " (only one top-level JSON value is allowed)"
    if msg.startswith("Invalid control character"):
        return " (write line breaks inside strings as \\n)"
    if msg.startswith("Invalid \\escape"):
        return " (inside JSON strings a backslash must be written as \\\\)"
    if msg.startswith("Expecting ',' delimiter"):
        return " (a comma is missing between two items, or a string contains an unescaped double quote)"
    return ""


def parse_json_text(text: str, *, require_object: bool = True, what: str = "JSON document") -> Any:
    """Parse strictly; raise ToolError(exit 1) with json.* issues on any problem."""
    registry: list[tuple[dict, list[str]]] = []

    def pairs_hook(pairs: list[tuple[str, Any]]) -> dict:
        obj: dict = {}
        dups: list[str] = []
        for key, value in pairs:
            if key in obj and key not in dups:
                dups.append(key)
            obj[key] = value
        if dups:
            registry.append((obj, dups))
        return obj

    def parse_constant(name: str) -> _NonFinite:
        return _NonFinite(name)

    def parse_float(token: str) -> Any:
        value = float(token)
        if math.isinf(value) or math.isnan(value):
            return _NonFinite(token)
        return value

    try:
        value = json.loads(text, object_pairs_hook=pairs_hook, parse_constant=parse_constant, parse_float=parse_float)
    except json.JSONDecodeError as exc:
        raise _fail("json.syntax", f"Invalid JSON at line {exc.lineno} column {exc.colno}: {exc.msg}{_syntax_hint(exc.msg)}.") from None
    except RecursionError:
        raise _fail("json.syntax", "Invalid JSON: objects or arrays are nested too deeply.") from None
    except ValueError as exc:  # e.g. integers with more than 4300 digits
        raise _fail("json.syntax", f"Invalid JSON: {exc}.") from None

    dup_by_id = {id(obj): dups for obj, dups in registry}
    found: list[Issue] = []
    _walk_check(value, [], None, dup_by_id, found)
    if found:
        raise ToolError(EXIT_VALIDATION, found)
    if require_object and not isinstance(value, dict):
        kind = {list: "an array", str: "a string", bool: "a boolean", type(None): "null"}.get(type(value), "a number")
        raise _fail("json.not_object", f"The {what} must be one JSON object at the top level; found {kind}.")
    return value


def _walk_check(value: Any, path: list, object_id: str | None, dup_by_id: dict, out: list[Issue]) -> None:
    if isinstance(value, dict):
        if not path and isinstance(value.get("course_id"), str):
            object_id = value["course_id"]
        if isinstance(value.get("id"), str):
            object_id = value["id"]
        dups = dup_by_id.get(id(value))
        if dups:
            for key in dups:
                out.append(Issue("json.duplicate_key", object_id, pointer(path + [key]),
                                 f'The key "{key}" appears more than once in this object; JSON objects must not repeat keys. Keep one occurrence.'))
        for key, item in value.items():
            _check_string(key, path + [key], object_id, out, is_key=True)
            _walk_check(item, path + [key], object_id, dup_by_id, out)
    elif isinstance(value, list):
        for index, item in enumerate(value):
            _walk_check(item, path + [index], object_id, dup_by_id, out)
    elif isinstance(value, _NonFinite):
        out.append(Issue("json.non_finite", object_id, pointer(path),
                         f"{value.text} is not a finite number; JSON numbers must be finite (NaN and Infinity are not allowed, and the value must fit a 64-bit float)."))
    elif isinstance(value, str):
        _check_string(value, path, object_id, out, is_key=False)


def _check_string(text: str, path: list, object_id: str | None, out: list[Issue], *, is_key: bool) -> None:
    what = "key" if is_key else "string"
    m = _SURROGATE.search(text)
    if m:
        out.append(Issue("json.encoding", object_id, pointer(path),
                         f"This {what} contains an unpaired surrogate escape (U+{ord(m.group()):04X}); use a real character or a valid surrogate pair."))
        return
    m = _CONTROL.search(text)
    if m:
        out.append(Issue("json.encoding", object_id, pointer(path),
                         f"This {what} contains the control character U+{ord(m.group()):04X}; only tab, line feed and carriage return are allowed."))


def load_json_file(path: str | os.PathLike, *, limit: int = MAX_JSON_BYTES, require_object: bool = True,
                   what: str = "JSON file") -> Any:
    data = read_file_bytes(path, limit, what=what)
    text = decode_utf8(data, what=what)
    return parse_json_text(text, require_object=require_object, what=what)


# ----------------------------------------------------------- serialization

_TWO53 = 2 ** 53


def normalize(value: Any) -> Any:
    """Integral floats within +-2^53 become ints, recursively."""
    if isinstance(value, float):
        if value.is_integer() and -_TWO53 <= value <= _TWO53:
            return int(value)
        return value
    if isinstance(value, dict):
        return {k: normalize(v) for k, v in value.items()}
    if isinstance(value, list):
        return [normalize(v) for v in value]
    return value


def canonical_dumps(value: Any) -> str:
    return json.dumps(normalize(value), ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def pretty_dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n"


# ------------------------------------------------------------ atomic write

def _new_file_mode() -> int:
    mask = os.umask(0)
    os.umask(mask)
    return 0o666 & ~mask


def atomic_write_bytes(path: str | os.PathLike, data: bytes) -> None:
    """Write via a temporary file in the target directory, fsync, then os.replace.

    On any failure the temporary file is removed, an existing file at ``path``
    is left untouched and ToolError(io.write_failed, exit 4) is raised.
    """
    target = Path(path)
    directory = target.parent if str(target.parent) else Path(".")
    if not directory.is_dir():
        raise io_error("io.write_failed", f"cannot write {path}: the directory {directory} does not exist")
    if target.is_dir():
        raise io_error("io.write_failed", f"cannot write {path}: it is a directory")
    try:
        mode = stat.S_IMODE(target.stat().st_mode) if target.is_file() else _new_file_mode()
    except OSError:
        mode = _new_file_mode()
    tmp_name = None
    try:
        fd, tmp_name = tempfile.mkstemp(prefix="." + target.name + ".", suffix=".tmp", dir=str(directory))
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp_name, mode)
        os.replace(tmp_name, target)
        tmp_name = None
    except OSError as exc:
        raise io_error("io.write_failed", f"cannot write {path}: {exc.strerror or exc}; any existing file there was not changed") from None
    finally:
        if tmp_name is not None:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
    try:  # best effort: persist the directory entry
        dir_fd = os.open(str(directory), os.O_RDONLY)
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
    except OSError:
        pass


def atomic_write_text(path: str | os.PathLike, text: str) -> None:
    atomic_write_bytes(path, text.encode("utf-8"))
