"""Standard-library validator for the JSON Schema 2020-12 keyword subset used by
``assets/content-schema.json``.

Supported keywords: type, enum, const, properties, required, additionalProperties,
propertyNames, items, minItems, maxItems, uniqueItems, minLength, maxLength,
pattern, minimum, maximum, exclusiveMinimum, $ref (to #/$defs/*), allOf, if/then,
not. Annotations ($schema, $id, $defs, title, description, $comment, x-*) are
ignored. Any other keyword raises ``SchemaUnsupported`` when the schema is loaded.

Semantics follow JSON Schema: booleans are neither numbers nor integers,
an integral float is an integer, string length counts code points,
``uniqueItems`` and ``enum``/``const`` use JSON equality, and ``pattern`` uses
ECMA-262 meaning of ``$`` (end of input, not "before a final newline").

Errors are ``Issue`` objects with ``schema.*`` codes, a JSON Pointer to the
offending value (for a missing property: the pointer it should have) and the
ID of the nearest enclosing object with an ``id`` (the ``course_id`` at root).
Messages state what was expected and what was found. To avoid error floods:
when a discriminating property (``method``, ``type``, ``kind``) has the wrong
constant value, the rest of that object is not reported; a string that is too
short is not also reported for its pattern; more than five missing properties
of one object are reported as one error; ``if`` conditions are evaluated
silently and errors of the matching ``then`` branch name the condition.
"""
from __future__ import annotations

import copy
import difflib
import math
import re
from typing import Any

from .issues import Issue, dedupe, pointer, short

SUPPORTED_KEYWORDS = frozenset({
    "type", "enum", "const", "properties", "required", "additionalProperties", "propertyNames",
    "items", "minItems", "maxItems", "uniqueItems", "minLength", "maxLength", "pattern",
    "minimum", "maximum", "exclusiveMinimum", "$ref", "allOf", "if", "then", "not",
})
ANNOTATION_KEYWORDS = frozenset({
    "$schema", "$id", "$defs", "title", "description", "$comment", "examples", "default",
    "deprecated", "readOnly", "writeOnly",
})
TYPE_NAMES = frozenset({"object", "array", "string", "number", "integer", "boolean", "null"})
DISCRIMINATOR_KEYS = ("method", "type", "kind")
AGGREGATE_REQUIRED_OVER = 5

_PATTERN_EXPLANATIONS = {
    "^[a-z][a-z0-9_-]*$": "IDs start with a lowercase ASCII letter and contain only a-z, 0-9, _ and -",
    "\\S": "the text must contain visible characters, not only whitespace",
    "^[1-9][0-9]{0,8}$": 'course_revision is a positive whole number written as a string, for example "1"',
    "^[a-z]{2,3}(-[A-Za-z0-9]{2,8})*$": 'use a language tag such as "en", "sv" or "pt-BR"',
    "^https?://[^\\s<>\"]+$": "use an absolute http:// or https:// URL without spaces, quotes or angle brackets",
    "^[0-9]{4}-[0-9]{2}-[0-9]{2}$": "write the date as YYYY-MM-DD",
    "^[A-Za-z_0-9][A-Za-z0-9._-]*(/[A-Za-z0-9_][A-Za-z0-9._-]*)*$": "use a relative path inside the assets directory",
    "^[A-Za-z0-9_][A-Za-z0-9._-]*(/[A-Za-z0-9_][A-Za-z0-9._-]*)*$":
        "use a relative path inside the assets directory made of letters, digits, '.', '_' and '-', with '/' between folders; no segment may start with a dot",
    "^[A-Za-z0-9][A-Za-z0-9 +#._-]*$": "use a short language name such as python, javascript or c++",
    "^[0-9a-f]{64}$": "use 64 lowercase hexadecimal digits",
}

_DEF_HINTS = {
    ("UiLabels", "schema.required"): (
        "Copy the complete baseline dictionary for en or sv from assets/ui-labels.json "
        "(assemble_course.py --labels en|sv inserts it), or write every key for another language"
    ),
    ("UiLabels", "schema.property_name"): "ui_labels may contain only the keys listed in assets/ui-labels.json",
}


class SchemaUnsupported(Exception):
    """The schema uses a keyword or construct outside the supported subset."""


class _Probe(Exception):
    """Raised at the first error while evaluating a condition silently."""


def ecma_pattern(pattern: str) -> str:
    """Translate an ECMA-262 pattern so that '$' means end of input in Python."""
    out: list[str] = []
    i = 0
    in_class = False
    while i < len(pattern):
        ch = pattern[i]
        if ch == "\\":
            out.append(pattern[i:i + 2])
            i += 2
            continue
        if in_class:
            if ch == "]":
                in_class = False
            out.append(ch)
        elif ch == "[":
            in_class = True
            out.append(ch)
        elif ch == "$":
            out.append(r"\Z")
        else:
            out.append(ch)
        i += 1
    return "".join(out)


def json_equal(a: Any, b: Any) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool) and a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return a == b
    if isinstance(a, str) or isinstance(b, str):
        return isinstance(a, str) and isinstance(b, str) and a == b
    if a is None or b is None:
        return a is None and b is None
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(json_equal(x, y) for x, y in zip(a, b))
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(json_equal(a[k], b[k]) for k in a)
    return False


def _unique_key(value: Any) -> str:
    import json

    from .jsonio import normalize

    return json.dumps(normalize(value), sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=repr)


def json_type(value: Any) -> str:
    if isinstance(value, bool):
        return "boolean"
    if value is None:
        return "null"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    return type(value).__name__


def describe(value: Any) -> str:
    t = json_type(value)
    if t == "string":
        return f"the string {short(value)}" if value else "an empty string"
    if t in ("integer", "number"):
        return f"the number {_num(value)}"
    if t == "boolean":
        return f"the boolean {'true' if value else 'false'}"
    if t == "null":
        return "null"
    if t == "array":
        n = len(value)
        return "an empty array" if n == 0 else f"an array with {n} item{'s' if n != 1 else ''}"
    if t == "object":
        keys = list(value)
        if not keys:
            return "an empty object"
        shown = ", ".join(keys[:6]) + (", ..." if len(keys) > 6 else "")
        return f"an object with properties {shown}"
    return t


def _num(value: Any) -> str:
    if isinstance(value, float):
        if not math.isfinite(value):
            return str(value)
        if value.is_integer() and abs(value) < 1e16:
            return str(int(value))
        return repr(value)
    return str(value)


def _type_phrase(t: Any) -> str:
    names = t if isinstance(t, list) else [t]
    words = []
    for n in names:
        words.append({"object": "an object", "array": "an array", "string": "a string", "number": "a number",
                      "integer": "a whole number (integer)", "boolean": "true or false", "null": "null"}.get(n, n))
    if len(words) == 1:
        return words[0]
    return ", ".join(words[:-1]) + " or " + words[-1]


class Validator:
    """Validator for one root schema. Thread-safe for concurrent ``validate`` calls."""

    def __init__(self, schema: dict, *, name: str = "schema"):
        if not isinstance(schema, dict):
            raise SchemaUnsupported(f"{name}: the root schema must be an object")
        self.name = name
        self.schema = schema
        defs = schema.get("$defs", {})
        if not isinstance(defs, dict):
            raise SchemaUnsupported(f"{name}: $defs must be an object")
        self.defs: dict[str, Any] = defs
        self._regex: dict[str, re.Pattern] = {}
        self._check(schema, "#")

    # ------------------------------------------------------------ loading
    def _check(self, node: Any, where: str) -> None:
        if isinstance(node, bool):
            return
        if not isinstance(node, dict):
            raise SchemaUnsupported(f"{self.name} {where}: a schema must be an object or a boolean")
        for key, value in node.items():
            if key in ANNOTATION_KEYWORDS or key.startswith("x-"):
                if key == "$defs":
                    if where != "#":
                        raise SchemaUnsupported(f"{self.name} {where}: $defs is supported only at the root")
                    for dname, sub in value.items():
                        self._check(sub, f"#/$defs/{dname}")
                continue
            if key not in SUPPORTED_KEYWORDS:
                raise SchemaUnsupported(f"{self.name} {where}: unsupported keyword {key!r}")
            if key == "properties":
                if not isinstance(value, dict):
                    raise SchemaUnsupported(f"{self.name} {where}: properties must be an object")
                for pname, sub in value.items():
                    self._check(sub, f"{where}/properties/{pname}")
            elif key in ("items", "propertyNames", "not", "if", "then", "additionalProperties"):
                self._check(value, f"{where}/{key}")
            elif key == "allOf":
                if not isinstance(value, list) or not value:
                    raise SchemaUnsupported(f"{self.name} {where}: allOf must be a non-empty array")
                for i, sub in enumerate(value):
                    self._check(sub, f"{where}/allOf/{i}")
            elif key == "$ref":
                m = re.fullmatch(r"#/\$defs/([^/]+)", value) if isinstance(value, str) else None
                if not m or m.group(1) not in self.defs:
                    raise SchemaUnsupported(f"{self.name} {where}: unsupported or unknown $ref {value!r}")
            elif key == "pattern":
                if not isinstance(value, str):
                    raise SchemaUnsupported(f"{self.name} {where}: pattern must be a string")
                self._compiled(value)
            elif key == "type":
                names = value if isinstance(value, list) else [value]
                if not names or any(n not in TYPE_NAMES for n in names):
                    raise SchemaUnsupported(f"{self.name} {where}: unknown type {value!r}")
            elif key == "required":
                if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
                    raise SchemaUnsupported(f"{self.name} {where}: required must be an array of strings")
            elif key == "enum":
                if not isinstance(value, list) or not value:
                    raise SchemaUnsupported(f"{self.name} {where}: enum must be a non-empty array")
        if "then" in node and "if" not in node:
            raise SchemaUnsupported(f"{self.name} {where}: then without if")

    def _compiled(self, pattern: str) -> re.Pattern:
        rx = self._regex.get(pattern)
        if rx is None:
            try:
                rx = re.compile(ecma_pattern(pattern))
            except re.error as exc:
                raise SchemaUnsupported(f"{self.name}: pattern {pattern!r} is not supported: {exc}") from None
            self._regex[pattern] = rx
        return rx

    def _resolve(self, sch: Any) -> Any:
        seen = 0
        while isinstance(sch, dict) and "$ref" in sch and len(sch) == 1 and seen < 20:
            sch = self.defs[sch["$ref"].rsplit("/", 1)[1]]
            seen += 1
        return sch

    def _def_name(self, sch: Any) -> str | None:
        if isinstance(sch, dict) and "$ref" in sch:
            return sch["$ref"].rsplit("/", 1)[1]
        return None

    # ---------------------------------------------------------- validation
    def validate(self, instance: Any) -> list[Issue]:
        out: list[Issue] = []
        root_id = None
        if isinstance(instance, dict) and isinstance(instance.get("course_id"), str):
            root_id = instance["course_id"]
        self._node(instance, self.schema, [], (root_id, None, None), out)
        return dedupe(out)

    def is_valid(self, instance: Any) -> bool:
        return self._probe(instance, self.schema, (None, None, None))

    def _probe(self, inst: Any, sch: Any, ctx: tuple) -> bool:
        try:
            self._node(inst, sch, [], ctx, None)
        except _Probe:
            return False
        return True

    def _emit(self, out: list | None, code: str, path: list, message: str, ctx: tuple) -> None:
        if out is None:
            raise _Probe()
        object_id, def_name, note = ctx
        hint = _DEF_HINTS.get((def_name, code))
        if hint:
            message = f"{message}. {hint}"
        if note:
            message = f"{message} (this rule applies because {note})"
        out.append(Issue(code, object_id, pointer(path), message))

    def _node(self, inst: Any, sch: Any, path: list, ctx: tuple, out: list | None) -> None:
        if sch is True:
            return
        if sch is False:
            self._emit(out, "schema.not", path, f"no value is allowed here; found {describe(inst)}", ctx)
            return
        if isinstance(inst, dict) and isinstance(inst.get("id"), str):
            ctx = (inst["id"], ctx[1], ctx[2])

        ref = sch.get("$ref")
        if ref is not None:
            name = ref.rsplit("/", 1)[1]
            self._node(inst, self.defs[name], path, (ctx[0], name, ctx[2]), out)

        t = sch.get("type")
        if t is not None and not self._type_ok(inst, t):
            if isinstance(inst, float) and not math.isfinite(inst):
                found = f"the non-finite number {inst}"
            else:
                found = describe(inst)
            self._emit(out, "schema.type", path, f"expected {_type_phrase(t)}, found {found}", ctx)
            return

        if "const" in sch and not json_equal(inst, sch["const"]):
            if path and path[-1] == "schema_version":
                msg = f"unsupported schema_version {short(inst)}: these scripts support only {short(sch['const'])}"
            else:
                msg = f"expected exactly {short(sch['const'])}, found {describe(inst)}"
            self._emit(out, "schema.const", path, msg, ctx)
            return

        if "enum" in sch and not any(json_equal(inst, e) for e in sch["enum"]):
            self._emit(out, "schema.enum", path, self._enum_message(inst, sch["enum"]), ctx)
            return

        if isinstance(inst, str):
            self._string(inst, sch, path, ctx, out)
        elif isinstance(inst, (int, float)) and not isinstance(inst, bool):
            self._number(inst, sch, path, ctx, out)
        elif isinstance(inst, list):
            self._array(inst, sch, path, ctx, out)
        elif isinstance(inst, dict):
            if self._object(inst, sch, path, ctx, out):
                return

        for sub in sch.get("allOf", ()):
            self._node(inst, sub, path, ctx, out)

        if "if" in sch and self._probe(inst, sch["if"], ctx):
            then = sch.get("then")
            if then is not None:
                note = self._condition_note(sch["if"], inst) or ctx[2]
                self._node(inst, then, path, (ctx[0], ctx[1], note), out)

        if "not" in sch and self._probe(inst, sch["not"], ctx):
            neg = self._resolve(sch["not"])
            if isinstance(neg, dict) and "enum" in neg:
                values = ", ".join(short(v) for v in neg["enum"])
                msg = f"{short(inst)} is reserved and cannot be used here (reserved values: {values})"
            else:
                msg = f"{describe(inst)} has a form that is not allowed here"
            self._emit(out, "schema.not", path, msg, ctx)

    # ------------------------------------------------------------- helpers
    @staticmethod
    def _type_ok(inst: Any, t: Any) -> bool:
        names = t if isinstance(t, list) else [t]
        for n in names:
            if n == "object" and isinstance(inst, dict):
                return True
            if n == "array" and isinstance(inst, list):
                return True
            if n == "string" and isinstance(inst, str):
                return True
            if n == "boolean" and isinstance(inst, bool):
                return True
            if n == "null" and inst is None:
                return True
            if n == "number" and isinstance(inst, (int, float)) and not isinstance(inst, bool):
                if isinstance(inst, float) and not math.isfinite(inst):
                    continue
                return True
            if n == "integer" and not isinstance(inst, bool):
                if isinstance(inst, int):
                    return True
                if isinstance(inst, float) and math.isfinite(inst) and inst.is_integer():
                    return True
        return False

    @staticmethod
    def _enum_message(inst: Any, enum: list) -> str:
        suggestion = ""
        if isinstance(inst, str):
            close = difflib.get_close_matches(inst, [e for e in enum if isinstance(e, str)], n=1, cutoff=0.6)
            if close:
                suggestion = f' (did you mean "{close[0]}"?)'
        if len(enum) <= 12:
            allowed = ", ".join(short(e) for e in enum)
            return f"expected one of {allowed}; found {describe(inst)}{suggestion}"
        return f"{describe(inst)} is not one of the {len(enum)} allowed values{suggestion}"

    @staticmethod
    def _condition_note(cond: Any, inst: Any) -> str | None:
        if not isinstance(cond, dict) or not isinstance(inst, dict):
            return None
        props = cond.get("properties")
        if not isinstance(props, dict) or len(props) != 1:
            return None
        (key, sub), = props.items()
        if isinstance(sub, dict) and ("const" in sub or "enum" in sub) and key in inst:
            return f"{key} is {short(inst[key])}"
        return None

    def _string(self, inst: str, sch: dict, path: list, ctx: tuple, out: list | None) -> None:
        n = len(inst)
        too_short = False
        if "minLength" in sch and n < sch["minLength"]:
            too_short = True
            if n == 0:
                msg = "must not be an empty string"
            else:
                msg = f"must have at least {sch['minLength']} characters; found {n}"
            self._emit(out, "schema.min_length", path, msg, ctx)
        if "maxLength" in sch and n > sch["maxLength"]:
            self._emit(out, "schema.max_length", path,
                       f"has {n} characters; the maximum is {sch['maxLength']}", ctx)
        pat = sch.get("pattern")
        if pat is not None and not too_short and not self._compiled(pat).search(inst):
            explain = _PATTERN_EXPLANATIONS.get(pat)
            if pat == "\\S":
                msg = "must contain visible text, not only whitespace"
            elif explain:
                msg = f"{short(inst)} has the wrong form: {explain}"
            else:
                msg = f"{short(inst)} does not match the required pattern {pat}"
            self._emit(out, "schema.pattern", path, msg, ctx)

    def _number(self, inst: float, sch: dict, path: list, ctx: tuple, out: list | None) -> None:
        if "minimum" in sch and inst < sch["minimum"]:
            self._emit(out, "schema.minimum", path, f"{_num(inst)} is below the minimum {_num(sch['minimum'])}", ctx)
        if "exclusiveMinimum" in sch and inst <= sch["exclusiveMinimum"]:
            self._emit(out, "schema.minimum", path,
                       f"must be greater than {_num(sch['exclusiveMinimum'])}; found {_num(inst)}", ctx)
        if "maximum" in sch and inst > sch["maximum"]:
            self._emit(out, "schema.maximum", path, f"{_num(inst)} is above the maximum {_num(sch['maximum'])}", ctx)

    def _array(self, inst: list, sch: dict, path: list, ctx: tuple, out: list | None) -> None:
        n = len(inst)
        if "minItems" in sch and n < sch["minItems"]:
            need = sch["minItems"]
            if n == 0:
                msg = f"must not be empty: at least {need} item{'s' if need != 1 else ''} required"
            else:
                msg = f"has {n} item{'s' if n != 1 else ''}; at least {need} required"
            self._emit(out, "schema.min_items", path, msg, ctx)
        if "maxItems" in sch and n > sch["maxItems"]:
            self._emit(out, "schema.max_items", path, f"has {n} items; the maximum is {sch['maxItems']}", ctx)
        if sch.get("uniqueItems") is True and n > 1:
            first: dict[str, int] = {}
            for i, item in enumerate(inst):
                key = _unique_key(item)
                if key in first:
                    self._emit(out, "schema.unique_items", path + [i],
                               f"{short(item)} repeats item {first[key]} of this array; list each value once", ctx)
                else:
                    first[key] = i
        items = sch.get("items")
        if items is not None:
            for i, item in enumerate(inst):
                self._node(item, items, path + [i], ctx, out)

    def _object(self, inst: dict, sch: dict, path: list, ctx: tuple, out: list | None) -> bool:
        """Validate object keywords. Returns True when a discriminator mismatch stopped validation."""
        props = sch.get("properties", {})
        for key in DISCRIMINATOR_KEYS:
            if key in props and key in inst:
                sub = self._resolve(props[key])
                if isinstance(sub, dict) and "const" in sub and not json_equal(inst[key], sub["const"]):
                    self._emit(out, "schema.const", path + [key],
                               f"expected {short(sub['const'])}, found {describe(inst[key])}; the other properties of "
                               f"this object were not checked because they depend on this value", ctx)
                    return True

        missing = [k for k in sch.get("required", ()) if k not in inst]
        if len(missing) > AGGREGATE_REQUIRED_OVER:
            shown = ", ".join(f'"{k}"' for k in missing[:8])
            more = f" and {len(missing) - 8} more" if len(missing) > 8 else ""
            self._emit(out, "schema.required", path,
                       f"{len(missing)} required properties are missing: {shown}{more}", ctx)
        else:
            for key in missing:
                brief = self._brief(props.get(key))
                extra = f" ({brief})" if brief else ""
                self._emit(out, "schema.required", path + [key], f'missing required property "{key}"{extra}', ctx)

        names = sch.get("propertyNames")
        if names is not None:
            for key in inst:
                sub_out: list[Issue] = []
                self._node(key, names, path + [key], ctx, sub_out if out is not None else None)
                if sub_out:
                    first = sub_out[0].message
                    self._emit(out, "schema.property_name", path + [key],
                               f'the property name "{key}" is not allowed: {first}', ctx)

        additional = sch.get("additionalProperties", True)
        for key, value in inst.items():
            if key in props:
                self._node(value, props[key], path + [key], ctx, out)
            elif additional is False:
                suggestion = ""
                close = difflib.get_close_matches(key, list(props), n=1, cutoff=0.6)
                if close:
                    suggestion = f' (did you mean "{close[0]}"?)'
                allowed = ", ".join(props) if len(props) <= 20 else f"{len(props)} documented properties"
                self._emit(out, "schema.additional_property", path + [key],
                           f'unknown property "{key}"{suggestion}; allowed here: {allowed}', ctx)
            elif additional is not True:
                self._node(value, additional, path + [key], ctx, out)
        return False

    def _brief(self, sch: Any) -> str:
        """Short description of what a schema expects (used for missing properties)."""
        if sch is None:
            return ""
        name = self._def_name(sch)
        res = self._resolve(sch)
        if not isinstance(res, dict):
            return ""
        if "const" in res:
            return f"expected {short(res['const'])}"
        if "enum" in res and len(res["enum"]) <= 8:
            return "one of " + ", ".join(short(e) for e in res["enum"])
        t = res.get("type")
        if t is None:
            return f"a {name} value" if name else ""
        phrase = _type_phrase(t)
        if (t == "object" or (isinstance(t, list) and "object" in t)) and isinstance(res.get("required"), list):
            req = res["required"]
            if 0 < len(req) <= 6:
                phrase += " with " + ", ".join(req)
        if (t == "array" or t == ["array"]) and res.get("minItems", 0) == 0:
            phrase += " (may be empty)"
        return "expected " + phrase


def without_asset_path_requirement(schema: dict) -> dict:
    """Copy of the content schema where Asset.path is not required (embedded payloads omit it)."""
    copied = copy.deepcopy(schema)
    asset = copied.get("$defs", {}).get("Asset", {})
    if isinstance(asset.get("required"), list):
        asset["required"] = [k for k in asset["required"] if k != "path"]
    return copied
