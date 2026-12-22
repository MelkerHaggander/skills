"""Dependency check: vendored markdown-it-py 4.3.0 and mdurl 0.1.2.

``ensure_dependencies()`` puts ``scripts/_vendor`` first on ``sys.path`` and
verifies the versions. It raises ``ToolError`` (exit 3) with
``env.dependency_missing`` or ``env.dependency_version`` and an actionable
message. Nothing is installed automatically.
"""
from __future__ import annotations

import sys

from . import MARKDOWN_IT_VERSION, MIN_PYTHON, paths
from .issues import env_error

_INSTALL_HINT = (
    "The skill ships both packages under scripts/_vendor/ (markdown_it/ and mdurl/). "
    "Restore that folder from the skill package. Only if that is impossible and the host "
    "allows installing packages: python3 -m pip install markdown-it-py==4.3.0 mdurl==0.1.2"
)

_checked: dict | None = None


def _prepend_vendor() -> bool:
    vendor = str(paths.VENDOR_DIR)
    if not paths.VENDOR_DIR.is_dir():
        return False
    while vendor in sys.path:
        sys.path.remove(vendor)
    sys.path.insert(0, vendor)
    return True


def ensure_dependencies() -> dict:
    """Return {"python", "markdown_it", "mdurl"} versions or raise ToolError (exit 3)."""
    global _checked
    if _checked is not None:
        return _checked
    if sys.version_info < MIN_PYTHON:
        raise env_error(
            "env.python_version",
            f"Python {MIN_PYTHON[0]}.{MIN_PYTHON[1]} or newer is required; this is "
            f"{sys.version_info[0]}.{sys.version_info[1]}.{sys.version_info[2]}.",
        )
    vendored = _prepend_vendor()
    where = "scripts/_vendor" if vendored else "scripts/_vendor is missing; looked in the installed packages"
    try:
        import mdurl  # noqa: F401
    except ImportError as exc:
        raise env_error(
            "env.dependency_missing",
            f"Required package mdurl 0.1.2 cannot be imported ({where}): {exc}. {_INSTALL_HINT}",
        ) from None
    try:
        import markdown_it
    except ImportError as exc:
        raise env_error(
            "env.dependency_missing",
            f"Required package markdown-it-py {MARKDOWN_IT_VERSION} cannot be imported ({where}): {exc}. {_INSTALL_HINT}",
        ) from None
    found = getattr(markdown_it, "__version__", "unknown")
    if found != MARKDOWN_IT_VERSION:
        raise env_error(
            "env.dependency_version",
            f"markdown-it-py {MARKDOWN_IT_VERSION} is required but {found} was imported from "
            f"{getattr(markdown_it, '__file__', '?')}. {_INSTALL_HINT}",
        )
    _checked = {
        "python": ".".join(str(p) for p in sys.version_info[:3]),
        "markdown_it": found,
        "mdurl": getattr(mdurl, "__version__", "unknown"),
    }
    return _checked


def renderer_environment() -> str:
    from . import STUDYKIT_VERSION

    v = ensure_dependencies()
    return f"studykit {STUDYKIT_VERSION}; Python {v['python']}; markdown-it-py {v['markdown_it']}; mdurl {v['mdurl']}"
