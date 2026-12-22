"""Course identity: hash projection, content hash and build manifest.

    projected_course = deep copy of the validated course, "path" removed from every asset
    asset_sha256     = {asset_id: sha256 hex of the embedded bytes}
    payload          = {"asset_sha256": asset_sha256, "course": projected_course}
    content_hash     = sha256 hex of the canonical UTF-8 JSON of normalize(payload)

``normalize`` turns integral floats within +-2^53 into ints, so 2 and 2.0 hash
the same. A template change (``template_version``) does not change the hash.
"""
from __future__ import annotations

import copy
import hashlib
import os
import re
import time

from . import SCHEMA_VERSION, TEMPLATE_VERSION
from .issues import env_error
from .jsonio import canonical_dumps

MANIFEST_KEYS = ("course_id", "course_revision", "schema_version", "content_hash", "template_version", "built_at",
                 "renderer_environment")
BUILT_AT_RE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$")
HASH_RE = re.compile(r"^[0-9a-f]{64}$")


def project(course: dict) -> dict:
    projected = copy.deepcopy(course)
    for asset in projected.get("assets", []) or []:
        if isinstance(asset, dict):
            asset.pop("path", None)
    return projected


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def make_payload(course: dict, asset_bytes: dict[str, bytes]) -> dict:
    digests = {aid: sha256_hex(blob) for aid, blob in sorted(asset_bytes.items())}
    return {"asset_sha256": digests, "course": project(course)}


def content_hash(payload: dict) -> str:
    return sha256_hex(canonical_dumps(payload).encode("utf-8"))


def built_at(environ=None) -> str:
    """UTC build time, or SOURCE_DATE_EPOCH when set (reproducible builds)."""
    environ = os.environ if environ is None else environ
    raw = environ.get("SOURCE_DATE_EPOCH")
    if raw is None or raw == "":
        seconds = int(time.time())
    else:
        if not re.fullmatch(r"[0-9]{1,12}", raw.strip()):
            raise env_error("env.source_date_epoch",
                            f"SOURCE_DATE_EPOCH must be a non-negative whole number of seconds; found {raw[:40]!r}")
        seconds = int(raw.strip())
    try:
        value = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(seconds))
    except (OverflowError, OSError, ValueError):
        value = ""
    if not BUILT_AT_RE.match(value):
        # the manifest format has a four-digit year, so the latest usable time is 9999-12-31T23:59:59Z
        raise env_error("env.source_date_epoch",
                        f"SOURCE_DATE_EPOCH {str(raw)[:40]!r} is out of range (use a time before the year 10000)")
    return value


def make_manifest(course: dict, chash: str, when: str, renderer_environment: str) -> dict:
    return {
        "course_id": course["course_id"],
        "course_revision": course["course_revision"],
        "schema_version": course.get("schema_version", SCHEMA_VERSION),
        "content_hash": chash,
        "template_version": TEMPLATE_VERSION,
        "built_at": when,
        "renderer_environment": renderer_environment,
    }
