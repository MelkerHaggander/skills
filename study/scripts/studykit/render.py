"""Static HTML of a course: header, table of contents and main content.

Every learner-facing string comes from ``ui_labels`` (placeholders replaced,
values escaped) or from the course itself. Course object IDs are used as
anchors unchanged; derived IDs start with ``_`` and use ``.`` as separator.
Markdown problems are collected as issues (see ``markdown.py``); the caller
decides whether to write anything.

Heading levels: h1 course title; h2 contents, overview, project brief,
modules, final review, sources, feedback; h3 overview and project brief
subsections, recall, stages, final assessments and final-review subsections;
h4 theory sections, teach-backs, tasks placed directly in a stage, recall or
project brief subsection, tasks of a final assessment, module assessments;
h5 tasks inside a theory section or module assessment.
"""
from __future__ import annotations

import base64
import re
from typing import Any

from . import placement as place
from .issues import Issue
from .markdown import Prose, esc
from .placement import as_dict, as_list, str_items

_PLACEHOLDER_RE = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")

PAGE_ANCHORS = ("_s.top", "_s.toc", "_s.main", "_s.overview", "_s.final", "_s.progress", "_s.sources",
                "_s.feedback", "_s.saving", "_s.report", "_s.print")
PROJECT_ANCHORS = ("_s.project", "_s.coverage")


class Html(str):
    """Trusted HTML fragment (inserted into labels without escaping)."""


def anchor_ids(course: dict) -> set[str]:
    """IDs that a Markdown ``#anchor`` link may target in the built guide."""
    ids: set[str] = set(PAGE_ANCHORS)
    if as_dict(course.get("metadata")).get("practice_mode") == "project" and isinstance(course.get("project_brief"), dict):
        ids.update(PROJECT_ANCHORS)

    def add(obj: Any) -> None:
        if isinstance(obj, dict) and isinstance(obj.get("id"), str):
            ids.add(obj["id"])

    for key in ("sources", "tasks", "assessments"):
        for obj in as_list(course.get(key)):
            add(obj)
    for module in as_list(course.get("modules")):
        add(module)
        module = as_dict(module)
        for section in as_list(module.get("theory_sections")):
            add(section)
        for tb in as_list(module.get("teach_back_items")):
            add(tb)
    for task in as_list(course.get("tasks")):
        for crit in as_list(as_dict(as_dict(as_dict(task).get("grading")).get("rubric")).get("criteria")):
            add(crit)
    used_assets = set()
    for module in as_list(course.get("modules")):
        for section in as_list(as_dict(module).get("theory_sections")):
            used_assets.update(a for _, a in str_items(as_dict(section).get("asset_ids")))
    for asset in as_list(course.get("assets")):
        if isinstance(asset, dict) and asset.get("id") in used_assets:
            add(asset)
    return ids


def format_number(value: float | int, decimal_separator: str = ".") -> str:
    """Readable number: integers without a decimal part, otherwise up to 12 significant digits."""
    if isinstance(value, bool):
        value = int(value)
    if isinstance(value, float) and value.is_integer() and abs(value) < 1e15:
        value = int(value)
    if isinstance(value, int):
        text = str(value)
    else:
        text = f"{value:.12g}"
        if "e" in text:
            mantissa, exp = text.split("e")
            text = f"{mantissa}e{int(exp)}"
    return text.replace(".", decimal_separator) if decimal_separator != "." else text


class Renderer:
    def __init__(self, course: dict, *, asset_data: dict[str, bytes] | None = None,
                 issues: list[Issue] | None = None):
        self.c = course
        self.L: dict = course["ui_labels"]
        self.meta: dict = course["metadata"]
        self.mode: str = self.meta["practice_mode"]
        self.issues = issues if issues is not None else []
        self.asset_data = asset_data
        self.pl = place.compute(course)
        self.prose = Prose(anchor_ids(course), self.L, self.issues)
        self.modules: list[dict] = course["modules"]
        self.module_index = {m["id"]: i for i, m in enumerate(self.modules)}
        self.tasks = {t["id"]: (i, t) for i, t in enumerate(course["tasks"])}
        self.objectives = {o["id"]: o for o in course["objectives"]}
        self.sources = {s["id"]: s for s in course["sources"]}
        # Sources that share a title (one Source per page of a document, or two sites with the same title) get their
        # author, or their locator when the authors do not tell them apart, after the title in each source link.
        self.source_context: dict[str, str] = {}
        by_title: dict[str, list[dict]] = {}
        for s in course["sources"]:
            by_title.setdefault(s["title"], []).append(s)
        for group in (g for g in by_title.values() if len(g) > 1):
            authors = [s["publisher_or_author"] for s in group]
            key = "publisher_or_author" if all(authors) and len(set(authors)) == len(group) else "locator"
            self.source_context.update((s["id"], s[key]) for s in group if s[key])
        self.assets = {a["id"]: (i, a) for i, a in enumerate(course["assets"])}
        self.assessments = {a["id"]: (i, a) for i, a in enumerate(course["assessments"])}
        self.sections: dict[str, tuple[int, int, dict]] = {}
        for mi, m in enumerate(self.modules):
            for si, s in enumerate(m["theory_sections"]):
                self.sections[s["id"]] = (mi, si, s)
        self.brief = course.get("project_brief") if self.mode == "project" else None
        self.sep = self.L["list_separator"]
        self.dec = self.L["decimal_separator"]
        self._figure_done: set[str] = set()
        self._rendered_tasks: set[str] = set()

    # ---------------------------------------------------------------- labels
    def t(self, key: str, **params: Any) -> str:
        template = self.L[key]
        out: list[str] = []
        pos = 0
        for m in _PLACEHOLDER_RE.finditer(template):
            out.append(esc(template[pos:m.start()]))
            name = m.group(1)
            value = params[name]
            if isinstance(value, Html):
                out.append(value)
            elif isinstance(value, (int, float)) and not isinstance(value, bool):
                out.append(esc(format_number(value, self.dec)))
            else:
                out.append(esc(str(value)))
            pos = m.end()
        out.append(esc(template[pos:]))
        return "".join(out)

    def duration(self, n: int) -> str:
        """A number of minutes as the guide shows it: in minutes below an hour, else in hours and minutes."""
        if n < 60:
            return self.t("time_minutes", n=n)
        h, m = divmod(n, 60)
        return self.t("time_hours", h=h) if m == 0 else self.t("time_hours_minutes", h=h, m=m)

    def minutes(self, rng: dict) -> str:
        lo, hi = rng["min"], rng["max"]
        if lo == hi:
            return self.t("time_about", n=Html(self.duration(lo)))
        return self.t("time_range", min=Html(self.duration(lo)), max=Html(self.duration(hi)))

    def join(self, items: list[str]) -> str:
        return esc(self.sep).join(items)

    # ----------------------------------------------------------------- prose
    def md(self, text: str, path: list, oid: str | None, level: int) -> str:
        return self.prose.block(text, path=path, object_id=oid, level=level)

    def mdi(self, text: str, path: list, oid: str | None) -> str:
        return self.prose.inline(text, path=path, object_id=oid)

    # ----------------------------------------------------------------- links
    def link(self, target: str, text_html: str) -> str:
        return f'<a href="#{esc(target)}">{text_html}</a>'

    def objective_link(self, oid: str) -> str:
        """An objective's title as text: the guide shows no objectives section to link to."""
        o = self.objectives.get(oid)
        return f'<span class="objective-name">{esc(o["title"]) if o else esc(oid)}</span>'

    def section_link(self, sid: str) -> str:
        entry = self.sections.get(sid)
        return self.link(sid, esc(entry[2]["title"]) if entry else esc(sid))

    def source_link(self, sid: str) -> str:
        s = self.sources.get(sid)
        if s is None:
            return self.link(sid, esc(sid))
        context = self.source_context.get(sid)
        extra = f' <span class="link-context">({esc(context)})</span>' if context else ""
        return self.link(sid, esc(s["title"]) + extra)

    def module_link(self, mid: str) -> str:
        i = self.module_index.get(mid)
        if i is None:
            return esc(mid)
        return self.link(mid, f'{self.t("module_n", n=i + 1)} <span class="link-title">{esc(self.modules[i]["title"])}</span>')

    def task_label(self, tid: str) -> str:
        key, n = self.pl.labels.get(tid, ("task_exercise", 0))
        return self.t(key, n=n)

    def area_of(self, slot: place.Slot | None) -> tuple:
        if slot is None:
            return ("none",)
        if slot.module_index is not None:
            return ("module", slot.module_index)
        if slot.kind in (place.MILESTONE, place.SUPPLEMENTAL):
            return ("brief",)
        return ("final",)

    def area_name(self, area: tuple) -> str:
        if area[0] == "module":
            return self.t("module_n", n=area[1] + 1)
        if area[0] == "brief":
            return self.t("project_brief")
        return self.t("final_review")

    def task_link(self, tid: str, from_area: tuple | None = None) -> str:
        home = self.pl.homes.get(tid)
        html = self.link(tid, self.task_label(tid))
        area = self.area_of(home)
        if from_area is not None and area != from_area and area[0] != "none":
            html += f' <span class="link-context">({self.area_name(area)})</span>'
        return html

    def link_list(self, label_key: str, links: list[str], cls: str = "related") -> str:
        if not links:
            return ""
        return f'<p class="{cls}"><span class="label">{self.t(label_key)}</span> {self.join(links)}</p>\n'

    # ---------------------------------------------------------------- header
    def header(self) -> str:
        return (f'<p class="app-name">{self.t("app_name")}</p>\n'
                f'<h1 class="course-title">{esc(self.meta["title"])}</h1>\n'
                f'<p class="print-only" data-print-note="solutions-omitted">{self.t("print_solutions_omitted")}</p>')

    # ------------------------------------------------------------------- toc
    def toc(self) -> str:
        """Contents without numbers: the main parts at the top level (larger, in the accent colour), a module's
        stages and theory sections and the final review's parts in nested lists below them. The guide's
        program folds each nested list away behind a button and marks the part on screen; without JavaScript every
        list shows."""
        def li(href: str, text: str, sub: list[str] | None = None) -> str:
            nested = f'<ul class="toc-sub">{"".join(sub)}</ul>' if sub else ""
            return f'<li><a href="#{esc(href)}">{text}</a>{nested}</li>'

        items = [li("_s.overview", self.t("overview"))]
        if self.brief is not None:
            items.append(li("_s.project", self.t("project_brief")))
        for m in self.modules:
            mid = m["id"]
            sections = [li(s["id"], esc(s["title"])) for s in m["theory_sections"]]
            stages = [li(f"_st1.{mid}", self.t("stage_theory"), sections),
                      li(f"_st2.{mid}", self.t("stage_teach_back")),
                      li(f"_st3.{mid}", self.t("stage_application"))]
            items.append(li(mid, esc(m["title"]), stages))
        finals = [li(aid, self.assessment_name(self.assessments[aid][1])) for aid in self.pl.final_assessments]
        finals.append(li("_s.progress", self.t("progress_heading")))
        items.append(li("_s.final", self.t("final_review"), finals))
        items.append(li("_s.sources", self.t("sources")))
        items.append(li("_s.feedback", self.t("saving_feedback_print")))
        return (f'<h2 id="_s.toc.h">{self.t("contents")}</h2>\n<ul class="toc-list">\n' + "\n".join(items) + "\n</ul>")

    # --------------------------------------------------------------- content
    def content(self) -> str:
        parts = [self.overview()]
        if self.brief is not None:
            parts.append(self.project())
        for i in range(len(self.modules)):
            parts.append(self.module(i))
        parts.append(self.final_review())
        parts.append(self.sources_section())
        parts.append(self.feedback_section())
        return "\n".join(parts)

    # -------------------------------------------------------------- overview
    def overview(self) -> str:
        meta = self.meta
        cid = self.c["course_id"]
        out = ['<section class="overview" id="_s.overview" aria-labelledby="_s.overview.h">',
               f'<h2 id="_s.overview.h">{self.t("overview")}</h2>']
        facts = [
            ("subject_label", esc(meta["subject"])),
            ("practice_mode", self.t("mode_" + self.mode)),
            ("learner_level", self.t("level_" + meta["learner_level"])),
            ("estimated_time", self.minutes(meta["estimated_minutes"])),
            ("material_policy", self.t("policy_" + meta["material_policy"])),
        ]
        out.append('<dl class="facts">' + "".join(
            f'<div><dt>{self.t(k)}</dt><dd>{v}</dd></div>' for k, v in facts) + "</dl>")

        def part(label_key: str, body: str) -> None:
            out.append(f'<section class="overview-part">\n<h3>{self.t(label_key)}</h3>\n{body}</section>')

        part("scope", self.prose_div(meta["scope_md"], ["metadata", "scope_md"], cid, 3))
        part("prerequisites", self.prose_div(meta["prerequisites_md"], ["metadata", "prerequisites_md"], cid, 3))
        part("required_resources",
             self.prose_div(meta["required_resources_md"], ["metadata", "required_resources_md"], cid, 3))
        part("how_to_study", f'<p>{self.t("how_to_study_cycle")}</p>\n'
             + self.prose_div(meta["how_to_study_md"], ["metadata", "how_to_study_md"], cid, 3))
        cur = meta.get("curriculum")
        if isinstance(cur, dict):
            details = [esc(x) for x in (cur.get("country"), cur.get("program"), cur.get("syllabus_version")) if x]
            body = f'<p class="curriculum-name">{esc(cur["course_name"])}</p>\n'
            if details:
                body += f'<p class="curriculum-details">{self.join(details)}</p>\n'
            body += self.prose_div(cur["alignment_note_md"], ["metadata", "curriculum", "alignment_note_md"], cid, 3)
            body += self.link_list("sources", [self.source_link(s) for s in cur["source_ids"]])
            part("curriculum_alignment", body)
        out.append("</section>")
        return "\n".join(out)

    def prose_div(self, text: str, path: list, oid: str | None, level: int, cls: str = "prose") -> str:
        return f'<div class="{cls}">\n{self.md(text, path, oid, level)}</div>\n'

    def project(self) -> str:
        b = self.brief
        cid = self.c["course_id"]
        out = ['<section class="project" id="_s.project" aria-labelledby="_s.project.h">',
               f'<h2 id="_s.project.h">{self.t("project_brief")}</h2>',
               f'<p class="project-title">{esc(b["title"])}</p>']
        out.append(self.link_list("objectives", [self.objective_link(o) for o in b["objective_ids"]]))

        def part(label_key: str, body: str) -> None:
            out.append(f'<section class="project-part">\n<h3>{self.t(label_key)}</h3>\n{body}</section>')

        part("project_context", self.prose_div(b["context_md"], ["project_brief", "context_md"], cid, 3))
        if b["project_options_md"]:
            opts = "".join(f'<li>{self.prose_div(x, ["project_brief", "project_options_md", i], cid, 3)}</li>'
                           for i, x in enumerate(b["project_options_md"]))
            part("project_options", f'<ol class="project-options">{opts}</ol>\n')
        choose = ""
        if b["selection_template_md"].strip():
            choose = self.prose_div(b["selection_template_md"], ["project_brief", "selection_template_md"], cid, 3)
        # A project the learner already named is not chosen here, so its part is headed "Your project".
        part("project_yours" if b["learner_project_known"] else "project_choose",
             choose + '<div class="project-plan" data-js="project-plan"></div>\n')
        part("project_milestones", self.task_list(b["milestone_task_ids"], place.MILESTONE, None, 4, ("brief",)) + "\n")
        if b["supplemental_task_ids"]:
            part("project_supplemental",
                 self.task_list(b["supplemental_task_ids"], place.SUPPLEMENTAL, None, 4, ("brief",)) + "\n")
        part("project_submission",
             self.prose_div(b["submission_instructions_md"], ["project_brief", "submission_instructions_md"], cid, 3))
        out.append("</section>")
        return "\n".join(out)

    # ---------------------------------------------------------------- module
    def module(self, mi: int) -> str:
        m = self.modules[mi]
        mid = m["id"]
        e = esc(mid)
        area = ("module", mi)
        out = [f'<section class="module" id="{e}" data-module-id="{e}" aria-labelledby="_h.{e}">',
               '<header class="module-header">',
               f'<p class="module-position">{self.t("module_n_of_total", n=mi + 1, total=len(self.modules))}</p>',
               f'<h2 id="_h.{e}">{esc(m["title"])}</h2>',
               self.prose_div(m["summary_md"], ["modules", mi, "summary_md"], mid, 2, "module-summary prose").rstrip("\n")]
        facts = [f'<div><dt>{self.t("estimated_time")}</dt><dd>{self.minutes(m["estimated_minutes"])}</dd></div>']
        if m["prerequisite_module_ids"]:
            facts.append(f'<div><dt>{self.t("prerequisites")}</dt>'
                         f'<dd>{self.join([self.module_link(p) for p in m["prerequisite_module_ids"]])}</dd></div>')
        out.append('<dl class="facts">' + "".join(facts) + "</dl>")
        out.append("</header>")
        if m["recall_task_ids"]:
            out.append(f'<section class="recall" id="_recall.{e}">\n<h3>{self.t("retrieval_heading")}</h3>\n'
                       f'<p class="block-intro">{self.t("retrieval_intro")}</p>\n'
                       + self.task_list(m["recall_task_ids"], place.RECALL, mi, 4, area) + "\n</section>")
        # stage 1
        out.append(self.stage_open(mi, 1, "stage_theory", "stage_theory_intro"))
        for si, section in enumerate(m["theory_sections"]):
            out.append(self.theory_section(mi, si, section))
        out.append("</section>")
        # stage 2
        out.append(self.stage_open(mi, 2, "stage_teach_back", "stage_teach_back_intro"))
        for ti, tb in enumerate(m["teach_back_items"]):
            out.append(self.teach_back(mi, ti, tb))
        out.append("</section>")
        # stage 3
        out.append(self.stage_open(mi, 3, "stage_application", "stage_application_intro"))
        # application tasks that belong to an assessment are shown in that assessment (see placement.py)
        out.append(self.task_list(m["application_task_ids"], place.APPLICATION, mi, 4, area,
                                  skip=place.assessment_task_ids(self.c)))
        for aid in m["assessment_ids"]:
            entry = self.assessments.get(aid)
            if entry and entry[1]["kind"] == "module_exam" and self.pl.module_assessments.get(aid) == mi:
                out.append(self.assessment(entry[0], entry[1], 4, area))
        out.append("</section>")
        out.append(self.module_nav(mi))
        out.append("</section>")
        return "\n".join(x for x in out if x)

    def stage_open(self, mi: int, n: int, name_key: str, intro_key: str) -> str:
        e = esc(self.modules[mi]["id"])
        return (f'<section class="stage stage-{n}" id="_st{n}.{e}" aria-labelledby="_st{n}.{e}.h _h.{e}">\n'
                f'<h3 id="_st{n}.{e}.h"><span class="stage-n">{self.t("stage_n", n=n)}</span> '
                f'<span class="stage-name">{self.t(name_key)}</span></h3>\n'
                f'<p class="stage-intro">{self.t(intro_key)}</p>')

    def module_nav(self, mi: int) -> str:
        links = []
        if mi == 0:
            if self.brief is not None:
                prev = ("_s.project", self.t("project_brief"))
            else:
                prev = ("_s.overview", self.t("overview"))
        else:
            prev = (self.modules[mi - 1]["id"], esc(self.modules[mi - 1]["title"]))
        links.append(f'<li class="nav-prev"><a href="#{esc(prev[0])}">{self.t("previous_module", title=Html(prev[1]))}</a></li>')
        if mi == len(self.modules) - 1:
            nxt = ("_s.final", self.t("final_review"))
        else:
            nxt = (self.modules[mi + 1]["id"], esc(self.modules[mi + 1]["title"]))
        links.append(f'<li class="nav-next"><a href="#{esc(nxt[0])}">{self.t("next_module", title=Html(nxt[1]))}</a></li>')
        label = self.t("module_navigation") + esc(self.sep) + self.t("module_n", n=mi + 1)
        return f'<nav class="module-nav" aria-label="{label}"><ul>{"".join(links)}</ul></nav>'

    # ---------------------------------------------------------- theory section
    def theory_section(self, mi: int, si: int, s: dict) -> str:
        sid = s["id"]
        e = esc(sid)
        base = ["modules", mi, "theory_sections", si]
        out = [f'<section class="theory" id="{e}" data-section-id="{e}">',
               f'<h4 id="_h.{e}">{esc(s["title"])}</h4>',
               self.prose_div(s["body_md"], base + ["body_md"], sid, 4).rstrip("\n")]
        # Figures follow the explanation they illustrate, before the worked examples.
        for aid in s["asset_ids"]:
            out.append(self.figure(aid))
        for i, text in enumerate(s["worked_examples_md"]):
            out.append(f'<div class="callout worked-example">\n<p class="callout-label">{self.t("worked_example")}</p>\n'
                       + self.prose_div(text, base + ["worked_examples_md", i], sid, 4) + "</div>")
        for i, text in enumerate(s["misconceptions_md"]):
            out.append(f'<div class="callout misconception">\n<p class="callout-label">{self.t("common_mistake")}</p>\n'
                       + self.prose_div(text, base + ["misconceptions_md", i], sid, 4) + "</div>")
        # The sources show once, at the end of the section: its figures and checks list none of their own, and a
        # source only they name joins the section's list.
        parts = [s["source_ids"]] + [self.assets[aid][1]["source_ids"] for aid in s["asset_ids"] if aid in self.assets]
        parts += [self.tasks[tid][1]["source_ids"] for tid in s["microcheck_task_ids"]
                  if self.is_home(tid, place.MICROCHECK, mi)]
        sources = list(dict.fromkeys(x for ids in parts for x in ids))
        if s["microcheck_task_ids"]:
            out.append(self.task_list(s["microcheck_task_ids"], place.MICROCHECK, mi, 5, ("module", mi)))
        src = self.link_list("sources", [self.source_link(x) for x in sources], "section-sources")
        if src:
            out.append(src.rstrip("\n"))
        out.append("</section>")
        return "\n".join(out)

    def figure(self, aid: str) -> str:
        entry = self.assets.get(aid)
        if entry is None:
            return ""
        ai, a = entry
        first = aid not in self._figure_done
        self._figure_done.add(aid)
        blob = (self.asset_data or {}).get(aid, b"")
        src = f'data:{a["mime_type"]};base64,{base64.b64encode(blob).decode("ascii")}'
        id_attr = f' id="{esc(aid)}"' if first else ""
        out = [f'<figure class="asset"{id_attr}>',
               f'<img src="{src}" alt="{esc(a["alt_text"])}" data-asset-id="{esc(aid)}" loading="eager" decoding="async">']
        if a["caption_md"].strip():
            out.append("<figcaption>\n" + self.prose_div(a["caption_md"], ["assets", ai, "caption_md"], aid, 5)
                       + "</figcaption>")
        out.append("</figure>")
        return "\n".join(out)

    # -------------------------------------------------------------- teach-back
    def teach_back(self, mi: int, ti: int, tb: dict) -> str:
        tid = tb["id"]
        e = esc(tid)
        base = ["modules", mi, "teach_back_items", ti]
        return "\n".join([
            f'<article class="teach-back" id="{e}" data-teach-back-id="{e}" aria-labelledby="_h.{e}">',
            f'<h4 id="_h.{e}"><span class="tb-n">{self.t("teach_back_n", n=ti + 1)}</span></h4>',
            self.prose_div(tb["prompt_md"], base + ["prompt_md"], tid, 4, "tb-prompt prose").rstrip("\n"),
            self.link_list("related_theory", [self.section_link(s) for s in tb["theory_section_ids"]], "tb-theory").rstrip("\n"),
            "</article>",
        ])

    # ------------------------------------------------------------------- tasks
    def is_home(self, tid: str, kind: str, mi: int | None) -> bool:
        """Whether this occurrence of a task is the one the guide shows in full."""
        home = self.pl.homes.get(tid)
        return (home is not None and home.kind == kind and home.module_index == mi
                and tid not in self._rendered_tasks)

    def task_list(self, ids: list[str], kind: str, mi: int | None, level: int, area: tuple,
                  skip: set[str] | None = None) -> str:
        """Render the tasks of one slot list: the home occurrence as an article, others as links."""
        out = []
        for tid in ids:
            if skip and tid in skip:
                continue
            if self.is_home(tid, kind, mi):
                out.append(self.task(tid, level, area, show_sources=kind != place.MICROCHECK))
            else:
                out.append(f'<p class="task-ref">{self.task_link(tid, area)}</p>')
        return "\n".join(out)

    def task(self, tid: str, level: int, area: tuple, assessment_id: str | None = None,
             show_sources: bool = True) -> str:
        self._rendered_tasks.add(tid)
        ti, task = self.tasks[tid]
        e = esc(tid)
        base = ["tasks", ti]
        kind = task["kind"]
        grading = task["grading"]
        automatic = grading["method"] == "automatic"
        attrs = (f'class="task" id="{e}" data-task-id="{e}" data-task-kind="{esc(kind)}" data-task-role="{esc(task["role"])}"'
                 + (f' data-assessment-id="{esc(assessment_id)}"' if assessment_id else "")
                 + f' data-grading="{"automatic" if automatic else "manual"}" aria-labelledby="_h.{e}"')
        out = [f"<article {attrs}>",
               f'<h{level} id="_h.{e}" class="task-title">{self.task_label(tid)}</h{level}>',
               self.prose_div(task["prompt_md"], base + ["prompt_md"], tid, level, "task-prompt prose").rstrip("\n"),
               self.prose_div(task["response_instructions_md"], base + ["response_instructions_md"], tid, level,
                              "task-instructions prose").rstrip("\n")]
        spec = task["answer_spec"]
        if kind in ("single_choice", "multiple_choice"):
            note = "choose_one" if kind == "single_choice" else "select_all_that_apply"
            opts = "".join(
                f'<li data-option-id="{esc(o["id"])}"><span class="option-label">'
                f'{self.mdi(o["label_md"], base + ["answer_spec", "options", j, "label_md"], tid)}</span></li>'
                for j, o in enumerate(spec["options"]))
            out.append(f'<p class="choice-note">{self.t(note)}</p>')
            out.append(f'<ol class="options-static" data-js="options-static">{opts}</ol>')
        elif kind == "numeric":
            unit = spec.get("unit_label")
            if unit is not None:
                out.append(f'<p class="numeric-note" data-unit="{esc(unit)}">{self.t("unit")}: {esc(unit)}</p>')
        elif kind == "code_submission":
            out.append(f'<div class="exec-env"><p class="label">{self.t("execution_environment")}</p>\n'
                       + self.prose_div(spec["execution_environment_md"], base + ["answer_spec", "execution_environment_md"],
                                        tid, level) + "</div>")
        elif kind == "practical_evidence":
            if spec["observation_fields"]:
                fields = "".join(f'<li data-field="{esc(f)}">{esc(f)}</li>' for f in spec["observation_fields"])
                out.append(f'<div class="observation-fields"><p class="label">{self.t("observations_heading")}</p>'
                           f"<ul>{fields}</ul></div>")
        elif kind == "project_milestone":
            items = "".join(f"<li>{esc(d)}</li>" for d in spec["deliverables"])
            out.append(f'<div class="deliverables"><p class="label">{self.t("deliverables")}</p><ul>{items}</ul></div>')
        out.append(f'<div class="task-controls" data-js="task-controls" data-task-id="{e}"></div>')
        if not automatic:
            out.append(self.rubric(ti, tid, grading["rubric"]["criteria"]))
        for hi, hint in enumerate(task["hints_md"]):
            out.append(f'<details class="reveal" data-reveal-kind="hint" data-owner-id="{e}" data-index="{hi}" '
                       f'data-answer-bearing="">\n<summary>{self.t("show_hint_n", n=hi + 1)}</summary>\n'
                       f'<div class="reveal-body" id="_hint.{e}.{hi}">\n'
                       + self.prose_div(hint, base + ["hints_md", hi], tid, level) + "</div>\n</details>")
        key = self.answer_key(task, base) if automatic else ""
        out.append(f'<details class="reveal" data-reveal-kind="solution" data-owner-id="{e}" data-answer-bearing="">\n'
                   f'<summary>{self.t("show_solution")}</summary>\n<div class="reveal-body" id="_sol.{e}">\n{key}'
                   + self.prose_div(task["solution_md"], base + ["solution_md"], tid, level) + "</div>\n</details>")
        related = self.link_list("related_theory", [self.section_link(s) for s in task["theory_section_ids"]])
        if show_sources:
            related += self.link_list("sources", [self.source_link(s) for s in task["source_ids"]])
        if related:
            out.append(related.rstrip("\n"))
        out.append("</article>")
        return "\n".join(out)

    def rubric(self, ti: int, tid: str, criteria: list[dict]) -> str:
        head = (f'<thead><tr><th scope="col">{self.t("rubric_criterion")}</th><th scope="col">{self.t("level_needs_work")}</th>'
                f'<th scope="col">{self.t("level_meets_goal")}</th><th scope="col">{self.t("level_extends_goal")}</th></tr></thead>')
        rows = []
        for ci, c in enumerate(criteria):
            base = ["tasks", ti, "grading", "rubric", "criteria", ci]
            cells = [self.mdi(c[k], base + [k], c["id"]) for k in ("description", "needs_work", "meets_goal", "extends_goal")]
            rows.append(f'<tr data-criterion-id="{esc(c["id"])}" id="{esc(c["id"])}"><th scope="row">{cells[0]}</th>'
                        f"<td>{cells[1]}</td><td>{cells[2]}</td><td>{cells[3]}</td></tr>")
        # The region is named after its task, with the module for a task placed in a module, so a
        # list of regions does not hold a row of identical "Rubric" entries.
        title = self.task_label(tid)
        home_area = self.area_of(self.pl.homes.get(tid))
        if home_area[0] == "module":
            title += f" ({self.area_name(home_area)})"
        # The rubric starts closed, so the learner answers before reading it, and the app
        # hides it with the hints and solution while a timed attempt runs. Opening it is not recorded as support.
        e = esc(tid)
        return (f'<details class="reveal" data-reveal-kind="rubric" data-owner-id="{e}" data-answer-bearing="">\n'
                f'<summary>{self.t("show_rubric")}</summary>\n'
                f'<div class="reveal-body rubric" data-js="rubric" id="_rub.{e}"><p class="label">{self.t("rubric")}</p>'
                f'<div class="table-wrap" tabindex="0" role="region" aria-label="{self.t("rubric_region", title=Html(title))}">'
                f'<table>{head}<tbody>{"".join(rows)}</tbody></table></div></div>\n</details>')

    def answer_key(self, task: dict, base: list) -> str:
        rule = task["grading"]["rule"]
        tid = task["id"]
        options = {o["id"]: (j, o) for j, o in enumerate(task["answer_spec"].get("options", []))}

        def option_html(oid: str) -> str:
            j, o = options[oid]
            return self.mdi(o["label_md"], base + ["answer_spec", "options", j, "label_md"], tid)

        if rule["type"] == "single_choice":
            text = self.t("correct_answer", answer=Html(option_html(rule["correct_option_id"])))
        elif rule["type"] == "multiple_choice":
            ordered = [o for o in options if o in set(rule["correct_option_ids"])]
            text = self.t("correct_answers", answers=Html(self.join([option_html(o) for o in ordered])))
        else:
            unit = task["answer_spec"].get("unit_label")
            suffix = f" {unit}" if unit else ""
            expected = rule["expected"]
            text = self.t("expected_value", value=format_number(expected, self.dec) + suffix)
            tol = max(rule["absolute_tolerance"], rule["relative_tolerance"] * abs(expected))
            if tol > 0:
                low = format_number(expected - tol, self.dec) + suffix
                high = format_number(expected + tol, self.dec) + suffix
                text += "<br>" + self.t("accepted_range", low=low, high=high)
        return f'<p class="answer-key">{text}</p>\n'

    # -------------------------------------------------------------- assessment
    def assessment_name(self, a: dict) -> str:
        return f'{self.t(a["kind"])}: {esc(a["title"])}'

    def assessment(self, ai: int, a: dict, level: int, area: tuple) -> str:
        aid = a["id"]
        e = esc(aid)
        base = ["assessments", ai]
        total = len(a["task_ids"])
        auto = sum(1 for t in a["task_ids"] if self.tasks[t][1]["grading"]["method"] == "automatic")
        scope = self.join([self.module_link(m) for m in a["module_ids"]])
        out = [f'<section class="assessment" id="{e}" data-assessment-id="{e}" data-assessment-kind="{esc(a["kind"])}" '
               f'data-default-duration="{a["default_duration_minutes"]}" aria-labelledby="_h.{e}">',
               f'<h{level} id="_h.{e}">{self.assessment_name(a)}</h{level}>',
               '<dl class="facts">'
               f'<div><dt>{self.t("assessment_scope")}</dt><dd>{scope}</dd></div>'
               f'<div><dt>{self.t("allowed_aids")}</dt><dd>'
               + self.prose_div(a["allowed_aids_md"], base + ["allowed_aids_md"], aid, level).rstrip("\n") + "</dd></div>"
               f'<div><dt>{self.t("grading_approach")}</dt><dd>{self.t("grading_approach_text")}</dd></div></dl>',
               f'<p class="question-count">{self.t("question_count", total=total, auto=auto, manual=total - auto)}</p>',
               f'<p class="default-duration">{self.t("default_duration", n=a["default_duration_minutes"])}</p>',
               self.prose_div(a["instructions_md"], base + ["instructions_md"], aid, level,
                              "assessment-instructions prose").rstrip("\n"),
               f'<p class="exam-practice-note">{self.t("exam_practice_note")}</p>',
               f'<div class="assessment-controls" data-js="assessment-controls" data-assessment-id="{e}"></div>',
               f'<div class="assessment-tasks" data-js="assessment-tasks" data-assessment-id="{e}">']
        for tid in a["task_ids"]:
            home = self.pl.homes.get(tid)
            if home is not None and home.kind == place.ASSESSMENT and home.container_id == aid \
                    and tid not in self._rendered_tasks:
                out.append(self.task(tid, level + 1, area, assessment_id=aid))
            else:
                out.append(f'<p class="task-ref">{self.task_link(tid, area)}</p>')
        out.append("</div>")
        out.append(f'<div class="assessment-results" data-js="assessment-results" data-assessment-id="{e}"></div>')
        out.append("</section>")
        return "\n".join(out)

    # ------------------------------------------------------------ final review
    def final_review(self) -> str:
        area = ("final",)
        out = ['<section class="final" id="_s.final" aria-labelledby="_s.final.h">',
               f'<h2 id="_s.final.h">{self.t("final_review")}</h2>']
        for aid in self.pl.final_assessments:
            ai, a = self.assessments[aid]
            out.append(self.assessment(ai, a, 3, area))
        if self.brief is not None:
            out.append(self.coverage())
        out.append(f'<section class="progress" id="_s.progress">\n<h3>{self.t("progress_heading")}</h3>\n'
                   f'<p class="progress-note">{self.t("progress_not_mastery")}</p>\n'
                   '<div class="progress-summary" data-js="progress-summary"></div>\n</section>')
        out.append("</section>")
        return "\n".join(out)

    def coverage(self) -> str:
        b = self.brief
        mil = {t: self.tasks[t][1] for t in b["milestone_task_ids"] if t in self.tasks}
        sup = {t: self.tasks[t][1] for t in b["supplemental_task_ids"] if t in self.tasks}
        rows = []
        for o in self.c["objectives"]:
            oid = o["id"]
            m_links = [self.task_link(t) for t, task in mil.items() if oid in task["objective_ids"]]
            s_links = [self.task_link(t) for t, task in sup.items() if oid in task["objective_ids"]]
            none = f'<span class="coverage-none">{self.t("coverage_none")}</span>'
            rows.append(f'<tr data-objective-id="{esc(oid)}"><th scope="row">{self.objective_link(oid)}</th>'
                        f'<td>{self.join(m_links) if m_links else none}</td><td>{self.join(s_links) if s_links else none}</td></tr>')
        label = self.t("coverage_checklist")
        return (f'<section class="coverage" id="_s.coverage">\n<h3>{label}</h3>\n<p class="block-intro">{self.t("coverage_intro")}</p>\n'
                f'<div class="table-wrap" tabindex="0" role="region" aria-label="{label}"><table>'
                f'<thead><tr><th scope="col">{self.t("coverage_objective")}</th><th scope="col">{self.t("project_milestones")}</th>'
                f'<th scope="col">{self.t("project_supplemental")}</th></tr></thead><tbody>{"".join(rows)}</tbody></table></div>\n'
                "</section>")

    # ----------------------------------------------------------------- sources
    def sources_section(self) -> str:
        out = ['<section class="sources" id="_s.sources" aria-labelledby="_s.sources.h">',
               f'<h2 id="_s.sources.h">{self.t("sources")}</h2>']
        if not self.c["sources"]:
            out.append(f'<p class="no-sources">{self.t("no_sources")}</p>')
        else:
            items = []
            for s in self.c["sources"]:
                e = esc(s["id"])
                status_key = {"consulted": "source_status_consulted", "provided": "source_status_provided",
                              "optional_unverified": "source_status_optional"}[s["status"]]
                if s.get("url"):
                    title = (f'<a href="{esc(s["url"])}" class="ext" target="_blank" rel="noopener noreferrer">{esc(s["title"])}</a> '
                             f'<span class="ext-note">({self.t("online_resource")})</span>')
                else:
                    title = f'<span class="source-name">{esc(s["title"])}</span>'
                facts = [f'<li class="source-status">{self.t(status_key)}</li>']
                if s.get("publisher_or_author"):
                    facts.append(f'<li class="source-author">{esc(s["publisher_or_author"])}</li>')
                for field, key, param in (("file_name", "source_file", "name"), ("locator", "source_locator", "locator"),
                                          ("version", "source_version", "version"),
                                          ("published_or_updated", "source_published", "date"),
                                          ("accessed_on", "source_accessed", "date")):
                    if s.get(field):
                        facts.append(f'<li class="source-{field.replace("_", "-")}">{self.t(key, **{param: s[field]})}</li>')
                items.append(f'<li class="source" id="{e}" data-source-id="{e}" data-source-status="{esc(s["status"])}">\n'
                             f'<p class="source-title">{title}</p>\n<ul class="source-facts">{"".join(facts)}</ul>\n'
                             f'<p class="source-note">{esc(s["use_note"])}</p>\n</li>')
            # The list starts closed; the program opens it for a link to a source and for printing.
            out.append(f'<details class="sources-details" data-js="sources-details">\n'
                       f'<summary>{self.t("sources_list", n=len(items))}</summary>\n'
                       '<ol class="source-list">\n' + "\n".join(items) + "\n</ol>\n</details>")
        out.append("</section>")
        return "\n".join(out)

    # ---------------------------------------------------------------- feedback
    def feedback_section(self) -> str:
        return "\n".join([
            '<section class="feedback" id="_s.feedback" aria-labelledby="_s.feedback.h">',
            f'<h2 id="_s.feedback.h">{self.t("saving_feedback_print")}</h2>',
            f'<section class="saving" id="_s.saving">\n<h3>{self.t("storage_status")}</h3>',
            '<div class="storage-panel" data-js="storage-panel"></div>',
            '<div class="backup-panel" data-js="backup-panel"></div>',
            "</section>",
            f'<section class="report" id="_s.report">\n<h3>{self.t("report_heading")}</h3>',
            '<div class="report-panel" data-js="report-panel"></div>',
            "</section>",
            f'<section class="print" id="_s.print">\n<h3>{self.t("print_heading")}</h3>',
            '<div class="print-panel" data-js="print-panel"></div>',
            "</section>",
            "</section>",
        ])


def render(course: dict, asset_data: dict[str, bytes] | None, issues: list[Issue]) -> dict[str, str]:
    """Render header, toc and content. Markdown problems are appended to ``issues``."""
    r = Renderer(course, asset_data=asset_data, issues=issues)
    content = r.content()  # content first so figure anchors and task homes are resolved in reading order
    return {"header": r.header(), "toc": r.toc(), "content": content}
