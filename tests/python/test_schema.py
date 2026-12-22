"""Strict JSON parsing and schema validation."""
from __future__ import annotations

import json
import re

import pytest

from conftest import check, error_codes, find, load_fixture
from studykit import package
from studykit.issues import Issue, ToolError, pointer
from studykit.jsonio import parse_json_text
from studykit.semantic import validate as semantic_validate


def schema_issues(course):
    return package.content_validator().validate(course)


def _pop(d, key):
    d.pop(key)


SCHEMA_CASES = [
    # (id, fixture, mutation, expected code, expected field_path)
    ("missing-required-field", "slice-sv", lambda c: _pop(c["metadata"], "title"), "schema.required",
     "/metadata/title"),
    ("unsupported-schema-version", "slice-sv", lambda c: c.update(schema_version="2.0.0"), "schema.const",
     "/schema_version"),
    ("unknown-property", "slice-sv", lambda c: c["modules"][0].update(colour="blue"), "schema.additional_property",
     "/modules/0/colour"),
    ("bad-enum", "slice-sv", lambda c: c["metadata"].update(practice_mode="quiz"), "schema.enum",
     "/metadata/practice_mode"),
    ("wrong-type", "slice-sv", lambda c: c.update(course_revision=1), "schema.type", "/course_revision"),
    ("id-pattern", "slice-sv", lambda c: c.update(course_id="Ohms Lag"), "schema.pattern", "/course_id"),
    ("whitespace-only", "slice-sv", lambda c: c["metadata"].update(title="   "), "schema.pattern", "/metadata/title"),
    ("empty-string", "slice-sv", lambda c: c["metadata"].update(title=""), "schema.min_length", "/metadata/title"),
    ("reserved-id", "slice-sv", lambda c: c["objectives"][1].update(id="__proto__"), "schema.not", "/objectives/1/id"),
    ("reserved-observation-field", "exam-en",
     lambda c: c["tasks"][4]["answer_spec"]["observation_fields"].append("constructor"), "schema.not",
     "/tasks/4/answer_spec/observation_fields/3"),
    ("too-long", "slice-sv", lambda c: c["metadata"].update(title="x" * 301), "schema.max_length", "/metadata/title"),
    ("empty-array", "slice-sv", lambda c: c["modules"][0].update(application_task_ids=[]), "schema.min_items",
     "/modules/0/application_task_ids"),
    ("too-many-hints", "slice-sv", lambda c: c["tasks"][0].update(hints_md=["Ledtråd."] * 11), "schema.max_items",
     "/tasks/0/hints_md"),
    ("duplicate-array-item", "slice-sv", lambda c: c["modules"][0].update(objective_ids=["obj-ohm", "obj-ohm"]),
     "schema.unique_items", "/modules/0/objective_ids/1"),
    ("below-minimum", "slice-sv", lambda c: c["metadata"]["estimated_minutes"].update(min=-1), "schema.minimum",
     "/metadata/estimated_minutes/min"),
    ("above-maximum", "exam-en", lambda c: c["assessments"][0].update(default_duration_minutes=601), "schema.maximum",
     "/assessments/0/default_duration_minutes"),
    ("exclusive-minimum", "slice-sv", lambda c: c["tasks"][1]["grading"].update(max_points=0), "schema.minimum",
     "/tasks/1/grading/max_points"),
    ("unknown-label-key", "slice-sv", lambda c: c["ui_labels"].update(modul_n="Modul {n}"), "schema.property_name",
     "/ui_labels/modul_n"),
    ("missing-label-key", "slice-sv", lambda c: _pop(c["ui_labels"], "module_n"), "schema.required",
     "/ui_labels/module_n"),
    # answer_spec and grading must match the task kind
    ("answer-spec-shape", "slice-sv", lambda c: c["tasks"][1].update(answer_spec={"max_characters": 500}),
     "schema.required", "/tasks/1/answer_spec/options"),
    ("answer-spec-extra", "slice-sv", lambda c: c["tasks"][1].update(answer_spec={"max_characters": 500}),
     "schema.additional_property", "/tasks/1/answer_spec/max_characters"),
    ("grading-method", "slice-sv", lambda c: c["tasks"][3]["grading"].update(method="automatic"), "schema.const",
     "/tasks/3/grading/method"),
    ("rule-type", "slice-sv", lambda c: c["tasks"][1]["grading"]["rule"].update(type="numeric"), "schema.const",
     "/tasks/1/grading/rule/type"),
    ("numeric-spec", "slice-sv", lambda c: _pop(c["tasks"][0]["answer_spec"], "unit_label"), "schema.required",
     "/tasks/0/answer_spec/unit_label"),
    ("root-not-object", "slice-sv", lambda c: None, None, None),
    # content rules that the schema enforces
    ("revision-form", "slice-sv", lambda c: c.update(course_revision="1.0"), "schema.pattern", "/course_revision"),
    ("no-objectives", "slice-sv", lambda c: c.update(objectives=[]), "schema.min_items", "/objectives"),
    ("no-modules", "slice-sv", lambda c: c.update(modules=[]), "schema.min_items", "/modules"),
    ("preferences-extra-property", "slice-sv", lambda c: c["preferences_applied"].update(language="sv"),
     "schema.additional_property", "/preferences_applied/language"),
    ("explanation-style", "slice-sv", lambda c: c["preferences_applied"].update(explanation_style="visual"),
     "schema.enum", "/preferences_applied/explanation_style"),
    ("learner-level", "slice-sv", lambda c: c["metadata"].update(learner_level="expert"), "schema.enum",
     "/metadata/learner_level"),
    ("material-policy", "slice-sv", lambda c: c["metadata"].update(material_policy="anything"), "schema.enum",
     "/metadata/material_policy"),
    ("language-tag", "slice-sv", lambda c: c["metadata"].update(language="Swedish"), "schema.pattern",
     "/metadata/language"),
    ("curriculum-course-name", "slice-sv", lambda c: c["metadata"].update(curriculum={
        "country": None, "program": None, "course_name": "", "syllabus_version": None, "source_ids": [],
        "alignment_note_md": "Checked against the attached syllabus."}), "schema.min_length",
     "/metadata/curriculum/course_name"),
    ("no-success-criteria", "slice-sv", lambda c: c["objectives"][0].update(success_criteria=[]), "schema.min_items",
     "/objectives/0/success_criteria"),
    ("source-kind", "slice-sv", lambda c: c["sources"][0].update(kind="book"), "schema.enum", "/sources/0/kind"),
    ("source-status", "slice-sv", lambda c: c["sources"][0].update(status="checked"), "schema.enum",
     "/sources/0/status"),
    ("accessed-on-format", "slice-sv", lambda c: c["sources"][0].update(accessed_on="3 December 2026"),
     "schema.pattern", "/sources/0/accessed_on"),
    ("asset-media-type", "exam-en", lambda c: c["assets"][0].update(mime_type="image/bmp"), "schema.enum",
     "/assets/0/mime_type"),
    ("asset-remote-path", "exam-en", lambda c: c["assets"][0].update(path="https://example.com/a.svg"),
     "schema.pattern", "/assets/0/path"),
    ("asset-traversal-path", "exam-en", lambda c: c["assets"][0].update(path="../a.svg"), "schema.pattern",
     "/assets/0/path"),
    ("asset-without-alt-text", "exam-en", lambda c: c["assets"][0].update(alt_text="  "), "schema.pattern",
     "/assets/0/alt_text"),
    ("no-theory-sections", "slice-sv", lambda c: c["modules"][0].update(theory_sections=[]), "schema.min_items",
     "/modules/0/theory_sections"),
    ("no-teach-back-items", "slice-sv", lambda c: c["modules"][0].update(teach_back_items=[]), "schema.min_items",
     "/modules/0/teach_back_items"),
    ("task-without-objectives", "slice-sv", lambda c: c["tasks"][0].update(objective_ids=[]), "schema.min_items",
     "/tasks/0/objective_ids"),
    ("task-role", "slice-sv", lambda c: c["tasks"][0].update(role="homework"), "schema.enum", "/tasks/0/role"),
    ("one-option", "slice-sv",
     lambda c: c["tasks"][1]["answer_spec"].update(options=c["tasks"][1]["answer_spec"]["options"][:1]),
     "schema.min_items", "/tasks/1/answer_spec/options"),
    ("no-correct-option", "exam-en", lambda c: c["tasks"][1]["grading"]["rule"].update(correct_option_ids=[]),
     "schema.min_items", "/tasks/1/grading/rule/correct_option_ids"),
    ("max-characters-positive", "slice-sv", lambda c: c["tasks"][3]["answer_spec"].update(max_characters=0),
     "schema.minimum", "/tasks/3/answer_spec/max_characters"),
    ("negative-absolute-tolerance", "slice-sv",
     lambda c: c["tasks"][0]["grading"]["rule"].update(absolute_tolerance=-0.01), "schema.minimum",
     "/tasks/0/grading/rule/absolute_tolerance"),
    ("negative-relative-tolerance", "slice-sv",
     lambda c: c["tasks"][0]["grading"]["rule"].update(relative_tolerance=-0.1), "schema.minimum",
     "/tasks/0/grading/rule/relative_tolerance"),
    ("expected-out-of-range", "slice-sv", lambda c: c["tasks"][0]["grading"]["rule"].update(expected=1e301),
     "schema.maximum", "/tasks/0/grading/rule/expected"),
    ("negative-points", "slice-sv", lambda c: c["tasks"][1]["grading"].update(max_points=-1), "schema.minimum",
     "/tasks/1/grading/max_points"),
    ("manual-points", "slice-sv", lambda c: c["tasks"][3]["grading"].update(max_points=5),
     "schema.additional_property", "/tasks/3/grading/max_points"),
    ("milestone-rubric-without-criteria", "project-en",  # tasks[8] is the milestone task-ms-plan
     lambda c: c["tasks"][8]["grading"]["rubric"].update(criteria=[]), "schema.min_items",
     "/tasks/8/grading/rubric/criteria"),
    ("rubric-level-empty", "slice-sv", lambda c: c["tasks"][3]["grading"]["rubric"]["criteria"][0].update(
        meets_goal=""), "schema.min_length", "/tasks/3/grading/rubric/criteria/0/meets_goal"),
    ("zero-duration", "exam-en", lambda c: c["assessments"][0].update(default_duration_minutes=0), "schema.minimum",
     "/assessments/0/default_duration_minutes"),
    ("no-milestones", "project-en", lambda c: c["project_brief"].update(milestone_task_ids=[]), "schema.min_items",
     "/project_brief/milestone_task_ids"),
]


@pytest.mark.parametrize("case", [c for c in SCHEMA_CASES if c[3]], ids=lambda c: c[0])
def test_schema_error_code_and_path(case):
    _, fixture, mutate, code, path = case
    course = load_fixture(fixture)
    mutate(course)
    issues = schema_issues(course)
    found = [(i.code, i.field_path) for i in issues]
    assert (code, path) in found, found


def test_valid_fixtures_have_no_schema_issues():
    for name in ("slice-sv", "exam-en", "project-en"):
        assert schema_issues(load_fixture(name)) == []


def test_root_must_be_object():
    issues = package.content_validator().validate([])
    assert [(i.code, i.field_path) for i in issues] == [("schema.type", "")]


def test_error_objects_have_the_documented_shape():
    course = load_fixture("exam-en")
    course["metadata"]["practice_mode"] = "quiz"
    find(course, "task", "task-ohm-app1")["kind"] = "essay"
    course["modules"][1]["unexpected"] = True
    issues = schema_issues(course)
    assert len(issues) >= 3
    for i in issues:
        d = i.to_dict()
        assert set(d) == {"code", "object_id", "field_path", "message"}
        assert re.fullmatch(r"[a-z]+\.[a-z_]+", d["code"])
        assert d["field_path"] == "" or d["field_path"].startswith("/")
        assert d["object_id"] is None or isinstance(d["object_id"], str)
        assert d["message"] and "\n" not in d["message"]
    ids = {i.field_path: i.object_id for i in issues}
    assert ids["/tasks/3/kind"] == "task-ohm-app1"  # nearest enclosing object with an id
    assert ids["/modules/1/unexpected"] == "mod-networks"


def test_json_pointer_escapes_rfc6901():
    assert pointer(["a/b", "c~d", 0]) == "/a~1b/c~0d/0"
    assert pointer([]) == ""


def test_unknown_property_suggests_the_closest_name():
    course = load_fixture("slice-sv")
    course["metadata"]["titel"] = "x"
    [issue] = [i for i in schema_issues(course) if i.code == "schema.additional_property"]
    assert 'did you mean "title"' in issue.message


def test_many_missing_properties_are_one_error():
    course = load_fixture("slice-sv")
    for key in ("title", "subject", "scope_md", "prerequisites_md", "required_resources_md", "how_to_study_md"):
        del course["metadata"][key]
    issues = [i for i in schema_issues(course) if i.code == "schema.required"]
    assert len(issues) == 1 and issues[0].message.startswith("6 required properties are missing")


def test_discriminator_mismatch_stops_dependent_checks():
    """A wrong grading.method reports the discriminator only, not every property that depends on it."""
    course = load_fixture("slice-sv")
    course["tasks"][3]["grading"] = {"method": "automatic", "max_points": 1,
                                     "rule": {"type": "numeric", "expected": 1, "absolute_tolerance": 0,
                                              "relative_tolerance": 0}}
    issues = schema_issues(course)
    assert [(i.code, i.field_path) for i in issues] == [("schema.const", "/tasks/3/grading/method")]


@pytest.mark.parametrize("name", ["__proto__", "constructor", "prototype"])
def test_reserved_observation_field_name_is_rejected_d033(name):
    """Observation names become state map keys, so the reserved names are rejected like reserved IDs."""
    course = load_fixture("exam-en")
    task = find(course, "task", "task-measure-app")
    index = course["tasks"].index(task)
    assert task["kind"] == "practical_evidence"
    task["answer_spec"]["observation_fields"].insert(1, name)
    issues = schema_issues(course)
    assert [(i.code, i.field_path, i.object_id) for i in issues] == [
        ("schema.not", f"/tasks/{index}/answer_spec/observation_fields/1", "task-measure-app")]
    assert f'"{name}" is reserved' in issues[0].message
    assert '"constructor", "prototype", "__proto__"' in issues[0].message
    # the full content check (validate_study.py --content) reports the same single error
    result = check(course)
    assert [(i.code, i.field_path) for i in result.errors] == [
        ("schema.not", f"/tasks/{index}/answer_spec/observation_fields/1")]


def test_every_reserved_observation_field_name_is_reported():
    course = load_fixture("exam-en")
    task = find(course, "task", "task-measure-app")
    index = course["tasks"].index(task)
    task["answer_spec"]["observation_fields"] = ["Voltage (V)", "__proto__", "constructor", "prototype"]
    issues = schema_issues(course)
    assert [(i.code, i.field_path) for i in issues] == [
        ("schema.not", f"/tasks/{index}/answer_spec/observation_fields/{n}") for n in (1, 2, 3)]


def test_observation_names_that_only_resemble_reserved_words_are_allowed():
    course = load_fixture("exam-en")
    find(course, "task", "task-measure-app")["answer_spec"]["observation_fields"] = [
        "Constructor", "prototype voltage (V)", "__proto"]
    assert schema_issues(course) == []


def test_duplicate_id_is_reported_by_the_semantic_checks():
    course = load_fixture("slice-sv")
    course["modules"][0]["teach_back_items"][0]["id"] = "th-samband"
    issues = semantic_validate(course)
    assert error_codes(issues) == {"semantic.duplicate_id"}
    [dup] = [i for i in issues if i.code == "semantic.duplicate_id"]
    assert dup.field_path == "/modules/0/teach_back_items/0/id"


@pytest.mark.parametrize("text, code", [
    ('{"a": NaN}', "json.non_finite"),
    ('{"a": Infinity}', "json.non_finite"),
    ('{"a": -Infinity}', "json.non_finite"),
    ('{"a": 1e400}', "json.non_finite"),
    ('{"a": 1, "a": 2}', "json.duplicate_key"),
    ('{"a": {"b": 1, "b": 1}}', "json.duplicate_key"),
    ('{"a": 1,}', "json.syntax"),
    ("[1, 2]", "json.not_object"),
    ('{"a": "\\ud800"}', None),  # lone surrogate: rejected by some JSON stage, see below
])
def test_strict_json_parsing(text, code):
    with pytest.raises(ToolError) as info:
        parse_json_text(text)
    codes = {i.code for i in info.value.issues}
    assert info.value.exit_code == 1
    if code:
        assert code in codes
    for i in info.value.issues:
        assert isinstance(i, Issue)


def test_duplicate_key_message_names_the_key_and_line():
    text = '{\n  "title": "a",\n  "title": "b"\n}'
    with pytest.raises(ToolError) as info:
        parse_json_text(text)
    [issue] = info.value.issues
    assert issue.code == "json.duplicate_key"
    assert '"title"' in issue.message


def test_oversized_json_file_is_rejected_before_parsing(tmp_path):
    from studykit.jsonio import MAX_JSON_BYTES
    from studykit.pipeline import validate_content

    path = tmp_path / "huge.json"
    with open(path, "wb") as fh:
        fh.write(b"{}")
        fh.truncate(MAX_JSON_BYTES + 1)  # sparse file: no disk space needed
    result = validate_content(str(path), None)
    assert [(i.code, i.field_path) for i in result.errors] == [("json.too_large", "")]
    assert "20 MiB" in result.errors[0].message


def test_strict_parse_accepts_valid_fixture_text():
    from conftest import FIXTURES

    data = parse_json_text((FIXTURES / "exam-en.json").read_text(encoding="utf-8"))
    assert data["course_id"] == "dc-circuits-exam"
    assert json.loads((FIXTURES / "exam-en.json").read_text(encoding="utf-8")) == data
