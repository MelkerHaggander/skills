# Authoring a course

Write the course as a Python script that uses `scripts/author.py`. The helper writes valid course JSON, fills
everything that can be derived, writes the figures, and runs the skill's validator and builder. This file holds what
you need for a normal guide. Read another reference only for the cases listed in `SKILL.md`, section 7.

**Contents:** [Budget and size](#budget-and-size) · [The script](#the-script) · [Calls](#calls) ·
[What the helper fills in](#what-the-helper-fills-in) · [Content rules](#content-rules) ·
[Before you build](#before-you-build)

## Budget and size

Spend tokens on content, not on process.

- Plan with titles and IDs only. Write each text once, straight into the script: never draft theory, tasks or
  solutions in the chat or in your reasoning first.
- Research to a budget. With `materials_only`: no web. Otherwise one official reference (documentation, syllabus,
  standard) plus targeted lookups for specific claims, usually 3 to 8 pages. Open each page once and record it as a
  source with its note right away. Never open a page only to have something to cite.
- Size the course by `detail`, per module unless stated:

| Part | concise | balanced | thorough |
| --- | --- | --- | --- |
| Theory sections | 3 to 5 | 4 to 7 | 6 to 10 |
| Worked examples per section | 1 | 1 | 1 to 2 |
| Misconceptions per section | 0 to 1 | 1 | 1 to 2 |
| Checks per section | 1 | 1 to 2 | 1 to 2 |
| Teach-back points | one per section | one per section | one per section or central concept |
| Exercises (application) | 1 to 2 | 2 to 3 | 3 to 5 |
| Module exam questions (exam mode) | 4 to 6 | 5 to 8 | 6 to 10 |
| Recall tasks (from module 2) | 0 to 1 | 1 to 2 | 2 |
| Final exam questions (2+ modules) | 5 to 8 | 6 to 10 | 8 to 12 |

- Add a figure only where a diagram carries meaning that text cannot (a structure, a flow, a circuit, a timeline):
  at most one per module, two with `visual="frequent"`. `Figure` raises an error when a label does not fit its box, so
  no preview rounds are needed.
- In a programming subject, every output shown comes from `example()` or `run()`, and every numeric or output key is
  computed with code. A wrong `expect=` stops the script, so there is no separate verification pass.
- Split a long course into one file per module (`m1.py`, `m2.py`, ...), each with a function `add(c)` that `course.py`
  calls in order, so that a fix rewrites one file. Run `course.py` when all modules are written, fix every reported
  issue in one batch and run it again.

## The script

```python
import sys
sys.dont_write_bytecode = True                           # keep the skill folder unchanged
sys.path.insert(0, "<skill>/scripts")                    # the real path of this skill's scripts folder
from author import Course, Figure, example, run, code, text, md
WORK, OUT = "/tmp/study-work", "/mnt/user-data/outputs"  # working folder; outputs folder (else the current folder)

c = Course("python-functions", "Python functions", subject="Defining and using functions in Python 3",
           language="en", mode="exam", level="beginner", policy="open_research",
           scope="Define functions with parameters, return values and use them.",
           out_of_scope="Default values, *args, scope rules.", prerequisites="Variables, arithmetic, print().",
           resources="Python 3.10 or newer (IDLE is enough).", style="stepwise", detail="balanced",
           code_language="python", work_dir=WORK)
c.source("src_tut", "The Python Tutorial, 4.8 Defining Functions", url="https://docs.python.org/3/tutorial/controlflow.html",
         by="Python Software Foundation", note="def, parameters and return.")
c.objective("o_def", "Define and call functions", outcome="Writes a function with parameters and calls it.",
            criteria=["Defines a function with two parameters.", "Calls it with matching arguments."])
c.objective("o_ret", "Return values", outcome="Returns a result and uses it in the caller.",
            criteria=["Uses return, not print, for the result."], prereq="o_def")
c.limitation("Examples were run with Python 3.13 only.")

m = c.module("Defining and calling functions", summary="def, parameters, calls.", objectives=["o_def"])
s = m.section("def and parameters", sources="src_tut", body="""
    `def name(a, b):` defines a function ...
    """, examples=[example('''
    def greet(name):
        print("Hi", name)
    greet("Ada")''', expect="Hi Ada")],
    mistakes=["Calling `greet` without parentheses only names the function; it does not run it."])
s.choice("What does `greet` (without parentheses) do on its own line?", right="Nothing visible",
         wrong=["Prints *Hi*", "Raises a `TypeError`", "Asks for a name"],
         solution="A bare name is evaluated and discarded. *Prints Hi* needs a call: `greet(...)`.")
m.teach_back("Explain what happens step by step when `greet(\"Ada\")` runs.", sections=s)
m.code("Write `area(w, h)` that prints the area of a rectangle and call it for 3 by 4.",
       solution=code("def area(w, h):\n    print(w * h)\n\narea(3, 4)"), hint="Start with `def area(w, h):`.",
       rubric=[("Defines and calls", "No parameters, or the call does not match them.",
                "Two parameters, called once with 3 and 4, prints the product.", "Also calls it with other values.")])
e = m.exam("Defining functions")                       # exam mode: one per module
e.number("`def f(x): print(x * 2)` then `f(21)`. What is printed?", 42, solution="21 × 2.")

m2 = c.module("Returning values", summary="return and using results.", objectives=["o_ret"], prereq=m)
m2.recall().choice("Which line defines a function?", right="`def f(x):`", wrong=["`f(x):`", "`def f x:`"],
                   solution="...", objectives="o_def")
...
f = c.final_exam("Functions")                          # exam mode with 2+ modules
f.choice(..., objectives="o_ret")
c.build(f"{OUT}/python-functions.html")                # saves, validates, builds, checks; prints issues
```

## Calls

**Course**

| Call | Notes |
| --- | --- |
| `Course(id, title, *, subject, language, mode, level, scope, prerequisites, resources, ...)` | `mode`: exercises, exam or project. `level`: beginner, some_experience, basics_established, experienced or unsure. |
| more `Course` options | `out_of_scope`, `how_to_study`; `policy`: materials_only, materials_primary or open_research; `style`: stepwise, example_first or concept_first; `detail`: concise, balanced or thorough; `visual`: minimal, when_helpful or frequent; `contexts`, `education`; `curriculum`: `None` or the dict in `references/course-json.md`; `code_language`, `code_env`; `minutes=(low, high)`, only to state a higher course range; `labels`, `revision`, `work_dir`. |
| `c.objective(id, title, *, outcome, criteria, core=True, prereq=())` | You choose the ID (`o_...`), because tasks name it. |
| `c.source(id, title, *, note, url=None, by=None, file=None, locator=None, published=None, version=None, accessed=None, status=None)` | Kind and status follow from `url` or `file`; a web source gets today as `accessed`. Use `status="optional_unverified"` for a reading suggestion you did not open. |
| `c.limitation(text)` | What was not verified, simplifications, version notes. |
| `c.figure(id, figure_or_svg, *, alt, caption="", sources=())` | List the ID in a section's `figures=` as well. |
| `c.save()`, `c.build(path)` | Both print the validator's issues; `build` saves first. |

**Modules, theory and exams**

| Call | Notes |
| --- | --- |
| `m = c.module(title, *, summary, objectives, prereq=(), minutes=None)` | IDs `m1`, `m2`, ... |
| `s = m.section(title, *, body, objectives=None, examples=(), mistakes=(), figures=(), sources=())` | Give `objectives` when the module has several. `s.example(md)` and `s.mistake(md)` add more. |
| `m.teach_back(prompt, *, sections, objectives=None)` | Objectives default to those of the sections. |
| `m.recall()` | Questions on an earlier module's objective, shown first in this module: `m.recall().choice(...)`. Give `objectives=`. |
| `e = m.exam(title, *, minutes=None, aids=None, instructions=None)` | Exam mode: one per module. Its questions: `e.choice(...)` and so on. |
| `f = c.final_exam(title, *, modules=None, minutes=None, aids=None, instructions=None)` | Exam mode with two or more modules. Give each question `objectives=`. |
| `c.project(title, *, context, objectives, submission, known=False, options=(), template="")` | Project mode: the project brief. |
| `m.milestone(prompt, *, solution, rubric, deliverables)` | Project mode: a deliverable of the project. |

**Tasks**

A section's tasks are checks, shown after its teaching. A module's tasks are exercises in stage three.

| Call | Notes |
| --- | --- |
| `.choice(prompt, right, wrong=(), *, solution, options=None)` | `right` is a string for single choice, a list for multiple choice. The helper orders the options so that the keys spread over all positions; `options=[...]` (containing `right`) fixes the order, for example for numbers. |
| `.number(prompt, answer, *, solution, tol=0, rel=0, unit=None, sci=False)` | Absolute and relative tolerance; `sci=True` allows scientific notation. |
| `.open(prompt, *, solution, rubric)`, `.code(...)`, `.practical(...)` | `rubric=[(description, needs_work, meets_goal, extends_goal), ...]`. `.code` also takes `language` and `env`, `.practical` takes `fields`. |
| Every task also takes | `id`, `objectives`, `sections`, `sources` (not on a check), `hint` or `hints`, `instructions`. In project mode an exercise takes `supplemental=True`: it is then listed in the project brief, for a core objective that no milestone covers. |

**Content helpers**

| Call | Notes |
| --- | --- |
| `example(src, inputs=None, expect=None)`, `run(src, inputs=None)` | Real output of Python code; `inputs` feed `input()`. The environment variable `STUDY_PYTHONS=/path/a,/path/b` compares interpreters. |
| `code(src, lang)`, `text(s)`, `md(s)`, `duration(minutes)` | Markdown helpers. |
| `Figure(w, h, title, desc)` with `.box(x, y, w, h, text, color=, mono=)`, `.text(...)`, `.arrow(...)`, `.line(...)` | Colors: blue, orange, green, red, gray. Width up to 800, text 14 or larger. |

## What the helper fills in

- All IDs you do not give, `module_id`, the roles and the list each task belongs in, option IDs and `ui_labels`.
- A check's objectives and section. An exercise or exam question gets all objectives of its module and the sections
  that teach them: give `objectives=` when it covers only some.
- Default instructions for tasks and exams, exam aids and exam duration.
- The estimated minutes, from the planning figures. Pass `minutes=(low, high)` only when the learner needs more.
- The how-to-study text with a time table. To write your own, pass `how_to_study` and put `{module_table}` in it to
  keep the table.

The default texts exist in English and Swedish. For another language pass `instructions`, `aids`, the exam
`instructions`, `how_to_study`, `code_env`, the `label` of `example()` and `labels` (every key of
`assets/ui-labels.json`, translated).

## Content rules

All learner-facing text is in the course language. Markdown: CommonMark with tables and fenced code; no math
typesetting (write `×`, `²`, `≤`); link inside the guide with `[text](#id)`. Write 60 minutes or more as hours and
minutes ("1 h 45 min"), also in prose.

- **Objectives**: observable outcomes ("writes a function that returns ..."), not "understands". Mark `core` what
  the learner asked for and what later work needs. Each core objective is taught, taught back and applied.
- **Theory**: per central idea a clear explanation tied to the objective, a worked example with the reasoning
  visible, the common mistake with its correction, then a check on a new case or new values (its answer must not be
  readable from the example above it). A check comes after the teaching it tests. Fit the level: a beginner gets
  smaller steps and more worked examples; an experienced learner denser text and harder transfer.
- **Teach-back**: one short "Explain ..." or "Compare ..." point per section; together they cover the module.
- **Application**: at least one task per module that demands independent work beyond copying an example. In exam
  mode for a beginner, some experience or unsure: an untimed exercise on another case before the exam, and anything
  an exam asks the learner to produce is practised untimed first. Support fades: later tasks leave more choices to
  the learner.
- **Exams**: questions answerable without hints, each on a new case or new values, independent of each other. A
  module exam covers only its module; the final exam is short and combines modules.
- **Choice tasks**: one correct option, three or four in all; each wrong option comes from a real misconception and
  `solution` says why each is wrong, naming options by content (never by letter). Options similar in length and
  detail; no "all/none of the above"; mark a negation in bold. No wrong option may also be right when read
  literally (ask for output "without an error" when that matters). Multiple choice: every option decidable alone.
- **Number tasks**: state the unit and rounding in `instructions`. `tol` is half a unit in the last place for
  "round to d decimals" (0.05 for one decimal) and 0 for exact values; near zero use `tol`, not `rel`. The accepted
  window must exclude the typical wrong answers.
- **Open tasks** (`open`, `code`, `practical`, milestones): the guide has no hand-in and no self-assessment. The
  answer stays editable, is saved as the learner writes, and is compared with the solution and the rubric. Never
  write "submit for review" or "assess yourself" in a task, an instruction or `how_to_study`.
- **Rubrics**: 1 to 4 criteria, one per quality. `needs_work` names the expected shortfalls, `meets_goal` what the
  task asks for as features of the work, `extends_goal` something observable beyond it. A level never gives the
  answer away: describe the quality ("returns the computed total and the caller uses it"), never this task's code,
  value, wording or the mistakes to find. Each likely answer fits exactly one level.
- **Hints and solutions**: a hint nudges without the answer. A solution says why, names the typical error and points
  to the theory; for open work it is a model answer labelled as one possible answer that meets its own task.
- **Practical skills**: a written answer cannot show a movement or a working setup: use `practical` with fields for
  what happened and who observed it, and say what only an observed performance confirms.
- **Sources**: cite only pages you opened or material the learner gave you, for what they actually say. In the theory
  they belong to the section (`m.section(..., sources=...)`): the guide shows them once, after the section's checks,
  together with its figures' sources, so a check takes no `sources`. Put what you could not verify, simplifications
  and version differences in `c.limitation(...)`.

## Before you build

Check, without rereading everything:

- Every key is right (computed or run), and no wrong option also fits.
- Every number task states its unit and rounding.
- No rubric level reveals an answer.
- Each task can be done from its prompt and the theory it links.
- Exam questions are new cases.
- Sources support what they are cited for.
- The time ranges are the helper's or higher, never fitted to the time the learner asked for.

Then run `c.build(...)`: fix every error, look at every warning, run again.
