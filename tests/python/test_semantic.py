"""References, prerequisites, core-objective coverage and module structure."""
from __future__ import annotations

import copy
import json

import pytest

from conftest import REPO, error_codes, find, load_fixture, warning_codes
from studykit import package
from studykit.semantic import option_length, word_count
from studykit.semantic import validate as semantic_validate


def sem(course):
    return semantic_validate(course, package.label_registry())


def test_valid_fixtures_have_no_semantic_issues():
    for name in ("slice-sv", "exam-en", "project-en"):
        issues = sem(load_fixture(name))
        assert issues == [], [i.line() for i in issues]


def _set(obj, **kw):
    obj.update(kw)


SEMANTIC_CASES = [
    # (id, fixture, mutation, expected code, expected field_path or None)
    ("broken-reference", "slice-sv",
     lambda c: _set(find(c, "task", "task-kontroll-strom"), theory_section_ids=["th-sambnd"]),
     "semantic.broken_reference", "/tasks/0/theory_section_ids/0"),
    ("wrong-reference-type", "slice-sv",
     lambda c: _set(find(c, "task", "task-kontroll-strom"), theory_section_ids=["tb-ohm"]),
     "semantic.wrong_reference_type", "/tasks/0/theory_section_ids/0"),
    ("broken-module-reference", "exam-en", lambda c: _set(find(c, "task", "task-ohm-mc1"), module_id="mod-missing"),
     "semantic.broken_reference", "/tasks/0/module_id"),
    ("broken-recall-reference", "exam-en",
     lambda c: c["modules"][1]["recall_task_ids"].append("task-nowhere"),
     "semantic.broken_reference", "/modules/1/recall_task_ids/1"),
    ("broken-asset-reference", "exam-en", lambda c: find(c, "section", "th-ohm")["asset_ids"].append("asset-missing"),
     "semantic.broken_reference", "/modules/0/theory_sections/0/asset_ids/0"),
    ("objective-cycle", "slice-sv",
     lambda c: (_set(find(c, "objective", "obj-ohm"), prerequisite_objective_ids=["obj-prefix"]),
                _set(find(c, "objective", "obj-prefix"), prerequisite_objective_ids=["obj-ohm"])),
     "semantic.prerequisite_cycle", None),
    ("objective-self-cycle", "slice-sv",
     lambda c: _set(find(c, "objective", "obj-ohm"), prerequisite_objective_ids=["obj-ohm"]),
     "semantic.prerequisite_cycle", "/objectives/0/prerequisite_objective_ids/0"),
    ("module-cycle", "exam-en", lambda c: _set(find(c, "module", "mod-ohm"), prerequisite_module_ids=["mod-networks"]),
     "semantic.prerequisite_cycle", None),
    ("module-order", "exam-en", lambda c: c["modules"].reverse(), "semantic.prerequisite_order",
     "/modules/0/prerequisite_module_ids/0"),
    ("core-without-theory", "slice-sv", lambda c: _set(find(c, "section", "th-samband"), objective_ids=["obj-prefix"]),
     "semantic.core_objective_without_theory", "/objectives/0"),
    ("core-without-teach-back", "slice-sv",
     lambda c: _set(c["modules"][0]["teach_back_items"][0], objective_ids=["obj-prefix"]),
     "semantic.core_objective_without_teach_back", "/objectives/0"),
    ("core-without-application", "slice-sv",
     lambda c: (_set(find(c, "task", "task-ovning-val"), objective_ids=["obj-prefix"]),
                _set(find(c, "task", "task-ovning-forklara"), objective_ids=["obj-prefix"])),
     "semantic.core_objective_without_application", "/objectives/0"),
    ("module-missing-teach-back-stage", "slice-sv", lambda c: _set(c["modules"][0], teach_back_items=[]),
     "semantic.core_objective_without_teach_back", "/objectives/0"),
    ("task-unplaced", "slice-sv",
     lambda c: [s["microcheck_task_ids"].remove("task-kontroll-prefix") for s in c["modules"][0]["theory_sections"]
                if "task-kontroll-prefix" in s["microcheck_task_ids"]],
     "semantic.task_unplaced", "/tasks/1"),
    ("duplicate-option-id", "slice-sv",
     lambda c: _set(find(c, "task", "task-kontroll-prefix")["answer_spec"]["options"][1], id="opt-a"),
     "semantic.duplicate_option_id", "/tasks/1/answer_spec/options/1/id"),
    ("correct-option-unknown", "slice-sv",
     lambda c: _set(find(c, "task", "task-ovning-val")["grading"]["rule"], correct_option_id="opt-tre"),
     "semantic.correct_option_unknown", "/tasks/2/grading/rule/correct_option_id"),
    ("correct-options-unknown", "exam-en",
     lambda c: find(c, "task", "task-power-mc")["grading"]["rule"]["correct_option_ids"].append("opt-zz"),
     "semantic.correct_option_unknown", "/tasks/1/grading/rule/correct_option_ids/3"),
    ("unverified-source", "exam-en", lambda c: find(c, "task", "task-ohm-app1")["source_ids"].append("src-wikipedia-ohm"),
     "semantic.unverified_source", "/tasks/3/source_ids/1"),
    ("unverified-source-in-theory", "exam-en",
     lambda c: find(c, "section", "th-ohm")["source_ids"].append("src-wikipedia-ohm"),
     "semantic.unverified_source", "/modules/0/theory_sections/0/source_ids/2"),
    ("minutes-range", "slice-sv", lambda c: _set(c["modules"][0], estimated_minutes={"min": 80, "max": 20}),
     "semantic.minutes_range", "/modules/0/estimated_minutes"),
    ("label-placeholders", "slice-sv", lambda c: c["ui_labels"].update(module_n="Modul"),
     "semantic.label_placeholders", "/ui_labels/module_n"),
    ("label-extra-placeholder", "slice-sv", lambda c: c["ui_labels"].update(overview="Översikt {n}"),
     "semantic.label_placeholders", "/ui_labels/overview"),
    ("placeholder-todo", "slice-sv", lambda c: _set(c["tasks"][0], solution_md="TODO"),
     "semantic.placeholder_text", "/tasks/0/solution_md"),
    ("placeholder-ellipsis", "slice-sv", lambda c: _set(c["metadata"], scope_md="..."),
     "semantic.placeholder_text", "/metadata/scope_md"),
    ("placeholder-insert", "exam-en", lambda c: _set(find(c, "section", "th-power"), body_md="[Insert the power rules]"),
     "semantic.placeholder_text", "/modules/0/theory_sections/1/body_md"),
    ("asset-unused", "exam-en", lambda c: _set(find(c, "section", "th-measure"), asset_ids=[]),
     "semantic.asset_unused", "/assets/1"),
    ("asset-kind-mismatch", "exam-en", lambda c: _set(c["assets"][0], mime_type="image/png"),
     "semantic.asset_kind_mismatch", "/assets/0/mime_type"),
    ("exam-task-as-recall", "exam-en", lambda c: find(c, "module", "mod-networks")["recall_task_ids"].append(
        "task-final-1"), "semantic.exam_task_misplaced", "/modules/1/recall_task_ids/1"),
    # at least two unique options (the same text twice, apart from runs of white space)
    ("duplicate-option-label", "slice-sv",
     lambda c: _set(find(c, "task", "task-kontroll-prefix")["answer_spec"]["options"][2], label_md=" 0,25  A "),
     "semantic.duplicate_option_label", "/tasks/1/answer_spec/options/2/label_md"),
    # url is nullable only for supplied sources, file_name only for web and text sources
    ("web-source-without-url", "exam-en", lambda c: _set(find(c, "source", "src-nist-si"), url=None),
     "semantic.source_url_missing", "/sources/2/url"),
    ("file-source-without-file-name", "exam-en", lambda c: _set(find(c, "source", "src-lab-handout"), file_name=None),
     "semantic.source_file_name_missing", "/sources/3/file_name"),
    # no provider-specific citation tokens
    ("citation-token", "exam-en",
     lambda c: find(c, "section", "th-power").update(body_md=find(c, "section", "th-power")["body_md"]
                                                     + ' <cite index="2-1">P = V I</cite>'),
     "semantic.citation_token", "/modules/0/theory_sections/1/body_md"),
]


@pytest.mark.parametrize("case", SEMANTIC_CASES, ids=lambda c: c[0])
def test_semantic_error(case):
    _, fixture, mutate, code, path = case
    course = load_fixture(fixture)
    mutate(course)
    issues = sem(course)
    assert code in error_codes(issues), [i.line() for i in issues]
    if path is not None:
        assert path in {i.field_path for i in issues if i.code == code}, [i.line() for i in issues if i.code == code]


def test_broken_reference_suggests_a_close_id():
    course = load_fixture("slice-sv")
    find(course, "task", "task-kontroll-strom")["theory_section_ids"] = ["th-sambnd"]
    [issue] = [i for i in sem(course) if i.code == "semantic.broken_reference"]
    assert '"th-samband"' in issue.message and issue.object_id == "task-kontroll-strom"


def test_cycle_message_shows_the_chain_once():
    course = load_fixture("exam-en")
    find(course, "module", "mod-ohm")["prerequisite_module_ids"] = ["mod-networks"]
    issues = sem(course)
    cycles = [i for i in issues if i.code == "semantic.prerequisite_cycle"]
    assert len(cycles) == 1
    assert "mod-ohm -> mod-networks -> mod-ohm" in cycles[0].message or \
        "mod-networks -> mod-ohm -> mod-networks" in cycles[0].message
    # the back edge of the cycle is not reported a second time as an ordering problem
    assert "semantic.prerequisite_order" not in error_codes(issues)


def test_a_later_module_may_recall_tasks_of_an_earlier_one():
    course = load_fixture("exam-en")
    mod2 = find(course, "module", "mod-networks")
    mod2["recall_task_ids"].append("task-ohm-app1")  # application task of module 1, recalled in module 2
    issues = sem(course)
    assert error_codes(issues) == set(), [i.line() for i in issues]
    assert "semantic.task_home_module" not in warning_codes(issues)


def test_objective_order_and_untaught_are_warnings():
    course = load_fixture("exam-en")
    find(course, "objective", "obj-power")["prerequisite_objective_ids"] = ["obj-series"]  # taught later
    issues = sem(course)
    assert error_codes(issues) == set()
    assert "semantic.objective_order" in warning_codes(issues)


def test_role_slot_mismatch_is_a_warning():
    course = load_fixture("slice-sv")
    find(course, "task", "task-kontroll-prefix")["role"] = "application"  # listed as a check
    issues = sem(course)
    assert error_codes(issues) == set()
    assert "semantic.role_slot_mismatch" in warning_codes(issues)


def test_task_home_module_is_a_warning():
    course = load_fixture("exam-en")
    find(course, "task", "task-series-app")["module_id"] = "mod-ohm"
    issues = sem(course)
    assert error_codes(issues) == set()
    assert "semantic.task_home_module" in warning_codes(issues)


def test_semantic_checks_survive_schema_invalid_input():
    course = load_fixture("exam-en")
    course["modules"][0]["theory_sections"] = "not a list"
    course["tasks"][2] = 42
    course["assessments"] = None
    issues = semantic_validate(course, package.label_registry(), schema_ok=False)
    assert all(i.code.startswith("semantic.") for i in issues)


def test_objective_untaught_is_a_warning():
    course = load_fixture("exam-en")
    assert not find(course, "objective", "obj-code")["core"]
    find(course, "module", "mod-networks")["objective_ids"].remove("obj-code")
    issues = sem(course)
    assert "semantic.objective_untaught" not in warning_codes(issues)  # still taught by a theory section
    for module in course["modules"]:
        for section in module["theory_sections"]:
            if "obj-code" in section["objective_ids"]:
                section["objective_ids"].remove("obj-code")
    issues = sem(course)
    assert error_codes(issues) == set()
    [untaught] = [i for i in issues if i.code == "semantic.objective_untaught"]
    assert untaught.object_id == "obj-code" and untaught.field_path == "/objectives/5"


def test_non_finite_numbers_are_reported_for_in_memory_input():
    """The strict JSON loader rejects NaN and Infinity; in-memory callers get a semantic error instead."""
    course = load_fixture("slice-sv")
    find(course, "task", "task-kontroll-strom")["grading"]["rule"]["expected"] = float("inf")
    issues = sem(course)
    assert ("semantic.non_finite_number", "/tasks/0/grading/rule/expected") in {(i.code, i.field_path) for i in issues}


def test_a_check_that_cannot_run_on_schema_invalid_input_is_reported(monkeypatch):
    from studykit import semantic

    def broken(ctx):
        raise TypeError("unexpected shape")

    monkeypatch.setattr(semantic, "CHECKS", [("example check", broken)])
    issues = semantic_validate(load_fixture("slice-sv"), package.label_registry(), schema_ok=False)
    assert [(i.code, i.is_error) for i in issues] == [("semantic.skipped", False)]
    assert "example check" in issues[0].message
    # on schema-valid input a crashing check is a defect and is not hidden
    with pytest.raises(TypeError):
        semantic_validate(load_fixture("slice-sv"), package.label_registry(), schema_ok=True)


# ------------------------------------------------- objective teaching order
def test_objective_order_names_the_module_that_teaches_the_prerequisite():
    course = load_fixture("exam-en")
    find(course, "objective", "obj-power")["prerequisite_objective_ids"] = ["obj-series"]  # module 2, obj-power module 1
    [issue] = [i for i in sem(course) if i.code == "semantic.objective_order"]
    assert (issue.object_id, issue.field_path) == ("obj-power", "/objectives/1/prerequisite_objective_ids/0")
    assert "module 2" in issue.message and "module 1" in issue.message


def test_objective_order_within_a_module_follows_the_theory_sections():
    """A prerequisite first taught in a later theory section of the same module gets the same warning."""
    course = load_fixture("exam-en")
    find(course, "objective", "obj-series")["prerequisite_objective_ids"] = ["obj-ohm", "obj-parallel"]
    issues = sem(course)
    assert error_codes(issues) == set(), [i.line() for i in issues]
    [issue] = [i for i in issues if i.code == "semantic.objective_order"]
    assert not issue.is_error
    assert (issue.object_id, issue.field_path) == ("obj-series", "/objectives/3/prerequisite_objective_ids/1")
    assert '"th-parallel"' in issue.message and '"th-series"' in issue.message and "module 2" in issue.message


def test_objective_order_accepts_earlier_and_shared_sections():
    course = load_fixture("exam-en")
    # obj-code (third section) depends on obj-series and obj-parallel (first and second section): no warning
    assert find(course, "objective", "obj-code")["prerequisite_objective_ids"] == ["obj-series", "obj-parallel"]
    assert "semantic.objective_order" not in warning_codes(sem(course))
    # a prerequisite first taught in the same section as the objective is fine as well
    find(course, "section", "th-series")["objective_ids"] = ["obj-series", "obj-parallel"]
    find(course, "objective", "obj-series")["prerequisite_objective_ids"] = ["obj-parallel"]
    issues = sem(course)
    assert issues == [], [i.line() for i in issues]


# ------------------------------------------------- label language
@pytest.mark.parametrize("fixture, other, name", [("exam-en", "sv", "Swedish"), ("slice-sv", "en", "English")])
def test_labels_in_another_language_are_a_warning(fixture, other, name):
    course = load_fixture(fixture)
    course["ui_labels"] = dict(package.ui_labels()["baseline"][other])
    issues = sem(course)
    assert error_codes(issues) == set(), [i.line() for i in issues]
    [issue] = [i for i in issues if i.code == "semantic.labels_language"]
    assert (issue.object_id, issue.field_path) == (course["course_id"], "/ui_labels")
    assert f"{name} baseline" in issue.message and f'"{course["metadata"]["language"]}"' in issue.message


def test_english_labels_in_a_course_without_a_baseline_language_are_a_warning():
    course = load_fixture("exam-en")
    course["metadata"]["language"] = "de"
    [issue] = [i for i in sem(course) if i.code == "semantic.labels_language"]
    assert "English baseline" in issue.message


def test_regional_tags_and_a_few_borrowed_labels_are_accepted():
    course = load_fixture("exam-en")
    course["metadata"]["language"] = "en-GB"
    swedish = package.ui_labels()["baseline"]["sv"]
    for key in list(course["ui_labels"])[:10]:
        course["ui_labels"][key] = swedish[key]
    issues = sem(course)
    assert "semantic.labels_language" not in warning_codes(issues), [i.line() for i in issues]


# ------------------------------------------------- citation tokens
CITATION_TOKENS = [
    '<cite index="4-1">the current is proportional</cite>',
    "【4†source】",
    "citeturn0search3",
    "citeturn0search3",
    "[cite: 3]",
    "[cite_start]",
]


@pytest.mark.parametrize("token", CITATION_TOKENS, ids=range(len(CITATION_TOKENS)))
def test_citation_tokens_are_errors_with_their_path(token):
    course = load_fixture("exam-en")
    section = find(course, "section", "th-ohm")
    section["body_md"] += f"\n\nThe current is proportional to the voltage. {token}"
    issues = sem(course)
    found = [(i.object_id, i.field_path) for i in issues if i.code == "semantic.citation_token"]
    assert found == [("th-ohm", "/modules/0/theory_sections/0/body_md")], [i.line() for i in issues]


def test_citation_tokens_in_code_and_ordinary_citations_are_allowed():
    course = load_fixture("exam-en")
    section = find(course, "section", "th-ohm")
    section["body_md"] += ('\n\nA chat tool may print `<cite index="1-2">` or `[cite: 3]`; cite your sources [1].'
                           "\n\n```text\nciteturn0search3 [cite_start]\n```")
    issues = sem(course)
    assert issues == [], [i.line() for i in issues]


def test_citation_tokens_are_found_in_every_learner_facing_text():
    course = load_fixture("project-en")
    criterion = find(course, "task", "task-ms-plan")["grading"]["rubric"]["criteria"][0]
    criterion["meets_goal"] += " [cite: 2]"
    course["limitations"].append("The LED values were checked against the datasheet citeturn1view0.")
    issues = [i for i in sem(course) if i.code == "semantic.citation_token"]
    task_index = [t["id"] for t in course["tasks"]].index("task-ms-plan")
    assert {(i.object_id, i.field_path) for i in issues} == {
        (criterion["id"], f"/tasks/{task_index}/grading/rubric/criteria/0/meets_goal"),
        (course["course_id"], f"/limitations/{len(course['limitations']) - 1}"),
    }


# ------------------------------------------------- choice options and sources
def test_option_texts_that_differ_only_in_case_are_allowed():
    """Case can matter in code options (`x` and `X`), so only the same text apart from white space is a duplicate."""
    course = load_fixture("exam-en")
    options = find(course, "task", "task-power-mc")["answer_spec"]["options"]
    assert options[0]["label_md"] == "`V · I`"
    options[1]["label_md"] = "`v · i`"
    issues = sem(course)
    assert issues == [], [i.line() for i in issues]


def test_duplicate_option_label_message_names_both_options():
    course = load_fixture("slice-sv")
    find(course, "task", "task-kontroll-prefix")["answer_spec"]["options"][3]["label_md"] = "2,5 A"
    [issue] = [i for i in sem(course) if i.code == "semantic.duplicate_option_label"]
    assert issue.object_id == "task-kontroll-prefix" and "option 3" in issue.message and "option 1" in issue.message


def test_source_fields_follow_the_source_kind():
    course = load_fixture("exam-en")
    note = find(course, "source", "src-course-note")
    assert note["kind"] == "provided_text" and note["url"] is None and note["file_name"] is None
    find(course, "source", "src-lab-handout")["url"] = "https://example.org/lab-handout.txt"  # a supplied file may have one
    find(course, "source", "src-nist-si")["file_name"] = "si-units.html"  # nullable, not forbidden, for web sources
    issues = sem(course)
    assert issues == [], [i.line() for i in issues]


def test_curriculum_and_asset_evidence_cannot_cite_unverified_sources():
    course = load_fixture("exam-en")
    course["metadata"]["curriculum"] = {
        "country": None, "program": None, "course_name": "DC circuits", "syllabus_version": None,
        "source_ids": ["src-wikipedia-ohm"], "alignment_note_md": "Checked against the attached course plan."}
    asset = course["assets"][0]
    asset["source_ids"].append("src-wikipedia-ohm")
    issues = [i for i in sem(course) if i.code == "semantic.unverified_source"]
    assert {(i.object_id, i.field_path) for i in issues} == {
        (course["course_id"], "/metadata/curriculum/source_ids/0"),
        (asset["id"], f"/assets/0/source_ids/{len(asset['source_ids']) - 1}")}


# ------------------------------------------------- recall retrieves earlier modules
def test_recall_of_the_modules_own_content_is_a_warning():
    course = load_fixture("exam-en")
    find(course, "module", "mod-networks")["recall_task_ids"].append("task-series-app")  # obj-series: module 2
    issues = sem(course)
    assert error_codes(issues) == set(), [i.line() for i in issues]
    [issue] = [i for i in issues if i.code == "semantic.recall_not_earlier"]
    assert not issue.is_error
    assert (issue.object_id, issue.field_path) == ("mod-networks", "/modules/1/recall_task_ids/1")
    assert '"task-series-app"' in issue.message and "module 2" in issue.message


def test_recall_in_the_first_module_is_a_warning():
    course = load_fixture("exam-en")
    find(course, "module", "mod-ohm")["recall_task_ids"] = ["task-recall-ohm"]
    issues = sem(course)
    assert error_codes(issues) == set(), [i.line() for i in issues]
    [issue] = [i for i in issues if i.code == "semantic.recall_not_earlier"]
    assert (issue.object_id, issue.field_path) == ("mod-ohm", "/modules/0/recall_task_ids/0")
    assert "first module" in issue.message


def test_recall_combining_earlier_and_new_objectives_is_accepted():
    course = load_fixture("exam-en")
    find(course, "task", "task-recall-ohm")["objective_ids"] = ["obj-ohm", "obj-series"]
    issues = sem(course)
    assert issues == [], [i.line() for i in issues]


# ------------------------------------------------- notation nothing renders
NOTATION_CASES = [
    ("$$P = I^2 R$$", "LaTeX math"),
    ("Ohm's law in fraction form: $I = \\frac{V}{R}$.", "LaTeX math"),
    ("The resistance is 10 \\Omega.", "LaTeX math"),
    ("The power is $P = I^2 R$.", "LaTeX math"),
    ("```mermaid\ngraph LR\n  A --> B\n```", "mermaid code block"),
    ("```math\nP = I^2 R\n```", "math code block"),
]


@pytest.mark.parametrize("text, what", NOTATION_CASES, ids=range(len(NOTATION_CASES)))
def test_unrendered_notation_is_a_warning(text, what):
    course = load_fixture("exam-en")
    find(course, "section", "th-power")["body_md"] += "\n\n" + text + "\n"
    issues = sem(course)
    assert error_codes(issues) == set(), [i.line() for i in issues]
    [issue] = [i for i in issues if i.code == "semantic.unrendered_notation"]
    assert not issue.is_error
    assert (issue.object_id, issue.field_path) == ("th-power", "/modules/0/theory_sections/1/body_md")
    assert what in issue.message


def test_plain_formulas_code_and_prices_are_not_unrendered_notation():
    course = load_fixture("exam-en")
    find(course, "section", "th-power")["body_md"] += (
        "\n\nP = I² · R, and a resistor costs $2 while a kit costs $15. In LaTeX you would write `\\frac{V}{R}`:"
        "\n\n```latex\nI = \\frac{V}{R}\n```\n\nIn Python, `print(f\"{x:.2f} $\")` prints a price.\n")
    issues = sem(course)
    assert issues == [], [i.line() for i in issues]


# ------------------------------------------------- answer keys give nothing away (warnings)
NEW_CODES = ("semantic.choice_key_position", "semantic.choice_key_longest", "semantic.exam_without_practice",
             "semantic.estimate_below_figures")
SHIPPED_COURSES = [REPO / "study" / "assets" / "example-course.json"]


def only(issues, code):
    return [i for i in issues if i.code == code]


def move_option(task, option_id, position):
    """Move one option to a position (counted from 0); the ID stays with its text."""
    options = task["answer_spec"]["options"]
    options.insert(position, options.pop([o["id"] for o in options].index(option_id)))


def make_numeric(task, expected):
    """Turn a choice task into a numeric one, so that the course has one choice task fewer."""
    task.update(kind="numeric", answer_spec={"unit_label": None, "allow_scientific_notation": False},
                grading={"method": "automatic", "max_points": 1,
                         "rule": {"type": "numeric", "expected": expected, "absolute_tolerance": 0,
                                  "relative_tolerance": 0}})


def choice_course(single=(), multiple=(), labels=None):
    """A minimal course object for the key checks: one single-choice task per key position in ``single``, one
    multiple-choice task per set of correct positions in ``multiple`` (positions counted from 0, four options each),
    and ``labels`` (one list of four option texts per single-choice task) when given."""
    tasks = []
    for n, key in enumerate(single):
        texts = labels[n] if labels else [f"Option text {k}" for k in range(4)]
        tasks.append({"id": f"single-{n}", "kind": "single_choice", "role": "microcheck",
                      "answer_spec": {"options": [{"id": f"s{n}-{k}", "label_md": text}
                                                  for k, text in enumerate(texts)]},
                      "grading": {"method": "automatic", "max_points": 1,
                                  "rule": {"type": "single_choice", "correct_option_id": f"s{n}-{key}"}}})
    for n, keys in enumerate(multiple):
        tasks.append({"id": f"multiple-{n}", "kind": "multiple_choice", "role": "application",
                      "answer_spec": {"options": [{"id": f"m{n}-{k}", "label_md": f"Statement {k}"}
                                                  for k in range(4)]},
                      "grading": {"method": "automatic", "max_points": 1,
                                  "rule": {"type": "multiple_choice",
                                           "correct_option_ids": [f"m{n}-{k}" for k in sorted(keys)]}}})
    return {"course_id": "keys", "tasks": tasks}


def add_first_option_task(course):
    """A fourth single-choice task, a check whose key is option 1."""
    extra = copy.deepcopy(find(course, "task", "task-measure-mc"))
    extra.update(id="task-extra-mc", prompt_md="Which connection does an ammeter need?")
    course["tasks"].append(extra)
    find(course, "section", "th-measure")["microcheck_task_ids"].append("task-extra-mc")


def test_single_choice_keys_at_one_position_in_more_than_half_of_the_tasks_are_a_warning():
    course = load_fixture("exam-en")
    add_first_option_task(course)
    # keys before: task-measure-mc option 1, task-ohm-exam1 option 3, task-extra-mc option 1, task-parallel-mc option 3
    move_option(find(course, "task", "task-ohm-exam1"), "opt-c", 0)
    issues = sem(course)
    assert error_codes(issues) == set(), [i.line() for i in issues]
    [issue] = only(issues, "semantic.choice_key_position")
    assert not issue.is_error
    assert (issue.object_id, issue.field_path) == ("dc-circuits-exam", "/tasks")
    assert "option 1 in 3 of 4 single-choice tasks" in issue.message
    # every role counts: checks and a module exam question
    for tid in ("task-measure-mc", "task-ohm-exam1", "task-extra-mc"):
        assert f'"{tid}"' in issue.message
    assert '"task-parallel-mc"' not in issue.message


def test_keys_at_one_position_in_exactly_half_of_the_tasks_are_accepted():
    course = load_fixture("exam-en")
    add_first_option_task(course)
    move_option(find(course, "task", "task-ohm-exam1"), "opt-c", 1)  # option 1 twice, options 2 and 3 once each
    issues = sem(course)
    assert issues == [], [i.line() for i in issues]


def test_three_single_choice_tasks_never_get_a_key_warning():
    course = load_fixture("exam-en")
    add_first_option_task(course)
    make_numeric(find(course, "task", "task-parallel-mc"), 2)
    move_option(find(course, "task", "task-ohm-exam1"), "opt-c", 0)  # all three keys are option 1
    for tid, key in (("task-measure-mc", "opt-series"), ("task-ohm-exam1", "opt-c"), ("task-extra-mc", "opt-series")):
        option = next(o for o in find(course, "task", tid)["answer_spec"]["options"] if o["id"] == key)
        option["label_md"] += ", which is the answer the theory section derives step by step"  # and the longest
    issues = sem(course)
    assert issues == [], [i.line() for i in issues]


@pytest.mark.parametrize("keys, expected", [
    ([0, 0, 0, 1], "option 1 in 3 of 4"),
    ([0, 0, 1, 2], None),
    ([3, 3, 3], None),
    ([1, 1, 1, 0, 2], "option 2 in 3 of 5"),
    ([1, 1, 1, 0, 2, 3], None),
    ([2] * 9 + [0], "option 3 in 9 of 10"),
])
def test_single_choice_key_position_thresholds(keys, expected):
    issues = only(sem(choice_course(single=keys)), "semantic.choice_key_position")
    assert [expected in i.message for i in issues] == ([True] if expected else [])


@pytest.mark.parametrize("sets, expected", [
    ([{0, 1}, {0, 2}, {0, 3}], "option 1 is among the correct options in all 3 multiple-choice tasks"),
    ([{0, 2}, {0, 2, 3}, {0, 1, 2}], "options 1 and 3 are among the correct options in all 3"),
    ([{0, 1}, {1, 2}, {2, 3}], None),
    ([{0, 1}, {0, 2}], None),
])
def test_multiple_choice_key_position(sets, expected):
    issues = only(sem(choice_course(multiple=sets)), "semantic.choice_key_position")
    assert [expected in i.message for i in issues] == ([True] if expected else [])
    assert all((i.object_id, i.field_path, i.is_error) == ("keys", "/tasks", False) for i in issues)


def test_a_position_correct_in_every_multiple_choice_task_of_a_fixture_is_a_warning():
    course = load_fixture("exam-en")
    # a third multiple-choice task: task-measure-mc with its one correct option first, like the other two
    task = find(course, "task", "task-measure-mc")
    task["kind"] = "multiple_choice"
    task["grading"]["rule"] = {"type": "multiple_choice", "correct_option_ids": ["opt-series"]}
    issues = sem(course)
    assert error_codes(issues) == set(), [i.line() for i in issues]
    [issue] = only(issues, "semantic.choice_key_position")
    assert "option 1 is among the correct options in all 3 multiple-choice tasks" in issue.message
    move_option(task, "opt-series", 2)  # option 3 is wrong in the other two tasks
    assert only(sem(course), "semantic.choice_key_position") == []


def test_malformed_choice_tasks_are_skipped_by_the_key_checks():
    course = choice_course(single=[0, 0, 0, 1, 2])  # option 1 in 3 of 5
    course["tasks"][1]["grading"]["rule"]["correct_option_id"] = "no-such-option"
    course["tasks"][2]["answer_spec"] = {"options": "not a list"}
    # 1 of the 3 well-formed tasks: below the minimum of 4, so no warning and no crash
    assert only(sem(course), "semantic.choice_key_position") == []


MALFORMED_CHOICE_TASKS = [
    ("unknown key", lambda task: task["grading"]["rule"].update(correct_option_id="no-such-option")),
    ("key not a string", lambda task: task["grading"]["rule"].update(correct_option_id=3)),
    ("options not a list", lambda task: task["answer_spec"].update(options="not a list")),
    # the key stays valid in the next two cases, so that only the named defect leaves the task out
    ("one option", lambda task: task["answer_spec"].update(options=[
        o for o in task["answer_spec"]["options"] if o["id"] == task["grading"]["rule"]["correct_option_id"]])),
    ("option not an object", lambda task: task["answer_spec"]["options"].append("not an object")),
    ("duplicate option IDs", lambda task: task["answer_spec"]["options"][0].update(
        id=task["grading"]["rule"]["correct_option_id"])),
]


@pytest.mark.parametrize("break_task", [f for _, f in MALFORMED_CHOICE_TASKS], ids=[n for n, _ in MALFORMED_CHOICE_TASKS])
def test_malformed_choice_tasks_are_left_out_of_the_task_count(break_task):
    # Keys at positions 1, 1, 1, 2, 3 and 4, and the key is the longest option in the first three tasks. The last two
    # tasks are malformed and skipped, so option 1 holds the key, as the longest option, in 3 of 4 tasks: a warning
    # each. Counted, the malformed tasks would make it 3 of 6, exactly half, and no warning.
    plain = ["Option text 0", "Option text 1", "Option text 2", "Option text 3"]
    labels = [["The correct option, written out at length", *plain[1:]]] * 3 + [plain] * 3
    course = choice_course(single=[0, 0, 0, 1, 2, 3], labels=labels)
    for task in course["tasks"][4:]:
        break_task(task)
    issues = sem(course)
    position, longest = only(issues, "semantic.choice_key_position"), only(issues, "semantic.choice_key_longest")
    named = '("single-0", "single-1", "single-2")'
    assert [i.message.split(";")[0] for i in position] == [
        f"the correct option is option 1 in 3 of 4 single-choice tasks {named}"]
    assert [i.message.split(", so ")[0] for i in longest] == [
        f"the correct option is the longest option in 3 of 4 single-choice tasks {named}"]
    assert all((i.object_id, i.field_path, i.is_error) == ("keys", "/tasks", False) for i in position + longest)


def test_a_label_that_is_not_text_leaves_the_task_out_of_the_length_count_only():
    plain = ["Option text 0", "Option text 1", "Option text 2", "Option text 3"]
    labels = [["The correct option, written out at length", *plain[1:]]] * 3 + [plain] * 3
    course = choice_course(single=[0, 0, 0, 1, 2, 3], labels=labels)
    for task in course["tasks"][4:]:
        task["answer_spec"]["options"][1]["label_md"] = 5
    issues = sem(course)
    # the key position still counts all six tasks (3 of 6: no warning); the key length counts four (3 of 4: a warning)
    assert only(issues, "semantic.choice_key_position") == []
    [issue] = only(issues, "semantic.choice_key_longest")
    assert "the longest option in 3 of 4 single-choice tasks" in issue.message


def lengthen(course, tid, option_id, extra):
    option = next(o for o in find(course, "task", tid)["answer_spec"]["options"] if o["id"] == option_id)
    option["label_md"] += extra


def test_keys_that_are_usually_the_longest_option_are_a_warning():
    course = load_fixture("exam-en")
    add_first_option_task(course)
    lengthen(course, "task-measure-mc", "opt-series", ", so that the same current flows through both")
    lengthen(course, "task-ohm-exam1", "opt-c", " through the resistor")
    lengthen(course, "task-parallel-mc", "opt-2", ", less than the smaller branch")
    issues = sem(course)
    assert error_codes(issues) == set(), [i.line() for i in issues]
    [issue] = only(issues, "semantic.choice_key_longest")
    assert not issue.is_error
    assert (issue.object_id, issue.field_path) == ("dc-circuits-exam", "/tasks")
    assert "the longest option in 3 of 4 single-choice tasks" in issue.message
    assert '"task-measure-mc", "task-ohm-exam1", "task-parallel-mc"' in issue.message


def test_longest_keys_in_exactly_half_of_the_tasks_and_ties_are_accepted():
    course = load_fixture("exam-en")
    add_first_option_task(course)
    lengthen(course, "task-measure-mc", "opt-series", ", so that the same current flows through both")
    lengthen(course, "task-ohm-exam1", "opt-c", " through the resistor")
    # Markdown marks do not count: a bold key as long as another option is not longer
    options = find(course, "task", "task-extra-mc")["answer_spec"]["options"]
    key = next(o for o in options if o["id"] == "opt-series")
    other = next(o for o in options if o is not key)
    other["label_md"] = key["label_md"][:-1] + "x"
    key["label_md"] = "**" + key["label_md"] + "**"
    issues = sem(course)
    assert issues == [], [i.line() for i in issues]


def test_longest_key_names_at_most_eight_tasks():
    labels = [["A much longer correct option", "Short", "Brief", "Terse"]] * 10
    [issue] = only(sem(choice_course(single=[0] * 10, labels=labels)), "semantic.choice_key_longest")
    assert "in 10 of 10 single-choice tasks" in issue.message and "and 2 more" in issue.message
    assert '"single-7"' in issue.message and '"single-8"' not in issue.message


@pytest.mark.parametrize("label, length", [
    ("In series with the resistor", 27),
    ("`print(x)` returns `None`", 21),
    ("**Note:** the *key* and the _key_", 25),
    ("snake_case and __init__", 19),
    ("3 * 4 = 12", 10),
    ("See [the theory section](#th-ohm)", 22),
    ("**`I = V / R`**", 9),
    ("two   spaces\nand a line break", 27),
    # a link whose text holds a code span counts its text ("code link"), without the target
    ("[`code` link](http://x)", 9),
    ("Use [`f(x)`](#th) or `g(x)`", 16),
    # a link written inside a code span counts as typed, without the backticks; so do brackets that a code span
    # crosses, which make no link
    ("`[x](y)`", 6),
    ("[not a `link](/foo`)", 18),
])
def test_option_length_counts_the_visible_text(label, length):
    assert option_length(label) == length


# ------------------------------------------------- untimed practice before a module exam (warning)
def practise_by_choice_only(course, module_id):
    """Turn the module's untimed application tasks into choice questions, so the learner never produces an answer
    before the module exam."""
    model = find(course, "task", "task-measure-mc")
    module = find(course, "module", module_id)
    changed = [t for t in module["application_task_ids"] if find(course, "task", t)["role"] == "application"]
    for tid in changed:
        find(course, "task", tid).update(kind="single_choice", answer_spec=copy.deepcopy(model["answer_spec"]),
                                         grading=copy.deepcopy(model["grading"]))
    return changed


@pytest.mark.parametrize("level", ["beginner", "some_experience", "unsure"])
def test_module_exam_without_untimed_production_task_is_a_warning(level):
    course = load_fixture("exam-en")
    course["metadata"]["learner_level"] = level
    assert practise_by_choice_only(course, "mod-ohm") == ["task-ohm-app1", "task-measure-app"]
    issues = sem(course)
    assert error_codes(issues) == set(), [i.line() for i in issues]
    [issue] = only(issues, "semantic.exam_without_practice")
    assert not issue.is_error
    assert (issue.object_id, issue.field_path) == ("mod-ohm", "/modules/0/application_task_ids")
    assert 'module "mod-ohm"' in issue.message and f'"{level}"' in issue.message


def test_exam_warning_is_given_once_per_module():
    course = load_fixture("exam-en")
    practise_by_choice_only(course, "mod-ohm")
    practise_by_choice_only(course, "mod-networks")
    issues = only(sem(course), "semantic.exam_without_practice")
    assert [(i.object_id, i.field_path) for i in issues] == [
        ("mod-ohm", "/modules/0/application_task_ids"), ("mod-networks", "/modules/1/application_task_ids")]


@pytest.mark.parametrize("level", ["basics_established", "experienced"])
def test_experienced_learners_get_no_exam_practice_warning(level):
    course = load_fixture("exam-en")
    course["metadata"]["learner_level"] = level
    practise_by_choice_only(course, "mod-ohm")
    assert only(sem(course), "semantic.exam_without_practice") == []


def test_exam_practice_warning_needs_exam_mode_and_a_module_exam():
    course = load_fixture("exam-en")
    practise_by_choice_only(course, "mod-ohm")
    course["metadata"]["practice_mode"] = "exercises"  # errors for the assessments, but no exam practice warning
    assert "semantic.exam_without_practice" not in warning_codes(sem(course))


def test_a_number_task_of_its_own_is_supported_practice():
    course = load_fixture("exam-en")
    practise_by_choice_only(course, "mod-ohm")
    numeric = load_fixture("exam-en")
    numeric = dict(find(numeric, "task", "task-ohm-app1"), id="task-ohm-app-again")
    course["tasks"].append(numeric)
    find(course, "module", "mod-ohm")["application_task_ids"].insert(0, "task-ohm-app-again")
    assert only(sem(course), "semantic.exam_without_practice") == []


@pytest.mark.parametrize("path", SHIPPED_COURSES, ids=lambda p: p.name)
def test_shipped_courses_give_none_of_the_content_warnings(path):
    course = json.loads(path.read_text(encoding="utf-8"))
    issues = [i.line() for i in sem(course) if i.code in NEW_CODES]
    assert issues == []


# ------------------------------------------ estimates are not narrowed below the planning figures (warnings)
def estimate_course(module_minutes, course_minutes=None, words=1500, teach_backs=1,
                    kinds=("open_response", "open_response")):
    """A minimal course object for the estimate check: one module whose theory has ``words`` words, with
    ``teach_backs`` teach-back items and one application task per kind. By the planning figures, 1,500 words, one
    teach-back item and two open tasks add up to 10 + 2 + 10 = 22 and 10 + 4 + 30 = 44 minutes."""
    tasks = [{"id": f"t-{n}", "kind": kind, "role": "application"} for n, kind in enumerate(kinds)]
    module = {"id": "mod-a", "estimated_minutes": {"min": module_minutes[0], "max": module_minutes[1]},
              "theory_sections": [{"id": "th-a", "body_md": " ".join(["word"] * words), "worked_examples_md": [],
                                   "misconceptions_md": [], "microcheck_task_ids": []}],
              "teach_back_items": [{"id": f"tb-{n}"} for n in range(teach_backs)],
              "application_task_ids": [t["id"] for t in tasks]}
    low, high = course_minutes or module_minutes
    return {"course_id": "estimates", "metadata": {"estimated_minutes": {"min": low, "max": high}},
            "modules": [module], "tasks": tasks}


BOTH = ["/modules/0/estimated_minutes", "/metadata/estimated_minutes"]


@pytest.mark.parametrize("stated, paths", [((22, 44), []), ((17, 39), []), ((16, 44), BOTH), ((22, 35), BOTH)])
def test_estimate_far_below_the_planning_figures_is_a_warning(stated, paths):
    # sums 22 and 44: a stated end may lie below them by 5 minutes (a fifth of 22 is less) and by 8.8 (a fifth of 44)
    issues = only(sem(estimate_course(stated)), "semantic.estimate_below_figures")
    assert [i.field_path for i in issues] == paths
    assert all(not i.is_error for i in issues)


def test_estimate_warning_names_the_module_and_what_it_counted():
    course = load_fixture("exam-en")
    find(course, "module", "mod-networks")["estimated_minutes"] = {"min": 30, "max": 50}
    issues = sem(course)
    assert error_codes(issues) == set(), [i.line() for i in issues]
    [issue] = only(issues, "semantic.estimate_below_figures")
    assert (issue.object_id, issue.field_path) == ("mod-networks", "/modules/1/estimated_minutes")
    assert issue.message.startswith('module "mod-networks" states 30 to 50 minutes, but the planning figures in '
                                    "references/pedagogy.md add up to about 29 to 63 for what it holds (404 words of "
                                    "theory, 3 teach-back items, 2 choice questions, 4 numeric questions, 2 open or "
                                    "code questions; worked examples the learner tries, drills and milestones not "
                                    "counted); count it again")


def test_practical_tasks_add_nothing_and_a_recall_task_counts():
    course = estimate_course((22, 40))  # 4 below 44
    assert only(sem(course), "semantic.estimate_below_figures") == []
    module = course["modules"][0]
    course["tasks"] += [{"id": "t-drill", "kind": "practical_evidence", "role": "application"},
                        {"id": "t-recall", "kind": "open_response", "role": "review"}]
    module["application_task_ids"].append("t-drill")
    assert only(sem(course), "semantic.estimate_below_figures") == []
    module["recall_task_ids"] = ["t-recall"]  # done in the module, so it counts there: 44 + 15 = 59
    assert [i.field_path for i in only(sem(course), "semantic.estimate_below_figures")] == BOTH


def test_a_skipped_estimate_check_is_named_apart_from_the_min_max_check():
    """On schema-invalid input semantic.skipped names the checks that could not run. A task kind that is a list
    breaks the check against the planning figures, while the min/max check ("estimated minutes") still runs."""
    course = load_fixture("exam-en")
    course["tasks"][0]["kind"] = ["single_choice"]
    issues = semantic_validate(course, package.label_registry(), schema_ok=False)
    [skipped] = only(issues, "semantic.skipped")
    assert skipped.message == ("these checks could not run because of the schema errors above: "
                               "estimates against the planning figures")


def test_final_exam_counts_for_the_course_only():
    course = estimate_course((22, 44))
    course["tasks"].append({"id": "t-final", "kind": "open_response", "role": "final_exam"})
    course["assessments"] = [{"id": "exam-final", "kind": "final_exam", "task_ids": ["t-final"]}]
    [issue] = only(sem(course), "semantic.estimate_below_figures")
    assert issue.field_path == "/metadata/estimated_minutes" and issue.object_id == "estimates"
    assert issue.message.startswith("the course states 22 to 44 minutes, but its modules and final exam add up to "
                                    "about 27 to 59")


def test_malformed_estimates_are_skipped():
    course = estimate_course((1, 2))
    course["modules"][0]["estimated_minutes"] = {"min": "a lot"}
    course["metadata"]["estimated_minutes"] = None
    assert only(sem(course), "semantic.estimate_below_figures") == []


def test_word_count_leaves_out_markdown_marks():
    assert word_count("| Price | Total |\n|---:|---:|\n| 3 | 9 |\n\n- Use `def` here.\n\n# Heading") == 8
    assert word_count(None) == 0
