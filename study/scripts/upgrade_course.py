#!/usr/bin/env python3
"""Bring a course JSON written for an earlier version of this skill up to date.

    python3 scripts/upgrade_course.py --input old.json --output course.json

It removes what guides no longer have: the review plan (review_plan), the recovery
tasks (every recovery_task_ids list), the teach-back checklists, and each task that is
then shown nowhere (recovery tasks and review-session tasks that no module, assessment
or project brief lists). For metadata.language en or sv it replaces ui_labels with the
current baseline; for another language it adds the new keys with their English text
and removes the keys that no longer exist, and lists both so they can be translated,
together with the keys whose English text has changed. Markdown links to removed tasks
are reported, not changed. Then validate as usual.
Exit codes: 0 written, 2 wrong options, 4 file could not be read or written.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LABELS = ROOT / "assets" / "ui-labels.json"
# Labels whose English text no longer mentions features that were removed.
REWORDED = ("question_count", "grading_approach_text", "import_summary", "progress_not_mastery", "rpt_reviewer_note")


def placed_ids(course: dict) -> set[str]:
    ids: set[str] = set()
    for m in course.get("modules", []):
        ids.update(m.get("recall_task_ids", []))
        ids.update(m.get("application_task_ids", []))
        for s in m.get("theory_sections", []):
            ids.update(s.get("microcheck_task_ids", []))
    for a in course.get("assessments", []):
        ids.update(a.get("task_ids", []))
    brief = course.get("project_brief")
    if isinstance(brief, dict):
        ids.update(brief.get("milestone_task_ids", []))
        ids.update(brief.get("supplemental_task_ids", []))
    return ids


def upgrade(course: dict) -> list[str]:
    notes: list[str] = []
    if course.pop("review_plan", None) is not None:
        notes.append("removed review_plan")
    checklists = 0
    for m in course.get("modules", []):
        m.pop("recovery_task_ids", None)
        for tb in m.get("teach_back_items", []):
            checklists += tb.pop("checklist", None) is not None
    if checklists:
        notes.append(f"removed {checklists} teach-back checklists")
    for t in course.get("tasks", []):
        t.pop("recovery_task_ids", None)
    keep = placed_ids(course)
    dropped = [t["id"] for t in course.get("tasks", []) if t.get("id") not in keep]
    course["tasks"] = [t for t in course.get("tasks", []) if t.get("id") in keep]
    if dropped:
        notes.append(f"removed {len(dropped)} tasks shown nowhere now: " + ", ".join(dropped))
    left = [t["id"] for t in course["tasks"] if t.get("role") == "recovery"]
    if left:
        notes.append("tasks with role recovery are still listed elsewhere; give them another role: " + ", ".join(left))
    text = json.dumps(course, ensure_ascii=False)
    linked = [d for d in dropped if f"(#{d})" in text]
    if linked:
        notes.append("Markdown still links to removed tasks (fix these links): " + ", ".join(linked))
    registry = json.loads(LABELS.read_text(encoding="utf-8"))
    lang = str(course.get("metadata", {}).get("language", ""))
    base = lang.split("-")[0]
    if base in registry["baseline"]:
        course["ui_labels"] = dict(registry["baseline"][base])
        notes.append(f"ui_labels replaced with the current {base} baseline")
    else:
        old = course.get("ui_labels", {})
        new = {}
        added = []
        for key in registry["keys"]:
            if key in old:
                new[key] = old[key]
            else:
                new[key] = registry["baseline"]["en"][key]
                added.append(key)
        removed = [k for k in old if k not in registry["keys"]]
        course["ui_labels"] = new
        if added:
            notes.append("translate these new ui_labels (English text inserted): " + ", ".join(added))
        if removed:
            notes.append("removed ui_labels that no longer exist: " + ", ".join(removed))
        kept = [k for k in REWORDED if k in old]
        if added and kept:
            notes.append("translate these ui_labels again (their English text changed): " + ", ".join(kept))
    return notes


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--input", required=True)
    ap.add_argument("--output", required=True)
    args = ap.parse_args()
    try:
        course = json.loads(Path(args.input).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"error: cannot read {args.input}: {exc}", file=sys.stderr)
        return 4
    if not isinstance(course, dict):
        print("error: the course JSON must be an object", file=sys.stderr)
        return 2
    notes = upgrade(course)
    try:
        Path(args.output).write_text(json.dumps(course, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    except OSError as exc:
        print(f"error: cannot write {args.output}: {exc}", file=sys.stderr)
        return 4
    for n in notes or ["nothing to change"]:
        print("- " + n)
    return 0


if __name__ == "__main__":
    sys.exit(main())
