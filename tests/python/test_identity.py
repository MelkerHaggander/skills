"""Content hash and build identity."""
from __future__ import annotations

import hashlib
import json
import re
import shutil

import pytest

from conftest import ASSETS, EPOCH, FIXTURES, find, load_fixture, write_course
from studykit import identity
from studykit.issues import ToolError
from studykit.jsonio import canonical_dumps, parse_json_text
from studykit.pipeline import Result, build, check_course


def hash_of(course, assets_dir=ASSETS) -> str:
    result = Result()
    asset_data, parts = check_course(course, assets_dir=assets_dir, assets_required=True, result=result)
    assert not result.errors and parts is not None, [i.line() for i in result.errors]
    return identity.content_hash(identity.make_payload(course, asset_data))


def json_block(html: str, block_id: str) -> dict:
    m = re.search(r'<script type="application/json" id="' + re.escape(block_id) + r'">(.*?)</script>', html, re.S)
    assert m, block_id
    return json.loads(m.group(1))


@pytest.fixture(scope="module")
def base_hash():
    return {name: hash_of(load_fixture(name)) for name in ("exam-en", "slice-sv")}


def test_hash_is_a_sha256_hex_digest(base_hash):
    for value in base_hash.values():
        assert re.fullmatch(r"[0-9a-f]{64}", value)
    assert base_hash["exam-en"] != base_hash["slice-sv"]


def test_same_content_from_two_asset_paths_has_the_same_hash(tmp_path, base_hash):
    other = tmp_path / "elsewhere" / "figures"
    other.mkdir(parents=True)
    shutil.copy(ASSETS / "series-circuit.svg", other / "circuit-v2.svg")
    shutil.copy(ASSETS / "resistor-bands.png", other / "bands.png")
    course = load_fixture("exam-en")
    find(course, "asset", "asset-series-svg")["path"] = "figures/circuit-v2.svg"
    find(course, "asset", "asset-bands-png")["path"] = "figures/bands.png"
    assert hash_of(course, assets_dir=tmp_path / "elsewhere") == base_hash["exam-en"]


def test_path_is_not_part_of_the_projected_course():
    course = load_fixture("exam-en")
    projected = identity.project(course)
    assert all("path" not in a for a in projected["assets"])
    assert all("path" in a for a in course["assets"])  # the input itself is not changed


def _change_question(c):
    find(c, "task", "task-ohm-mc1")["prompt_md"] += " Give the answer in amperes."


def _change_numeric_rule(c):
    find(c, "task", "task-final-1")["grading"]["rule"]["expected"] = 13.6


def _change_tolerance(c):
    find(c, "task", "task-final-1")["grading"]["rule"]["relative_tolerance"] = 0.03


def _change_correct_option(c):
    rule = find(c, "task", "task-power-mc")["grading"]["rule"]
    rule["correct_option_ids"] = rule["correct_option_ids"][:-1]


def _change_rubric_text(c):
    task = next(t for t in c["tasks"] if t["grading"]["method"] == "manual")
    task["grading"]["rubric"]["criteria"][0]["description"] += ", with every step shown"


def _change_rubric_level(c):
    task = next(t for t in c["tasks"] if t["grading"]["method"] == "manual")
    task["grading"]["rubric"]["criteria"][1]["meets_goal"] = "Computes R = V / I with units"


def _drop_rubric_criterion(c):
    task = next(t for t in c["tasks"] if t["grading"]["method"] == "manual")
    del task["grading"]["rubric"]["criteria"][1]


def _change_solution(c):
    find(c, "task", "task-ohm-mc1")["solution_md"] += " (rounded)"


def _change_revision(c):
    c["course_revision"] = str(int(c["course_revision"]) + 1)


@pytest.mark.parametrize("mutate", [_change_question, _change_numeric_rule, _change_tolerance, _change_correct_option,
                                    _change_rubric_text, _change_rubric_level, _drop_rubric_criterion, _change_solution,
                                    _change_revision],
                         ids=lambda f: f.__name__.lstrip("_"))
def test_content_changes_change_the_hash(mutate, base_hash):
    course = load_fixture("exam-en")
    mutate(course)
    assert hash_of(course) != base_hash["exam-en"]


def test_changed_asset_bytes_change_the_hash(tmp_path, base_hash):
    assets = tmp_path / "assets"
    shutil.copytree(ASSETS, assets)
    svg = assets / "series-circuit.svg"
    svg.write_bytes(svg.read_bytes().replace(b"</svg>", b"<!-- revised -->\n</svg>"))
    assert hash_of(load_fixture("exam-en"), assets_dir=assets) != base_hash["exam-en"]


def test_rubric_fields_exist_in_the_fixture():
    """Guard for the parametrized cases above: the first manual task has a rubric with two criteria."""
    course = load_fixture("exam-en")
    task = next(t for t in course["tasks"] if t["grading"]["method"] == "manual")
    criteria = task["grading"]["rubric"]["criteria"]
    assert len(criteria) == 2 and {"description", "meets_goal"} <= set(criteria[1])


def test_integral_floats_hash_like_integers(base_hash):
    course = load_fixture("slice-sv")
    rule = find(course, "task", "task-kontroll-strom")["grading"]["rule"]
    assert rule["expected"] == 3 and isinstance(rule["expected"], int)
    rule["expected"] = 3.0
    assert hash_of(course) == base_hash["slice-sv"]
    rule["expected"] = 3.0000001
    assert hash_of(course) != base_hash["slice-sv"]


def test_2_and_2_point_0_in_the_json_text_build_the_same_hash(tmp_path, monkeypatch):
    text = (FIXTURES / "slice-sv.json").read_text(encoding="utf-8")
    variant = text.replace('"expected": 3,', '"expected": 3.0,', 1)
    assert variant != text
    a, b = parse_json_text(text), parse_json_text(variant)
    expected_a = find(a, "task", "task-kontroll-strom")["grading"]["rule"]["expected"]
    expected_b = find(b, "task", "task-kontroll-strom")["grading"]["rule"]["expected"]
    assert type(expected_a) is int and type(expected_b) is float
    assert hash_of(a) == hash_of(b)
    # the same holds for whole builds from the two files
    monkeypatch.setenv("SOURCE_DATE_EPOCH", EPOCH)
    (tmp_path / "v.json").write_text(variant, encoding="utf-8")
    r1 = build(str(FIXTURES / "slice-sv.json"), str(tmp_path / "a.html"), None)
    r2 = build(str(tmp_path / "v.json"), str(tmp_path / "b.html"), None)
    assert r1.summary["content_hash"] == r2.summary["content_hash"] == hash_of(a)


def test_key_order_and_whitespace_do_not_change_the_hash(base_hash):
    course = load_fixture("exam-en")
    reordered = json.loads(json.dumps(course, sort_keys=True))  # every object's keys now sorted
    reordered = dict(reversed(list(reordered.items())))  # and the top level reversed
    assert list(reordered) != list(course)
    assert hash_of(reordered) == base_hash["exam-en"]


def test_template_version_is_not_part_of_the_hash(monkeypatch):
    course = load_fixture("exam-en")
    asset_bytes = {"asset-series-svg": (ASSETS / "series-circuit.svg").read_bytes(),
                   "asset-bands-png": (ASSETS / "resistor-bands.png").read_bytes()}
    payload = identity.make_payload(course, asset_bytes)
    before = identity.content_hash(payload)
    assert "template_version" not in canonical_dumps(payload)
    monkeypatch.setattr(identity, "TEMPLATE_VERSION", "9.9.9")
    payload2 = identity.make_payload(course, asset_bytes)
    assert identity.content_hash(payload2) == before
    manifest = identity.make_manifest(course, before, "2026-01-01T00:00:00Z", "test")
    assert manifest["template_version"] == "9.9.9" and manifest["content_hash"] == before


def test_manifest_shape():
    course = load_fixture("slice-sv")
    manifest = identity.make_manifest(course, "a" * 64, "2026-01-01T00:00:00Z", "Python 3.13")
    assert tuple(manifest) == identity.MANIFEST_KEYS
    assert manifest["course_id"] == "ohms-lag-sv" and manifest["course_revision"] == "1"
    assert manifest["schema_version"] == course["schema_version"]


@pytest.mark.parametrize("raw, expected", [(EPOCH, "2026-01-01T00:00:00Z"), ("0", "1970-01-01T00:00:00Z"),
                                           (" 86400 ", "1970-01-02T00:00:00Z"),
                                           ("253402300799", "9999-12-31T23:59:59Z")])
def test_source_date_epoch_sets_built_at(raw, expected):
    assert identity.built_at({"SOURCE_DATE_EPOCH": raw}) == expected


@pytest.mark.parametrize("raw", ["-1", "1.5", "tomorrow", "1e9", "999999999999", "253402300800"])
def test_bad_source_date_epoch_is_an_environment_error(raw):
    """Values after 9999-12-31T23:59:59Z cannot be written in the manifest's built_at format."""
    with pytest.raises(ToolError) as info:
        identity.built_at({"SOURCE_DATE_EPOCH": raw})
    assert info.value.exit_code == 3
    assert [i.code for i in info.value.issues] == ["env.source_date_epoch"]


def test_built_at_without_epoch_is_now():
    value = identity.built_at({})
    assert identity.BUILT_AT_RE.match(value)


def test_embedded_payload_reproduces_the_manifest_hash(built):
    for path in built.values():
        html = path.read_text(encoding="utf-8")
        manifest = json_block(html, "_s.manifest")
        payload = json_block(html, "_s.course")
        assert set(payload) == {"asset_sha256", "course"}
        digest = hashlib.sha256(canonical_dumps(payload).encode("utf-8")).hexdigest()
        assert digest == manifest["content_hash"]
        assert manifest["built_at"] == "2026-01-01T00:00:00Z"
        assert re.search(r'<meta name="study-template-version" content="1\.0\.0">', html) or \
            manifest["template_version"] == identity.TEMPLATE_VERSION


def test_asset_digests_are_sha256_of_the_file_bytes(built):
    payload = json_block(built["exam-en"].read_text(encoding="utf-8"), "_s.course")
    assert payload["asset_sha256"] == {
        "asset-bands-png": hashlib.sha256((ASSETS / "resistor-bands.png").read_bytes()).hexdigest(),
        "asset-series-svg": hashlib.sha256((ASSETS / "series-circuit.svg").read_bytes()).hexdigest(),
    }


def test_builds_are_reproducible_and_epoch_only_changes_built_at(tmp_path, monkeypatch):
    src = FIXTURES / "exam-en.json"
    monkeypatch.setenv("SOURCE_DATE_EPOCH", EPOCH)
    r1 = build(str(src), str(tmp_path / "a.html"), str(ASSETS))
    r2 = build(str(src), str(tmp_path / "b.html"), str(ASSETS))
    monkeypatch.setenv("SOURCE_DATE_EPOCH", str(int(EPOCH) + 3600))
    r3 = build(str(src), str(tmp_path / "c.html"), str(ASSETS))
    assert not (r1.errors or r2.errors or r3.errors)
    a, b, c = ((tmp_path / n).read_bytes() for n in ("a.html", "b.html", "c.html"))
    assert a == b
    assert a != c
    assert a.replace(b"2026-01-01T00:00:00Z", b"2026-01-01T01:00:00Z") == c
    assert r1.summary["content_hash"] == r3.summary["content_hash"]


def test_identical_content_in_a_different_file_builds_identically(tmp_path, monkeypatch):
    monkeypatch.setenv("SOURCE_DATE_EPOCH", EPOCH)
    course = load_fixture("slice-sv")
    src = write_course(tmp_path, course, "renamed-input.json")  # different whitespace and file name
    build(str(src), str(tmp_path / "x.html"), None)
    build(str(FIXTURES / "slice-sv.json"), str(tmp_path / "y.html"), None)
    assert (tmp_path / "x.html").read_bytes() == (tmp_path / "y.html").read_bytes()
