"""Markdown rendering, and Markdown typed into plain-text fields."""
from __future__ import annotations

import json
import re

import pytest

from conftest import ASSETS, EPOCH, REPO, error_codes, find, load_fixture, check, run_cli, write_course
from studykit import package
from studykit.markdown import Prose
from studykit.semantic import plain_text_markdown, validate as semantic_validate

ANCHORS = {"th-ohm", "obj-ohm", "_s.sources"}
LABELS = {"online_resource": "online resource, opens in a new tab", "region_code": "Code", "region_table": "Table {n}"}
LABELS_SV = {"online_resource": "resurs på nätet, öppnas i en ny flik", "region_code": "Kod", "region_table": "Tabell {n}"}


def render(text, level=4, anchors=ANCHORS, labels=LABELS):
    issues = []
    prose = Prose(anchors, labels, issues)
    return prose.block(text, path=["x"], object_id="obj", level=level), issues


def test_table_with_alignment_header_scope_and_scroll_region():
    html, issues = render("| A | B | C |\n|:--|:-:|--:|\n| 1 | 2 | 3 |\n")
    assert issues == []
    assert '<div class="table-wrap" tabindex="0" role="region" aria-label="Table 1"><table>' in html
    assert '<th scope="col" class="align-left">A</th>' in html
    assert '<th scope="col" class="align-center">B</th>' in html
    assert '<td class="align-right">3</td>' in html
    assert "style=" not in html
    assert "<thead>" in html and "<tbody>" in html


def test_nested_lists():
    html, _ = render("1. one\n   - a\n   - b\n2. two\n")
    assert re.search(r"<ol>\s*<li>one\s*<ul>\s*<li>a</li>\s*<li>b</li>\s*</ul>\s*</li>\s*<li>two</li>\s*</ol>", html)


def test_fenced_code_is_escaped_and_labelled():
    src = '```python\nprint("</script><b>x</b>")  # a < b & c\n```\n'
    html, issues = render(src)
    assert issues == []
    assert '<div class="code-wrap" tabindex="0" role="region" aria-label="Code: python"><pre>' \
           '<code class="language-python">' in html
    assert "&lt;/script&gt;&lt;b&gt;x&lt;/b&gt;" in html
    assert "a &lt; b &amp; c" in html
    assert "</script>" not in html and "<b>" not in html


def test_code_language_is_sanitized():
    html, _ = render('```"><img src=x onerror=alert(1)>\ncode\n```\n')
    assert html.startswith('<div class="code-wrap" tabindex="0" role="region" aria-label="Code: img"><pre>'
                           '<code class="language-img">code')
    assert "<img" not in html and "onerror" not in html


def test_quotes_in_link_targets_cannot_break_the_attribute():
    html, issues = render('[x](https://example.com/a"onmouseover="x)')
    assert issues == []
    assert 'href="https://example.com/a%22onmouseover=%22x"' in html


def test_indented_code_block_gets_generic_label():
    html, _ = render("    x = 1 < 2\n")
    assert 'aria-label="Code"><pre><code>x = 1 &lt; 2' in html


def test_fence_without_language_gets_the_plain_code_label():
    html, _ = render("```\nx = 1\n```\n")
    assert html.startswith('<div class="code-wrap" tabindex="0" role="region" aria-label="Code"><pre><code>x = 1')
    html, _ = render("```{}\nx = 1\n```\n")  # nothing usable survives the language filter
    assert 'aria-label="Code"><pre><code>x = 1' in html


def test_region_labels_come_from_the_course_labels_d034():
    src = "```js\nlet a = 1;\n```\n\n| A |\n|---|\n| 1 |\n\n    indented\n"
    html, issues = render(src, labels=LABELS_SV)
    assert issues == []
    assert 'aria-label="Kod: js"' in html
    assert 'aria-label="Tabell 1"><table>' in html
    assert 'aria-label="Kod"><pre><code>indented' in html
    assert "Code" not in html and "Table" not in html and 'aria-label="table"' not in html


def test_region_labels_are_escaped():
    labels = dict(LABELS, region_code='Code "x" <b>', region_table="T&T {n}")
    html, _ = render("```py\n1\n```\n\n| A |\n|---|\n| 1 |\n", labels=labels)
    assert 'aria-label="Code &quot;x&quot; &lt;b&gt;: py"' in html
    assert 'aria-label="T&amp;T 1"><table>' in html


def test_tables_are_numbered_in_page_order():
    # Every table region has its own name ("Table 1", "Table 2"), counted across all prose of the
    # guide in rendering order, so a list of regions says which table is which.
    issues = []
    prose = Prose(ANCHORS, LABELS, issues)
    first = prose.block("| A |\n|---|\n| 1 |\n\n| B |\n|---|\n| 2 |\n", path=["x"], object_id=None, level=4)
    second = prose.block("| C |\n|---|\n| 3 |\n", path=["y"], object_id=None, level=4)
    assert issues == []
    assert re.findall(r'aria-label="(Table \d+)"><table>', first) == ["Table 1", "Table 2"]
    assert re.findall(r'aria-label="(Table \d+)"><table>', second) == ["Table 3"]


def test_inline_code_and_symbols_are_escaped():
    html, _ = render("Use `a < b && c > d` and R & L; 5 < 6. Ω λ °C")
    assert "<code>a &lt; b &amp;&amp; c &gt; d</code>" in html
    assert "R &amp; L; 5 &lt; 6. Ω λ °C" in html


def test_raw_html_is_shown_as_text():
    html, issues = render('Before <b>bold</b> <script>alert(1)</script>\n\n<div onclick="x()">block</div>\n')
    assert issues == []
    assert "&lt;b&gt;bold&lt;/b&gt;" in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert "&lt;div onclick=&quot;x()&quot;&gt;block&lt;/div&gt;" in html
    assert "<script" not in html and "<div onclick" not in html


def test_internal_anchor_links():
    html, issues = render("See [Ohm](#th-ohm) and [sources](#_s.sources).")
    assert issues == []
    assert '<a href="#th-ohm">Ohm</a>' in html and '<a href="#_s.sources">sources</a>' in html


def test_broken_anchor_is_an_error_and_keeps_the_text():
    html, issues = render("See [power](#th-power).")
    assert [i.code for i in issues] == ["markdown.broken_anchor"]
    assert "power" in html and "<a" not in html


def test_broken_anchor_suggests_a_close_match():
    _, issues = render("See [Ohm](#th-ohn).")
    assert '"#th-ohm"' in issues[0].message


def test_external_links_open_in_a_new_tab_with_a_note():
    html, issues = render("Read [OpenStax](https://openstax.org/books/college-physics-2e) or <https://example.org>.")
    assert issues == []
    assert ('<a href="https://openstax.org/books/college-physics-2e" class="ext" target="_blank" '
            'rel="noopener noreferrer">OpenStax</a> <span class="ext-note">(online resource, opens in a new tab)</span>') \
        in html
    assert html.count('class="ext-note"') == 2


def test_mailto_links_get_rel_only():
    html, issues = render("Write to [the teacher](mailto:teacher@example.org).")
    assert issues == []
    assert '<a href="mailto:teacher@example.org" rel="noopener noreferrer">the teacher</a>' in html


@pytest.mark.parametrize("target", ["javascript:alert(1)", "JaVaScRiPt:alert(1)", "data:text/html,x", "vbscript:x",
                                    "file:///etc/passwd", "relative/page.html", "//example.org/x", ""])
def test_other_link_targets_are_rejected(target):
    html, issues = render(f"Click [here]({target}).")
    assert [i.code for i in issues] == ["markdown.link_not_allowed"]
    assert "<a" not in html and "here" in html


def test_javascript_autolink_is_rejected():
    html, issues = render("<javascript:alert(1)>")
    assert "<a" not in html and "javascript:alert(1)" in html
    assert [i.code for i in issues] == ["markdown.link_not_allowed"]


def test_images_are_rejected_and_rendered_as_alt_text():
    html, issues = render("![A circuit](https://example.com/c.png)")
    assert [i.code for i in issues] == ["markdown.image_not_allowed"]
    assert "<img" not in html and "A circuit" in html


@pytest.mark.parametrize("level, source, expected", [
    (4, "# Top\n\n## Sub\n", ["h5", "h6"]),
    (4, "### Only\n", ["h5"]),
    (2, "## A\n\n### B\n\n#### C\n", ["h3", "h4", "h5"]),
    (5, "# A\n\n## B\n\n### C\n", ["h6", "h6", "h6"]),
])
def test_headings_are_shifted_below_the_container(level, source, expected):
    html, _ = render(source, level=level)
    assert re.findall(r"<(h[1-6])>", html) == expected
    assert " id=" not in html


def test_inline_rendering_has_no_paragraph():
    prose = Prose(ANCHORS, LABELS, [])
    assert prose.inline("`I = V / R`", path=["x"], object_id=None) == "<code>I = V / R</code>"


def test_markdown_problems_are_reported_by_content_validation():
    course = load_fixture("exam-en")
    find(course, "section", "th-ohm")["body_md"] += "\n\n![x](https://example.com/x.png) [bad](javascript:x) [gone](#nowhere)"
    result = check(course)
    assert error_codes(result) == {"markdown.image_not_allowed", "markdown.link_not_allowed", "markdown.broken_anchor"}
    paths = {i.field_path for i in result.errors}
    assert paths == {"/modules/0/theory_sections/0/body_md"}


def test_fixture_markdown_features_render(built):
    html = built["exam-en"].read_text(encoding="utf-8")
    assert '<td class="align-right">Ω</td>' in html
    assert "&lt;/script&gt;" in html and "&lt;b&gt;R&lt;/b&gt;" in html
    assert "<code>0 &lt; r</code>" in html and "<code>a &amp; b</code>" in html
    assert "<blockquote>" in html
    assert "λ (lambda)" in html and "25 °C" in html
    assert '<h5>Three quantities</h5>' in html
    # The regions are labelled with the course labels, never with bare English words;
    # prose tables are numbered in page order, each label once
    labels = re.findall(r'class="table-wrap" tabindex="0" role="region" aria-label="(Table \d+)"><table>', html)
    assert labels and labels == [f"Table {i}" for i in range(1, len(labels) + 1)]
    assert 'aria-label="table"' not in html and 'aria-label="Table"' not in html
    assert re.search(r'class="code-wrap" tabindex="0" role="region" aria-label="Code: [a-z0-9_+-]+"><pre>', html)


# ------------------------------------------- Markdown typed into a plain-text field (semantic.markdown_in_plain_text)
# The schema types these fields as plain text and the guide shows them as typed, so a code span or bold text would
# appear with its backticks or asterisks. The validator warns; it does not block the build.
CODE_SPAN = "Call `print()` first"
WARNING = "semantic.markdown_in_plain_text"

PLAIN_TEXT_FIELDS = [
    # (fixture, path to the field, object_id of the warning, field name in the message)
    ("exam-en", ["metadata", "title"], "dc-circuits-exam", "metadata.title"),
    ("exam-en", ["metadata", "subject"], "dc-circuits-exam", "metadata.subject"),
    ("exam-en", ["metadata", "curriculum", "country"], "dc-circuits-exam", "metadata.curriculum.country"),
    ("exam-en", ["metadata", "curriculum", "program"], "dc-circuits-exam", "metadata.curriculum.program"),
    ("exam-en", ["metadata", "curriculum", "course_name"], "dc-circuits-exam", "metadata.curriculum.course_name"),
    ("exam-en", ["metadata", "curriculum", "syllabus_version"], "dc-circuits-exam",
     "metadata.curriculum.syllabus_version"),
    ("exam-en", ["limitations", 1], "dc-circuits-exam", "limitations"),
    ("exam-en", ["objectives", 0, "title"], "obj-ohm", "objectives[].title"),
    ("exam-en", ["objectives", 0, "observable_outcome"], "obj-ohm", "objectives[].observable_outcome"),
    ("exam-en", ["objectives", 1, "success_criteria", 0], "obj-power", "objectives[].success_criteria"),
    *[("exam-en", ["sources", 0, key], "src-openstax-ohm", f"sources[].{key}")
      for key in ("title", "publisher_or_author", "file_name", "locator", "published_or_updated", "version",
                  "use_note")],
    ("exam-en", ["assets", 0, "alt_text"], "asset-series-svg", "assets[].alt_text"),
    ("exam-en", ["modules", 0, "title"], "mod-ohm", "modules[].title"),
    ("exam-en", ["modules", 0, "theory_sections", 1, "title"], "th-power", "modules[].theory_sections[].title"),
    ("exam-en", ["tasks", 0, "answer_spec", "unit_label"], "task-ohm-mc1", "tasks[].answer_spec.unit_label"),
    ("exam-en", ["tasks", 4, "answer_spec", "observation_fields", 0], "task-measure-app",
     "tasks[].answer_spec.observation_fields"),
    ("exam-en", ["assessments", 2, "title"], "exam-final", "assessments[].title"),
    ("exam-en", ["ui_labels", "app_name"], "dc-circuits-exam", "ui_labels.app_name"),
    ("project-en", ["project_brief", "title"], "led-light-project", "project_brief.title"),
    ("project-en", ["tasks", 8, "answer_spec", "deliverables", 2], "task-ms-calc",
     "tasks[].answer_spec.deliverables"),
]


def set_at(course: dict, path: list, value) -> None:
    target = course
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value


def plain_text_warnings(result_or_issues) -> list:
    issues = getattr(result_or_issues, "issues", result_or_issues)
    return [i for i in issues if i.code == WARNING]


@pytest.mark.parametrize("fixture, path, object_id, field", PLAIN_TEXT_FIELDS, ids=[f[3] for f in PLAIN_TEXT_FIELDS])
def test_code_span_in_a_plain_text_field_is_a_warning(fixture, path, object_id, field):
    course = load_fixture(fixture)
    set_at(course, path, CODE_SPAN)
    result = check(course)
    assert error_codes(result) == set(), [i.line() for i in result.issues]
    [issue] = plain_text_warnings(result)
    assert not issue.is_error
    assert (issue.object_id, issue.field_path) == (object_id, "/" + "/".join(map(str, path)))
    assert issue.message.startswith(f'{field} is shown as plain text, so the code span "`print()`" appears with '
                                    "its backticks; write it without Markdown")


def schema_text_fields() -> set[str]:
    """Every free-text string field of the content schema ("objectives[].success_criteria", "ui_labels.*"): string
    fields without an enum and without a pattern beyond "not blank" (IDs, URLs, dates and language tags have one)."""
    schema = package.content_schema()
    defs = schema.get("$defs", {})
    found: set[str] = set()

    def walk(node, path: str, seen: tuple) -> None:
        if not isinstance(node, dict):
            return
        if "$ref" in node:
            name = node["$ref"].split("/")[-1]
            if name not in seen:
                walk(defs.get(name, {}), path, seen + (name,))
        kind = node.get("type")
        if (kind == "string" or (isinstance(kind, list) and "string" in kind)) and "enum" not in node \
                and "const" not in node and node.get("pattern") in (None, r"\S"):
            found.add(path.removesuffix("[]").lstrip("."))
        for key in ("allOf", "anyOf", "oneOf"):
            for sub in node.get(key, []):
                walk(sub, path, seen)
        for key in ("if", "then", "else"):
            walk(node.get(key), path, seen)
        for key, sub in node.get("properties", {}).items():
            walk(sub, f"{path}.{key}", seen)
        for sub in node.get("patternProperties", {}).values():
            walk(sub, f"{path}.*", seen)
        walk(node.get("additionalProperties"), f"{path}.*", seen)
        walk(node.get("items"), f"{path}[]", seen)

    walk(schema, "", ())
    return found


INLINE_MARKDOWN_FIELDS = {  # rendered as inline Markdown
    "tasks[].grading.rubric.criteria[].description",
    "tasks[].grading.rubric.criteria[].needs_work", "tasks[].grading.rubric.criteria[].meets_goal",
    "tasks[].grading.rubric.criteria[].extends_goal"}
NOT_SHOWN_FIELDS = {"preferences_applied.example_contexts", "preferences_applied.education_context"}


def test_every_plain_text_field_of_the_schema_is_checked():
    text_fields = schema_text_fields()
    assert {"objectives[].success_criteria", "ui_labels.*", "metadata.scope_md"} <= text_fields  # the walk works
    assert INLINE_MARKDOWN_FIELDS | NOT_SHOWN_FIELDS <= text_fields
    plain = {f for f in text_fields if not f.endswith("_md")} - INLINE_MARKDOWN_FIELDS - NOT_SHOWN_FIELDS
    checked = {re.sub(r"^ui_labels\..*", "ui_labels.*", f[3]) for f in PLAIN_TEXT_FIELDS}
    assert checked == plain


def test_preferences_applied_is_not_checked_because_the_guide_never_shows_it():
    course = load_fixture("exam-en")
    course["preferences_applied"] = {"education_context": "Uses `pytest` at **work**",
                                     "example_contexts": ["`asyncio` services"]}
    assert plain_text_warnings(semantic_validate(course, package.label_registry())) == []


def test_bold_in_a_success_criterion_is_a_warning():
    course = load_fixture("slice-sv")
    find(course, "objective", "obj-ohm")["success_criteria"][0] = "**Obs:** svaret skall anges i ohm"
    result = check(course)
    assert error_codes(result) == set(), [i.line() for i in result.issues]
    [issue] = plain_text_warnings(result)
    assert (issue.object_id, issue.field_path) == ("obj-ohm", "/objectives/0/success_criteria/0")
    assert issue.message.startswith('objectives[].success_criteria is shown as plain text, so "**Obs:**" appears '
                                    "with its asterisks instead of in bold; ")


def test_one_warning_per_value_naming_both_signals():
    course = load_fixture("exam-en")
    criteria = find(course, "objective", "obj-ohm")["success_criteria"]
    criteria[0] = "Uses `V = I * R` for **every** resistor"
    criteria[1] = "States the unit `ohm`"
    warnings = plain_text_warnings(check(course))
    assert [w.field_path for w in warnings] == ["/objectives/0/success_criteria/0", "/objectives/0/success_criteria/1"]
    assert ('the code span "`V = I * R`" appears with its backticks and "**every**" appears with its asterisks '
            "instead of in bold") in warnings[0].message


NOT_MARKDOWN = [
    "3 * 4 = 12, and 2 * (a + b) is a product",       # single asterisks: arithmetic
    "Names *like this* stay as typed",                 # single asterisks are not a signal
    "snake_case names, total_sum and __init__",        # underscores are not a signal
    "x**2 + y**2, 2**3 and 4**2",                      # Python's power operator inside a word
    "(a + b)**2 + c**2",
    "def f(*args, **kwargs)",
    "a ** b ** c",
    "Rated ***** out of 5",
    "**not closed",
    "An apostrophe ` alone, and ``TeX quotes''",       # no closing run of the same length
    "Blank pair ` ` here",                             # a code span needs non-blank content
    "a `b\n\nc` d and **e\n\nf**",                     # neither span crosses a blank line
]


@pytest.mark.parametrize("text", NOT_MARKDOWN, ids=range(len(NOT_MARKDOWN)))
def test_arithmetic_identifiers_and_lone_marks_are_not_markdown(text):
    assert plain_text_markdown(text) == []
    course = load_fixture("exam-en")
    find(course, "objective", "obj-ohm")["success_criteria"][0] = text
    course["limitations"][0] = text
    assert plain_text_warnings(check(course)) == []


@pytest.mark.parametrize("text, expected", [
    ("Use `def`", ['the code span "`def`" appears with its backticks']),
    ("``a ` b`` inside", ['the code span "``a ` b``" appears with its backticks']),
    ("`` ` ``", ['the code span "`` ` ``" appears with its backticks']),
    ("**Note:** keep", ['"**Note:**" appears with its asterisks instead of in bold']),
    ("See (**this**).", ['"**this**" appears with its asterisks instead of in bold']),
    ("***both***", ['"***both***" appears with its asterisks instead of in bold']),
    ("`a`\n\n**b**", ['the code span "`a`" appears with its backticks',
                      '"**b**" appears with its asterisks instead of in bold']),
    ("`a\n   b`", ['the code span "`a b`" appears with its backticks']),
    ("`" + "x" * 60 + "`", ['the code span "`' + "x" * 36 + '..." appears with its backticks']),
])
def test_what_the_check_reports(text, expected):
    assert plain_text_markdown(text) == expected


def test_markdown_fields_may_use_code_spans_and_bold():
    course = load_fixture("exam-en")
    md = "Use `print()` and **bold** here"
    course["metadata"]["scope_md"] += "\n\n" + md
    find(course, "section", "th-power")["body_md"] += "\n\n" + md + "\n"
    find(course, "task", "task-power-mc")["answer_spec"]["options"][0]["label_md"] = md
    find(course, "task", "task-ohm-exam2")["grading"]["rubric"]["criteria"][0]["description"] = md
    result = check(course)
    assert result.issues == [], [i.line() for i in result.issues]


def test_the_warning_does_not_block_the_build_and_the_marks_show_as_typed(tmp_path):
    course = load_fixture("exam-en")
    find(course, "objective", "obj-ohm")["success_criteria"][0] = CODE_SPAN
    source = write_course(tmp_path, course)
    out, report = tmp_path / "guide.html", tmp_path / "report.json"
    proc = run_cli("build_study.py", "--input", str(source), "--output", str(out), "--assets-dir", str(ASSETS),
                   "--report", str(report), env={"SOURCE_DATE_EPOCH": EPOCH})
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert proc.stdout.startswith(f"OK wrote {out} (")
    assert ("warning semantic.markdown_in_plain_text at /objectives/0/success_criteria/0 [obj-ohm]: "
            "objectives[].success_criteria is shown as plain text") in proc.stderr
    rep = json.loads(report.read_text(encoding="utf-8"))
    assert rep["ok"] is True and rep["errors"] == []
    assert [(w["code"], w["object_id"], w["field_path"]) for w in rep["warnings"]] == [
        (WARNING, "obj-ohm", "/objectives/0/success_criteria/0")]
    html = out.read_text(encoding="utf-8")
    # The guide does not list objectives; success criteria appear only in feedback reports.
    assert "<code>print()</code>" not in html


SHIPPED_COURSES = [REPO / "study" / "assets" / "example-course.json"]


@pytest.mark.parametrize("path", SHIPPED_COURSES, ids=lambda p: p.name)
def test_the_example_course_has_no_markdown_in_plain_text(path):
    course = json.loads(path.read_text(encoding="utf-8"))
    issues = semantic_validate(course, package.label_registry())
    assert [i.line() for i in plain_text_warnings(issues)] == []
