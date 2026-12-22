"""Semantic validation of a course.

``validate(course, registry, schema_ok)`` returns ``Issue`` objects with
``semantic.*`` codes. The checks tolerate schema-invalid input (values of the
wrong type are skipped); when the schema already failed and a check cannot
run, one ``semantic.skipped`` warning says so instead of crashing.

Rules (each with its code in ``codes.py``):

* IDs are unique across objectives, sources, assets, modules, theory sections,
  teach-back items, tasks, rubric criteria and assessments;
  choice option IDs and option texts are unique within their task.
* Every reference names an existing object of the right type; answer rules
  name options of the same task.
* Answer keys give nothing away (warnings; the guide never shuffles options):
  from 4 single-choice tasks, no option position holds the key in more than
  half of them and the key is not strictly the longest option in more than
  half of them (``option_length`` counts the visible text); from 3
  multiple-choice tasks, no position is correct in every one of them.
* Objective and module prerequisites are acyclic; prerequisite modules come
  earlier; an objective whose prerequisite is first taught in a later module,
  or in a later theory section of the same module, gets a warning.
* Every core objective has a theory section, a teach-back item and an
  application-type task (role application, module_exam or final_exam, or kind
  project_milestone).
* Practice mode rules for assessments, exam roles, the project brief and
  milestones (a project_milestone task only in project mode and listed in the
  brief; a warning when a milestone is in no module's application_task_ids);
  placement rules of ``placement.py`` (every task has a home, exam tasks only in
  their assessment). In exam mode, for a
  beginner, a learner with some experience or an unsure one, a module with a
  module exam has an untimed production task (role application, kind numeric,
  open_response, code_submission or practical_evidence) in its application
  stage (warning).
* A recall task covers an objective taught in an earlier module (warning).
* No module's or course's estimated_minutes lies far below the planning
  figures of pedagogy.md for what it holds (warning): theory at 150 words a
  minute, 2 to 4 per teach-back point, about 1 per choice question, 2 to 4 per
  numeric and 5 to 15 per open or code question; a stated min or max more than
  a fifth and more than 5 minutes below its sum is reported.
* Required evidence (task, theory section, curriculum and asset source_ids)
  never cites an ``optional_unverified`` source; a web source has a url and a
  provided_file source has a file_name.
* ``estimated_minutes.min <= max``; ui_labels contain exactly the registry
  placeholders; a warning when most labels are another language's baseline
  text; no placeholder text; no provider-specific citation tokens such as ``<cite index=...>``;
  a warning for Mermaid, PlantUML or LaTeX math that nothing
  would render; a warning for a code span or double-asterisk bold
  in a plain-text field, which the guide would show with its Markdown marks;
  every asset is used and its kind
  matches its MIME type.
"""
from __future__ import annotations

import difflib
import math
import re
from typing import Any, Callable

from . import placement as place
from .issues import Issue, dedupe, pointer
from .placement import as_dict, as_list, str_items

TYPE_WORDS = {
    "objective": ("an objective", "objective"),
    "source": ("a source", "source"),
    "asset": ("an asset", "asset"),
    "module": ("a module", "module"),
    "theory_section": ("a theory section", "theory section"),
    "teach_back": ("a teach-back item", "teach-back item"),
    "task": ("a task", "task"),
    "rubric_criterion": ("a rubric criterion", "rubric criterion"),
    "assessment": ("an assessment", "assessment"),
}
EXAM_ROLES = ("module_exam", "final_exam")
APPLICATION_ROLES = ("application", "module_exam", "final_exam")
RASTER_MIME = ("image/png", "image/jpeg", "image/webp", "image/gif")
_PLACEHOLDER_RE = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")
MAX_CYCLES_REPORTED = 10


class _Ctx:
    def __init__(self, course: dict, registry: dict | None):
        self.course = course
        self.registry = registry
        self.out: list[Issue] = []
        self.ids: dict[str, tuple[str, tuple, dict]] = {}
        self.by_type: dict[str, list[str]] = {t: [] for t in TYPE_WORDS}
        self.tasks: dict[str, tuple[int, dict]] = {}
        self.objectives: dict[str, tuple[int, dict]] = {}
        self.modules: dict[str, tuple[int, dict]] = {}
        self.assessments: dict[str, tuple[int, dict]] = {}
        self.sources: dict[str, tuple[int, dict]] = {}
        self.mode = as_dict(course.get("metadata")).get("practice_mode")

    def add(self, code: str, path, message: str, object_id: str | None) -> None:
        self.out.append(Issue(code, object_id, pointer(path) if not isinstance(path, str) else path, message))

    def type_of(self, ident: str) -> str | None:
        entry = self.ids.get(ident)
        return entry[0] if entry else None

    def ref(self, value: Any, expected: str, path: list, object_id: str | None, field: str) -> bool:
        """Check one reference; return True when it names an object of the expected type."""
        if not isinstance(value, str):
            return False
        actual = self.type_of(value)
        article, word = TYPE_WORDS[expected]
        if actual is None:
            hint = ""
            close = difflib.get_close_matches(value, self.by_type[expected], n=1, cutoff=0.6)
            if close:
                hint = f' (did you mean "{close[0]}"?)'
            self.add("semantic.broken_reference", path,
                     f'"{value}" does not exist; {field} must name {article} of this course{hint}', object_id)
            return False
        if actual != expected:
            self.add("semantic.wrong_reference_type", path,
                     f'"{value}" is {TYPE_WORDS[actual][0]}, but {field} must name {article}', object_id)
            return False
        return True


def _oid(obj: Any) -> str | None:
    if isinstance(obj, dict) and isinstance(obj.get("id"), str):
        return obj["id"]
    return None


# ------------------------------------------------------------------ IDs
def _collect_ids(ctx: _Ctx) -> None:
    c = ctx.course

    def register(kind: str, obj: Any, path: list) -> None:
        ident = _oid(obj)
        if ident is None:
            return
        if ident in ctx.ids:
            first_kind, first_path, _ = ctx.ids[ident]
            ctx.add("semantic.duplicate_id", path + ["id"],
                    f'the ID "{ident}" is already used by {TYPE_WORDS[first_kind][0]} at {pointer(first_path)}; '
                    "IDs must be unique across the whole course, including theory sections, teach-back items and rubric criteria",
                    ident)
            return
        ctx.ids[ident] = (kind, tuple(path), obj)
        ctx.by_type[kind].append(ident)

    for i, obj in enumerate(as_list(c.get("objectives"))):
        register("objective", obj, ["objectives", i])
        if _oid(obj) and _oid(obj) not in ctx.objectives:
            ctx.objectives[_oid(obj)] = (i, obj)
    for i, obj in enumerate(as_list(c.get("sources"))):
        register("source", obj, ["sources", i])
        if _oid(obj) and _oid(obj) not in ctx.sources:
            ctx.sources[_oid(obj)] = (i, obj)
    for i, obj in enumerate(as_list(c.get("assets"))):
        register("asset", obj, ["assets", i])
    for i, module in enumerate(as_list(c.get("modules"))):
        register("module", module, ["modules", i])
        if _oid(module) and _oid(module) not in ctx.modules:
            ctx.modules[_oid(module)] = (i, module)
        module = as_dict(module)
        for j, section in enumerate(as_list(module.get("theory_sections"))):
            register("theory_section", section, ["modules", i, "theory_sections", j])
        for j, tb in enumerate(as_list(module.get("teach_back_items"))):
            register("teach_back", tb, ["modules", i, "teach_back_items", j])
    for i, task in enumerate(as_list(c.get("tasks"))):
        register("task", task, ["tasks", i])
        if _oid(task) and _oid(task) not in ctx.tasks:
            ctx.tasks[_oid(task)] = (i, task)
        rubric = as_dict(as_dict(as_dict(task).get("grading")).get("rubric"))
        for j, crit in enumerate(as_list(rubric.get("criteria"))):
            register("rubric_criterion", crit, ["tasks", i, "grading", "rubric", "criteria", j])
    for i, a in enumerate(as_list(c.get("assessments"))):
        register("assessment", a, ["assessments", i])
        if _oid(a) and _oid(a) not in ctx.assessments:
            ctx.assessments[_oid(a)] = (i, a)


# ----------------------------------------------------------- references
def _check_references(ctx: _Ctx) -> None:
    c = ctx.course

    def each(value, expected, path, oid, field):
        for i, ident in str_items(value):
            ctx.ref(ident, expected, path + [i], oid, field)

    for i, obj in enumerate(as_list(c.get("objectives"))):
        obj = as_dict(obj)
        each(obj.get("prerequisite_objective_ids"), "objective", ["objectives", i, "prerequisite_objective_ids"],
             _oid(obj), "prerequisite_objective_ids")
    curriculum = as_dict(as_dict(c.get("metadata")).get("curriculum"))
    each(curriculum.get("source_ids"), "source", ["metadata", "curriculum", "source_ids"], c.get("course_id"),
         "curriculum.source_ids")
    for i, asset in enumerate(as_list(c.get("assets"))):
        asset = as_dict(asset)
        each(asset.get("source_ids"), "source", ["assets", i, "source_ids"], _oid(asset), "source_ids")
    for i, module in enumerate(as_list(c.get("modules"))):
        module = as_dict(module)
        mid = _oid(module)
        base = ["modules", i]
        each(module.get("objective_ids"), "objective", base + ["objective_ids"], mid, "objective_ids")
        each(module.get("prerequisite_module_ids"), "module", base + ["prerequisite_module_ids"], mid,
             "prerequisite_module_ids")
        for field in ("recall_task_ids", "application_task_ids"):
            each(module.get(field), "task", base + [field], mid, field)
        each(module.get("assessment_ids"), "assessment", base + ["assessment_ids"], mid, "assessment_ids")
        for j, section in enumerate(as_list(module.get("theory_sections"))):
            section = as_dict(section)
            sid = _oid(section)
            sbase = base + ["theory_sections", j]
            each(section.get("objective_ids"), "objective", sbase + ["objective_ids"], sid, "objective_ids")
            each(section.get("microcheck_task_ids"), "task", sbase + ["microcheck_task_ids"], sid, "microcheck_task_ids")
            each(section.get("asset_ids"), "asset", sbase + ["asset_ids"], sid, "asset_ids")
            each(section.get("source_ids"), "source", sbase + ["source_ids"], sid, "source_ids")
        for j, tb in enumerate(as_list(module.get("teach_back_items"))):
            tb = as_dict(tb)
            tid = _oid(tb)
            tbase = base + ["teach_back_items", j]
            each(tb.get("objective_ids"), "objective", tbase + ["objective_ids"], tid, "objective_ids")
            each(tb.get("theory_section_ids"), "theory_section", tbase + ["theory_section_ids"], tid, "theory_section_ids")
    for i, task in enumerate(as_list(c.get("tasks"))):
        task = as_dict(task)
        tid = _oid(task)
        base = ["tasks", i]
        ctx.ref(task.get("module_id"), "module", base + ["module_id"], tid, "module_id")
        each(task.get("objective_ids"), "objective", base + ["objective_ids"], tid, "objective_ids")
        each(task.get("theory_section_ids"), "theory_section", base + ["theory_section_ids"], tid, "theory_section_ids")
        each(task.get("source_ids"), "source", base + ["source_ids"], tid, "source_ids")
    for i, a in enumerate(as_list(c.get("assessments"))):
        a = as_dict(a)
        aid = _oid(a)
        each(a.get("module_ids"), "module", ["assessments", i, "module_ids"], aid, "module_ids")
        each(a.get("task_ids"), "task", ["assessments", i, "task_ids"], aid, "task_ids")
    brief = c.get("project_brief")
    if isinstance(brief, dict):
        cid = c.get("course_id") if isinstance(c.get("course_id"), str) else None
        each(brief.get("objective_ids"), "objective", ["project_brief", "objective_ids"], cid, "project_brief.objective_ids")
        each(brief.get("milestone_task_ids"), "task", ["project_brief", "milestone_task_ids"], cid,
             "project_brief.milestone_task_ids")
        each(brief.get("supplemental_task_ids"), "task", ["project_brief", "supplemental_task_ids"], cid,
             "project_brief.supplemental_task_ids")


# -------------------------------------------------------- choice options
def _check_choices(ctx: _Ctx) -> None:
    for i, task in enumerate(as_list(ctx.course.get("tasks"))):
        task = as_dict(task)
        kind = task.get("kind")
        if kind not in ("single_choice", "multiple_choice"):
            continue
        tid = _oid(task)
        raw_options = as_dict(task.get("answer_spec")).get("options")
        if not isinstance(raw_options, list):
            continue  # the schema reports the missing options; naming the answer as unknown would only repeat it
        options = raw_options
        seen: dict[str, int] = {}
        texts: dict[str, int] = {}
        for j, opt in enumerate(options):
            label = as_dict(opt).get("label_md")
            if isinstance(label, str) and label.strip():
                # at least two unique options; runs of white space render alike, case is kept (code options)
                text = " ".join(label.split())
                if text in texts:
                    ctx.add("semantic.duplicate_option_label", ["tasks", i, "answer_spec", "options", j, "label_md"],
                            f"option {j} has the same text as option {texts[text]} of this task, so the learner cannot "
                            "tell them apart; give every option its own wording", tid)
                else:
                    texts[text] = j
            oid = as_dict(opt).get("id")
            if not isinstance(oid, str):
                continue
            if oid in seen:
                ctx.add("semantic.duplicate_option_id", ["tasks", i, "answer_spec", "options", j, "id"],
                        f'option ID "{oid}" is already used by option {seen[oid]} of this task; give every option its own ID', tid)
            else:
                seen[oid] = j
        rule = as_dict(as_dict(task.get("grading")).get("rule"))
        valid = ", ".join(f'"{o}"' for o in seen) or "none"
        if kind == "single_choice" and isinstance(rule.get("correct_option_id"), str):
            if rule["correct_option_id"] not in seen:
                ctx.add("semantic.correct_option_unknown", ["tasks", i, "grading", "rule", "correct_option_id"],
                        f'"{rule["correct_option_id"]}" is not an option of this task; use one of {valid}', tid)
        if kind == "multiple_choice":
            for j, cid in str_items(rule.get("correct_option_ids")):
                if cid not in seen:
                    ctx.add("semantic.correct_option_unknown", ["tasks", i, "grading", "rule", "correct_option_ids", j],
                            f'"{cid}" is not an option of this task; use option IDs from answer_spec.options ({valid})', tid)


# ------------------------------------------------------------ answer keys
# The guide shows choice options in the order they are written and never shuffles them, so a key that keeps its
# position, or that is usually the longest option, gives the answer away. Both checks look at the whole course: every
# choice task counts, whatever its role (microcheck, application, review or exam question). A task whose options or
# answer rule are malformed is skipped; the schema and the choice option checks report it.
KEY_POSITION_MIN_SINGLE = 4    # single-choice tasks needed before a position share means something
KEY_POSITION_MIN_MULTIPLE = 3  # multiple-choice tasks needed before a shared correct position means something
KEY_LONGEST_MIN_SINGLE = 4
MAX_TASK_IDS_NAMED = 8
_LINK = re.compile(r"\[([^\]\n]*)\]\([^)\n]*\)")
_UNDERSCORE_RUN = re.compile(r"_+")
_ASTERISK_ANY_RUN = re.compile(r"\*+")


def _choice_keys(ctx: _Ctx, kind: str) -> list[tuple[str, list, list[int]]]:
    """(task ID, option labels, positions of the correct options counted from 0) for every well-formed task of
    ``kind`` (single_choice or multiple_choice): its options are at least two objects with distinct string IDs, and
    its answer rule names only those options (exactly one for single choice, at least one for multiple choice)."""
    found = []
    for task in as_list(ctx.course.get("tasks")):
        task = as_dict(task)
        tid = _oid(task)
        if task.get("kind") != kind or tid is None:
            continue
        options = as_dict(task.get("answer_spec")).get("options")
        if not isinstance(options, list) or len(options) < 2 or not all(isinstance(o, dict) for o in options):
            continue
        ids = [o.get("id") for o in options]
        if not all(isinstance(x, str) for x in ids) or len(set(ids)) != len(ids):
            continue
        rule = as_dict(as_dict(task.get("grading")).get("rule"))
        keys = [rule.get("correct_option_id")] if kind == "single_choice" else rule.get("correct_option_ids")
        if not isinstance(keys, list) or not keys or not all(isinstance(k, str) and k in ids for k in keys):
            continue
        found.append((tid, [o.get("label_md") for o in options], sorted({ids.index(k) for k in keys})))
    return found


def _named(task_ids: list[str]) -> str:
    """Up to MAX_TASK_IDS_NAMED quoted task IDs, then how many more there are."""
    shown = ", ".join(f'"{t}"' for t in task_ids[:MAX_TASK_IDS_NAMED])
    rest = len(task_ids) - MAX_TASK_IDS_NAMED
    return shown + (f" and {rest} more" if rest > 0 else "")


def _positions(positions: list[int]) -> str:
    """'option 2', or 'options 1 and 3', or 'options 1, 2 and 4' (counted from 1)."""
    words = [str(p + 1) for p in positions]
    if len(words) == 1:
        return f"option {words[0]}"
    return "options " + ", ".join(words[:-1]) + " and " + words[-1]


def _code_spans(text: str) -> list[tuple[int, int, int]]:
    """(start, end, backtick count) of every code span in ``text``, backticks included. CommonMark: a backtick run
    is closed by the next run of the same length; a run without one is shown as typed."""
    runs = [(m.start(), m.end()) for m in _BACKTICK_RUN.finditer(text)]
    spans = []
    i = 0
    while i < len(runs):
        start, end = runs[i]
        for j in range(i + 1, len(runs)):
            if runs[j][1] - runs[j][0] == end - start:
                spans.append((start, runs[j][1], end - start))
                i = j + 1
                break
        else:
            i += 1
    return spans


def option_length(label_md: str) -> int:
    """The visible length of a choice option label, approximately: the number of characters once Markdown marks are
    left out. Code spans count their content without the backticks. A link counts its text without the target, also
    when that text holds a code span; a link written inside a code span counts as typed. Outside code spans,
    asterisks count only in a run with white space on both sides (as in "3 * 4"), and underscores count only inside
    a word (as in snake_case), since other asterisk and underscore runs mark emphasis. A run of white space counts
    as one character. Escapes and HTML entities count as written."""
    # Link targets go first, since a link's text may hold a code span ("[`len()` docs](url)"). The link pattern runs
    # on a copy whose code spans are masked, so a link written inside a code span stays as typed, and so does a
    # bracket pair that a code span crosses ("[a `b](c` d)"), as in CommonMark.
    masked = list(label_md)
    for start, end, _ in _code_spans(label_md):
        masked[start:end] = "\0" * (end - start)
    parts, pos = [], 0
    for m in _LINK.finditer("".join(masked)):
        parts += [label_md[pos:m.start()], label_md[m.start(1):m.end(1)]]
        pos = m.end()
    unlinked = "".join(parts) + label_md[pos:]

    pieces: list[tuple[bool, str]] = []  # (is code, text)
    pos = 0
    for start, end, ticks in _code_spans(unlinked):
        pieces += [(False, unlinked[pos:start]), (True, unlinked[start + ticks:end - ticks])]
        pos = end
    pieces.append((False, unlinked[pos:]))

    def strip_runs(pattern: re.Pattern, text: str, lead: str, trail: str, kept: Callable[[str, str], bool]) -> str:
        """Remove the runs of ``pattern`` in ``text`` unless ``kept(before, after)`` holds for their neighbours."""
        def one(m: re.Match) -> str:
            before = text[m.start() - 1] if m.start() else lead
            after = text[m.end()] if m.end() < len(text) else trail
            return m.group(0) if kept(before, after) else ""
        return pattern.sub(one, text)

    visible = []
    for k, (code, piece) in enumerate(pieces):
        if not code:
            lead = " " if k == 0 else "`"  # a prose piece next to a code span touches its backticks
            trail = " " if k == len(pieces) - 1 else "`"
            piece = strip_runs(_ASTERISK_ANY_RUN, piece, lead, trail, lambda b, a: b.isspace() and a.isspace())
            piece = strip_runs(_UNDERSCORE_RUN, piece, lead, trail, lambda b, a: b.isalnum() and a.isalnum())
        visible.append(piece)
    return len(" ".join("".join(visible).split()))


def _check_choice_key_position(ctx: _Ctx) -> None:
    cid = ctx.course.get("course_id") if isinstance(ctx.course.get("course_id"), str) else None
    single = _choice_keys(ctx, "single_choice")
    if len(single) >= KEY_POSITION_MIN_SINGLE:
        counts: dict[int, int] = {}
        for _, _, (p,) in single:
            counts[p] = counts.get(p, 0) + 1
        position, count = max(counts.items(), key=lambda kv: (kv[1], -kv[0]))  # ties: the earlier position
        if count * 2 > len(single):
            named = [tid for tid, _, (p,) in single if p == position]
            ctx.add("semantic.choice_key_position", ["tasks"],
                    f"the correct option is option {position + 1} in {count} of {len(single)} single-choice tasks "
                    f"({_named(named)}); the guide shows options in the order written and never shuffles them, so "
                    "the position gives the answer away. Spread the keys over the option positions with no pattern",
                    cid)
    multiple = _choice_keys(ctx, "multiple_choice")
    if len(multiple) >= KEY_POSITION_MIN_MULTIPLE:
        common = set(multiple[0][2]).intersection(*(set(keys) for _, _, keys in multiple[1:]))
        if common:
            verb = "is" if len(common) == 1 else "are"
            ctx.add("semantic.choice_key_position", ["tasks"],
                    f"{_positions(sorted(common))} {verb} among the correct options in all {len(multiple)} "
                    "multiple-choice tasks; the guide never shuffles options, so vary which positions are correct "
                    "from task to task", cid)


def _check_choice_key_longest(ctx: _Ctx) -> None:
    single = [(tid, labels, p) for tid, labels, (p,) in _choice_keys(ctx, "single_choice")
              if all(isinstance(label, str) for label in labels)]
    if len(single) < KEY_LONGEST_MIN_SINGLE:
        return
    longest = []
    for tid, labels, p in single:
        lengths = [option_length(label) for label in labels]
        if all(lengths[p] > n for j, n in enumerate(lengths) if j != p):
            longest.append(tid)
    if len(longest) * 2 > len(single):
        cid = ctx.course.get("course_id") if isinstance(ctx.course.get("course_id"), str) else None
        ctx.add("semantic.choice_key_longest", ["tasks"],
                f"the correct option is the longest option in {len(longest)} of {len(single)} single-choice tasks "
                f"({_named(longest)}), so a learner can pick it by its length alone; give the wrong options the same "
                "detail and precision as the key, or shorten the key", cid)


# ---------------------------------------------------------- prerequisites
def _find_cycles(nodes: list[str], edges: dict[str, list[str]]) -> list[list[str]]:
    color: dict[str, int] = {}
    stack: list[str] = []
    cycles: list[list[str]] = []
    seen_keys: set[tuple] = set()

    def visit(n: str) -> None:
        color[n] = 1
        stack.append(n)
        for m in edges.get(n, ()):
            if color.get(m, 0) == 0:
                visit(m)
            elif color.get(m) == 1:
                cyc = stack[stack.index(m):]
                k = min(range(len(cyc)), key=lambda x: cyc[x])
                key = tuple(cyc[k:] + cyc[:k])
                if key not in seen_keys and len(cycles) < MAX_CYCLES_REPORTED:
                    seen_keys.add(key)
                    cycles.append(list(cyc))
        stack.pop()
        color[n] = 2

    for n in nodes:
        if color.get(n, 0) == 0:
            visit(n)
    return cycles


def _teaching_order(ctx: _Ctx) -> tuple[dict[str, int], dict[str, tuple[int, int, str | None]]]:
    """(objective -> index of the first module that teaches it, objective -> (module index, section index, section
    ID) of the first theory section that lists it). A module's objective_ids count first; theory sections fill in
    the objectives that no module lists."""
    modules = as_list(ctx.course.get("modules"))
    taught: dict[str, int] = {}
    for i, module in enumerate(modules):
        for _, oid in str_items(as_dict(module).get("objective_ids")):
            taught.setdefault(oid, i)
    listed = set(taught)
    first_section: dict[str, tuple[int, int, str | None]] = {}
    for i, module in enumerate(modules):
        for j, section in enumerate(as_list(as_dict(module).get("theory_sections"))):
            for _, oid in str_items(as_dict(section).get("objective_ids")):
                first_section.setdefault(oid, (i, j, _oid(section)))
                if oid not in listed:
                    taught.setdefault(oid, i)
    return taught, first_section


def _check_prerequisites(ctx: _Ctx) -> None:
    c = ctx.course
    # objectives
    edges: dict[str, list[str]] = {}
    for oid, (_, obj) in ctx.objectives.items():
        edges[oid] = [p for _, p in str_items(as_dict(obj).get("prerequisite_objective_ids")) if p in ctx.objectives]
    for cyc in _find_cycles(list(ctx.objectives), edges):
        first = cyc[0]
        i, obj = ctx.objectives[first]
        nxt = cyc[1] if len(cyc) > 1 else cyc[0]
        idx = as_list(as_dict(obj).get("prerequisite_objective_ids")).index(nxt)
        chain = " -> ".join(cyc + [cyc[0]])
        ctx.add("semantic.prerequisite_cycle", ["objectives", i, "prerequisite_objective_ids", idx],
                f"objective prerequisites form a cycle: {chain}; remove one link of the cycle", first)
    # modules
    medges: dict[str, list[str]] = {}
    for mid, (_, module) in ctx.modules.items():
        medges[mid] = [p for _, p in str_items(as_dict(module).get("prerequisite_module_ids")) if p in ctx.modules]
    cycle_edges: set[tuple[str, str]] = set()
    for cyc in _find_cycles(list(ctx.modules), medges):
        cycle_edges.update((cyc[k], cyc[(k + 1) % len(cyc)]) for k in range(len(cyc)))
        first = cyc[0]
        i, module = ctx.modules[first]
        nxt = cyc[1] if len(cyc) > 1 else cyc[0]
        idx = as_list(as_dict(module).get("prerequisite_module_ids")).index(nxt)
        chain = " -> ".join(cyc + [cyc[0]])
        ctx.add("semantic.prerequisite_cycle", ["modules", i, "prerequisite_module_ids", idx],
                f"module prerequisites form a cycle: {chain}; remove one link of the cycle", first)
    for i, module in enumerate(as_list(c.get("modules"))):
        module = as_dict(module)
        for j, pid in str_items(module.get("prerequisite_module_ids")):
            if (_oid(module), pid) in cycle_edges:
                continue  # already reported as part of a cycle
            if pid in ctx.modules and ctx.modules[pid][0] >= i:
                pos = ctx.modules[pid][0] + 1
                ctx.add("semantic.prerequisite_order", ["modules", i, "prerequisite_module_ids", j],
                        f'prerequisite module "{pid}" is module {pos}, which does not come before this module (module {i + 1}); '
                        "modules are in learning order, so a prerequisite must be earlier", _oid(module))
    # objective teaching order (warning): by module, and within a module by theory section
    taught, first_section = _teaching_order(ctx)
    for oid, (i, obj) in ctx.objectives.items():
        if oid not in taught:
            ctx.add("semantic.objective_untaught", ["objectives", i],
                    f'objective "{oid}" is not listed in the objective_ids of any module or theory section; '
                    "add it to the module and theory section that teach it",
                    oid)
            continue
        for j, pid in str_items(as_dict(obj).get("prerequisite_objective_ids")):
            if pid in taught and taught[pid] > taught[oid]:
                ctx.add("semantic.objective_order", ["objectives", i, "prerequisite_objective_ids", j],
                        f'prerequisite "{pid}" is first taught in module {taught[pid] + 1}, after this objective '
                        f"(module {taught[oid] + 1}); teach it earlier or split this objective, and declare it as an entry "
                        "prerequisite only if the learner already knows it", oid)
            elif (pid in taught and taught[pid] == taught[oid] and pid in first_section and oid in first_section
                  and first_section[pid][0] == first_section[oid][0] == taught[oid]
                  and first_section[pid][1] > first_section[oid][1]):
                ctx.add("semantic.objective_order", ["objectives", i, "prerequisite_objective_ids", j],
                        f'prerequisite "{pid}" is first taught in theory section "{first_section[pid][2]}", which comes '
                        f'after section "{first_section[oid][2]}" where this objective is first taught (both in module '
                        f"{taught[oid] + 1}); move the prerequisite's section earlier or split this objective, and declare it "
                        "as an entry prerequisite only if the learner already knows it", oid)


# --------------------------------------------------------- core coverage
def _check_core(ctx: _Ctx) -> None:
    c = ctx.course
    theory: set[str] = set()
    teach: set[str] = set()
    for module in as_list(c.get("modules")):
        module = as_dict(module)
        for section in as_list(module.get("theory_sections")):
            theory.update(o for _, o in str_items(as_dict(section).get("objective_ids")))
        for tb in as_list(module.get("teach_back_items")):
            teach.update(o for _, o in str_items(as_dict(tb).get("objective_ids")))
    applied: set[str] = set()
    for task in as_list(c.get("tasks")):
        task = as_dict(task)
        if task.get("role") in APPLICATION_ROLES or task.get("kind") == "project_milestone":
            applied.update(o for _, o in str_items(task.get("objective_ids")))
    for oid, (i, obj) in ctx.objectives.items():
        if as_dict(obj).get("core") is not True:
            continue
        if oid not in theory:
            ctx.add("semantic.core_objective_without_theory", ["objectives", i],
                    f'core objective "{oid}" is not taught by any theory section; add its ID to the objective_ids of a theory section',
                    oid)
        if oid not in teach:
            ctx.add("semantic.core_objective_without_teach_back", ["objectives", i],
                    f'core objective "{oid}" has no teach-back item; add its ID to the objective_ids of a teach-back item', oid)
        if oid not in applied:
            ctx.add("semantic.core_objective_without_application", ["objectives", i],
                    f'core objective "{oid}" has no application task; add a task with role application (or an exam or '
                    "project milestone task) whose objective_ids include it", oid)


# ------------------------------------------------------------ mode rules
def _task(ctx: _Ctx, tid: str) -> dict | None:
    entry = ctx.tasks.get(tid)
    return as_dict(entry[1]) if entry else None


def _check_modes(ctx: _Ctx) -> None:
    c = ctx.course
    mode = ctx.mode
    modules = as_list(c.get("modules"))
    assessments = as_list(c.get("assessments"))
    cid = c.get("course_id") if isinstance(c.get("course_id"), str) else None

    if mode == "exam":
        if not assessments:
            ctx.add("semantic.exam_without_assessments", ["assessments"],
                    "practice_mode is exam, but there are no assessments; add one module exam per module"
                    + (" and one final exam" if len(modules) >= 2 else ""), cid)
        else:
            _check_exam_structure(ctx, modules, assessments)
    else:
        if assessments:
            ctx.add("semantic.assessments_not_allowed", ["assessments"],
                    f"practice_mode is {mode}, so assessments must be an empty array (only exam mode has assessments)", cid)
        for i, module in enumerate(modules):
            module = as_dict(module)
            if as_list(module.get("assessment_ids")):
                ctx.add("semantic.assessment_ids_not_allowed", ["modules", i, "assessment_ids"],
                        f"practice_mode is {mode}, so assessment_ids must be an empty array", _oid(module))
        for i, task in enumerate(as_list(c.get("tasks"))):
            task = as_dict(task)
            if task.get("role") in EXAM_ROLES:
                ctx.add("semantic.exam_role_not_allowed", ["tasks", i, "role"],
                        f'role "{task.get("role")}" is only allowed in exam mode; use role "application" (or another non-exam role)',
                        _oid(task))

    brief = c.get("project_brief")
    if mode == "project":
        if not isinstance(brief, dict):
            ctx.add("semantic.project_brief_missing", ["project_brief"],
                    "practice_mode is project, so project_brief must be an object with milestones, not null", cid)
        else:
            milestones = [t for _, t in str_items(brief.get("milestone_task_ids"))]
            for j, tid in str_items(brief.get("milestone_task_ids")):
                t = _task(ctx, tid)
                if t is not None and t.get("kind") != "project_milestone":
                    ctx.add("semantic.milestone_kind", ["project_brief", "milestone_task_ids", j],
                            f'task "{tid}" has kind "{t.get("kind")}"; milestones must have kind "project_milestone" '
                            "with a manual rubric", cid)
            covered: set[str] = set()
            for field in ("milestone_task_ids", "supplemental_task_ids"):
                for _, tid in str_items(brief.get(field)):
                    t = _task(ctx, tid)
                    if t is not None:
                        covered.update(o for _, o in str_items(t.get("objective_ids")))
            for oid, (i, obj) in ctx.objectives.items():
                if as_dict(obj).get("core") is True and oid not in covered:
                    ctx.add("semantic.project_objective_uncovered", ["objectives", i],
                            f'core objective "{oid}" is not covered by any milestone or supplemental task of the project brief; '
                            "add it to a milestone's objective_ids or list a supplemental task for it", oid)
            # every project_milestone task is a milestone of the brief
            for i, task in enumerate(as_list(c.get("tasks"))):
                task = as_dict(task)
                if task.get("kind") == "project_milestone" and _oid(task) not in milestones:
                    ctx.add("semantic.milestone_outside_brief", ["tasks", i, "kind"],
                            f'task "{_oid(task)}" has kind "project_milestone" but is not listed in '
                            "project_brief.milestone_task_ids; add it there (and to its module's application_task_ids), "
                            "or use another kind such as open_response or practical_evidence", _oid(task))
            _check_milestone_links(ctx, brief, cid)
    else:
        if isinstance(brief, dict):
            ctx.add("semantic.project_brief_not_allowed", ["project_brief"],
                    f"practice_mode is {mode}, so project_brief must be null", cid)
        if mode in ("exercises", "exam"):
            # milestones exist only in project mode
            for i, task in enumerate(as_list(c.get("tasks"))):
                task = as_dict(task)
                if task.get("kind") == "project_milestone":
                    ctx.add("semantic.milestone_outside_project", ["tasks", i, "kind"],
                            f'kind "project_milestone" is only allowed in project mode, but practice_mode is {mode}; '
                            "use open_response or practical_evidence, or change practice_mode to project", _oid(task))


def _check_milestone_links(ctx: _Ctx, brief: dict, cid: str | None) -> None:
    """A milestone should have its home in its module's application stage (the brief then links to it)."""
    modules = as_list(ctx.course.get("modules"))
    in_application: set[str] = set()
    for module in modules:
        in_application.update(t for _, t in str_items(as_dict(module).get("application_task_ids")))
    for j, tid in str_items(brief.get("milestone_task_ids")):
        t = _task(ctx, tid)
        if t is None or t.get("kind") != "project_milestone" or tid in in_application:
            continue
        owner = t.get("module_id")
        if isinstance(owner, str) and owner in ctx.modules:
            k = ctx.modules[owner][0]
            ctx.add("semantic.milestone_not_linked", ["modules", k, "application_task_ids"],
                    f'milestone "{tid}" is not listed in any module\'s application_task_ids, so it is shown only in the '
                    f'project brief; add it to the application_task_ids of module "{owner}" (its module_id) so that it '
                    "appears in that module's application stage and the brief links to it", owner)
        else:
            ctx.add("semantic.milestone_not_linked", ["project_brief", "milestone_task_ids", j],
                    f'milestone "{tid}" is not listed in any module\'s application_task_ids, so it is shown only in the '
                    "project brief; add it to the application_task_ids of the module named by its module_id", cid)


def _check_exam_structure(ctx: _Ctx, modules: list, assessments: list) -> None:
    c = ctx.course
    cid = c.get("course_id") if isinstance(c.get("course_id"), str) else None
    listing: dict[str, list[int]] = {}
    for i, module in enumerate(modules):
        module = as_dict(module)
        mid = _oid(module)
        module_exams = []
        for j, aid in str_items(module.get("assessment_ids")):
            entry = ctx.assessments.get(aid)
            if entry is None:
                continue
            kind = as_dict(entry[1]).get("kind")
            if kind == "final_exam":
                ctx.add("semantic.final_exam_in_module", ["modules", i, "assessment_ids", j],
                        f'"{aid}" is a final exam; final exams appear in the final review and are not listed by modules', mid)
            elif kind == "module_exam":
                module_exams.append((j, aid))
                listing.setdefault(aid, []).append(i)
        if not module_exams:
            ctx.add("semantic.module_exam_missing", ["modules", i, "assessment_ids"],
                    f'module "{mid}" lists no module exam; add a module_exam assessment for it and list its ID here', mid)
        for j, aid in module_exams[1:]:
            ctx.add("semantic.module_exam_multiple", ["modules", i, "assessment_ids", j],
                    f'module "{mid}" already lists module exam "{module_exams[0][1]}"; keep exactly one module exam per module', mid)

    finals = []
    for j, a in enumerate(assessments):
        a = as_dict(a)
        aid = _oid(a)
        if a.get("kind") == "final_exam":
            finals.append(j)
        elif a.get("kind") == "module_exam" and aid is not None:
            where = listing.get(aid, [])
            if len(where) != 1:
                how = "no module" if not where else f"{len(where)} modules"
                ctx.add("semantic.assessment_unplaced", ["assessments", j],
                        f'module exam "{aid}" is listed in the assessment_ids of {how}; list it in exactly one module', aid)
                continue
            module = as_dict(modules[where[0]])
            mid = _oid(module)
            covered = [m for _, m in str_items(a.get("module_ids"))]
            if covered != [mid]:
                ctx.add("semantic.module_exam_modules", ["assessments", j, "module_ids"],
                        f'module exam "{aid}" is listed by module "{mid}", so module_ids must be exactly ["{mid}"]', aid)
            app = {t for _, t in str_items(module.get("application_task_ids"))}
            for k, tid in str_items(a.get("task_ids")):
                if tid in ctx.tasks and tid not in app:
                    ctx.add("semantic.module_exam_task_not_in_application", ["modules", where[0], "application_task_ids"],
                            f'module exam task "{tid}" (assessment "{aid}") must also be listed in this module\'s '
                            "application_task_ids", mid)
    if len(modules) >= 2:
        if not finals:
            ctx.add("semantic.final_exam_missing", ["assessments"],
                    f"the course has {len(modules)} modules, so exam mode needs one final_exam assessment", cid)
        for j in finals[1:]:
            ctx.add("semantic.final_exam_multiple", ["assessments", j],
                    "the course already has a final exam; keep exactly one", _oid(assessments[j]))
    elif len(modules) == 1:
        for j in finals:
            ctx.add("semantic.final_exam_single_module", ["assessments", j],
                    "a one-module course has no final exam (the module exam already covers it); remove this assessment",
                    _oid(assessments[j]))
    for i, module in enumerate(modules):
        module = as_dict(module)
        for j, tid in str_items(module.get("application_task_ids")):
            t = _task(ctx, tid)
            if t is not None and t.get("role") == "final_exam":
                ctx.add("semantic.final_exam_task_in_application", ["modules", i, "application_task_ids", j],
                        f'task "{tid}" has role final_exam; final exam tasks belong only to the final exam, not to a '
                        "module's application_task_ids", _oid(module))


def _check_assessment_tasks(ctx: _Ctx) -> None:
    c = ctx.course
    membership: dict[str, list[tuple[int, int, str]]] = {}
    for j, a in enumerate(as_list(c.get("assessments"))):
        a = as_dict(a)
        aid = _oid(a)
        kind = a.get("kind")
        covered = {m for _, m in str_items(a.get("module_ids"))}
        for k, tid in str_items(a.get("task_ids")):
            membership.setdefault(tid, []).append((j, k, aid))
            t = _task(ctx, tid)
            if t is None:
                continue
            if kind in EXAM_ROLES and t.get("role") != kind:
                ctx.add("semantic.assessment_task_role", ["assessments", j, "task_ids", k],
                        f'task "{tid}" has role "{t.get("role")}", but this assessment is a {kind}; set the task role to '
                        f'"{kind}" or remove it from the assessment', aid)
            mid = t.get("module_id")
            if isinstance(mid, str) and mid in ctx.modules and mid not in covered:
                ctx.add("semantic.assessment_task_module", ["assessments", j, "task_ids", k],
                        f'task "{tid}" belongs to module "{mid}", which is not in this assessment\'s module_ids', aid)
    for tid, places in membership.items():
        for j, k, aid in places[1:]:
            ctx.add("semantic.exam_task_assessment", ["assessments", j, "task_ids", k],
                    f'task "{tid}" is already in assessment "{places[0][2]}"; a task belongs to at most one assessment', aid)
    if ctx.mode != "exam":
        return
    for tid, (i, task) in ctx.tasks.items():
        task = as_dict(task)
        if task.get("role") in EXAM_ROLES and tid not in membership:
            ctx.add("semantic.exam_task_assessment", ["tasks", i, "role"],
                    f'task "{tid}" has role "{task.get("role")}" but is in no assessment; list it in exactly one '
                    f'{task.get("role")} assessment', tid)


# Learner levels that need a supported, untimed production task before each timed module exam, and the task kinds
# that ask the learner to produce an answer instead of recognizing one.
LEVELS_NEEDING_PRACTICE = ("beginner", "some_experience", "unsure")
PRODUCTION_KINDS = ("numeric", "open_response", "code_submission", "practical_evidence")


def _check_exam_practice(ctx: _Ctx) -> None:
    """An exam is never the learner's first try at producing an answer: for a beginner, a learner with some
    experience or an unsure one, a module with a module exam lists an untimed production task of its own in its
    application stage (warning). The untimed practice attempt reuses the exam questions, so it does not count."""
    level = as_dict(ctx.course.get("metadata")).get("learner_level")
    if ctx.mode != "exam" or level not in LEVELS_NEEDING_PRACTICE:
        return
    for i, module in enumerate(as_list(ctx.course.get("modules"))):
        module = as_dict(module)
        if not any(True for _ in str_items(module.get("assessment_ids"))):
            continue
        tasks = [_task(ctx, tid) for _, tid in str_items(module.get("application_task_ids"))]
        if any(t is not None and t.get("role") == "application" and t.get("kind") in PRODUCTION_KINDS for t in tasks):
            continue
        mid = _oid(module)
        ctx.add("semantic.exam_without_practice", ["modules", i, "application_task_ids"],
                f'module "{mid}" has a module exam, but its application_task_ids list no task with role "application" '
                "and kind numeric, open_response, code_submission or practical_evidence, so a learner at level "
                f'"{level}" meets the first production task of the module only inside the timed exam (the untimed '
                "practice attempt reuses the exam questions, so it does not replace one); add such a task on another "
                "case than the exam's, with hints, a solution and an answer rule or rubric, and list it before the "
                "exam tasks", mid)


# --------------------------------------------------------------- placement
def _check_placement(ctx: _Ctx, pl: place.Placement) -> None:
    c = ctx.course
    for tid, (i, task) in ctx.tasks.items():
        if tid not in pl.homes:
            ctx.add("semantic.task_unplaced", ["tasks", i],
                    f'task "{tid}" is not listed anywhere it would be shown (a module\'s recall, microcheck or application '
                    "list, an assessment or the project brief), so learners could never see it",
                    tid)

    # exam tasks referenced outside their assessment
    own_module_exam: dict[str, int] = {}  # task -> module index whose module exam contains it
    for aid, mi in pl.module_assessments.items():
        entry = ctx.assessments.get(aid)
        if entry is None:
            continue
        for _, tid in str_items(as_dict(entry[1]).get("task_ids")):
            own_module_exam.setdefault(tid, mi)
    for slot in pl.slots:
        if slot.kind == place.ASSESSMENT:
            continue
        t = _task(ctx, slot.task_id)
        if t is None or t.get("role") not in EXAM_ROLES or ctx.mode != "exam":
            continue
        if slot.kind == place.APPLICATION and t.get("role") == "final_exam":
            continue  # reported as final_exam_task_in_application
        ctx.add("semantic.exam_task_misplaced", list(slot.path),
                f'task "{slot.task_id}" has role "{t.get("role")}"; exam tasks are shown only in their assessment '
                "(module exam tasks are also listed in their own module's application_task_ids)", slot.container_id)
    if ctx.mode == "exam":
        in_assessment = place.assessment_task_ids(c)
        for i, module in enumerate(as_list(c.get("modules"))):
            module = as_dict(module)
            for j, tid in str_items(module.get("application_task_ids")):
                t = _task(ctx, tid)
                if t is None or t.get("role") != "module_exam":
                    continue
                if own_module_exam.get(tid) != i and tid in in_assessment:
                    ctx.add("semantic.exam_task_misplaced", ["modules", i, "application_task_ids", j],
                            f'task "{tid}" belongs to the module exam of another module; list it only in the application_task_ids '
                            "of the module whose exam contains it", _oid(module))

    # role/slot mismatches and home module (warnings)
    expected = {
        place.MICROCHECK: ("microcheck",),
        place.APPLICATION: ("application",),
        place.RECALL: ("review", "microcheck", "application"),
    }
    names = {place.MICROCHECK: "microcheck_task_ids", place.APPLICATION: "application_task_ids",
             place.RECALL: "recall_task_ids"}
    modules = as_list(c.get("modules"))
    for slot in pl.slots:
        t = _task(ctx, slot.task_id)
        if t is None or slot.kind not in expected:
            continue
        role = t.get("role")
        if role in EXAM_ROLES:
            continue
        if role not in expected[slot.kind]:
            allowed = " or ".join(f'"{r}"' for r in expected[slot.kind])
            ctx.add("semantic.role_slot_mismatch", list(slot.path),
                    f'task "{slot.task_id}" has role "{role}" but is listed in {names[slot.kind]}, which expects role {allowed}',
                    slot.container_id)
        if slot.kind != place.RECALL and pl.is_home(slot) and slot.module_index is not None:
            here = _oid(modules[slot.module_index])
            owner = t.get("module_id")
            if isinstance(owner, str) and owner in ctx.modules and here and owner != here:
                ctx.add("semantic.task_home_module", list(slot.path),
                        f'task "{slot.task_id}" has module_id "{owner}" but is first shown in module "{here}"; set module_id to '
                        f'"{here}" or list the task in module "{owner}" first', slot.container_id)


def _check_recall(ctx: _Ctx) -> None:
    """recall_task_ids are retrieval from earlier content (the block is headed as retrieval from earlier
    modules), so a recall task should cover at least one objective that an earlier module teaches (warning)."""
    taught, _ = _teaching_order(ctx)
    for i, module in enumerate(as_list(ctx.course.get("modules"))):
        module = as_dict(module)
        for j, tid in str_items(module.get("recall_task_ids")):
            t = _task(ctx, tid)
            if t is None:
                continue
            levels = [taught[o] for _, o in str_items(t.get("objective_ids")) if o in taught]
            if not levels or min(levels) < i:
                continue  # untaught objectives get semantic.objective_untaught instead
            if i == 0:
                why = "this is the first module, so there is no earlier module to retrieve from; recall_task_ids may stay empty"
            else:
                why = f"its objectives are first taught in module {min(levels) + 1}, not before module {i + 1}"
            ctx.add("semantic.recall_not_earlier", ["modules", i, "recall_task_ids", j],
                    f'recall task "{tid}" covers no objective taught in an earlier module ({why}); list a task on an '
                    "earlier module's objectives here, or move this task to a theory section's microchecks or the "
                    "application stage", _oid(module))


# ----------------------------------------------------------------- sources
def _check_sources(ctx: _Ctx) -> None:
    c = ctx.course
    unverified = {sid for sid, (_, s) in ctx.sources.items() if as_dict(s).get("status") == "optional_unverified"}
    if not unverified:
        return

    def each(value, path, oid, what):
        for i, sid in str_items(value):
            if sid in unverified:
                ctx.add("semantic.unverified_source", path + [i],
                        f'source "{sid}" has status optional_unverified (a reading suggestion that was not checked), so {what} '
                        "cannot cite it as evidence; cite a consulted or provided source, or remove the citation", oid)

    curriculum = as_dict(as_dict(c.get("metadata")).get("curriculum"))
    each(curriculum.get("source_ids"), ["metadata", "curriculum", "source_ids"], c.get("course_id"), "the curriculum alignment")
    for i, asset in enumerate(as_list(c.get("assets"))):
        each(as_dict(asset).get("source_ids"), ["assets", i, "source_ids"], _oid(asset), "an asset")
    for i, module in enumerate(as_list(c.get("modules"))):
        for j, section in enumerate(as_list(as_dict(module).get("theory_sections"))):
            each(as_dict(section).get("source_ids"), ["modules", i, "theory_sections", j, "source_ids"], _oid(section),
                 "a theory section")
    for i, task in enumerate(as_list(c.get("tasks"))):
        each(as_dict(task).get("source_ids"), ["tasks", i, "source_ids"], _oid(task), "a task")


def _check_source_fields(ctx: _Ctx) -> None:
    """url is nullable only for supplied sources, file_name only for web and text sources."""
    for i, source in enumerate(as_list(ctx.course.get("sources"))):
        source = as_dict(source)
        sid = _oid(source)
        kind = source.get("kind")
        if kind == "web" and "url" in source and source["url"] is None:
            ctx.add("semantic.source_url_missing", ["sources", i, "url"],
                    f'source "{sid}" has kind web but url is null; give the exact http or https URL that was opened '
                    "(a web source is rendered as a link), or use kind provided_file or provided_text for supplied "
                    "material", sid)
        if kind == "provided_file" and "file_name" in source and source["file_name"] is None:
            ctx.add("semantic.source_file_name_missing", ["sources", i, "file_name"],
                    f'source "{sid}" has kind provided_file but file_name is null; give the name of the attached file '
                    "so the learner can tell which file it is, or use kind provided_text for pasted text", sid)


# ------------------------------------------------------------ small rules
def _check_teach_back_coverage(ctx: _Ctx) -> None:
    """Every theory section of a module is named by at least one teach-back point of that module (warning)."""
    for mi, module in enumerate(as_list(ctx.course.get("modules"))):
        module = as_dict(module)
        named = {x for tb in as_list(module.get("teach_back_items")) for _, x in str_items(as_dict(tb).get("theory_section_ids"))}
        for si, section in enumerate(as_list(module.get("theory_sections"))):
            sid = _oid(section)
            if sid is not None and sid not in named:
                ctx.add("semantic.teach_back_uncovered", ["modules", mi, "theory_sections", si],
                        f'theory section "{sid}" is named by no teach-back point of module "{_oid(module)}"; add a point '
                        "that asks the learner to explain it, with the section in its theory_section_ids", sid)


def _check_minutes(ctx: _Ctx) -> None:
    c = ctx.course

    def check(value, path, oid):
        v = as_dict(value)
        lo, hi = v.get("min"), v.get("max")
        if all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in (lo, hi)) and lo > hi:
            ctx.add("semantic.minutes_range", path,
                    f"min ({lo:g}) is greater than max ({hi:g}); use min <= max (equal values mean about {lo:g} minutes)", oid)

    check(as_dict(c.get("metadata")).get("estimated_minutes"), ["metadata", "estimated_minutes"], c.get("course_id"))
    for i, module in enumerate(as_list(c.get("modules"))):
        check(as_dict(module).get("estimated_minutes"), ["modules", i, "estimated_minutes"], _oid(module))


# Planning figures of references/pedagogy.md ("Estimated time") in minutes, as (low, high). A drill, another practical
# task or a milestone takes the time of its sets, runs or sessions, and a worked example counts here only as reading,
# since the validator cannot tell which examples the learner tries; so the sums are the least the figures allow.
WORDS_PER_MINUTE = 150
TEACH_BACK_MINUTES = (2, 4)
TASK_MINUTES = {"single_choice": (1, 1), "multiple_choice": (1, 1), "numeric": (2, 4),
                "open_response": (5, 15), "code_submission": (5, 15)}
TASK_GROUPS = {"single_choice": "choice question", "multiple_choice": "choice question",
               "numeric": "numeric question", "open_response": "open or code question",
               "code_submission": "open or code question"}
ESTIMATE_SLACK = (0.2, 5)  # a stated end may lie below its sum by a fifth of the sum or 5 minutes, whichever is more
ESTIMATED_SLOTS = (place.RECALL, place.MICROCHECK, place.APPLICATION, place.ASSESSMENT)


def word_count(text: Any) -> int:
    """The words of a text: runs of non-space characters with a letter or a digit, so that Markdown marks such as
    "|", "---", "-" and "#" do not count."""
    return sum(1 for token in text.split() if any(ch.isalnum() for ch in token)) if isinstance(text, str) else 0


def _counted(n: int, noun: str) -> str:
    return f"{n} {noun}" + ("" if n == 1 else "s")


def _add_up(tasks: list[dict], words: int = 0, teach_backs: int = 0) -> tuple[float, float, list[str]]:
    """(low, high, what was counted) for theory words, teach-back items and tasks by the planning figures."""
    low = words / WORDS_PER_MINUTE + teach_backs * TEACH_BACK_MINUTES[0]
    high = words / WORDS_PER_MINUTE + teach_backs * TEACH_BACK_MINUTES[1]
    groups: dict[str, int] = {}
    for t in tasks:
        kind = t.get("kind")
        if kind in TASK_MINUTES:
            low, high = low + TASK_MINUTES[kind][0], high + TASK_MINUTES[kind][1]
            groups[TASK_GROUPS[kind]] = groups.get(TASK_GROUPS[kind], 0) + 1
    parts = ([f"{words:,} words of theory"] if words else []) + \
        ([_counted(teach_backs, "teach-back item")] if teach_backs else []) + \
        [_counted(n, group) for group, n in sorted(groups.items())]
    return low, high, parts


def _narrowed(value: Any, low: float, high: float) -> str | None:
    """'21 to 36' when a stated min or max lies below its sum by more than ESTIMATE_SLACK allows, else None."""
    v = as_dict(value)
    lo, hi = v.get("min"), v.get("max")
    if not all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in (lo, hi)):
        return None
    if any(total - stated > max(total * ESTIMATE_SLACK[0], ESTIMATE_SLACK[1])
           for stated, total in ((lo, low), (hi, high))):
        return f"{lo:g} to {hi:g}"
    return None


ESTIMATE_REPAIR = ("worked examples the learner tries, drills and milestones not counted); count it again and state that "
                   "range unchanged in the modules, the course, how_to_study_md and the delivery message, never "
                   "narrowed toward the time the learner asked for")


def planning_sums(course: dict, pl: place.Placement | None = None) -> tuple[list[tuple[float, float, list[str]]],
                                                                             tuple[float, float]]:
    """The minutes the planning figures in pedagogy.md add up to: (low, high, what was counted) for each module in
    order, and (low, high) for the course (its modules plus the final exam). Counted: the theory (body, worked
    examples and misconceptions) at 150 words a minute, 2 to 4 per teach-back item, and every task whose home is the
    module's recall block, a check, the application stage or the module exam (for the course also the final exam):
    about 1 per choice question, 2 to 4 per numeric question, 5 to 15 per open or code question. The authoring
    helper fills estimated_minutes from these sums; _check_estimates warns when a stated range lies far below them."""
    pl = pl or place.compute(course)
    tasks = {t.get("id"): t for t in as_list(course.get("tasks")) if isinstance(t, dict)}
    finals = set(pl.final_assessments)
    homes: dict[int | None, list[dict]] = {}
    for tid, slot in pl.homes.items():
        t = tasks.get(tid)
        if t is None or slot.kind not in ESTIMATED_SLOTS:
            continue
        if slot.kind == place.ASSESSMENT and slot.container_id in finals:
            homes.setdefault(None, []).append(t)
        elif slot.module_index is not None:
            homes.setdefault(slot.module_index, []).append(t)
    course_low, course_high, _ = _add_up(homes.get(None, []))
    modules = []
    for i, module in enumerate(as_list(course.get("modules"))):
        module = as_dict(module)
        words = 0
        for section in as_list(module.get("theory_sections")):
            section = as_dict(section)
            words += word_count(section.get("body_md"))
            words += sum(word_count(x) for x in as_list(section.get("worked_examples_md")))
            words += sum(word_count(x) for x in as_list(section.get("misconceptions_md")))
        low, high, parts = _add_up(homes.get(i, []), words, len(as_list(module.get("teach_back_items"))))
        modules.append((low, high, parts))
        course_low, course_high = course_low + low, course_high + high
    return modules, (course_low, course_high)


def _check_estimates(ctx: _Ctx, pl: place.Placement) -> None:
    """pedagogy.md "Estimated time": a module's estimated_minutes adds up its activities with the planning figures
    (planning_sums), the course adds up the modules and the final exam, and no range is narrowed toward the time the
    learner asked for (warning)."""
    c = ctx.course
    sums, (course_low, course_high) = planning_sums(c, pl)
    for i, module in enumerate(as_list(c.get("modules"))):
        module = as_dict(module)
        low, high, parts = sums[i]
        stated = _narrowed(module.get("estimated_minutes"), low, high)
        if stated:
            mid = _oid(module)
            ctx.add("semantic.estimate_below_figures", ["modules", i, "estimated_minutes"],
                    f'module "{mid}" states {stated} minutes, but the planning figures in references/pedagogy.md add '
                    f"up to about {int(low + 0.5)} to {int(high + 0.5)} for what it holds ({', '.join(parts)}; "
                    + ESTIMATE_REPAIR, mid)
    stated = _narrowed(as_dict(c.get("metadata")).get("estimated_minutes"), course_low, course_high)
    if stated:
        what = "its modules and final exam add" if pl.final_assessments else "its modules add"
        ctx.add("semantic.estimate_below_figures", ["metadata", "estimated_minutes"],
                f"the course states {stated} minutes, but {what} up to about {int(course_low + 0.5)} to "
                f"{int(course_high + 0.5)} by the planning figures in references/pedagogy.md (" + ESTIMATE_REPAIR,
                c.get("course_id") if isinstance(c.get("course_id"), str) else None)


def _check_labels(ctx: _Ctx) -> None:
    registry = ctx.registry or {}
    labels = ctx.course.get("ui_labels")
    if not isinstance(labels, dict):
        return
    cid = ctx.course.get("course_id") if isinstance(ctx.course.get("course_id"), str) else None
    for key, value in labels.items():
        if key not in registry or not isinstance(value, str):
            continue
        found = set(_PLACEHOLDER_RE.findall(value))
        want = set(registry[key])
        if found == want:
            continue
        parts = []
        if want:
            parts.append("must contain " + ", ".join("{" + p + "}" for p in registry[key]))
        else:
            parts.append("must not contain placeholders")
        missing = [p for p in registry[key] if p not in found]
        extra = sorted(found - want)
        if missing:
            parts.append("missing " + ", ".join("{" + p + "}" for p in missing))
        if extra:
            parts.append("unknown " + ", ".join("{" + p + "}" for p in extra))
        ctx.add("semantic.label_placeholders", ["ui_labels", key],
                f'label "{key}" ' + "; ".join(parts) + " (see assets/ui-labels.json)", cid)


LANGUAGE_NAMES = {"en": "English", "sv": "Swedish"}


def _check_labels_language(ctx: _Ctx) -> None:
    """Warn when most labels are another language's baseline text."""
    labels = ctx.course.get("ui_labels")
    language = as_dict(ctx.course.get("metadata")).get("language")
    if not isinstance(labels, dict) or not isinstance(language, str) or not language:
        return
    from .package import ui_labels

    baselines = ui_labels()["baseline"]
    primary = language.split("-", 1)[0].lower()
    own = baselines.get(primary)
    cid = ctx.course.get("course_id") if isinstance(ctx.course.get("course_id"), str) else None
    for other, base in sorted(baselines.items()):
        if other == primary:
            continue
        same = [k for k, v in labels.items()
                if isinstance(v, str) and base.get(k) == v and (own is None or own.get(k) != v)]
        if len(same) * 2 > len(base):
            ctx.add("semantic.labels_language", ["ui_labels"],
                    f'metadata.language is "{language}", but {len(same)} of {len(base)} ui_labels are the '
                    f"{LANGUAGE_NAMES.get(other, other)} baseline text; write the labels in the course language "
                    "(assets/ui-labels.json has English and Swedish baselines) or correct metadata.language", cid)


_TECHNICAL_KEYS = frozenset({
    "id", "schema_version", "course_id", "course_revision", "module_id", "kind", "role", "method", "type", "mime_type",
    "path", "url", "file_name", "language", "practice_mode", "learner_level", "material_policy", "explanation_style",
    "detail_level", "visual_support", "accessed_on", "published_or_updated", "version", "syllabus_version", "locator",
    "status",
})
_PH_START = re.compile(r"^(?:TODO|TBD|TBC|FIXME|XXX)(?![A-Za-z0-9_])")
_PH_END = re.compile(r"(?<![A-Za-z0-9_])(?:TODO|TBD|TBC|FIXME)[\s.!:]*$")
_PH_INSERT = re.compile(r"[\[<{]\s*insert\b", re.IGNORECASE)
_PH_LOREM = re.compile(r"^[\s#>*_\-+]*lorem\s+ipsum", re.IGNORECASE)
_PH_DOTS = re.compile(r"^(?:\.\s*){3,}$|^(?:…\s*)+$")
_PH_WORDS = frozenset({"placeholder", "todo", "tbd", "tbc", "fixme", "to do", "to be done", "to be written"})
_CODE_FENCE = re.compile(r"^(```+|~~~+)[^\n]*\n.*?^\1[ \t]*$", re.MULTILINE | re.DOTALL)
_CODE_SPAN = re.compile(r"(`+)(?:(?!\1).)+?\1", re.DOTALL)


def placeholder_reason(text: str) -> str | None:
    """Why ``text`` looks like placeholder text, or None."""
    stripped = text.strip()
    if not stripped:
        return None
    if _PH_DOTS.match(stripped):
        return "only an ellipsis"
    if stripped.lower().rstrip(".!:") in _PH_WORDS:
        return f'only "{stripped}"'
    prose = _CODE_SPAN.sub(" ", _CODE_FENCE.sub(" ", stripped)).strip()
    if _PH_START.match(prose):
        return f'starts with "{_PH_START.match(prose).group(0)}"'
    if _PH_END.search(prose):
        return f'ends with "{_PH_END.search(prose).group(0).strip()}"'
    if _PH_LOREM.match(prose):
        return "lorem ipsum filler"
    m = _PH_INSERT.search(prose)
    if m:
        return f'contains "{m.group(0)}..." instruction'
    return None


def _texts(ctx: _Ctx):
    """(path, object_id, text) for every learner-facing string (technical keys and ID fields are skipped)."""
    def walk(value: Any, path: list, oid: str | None):
        if isinstance(value, dict):
            if isinstance(value.get("id"), str):
                oid = value["id"]
            for k, v in value.items():
                if k in _TECHNICAL_KEYS or k.endswith("_id") or k.endswith("_ids"):
                    continue
                yield from walk(v, path + [k], oid)
        elif isinstance(value, list):
            for i, v in enumerate(value):
                yield from walk(v, path + [i], oid)
        elif isinstance(value, str):
            yield path, oid, value

    root_id = ctx.course.get("course_id") if isinstance(ctx.course.get("course_id"), str) else None
    yield from walk(ctx.course, [], root_id)


def _check_placeholder_text(ctx: _Ctx) -> None:
    for path, oid, value in _texts(ctx):
        reason = placeholder_reason(value)
        if reason:
            excerpt = value.strip()
            if len(excerpt) > 40:
                excerpt = excerpt[:37] + "..."
            ctx.add("semantic.placeholder_text", path,
                    f'"{excerpt}" looks like placeholder text ({reason}); write the real content', oid)


# Provider-specific citation tokens: <cite index="..."> tags from a web-search tool,
# bracket-dagger source markers (U+3010, text, U+2020, text, U+3011), "citeturn0search3" tokens and
# their private-use delimiters, and "[cite: 3]" or "[cite_start]" markers. Code spans and fenced code
# are ignored, so a course may still show such a token as code.
_CITATION_TOKENS = [
    (re.compile(r"<\s*cite\s+index\s*=", re.IGNORECASE), "<cite index=...>"),
    (re.compile("\u3010[^\u3011\n]{0,80}\u2020[^\u3011\n]{0,80}\u3011"), "a bracket-dagger citation marker"),
    (re.compile(r"\bcite(?:turn\d+[a-z]+\d+)+", re.IGNORECASE), "a citeturn... token"),
    (re.compile("[\ue200-\ue206]"), "a private-use citation delimiter"),
    (re.compile(r"\[cite(?:_start|_end|:\s*\d[\d,\s-]*)\]", re.IGNORECASE), "a [cite: ...] marker"),
]


def citation_token(text: str) -> str | None:
    """A description of the first provider-specific citation token in ``text`` (outside code), or None."""
    prose = _CODE_SPAN.sub(" ", _CODE_FENCE.sub(" ", text))
    for pattern, name in _CITATION_TOKENS:
        if pattern.search(prose):
            return name
    return None


def _check_citation_tokens(ctx: _Ctx) -> None:
    for path, oid, value in _texts(ctx):
        found = citation_token(value)
        if found:
            ctx.add("semantic.citation_token", path,
                    f"the text contains {found}, a citation token of a chat tool that the guide would show as raw text; "
                    "remove it and cite the source with source_ids and a portable link, file name or locator", oid)


# Notation that only an online renderer would draw (pre-render diagrams and complex notation as SVG
# rather than shipping unrendered Mermaid or LaTeX; the guide has no math typesetting). Code spans and fenced code
# are not searched for LaTeX, so a course may still show LaTeX source as code.
_NOTATION_FENCE = re.compile(r"^[ \t]{0,3}(?:`{3,}|~{3,})[ \t]*(mermaid|plantuml|math|katex|asciimath)(?![\w-])",
                             re.MULTILINE | re.IGNORECASE)
_LATEX_DISPLAY = re.compile(r"\$\$[^$]*\S[^$]*\$\$")
_LATEX_COMMAND = re.compile(
    r"\\(?:d?frac|sqrt|cdot|times|div|pm|leq?|geq?|neq|approx|equiv|propto|infty|sum|prod|int|lim|partial|nabla|"
    r"vec|hat|overline|mathrm|mathbf|mathit|text|operatorname|left|right|begin|end|alpha|beta|gamma|delta|epsilon|"
    r"varepsilon|theta|lambda|mu|rho|sigma|tau|varphi|phi|omega|Gamma|Delta|Theta|Lambda|Sigma|Phi|Omega|"
    r"rightarrow|Rightarrow|leftrightarrow|cdots|ldots|circ)(?![A-Za-z])")
_LATEX_INLINE = re.compile(r"(?<![\\$\w])\$(?![\s$\d])[^$\n]*?[\^_][^$\n]*?(?<!\s)\$(?![\w$])")


def unrendered_notation(text: str) -> str | None:
    """A description of diagram or math source in ``text`` that the guide would show unrendered, or None."""
    m = _NOTATION_FENCE.search(text)
    if m:
        return f"a {m.group(1).lower()} code block"
    prose = _CODE_SPAN.sub(" ", _CODE_FENCE.sub(" ", text))
    for pattern in (_LATEX_DISPLAY, _LATEX_COMMAND, _LATEX_INLINE):
        m = pattern.search(prose)
        if m:
            excerpt = m.group(0) if len(m.group(0)) <= 30 else m.group(0)[:27] + "..."
            return f'LaTeX math ("{excerpt}")'
    return None


def _check_unrendered_notation(ctx: _Ctx) -> None:
    for path, oid, value in _texts(ctx):
        found = unrendered_notation(value)
        if found:
            ctx.add("semantic.unrendered_notation", path,
                    f"the text contains {found}, which the guide shows as raw source: a standalone guide has no math "
                    "typesetting and no diagram renderer. Write formulas in plain text with Unicode symbols "
                    "(×, ÷, ², √, ≤, π) or in a code span, and pre-render diagrams or "
                    "complex notation as an SVG asset with an equivalent text; keep it only if the learner should "
                    "read the notation itself as code", oid)


# Markdown in plain-text fields. content-schema.json types these fields as plain text (Short or Text) and the guide
# shows them as typed (render.py escapes them instead of rendering Markdown). Markdown renders only in fields whose
# names end in _md, in choice option labels (label_md) and rubric cells, so those are not listed. preferences_applied
# is not listed either: the guide never shows it. Two signals only: a code span (CommonMark: a backtick run closed by
# the next run of the same length, with non-blank text between) and bold between double asterisks at word edges.
# Single asterisks and underscores are no signal (3 * 4, snake_case, __init__), and neither are asterisks inside a
# word (Python's 2**3 or x**2 + y**2).
_BACKTICK_RUN = re.compile(r"`+")
_ASTERISK_RUN = re.compile(r"\*{2,}")
_WORD_CHAR = re.compile(r"\w")
_PARAGRAPH_BREAK = re.compile(r"\n[ \t]*\n")


def _code_span(text: str) -> str | None:
    """The first code span of ``text`` with non-blank content, delimiters included, or None. A blank pair is
    consumed like a code span, so the search goes on after it."""
    for start, end, ticks in _code_spans(text):
        if text[start + ticks:end - ticks].strip():
            return text[start:end]
    return None


def _bold_span(text: str) -> str | None:
    """The first span between double asterisks at word edges ("**Note:**"), delimiters included, or None. An
    opening run follows a non-word character and precedes a non-space one; a closing run is the mirror image."""
    opener = None
    for m in _ASTERISK_RUN.finditer(text):
        before = text[m.start() - 1] if m.start() else " "
        after = text[m.end()] if m.end() < len(text) else " "
        if opener is not None and not before.isspace() and not _WORD_CHAR.match(after):
            return text[opener:m.end()]
        if opener is None and not _WORD_CHAR.match(before) and not after.isspace():
            opener = m.start()
    return None


def plain_text_markdown(text: str) -> list[str]:
    """What Markdown ``text`` contains that a plain-text field would show literally (empty when none):
    the first code span and the first bold span, each as a short description."""
    span = strong = None
    for paragraph in _PARAGRAPH_BREAK.split(text):  # Markdown spans never cross a blank line
        span = span or _code_span(paragraph)
        strong = strong or _bold_span(paragraph)

    def excerpt(s: str) -> str:
        s = " ".join(s.split())
        return s if len(s) <= 40 else s[:37] + "..."

    found = []
    if span:
        found.append(f'the code span "{excerpt(span)}" appears with its backticks')
    if strong:
        found.append(f'"{excerpt(strong)}" appears with its asterisks instead of in bold')
    return found


def _plain_text_fields(ctx: _Ctx):
    """(path, object_id, field name, text) for every plain-text field of the course that the guide shows."""
    c = ctx.course
    cid = c.get("course_id") if isinstance(c.get("course_id"), str) else None

    def one(value, path, oid, name):
        if isinstance(value, str):
            yield path, oid, name, value

    def many(value, path, oid, name):
        for i, item in enumerate(as_list(value)):
            yield from one(item, path + [i], oid, name)

    meta = as_dict(c.get("metadata"))
    for key in ("title", "subject"):
        yield from one(meta.get(key), ["metadata", key], cid, f"metadata.{key}")
    curriculum = as_dict(meta.get("curriculum"))
    for key in ("country", "program", "course_name", "syllabus_version"):
        yield from one(curriculum.get(key), ["metadata", "curriculum", key], cid, f"metadata.curriculum.{key}")
    yield from many(c.get("limitations"), ["limitations"], cid, "limitations")
    for i, obj in enumerate(as_list(c.get("objectives"))):
        obj = as_dict(obj)
        for key in ("title", "observable_outcome"):
            yield from one(obj.get(key), ["objectives", i, key], _oid(obj), f"objectives[].{key}")
        yield from many(obj.get("success_criteria"), ["objectives", i, "success_criteria"], _oid(obj),
                        "objectives[].success_criteria")
    for i, source in enumerate(as_list(c.get("sources"))):
        source = as_dict(source)
        for key in ("title", "publisher_or_author", "file_name", "locator", "published_or_updated", "version",
                    "use_note"):
            yield from one(source.get(key), ["sources", i, key], _oid(source), f"sources[].{key}")
    for i, asset in enumerate(as_list(c.get("assets"))):
        yield from one(as_dict(asset).get("alt_text"), ["assets", i, "alt_text"], _oid(asset), "assets[].alt_text")
    for i, module in enumerate(as_list(c.get("modules"))):
        module = as_dict(module)
        yield from one(module.get("title"), ["modules", i, "title"], _oid(module), "modules[].title")
        for j, section in enumerate(as_list(module.get("theory_sections"))):
            yield from one(as_dict(section).get("title"), ["modules", i, "theory_sections", j, "title"],
                           _oid(section), "modules[].theory_sections[].title")
    for i, task in enumerate(as_list(c.get("tasks"))):
        spec = as_dict(as_dict(task).get("answer_spec"))
        base = ["tasks", i, "answer_spec"]
        yield from one(spec.get("unit_label"), base + ["unit_label"], _oid(task), "tasks[].answer_spec.unit_label")
        for key in ("observation_fields", "deliverables"):
            yield from many(spec.get(key), base + [key], _oid(task), f"tasks[].answer_spec.{key}")
    for i, assessment in enumerate(as_list(c.get("assessments"))):
        yield from one(as_dict(assessment).get("title"), ["assessments", i, "title"], _oid(assessment),
                       "assessments[].title")
    brief = c.get("project_brief")
    if isinstance(brief, dict):
        yield from one(brief.get("title"), ["project_brief", "title"], cid, "project_brief.title")
    labels = c.get("ui_labels")
    if isinstance(labels, dict):
        for key, value in labels.items():
            yield from one(value, ["ui_labels", key], cid, f"ui_labels.{key}")


def _check_plain_text_markdown(ctx: _Ctx) -> None:
    for path, oid, name, value in _plain_text_fields(ctx):
        found = plain_text_markdown(value)
        if found:
            ctx.add("semantic.markdown_in_plain_text", path,
                    f"{name} is shown as plain text, so " + " and ".join(found) + "; write it without Markdown "
                    "(the plain words, or quotation marks), or keep the marks only if the learner should see them "
                    "as typed", oid)


def _check_assets(ctx: _Ctx) -> None:
    c = ctx.course
    used: set[str] = set()
    for module in as_list(c.get("modules")):
        for section in as_list(as_dict(module).get("theory_sections")):
            used.update(a for _, a in str_items(as_dict(section).get("asset_ids")))
    for i, asset in enumerate(as_list(c.get("assets"))):
        asset = as_dict(asset)
        aid = _oid(asset)
        if aid is not None and aid not in used:
            ctx.add("semantic.asset_unused", ["assets", i],
                    f'asset "{aid}" is not listed in the asset_ids of any theory section; list it where it belongs or remove it',
                    aid)
        kind, mime = asset.get("kind"), asset.get("mime_type")
        if (kind == "svg" and isinstance(mime, str) and mime != "image/svg+xml") or \
                (kind == "raster" and mime == "image/svg+xml"):
            want = "image/svg+xml" if kind == "svg" else "image/png, image/jpeg, image/gif or image/webp"
            ctx.add("semantic.asset_kind_mismatch", ["assets", i, "mime_type"],
                    f'kind "{kind}" requires mime_type {want}; found "{mime}"', aid)


def _check_numbers(ctx: _Ctx) -> None:
    def walk(value: Any, path: list, oid: str | None) -> None:
        if isinstance(value, dict):
            if isinstance(value.get("id"), str):
                oid = value["id"]
            for k, v in value.items():
                walk(v, path + [k], oid)
        elif isinstance(value, list):
            for i, v in enumerate(value):
                walk(v, path + [i], oid)
        elif isinstance(value, float) and not math.isfinite(value):
            ctx.add("semantic.non_finite_number", path, f"{value} is not a finite number", oid)

    walk(ctx.course, [], ctx.course.get("course_id") if isinstance(ctx.course.get("course_id"), str) else None)


# ------------------------------------------------------------------- entry
CHECKS: list[tuple[str, Callable]] = [
    ("references", _check_references),
    ("choice options", _check_choices),
    ("answer key positions", _check_choice_key_position),
    ("answer key lengths", _check_choice_key_longest),
    ("prerequisites", _check_prerequisites),
    ("core objective coverage", _check_core),
    ("practice mode", _check_modes),
    ("assessment tasks", _check_assessment_tasks),
    ("practice before module exams", _check_exam_practice),
    ("recall tasks", _check_recall),
    ("source status", _check_sources),
    ("source fields", _check_source_fields),
    ("estimated minutes", _check_minutes),
    ("teach-back coverage", _check_teach_back_coverage),
    ("label placeholders", _check_labels),
    ("label language", _check_labels_language),
    ("placeholder text", _check_placeholder_text),
    ("citation tokens", _check_citation_tokens),
    ("unrendered notation", _check_unrendered_notation),
    ("Markdown in plain text", _check_plain_text_markdown),
    ("assets", _check_assets),
    ("numbers", _check_numbers),
]


def validate(course: dict, registry: dict | None = None, *, schema_ok: bool = True) -> list[Issue]:
    """Run all semantic checks. ``registry`` maps label keys to placeholder lists (ui-labels.json "keys")."""
    if registry is None:
        from .package import label_registry

        registry = label_registry()
    ctx = _Ctx(course if isinstance(course, dict) else {}, registry)
    skipped: list[str] = []

    def run(name: str, fn: Callable, *args) -> None:
        if schema_ok:
            fn(ctx, *args)
            return
        try:
            fn(ctx, *args)
        except Exception:  # noqa: BLE001 - schema-invalid input may break assumptions
            skipped.append(name)

    run("IDs", _collect_ids)
    for name, fn in CHECKS:
        run(name, fn)
    try:
        pl = place.compute(ctx.course)
    except Exception:  # noqa: BLE001
        if schema_ok:
            raise
        pl = None
        skipped.append("task placement")
    if pl is not None:
        run("task placement", _check_placement, pl)
        # Its own name: "estimated minutes" is the min/max check in CHECKS, which may run when this one cannot.
        run("estimates against the planning figures", _check_estimates, pl)
    if skipped:
        ctx.add("semantic.skipped", "", "these checks could not run because of the schema errors above: "
                + ", ".join(skipped), ctx.course.get("course_id") if isinstance(ctx.course.get("course_id"), str) else None)
    return dedupe(ctx.out)
