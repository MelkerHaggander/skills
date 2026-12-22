"""Cross-check: the stdlib schema validator (studykit.schema) and jsonschema 4 agree on accept or reject.

jsonschema is a test-only reference: the skill itself needs only the standard
library and the vendored Markdown packages. The one documented
divergence is the regular-expression dialect: JSON Schema patterns are ECMA-262,
where ``$`` matches only at the very end of the string; Python's ``re`` (used by
jsonschema) also lets ``$`` match before a final newline. studykit translates
``$`` to ``\\Z`` and therefore rejects "abc\\n" for ``^[a-z]+$``, as ECMA-262 does.
"""
from __future__ import annotations

import copy
import json
import random
import shutil
import subprocess

import jsonschema
import pytest

from conftest import INVALID, REPO, VALID_FIXTURES, find, load_fixture
from studykit import package
from studykit.issues import ToolError
from studykit.jsonio import parse_json_text
from studykit.schema import without_asset_path_requirement

SCHEMA = package.content_schema()
REFERENCE = jsonschema.Draft202012Validator(SCHEMA)
REFERENCE_WAIVED = jsonschema.Draft202012Validator(without_asset_path_requirement(SCHEMA))
EXPECTED_INVALID = json.loads((INVALID / "_expected.json").read_text(encoding="utf-8"))
MUTATIONS_PER_FIXTURE = 150


def verdicts(instance, *, waived: bool = False) -> tuple[bool, bool]:
    ours = package.content_validator(waive_asset_path=waived).validate(instance) == []
    theirs = (REFERENCE_WAIVED if waived else REFERENCE).is_valid(instance)
    return ours, theirs


def test_reference_accepts_the_schema_itself():
    jsonschema.Draft202012Validator.check_schema(SCHEMA)


@pytest.mark.parametrize("name", VALID_FIXTURES)
def test_valid_engineering_fixtures_are_accepted_by_both(name):
    assert verdicts(load_fixture(name)) == (True, True)


@pytest.mark.parametrize("name", sorted(EXPECTED_INVALID))
def test_invalid_fixtures_get_the_same_verdict(name):
    text = (INVALID / name).read_bytes()
    try:
        course = parse_json_text(text.decode("utf-8"))
    except (ToolError, UnicodeDecodeError):
        # rejected by the strict JSON stage before any schema check (NaN, duplicate keys, syntax, encoding)
        assert any(code.startswith("json.") for code in EXPECTED_INVALID[name]["errors"])
        return
    ours, theirs = verdicts(course)
    assert ours == theirs, (name, ours, theirs)
    schema_level = any(code.startswith("schema.") for code in EXPECTED_INVALID[name]["errors"])
    assert ours is (not schema_level), name


# ----------------------------------------------------------------- generated mutations

def walk(value, path=()):
    yield path, value
    if isinstance(value, dict):
        for key, child in value.items():
            yield from walk(child, path + (key,))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from walk(child, path + (index,))


def candidates(value) -> list[tuple[str, object]]:
    """(operation, new value) pairs for one value; "delete" removes it, "extra" adds an unknown key."""
    if isinstance(value, bool):
        return [("set", "true"), ("set", 1)]
    if isinstance(value, int):
        return [("set", -1), ("set", 0), ("set", float(value)), ("set", value + 0.5), ("set", str(value)),
                ("set", 10 ** 9)]
    if isinstance(value, float):
        return [("set", -value), ("set", [value]), ("set", 0)]
    if isinstance(value, str):
        return [("set", ""), ("set", "   "), ("set", value.upper()), ("set", value * 40), ("set", 42),
                ("set", value + " x"), ("set", None)]
    if isinstance(value, list):
        return [("set", []), ("set", value + value), ("set", [None]), ("set", {})]
    if isinstance(value, dict):
        return [("set", {}), ("extra", None), ("set", [])]
    return [("set", 0), ("set", "x")]


def mutate(course, path, op, new):
    result = copy.deepcopy(course)
    if not path:
        return new
    parent = result
    for step in path[:-1]:
        parent = parent[step]
    if op == "delete":
        del parent[path[-1]]
    elif op == "extra":
        parent[path[-1]]["zz_unknown_property"] = 1
    else:
        parent[path[-1]] = new
    return result


@pytest.mark.parametrize("name", VALID_FIXTURES)
def test_generated_mutations_get_the_same_verdict(name):
    course = load_fixture(name)
    pool = []
    for path, value in walk(course):
        for op, new in candidates(value):
            pool.append((path, op, new))
        if path and isinstance(path[-1], str):
            pool.append((path, "delete", None))
    rng = random.Random(f"cross-check:{name}")
    picked = rng.sample(pool, min(MUTATIONS_PER_FIXTURE, len(pool)))
    disagreements = []
    tally = {True: 0, False: 0}
    for path, op, new in picked:
        instance = mutate(course, path, op, new)
        ours, theirs = verdicts(instance)
        tally[ours] += 1
        if ours != theirs:
            disagreements.append(("/".join(map(str, path)), op, repr(new)[:40], ours, theirs))
    assert disagreements == []
    # the sample exercises both outcomes
    assert tally[True] > 5 and tally[False] > 5, tally


def test_waived_asset_path_validators_agree():
    course = load_fixture("exam-en")
    for asset in course["assets"]:
        del asset["path"]
    assert verdicts(course) == (False, False)
    assert verdicts(course, waived=True) == (True, True)
    course["assets"][0]["path"] = "../escape.svg"  # still checked when present
    assert verdicts(course, waived=True) == (False, False)


@pytest.mark.parametrize("value, accepted", [(20.0, True), (20, True), (20.5, False), (True, False)])
def test_integer_fields_follow_json_schema_integer_semantics(value, accepted):
    course = load_fixture("slice-sv")
    course["metadata"]["estimated_minutes"]["min"] = value
    assert verdicts(course) == (accepted, accepted)


def test_documented_divergence_dollar_before_final_newline():
    course = load_fixture("slice-sv")
    course["course_id"] = course["course_id"] + "\n"
    ours, theirs = verdicts(course)
    assert ours is False and theirs is True  # ECMA-262 semantics versus Python re
    issues = package.content_validator().validate(course)
    assert [(i.code, i.field_path) for i in issues] == [("schema.pattern", "/course_id")]


def test_both_reject_an_unknown_task_kind():
    course = load_fixture("exam-en")
    find(course, "task", "task-ohm-app1")["kind"] = "essay"
    assert verdicts(course) == (False, False)


# ----------------------------------------------------------------- saved progress and backups

STATE_SCHEMA = json.loads((REPO / "docs" / "state-schema.json").read_text(encoding="utf-8"))
MAKE_STATE = """
const { app, makeContext, idGen, T0 } = require('./tests/app/helpers.js');
const cx = makeContext('exam');
const newId = idGen();
const state = app.state.emptyState(cx, T0);
app.tasks.setAnswer(state, cx, 't_num', { kind: 'numeric', raw: '9.81' }, T0 + 1, newId);
app.tasks.finalize(state, cx, 't_num', T0 + 2);
app.attempts.start(state, cx, 'x1', 'timed', 30, T0 + 3, newId);
process.stdout.write(app.state.serialize(state, T0 + 4));
"""


def test_progress_saved_by_the_app_matches_the_documented_format():
    """docs/state-schema.json describes what the guide stores and exports as a backup."""
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    proc = subprocess.run([node, "-e", MAKE_STATE], cwd=REPO, capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr
    state = json.loads(proc.stdout)
    assert len(state["task_attempts"]) == 1 and len(state["assessment_attempts"]) == 1
    errors = [e.message for e in jsonschema.Draft202012Validator(STATE_SCHEMA).iter_errors(state)]
    assert errors == []
    state["task_attempts"][0]["status"] = "handed_in"
    assert not jsonschema.Draft202012Validator(STATE_SCHEMA).is_valid(state)
