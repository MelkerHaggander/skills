"""Task placement.

Every task is rendered once, at its *home*: the first slot in this walk.
Later slots render links to the home.

1. For each module in order: ``recall_task_ids`` (recall block), each theory
   section's ``microcheck_task_ids``, the ``application_task_ids`` that are
   not in an assessment, then the module's assessments (``assessment_ids``,
   tasks in ``task_ids`` order).
2. Project brief: ``milestone_task_ids``, then ``supplemental_task_ids``.
3. Final review: final assessments (in ``assessments`` order).

Task labels: a task listed in the project brief's ``milestone_task_ids`` is
"Milestone n" (n = its position there) and one listed in
``supplemental_task_ids`` is "Project task n", wherever its home is. Other
tasks are numbered by home slot: per module for microchecks ("Check n") and
application ("Exercise n"); per assessment for questions ("Question n").
Recall tasks are "Review task n" in one sequence across the whole guide, in
document order, so each "Review task n" names one task of the guide.

The functions accept schema-invalid input (wrong types are skipped) so that
semantic validation can run on it.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

RECALL = "recall"
MICROCHECK = "microcheck"
APPLICATION = "application"
ASSESSMENT = "assessment"
MILESTONE = "milestone"
SUPPLEMENTAL = "supplemental"

LABEL_BY_SLOT = {
    RECALL: "task_review",
    MICROCHECK: "task_check",
    APPLICATION: "task_exercise",
    ASSESSMENT: "task_question",
    MILESTONE: "task_milestone",
    SUPPLEMENTAL: "task_project_task",
}


def as_list(value: Any) -> list:
    return value if isinstance(value, list) else []


def as_dict(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


def str_items(value: Any):
    """(index, string) pairs of a list, skipping non-strings."""
    for i, item in enumerate(as_list(value)):
        if isinstance(item, str):
            yield i, item


@dataclass(frozen=True)
class Slot:
    kind: str                 # one of the slot constants above
    task_id: str
    path: tuple               # JSON Pointer tokens of the reference
    module_index: int | None  # index of the module the slot is in (None outside modules)
    container_id: str | None  # module, theory section or assessment ID; None for the brief


@dataclass
class Placement:
    slots: list[Slot] = field(default_factory=list)
    homes: dict[str, Slot] = field(default_factory=dict)
    # task_id -> (label key, number) used for the task heading and for links to it
    labels: dict[str, tuple[str, int]] = field(default_factory=dict)
    # assessment IDs placed in a module (module exam) or in the final review
    module_assessments: dict[str, int] = field(default_factory=dict)
    final_assessments: list[str] = field(default_factory=list)

    def is_home(self, slot: Slot) -> bool:
        return self.homes.get(slot.task_id) is slot


def assessment_task_ids(course: dict) -> set[str]:
    out: set[str] = set()
    for a in as_list(course.get("assessments")):
        for _, tid in str_items(as_dict(a).get("task_ids")):
            out.add(tid)
    return out


def compute(course: dict) -> Placement:
    pl = Placement()
    in_assessment = assessment_task_ids(course)
    assessments = {}
    for a in as_list(course.get("assessments")):
        a = as_dict(a)
        if isinstance(a.get("id"), str) and a["id"] not in assessments:
            assessments[a["id"]] = a
    a_list_index: dict[str, int] = {}
    for i, a in enumerate(as_list(course.get("assessments"))):
        if isinstance(as_dict(a).get("id"), str):
            a_list_index.setdefault(a["id"], i)

    def add(kind, tid, path, mi, container):
        slot = Slot(kind, tid, tuple(path), mi, container)
        pl.slots.append(slot)
        if tid not in pl.homes:
            pl.homes[tid] = slot

    for mi, module in enumerate(as_list(course.get("modules"))):
        module = as_dict(module)
        mid = module.get("id") if isinstance(module.get("id"), str) else None
        base = ["modules", mi]
        for i, tid in str_items(module.get("recall_task_ids")):
            add(RECALL, tid, base + ["recall_task_ids", i], mi, mid)
        for si, section in enumerate(as_list(module.get("theory_sections"))):
            section = as_dict(section)
            sid = section.get("id") if isinstance(section.get("id"), str) else None
            for i, tid in str_items(section.get("microcheck_task_ids")):
                add(MICROCHECK, tid, base + ["theory_sections", si, "microcheck_task_ids", i], mi, sid)
        for i, tid in str_items(module.get("application_task_ids")):
            if tid in in_assessment:
                continue
            add(APPLICATION, tid, base + ["application_task_ids", i], mi, mid)
        for _, aid in str_items(module.get("assessment_ids")):
            a = assessments.get(aid)
            if a is None or a.get("kind") != "module_exam":
                continue
            pl.module_assessments.setdefault(aid, mi)
            if pl.module_assessments[aid] != mi:
                continue  # listed by several modules: placed with the first (a semantic error anyway)
            ai = a_list_index[aid]
            for i, tid in str_items(a.get("task_ids")):
                add(ASSESSMENT, tid, ["assessments", ai, "task_ids", i], mi, aid)

    brief = course.get("project_brief")
    if isinstance(brief, dict):
        for i, tid in str_items(brief.get("milestone_task_ids")):
            add(MILESTONE, tid, ["project_brief", "milestone_task_ids", i], None, None)
        for i, tid in str_items(brief.get("supplemental_task_ids")):
            add(SUPPLEMENTAL, tid, ["project_brief", "supplemental_task_ids", i], None, None)

    for aid, a in assessments.items():
        if a.get("kind") != "final_exam":
            continue
        pl.final_assessments.append(aid)
        ai = a_list_index[aid]
        for i, tid in str_items(a.get("task_ids")):
            add(ASSESSMENT, tid, ["assessments", ai, "task_ids", i], None, aid)

    _number(course, pl)
    return pl


def _number(course: dict, pl: Placement) -> None:
    brief = course.get("project_brief")
    milestones: dict[str, int] = {}
    supplemental: dict[str, int] = {}
    if isinstance(brief, dict):
        n = 0
        for _, tid in str_items(brief.get("milestone_task_ids")):
            if tid not in milestones:
                n += 1
                milestones[tid] = n
        n = 0
        for _, tid in str_items(brief.get("supplemental_task_ids")):
            if tid not in supplemental and tid not in milestones:
                n += 1
                supplemental[tid] = n
    counters: dict[tuple, int] = {}
    for slot in pl.slots:
        if not pl.is_home(slot):
            continue
        tid = slot.task_id
        if tid in milestones:
            pl.labels[tid] = ("task_milestone", milestones[tid])
            continue
        if tid in supplemental:
            pl.labels[tid] = ("task_project_task", supplemental[tid])
            continue
        if slot.kind == RECALL:
            # one "Review task n" sequence for the guide: the walk reaches the recall blocks in module order
            scope = (LABEL_BY_SLOT[slot.kind],)
        elif slot.kind in (MICROCHECK, APPLICATION):
            scope = (slot.kind, slot.module_index)
        elif slot.kind == ASSESSMENT:
            scope = (slot.kind, slot.container_id)
        else:  # brief slots: their tasks are labelled as milestones or project tasks above
            scope = (slot.kind,)
        counters[scope] = counters.get(scope, 0) + 1
        pl.labels[tid] = (LABEL_BY_SLOT[slot.kind], counters[scope])
