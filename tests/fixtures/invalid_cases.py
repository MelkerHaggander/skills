#!/usr/bin/env python3
"""Write the invalid courses and hostile image files that the validator must reject.

    python3 tests/fixtures/invalid_cases.py --out DIR

Each invalid course is one of the valid fixtures (slice-sv.json, exam-en.json,
project-en.json) with one deliberate defect; the expected error codes go to
DIR/invalid/_expected.json. The hostile files go to DIR/assets-hostile/ with
their expected codes in _expected.json. The Python tests generate both into a
temporary folder. Only the standard library is used.
"""
import argparse
import copy
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def write_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def load(name):
    return json.loads((HERE / f"{name}.json").read_text(encoding="utf-8"))


def task(course, tid):
    return next(t for t in course["tasks"] if t["id"] == tid)


def objective(course, oid):
    return next(o for o in course["objectives"] if o["id"] == oid)


def section_of(course, sid):
    for m in course["modules"]:
        for s in m["theory_sections"]:
            if s["id"] == sid:
                return s
    raise KeyError(sid)


def module_of(course, mid):
    return next(m for m in course["modules"] if m["id"] == mid)


CASES = []


def case(name, base, errors, note):
    def deco(fn):
        CASES.append((name, base, set(errors), note, fn))
        return fn
    return deco


# ------------------------------------------------------------------ JSON and schema
@case("missing-required-field", "slice-sv", ["schema.required"], "metadata.title is missing")
def _(c):
    del c["metadata"]["title"]


@case("unsupported-schema-version", "slice-sv", ["schema.const"], 'schema_version is "2.0.0"')
def _(c):
    c["schema_version"] = "2.0.0"


@case("unknown-property", "slice-sv", ["schema.additional_property"], 'modules[0] has an unknown property "colour"')
def _(c):
    c["modules"][0]["colour"] = "blue"


@case("bad-enum", "slice-sv", ["schema.enum"], 'metadata.practice_mode is "quiz"')
def _(c):
    c["metadata"]["practice_mode"] = "quiz"


@case("bad-id-pattern", "slice-sv", ["schema.pattern"], 'course_id "Ohms Lag" does not match the ID pattern')
def _(c):
    c["course_id"] = "Ohms Lag"


@case("bad-source-url", "slice-sv", ["schema.pattern"], "sources[0].url uses the javascript: scheme")
def _(c):
    c["sources"][0]["url"] = "javascript:alert(1)"


@case("reserved-observation-field", "exam-en", ["schema.not"],
      'a practical_evidence task has the observation field name "__proto__"')
def _(c):
    task(c, "task-measure-app")["answer_spec"]["observation_fields"].append("__proto__")


@case("duplicate-id", "slice-sv", ["semantic.duplicate_id"], 'teach-back item reuses the theory section ID "th-samband"')
def _(c):
    c["modules"][0]["teach_back_items"][0]["id"] = "th-samband"


@case("answer-spec-wrong-shape", "slice-sv", ["schema.required", "schema.additional_property"],
      "single_choice task has an open_response answer_spec")
def _(c):
    task(c, "task-kontroll-prefix")["answer_spec"] = {"max_characters": 500}


@case("grading-wrong-for-kind", "slice-sv", ["schema.const"],
      "open_response task has automatic numeric grading")
def _(c):
    task(c, "task-ovning-forklara")["grading"] = {
        "method": "automatic", "max_points": 1,
        "rule": {"type": "numeric", "expected": 12, "absolute_tolerance": 0, "relative_tolerance": 0}}


# text-level cases: (name, base, errors, note, text transform)
TEXT_CASES = [
    ("nan-value", "slice-sv", {"json.non_finite"}, "a numeric rule contains the literal NaN",
     lambda t: t.replace('"expected": 3,', '"expected": NaN,', 1)),
    ("infinity-value", "slice-sv", {"json.non_finite"}, "a tolerance contains the literal Infinity",
     lambda t: t.replace('"absolute_tolerance": 0.05,', '"absolute_tolerance": Infinity,', 1)),
    ("duplicate-key", "slice-sv", {"json.duplicate_key"}, 'metadata contains the key "title" twice',
     lambda t: t.replace('"title": "Ohms lag i en enkel krets",',
                         '"title": "Ohms lag i en enkel krets",\n    "title": "En annan titel",', 1)),
    ("syntax-error", "slice-sv", {"json.syntax"}, "the file is cut off in the middle",
     lambda t: t[: len(t) // 2]),
    ("not-an-object", None, {"json.not_object"}, "the top level is an array", None),
]


# ------------------------------------------------------------------ references and structure
@case("broken-reference", "slice-sv", ["semantic.broken_reference"], 'task cites the missing theory section "th-sambnd"')
def _(c):
    task(c, "task-kontroll-strom")["theory_section_ids"] = ["th-sambnd"]


@case("wrong-reference-type", "slice-sv", ["semantic.wrong_reference_type"],
      "theory_section_ids names a teach-back item")
def _(c):
    task(c, "task-kontroll-strom")["theory_section_ids"] = ["tb-ohm"]


@case("objective-cycle", "slice-sv", ["semantic.prerequisite_cycle"], "two objectives require each other")
def _(c):
    objective(c, "obj-ohm")["prerequisite_objective_ids"] = ["obj-prefix"]
    objective(c, "obj-prefix")["prerequisite_objective_ids"] = ["obj-ohm"]


@case("module-cycle", "exam-en", ["semantic.prerequisite_cycle"], "the two modules require each other")
def _(c):
    module_of(c, "mod-ohm")["prerequisite_module_ids"] = ["mod-networks"]


@case("core-without-theory", "slice-sv", ["semantic.core_objective_without_theory"],
      "no theory section teaches the core objective obj-ohm")
def _(c):
    section_of(c, "th-samband")["objective_ids"] = ["obj-prefix"]


@case("core-without-teach-back", "slice-sv", ["semantic.core_objective_without_teach_back"],
      "no teach-back item covers the core objective obj-ohm")
def _(c):
    c["modules"][0]["teach_back_items"][0]["objective_ids"] = ["obj-prefix"]


@case("core-without-application", "slice-sv", ["semantic.core_objective_without_application"],
      "no application task covers the core objective obj-ohm")
def _(c):
    task(c, "task-ovning-val")["objective_ids"] = ["obj-prefix"]
    task(c, "task-ovning-forklara")["objective_ids"] = ["obj-prefix"]


@case("module-missing-stage", "slice-sv", ["schema.min_items", "semantic.core_objective_without_teach_back"],
      "the module has no teach-back stage (teach_back_items is empty)")
def _(c):
    c["modules"][0]["teach_back_items"] = []


@case("task-unplaced", "slice-sv", ["semantic.task_unplaced"], "a check is listed nowhere")
def _(c):
    next(s for s in c["modules"][0]["theory_sections"] if s["microcheck_task_ids"])["microcheck_task_ids"].pop()


# ------------------------------------------------------------------ practice modes
@case("exam-without-assessments", "slice-sv", ["semantic.exam_without_assessments"],
      "practice_mode is exam but there are no assessments")
def _(c):
    c["metadata"]["practice_mode"] = "exam"


@case("exam-missing-final", "exam-en", ["semantic.final_exam_missing"],
      "a two-module exam course without a final exam")
def _(c):
    c["assessments"] = [a for a in c["assessments"] if a["kind"] != "final_exam"]
    c["tasks"] = [t for t in c["tasks"] if t["role"] != "final_exam"]


@case("project-without-brief", "slice-sv", ["semantic.project_brief_missing"],
      "practice_mode is project but project_brief is null")
def _(c):
    c["metadata"]["practice_mode"] = "project"


@case("exercises-with-project-brief", "project-en",
      ["semantic.project_brief_not_allowed", "semantic.milestone_outside_project"],
      "practice_mode is exercises but the project brief and milestones remain")
def _(c):
    c["metadata"]["practice_mode"] = "exercises"


@case("exercises-with-assessments", "exam-en",
      ["semantic.assessments_not_allowed", "semantic.assessment_ids_not_allowed", "semantic.exam_role_not_allowed"],
      "practice_mode is exercises but the exam assessments remain")
def _(c):
    c["metadata"]["practice_mode"] = "exercises"


@case("milestone-in-exam", "exam-en", ["semantic.milestone_outside_project"],
      "an exam-mode course uses a project_milestone task as an application task")
def _(c):
    t = task(c, "task-design-app")
    t["kind"] = "project_milestone"
    t["answer_spec"] = {"max_characters": 4000,
                        "deliverables": ["The circuit with the chosen values", "The calculation and the check"]}


@case("milestone-outside-brief", "project-en", ["semantic.milestone_outside_brief"],
      "a project_milestone task is missing from project_brief.milestone_task_ids")
def _(c):
    c["project_brief"]["milestone_task_ids"].remove("task-ms-report")


@case("milestone-kind", "project-en", ["semantic.milestone_kind"],
      "milestone_task_ids lists a numeric task")
def _(c):
    c["project_brief"]["milestone_task_ids"].append("task-sup-power")
    c["project_brief"]["supplemental_task_ids"].remove("task-sup-power")


# ------------------------------------------------------------------ Markdown and content policy
@case("markdown-javascript-link", "slice-sv", ["markdown.link_not_allowed"], "a theory section links to javascript:")
def _(c):
    section_of(c, "th-samband")["body_md"] += "\n\n[Klicka här](javascript:alert(1))"


@case("markdown-broken-anchor", "slice-sv", ["markdown.broken_anchor"], "a theory section links to a missing anchor")
def _(c):
    section_of(c, "th-samband")["body_md"] += "\n\nSe [avsnittet om effekt](#th-effekt)."


@case("markdown-image", "slice-sv", ["markdown.image_not_allowed"], "a theory section embeds a remote image")
def _(c):
    section_of(c, "th-samband")["body_md"] += "\n\n![Krets](https://example.com/krets.png)"


@case("placeholder-text", "slice-sv", ["semantic.placeholder_text"], 'a solution is only "TODO"')
def _(c):
    task(c, "task-kontroll-strom")["solution_md"] = "TODO"


@case("unverified-source-cited", "exam-en", ["semantic.unverified_source"],
      "a task cites the optional_unverified source as evidence")
def _(c):
    task(c, "task-ohm-app1")["source_ids"].append("src-wikipedia-ohm")


@case("citation-token", "exam-en", ["semantic.citation_token"],
      "a theory section contains a chat tool's citation tag")
def _(c):
    section_of(c, "th-power")["body_md"] += ' <cite index="2-1">P = V I</cite>'


@case("web-source-without-url", "slice-sv", ["semantic.source_url_missing"],
      "a source of kind web has url null")
def _(c):
    c["sources"][0]["url"] = None


@case("file-source-without-file-name", "exam-en", ["semantic.source_file_name_missing"],
      "a source of kind provided_file has file_name null")
def _(c):
    next(s for s in c["sources"] if s["id"] == "src-lab-handout")["file_name"] = None


@case("duplicate-option-label", "slice-sv", ["semantic.duplicate_option_label"],
      "two options of a single-choice task have the same text")
def _(c):
    options = task(c, "task-kontroll-prefix")["answer_spec"]["options"]
    options[3]["label_md"] = options[1]["label_md"]


@case("label-placeholders", "slice-sv", ["semantic.label_placeholders"], 'ui_labels.module_n lacks "{n}"')
def _(c):
    c["ui_labels"]["module_n"] = "Modul"


@case("minutes-range", "slice-sv", ["semantic.minutes_range"], "estimated_minutes.min is greater than max")
def _(c):
    c["metadata"]["estimated_minutes"] = {"min": 90, "max": 30}


# ------------------------------------------------------------------ hostile assets
SVG_HEAD = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10" width="10" height="10">'
HOSTILE_FILES = {
    "script.svg": (SVG_HEAD + '<script>alert(1)</script><rect width="10" height="10"/></svg>',
                   "svg", "asset.svg_forbidden", "a script element"),
    "onload.svg": ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10" onload="alert(1)">'
                   '<rect width="10" height="10"/></svg>', "svg", "asset.svg_forbidden", "an onload event handler"),
    "foreign-object.svg": (SVG_HEAD + '<foreignObject width="10" height="10"><div xmlns="http://www.w3.org/1999/xhtml">'
                           'x</div></foreignObject></svg>', "svg", "asset.svg_forbidden", "a foreignObject element"),
    "external-href.svg": (SVG_HEAD + '<use href="https://example.com/sprite.svg#icon"/></svg>',
                          "svg", "asset.svg_forbidden", "use with an external href"),
    "data-href.svg": ('<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
                      'viewBox="0 0 10 10"><use xlink:href="data:image/svg+xml;base64,PHN2Zy8+"/></svg>',
                      "svg", "asset.svg_forbidden", "use with a data: xlink:href"),
    "javascript-href.svg": (SVG_HEAD + '<use href="javascript:alert(1)"/></svg>',
                            "svg", "asset.svg_forbidden", "use with a javascript: href"),
    "style-url.svg": (SVG_HEAD + '<rect width="10" height="10" style="fill:url(https://example.com/p.svg#g)"/></svg>',
                      "svg", "asset.svg_forbidden", "a style attribute with an external url()"),
    "style-element.svg": (SVG_HEAD + '<style>@import url("https://example.com/x.css");</style></svg>',
                          "svg", "asset.svg_forbidden", "a style element with @import"),
    "image-element.svg": (SVG_HEAD + '<image href="https://example.com/x.png" width="10" height="10"/></svg>',
                          "svg", "asset.svg_forbidden", "an image element"),
    "animate-href.svg": (SVG_HEAD + '<a><animate attributeName="href" to="javascript:alert(1)"/></a></svg>',
                         "svg", "asset.svg_forbidden", "a and animate elements that set a javascript: href"),
    "processing-instruction.svg": ('<?xml version="1.0"?><?xml-stylesheet href="https://example.com/x.css"?>'
                                   + SVG_HEAD + '<rect width="10" height="10"/></svg>',
                                   "svg", "asset.svg_forbidden", "an xml-stylesheet processing instruction"),
    "doctype-entity.svg": ('<?xml version="1.0"?><!DOCTYPE svg [<!ENTITY x "boom">]>' + SVG_HEAD
                           + '<text x="1" y="5">&x;</text></svg>', "svg", "asset.svg_doctype",
                           "a DOCTYPE with an ENTITY declaration"),
    "not-svg-root.svg": ('<html xmlns="http://www.w3.org/1999/xhtml"><body>x</body></html>',
                         "svg", "asset.svg_invalid", "an XHTML root element"),
    "malformed.svg": (SVG_HEAD + '<g><rect width="10" height="10"/></svg>', "svg", "asset.svg_invalid",
                      "XML that is not well formed"),
    "png-bytes.svg": (None, "svg", "asset.mime_mismatch", "PNG bytes declared as image/svg+xml"),
    "svg-text.png": (SVG_HEAD + '<rect width="10" height="10"/></svg>', "raster", "asset.mime_mismatch",
                     "SVG text declared as image/png"),
    "latin1.svg": (None, "svg", "asset.svg_invalid", "text that is not UTF-8"),
}


def write_hostile(hostile):
    hostile.mkdir(parents=True, exist_ok=True)
    expected = {}
    for name, (text, declare, code, note) in HOSTILE_FILES.items():
        if name == "png-bytes.svg":
            data = (HERE / "assets" / "resistor-bands.png").read_bytes()
        elif name == "latin1.svg":
            data = (SVG_HEAD + '<text x="1" y="5">Motst\u00e5nd 4 \u00b0C</text></svg>').encode("latin-1")
        else:
            data = (text + "\n").encode("utf-8")
        (hostile / name).write_bytes(data)
        expected[name] = {"declare_as": declare, "error": code, "note": note}
    write_json(hostile / "_expected.json", expected)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Write the invalid courses and hostile image files.")
    parser.add_argument("--out", required=True, help="folder for invalid/ and assets-hostile/")
    args = parser.parse_args(argv)
    base_dir = Path(args.out)
    invalid = base_dir / "invalid"
    invalid.mkdir(parents=True, exist_ok=True)
    expected = {}
    for name, base, errors, note, fn in CASES:
        course = copy.deepcopy(load(base))
        fn(course)
        write_json(invalid / f"{name}.json", course)
        expected[f"{name}.json"] = {"base": f"{base}.json", "errors": sorted(errors), "note": note}
    for name, base, errors, note, transform in TEXT_CASES:
        if base is None:
            text = "[]\n"
        else:
            text = transform((HERE / f"{base}.json").read_text(encoding="utf-8"))
        (invalid / f"{name}.json").write_text(text, encoding="utf-8")
        expected[f"{name}.json"] = {"base": f"{base}.json" if base else None, "errors": sorted(errors), "note": note}
    # not UTF-8: the Swedish fixture encoded as Latin-1
    text = (HERE / "slice-sv.json").read_text(encoding="utf-8")
    (invalid / "bad-encoding.json").write_bytes(text.encode("latin-1", errors="replace"))
    expected["bad-encoding.json"] = {"base": "slice-sv.json", "errors": ["json.encoding"],
                                     "note": "the Swedish fixture saved as Latin-1 instead of UTF-8"}
    write_json(invalid / "_expected.json", dict(sorted(expected.items())))
    write_hostile(base_dir / "assets-hostile")


if __name__ == "__main__":
    main()
