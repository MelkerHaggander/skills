"""The authoring helper (scripts/author.py): complete guides in every mode, derived fields and early errors."""
from __future__ import annotations

import collections
import json
import re
import subprocess
import sys

import pytest

from conftest import SKILL

import author

@pytest.fixture(autouse=True)
def cache_in_tmp(tmp_path, monkeypatch):
    """Code output is cached in the current folder. Keep it out of the repository."""
    monkeypatch.setattr(author, "_CACHE_FILE", str(tmp_path / ".runcache.json"))


RUBRIC = [("Explains", "States a fact only.", "Explains why, with one example.", "Compares two examples.")]


def course(tmp_path, mode="exercises", language="en", **kw) -> author.Course:
    c = author.Course("helper-test", "Helper test", subject="Functions", language=language, mode=mode, level="beginner",
                      scope="Write functions.", prerequisites="Variables.", resources="Python 3.10 or newer.",
                      code_language="python", work_dir=str(tmp_path), **kw)
    c.source("src_doc", "Documentation", url="https://docs.python.org/3/", note="Basis for the module.")
    c.objective("o_one", "Return values", outcome="Writes a function that returns a value.", criteria=["Uses return."])
    return c


def module(c, title="Return values", objective="o_one"):
    m = c.module(title, summary="How a value comes back.", objectives=[objective])
    s = m.section("The return statement", sources="src_doc", body="`return` hands a value back to the caller.",
                  examples=[author.example("def f():\n    return 2\nprint(f())", expect="2")],
                  mistakes=["Printing a value does not return it."])
    s.choice("What does `return` do?", right="It hands a value back", wrong=["It prints a value", "It ends the file"],
             solution="It hands the value to the caller.")
    m.teach_back("Explain what `return` does.", sections=s)
    m.code("Write `double(x)` and use it.", rubric=RUBRIC, solution=author.code("def double(x):\n    return 2 * x"))
    return m


def built(c, tmp_path) -> dict:
    assert c.build(str(tmp_path / "guide.html")), "the helper reported errors"
    assert (tmp_path / "guide.html").stat().st_size > 100_000
    return json.loads((tmp_path / "course.json").read_text(encoding="utf-8"))


def test_exercises(tmp_path):
    c = course(tmp_path)
    module(c)
    data = built(c, tmp_path)
    assert [t["role"] for t in data["tasks"]] == ["microcheck", "application"]
    assert data["metadata"]["estimated_minutes"]["max"] >= data["metadata"]["estimated_minutes"]["min"] > 0
    assert "| Return values |" in data["metadata"]["how_to_study_md"]


def test_exam_mode_with_recall_and_a_final_exam(tmp_path):
    c = course(tmp_path, "exam", language="sv")
    c.objective("o_two", "Use values", outcome="Uses a returned value.", criteria=["Calls the function."])
    first = module(c)
    first.exam("Return").number("`f(3)` returns 3 + 4. Which value?", 7, solution="3 + 4.")
    second = module(c, "Use values", "o_two")
    second.recall().choice("Which line returns 2?", right="`return 2`", wrong=["`print(2)`", "`2`"],
                           solution="Only `return`.", objectives="o_one")
    second.exam("Use").number("`g()` returns 5. What is `g() + 1`?", 6, solution="5 + 1.")
    c.final_exam("Functions").number("`h()` returns 2. What is `h() * h()`?", 4, solution="2 × 2.",
                                     objectives=["o_one", "o_two"])
    data = built(c, tmp_path)
    assert [a["kind"] for a in data["assessments"]] == ["module_exam", "module_exam", "final_exam"]
    assert all(a["default_duration_minutes"] >= 5 for a in data["assessments"])
    assert data["modules"][1]["recall_task_ids"] == ["m2-r1"]


def test_project_mode_with_a_supplemental_exercise(tmp_path):
    c = course(tmp_path, "project")
    c.objective("o_two", "Explain return", outcome="Explains what return does.", criteria=["Names the caller."])
    m = module(c)
    m.data["objective_ids"].append("o_two")
    m.data["theory_sections"][0]["objective_ids"].append("o_two")
    m.data["teach_back_items"][0]["objective_ids"].append("o_two")
    c.project("My helper", context="A small program of your own.", objectives=["o_one"], submission="Paste the code.",
              options=["A shopping list", "A converter"], template="Describe your choice.")
    m.milestone("Build it.", solution="One possible program.", rubric=RUBRIC, deliverables=["Code"], objectives="o_one")
    extra = m.open("Explain `return` in five sentences.", solution="One possible answer.", rubric=RUBRIC,
                   objectives="o_two", supplemental=True)
    brief = built(c, tmp_path)["project_brief"]
    assert brief["supplemental_task_ids"] == [extra] and len(brief["milestone_task_ids"]) == 1


def test_a_supplemental_exercise_needs_project_mode(tmp_path):
    m = module(course(tmp_path))
    with pytest.raises(ValueError, match="project mode"):
        m.open("Explain.", solution="An answer.", rubric=RUBRIC, supplemental=True)


def test_answer_keys_spread_over_the_positions(tmp_path):
    c = course(tmp_path)
    m = module(c)
    for i in range(11):
        m.choice(f"Question {i}?", right="right", wrong=["wrong one", "wrong two", "wrong three"], solution="Because.")
    data = c.course_dict()
    keys = collections.Counter(t["grading"]["rule"]["correct_option_id"] for t in data["tasks"]
                               if t["kind"] == "single_choice" and len(t["answer_spec"]["options"]) == 4)
    assert set(keys) == set("abcd") and max(keys.values()) - min(keys.values()) <= 2


def test_a_wrong_claim_about_output_stops_the_script():
    with pytest.raises(AssertionError, match="expected"):
        author.example("print(1 + 1)", expect="3")


def test_a_figure_label_that_does_not_fit_stops_the_script():
    figure = author.Figure(200, 100, "Box", "One box.")
    with pytest.raises(ValueError, match="wider than its box"):
        figure.box(10, 10, 60, 30, "a label that is far too long")


def test_the_documented_script_runs(tmp_path):
    """The example in references/authoring.md works; its two elided parts are filled in here."""
    text = (SKILL / "references" / "authoring.md").read_text(encoding="utf-8")
    script = re.search(r"## The script\n\n```python\n(.*?)\n```", text, re.S).group(1)
    script = script.replace("<skill>", str(SKILL)).replace("/tmp/study-work", str(tmp_path / "work"))
    script = script.replace("/mnt/user-data/outputs", str(tmp_path))
    more = '''
s2 = m2.section("return", sources="src_tut", body="`return` hands a value back.",
                examples=[example("def f():\\n    return 2\\nprint(f())", expect="2")], mistakes=["Printing is not it."])
s2.choice("What does `return` do?", right="It hands a value back", wrong=["It prints a value", "It ends the file"],
          solution="It hands the value to the caller.")
m2.teach_back("Explain what `return` does.", sections=s2)
m2.code("Write `double(x)`.", solution=code("def double(x):\\n    return 2 * x"),
        rubric=[("Returns", "Prints only.", "Returns the result and uses it.", "Tests two inputs.")])
m2.exam("Returning values").number("`g()` returns 2 + 3. Which value?", 5, solution="2 + 3.")
'''
    assert script.count("\n...\n") == 1 and script.count("f.choice(..., ") == 1
    script = script.replace("\n...\n", more)
    script = script.replace('f.choice(..., objectives="o_ret")',
                            'f.number("`h()` returns 6. What is `h() + 1`?", 7, solution="6 + 1.", objectives=["o_def", "o_ret"])')
    script = script.replace('solution="...", objectives="o_def")', 'solution="Only `def f(x):`.", objectives="o_def")')
    path = tmp_path / "course.py"
    path.write_text(script, encoding="utf-8")
    proc = subprocess.run([sys.executable, str(path)], capture_output=True, text=True, timeout=120, cwd=tmp_path)
    assert proc.returncode == 0 and "error" not in proc.stdout, proc.stdout + proc.stderr
    assert (tmp_path / "python-functions.html").is_file()
