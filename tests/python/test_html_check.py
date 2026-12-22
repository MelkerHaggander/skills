"""validate_study.py --html: static checks of a built guide."""
from __future__ import annotations

import base64
import json
import re

import pytest

from conftest import run_cli
from studykit import package
from studykit.assemble import csp_hash, safe_json
from studykit.html_check import check_html_text


def run_check(html: str):
    issues, summary = check_html_text(html, content_validator=package.content_validator(waive_asset_path=True),
                                      registry=package.label_registry())
    return issues, summary


def codes(html: str) -> set[str]:
    return {i.code for i in run_check(html)[0] if i.is_error}


@pytest.fixture(scope="module")
def page(built) -> str:
    return built["exam-en"].read_text(encoding="utf-8")


# ----------------------------------------------------------- helpers that tamper with a page

BLOCK_RE = r'(<script type="application/json" id="{}">)(.*?)(</script>)'


def edit_block(html: str, block_id: str, change) -> str:
    rx = re.compile(BLOCK_RE.format(re.escape(block_id)), re.S)
    m = rx.search(html)
    data = json.loads(m.group(2))
    change(data)
    return html[:m.start(2)] + safe_json(data) + html[m.end(2):]


def rehash_csp(html: str) -> str:
    """Recompute the CSP hashes after a deliberate script or style change, to isolate other checks."""
    script = re.search(r"<script>(.*?)</script>", html, re.S).group(1)
    style = re.search(r"<style>(.*?)</style>", html, re.S).group(1)
    html = re.sub(r"script-src '[^']+'", f"script-src '{csp_hash(script)}'", html, count=1)
    return re.sub(r"style-src '[^']+'", f"style-src '{csp_hash(style)}'", html, count=1)


def before_main_end(html: str, snippet: str) -> str:
    return html.replace("</main>", snippet + "</main>", 1)


def task_prompt_change(course):
    task = next(t for t in course["course"]["tasks"] if t["id"] == "task-ohm-mc1")
    task["prompt_md"] += " (edited after the build)"


def manifest_hash_change(manifest):
    manifest["content_hash"] = "0" * 64


def flip_png_byte(html: str) -> str:
    m = re.search(r'(<img src="data:image/png;base64,)([A-Za-z0-9+/=]+)(")', html)
    blob = bytearray(base64.b64decode(m.group(2)))
    blob[-20] ^= 0xFF
    return html[:m.start(2)] + base64.b64encode(bytes(blob)).decode("ascii") + html[m.end(2):]


def drop_task_article(html: str) -> str:
    start = html.index('<article class="task" id="task-power-mc"')
    end = html.index("</article>", start) + len("</article>")
    return html[:start] + html[end:]


def add_asset_path(course):
    course["course"]["assets"][0]["path"] = "series-circuit.svg"


def invalid_embedded_course(course):
    course["course"]["metadata"]["practice_mode"] = "quiz"


NEGATIVE_CASES = [
    # (id, tamper function, expected error codes)
    ("tampered-course", lambda h: edit_block(h, "_s.course", task_prompt_change), {"html.identity"}),
    ("tampered-manifest-hash", lambda h: edit_block(h, "_s.manifest", manifest_hash_change), {"html.identity"}),
    ("manifest-revision", lambda h: edit_block(h, "_s.manifest", lambda m: m.update(course_revision="99")),
     {"html.identity"}),
    ("manifest-template-version", lambda h: edit_block(h, "_s.manifest", lambda m: m.update(template_version="2.0.0")),
     {"html.manifest"}),
    ("manifest-extra-field", lambda h: edit_block(h, "_s.manifest", lambda m: m.update(signed_by="x")),
     {"html.manifest"}),
    ("asset-path-embedded", lambda h: edit_block(h, "_s.course", add_asset_path), {"html.payload", "html.identity"}),
    ("invalid-embedded-course", lambda h: edit_block(h, "_s.course", invalid_embedded_course),
     {"html.payload", "html.identity"}),
    ("remote-script", lambda h: h.replace("</head>", '<script src="https://cdn.example.com/x.js"></script></head>', 1),
     {"html.forbidden_element"}),
    ("extra-inline-script", lambda h: before_main_end(h, "<script>alert(1)</script>"), {"html.script"}),
    ("unknown-json-block", lambda h: before_main_end(h, '<script type="application/json" id="x">{}</script>'),
     {"html.script"}),
    ("changed-app-script", lambda h: h.replace("</script>\n</body>", "\nalert(1);</script>\n</body>", 1),
     {"html.csp_hash"}),
    ("changed-style", lambda h: h.replace("</style>", "\nbody{color:red}</style>", 1), {"html.csp_hash"}),
    ("css-remote-url", lambda h: rehash_csp(h.replace("</style>", "\nbody{background:url(https://x.example/a.png)}"
                                                                   "</style>", 1)), {"html.css"}),
    ("css-import", lambda h: rehash_csp(h.replace("<style>", "<style>@import 'x.css';", 1)), {"html.css"}),
    ("missing-csp", lambda h: re.sub(r'<meta http-equiv="Content-Security-Policy"[^>]*>\n', "", h, count=1),
     {"html.csp"}),
    ("weak-csp", lambda h: h.replace("default-src 'none'", "default-src *", 1), {"html.csp"}),
    ("csp-connect", lambda h: h.replace("connect-src 'none'", "connect-src https:", 1), {"html.csp"}),
    ("broken-anchor", lambda h: before_main_end(h, '<p><a href="#nowhere">x</a></p>'), {"html.broken_anchor"}),
    ("javascript-link", lambda h: before_main_end(h, '<p><a href="javascript:alert(1)">x</a></p>'), {"html.link"}),
    ("external-link-without-rel", lambda h: before_main_end(h, '<p><a href="https://example.org">x</a></p>'),
     {"html.link"}),
    ("onclick", lambda h: before_main_end(h, '<p onclick="steal()">x</p>'), {"html.forbidden_attribute"}),
    ("style-attribute", lambda h: before_main_end(h, '<p style="color:red">x</p>'), {"html.forbidden_attribute"}),
    ("duplicate-id", lambda h: before_main_end(h, '<span id="th-ohm"></span>'), {"html.duplicate_id"}),
    ("external-image", lambda h: before_main_end(h, '<img src="https://example.com/t.png" alt="">'),
     {"html.img_src"}),
    ("iframe", lambda h: before_main_end(h, '<iframe src="https://example.com"></iframe>'),
     {"html.forbidden_element"}),
    ("meta-refresh", lambda h: h.replace("</head>", '<meta http-equiv="refresh" content="0;url=https://x">'
                                                    "</head>", 1), {"html.forbidden_element"}),
    ("tampered-image", flip_png_byte, {"html.asset_digest"}),
    ("missing-task", drop_task_article, {"html.object_count"}),
    # the contents list links to #_s.progress, so that link breaks too
    ("missing-hook", lambda h: h.replace('id="_s.progress"', 'id="_s.progressed"', 1),
     {"html.missing_hook", "html.broken_anchor"}),
    ("second-style", lambda h: h.replace("</head>", "<style>p{}</style></head>", 1), {"html.style"}),
    ("no-doctype", lambda h: h.replace("<!DOCTYPE html>\n", "", 1), {"html.doctype"}),
    ("no-lang", lambda h: h.replace('<html lang="en"', "<html", 1), {"html.lang"}),
    ("charset-not-first", lambda h: h.replace('<meta charset="utf-8">\n', "", 1).replace(
        "</head>", '<meta charset="utf-8"></head>', 1), {"html.charset", "html.csp"}),
]


def test_built_fixtures_pass_without_issues(built):
    for name, path in built.items():
        issues, summary = run_check(path.read_text(encoding="utf-8"))
        assert issues == [], (name, [i.line() for i in issues])
        assert re.fullmatch(r"[0-9a-f]{64}", summary["content_hash"])
        assert summary["note"] == "JavaScript behavior is not exercised by --html validation."


@pytest.mark.parametrize("case", NEGATIVE_CASES, ids=lambda c: c[0])
def test_tampered_page_is_rejected(case, page):
    _, tamper, expected = case
    tampered = tamper(page)
    assert tampered != page, "the tamper function did not change the page"
    issues, _ = run_check(tampered)
    assert {i.code for i in issues if i.is_error} == expected, [i.line() for i in issues]


def test_tampered_hash_fails_on_the_command_line(tmp_path, page):
    path = tmp_path / "tampered.html"
    path.write_text(edit_block(page, "_s.course", task_prompt_change), encoding="utf-8")
    report = tmp_path / "r.json"
    proc = run_cli("validate_study.py", "--html", str(path), "--report", str(report))
    assert proc.returncode == 1
    assert "error html.identity" in proc.stderr and "content_hash" in proc.stderr
    rep = json.loads(report.read_text(encoding="utf-8"))
    assert rep["mode"] == "html" and rep["ok"] is False


def test_remote_script_fails_on_the_command_line(tmp_path, page):
    path = tmp_path / "remote.html"
    path.write_text(page.replace("</head>", '<script src="https://cdn.example.com/x.js"></script></head>', 1),
                    encoding="utf-8")
    proc = run_cli("validate_study.py", "--html", str(path))
    assert proc.returncode == 1 and "error html.forbidden_element" in proc.stderr


def test_broken_anchor_fails_on_the_command_line(tmp_path, page):
    path = tmp_path / "anchor.html"
    path.write_text(before_main_end(page, '<p><a href="#th-nowhere">x</a></p>'), encoding="utf-8")
    proc = run_cli("validate_study.py", "--html", str(path))
    assert proc.returncode == 1 and "error html.broken_anchor" in proc.stderr and "#th-nowhere" in proc.stderr


def test_non_utf8_page_is_a_parse_error(tmp_path, page):
    path = tmp_path / "latin1.html"
    path.write_bytes(page.encode("utf-8").replace("Ω".encode("utf-8"), b"\xd8", 1))
    proc = run_cli("validate_study.py", "--html", str(path))
    assert proc.returncode == 1 and "error html.parse" in proc.stderr


def test_empty_file_is_rejected(tmp_path):
    path = tmp_path / "empty.html"
    path.write_text("", encoding="utf-8")
    proc = run_cli("validate_study.py", "--html", str(path))
    assert proc.returncode == 1
    assert "error html.doctype" in proc.stderr


def test_csp_hashes_match_the_inline_script_and_style(page):
    script = re.search(r"<script>(.*?)</script>", page, re.S).group(1)
    style = re.search(r"<style>(.*?)</style>", page, re.S).group(1)
    csp = re.search(r'http-equiv="Content-Security-Policy" content="([^"]+)"', page).group(1)
    assert f"script-src '{csp_hash(script)}'" in csp and f"style-src '{csp_hash(style)}'" in csp
    assert rehash_csp(page) == page


def test_oversized_html_is_rejected(tmp_path):
    from studykit.html_check import MAX_HTML_BYTES

    path = tmp_path / "huge.html"
    with open(path, "wb") as fh:
        fh.write(b"<!DOCTYPE html>")
        fh.truncate(MAX_HTML_BYTES + 1)  # sparse file
    proc = run_cli("validate_study.py", "--html", str(path))
    assert proc.returncode == 1
    assert "error html.too_large" in proc.stderr
