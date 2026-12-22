"""Authoring helper: write a Study course as a short Python script instead of raw JSON.

    import sys
    sys.dont_write_bytecode = True  # keep the skill folder unchanged
    sys.path.insert(0, "<skill>/scripts")
    from author import Course, Figure, example, run, code, text
    c = Course("python-basics", "Python basics", subject=..., language="en", mode="exam", level="beginner", ...)
    ...
    c.build("/mnt/user-data/outputs/python-basics.html")

The helper fills what can be derived: IDs, module_id, roles, the list a task belongs in, objective and theory
section links, default instructions (en, sv), rubric IDs, option IDs and an even spread of answer key positions,
estimated_minutes from the planning figures, the how-to-study time table and ui_labels (en, sv). It writes
course.json and the figures, then runs the skill's own validator and builder. references/authoring.md documents it.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import textwrap

# The installed skill folder may be read-only and must stay unchanged: write no bytecode caches into it.
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from studykit import placement as _place  # noqa: E402
from studykit import semantic as _semantic  # noqa: E402

LANG = {"lang": "en"}

TEXT = {
    "en": {
        "choice": "Answer from memory first; open a hint or the solution only after you have answered.",
        "number": "Answer with a number.",
        "open": "Write your answer in full sentences.",
        "code": "Write the complete program.",
        "practical": "Do the task, then record what actually happened in the fields.",
        "milestone": "Make the parts listed below and describe them in your answer.",
        "env": "Your own {language} environment. The guide stores your code as text and does not run it.",
        "aids": "None: answer from memory.",
        "exam": "The questions appear when the attempt starts. A timed attempt cannot be paused.",
        "output": "Output:",
        "table": ("| Module | Estimated time |\n| --- | --- |\n{rows}\n\nWork through the modules in order. In each "
                  "module: read a section, try its examples, answer its checks, then go on. After the theory, explain "
                  "the teach-back points aloud, then do the exercises{exam}. The whole course is estimated at "
                  "{total}."),
        "table_exam": " and take the module exam, first untimed as practice if you like, then timed",
        "row": "| {title} | {time} |",
        "range": "{a} to {b}", "h": "{h} h", "hm": "{h} h {m} min", "m": "{m} min",
    },
    "sv": {
        "choice": "Svara ur minnet först; öppna en ledtråd eller lösningen först när du har svarat.",
        "number": "Svara med ett tal.",
        "open": "Skriv svaret med hela meningar.",
        "code": "Skriv hela programmet.",
        "practical": "Gör uppgiften och skriv sedan in vad som faktiskt hände i fälten.",
        "milestone": "Ta fram delarna som står nedan och beskriv dem i svaret.",
        "env": "Din egen {language}-miljö. Guiden sparar din kod som text och kör den inte.",
        "aids": "Inga: svara ur minnet.",
        "exam": "Frågorna visas när försöket startar. Ett försök med tidsgräns kan inte pausas.",
        "output": "Utdata:",
        "table": ("| Modul | Beräknad tid |\n| --- | --- |\n{rows}\n\nArbeta med modulerna i ordning. I varje modul: "
                  "läs ett avsnitt, prova exemplen, svara på kontrollerna och gå vidare. Efter teorin besvarar du "
                  "förklaringspunkterna högt och gör övningarna{exam}. Hela kursen beräknas ta {total}."),
        "table_exam": " och skriver modulprovet, gärna först utan tidtagning och sedan med",
        "row": "| {title} | {time} |",
        "range": "{a} till {b}", "h": "{h} h", "hm": "{h} h {m} min", "m": "{m} min",
    },
}


def _t(key: str) -> str:
    table = TEXT.get(LANG["lang"].split("-")[0])
    if table is None:
        raise ValueError(f'no default text "{key}" for language "{LANG["lang"]}": pass it explicitly')
    return table[key]


def _label(key: str) -> str:
    """An interface label in the course language (en and sv baselines of assets/ui-labels.json)."""
    path = os.path.join(os.path.dirname(HERE), "assets", "ui-labels.json")
    with open(path, encoding="utf-8") as fh:
        base = json.load(fh)["baseline"]
    return base.get(LANG["lang"].split("-")[0], base["en"])[key]


def md(s: str) -> str:
    """Dedent and strip a triple-quoted Markdown string."""
    return textwrap.dedent(s).strip("\n")


def code(src: str, lang: str = "python") -> str:
    """A fenced code block."""
    return f"```{lang}\n{md(src)}\n```"


def text(s: str) -> str:
    """A fenced plain-text block (program output, terminal text)."""
    return f"```text\n{md(s)}\n```"


def duration(n: int) -> str:
    """Minutes as the guide shows them: minutes below an hour, else hours and minutes."""
    n = int(n)
    if n < 60:
        return _t("m").format(m=n)
    h, m = divmod(n, 60)
    return _t("h").format(h=h) if m == 0 else _t("hm").format(h=h, m=m)


# ---------------------------------------------------------------- running code

_PRELUDE = '''import builtins as _b, sys as _s
_inputs = {inputs!r}
def _fake_input(prompt=""):
    _s.stdout.write(str(prompt))
    if not _inputs:
        raise EOFError("no more test input")
    _v = _inputs.pop(0)
    _s.stdout.write(_v + "\\n")
    return _v
_b.input = _fake_input
'''
# Output that has been produced once is kept in the current folder, so a rebuild does not run the code again.
_CACHE: dict = {}
_CACHE_FILE = os.path.join(os.getcwd(), ".runcache.json")
try:
    with open(_CACHE_FILE, encoding="utf-8") as _fh:
        _CACHE = json.load(_fh)
except (OSError, ValueError):
    _CACHE = {}


def run(src: str, inputs=None, pythons=None, full_traceback: bool = False, timeout: int = 20) -> str:
    """Run Python code and return what a learner would see: stdout, then the last traceback line (or the whole
    traceback) if it ends with an error. inputs: strings fed to input(), echoed like a terminal. pythons: other
    interpreters to compare (default: this one, or STUDY_PYTHONS, comma separated); a difference raises."""
    src = md(src) + "\n"
    pys = pythons or [p for p in os.environ.get("STUDY_PYTHONS", "").split(",") if p] or [sys.executable]
    key = hashlib.sha1(json.dumps([src, inputs, pys, full_traceback]).encode()).hexdigest()
    if key in _CACHE:
        return _CACHE[key]
    results = []
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "prog.py")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(src if inputs is None else _PRELUDE.format(inputs=list(inputs)) + src)
        for py in pys:
            proc = subprocess.run([py, "-X", "utf8", "prog.py"], cwd=tmp, capture_output=True, text=True,
                                  timeout=timeout, env={"PATH": "/usr/bin:/bin", "PYTHONIOENCODING": "utf-8"})
            err = proc.stderr.replace(path, "prog.py").rstrip("\n")
            if proc.returncode:
                shown = err if full_traceback else err.split("\n")[-1]
                results.append((proc.stdout + shown).rstrip("\n"))
            else:
                if err.strip():
                    raise RuntimeError(f"{py} wrote to stderr without an error:\n{err}\n---\n{src}")
                results.append(proc.stdout.rstrip("\n"))
    if len(set(results)) > 1:
        raise RuntimeError("interpreters disagree:\n" + "\n=====\n".join(f"{p}:\n{r}" for p, r in zip(pys, results))
                           + "\n---\n" + src)
    _CACHE[key] = results[0]
    try:
        with open(_CACHE_FILE, "w", encoding="utf-8") as fh:
            json.dump(_CACHE, fh)
    except OSError:
        pass
    return results[0]


def example(src: str, inputs=None, expect: str | None = None, label: str | None = None, **kw) -> str:
    """A Python code block followed by its real output (run with run()). expect: the output you intend; a
    difference raises, so a wrong claim never reaches the guide."""
    out = run(src, inputs, **kw)
    if expect is not None and out != md(expect):
        raise AssertionError(f"expected:\n{md(expect)}\ngot:\n{out}\n---\n{md(src)}")
    return code(src) + "\n\n" + (label or _t("output")) + "\n\n" + text(out)


# ---------------------------------------------------------------- figures

PALETTE = {"fg": "#1d2126", "muted": "#4b525c", "line": "#8c857a", "bg": "#f7f5f0",
           "blue": ("#295a89", "#dce8f5"), "orange": ("#b4530a", "#fbe3cf"), "green": ("#1d6b35", "#dcefe2"),
           "red": ("#a3221b", "#f6dad7"), "gray": ("#6b655c", "#e6e2da")}
SANS = "DejaVu Sans, Arial, Helvetica, sans-serif"
MONO = "DejaVu Sans Mono, Consolas, Menlo, monospace"


def _esc(s) -> str:
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


class Figure:
    """A small SVG diagram on a light panel (readable in dark mode too). Text is checked against its box, so
    overflowing labels raise instead of reaching the guide. Keep width at most 800 and text at least 14."""

    def __init__(self, width: int, height: int, title: str, desc: str):
        self.w, self.h, self.title, self.desc = width, height, title, desc
        self.items: list[str] = []

    @staticmethod
    def text_width(s: str, size: float, mono: bool = False) -> float:
        return len(s) * size * (0.61 if mono else 0.57)

    def text(self, x, y, s, size=15, anchor="start", bold=False, mono=False, color="fg", italic=False):
        if size < 12:
            raise ValueError(f"text {s!r}: size {size} is too small to read; use 12 or more")
        fill = PALETTE[color] if color in ("fg", "muted") else PALETTE[color][0]
        w = self.text_width(s, size, mono)
        left = x - (w if anchor == "end" else w / 2 if anchor == "middle" else 0)
        if left < 0 or left + w > self.w:
            raise ValueError(f"text {s!r} runs past the figure edge (width {self.w})")
        s2 = _esc(s).replace(" ", " ") if mono else _esc(s)
        self.items.append(f'<text x="{x}" y="{y}" font-family="{MONO if mono else SANS}" font-size="{size}" '
                          f'text-anchor="{anchor}" fill="{fill}"' + (' font-weight="700"' if bold else "")
                          + (' font-style="italic"' if italic else "") + f">{s2}</text>")

    def box(self, x, y, w, h, lines, color="gray", size=15, mono=False, bold=False, rx=6):
        """A filled box with one or more centred text lines (a string with \\n, or a list)."""
        stroke, fill = PALETTE[color]
        self.items.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" '
                          f'stroke="{stroke}" stroke-width="1.5"/>')
        rows = lines.split("\n") if isinstance(lines, str) else list(lines)
        lh = size * 1.3
        if len(rows) * lh > h - 6:
            raise ValueError(f"box {rows!r}: {len(rows)} lines do not fit in height {h}")
        top = y + h / 2 - (len(rows) - 1) * lh / 2 + size * 0.35
        for i, row in enumerate(rows):
            if self.text_width(row, size, mono) > w - 12:
                raise ValueError(f"box text {row!r} is wider than its box ({w}); widen the box or break the line")
            self.text(x + w / 2, round(top + i * lh, 1), row, size, "middle", bold, mono)

    def line(self, x1, y1, x2, y2, color="fg", width=2, dashed=False, arrow=False):
        stroke = PALETTE[color] if color in ("fg", "muted", "line") else PALETTE[color][0]
        self.items.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{stroke}" stroke-width="{width}"'
                          + (' stroke-dasharray="6 4"' if dashed else "") + (' marker-end="url(#arrow)"' if arrow else "")
                          + "/>")

    def arrow(self, x1, y1, x2, y2, **kw):
        self.line(x1, y1, x2, y2, arrow=True, **kw)

    def svg(self) -> str:
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" width="{self.w}" '
                f'height="{self.h}" role="img"><title>{_esc(self.title)}</title><desc>{_esc(self.desc)}</desc>'
                '<defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
                f'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{PALETTE["fg"]}"/></marker></defs>'
                f'<rect width="{self.w}" height="{self.h}" rx="8" fill="{PALETTE["bg"]}"/>'
                + "".join(self.items) + "</svg>")


# ---------------------------------------------------------------- tasks

def _ids(v) -> list[str]:
    """A list of IDs from an ID, an object with .id (Module, Section, Exam) or a list of either."""
    if v is None:
        return []
    if isinstance(v, str) or hasattr(v, "id"):
        v = [v]
    return [x if isinstance(x, str) else x.id for x in v]


class _TaskHost:
    """Shared task methods. Subclasses set role, list and the defaults for objectives and sections."""
    role = "application"

    def _new(self, kind, prompt, solution, *, id=None, objectives=None, sections=None, sources=(), hint=None,
             hints=(), instructions=None):
        c = self._course
        tid = id or c._next_id(self._prefix)
        objs = _ids(objectives) or self._default_objectives()
        if not objs:
            raise ValueError(f"task {tid}: give objectives=[...]")
        secs = _ids(sections) if sections is not None else self._default_sections(objs)
        task = {"id": tid, "module_id": None, "kind": kind, "role": self.role, "objective_ids": objs,
                "prompt_md": md(prompt), "response_instructions_md": md(instructions or _t(_INSTR[kind])),
                "theory_section_ids": secs, "source_ids": _ids(sources),
                "hints_md": [md(h) for h in ([hint] if hint else []) + list(hints)], "solution_md": md(solution)}
        c._tasks.append(task)
        c._owner[tid] = self
        self._add(task)
        return tid

    def choice(self, prompt, right, wrong=(), *, solution, options=None, **kw):
        """Single choice when right is a string, multiple choice when it is a list. Options are right + wrong, in
        an order that spreads the answer key over all positions; pass options=[...] (containing right) to fix it."""
        multi = not isinstance(right, str)
        rights = _ids(right)
        tid = self._new("multiple_choice" if multi else "single_choice", prompt, solution, **kw)
        task = self._course._task(tid)
        if options is not None:
            labels = [md(o) for o in options]
            missing = [r for r in rights if md(r) not in labels]
            if missing:
                raise ValueError(f"task {tid}: right answer {missing!r} is not among options")
            fixed = True
        else:
            labels = [md(r) for r in rights] + [md(w) for w in wrong]
            fixed = False
        if len(set(labels)) != len(labels) or len(labels) < 2:
            raise ValueError(f"task {tid}: give at least two different options")
        task["_choice"] = {"labels": labels, "rights": [md(r) for r in rights], "fixed": fixed}
        task["grading"] = {"method": "automatic", "max_points": 1}
        return tid

    def number(self, prompt, answer, *, solution, tol=0, rel=0, unit=None, sci=False, **kw):
        """A numeric answer; tol is the absolute and rel the relative tolerance."""
        tid = self._new("numeric", prompt, solution, **kw)
        task = self._course._task(tid)
        task["answer_spec"] = {"unit_label": unit, "allow_scientific_notation": sci}
        task["grading"] = {"method": "automatic", "max_points": 1,
                           "rule": {"type": "numeric", "expected": answer, "absolute_tolerance": tol,
                                    "relative_tolerance": rel}}
        return tid

    def _manual(self, kind, prompt, solution, rubric, spec, **kw):
        tid = self._new(kind, prompt, solution, **kw)
        task = self._course._task(tid)
        task["answer_spec"] = spec
        crits = []
        for i, r in enumerate(rubric, 1):
            if isinstance(r, dict):
                crits.append({"id": r.get("id") or f"{tid}-k{i}", **{k: v for k, v in r.items() if k != "id"}})
            else:
                desc, nw, mg, eg = r
                crits.append({"id": f"{tid}-k{i}", "description": desc, "needs_work": nw, "meets_goal": mg,
                              "extends_goal": eg})
        if not crits:
            raise ValueError(f"task {tid}: give rubric=[(description, needs_work, meets_goal, extends_goal), ...]")
        task["grading"] = {"method": "manual", "rubric": {"criteria": crits}}
        return tid

    def open(self, prompt, *, solution, rubric, max_chars=4000, **kw):
        return self._manual("open_response", prompt, solution, rubric, {"max_characters": max_chars}, **kw)

    def code(self, prompt, *, solution, rubric, language=None, env=None, max_chars=8000, **kw):
        lang = language or self._course.code_language
        if not lang:
            raise ValueError("code task: pass language= or set code_language on the Course")
        spec = {"language": lang, "max_characters": max_chars,
                "execution_environment_md": md(env or self._course.code_env or _t("env").format(language=lang))}
        return self._manual("code_submission", prompt, solution, rubric, spec, **kw)

    def practical(self, prompt, *, solution, rubric, fields=(), max_chars=6000, **kw):
        spec = {"max_characters": max_chars, "observation_fields": list(fields)}
        return self._manual("practical_evidence", prompt, solution, rubric, spec, **kw)


_INSTR = {"single_choice": "choice", "multiple_choice": "choice", "numeric": "number", "open_response": "open",
          "code_submission": "code", "practical_evidence": "practical", "project_milestone": "milestone"}


class Section(_TaskHost):
    role = "microcheck"

    def __init__(self, module, data):
        self._course, self.module, self.data = module._course, module, data
        self.id = data["id"]
        self._prefix = self.id + "-c"

    def _default_objectives(self):
        return list(self.data["objective_ids"])

    def _default_sections(self, objs):
        return [self.id]

    def _add(self, task):
        task["module_id"] = self.module.id
        self.data["microcheck_task_ids"].append(task["id"])

    def example(self, md_text: str):
        self.data["worked_examples_md"].append(md(md_text))

    def mistake(self, md_text: str):
        self.data["misconceptions_md"].append(md(md_text))


class Module(_TaskHost):
    role = "application"

    def __init__(self, course, data, minutes):
        self._course, self.data, self.id = course, data, data["id"]
        self._prefix = self.id + "-x"
        self._minutes = minutes
        self.exam_tasks: list[str] = []
        self.recall_tasks = _Recall(self)

    def _new(self, kind, prompt, solution, *, supplemental=False, **kw):
        """supplemental=True (project mode) also lists the exercise in the project brief, for a core objective that
        no milestone covers."""
        if supplemental and self._course.mode != "project":
            raise ValueError("supplemental exercises exist only in project mode")
        tid = super()._new(kind, prompt, solution, **kw)
        if supplemental:
            self._course._brief_lists["supplemental"].append(tid)
        return tid

    def _default_objectives(self):
        return list(self.data["objective_ids"])

    def _default_sections(self, objs):
        return [s["id"] for s in self.data["theory_sections"] if set(s["objective_ids"]) & set(objs)]

    def _add(self, task):
        task["module_id"] = self.id
        if task["kind"] == "project_milestone":
            task["_milestone"] = True
        self.data["application_task_ids"].append(task["id"])

    def section(self, title, *, body, objectives=None, examples=(), mistakes=(), figures=(), sources=(), id=None):
        objs = _ids(objectives) or (list(self.data["objective_ids"]) if len(self.data["objective_ids"]) == 1 else [])
        sid = id or self._course._next_id(self.id + "-s")
        if not objs:
            raise ValueError(f'section "{title}": give objectives=[...] (the module has several)')
        data = {"id": sid, "title": title, "objective_ids": objs, "body_md": md(body),
                "worked_examples_md": [md(e) for e in examples], "misconceptions_md": [md(m) for m in mistakes],
                "microcheck_task_ids": [], "asset_ids": _ids(figures), "source_ids": _ids(sources)}
        self.data["theory_sections"].append(data)
        return Section(self, data)

    def teach_back(self, prompt, *, sections, objectives=None, id=None):
        secs = _ids(sections)
        by_id = {s["id"]: s for s in self.data["theory_sections"]}
        objs = _ids(objectives) or list(dict.fromkeys(o for s in secs for o in by_id[s]["objective_ids"]))
        tbid = id or self._course._next_id(self.id + "-tb")
        self.data["teach_back_items"].append({"id": tbid, "objective_ids": objs, "prompt_md": md(prompt),
                                              "theory_section_ids": secs})
        return tbid

    def recall(self):
        """Tasks that retrieve earlier modules' objectives, shown at the start of this module: m.recall().choice(...)"""
        return self.recall_tasks

    def exam(self, title, *, minutes=None, aids=None, instructions=None, id=None):
        if self._course.mode != "exam":
            raise ValueError("module exams exist only in exam mode")
        e = Exam(self._course, "module_exam", title, [self.id], minutes, aids, instructions,
                 id or self.id + "-exam", self)
        self.data["assessment_ids"].append(e.id)
        return e

    def milestone(self, prompt, *, solution, rubric, deliverables, max_chars=12000, **kw):
        """A project milestone (project mode), listed in this module and in the project brief."""
        if self._course.mode != "project":
            raise ValueError("milestones exist only in project mode")
        spec = {"max_characters": max_chars, "deliverables": list(deliverables)}
        tid = self._manual("project_milestone", prompt, solution, rubric, spec, **kw)
        self._course._brief_lists["milestone"].append(tid)
        return tid


class _Recall(_TaskHost):
    role = "review"

    def __init__(self, module):
        self._course, self.module = module._course, module
        self._prefix = module.id + "-r"

    def _default_objectives(self):
        return []

    def _default_sections(self, objs):
        return [s["id"] for m in self._course._modules for s in m.data["theory_sections"]
                if set(s["objective_ids"]) & set(objs) and m is not self.module]

    def _add(self, task):
        # owned by the module that teaches its main objective
        task["module_id"] = self._course._module_of(task["objective_ids"][0], default=self.module.id)
        self.module.data["recall_task_ids"].append(task["id"])


class Exam(_TaskHost):
    def __init__(self, course, kind, title, modules, minutes, aids, instructions, eid, module=None):
        self._course, self.kind, self.id, self.module = course, kind, eid, module
        self.role = kind
        self._prefix = eid + "-q"
        self.data = {"id": eid, "title": title, "kind": kind, "module_ids": list(modules), "task_ids": [],
                     "default_duration_minutes": minutes, "allowed_aids_md": md(aids or _t("aids")),
                     "instructions_md": md(instructions or _t("exam"))}
        course._assessments.append(self)

    def _default_objectives(self):
        if self.module is not None:
            return list(self.module.data["objective_ids"])
        return []

    def _default_sections(self, objs):
        mods = [self.module] if self.module is not None else self._course._modules
        return [s["id"] for m in mods for s in m.data["theory_sections"] if set(s["objective_ids"]) & set(objs)]

    def _add(self, task):
        if self.module is not None:
            task["module_id"] = self.module.id
            self.module.exam_tasks.append(task["id"])
        else:
            task["module_id"] = self._course._module_of(task["objective_ids"][0])
        self.data["task_ids"].append(task["id"])


# ---------------------------------------------------------------- course

class Course:
    def __init__(self, id, title, *, subject, language, mode, level, scope, prerequisites, resources,
                 policy="open_research", how_to_study=None, out_of_scope="", style="stepwise", detail="balanced",
                 visual="when_helpful", contexts=(), education=None, curriculum=None, revision=1,
                 code_language=None, code_env=None, minutes=None, labels=None, work_dir="."):
        """labels: every ui_labels key translated, for a language other than en and sv."""
        LANG["lang"] = language
        self.labels = labels
        self.id, self.mode, self.language = id, mode, language
        self.code_language, self.code_env = code_language, code_env
        self.work_dir = os.path.abspath(work_dir)
        self._minutes = minutes
        self.meta = {"title": title, "subject": subject, "language": language, "practice_mode": mode,
                     "learner_level": level, "scope_md": md(scope), "out_of_scope_md": md(out_of_scope),
                     "prerequisites_md": md(prerequisites), "required_resources_md": md(resources),
                     "estimated_minutes": None, "how_to_study_md": how_to_study, "material_policy": policy,
                     "curriculum": curriculum}
        self.prefs = {"explanation_style": style, "detail_level": detail, "example_contexts": list(contexts),
                      "visual_support": visual, "education_context": education}
        self.revision = str(revision)
        self._objectives, self._sources, self._assets, self._limitations = [], [], [], []
        self._modules: list[Module] = []
        self._tasks: list[dict] = []
        self._owner: dict = {}
        self._assessments: list[Exam] = []
        self._counters: dict[str, int] = {}
        self._brief = None
        self._brief_lists = {"milestone": [], "supplemental": []}
        self._figures: dict[str, str] = {}

    # ---- ids and lookups
    def _next_id(self, prefix: str) -> str:
        self._counters[prefix] = self._counters.get(prefix, 0) + 1
        return f"{prefix}{self._counters[prefix]}"

    def _task(self, tid: str) -> dict:
        return next(t for t in self._tasks if t["id"] == tid)

    def _module_of(self, objective: str, default=None) -> str:
        for m in self._modules:
            if objective in m.data["objective_ids"]:
                return m.id
        if default:
            return default
        raise ValueError(f'objective "{objective}" is in no module\'s objectives')

    # ---- content
    def objective(self, id, title, *, outcome, criteria, core=True, prereq=()):
        self._objectives.append({"id": id, "title": title, "observable_outcome": outcome, "core": core,
                                 "prerequisite_objective_ids": _ids(prereq), "success_criteria": list(criteria)})
        return id

    def source(self, id, title, *, note, url=None, by=None, file=None, locator=None, published=None,
               version=None, accessed=None, status=None, kind=None):
        """note: what the source was used for. A web source gets today's date as accessed unless given."""
        kind = kind or ("web" if url else "provided_file" if file else "provided_text")
        status = status or ("consulted" if kind == "web" else "provided")
        if kind == "web" and accessed is None and status == "consulted":
            accessed = _dt.date.today().isoformat()
        self._sources.append({"id": id, "kind": kind, "title": title, "publisher_or_author": by, "url": url,
                              "file_name": file, "locator": locator, "published_or_updated": published,
                              "version": version, "accessed_on": accessed, "status": status, "use_note": note})
        return id

    def limitation(self, text_md: str):
        self._limitations.append(md(text_md))

    def figure(self, id, svg, *, alt, caption="", sources=()):
        """Register a figure (a Figure or SVG text); list its id in a section's figures=[...]."""
        self._figures[id] = svg.svg() if isinstance(svg, Figure) else svg
        self._assets.append({"id": id, "kind": "svg", "path": f"{id}.svg", "mime_type": "image/svg+xml",
                             "alt_text": alt, "caption_md": md(caption), "source_ids": _ids(sources)})
        return id

    def module(self, title, *, summary, objectives, prereq=(), minutes=None, id=None):
        """minutes=(low, high) states the time yourself; otherwise it is filled from the planning figures."""
        mid = id or f"m{len(self._modules) + 1}"
        data = {"id": mid, "title": title, "summary_md": md(summary), "estimated_minutes": None,
                "objective_ids": _ids(objectives), "prerequisite_module_ids": _ids(prereq), "recall_task_ids": [],
                "theory_sections": [], "teach_back_items": [], "application_task_ids": [], "assessment_ids": []}
        m = Module(self, data, minutes)
        self._modules.append(m)
        return m

    def final_exam(self, title, *, modules=None, minutes=None, aids=None, instructions=None, id="final"):
        if self.mode != "exam":
            raise ValueError("a final exam exists only in exam mode")
        return Exam(self, "final_exam", title, modules or [m.id for m in self._modules], minutes, aids,
                    instructions, id)

    def project(self, title, *, context, objectives, submission, known=False, options=(), template=""):
        if self.mode != "project":
            raise ValueError("a project brief exists only in project mode")
        self._brief = {"title": title, "context_md": md(context), "learner_project_known": known,
                       "project_options_md": [md(o) for o in options], "selection_template_md": md(template),
                       "objective_ids": _ids(objectives), "milestone_task_ids": [], "supplemental_task_ids": [],
                       "submission_instructions_md": md(submission)}

    # ---- assembly
    def _choices(self):
        """Option IDs a, b, c... in display order; single-choice keys spread evenly over the positions."""
        counts: dict[int, int] = {}
        multi_counts: dict[int, int] = {}
        for t in self._tasks:
            ch = t.pop("_choice", None)
            if ch is None:
                continue
            labels, rights = ch["labels"], ch["rights"]
            if not ch["fixed"]:
                n = len(labels)
                wrong = [l for l in labels if l not in rights]
                table = counts if t["kind"] == "single_choice" else multi_counts
                slots = sorted(range(n), key=lambda p: (table.get(p, 0), (p + len(t["id"])) % n))[:len(rights)]
                order, wi, ri = [], 0, 0
                for p in range(n):
                    if p in slots:
                        order.append(rights[ri]); ri += 1
                    else:
                        order.append(wrong[wi]); wi += 1
                for p in slots:
                    table[p] = table.get(p, 0) + 1
                labels = order
            ids = [chr(ord("a") + i) for i in range(len(labels))]
            t["answer_spec"] = {"options": [{"id": i, "label_md": l} for i, l in zip(ids, labels)]}
            keys = [ids[labels.index(r)] for r in rights]
            t["grading"]["rule"] = ({"type": "single_choice", "correct_option_id": keys[0]}
                                    if t["kind"] == "single_choice" else
                                    {"type": "multiple_choice", "correct_option_ids": keys})

    def course_dict(self) -> dict:
        self._choices()
        for m in self._modules:
            for tid in m.exam_tasks:
                if tid not in m.data["application_task_ids"]:
                    m.data["application_task_ids"].append(tid)
        for t in self._tasks:
            t.pop("_milestone", None)
        assessments = [e.data for e in self._assessments]
        brief = None
        if self._brief is not None:
            brief = dict(self._brief, milestone_task_ids=self._brief_lists["milestone"],
                         supplemental_task_ids=self._brief_lists["supplemental"])
        course = {"schema_version": "1.0.0", "course_id": self.id, "course_revision": self.revision,
                  "metadata": dict(self.meta), "preferences_applied": self.prefs, "objectives": self._objectives,
                  "sources": self._sources, "assets": self._assets, "modules": [m.data for m in self._modules],
                  "tasks": self._tasks, "assessments": assessments, "project_brief": brief,
                  "limitations": self._limitations}
        if self.labels is not None:
            course["ui_labels"] = self.labels
        self._fill_minutes(course)
        return course

    def _fill_minutes(self, course: dict):
        """estimated_minutes from the planning figures (references/pedagogy.md), rounded up to 5 minutes, where
        none was given; exam durations from the time of their questions; the how-to-study time table."""
        def up5(x: float) -> int:
            return max(5, int(-(-x // 5) * 5))
        for e in self._assessments:
            if e.data["default_duration_minutes"] is None:
                tasks = [self._task(t) for t in e.data["task_ids"]]
                lo, hi, _ = _semantic._add_up(tasks)
                e.data["default_duration_minutes"] = min(600, up5((lo + hi) / 2))
        for m in self._modules:
            m.data["estimated_minutes"] = {"min": 0, "max": 0}
        sums, (clo, chi) = _semantic.planning_sums(course, _place.compute(course))
        total_lo = total_hi = 0
        for m, (lo, hi, _) in zip(self._modules, sums):
            if m._minutes:
                a, b = m._minutes
            else:
                a, b = up5(lo), up5(hi)
            m.data["estimated_minutes"] = {"min": a, "max": b}
            total_lo, total_hi = total_lo + a, total_hi + b
        final_lo, final_hi = clo - sum(s[0] for s in sums), chi - sum(s[1] for s in sums)
        if self._minutes:
            a, b = self._minutes
        else:
            a, b = total_lo + up5(final_lo) * (final_hi > 0), total_hi + up5(final_hi) * (final_hi > 0)
        course["metadata"]["estimated_minutes"] = {"min": a, "max": b}
        how = course["metadata"]["how_to_study_md"]
        if how is not None and "{module_table}" not in how:
            course["metadata"]["how_to_study_md"] = md(how)
            return
        rng = lambda r: _t("range").format(a=duration(r["min"]), b=duration(r["max"]))  # noqa: E731
        rows = "\n".join(_t("row").format(title=m.data["title"].replace("|", "\\|"), time=rng(m.data["estimated_minutes"]))
                         for m in self._modules)
        for e in self._assessments:
            if e.kind == "final_exam":
                name = f'{_label("final_exam")}: {e.data["title"]}'.replace("|", "\\|")
                rows += "\n" + _t("row").format(title=name, time=duration(e.data["default_duration_minutes"]))
        table = _t("table").format(rows=rows, total=rng(course["metadata"]["estimated_minutes"]),
                                   exam=_t("table_exam") if self.mode == "exam" else "")
        course["metadata"]["how_to_study_md"] = table if how is None else md(how).replace("{module_table}", table)

    # ---- output
    def save(self, path="course.json") -> bool:
        """Write course.json and the figures into work_dir and run the content validator. True when valid."""
        os.makedirs(self.work_dir, exist_ok=True)
        course = self.course_dict()
        out = os.path.join(self.work_dir, path)
        with open(out, "w", encoding="utf-8") as fh:
            json.dump(course, fh, ensure_ascii=False, indent=1)
        args = [sys.executable, os.path.join(HERE, "validate_study.py"), "--content", out]
        if self._figures:
            fig_dir = os.path.join(self.work_dir, "figures")
            os.makedirs(fig_dir, exist_ok=True)
            for fid, svg in self._figures.items():
                with open(os.path.join(fig_dir, f"{fid}.svg"), "w", encoding="utf-8") as fh:
                    fh.write(svg)
            args += ["--assets-dir", fig_dir]
        n = {k: len(course[k]) for k in ("modules", "tasks", "sources", "assets")}
        em = course["metadata"]["estimated_minutes"]
        print(f"wrote {out}: {n}, estimated {duration(em['min'])} to {duration(em['max'])}")
        proc = subprocess.run(args, capture_output=True, text=True)
        print((proc.stdout + proc.stderr).strip())
        self._saved = (out, proc.returncode == 0)
        return self._saved[1]

    def build(self, output: str) -> bool:
        """Save (unless saved), build the guide at output and check the built file. True when all passed."""
        if not hasattr(self, "_saved"):
            self.save()
        out, ok = self._saved
        if not ok:
            print("not built: fix the errors above, then run the script again")
            return False
        args = [sys.executable, os.path.join(HERE, "build_study.py"), "--input", out, "--output", output]
        if self._figures:
            args += ["--assets-dir", os.path.join(self.work_dir, "figures")]
        for cmd in (args, [sys.executable, os.path.join(HERE, "validate_study.py"), "--html", output]):
            proc = subprocess.run(cmd, capture_output=True, text=True)
            print((proc.stdout + proc.stderr).strip())
            if proc.returncode:
                return False
        return True
