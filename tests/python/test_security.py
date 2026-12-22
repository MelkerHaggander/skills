"""Injection and asset safety."""
from __future__ import annotations

import json
import os
import re
import shutil

import pytest

from conftest import ASSETS, EPOCH, HOSTILE, check, error_codes, find, load_fixture, write_course
from studykit import package
from studykit.assets import MAX_ASSET_BYTES, check_svg, load_assets
from studykit.html_check import check_html_text
from studykit.pipeline import build

HOSTILE_EXPECTED = json.loads((HOSTILE / "_expected.json").read_text(encoding="utf-8"))
NASTY = "</script><script>alert(1)</script><!-- \u2028\u2029 </SCRIPT > & <b>"


def _build(tmp_path, course, assets_dir=ASSETS, monkeypatch=None):
    src = write_course(tmp_path, course)
    out = tmp_path / "guide.html"
    if monkeypatch is not None:
        monkeypatch.setenv("SOURCE_DATE_EPOCH", EPOCH)
    result = build(str(src), str(out), str(assets_dir) if assets_dir else None)
    return result, out


def _script_blocks(html: str) -> list[tuple[str, str]]:
    return re.findall(r"<script([^>]*)>(.*?)</script>", html, flags=re.S | re.I)


def test_script_end_tag_in_content_cannot_end_the_json_block(tmp_path, monkeypatch):
    course = load_fixture("exam-en")
    course["metadata"]["title"] = "Circuits " + NASTY
    find(course, "task", "task-ohm-mc1")["prompt_md"] += "\n\n" + NASTY
    find(course, "task", "task-ohm-mc1")["solution_md"] = "`" + NASTY + "`"
    course["limitations"].append(NASTY)
    result, out = _build(tmp_path, course, monkeypatch=monkeypatch)
    assert not result.errors, [i.line() for i in result.errors]
    html = out.read_text(encoding="utf-8")
    blocks = _script_blocks(html)
    assert [attrs.strip() for attrs, _ in blocks][:2] == ['type="application/json" id="_s.manifest"',
                                                         'type="application/json" id="_s.course"']
    assert len(blocks) == 3  # manifest, course and the application script; nothing injected
    course_text = blocks[1][1]
    assert "</" not in course_text and "<!--" not in course_text and "\u2028" not in course_text
    payload = json.loads(course_text)
    assert payload["course"]["metadata"]["title"] == "Circuits " + NASTY
    assert "<script>alert(1)" not in html.replace("&lt;script&gt;alert(1)", "")
    issues, _ = check_html_text(html, content_validator=package.content_validator(waive_asset_path=True),
                                registry=package.label_registry())
    assert [i for i in issues if i.is_error] == []


def test_title_is_escaped_in_the_head(tmp_path, monkeypatch):
    course = load_fixture("slice-sv")
    course["metadata"]["title"] = 'Ohm </title><script>alert(1)</script> "quoted"'
    result, out = _build(tmp_path, course, monkeypatch=monkeypatch)
    assert not result.errors
    html = out.read_text(encoding="utf-8")
    assert "<title>Ohm &lt;/title&gt;&lt;script&gt;alert(1)&lt;/script&gt; &quot;quoted&quot;</title>" in html


@pytest.mark.parametrize("name", sorted(HOSTILE_EXPECTED))
def test_hostile_asset_is_rejected(name, tmp_path):
    spec = HOSTILE_EXPECTED[name]
    assets = tmp_path / "assets"
    shutil.copytree(ASSETS, assets)
    shutil.copy(HOSTILE / name, assets / name)
    course = load_fixture("exam-en")
    target = "asset-series-svg" if spec["declare_as"] == "svg" else "asset-bands-png"
    find(course, "asset", target)["path"] = name
    result = check(course, assets_dir=assets)
    assert error_codes(result) == {spec["error"]}, [i.line() for i in result.issues]
    # several findings in one file are all reported, each naming the asset and the file
    for issue in result.errors:
        assert issue.object_id == target and name in issue.message


def test_valid_svg_asset_passes_unchanged():
    data = (ASSETS / "series-circuit.svg").read_bytes()
    assert check_svg(data) == []


@pytest.mark.parametrize("path", ["../exam-en.json", "/etc/passwd", "..\\exam-en.json", "sub/../../exam-en.json",
                                  "C:/Windows/win.ini"])
def test_path_traversal_is_rejected(path, tmp_path):
    # the schema pattern already refuses these paths ...
    course = load_fixture("exam-en")
    find(course, "asset", "asset-series-svg")["path"] = path
    issues = package.content_validator().validate(course)
    assert ("schema.pattern", "/assets/0/path") in {(i.code, i.field_path) for i in issues}
    # ... and the asset loader refuses them on its own as well
    _, asset_issues = load_assets(course, ASSETS, required=True)
    assert "asset.path_escape" in {i.code for i in asset_issues}, [i.line() for i in asset_issues]


def test_symlink_escaping_the_assets_directory_is_rejected(tmp_path):
    outside = tmp_path / "outside.svg"
    shutil.copy(ASSETS / "series-circuit.svg", outside)
    assets = tmp_path / "assets"
    assets.mkdir()
    shutil.copy(ASSETS / "resistor-bands.png", assets / "resistor-bands.png")
    os.symlink(outside, assets / "series-circuit.svg")
    result = check(load_fixture("exam-en"), assets_dir=assets)
    assert error_codes(result) == {"asset.path_escape"}


def test_symlink_inside_the_assets_directory_is_allowed(tmp_path):
    assets = tmp_path / "assets"
    (assets / "real").mkdir(parents=True)
    shutil.copy(ASSETS / "series-circuit.svg", assets / "real" / "circuit.svg")
    shutil.copy(ASSETS / "resistor-bands.png", assets / "resistor-bands.png")
    os.symlink(assets / "real" / "circuit.svg", assets / "series-circuit.svg")
    result = check(load_fixture("exam-en"), assets_dir=assets)
    assert result.errors == []


def test_missing_asset_file_and_missing_directory(tmp_path):
    course = load_fixture("exam-en")
    result = check(course, assets_dir=tmp_path)
    assert error_codes(result) == {"asset.not_found"}
    result = check(course, assets_dir=tmp_path / "nope")
    assert error_codes(result) == {"asset.not_found"}
    # content validation without --assets-dir only warns that files were not checked
    result = check(course, assets_dir=None, required=False)
    assert result.errors == [] and "asset.not_checked" in {i.code for i in result.warnings}


def test_oversized_asset_is_rejected(tmp_path):
    assets = tmp_path / "assets"
    shutil.copytree(ASSETS, assets)
    big = assets / "resistor-bands.png"
    data = big.read_bytes()
    big.write_bytes(data + b"\0" * (MAX_ASSET_BYTES + 1 - len(data)))
    result = check(load_fixture("exam-en"), assets_dir=assets)
    assert error_codes(result) == {"asset.too_large"}


def test_assets_are_embedded_as_checked_bytes(built):
    import base64

    html = built["exam-en"].read_text(encoding="utf-8")
    srcs = re.findall(r'<img src="data:(image/[a-z+]+);base64,([A-Za-z0-9+/=]+)"', html)
    found = {mime: base64.b64decode(b64) for mime, b64 in srcs}
    assert found["image/svg+xml"] == (ASSETS / "series-circuit.svg").read_bytes()
    assert found["image/png"] == (ASSETS / "resistor-bands.png").read_bytes()
    assert not re.search(r'\ssrc="(?!data:)', html)
    # every embedded figure carries its textual equivalent (the schema requires non-empty alt_text)
    from studykit.markdown import esc
    for asset in load_fixture("exam-en")["assets"]:
        assert re.search(rf'<img src="data:[^"]+" alt="{re.escape(esc(asset["alt_text"]))}" '
                         rf'data-asset-id="{re.escape(asset["id"])}"', html), asset["id"]


def test_javascript_urls_are_rejected_in_sources_and_markdown():
    course = load_fixture("exam-en")
    course["sources"][0]["url"] = "javascript:alert(1)"
    assert ("schema.pattern", "/sources/0/url") in {(i.code, i.field_path)
                                                     for i in package.content_validator().validate(course)}
    course = load_fixture("exam-en")
    course["metadata"]["scope_md"] += " [x](javascript:alert(1))"
    assert error_codes(check(course)) == {"markdown.link_not_allowed"}


def test_built_page_has_strict_csp_and_no_remote_resources(built):
    html = built["exam-en"].read_text(encoding="utf-8")
    m = re.search(r'<meta http-equiv="Content-Security-Policy" content="([^"]+)">', html)
    assert m
    csp = m.group(1)
    for directive in ("default-src 'none'", "connect-src 'none'", "img-src data:"):
        assert directive in csp
    assert "'unsafe-inline'" not in csp and "http" not in csp
    assert not re.search(r"<(link|iframe|object|embed|base)\b", html, re.I)
    assert not re.search(r"<script[^>]+src=", html, re.I)
