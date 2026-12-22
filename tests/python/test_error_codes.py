"""The registry of error and warning codes (studykit.codes) is complete and well formed."""
from __future__ import annotations

import re

import pytest

from conftest import REPO, SCRIPTS
from studykit import codes
from studykit.issues import Issue

FAMILIES = sorted({c.split(".", 1)[0] for c in codes.CODES})
LITERAL = re.compile(r"""["'](""" + "|".join(FAMILIES) + r""")\.([a-z_]+)["']""")
REFERENCE = REPO / "study" / "references" / "error-codes.md"


def source_files():
    files = sorted((SCRIPTS / "studykit").glob("*.py")) + sorted(SCRIPTS.glob("*.py"))
    return [p for p in files if p.name != "codes.py"]


def used_codes() -> set[str]:
    found = set()
    for path in source_files():
        for m in LITERAL.finditer(path.read_text(encoding="utf-8")):
            found.add(f"{m.group(1)}.{m.group(2)}")
    return found


def test_every_used_code_is_registered():
    assert sorted(used_codes() - set(codes.CODES)) == []


def test_every_registered_code_is_used():
    assert sorted(set(codes.CODES) - used_codes()) == []


@pytest.mark.parametrize("code", sorted(codes.CODES))
def test_entry_is_well_formed(code):
    severity, meaning, hint = codes.CODES[code]
    assert re.fullmatch(r"[a-z]+\.[a-z_]+", code)
    assert severity in (codes.ERROR, codes.WARNING)
    for text in (meaning, hint):
        assert text and text == text.strip() and "\n" not in text
        assert text[-1] in ".)", text
        assert chr(0x2013) not in text and chr(0x2014) not in text
    assert Issue(code, None, "", "x").is_error is (severity == codes.ERROR)


def test_unregistered_code_is_a_programming_error():
    with pytest.raises(ValueError):
        Issue("schema.no_such_code", None, "", "x")


def test_warnings_are_the_documented_ones():
    warnings = sorted(c for c, v in codes.CODES.items() if v[0] == codes.WARNING)
    assert warnings == ["assemble.labels_language", "asset.not_checked", "semantic.choice_key_longest",
                        "semantic.choice_key_position", "semantic.estimate_below_figures",
                        "semantic.exam_without_practice", "semantic.labels_language",
                        "semantic.markdown_in_plain_text", "semantic.milestone_not_linked",
                        "semantic.objective_order", "semantic.objective_untaught",
                        "semantic.recall_not_earlier", "semantic.role_slot_mismatch", "semantic.skipped",
                        "semantic.task_home_module", "semantic.teach_back_uncovered", "semantic.unrendered_notation",
                        "validation.incomplete"]


def test_milestone_codes():
    assert codes.severity("semantic.milestone_outside_project") == codes.ERROR
    assert codes.severity("semantic.milestone_outside_brief") == codes.ERROR
    assert codes.severity("semantic.milestone_kind") == codes.ERROR
    assert codes.severity("semantic.milestone_not_linked") == codes.WARNING
    assert not codes.is_known("semantic.milestone_not_in_brief")


def test_every_file_named_in_the_reference_exists():
    text = REFERENCE.read_text(encoding="utf-8")
    names = re.findall(r"(?<![\w./-])(?:references|assets|scripts)/[\w./-]*\w", text)
    assert names and [n for n in names if not (REPO / "study" / n).exists()] == []
