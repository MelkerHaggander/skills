"""Rendered page structure: heading outline, one home per task, labels and links."""
from __future__ import annotations

import json
import re
import subprocess
import sys
from html.parser import HTMLParser

import pytest

from conftest import FIXTURES, load_fixture
from studykit.pipeline import build


class Outline(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.headings: list[tuple[int, str | None, str, str]] = []  # (level, id, class, text)
        self._current: list | None = None
        self.tags: dict[str, int] = {}

    def handle_starttag(self, tag, attrs):
        self.tags[tag] = self.tags.get(tag, 0) + 1
        if re.fullmatch(r"h[1-6]", tag):
            a = dict(attrs)
            self._current = [int(tag[1]), a.get("id"), a.get("class") or "", ""]

    def handle_endtag(self, tag):
        if self._current is not None and tag == f"h{self._current[0]}":
            self.headings.append(tuple(self._current))
            self._current = None

    def handle_data(self, data):
        if self._current is not None:
            self._current[3] += data


def outline(html: str) -> Outline:
    o = Outline()
    o.feed(html)
    o.close()
    return o


EXPECTED_LABELS = {
    "exam-en": {
        # module 1: checks, exercises and module exam questions are numbered within the module
        "task-ohm-mc1": "Check 1", "task-power-mc": "Check 2", "task-measure-mc": "Check 3",
        "task-ohm-app1": "Exercise 1", "task-measure-app": "Exercise 2",
        "task-ohm-exam1": "Question 1", "task-ohm-exam2": "Question 2",
        # module 2 starts again at 1, except for review tasks, which have one sequence in the guide
        "task-recall-ohm": "Review task 1", "task-series-mc": "Check 1", "task-parallel-mc": "Check 2",
        "task-series-app": "Exercise 1", "task-code-app": "Exercise 2", "task-design-app": "Exercise 3",
        "task-net-exam1": "Question 1", "task-net-exam2": "Question 2",
        # final review: the final exam has its own question numbers
        "task-final-1": "Question 1", "task-final-2": "Question 2",
    },
    "project-en": {
        "task-ms-plan": "Milestone 1", "task-ms-calc": "Milestone 2", "task-ms-report": "Milestone 3",
        "task-sup-power": "Project task 1", "task-sup-measure": "Project task 2",
        "task-ohm-mc": "Check 1", "task-power-mc": "Check 2", "task-ohm-app": "Exercise 1",
        "task-power-app": "Exercise 2",
        "task-led-recall": "Review task 1", "task-led-mc": "Check 1", "task-led-app": "Exercise 1",
    },
    "slice-sv": {
        "task-kontroll-strom": "Kontroll 1", "task-kontroll-prefix": "Kontroll 2", "task-ovning-val": "Övning 1",
        "task-ovning-forklara": "Övning 2",
    },
}


@pytest.mark.parametrize("name", sorted(EXPECTED_LABELS))
def test_heading_levels_never_skip(name, built):
    o = outline(built[name].read_text(encoding="utf-8"))
    levels = [h[0] for h in o.headings]
    assert levels[0] == 1 and levels.count(1) == 1
    jumps = [(o.headings[i - 1][:2], o.headings[i][:2]) for i in range(1, len(levels)) if levels[i] > levels[i - 1] + 1]
    assert jumps == []
    assert all(h[3].strip() for h in o.headings), "every heading has text"


@pytest.mark.parametrize("name", sorted(EXPECTED_LABELS))
def test_every_task_is_rendered_once_with_its_label(name, built):
    html = built[name].read_text(encoding="utf-8")
    course = load_fixture(name)
    for task in course["tasks"]:
        assert len(re.findall(rf'<article class="task" id="{re.escape(task["id"])}"', html)) == 1, task["id"]
    labels = {h[1][3:]: h[3].strip() for h in outline(html).headings if "task-title" in h[2].split()}
    assert labels == EXPECTED_LABELS[name]


@pytest.mark.parametrize("name", sorted(EXPECTED_LABELS))
def test_page_language_and_landmarks(name, built):
    html = built[name].read_text(encoding="utf-8")
    language = load_fixture(name)["metadata"]["language"]
    assert html.startswith(f'<!DOCTYPE html>\n<html lang="{language}" dir="ltr">')
    o = outline(html)
    assert o.tags.get("main") == 1
    assert o.tags.get("h1") == 1


def test_every_object_has_its_anchor(built):
    html = built["exam-en"].read_text(encoding="utf-8")
    course = load_fixture("exam-en")
    # Objectives are not shown in the guide, so they have no anchor.
    ids = [o["id"] for key in ("sources", "modules", "assessments") for o in course[key]]
    ids += [s["id"] for m in course["modules"] for s in m["theory_sections"]]
    ids += [t["id"] for m in course["modules"] for t in m["teach_back_items"]]
    for ident in ids:
        assert html.count(f' id="{ident}"') == 1, ident
    for objective in course["objectives"]:
        assert f' id="{objective["id"]}"' not in html, objective["id"]


def element_html(html: str, element_id: str, tag: str = "section") -> str:
    """The outer HTML of the <tag id="element_id"> element, following nested elements of the same tag."""
    start = html.index(f'<{tag} ', html.index(f'id="{element_id}"') - 200)
    while f'id="{element_id}"' not in html[start:html.index(">", start)]:
        start = html.index(f"<{tag} ", start + 1)
    depth = 0
    pattern = re.compile(rf"<{tag}[\s>]|</{tag}>")
    for m in pattern.finditer(html, start):
        depth += -1 if m.group(0).startswith("</") else 1
        if depth == 0:
            return html[start:m.end()]
    raise AssertionError(f"unclosed <{tag}> {element_id}")


def test_milestones_live_in_their_module_application_stage(built):
    """A linked milestone's home is its module's application stage; the brief links to it as "Milestone n"."""
    html = built["project-en"].read_text(encoding="utf-8")
    course = load_fixture("project-en")
    brief = element_html(html, "_s.project")
    for n, tid in enumerate(course["project_brief"]["milestone_task_ids"], 1):
        module_id = next(t for t in course["tasks"] if t["id"] == tid)["module_id"]
        module_n = [m["id"] for m in course["modules"]].index(module_id) + 1
        stage = element_html(html, f"_st3.{module_id}")
        assert f'<article class="task" id="{tid}" data-task-id="{tid}" data-task-kind="project_milestone"' in stage
        assert f'<h4 id="_h.{tid}" class="task-title">Milestone {n}</h4>' in stage
        assert f'<article class="task" id="{tid}"' not in brief
        assert (f'<p class="task-ref"><a href="#{tid}">Milestone {n}</a> '
                f'<span class="link-context">(Module {module_n})</span></p>') in brief
    # supplemental tasks that no module lists keep their home in the brief
    for tid in course["project_brief"]["supplemental_task_ids"]:
        assert f'<article class="task" id="{tid}"' in brief
    # milestones do not take an exercise number: the module's only exercise is still "Exercise 1"
    stage = element_html(html, "_st3.mod-led")
    assert '<h4 id="_h.task-led-app" class="task-title">Exercise 1</h4>' in stage
    assert stage.index('id="task-led-app"') < stage.index('id="task-ms-plan"') < stage.index('id="task-ms-calc"') \
        < stage.index('id="task-ms-report"')


def test_milestone_heading_is_unchanged_when_the_milestone_is_not_linked(tmp_path):
    """Without that link the milestone's home is the brief (warning only), still labelled "Milestone n"."""
    from conftest import ASSETS, write_course
    from studykit.pipeline import build

    course = load_fixture("project-en")
    next(m for m in course["modules"] if m["id"] == "mod-led")["application_task_ids"].remove("task-ms-calc")
    result = build(str(write_course(tmp_path, course)), str(tmp_path / "out.html"), str(ASSETS))
    assert result.errors == []
    assert {i.code for i in result.issues} == {"semantic.milestone_not_linked"}
    html = (tmp_path / "out.html").read_text(encoding="utf-8")
    brief = element_html(html, "_s.project")
    assert '<h4 id="_h.task-ms-calc" class="task-title">Milestone 2</h4>' in brief
    assert '<p class="task-ref"><a href="#task-ms-plan">Milestone 1</a>' in brief


@pytest.mark.parametrize("name", ["slice-sv", "exam-en", "project-en"])
def test_choice_tasks_say_how_many_options_to_choose(built, name):
    """A multiple-choice task tells the learner to select all that apply, a single-choice task to choose one. The
    renderer adds the course's own label, so no course text can omit it."""
    from studykit.markdown import esc

    html = built[name].read_text(encoding="utf-8")
    course = load_fixture(name)
    kinds = set()
    for task in course["tasks"]:
        if task["kind"] not in ("single_choice", "multiple_choice"):
            continue
        article = element_html(html, task["id"], "article")
        key = "select_all_that_apply" if task["kind"] == "multiple_choice" else "choose_one"
        other = "choose_one" if key == "select_all_that_apply" else "select_all_that_apply"
        assert f'<p class="choice-note">{esc(course["ui_labels"][key])}</p>' in article, task["id"]
        assert f'<p class="choice-note">{esc(course["ui_labels"][other])}</p>' not in article, task["id"]
        assert article.index('class="choice-note"') < article.index('class="options-static"')
        kinds.add(task["kind"])
    assert "single_choice" in kinds
    if name == "exam-en":
        assert "multiple_choice" in kinds


def test_sources_render_portable_links_file_names_and_locators(built):
    """Sources are rendered as portable links, file names and locators."""
    from studykit.markdown import esc

    html = built["exam-en"].read_text(encoding="utf-8")
    course = load_fixture("exam-en")
    kinds = set()
    for source in course["sources"]:
        item = element_html(html, source["id"], "li")
        if source["url"]:
            assert (f'<a href="{esc(source["url"])}" class="ext" target="_blank" rel="noopener noreferrer">'
                    f'{esc(source["title"])}</a>') in item
        else:
            assert f'<span class="source-name">{esc(source["title"])}</span>' in item
        if source["file_name"]:
            assert 'class="source-file-name"' in item and esc(source["file_name"]) in item
        if source["locator"]:
            assert 'class="source-locator"' in item and esc(source["locator"]) in item
        assert f'data-source-status="{source["status"]}"' in item
        kinds.add(source["kind"])
    assert kinds == {"web", "provided_file", "provided_text"}


@pytest.mark.parametrize("same_author", [False, True])
def test_sources_with_the_same_title_are_told_apart(tmp_path, same_author):
    """Two sources may share a title (two sites, or one Source per page of a document). Each
    source link then names the author after the title, or the locator when the author does not tell them apart,
    so a line of source links never shows one text for two sources. Other source links keep the bare title."""
    from conftest import ASSETS, write_course
    from studykit.markdown import esc
    from studykit.pipeline import build

    course = load_fixture("exam-en")
    sources = {s["id"]: s for s in course["sources"]}
    ohm, series = sources["src-openstax-ohm"], sources["src-openstax-series"]
    series["title"] = ohm["title"]
    if not same_author:
        series["publisher_or_author"] = "Another publisher"
    section = next(s for m in course["modules"] for s in m["theory_sections"] if s["id"] == "th-ohm")
    section["source_ids"] = ["src-openstax-ohm", "src-openstax-series", "src-nist-si"]
    out = tmp_path / "out.html"
    result = build(str(write_course(tmp_path, course)), str(out), str(ASSETS))
    assert result.errors == []
    page = out.read_text(encoding="utf-8")
    key = "locator" if same_author else "publisher_or_author"
    links = re.findall(r'<a href="#([^"]+)">([^<]*(?:<span class="link-context">[^<]*</span>)?)</a>',
                       element_html(page, "th-ohm"))
    texts = dict(links)
    for source in (ohm, series):
        assert texts[source["id"]] == (f'{esc(source["title"])} <span class="link-context">'
                                       f'({esc(source[key])})</span>'), texts
    assert texts["src-nist-si"] == esc(sources["src-nist-si"]["title"])
    assert texts["src-openstax-ohm"] != texts["src-openstax-series"]


@pytest.mark.parametrize("name", ["slice-sv", "exam-en", "project-en"])
def test_teach_back_points_link_their_theory_and_hints_and_solutions_start_closed(built, name):
    """A teach-back point shows its prompt and links to its theory sections, nothing else. Hints and solutions
    start closed."""
    html = built[name].read_text(encoding="utf-8")
    course = load_fixture(name)
    for module in course["modules"]:
        for tb in module["teach_back_items"]:
            article = element_html(html, tb["id"], "article")
            assert 'data-reveal-kind="checklist"' not in article and "<textarea" not in article
            assert article.index('class="tb-prompt prose"') < article.index('class="tb-theory')
            for sid in tb["theory_section_ids"]:
                assert f'href="#{sid}"' in article, (tb["id"], sid)
    assert re.search(r"<details[^>]*\sopen[\s>=]", html) is None
    for task in course["tasks"]:
        article = element_html(html, task["id"], "article")
        assert article.count('data-reveal-kind="solution"') == 1
        assert article.count('data-reveal-kind="hint"') == len(task["hints_md"])


@pytest.mark.parametrize("name", ["slice-sv", "exam-en", "project-en"])
def test_numeric_tasks_show_the_unit_apart_from_the_answer(built, name):
    """The number is entered separately from the displayed unit. The static guide shows the unit
    in its own note after the instructions, before the controls where the runtime puts the text input."""
    from studykit.markdown import esc

    html = built[name].read_text(encoding="utf-8")
    course = load_fixture(name)
    label = esc(course["ui_labels"]["unit"])
    numeric = [t for t in course["tasks"] if t["kind"] == "numeric"]
    assert numeric
    for task in numeric:
        article = element_html(html, task["id"], "article")
        unit = esc(task["answer_spec"]["unit_label"])
        assert article.count('class="numeric-note"') == 1, task["id"]
        assert f'<p class="numeric-note" data-unit="{unit}">{label}: {unit}</p>' in article, task["id"]
        assert (article.index('class="task-instructions') < article.index('class="numeric-note"')
                < article.index('data-js="task-controls"')), task["id"]


@pytest.mark.parametrize("name", ["slice-sv", "exam-en", "project-en"])
def test_manual_tasks_show_their_rubric_and_automatic_tasks_none(built, name):
    """Open, code, physical and project tasks have a rubric with one row per criterion and its three levels;
    automatic tasks have none. The rubric is closed and comes after the answer controls, so the learner answers
    before reading it."""
    from studykit.markdown import esc

    html = built[name].read_text(encoding="utf-8")
    course = load_fixture(name)
    labels = course["ui_labels"]
    manual = 0
    names = []
    for task in course["tasks"]:
        article = element_html(html, task["id"], "article")
        if task["grading"]["method"] == "automatic":
            assert 'data-js="rubric"' not in article and 'data-reveal-kind="rubric"' not in article, task["id"]
            continue
        manual += 1
        reveal = (f'<details class="reveal" data-reveal-kind="rubric" data-owner-id="{task["id"]}" '
                  f'data-answer-bearing="">\n<summary>{esc(labels["show_rubric"])}</summary>\n'
                  f'<div class="reveal-body rubric" data-js="rubric" id="_rub.{task["id"]}">')
        assert article.count(reveal) == 1 and article.count('data-js="rubric"') == 1, task["id"]
        assert article.index('data-js="task-controls"') < article.index(reveal), task["id"]
        rubric = article[article.index(reveal):]
        criteria = task["grading"]["rubric"]["criteria"]
        assert rubric.count("<tr data-criterion-id=") == len(criteria), task["id"]
        for c in criteria:
            row = rubric[rubric.index(f'<tr data-criterion-id="{c["id"]}" id="{c["id"]}">'):]
            row = row[:row.index("</tr>")]
            assert row.count("<td>") == 3 and '<th scope="row">' in row, (task["id"], c["id"])
        # the rubric region is named after its task, with the module of a task placed in one
        title = re.search(r'class="task-title">([^<]+)</h', article).group(1)
        homes = [i for i, m in enumerate(course["modules"])
                 if f'<article class="task" id="{task["id"]}"' in element_html(html, m["id"])]
        if homes:
            title += " (" + esc(labels["module_n"].replace("{n}", str(homes[0] + 1))) + ")"
        assert f'aria-label="{esc(labels["rubric_region"]).replace("{title}", title)}"' in rubric, task["id"]
        names.append(title)
    assert len(names) == len(set(names)), "every rubric region has its own name"
    assert manual == len(names)
    assert manual


@pytest.mark.parametrize("known", [False, True])
def test_project_part_heading_depends_on_whether_the_project_is_known(tmp_path, known):
    """A project the learner named is not chosen in the guide, so that part is headed "Your project"."""
    from conftest import ASSETS, write_course
    from studykit.pipeline import build

    course = load_fixture("project-en")
    course["project_brief"]["learner_project_known"] = known
    result = build(str(write_course(tmp_path, course)), str(tmp_path / "out.html"), str(ASSETS))
    assert result.errors == []
    brief = element_html((tmp_path / "out.html").read_text(encoding="utf-8"), "_s.project")
    heads = [text for level, _, _, text in outline(brief).headings if level == 3]
    labels = course["ui_labels"]
    assert (labels["project_yours"] in heads) is known
    assert (labels["project_choose"] in heads) is not known
    assert brief.count('data-js="project-plan"') == 1


def test_numeric_task_without_a_unit_has_no_unit_note(tmp_path):
    from conftest import ASSETS, write_course
    from studykit.pipeline import build

    course = load_fixture("slice-sv")
    task = next(t for t in course["tasks"] if t["kind"] == "numeric")
    task["answer_spec"]["unit_label"] = None
    result = build(str(write_course(tmp_path, course)), str(tmp_path / "out.html"), str(ASSETS))
    assert result.errors == []
    article = element_html((tmp_path / "out.html").read_text(encoding="utf-8"), task["id"], "article")
    assert 'class="numeric-note"' not in article and 'data-js="task-controls"' in article


def test_review_task_labels_form_one_sequence_in_the_guide(tmp_path):
    """The recall tasks of all modules share the label "Review task n" and one sequence in document order, so no two
    tasks of a guide have the same "Review task n"."""
    path, out = tmp_path / "three.json", tmp_path / "three.html"
    proc = subprocess.run([sys.executable, "-I", str(FIXTURES / "large_course.py"), str(path),
                           "--modules", "3", "--sections", "1", "--applications", "2"],
                          capture_output=True, text=True, timeout=120)
    assert proc.returncode == 0, proc.stderr
    course = json.loads(path.read_text(encoding="utf-8"))
    recall = [tid for m in course["modules"] for tid in m["recall_task_ids"]]
    assert len(recall) == 2, "recall tasks in two modules"
    assert build(str(path), str(out), None).errors == []
    review = course["ui_labels"]["task_review"]
    heads = [(h[1][3:], h[3].strip()) for h in outline(out.read_text(encoding="utf-8")).headings
             if "task-title" in h[2].split()]
    assert [h for h in heads if h[0] in recall] == [(tid, review.replace("{n}", str(n)))
                                                    for n, tid in enumerate(recall, 1)]


@pytest.mark.parametrize("name", ["exam-en", "project-en"])
def test_figures_follow_the_section_text(built, name):
    """A section's figures follow its body text, before its worked examples, misconceptions
    and microchecks, so a figure stays next to the explanation it illustrates."""
    html = built[name].read_text(encoding="utf-8")
    course = load_fixture(name)
    checked = 0
    for module in course["modules"]:
        for section in module["theory_sections"]:
            if not section["asset_ids"]:
                continue
            part = element_html(html, section["id"])
            body = part.index('<div class="prose">')
            figures = [part.index(f'data-asset-id="{aid}"') for aid in section["asset_ids"]]
            later = [part.find(marker) for marker in ('class="callout worked-example"', 'class="callout misconception"',
                                                       '<article class="task"')]
            assert all(body < f for f in figures), section["id"]
            assert all(f < x for f in figures for x in later if x != -1), section["id"]
            checked += 1 if section["worked_examples_md"] else 0
    assert checked or name == "project-en"
