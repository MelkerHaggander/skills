"""Practice-mode rules for exams, projects and exercises."""
from __future__ import annotations

import copy

import pytest

from conftest import error_codes, find, load_fixture, warning_codes
from studykit import package
from studykit.semantic import validate as semantic_validate


def sem(course):
    return semantic_validate(course, package.label_registry())


def codes_after(fixture, mutate):
    course = load_fixture(fixture)
    mutate(course)
    return error_codes(sem(course))


def drop_final(c):
    c["assessments"] = [a for a in c["assessments"] if a["kind"] != "final_exam"]
    c["tasks"] = [t for t in c["tasks"] if t["role"] != "final_exam"]


def single_module_exam(c):
    """exam-en reduced to its first module: the final exam is then not allowed."""
    c["modules"] = c["modules"][:1]
    keep = {"task-ohm-mc1", "task-power-mc", "task-measure-mc", "task-ohm-app1", "task-measure-app", "task-ohm-exam1",
            "task-ohm-exam2", "task-final-1", "task-final-2"}
    c["tasks"] = [t for t in c["tasks"] if t["id"] in keep]
    for t in c["tasks"]:
        t["module_id"] = "mod-ohm"
        t["theory_section_ids"] = [s for s in t["theory_section_ids"] if s in ("th-ohm", "th-power", "th-measure")] \
            or ["th-ohm"]
        t["objective_ids"] = [o for o in t["objective_ids"] if o in ("obj-ohm", "obj-power", "obj-measure")] \
            or ["obj-ohm"]
    c["objectives"] = [o for o in c["objectives"] if o["id"] in ("obj-ohm", "obj-power", "obj-measure")]
    c["assessments"] = [a for a in c["assessments"] if a["id"] != "exam-mod-networks"]
    c["assets"] = [a for a in c["assets"] if a["id"] != "asset-series-svg"]
    final = find(c, "assessment", "exam-final")
    final["module_ids"] = ["mod-ohm"]


def second_final_exam(c):
    extra = copy.deepcopy(find(c, "task", "task-final-2"))
    extra["id"] = "task-final-3"
    for criterion in extra["grading"]["rubric"]["criteria"]:
        criterion["id"] += "-b"
    c["tasks"].append(extra)
    final = find(c, "assessment", "exam-final")
    c["assessments"].append(dict(final, id="exam-final-b", task_ids=["task-final-3"]))


MODE_CASES = [
    ("exam-without-assessments", "slice-sv", lambda c: c["metadata"].update(practice_mode="exam"),
     {"semantic.exam_without_assessments"}),
    ("exam-missing-final", "exam-en", drop_final, {"semantic.final_exam_missing"}),
    ("final-exam-single-module", "exam-en", single_module_exam, {"semantic.final_exam_single_module"}),
    ("final-exam-multiple", "exam-en", second_final_exam, {"semantic.final_exam_multiple"}),
    ("module-exam-missing", "exam-en",
     lambda c: (find(c, "module", "mod-networks").update(assessment_ids=[]),
                c.update(assessments=[a for a in c["assessments"] if a["id"] != "exam-mod-networks"]),
                [t.update(role="application") for t in c["tasks"] if t["id"] in ("task-net-exam1", "task-net-exam2")]),
     {"semantic.module_exam_missing"}),
    ("module-exam-twice", "exam-en",
     lambda c: find(c, "module", "mod-networks")["assessment_ids"].append("exam-mod-ohm"),
     {"semantic.assessment_unplaced", "semantic.module_exam_multiple"}),
    ("module-exam-modules", "exam-en", lambda c: find(c, "assessment", "exam-mod-ohm").update(
        module_ids=["mod-ohm", "mod-networks"]), {"semantic.module_exam_modules"}),
    ("final-exam-in-module", "exam-en", lambda c: find(c, "module", "mod-ohm")["assessment_ids"].append("exam-final"),
     {"semantic.final_exam_in_module"}),
    ("module-exam-task-not-in-application", "exam-en",
     lambda c: find(c, "module", "mod-ohm")["application_task_ids"].remove("task-ohm-exam2"),
     {"semantic.module_exam_task_not_in_application"}),
    ("final-exam-task-in-application", "exam-en",
     lambda c: find(c, "module", "mod-networks")["application_task_ids"].append("task-final-1"),
     {"semantic.final_exam_task_in_application"}),
    ("assessment-task-role", "exam-en", lambda c: find(c, "task", "task-ohm-exam1").update(role="final_exam"),
     {"semantic.assessment_task_role", "semantic.final_exam_task_in_application"}),
    ("exam-task-in-two-assessments", "exam-en",
     lambda c: find(c, "assessment", "exam-final")["task_ids"].append("task-net-exam2"),
     {"semantic.exam_task_assessment", "semantic.assessment_task_role"}),
    ("exam-role-without-assessment", "exam-en",
     lambda c: find(c, "assessment", "exam-final")["task_ids"].remove("task-final-2"),
     {"semantic.exam_task_assessment", "semantic.task_unplaced"}),
    ("assessment-task-module", "exam-en", lambda c: find(c, "task", "task-ohm-exam1").update(module_id="mod-networks"),
     {"semantic.assessment_task_module"}),
    ("project-without-brief", "slice-sv", lambda c: c["metadata"].update(practice_mode="project"),
     {"semantic.project_brief_missing"}),
    ("exercises-with-project-brief", "project-en", lambda c: c["metadata"].update(practice_mode="exercises"),
     {"semantic.project_brief_not_allowed", "semantic.milestone_outside_project"}),
    ("exam-with-project-brief", "project-en", lambda c: c["metadata"].update(practice_mode="exam"),
     {"semantic.project_brief_not_allowed", "semantic.exam_without_assessments",
      "semantic.milestone_outside_project"}),
    ("exercises-with-assessments", "exam-en", lambda c: c["metadata"].update(practice_mode="exercises"),
     {"semantic.assessments_not_allowed", "semantic.assessment_ids_not_allowed", "semantic.exam_role_not_allowed"}),
    ("project-objective-uncovered", "project-en",
     lambda c: (find(c, "task", "task-ms-calc").update(objective_ids=["obj-ohm", "obj-led"]),
                find(c, "task", "task-sup-power").update(objective_ids=["obj-ohm"])),
     {"semantic.project_objective_uncovered"}),
    ("milestone-kind", "project-en",
     lambda c: (c["project_brief"]["milestone_task_ids"].append("task-sup-power"),
                c["project_brief"]["supplemental_task_ids"].remove("task-sup-power")),
     {"semantic.milestone_kind"}),
    ("milestone-in-exercises", "slice-sv",
     lambda c: find(c, "task", "task-ovning-forklara").update(
         kind="project_milestone", answer_spec={"max_characters": 1500, "deliverables": ["Uträkning"]}),
     {"semantic.milestone_outside_project"}),
    # a project_milestone is an error in exam mode too (application task and exam question alike)
    ("milestone-in-exam", "exam-en",
     lambda c: find(c, "task", "task-design-app").update(
         kind="project_milestone", answer_spec={"max_characters": 4000, "deliverables": ["The calculation"]}),
     {"semantic.milestone_outside_project"}),
    ("milestone-as-exam-question", "exam-en",
     lambda c: find(c, "task", "task-ohm-exam2").update(
         kind="project_milestone", answer_spec={"max_characters": 2000, "deliverables": ["The explanation"]}),
     {"semantic.milestone_outside_project"}),
    # in project mode every project_milestone task is listed in milestone_task_ids
    ("milestone-outside-brief", "project-en",
     lambda c: c["project_brief"]["milestone_task_ids"].remove("task-ms-report"),
     {"semantic.milestone_outside_brief"}),
    ("milestone-listed-as-supplemental", "project-en",
     lambda c: (c["project_brief"]["milestone_task_ids"].remove("task-ms-report"),
                c["project_brief"]["supplemental_task_ids"].append("task-ms-report")),
     {"semantic.milestone_outside_brief"}),
]


@pytest.mark.parametrize("case", MODE_CASES, ids=lambda c: c[0])
def test_mode_rule(case):
    _, fixture, mutate, expected = case
    assert codes_after(fixture, mutate) == expected


def test_milestone_outside_the_brief_is_an_error_with_its_task_path():
    """A project_milestone that the brief does not list is an error at the task's kind."""
    course = load_fixture("project-en")
    course["project_brief"]["milestone_task_ids"].remove("task-ms-report")
    index = course["tasks"].index(find(course, "task", "task-ms-report"))
    issues = sem(course)
    errors = [(i.code, i.field_path, i.object_id) for i in issues if i.is_error]
    assert errors == [("semantic.milestone_outside_brief", f"/tasks/{index}/kind", "task-ms-report")]
    assert "project_brief.milestone_task_ids" in [i for i in issues if i.is_error][0].message


@pytest.mark.parametrize("fixture, task_id, mode", [
    ("exam-en", "task-design-app", "exam"),
    ("slice-sv", "task-ovning-forklara", "exercises"),
])
def test_milestone_outside_project_mode_reports_the_task_kind(fixture, task_id, mode):
    """Kind project_milestone is reported at /tasks/i/kind with the task ID in exam and exercises mode."""
    course = load_fixture(fixture)
    task = find(course, "task", task_id)
    task.update(kind="project_milestone", answer_spec={"max_characters": 1500, "deliverables": ["A plan"]})
    index = course["tasks"].index(task)
    [issue] = [i for i in sem(course) if i.is_error]
    assert (issue.code, issue.field_path, issue.object_id) == (
        "semantic.milestone_outside_project", f"/tasks/{index}/kind", task_id)
    assert f"practice_mode is {mode}" in issue.message


def test_milestones_in_project_mode_with_a_missing_brief_report_only_the_missing_brief():
    """No milestone errors on top of project_brief_missing; supplemental tasks lose their only home."""
    course = load_fixture("project-en")
    course["project_brief"] = None
    issues = sem(course)
    assert [(i.code, i.object_id) for i in issues] == [
        ("semantic.project_brief_missing", "led-light-project"),
        ("semantic.task_unplaced", "task-sup-power"), ("semantic.task_unplaced", "task-sup-measure")]


def test_engineering_fixtures_cover_all_seven_kinds_and_milestones_only_in_project_mode():
    """exam-en has no project_milestone; project-en covers it."""
    kinds_by_fixture = {name: {t["kind"] for t in load_fixture(name)["tasks"]}
                        for name in ("slice-sv", "exam-en", "project-en")}
    assert set().union(*kinds_by_fixture.values()) == {
        "single_choice", "multiple_choice", "numeric", "open_response", "code_submission", "practical_evidence",
        "project_milestone"}
    assert "project_milestone" not in kinds_by_fixture["exam-en"] | kinds_by_fixture["slice-sv"]
    assert "project_milestone" in kinds_by_fixture["project-en"]
    for name in ("slice-sv", "exam-en", "project-en"):
        assert sem(load_fixture(name)) == [], name


# ------------------------------------------------------------------ milestone links

def test_unlinked_milestones_get_one_warning_each_at_their_module():
    course = load_fixture("project-en")
    module = find(course, "module", "mod-led")
    module["application_task_ids"] = ["task-led-app"]
    index = course["modules"].index(module)
    issues = sem(course)
    assert error_codes(issues) == set()
    warnings = [i for i in issues if not i.is_error]
    assert [(i.code, i.field_path, i.object_id) for i in warnings] == [
        ("semantic.milestone_not_linked", f"/modules/{index}/application_task_ids", "mod-led")] * 3
    for issue, tid in zip(warnings, ("task-ms-plan", "task-ms-calc", "task-ms-report")):
        assert f'milestone "{tid}"' in issue.message and 'module "mod-led"' in issue.message


def test_unlinked_milestone_still_builds_with_its_home_in_the_brief():
    from conftest import check
    from studykit import placement as place

    course = load_fixture("project-en")
    find(course, "module", "mod-led")["application_task_ids"].remove("task-ms-calc")
    result = check(course)
    assert result.errors == []
    assert warning_codes(result) == {"semantic.milestone_not_linked"}
    pl = place.compute(course)
    assert pl.homes["task-ms-calc"].kind == place.MILESTONE
    assert pl.homes["task-ms-plan"].kind == place.APPLICATION
    assert pl.labels["task-ms-calc"] == ("task_milestone", 2)


def test_milestone_linked_from_another_module_is_not_unlinked():
    """Linked, but in the wrong module: the existing home-module warning applies instead."""
    course = load_fixture("project-en")
    find(course, "module", "mod-led")["application_task_ids"].remove("task-ms-plan")
    find(course, "module", "mod-basics")["application_task_ids"].append("task-ms-plan")
    issues = sem(course)
    assert error_codes(issues) == set()
    assert warning_codes(issues) == {"semantic.task_home_module"}


def test_unlinked_milestone_with_an_unknown_module_points_at_the_brief():
    course = load_fixture("project-en")
    find(course, "module", "mod-led")["application_task_ids"].remove("task-ms-report")
    find(course, "task", "task-ms-report")["module_id"] = "mod-nowhere"
    issues = sem(course)
    assert "semantic.broken_reference" in error_codes(issues)
    [warning] = [i for i in issues if i.code == "semantic.milestone_not_linked"]
    assert (warning.field_path, warning.object_id) == ("/project_brief/milestone_task_ids/2", "led-light-project")


def test_project_mode_application_stage_holds_tasks_and_milestones():
    """In project mode a module's application stage holds application tasks and/or milestones."""
    course = load_fixture("project-en")
    module = find(course, "module", "mod-led")
    module["application_task_ids"] = ["task-ms-plan", "task-ms-calc", "task-ms-report"]  # milestones only
    course["modules"][1]["recall_task_ids"] = ["task-led-recall"]
    course["project_brief"]["supplemental_task_ids"].append("task-led-app")
    assert sem(course) == []
    module["application_task_ids"] = []  # the schema requires at least one entry in every mode
    from conftest import check
    assert ("schema.min_items", "/modules/1/application_task_ids") in {
        (i.code, i.field_path) for i in check(course).errors}


def test_fixture_mode_structure():
    exam = load_fixture("exam-en")
    assert [a["kind"] for a in exam["assessments"]] == ["module_exam", "module_exam", "final_exam"]
    graded = {t["grading"]["method"] for a in exam["assessments"] for t in exam["tasks"] if t["id"] in a["task_ids"]}
    assert graded == {"automatic", "manual"}
    project = load_fixture("project-en")
    brief = project["project_brief"]
    assert brief["milestone_task_ids"] and brief["supplemental_task_ids"]
    for tid in brief["milestone_task_ids"]:  # every milestone is linked to its module's application stage
        owner = find(project, "task", tid)["module_id"]
        assert tid in find(project, "module", owner)["application_task_ids"], tid
    covered = {o for t in project["tasks"] if t["id"] in brief["milestone_task_ids"] + brief["supplemental_task_ids"]
               for o in t["objective_ids"]}
    assert {o["id"] for o in project["objectives"] if o["core"]} <= covered
    sv = load_fixture("slice-sv")
    assert sv["metadata"]["language"] == "sv" and len(sv["modules"]) == 1
    assert sv["metadata"]["practice_mode"] == "exercises" and sv["assessments"] == [] and sv["project_brief"] is None
