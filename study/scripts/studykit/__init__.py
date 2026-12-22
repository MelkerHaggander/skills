"""studykit: validation, rendering and assembly for Study guides.

Build-time only. Uses the Python standard library plus the vendored
markdown-it-py and mdurl packages in ``scripts/_vendor`` (see ``deps``).
The command-line entry points are ``scripts/build_study.py``,
``scripts/validate_study.py`` and ``scripts/assemble_course.py``.
"""

STUDYKIT_VERSION = "1.0.0"
TOOL_VERSION = "1.0.0"
TEMPLATE_VERSION = "1.2.0"
SCHEMA_VERSION = "1.0.0"
MARKDOWN_IT_VERSION = "4.3.0"
MDURL_VERSION = "0.1.2"
MIN_PYTHON = (3, 10)
