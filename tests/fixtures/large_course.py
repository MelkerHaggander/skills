#!/usr/bin/env python3
"""Write a large, valid course JSON file for build and browser stress tests.

Usage (from any directory):
  python3 tests/fixtures/large_course.py OUTPUT.json [--modules 12] [--sections 3] [--applications 12]

The course is in exercises mode and fully deterministic: the same options
always give the same bytes. Each module treats one rate of the form
Q = A / B (speed, density, pressure and so on) and has:

* one core objective, one theory section and one teach-back item per section;
  every theory section has a heading, a fenced Python block, a table, a worked
  example and a misconception, and links to its objective;
* three microchecks per section (numeric, single choice, multiple choice);
* the application tasks (default 12: six numeric, two single choice, one
  multiple choice, one open response, one code submission and one practical
  evidence task, the last three graded with a rubric);
* one recall task (the first module has no earlier module to recall, so it has
  a warm-up microcheck on the prerequisite instead).

Choice options come in varied orders (SINGLE_ORDERS, MULTIPLE_ORDERS), so the
answer keys spread over the option positions as the validator expects.

With the defaults that is 12 modules and 22 tasks per module (264 tasks).
The course also has two sources (one provided, one optional further reading
that nothing cites) and the complete English label baseline from study/assets/ui-labels.json. Numbers are
computed here, so every answer key matches its solution.

Exit codes: 0 written, 2 usage error, 4 I/O error.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LABELS = ROOT / "study" / "assets" / "ui-labels.json"

# key, rate name, numerator (name, unit, symbol, scale), denominator (name, unit, symbol, scale), rate unit,
# example context. The scales keep the generated numbers in a realistic range for each context.
CONTEXTS = [
    ("speed", "Average speed", ("distance", "km", "d", 1), ("time", "h", "t", 1), "km/h", "a cycling trip"),
    ("density", "Density", ("mass", "g", "m", 1), ("volume", "cm³", "V", 10), "g/cm³", "a block of metal"),
    ("pressure", "Pressure", ("force", "N", "F", 10), ("area", "m²", "A", 0.1), "Pa", "a crate standing on the floor"),
    ("power", "Power", ("energy", "J", "E", 1000), ("time", "s", "t", 10), "W", "a kettle heating water"),
    ("current", "Electric current", ("charge", "C", "Q", 10), ("time", "s", "t", 100), "A", "a charging battery"),
    ("flow", "Flow rate", ("volume", "L", "V", 1), ("time", "min", "t", 1), "L/min", "a garden hose"),
    ("price", "Unit price", ("cost", "EUR", "C", 0.1), ("mass", "kg", "m", 1), "EUR/kg", "buying apples"),
    ("concentration", "Concentration", ("mass of salt", "g", "m", 1), ("volume", "L", "V", 1), "g/L",
     "a salt solution"),
    ("growth", "Growth rate", ("height gain", "cm", "h", 0.1), ("time", "days", "t", 2), "cm/day", "a bean plant"),
    ("heating", "Heating rate", ("temperature rise", "°C", "ΔT", 1), ("time", "min", "t", 1), "°C/min",
     "an oven warming up"),
    ("datarate", "Data rate", ("data", "MB", "D", 1), ("time", "s", "t", 1), "MB/s", "a file download"),
    ("economy", "Fuel economy", ("distance", "km", "d", 5), ("fuel", "L", "f", 10), "km/L", "a car journey"),
]
RATE_SYMBOL = "r"
APPLICATION_PATTERN = ["numeric", "numeric", "single_choice", "numeric", "multiple_choice", "numeric",
                       "open_response", "numeric", "code_submission", "numeric", "single_choice", "practical_evidence"]
SECTION_FOCUS = ["Computing the rate", "Solving for the other quantities", "Checking a result"]
# The guide never shuffles options, so the generator varies their order: the n-th single-choice task uses
# SINGLE_ORDERS[n % 6] (the key takes each position equally often, without a fixed rhythm), and the n-th
# multiple-choice task uses MULTIPLE_ORDERS[n % 4], where odd tasks state a wrong unit instead of the right one.
# No position is then correct in every multiple-choice task once a course has three of them.
SINGLE_ORDERS = [(0, 1, 2), (1, 0, 2), (2, 0, 1), (0, 2, 1), (1, 2, 0), (2, 1, 0)]
MULTIPLE_ORDERS = [(0, 1, 2, 3), (2, 0, 3, 1), (1, 3, 0, 2), (3, 2, 1, 0)]


def num(value: float) -> str:
    """A given value as shown to the learner: at most six significant digits, no exponent, no trailing zeros."""
    text = f"{value:.6g}"
    if "e" in text:
        text = f"{value:.0f}"
    return text


def sig(value: float) -> str:
    """A result rounded to three significant digits (whole numbers from 1000 up), as written in solutions."""
    if abs(value) >= 1000:
        return f"{round(value):d}"
    return f"{value:.3g}"


def exact(value: float) -> float:
    return float(f"{value:.6g}")


class Builder:
    def __init__(self, modules: int, sections: int, applications: int):
        self.n_modules = modules
        self.n_sections = sections
        self.n_applications = applications
        self.objectives: list[dict] = []
        self.modules: list[dict] = []
        self.tasks: list[dict] = []
        self.n_single = 0    # choice tasks written so far: they pick the option order (SINGLE_ORDERS,
        self.n_multiple = 0  # MULTIPLE_ORDERS), so that the keys spread over the positions

    # ------------------------------------------------------------ helpers
    def context(self, k: int):
        key, rate, numerator, denominator, unit, example = CONTEXTS[k % len(CONTEXTS)]
        part = k // len(CONTEXTS)
        title = rate if part == 0 else f"{rate}, part {part + 1}"
        return key, title, rate, numerator[:3], denominator[:3], unit, example

    def values(self, k: int, j: int) -> tuple[float, float]:
        """A deterministic numerator and denominator for module k, item j, exactly as the learner sees them."""
        a_scale = CONTEXTS[k % len(CONTEXTS)][2][3]
        b_scale = CONTEXTS[k % len(CONTEXTS)][3][3]
        a = 12 + 7 * ((3 * k + 5 * j) % 23) + (j % 4) * 0.5
        b = 2 + ((k + 2 * j) % 9) * 0.5
        return float(num(a * a_scale)), float(num(b * b_scale))

    def task(self, **fields) -> dict:
        base = {"source_ids": [], "hints_md": []}
        base.update(fields)
        order = ["id", "module_id", "kind", "role", "objective_ids", "prompt_md", "response_instructions_md",
                 "theory_section_ids", "source_ids", "hints_md", "solution_md", "answer_spec", "grading"]
        task = {key: base[key] for key in order}
        self.tasks.append(task)
        return task

    @staticmethod
    def rubric(prefix: str, focus: str) -> dict:
        return {"method": "manual", "rubric": {"criteria": [
            {"id": f"{prefix}-method", "description": f"Uses the right relation for {focus}",
             "needs_work": "The relation is missing or used the wrong way round",
             "meets_goal": "States the relation and applies it to the given numbers",
             "extends_goal": "Also explains why the relation has this form"},
            {"id": f"{prefix}-units", "description": "Gives every value with its unit",
             "needs_work": "Units are missing or wrong",
             "meets_goal": "Every value has the correct unit",
             "extends_goal": "Checks the result with an estimate"},
        ]}}

    # ------------------------------------------------------------ tasks
    def numeric(self, tid, k, s, role, j, solve="rate") -> dict:
        _, _, rate, (a_name, a_unit, a_sym), (b_name, b_unit, b_sym), q_unit, example = self.context(k)
        a, b = self.values(k, j)
        q = a / b
        mid, obj, sec = self.mid(k), self.oid(k, s), self.sid(k, s)
        qq = float(f"{q:.4g}")  # a given rate is shown with four significant digits
        if solve == "rate":
            prompt = (f"For {example}, the {a_name} is {num(a)} {a_unit} and the {b_name} is {num(b)} {b_unit}. "
                      f"What is the {rate.lower()}?")
            expected, unit = q, q_unit
            solution = (f"{rate} = {a_name} / {b_name} = {num(a)} {a_unit} / {num(b)} {b_unit} "
                        f"= {sig(q)} {q_unit}.")
        elif solve == "numerator":
            prompt = (f"For {example}, the {rate.lower()} is {num(qq)} {q_unit} and the {b_name} is {num(b)} "
                      f"{b_unit}. What is the {a_name}?")
            expected, unit = qq * b, a_unit
            solution = (f"{a_name.capitalize()} = {rate.lower()} · {b_name} = {num(qq)} {q_unit} · {num(b)} "
                        f"{b_unit} = {sig(qq * b)} {a_unit}.")
        else:
            prompt = (f"For {example}, the {rate.lower()} is {num(qq)} {q_unit} and the {a_name} is {num(a)} "
                      f"{a_unit}. What is the {b_name}?")
            expected, unit = a / qq, b_unit
            solution = (f"{b_name.capitalize()} = {a_name} / {rate.lower()} = {num(a)} {a_unit} / {num(qq)} "
                        f"{q_unit} = {sig(a / qq)} {b_unit}.")
        return self.task(
            id=tid, module_id=mid, kind="numeric", role=role, objective_ids=[obj], prompt_md=prompt,
            response_instructions_md=f"Enter the {('rate' if solve == 'rate' else 'value')} in {unit}, rounded to "
                                     "three significant digits.",
            theory_section_ids=[sec],
            hints_md=[f"Write the relation {rate.lower()} = {a_name} / {b_name} first, then solve for the unknown."],
            solution_md=solution + " Answers within 1 % are accepted.",
            answer_spec={"unit_label": unit, "allow_scientific_notation": False},
            grading={"method": "automatic", "max_points": 1,
                     "rule": {"type": "numeric", "expected": exact(expected), "absolute_tolerance": 0,
                              "relative_tolerance": 0.01}})

    def ordered(self, options: list[dict], orders: list[tuple], counter: str) -> list[dict]:
        """The options in the next order of ``orders``; ``counter`` names the attribute that counts the tasks."""
        n = getattr(self, counter)
        setattr(self, counter, n + 1)
        return [options[i] for i in orders[n % len(orders)]]

    def single(self, tid, k, s, role) -> dict:
        _, _, rate, (a_name, _, a_sym), (b_name, _, b_sym), _, _ = self.context(k)
        q_sym = RATE_SYMBOL
        options = [{"id": "o-a", "label_md": f"`{a_sym} · {q_sym}`"},
                   {"id": "o-b", "label_md": f"`{a_sym} / {q_sym}`"},
                   {"id": "o-c", "label_md": f"`{q_sym} / {a_sym}`"}]
        return self.task(
            id=tid, module_id=self.mid(k), kind="single_choice", role=role, objective_ids=[self.oid(k, s)],
            prompt_md=f"The {rate.lower()} is `{q_sym} = {a_sym} / {b_sym}`. Which expression gives the {b_name}?",
            response_instructions_md="Choose one answer.",
            theory_section_ids=[self.sid(k, s)],
            hints_md=[f"Multiply both sides by {b_sym}, then divide by {q_sym}."],
            solution_md=f"From `{q_sym} = {a_sym} / {b_sym}` follows `{q_sym} · {b_sym} = {a_sym}`, so "
                        f"`{b_sym} = {a_sym} / {q_sym}`. The other expressions have the wrong unit.",
            answer_spec={"options": self.ordered(options, SINGLE_ORDERS, "n_single")},
            grading={"method": "automatic", "max_points": 1,
                     "rule": {"type": "single_choice", "correct_option_id": "o-b"}})

    def multiple(self, tid, k, s, role) -> dict:
        _, _, rate, (a_name, a_unit, _), (b_name, b_unit, _), q_unit, _ = self.context(k)
        right_unit = self.n_multiple % 2 == 0  # odd tasks state the inverted unit, a wrong option
        unit = q_unit if right_unit else f"{b_unit}/{a_unit}"
        options = [
            {"id": "o-unit", "label_md": f"Its unit is {unit}."},
            {"id": "o-double", "label_md": f"Doubling the {a_name} with the same {b_name} doubles it."},
            {"id": "o-same", "label_md": f"Doubling the {b_name} with the same {a_name} leaves it unchanged."},
            {"id": "o-half", "label_md": f"Doubling the {b_name} with the same {a_name} halves it."}]
        unit_note = "" if right_unit else f", not {unit}"
        return self.task(
            id=tid, module_id=self.mid(k), kind="multiple_choice", role=role, objective_ids=[self.oid(k, s)],
            prompt_md=f"Which statements about the {rate.lower()} are true? Select all that apply.",
            response_instructions_md="Select every true statement.",
            theory_section_ids=[self.sid(k, s)],
            solution_md=f"The {rate.lower()} is the {a_name} per {b_name}, so its unit is {q_unit}{unit_note}. "
                        f"Doubling the {a_name} with the same {b_name} doubles the rate; doubling the {b_name} halves "
                        "it, so it does not stay unchanged.",
            answer_spec={"options": self.ordered(options, MULTIPLE_ORDERS, "n_multiple")},
            grading={"method": "automatic", "max_points": 2,
                     "rule": {"type": "multiple_choice",
                              "correct_option_ids": ["o-unit", "o-double", "o-half"] if right_unit
                              else ["o-double", "o-half"]}})

    def open_response(self, tid, k, s) -> dict:
        _, _, rate, (a_name, a_unit, _), (b_name, b_unit, _), q_unit, example = self.context(k)
        return self.task(
            id=tid, module_id=self.mid(k), kind="open_response", role="application", objective_ids=[self.oid(k, s)],
            prompt_md=f"Explain to a classmate how to find the {rate.lower()} for {example}, and how to check that "
                      "the answer is reasonable.",
            response_instructions_md="Write a few sentences with one example of your own, including units.",
            theory_section_ids=[self.sid(k, s)],
            hints_md=[f"Start with what is measured: the {a_name} and the {b_name}."],
            solution_md=f"Divide the {a_name} ({a_unit}) by the {b_name} ({b_unit}) to get {q_unit}. Check the unit, "
                        "then estimate with rounded numbers to see that the size of the result is plausible.",
            answer_spec={"max_characters": 3000},
            grading=self.rubric(f"crit-{tid}", f"the {rate.lower()}"))

    def code(self, tid, k, s) -> dict:
        key, _, rate, (a_name, _, _), (b_name, _, _), q_unit, _ = self.context(k)
        func = f"{key}_rate"
        return self.task(
            id=tid, module_id=self.mid(k), kind="code_submission", role="application",
            objective_ids=[self.oid(k, s)],
            prompt_md=f"Write a Python function `{func}(a, b)` that returns the {rate.lower()} in {q_unit} for a "
                      f"{a_name} `a` and a {b_name} `b`, and raises `ValueError` when `b` is not greater than 0.",
            response_instructions_md="Paste the function and one example call with its output.",
            theory_section_ids=[self.sid(k, s)],
            hints_md=["Check `b` before you divide."],
            solution_md=f"```python\ndef {func}(a, b):\n    if b <= 0:\n        raise ValueError(\"b must be > 0\")\n"
                        f"    return a / b\n\n\nprint({func}(12, 4))  # 3.0\n```\n\nThe check comes first, so a "
                        "division by zero cannot happen.",
            answer_spec={"language": "Python", "max_characters": 4000,
                         "execution_environment_md": "Any Python 3 interpreter. No packages are needed."},
            grading=self.rubric(f"crit-{tid}", f"the {rate.lower()}"))

    def practical(self, tid, k, s) -> dict:
        _, _, rate, (a_name, a_unit, _), (b_name, b_unit, _), q_unit, example = self.context(k)
        return self.task(
            id=tid, module_id=self.mid(k), kind="practical_evidence", role="application",
            objective_ids=[self.oid(k, s)],
            prompt_md=f"Find a real example similar to {example}. Measure or look up the {a_name} and the {b_name}, "
                      f"then compute the {rate.lower()}.",
            response_instructions_md="Describe what you measured or looked up, give each value with its unit and "
                                     "show the calculation.",
            theory_section_ids=[self.sid(k, s)],
            hints_md=["Write down each value with its unit as soon as you have it."],
            solution_md=f"Your result is the {a_name} divided by the {b_name}, in {q_unit}. Compare it with the "
                        "worked example of the theory section to check that its size is plausible.",
            answer_spec={"max_characters": 3000,
                         "observation_fields": [f"{a_name.capitalize()} ({a_unit})", f"{b_name.capitalize()} ({b_unit})",
                                                f"{rate} ({q_unit})"]},
            grading=self.rubric(f"crit-{tid}", f"the {rate.lower()}"))

    # ------------------------------------------------------------ IDs
    @staticmethod
    def mid(k: int) -> str:
        return f"mod-{k + 1:02d}"

    @staticmethod
    def oid(k: int, s: int) -> str:
        return f"obj-{k + 1:02d}-{s + 1}"

    @staticmethod
    def sid(k: int, s: int) -> str:
        return f"th-{k + 1:02d}-{s + 1}"

    # ------------------------------------------------------------ module
    def section(self, k: int, s: int) -> dict:
        key, _, rate, (a_name, a_unit, a_sym), (b_name, b_unit, b_sym), q_unit, example = self.context(k)
        a, b = self.values(k, 100 + s)
        q = a / b
        focus = SECTION_FOCUS[s % len(SECTION_FOCUS)] + ("" if s < len(SECTION_FOCUS) else f" ({s + 1})")
        rows = "\n".join(f"| {num(x)} {a_unit} | {num(y)} {b_unit} | {sig(x / y)} {q_unit} |"
                         for x, y in (self.values(k, 200 + s + i) for i in range(4)))
        a_var = a_sym if a_sym.isidentifier() and a_sym.isascii() else "a"
        b_var = b_sym if b_sym.isidentifier() and b_sym.isascii() else "b"
        r = RATE_SYMBOL
        body = (f"### {focus}\n\n"
                f"The **{rate.lower()}** tells how much {a_name} there is per unit of {b_name}: "
                f"`{r} = {a_sym} / {b_sym}`, measured in {q_unit}. This section supports the objective "
                f"*{self.objective_title(k, s)}*.\n\n"
                f"| {a_name.capitalize()} | {b_name.capitalize()} | {rate} |\n|---:|---:|---:|\n{rows}\n\n"
                f"The same calculation in Python:\n\n```python\n{a_var} = {num(a)}  # {a_unit}\n"
                f"{b_var} = {num(b)}  # {b_unit}\n{r} = {a_var} / {b_var}\n"
                f"print(round({r}, 2), \"{q_unit}\")  # {round(q, 2)} {q_unit}\n```\n\n"
                "Always write the unit next to each number, and check that the unit of the result is the unit of "
                "the rate.")
        if s > 0:
            body += f" The previous section, [{SECTION_FOCUS[(s - 1) % len(SECTION_FOCUS)].lower()}](#{self.sid(k, s - 1)}), " \
                    "introduced the relation."
        return {
            "id": self.sid(k, s),
            "title": f"{rate}: {focus.lower()}",
            "objective_ids": [self.oid(k, s)],
            "body_md": body,
            "worked_examples_md": [
                f"**{example.capitalize()}.** The {a_name} is {num(a)} {a_unit} and the {b_name} is {num(b)} "
                f"{b_unit}.\n\n1. Write the relation: {RATE_SYMBOL} = {a_name} / {b_name}.\n"
                f"2. Insert the values with units.\n"
                f"3. {RATE_SYMBOL} = {num(a)} {a_unit} / {num(b)} {b_unit} = {sig(q)} {q_unit}."],
            "misconceptions_md": [
                f"> \"A larger {b_name} gives a larger {rate.lower()}.\"\n\nNot when the {a_name} stays the same: "
                f"the {b_name} is in the denominator, so a larger {b_name} gives a smaller rate."],
            "microcheck_task_ids": [f"t-{k + 1:02d}-mc-{s + 1}-{n}" for n in (1, 2, 3)],
            "asset_ids": [],
            "source_ids": ["src-notes"],
        }

    def objective_title(self, k: int, s: int) -> str:
        _, _, rate, (a_name, _, _), (b_name, _, _), _, _ = self.context(k)
        titles = [f"Compute the {rate.lower()}", f"Solve for the {a_name} or the {b_name}",
                  f"Check a result for the {rate.lower()}"]
        return titles[s % 3] + ("" if s < 3 else f" ({s + 1})")

    def outcome(self, k: int, s: int) -> str:
        _, _, rate, (a_name, _, _), (b_name, _, _), q_unit, _ = self.context(k)
        outcomes = [f"Computes the {rate.lower()} from a given {a_name} and {b_name}, with the unit {q_unit}.",
                    f"Solves {rate.lower()} = {a_name} / {b_name} for the {a_name} or the {b_name}, with units.",
                    f"Checks a result for the {rate.lower()} with its unit and a rounded estimate."]
        return outcomes[s % 3]

    def module(self, k: int) -> None:
        _, title, rate, (a_name, _, _), (b_name, _, _), q_unit, example = self.context(k)
        mid = self.mid(k)
        for s in range(self.n_sections):
            prereq = [self.oid(k, s - 1)] if s > 0 else ([self.oid(k - 1, 0)] if k > 0 else [])
            self.objectives.append({
                "id": self.oid(k, s), "title": self.objective_title(k, s),
                "observable_outcome": self.outcome(k, s),
                "core": True, "prerequisite_objective_ids": prereq,
                "success_criteria": [f"Uses {rate.lower()} = {a_name} / {b_name} the right way round",
                                     "Gives the result with its unit"]})
        sections = [self.section(k, s) for s in range(self.n_sections)]
        for s in range(self.n_sections):
            self.numeric(f"t-{k + 1:02d}-mc-{s + 1}-1", k, s, "microcheck", 10 + s)
            self.single(f"t-{k + 1:02d}-mc-{s + 1}-2", k, s, "microcheck")
            self.multiple(f"t-{k + 1:02d}-mc-{s + 1}-3", k, s, "microcheck")
        applications = []
        solve_cycle = ["rate", "numerator", "denominator"]
        for j in range(self.n_applications):
            tid = f"t-{k + 1:02d}-app-{j + 1:02d}"
            s = j % self.n_sections
            kind = APPLICATION_PATTERN[j % len(APPLICATION_PATTERN)]
            if kind == "numeric":
                self.numeric(tid, k, s, "application", 30 + j, solve_cycle[j % 3])
            elif kind == "single_choice":
                self.single(tid, k, s, "application")
            elif kind == "multiple_choice":
                self.multiple(tid, k, s, "application")
            elif kind == "open_response":
                self.open_response(tid, k, s)
            elif kind == "code_submission":
                self.code(tid, k, s)
            else:
                self.practical(tid, k, s)
            applications.append(tid)
        recall_id = f"t-{k + 1:02d}-recall"
        if k == 0:
            # No earlier module to recall: the first module opens with a warm-up microcheck on the
            # prerequisite, division with decimals, instead of a recall task.
            recall_id = "t-01-warmup"
            sections[0]["microcheck_task_ids"].insert(0, recall_id)
            self.task(
                id=recall_id, module_id=mid, kind="numeric", role="microcheck", objective_ids=[self.oid(0, 0)],
                prompt_md="Before you start: what is 7.5 / 2.5?",
                response_instructions_md="Enter the result as a number.",
                theory_section_ids=[self.sid(0, 0)],
                hints_md=["Ask how many times 2.5 fits into 7.5."],
                solution_md="7.5 / 2.5 = 3, because 3 · 2.5 = 7.5.",
                answer_spec={"unit_label": None, "allow_scientific_notation": False},
                grading={"method": "automatic", "max_points": 1,
                         "rule": {"type": "numeric", "expected": 3, "absolute_tolerance": 0, "relative_tolerance": 0}})
        else:
            task = self.numeric(recall_id, k - 1, 0, "review", 70)
            task["module_id"] = mid  # its home is this module's recall block
        teach_back = [{
            "id": f"tb-{k + 1:02d}-{s + 1}", "objective_ids": [self.oid(k, s)],
            "prompt_md": f"Explain in your own words how to {self.objective_title(k, s)[0].lower()}"
                         f"{self.objective_title(k, s)[1:]}, with one example of your own.",
            "theory_section_ids": [self.sid(k, s)]} for s in range(self.n_sections)]
        self.modules.append({
            "id": mid, "title": title,
            "summary_md": f"The {rate.lower()} ({q_unit}) of {example}: computing it, solving for the other "
                          "quantities and checking the result.",
            "estimated_minutes": {"min": 60, "max": 90},
            "objective_ids": [self.oid(k, s) for s in range(self.n_sections)],
            "prerequisite_module_ids": [self.mid(k - 1)] if k > 0 else [],
            "recall_task_ids": [recall_id] if k > 0 else [],
            "theory_sections": sections,
            "teach_back_items": teach_back,
            "application_task_ids": applications,
            "assessment_ids": [],
        })

    def course(self, labels: dict) -> dict:
        for k in range(self.n_modules):
            self.module(k)
        minutes = sum(m["estimated_minutes"]["min"] for m in self.modules)
        minutes_max = sum(m["estimated_minutes"]["max"] for m in self.modules)
        return {
            "schema_version": "1.0.0",
            "course_id": "large-rates-course",
            "course_revision": "1",
            "metadata": {
                "title": "Rates and ratios in everyday quantities",
                "subject": "Applied mathematics: rates of the form Q = A / B",
                "language": "en",
                "practice_mode": "exercises",
                "learner_level": "some_experience",
                "scope_md": "Rates such as speed, density, pressure and power: computing them, solving for the other "
                            "quantities and checking results with units.",
                "out_of_scope_md": "Rates that change over time, calculus and statistics.",
                "prerequisites_md": "You can divide and multiply decimal numbers and rearrange `r = a / b`.",
                "required_resources_md": "A calculator. A Python 3 interpreter for the code tasks.",
                "estimated_minutes": {"min": minutes, "max": minutes_max},
                "how_to_study_md": "Work through the modules in order. Each module after the first starts with a "
                                   "recall task, then theory with checks, teach-back and application tasks.",
                "material_policy": "materials_primary",
                "curriculum": None,
            },
            "preferences_applied": {"explanation_style": "stepwise", "detail_level": "balanced",
                                    "example_contexts": [], "visual_support": "minimal", "education_context": None},
            "ui_labels": labels,
            "objectives": self.objectives,
            "sources": [
                {"id": "src-notes", "kind": "provided_text", "title": "Generated practice notes on rates",
                 "publisher_or_author": None, "url": None, "file_name": None, "locator": None,
                 "published_or_updated": None, "version": None, "accessed_on": None, "status": "provided",
                 "use_note": "Written by tests/fixtures/large_course.py for build tests; the numbers are computed by "
                             "the generator."},
                {"id": "src-si-brochure", "kind": "web", "title": "The International System of Units (SI)",
                 "publisher_or_author": "Bureau International des Poids et Mesures (BIPM)",
                 "url": "https://www.bipm.org/en/publications/si-brochure", "file_name": None, "locator": None,
                 "published_or_updated": None, "version": None, "accessed_on": None,
                 "status": "optional_unverified",
                 "use_note": "Optional further reading on units. It was not checked for this generated course and "
                             "is not used as evidence."},
            ],
            "assets": [],
            "modules": self.modules,
            "tasks": self.tasks,
            "assessments": [],
            "project_brief": None,
            "limitations": ["A generated course for build and browser tests: the contexts and numbers are synthetic, "
                            "and the course follows no curriculum."],
        }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("output", type=Path, help="course JSON file to write")
    parser.add_argument("--modules", type=int, default=12, help="number of modules, 1 to 50 (default 12)")
    parser.add_argument("--sections", type=int, default=3, help="theory sections per module, 1 to 12 (default 3)")
    parser.add_argument("--applications", type=int, default=12,
                        help="application tasks per module, at least --sections and at most 100 (default 12)")
    args = parser.parse_args(argv)
    if not 1 <= args.modules <= 50:
        parser.error("--modules must be between 1 and 50")
    if not 1 <= args.sections <= 12:
        parser.error("--sections must be between 1 and 12")
    if not args.sections <= args.applications <= 100:
        parser.error("--applications must be at least --sections (each objective needs one) and at most 100")
    try:
        labels = json.loads(LABELS.read_text(encoding="utf-8"))["baseline"]["en"]
    except (OSError, ValueError, KeyError) as exc:
        print(f"io error: cannot read the English label baseline: {exc}", file=sys.stderr)
        return 4
    course = Builder(args.modules, args.sections, args.applications).course(labels)
    text = json.dumps(course, ensure_ascii=False, indent=1) + "\n"
    try:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        tmp = args.output.with_name(args.output.name + ".tmp")
        tmp.write_text(text, encoding="utf-8", newline="\n")
        tmp.replace(args.output)
    except OSError as exc:
        print(f"io error: {exc}", file=sys.stderr)
        return 4
    n_modules = len(course["modules"])
    print(f"OK wrote {args.output} ({len(text.encode('utf-8'))} bytes, "
          f"{n_modules} module{'' if n_modules == 1 else 's'}, {len(course['tasks'])} tasks)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
