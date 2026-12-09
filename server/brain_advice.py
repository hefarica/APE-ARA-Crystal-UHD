#!/usr/bin/env python3
"""Device-scoped publication of the deterministic brain advice (app-level only).

The brain decides; this module publishes exactly one artifact per installation
device and the API serves it read-only. Phase 1 never writes a system setting
and never touches `policy_deltas`:

  - the SSE allowlist `ape_ff_settings_ns_map()` (prisma/lib/ape_mesh.php:518)
    only admits Android/PQ namespaces (`global` and `system`), and the brain's
    settings are app-level, so a brain row in that bus would be filtered out by
    the consumer (`if (!isset($nsMap[$k])) continue;`, ape_mesh.php:562) and the
    device would receive *nothing*;
  - that same consumer reads the newest `device-setting` row per device
    (`ORDER BY id DESC LIMIT 1`, ape_mesh.php:552), so a second producer would
    also shadow the live `pq-profile-sync` row for its whole TTL.

Contracts enforced here:

  - device scope: one file per installation device id (32 lowercase hex). There
    is no broadcast file and no shared fallback;
  - app-level only: every key must be in the brain allowlist and outside the
    measured system/PQ namespaces; anything else fails closed and publishes
    nothing rather than a partial directive;
  - fresh or nothing: the publication carries `expires_at_unix`; a stale file is
    reported as N/D, never served as advice;
  - idempotent and deduplicated: the same device-bound digest keeps
    `first_seen_unix` and counts `seen`, so a consumer can skip a repeat;
  - no secrets: the API projection has no facts, token, URL or account, and the
    integrity digest is recomputed on read so a tampered file is refused.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import stat
import time
from pathlib import Path

try:  # Windows/local runs have no ape-ott-api group; ownership stays best effort
    import grp
except ImportError:  # pragma: no cover - platform dependent
    grp = None

import quality_brain as qb

SCHEMA = "ape.brain.advice.publication/1"
SCHEMA_RECEIPT = "ape.brain.advice.receipt/1"
SCHEMA_ND = "ape.brain.advice.nodata/1"

FRESH, STALE, ABSENT = "FRESH", "STALE", "ABSENT"
REASON_ABSENT, REASON_STALE = "NO_PUBLICATION", "STALE"

DEFAULT_TTL_S = 30
MIN_TTL_S = 5
MAX_TTL_S = 300
MAX_BYTES = 65536
KEEP_FILES = 16
KEEP_S = 3600

DEVICE = re.compile(r"[a-f0-9]{32}\Z")
DIGEST = re.compile(r"[a-f0-9]{64}\Z")
REASON = re.compile(r"[A-Z][A-Z0-9_]{0,40}\Z")
DECISIONS = frozenset(qb.DECISIONS)
APP_SETTINGS = frozenset(qb.SETTINGS_ALLOWLIST)

# Measured system/PQ namespaces of the on-device VPP: ape_ff_settings_ns_map()
# (prisma/lib/ape_mesh.php:518-541, dump MT8696/AFTKRT 2026-11-05). None of these
# keys is app-level; the brain must never publish into them.
SYSTEM_KEY = re.compile(
    r"(?:com\.amazon\.tv\..+|pq_.+|ai_.+|aipq_.+|aisr_.+"
    r"|match_content_frame_rate|hdr_conversion_mode)\Z")

# Phase 2 (VPP write) is documented and deliberately not implemented. The flag
# exists so that enabling it fails loudly instead of silently writing nothing.
VPP_FLAG = "APE_BRAIN_VPP_WRITE"
VPP_FLAG_DEFAULT = 0
VPP_PHASE = 1
VPP_WRITE_IMPLEMENTED = False

SURFACE = "ott_navigator_app"
NAMESPACE = "ape.brain.app"


class PublicationError(ValueError):
    """Invalid, tampered or out-of-scope publication."""


def canonical(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")


def digest_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def app_settings(settings) -> dict:
    """Allow only app-level settings; any system/PQ key fails closed."""
    if settings is None:
        return {}
    if not isinstance(settings, dict):
        raise PublicationError("settings")
    out = {}
    for key, value in settings.items():
        if not isinstance(key, str) or not re.fullmatch(r"[a-z][a-z0-9_]{1,40}", key):
            raise PublicationError("setting name")
        if SYSTEM_KEY.fullmatch(key):
            raise PublicationError(f"system namespace: {key}")
        if key not in APP_SETTINGS:
            raise PublicationError(f"not app-level: {key}")
        out[key] = value
    try:
        return qb.validate_settings(out)
    except qb.BrainError as exc:  # keep one error family for callers
        raise PublicationError(str(exc)) from None


def device_advice_digest(device_id: str, advice: dict) -> str:
    """Device-bound digest of the directive. Stable across ticks, never shared."""
    if not isinstance(advice, dict):
        raise PublicationError("advice")
    raw_digest = advice.get("digest")
    facts_digest = advice.get("facts_digest")
    decision = advice.get("decision")
    reason = advice.get("reason_code")
    if not isinstance(raw_digest, str) or not DIGEST.fullmatch(raw_digest):
        raise PublicationError("advice digest")
    if not isinstance(facts_digest, str) or not DIGEST.fullmatch(facts_digest):
        raise PublicationError("facts digest")
    if decision not in DECISIONS or not isinstance(reason, str) or not REASON.fullmatch(reason):
        raise PublicationError("decision")
    material = {"device_id": device_id, "advice_digest": raw_digest,
                "decision": decision, "reason_code": reason,
                "facts_digest": facts_digest,
                "settings": app_settings(advice.get("settings"))}
    return digest_bytes(canonical(material))


def dedupe_key(device_id: str, doc: dict) -> str:
    """Directive identity: stable while decision+settings do not change.

    Fact churn (a new platform observation, a newer publication age) changes the
    provenance `digest` but must not force the device to re-apply an identical
    directive, so the dedupe ledger is keyed by the directive itself.
    """
    if not isinstance(doc, dict):
        raise PublicationError("advice")
    decision, reason = doc.get("decision"), doc.get("reason_code")
    if decision not in DECISIONS or not isinstance(reason, str) or not REASON.fullmatch(reason):
        raise PublicationError("decision")
    material = {"device_id": _device(device_id), "decision": decision,
                "reason_code": reason, "settings": app_settings(doc.get("settings"))}
    return digest_bytes(canonical(material))[:32]


def _ttl(ttl_s) -> int:
    if type(ttl_s) is not int or not MIN_TTL_S <= ttl_s <= MAX_TTL_S:
        raise PublicationError("ttl")
    return ttl_s


def _device(device_id) -> str:
    if not isinstance(device_id, str) or not DEVICE.fullmatch(device_id):
        raise PublicationError("device")
    return device_id


def path_for(directory, device_id: str) -> Path:
    return Path(directory) / (_device(device_id) + ".json")


def _chgrp(path) -> None:
    if grp is None:
        return
    try:
        os.chown(path, 0, grp.getgrnam("ape-ott-api").gr_gid)
    except (KeyError, OSError):  # pragma: no cover - deployment dependent
        pass


def _prepare(directory) -> Path:
    directory = Path(directory)
    directory.mkdir(mode=0o750, parents=True, exist_ok=True)
    try:
        os.chmod(directory, 0o750)
    except OSError:  # pragma: no cover - platform dependent
        pass
    _chgrp(directory)
    return directory


def _write(path: Path, doc: dict) -> None:
    tmp = path.with_name("." + path.name + "-" + secrets.token_hex(6))
    try:
        with tmp.open("xb") as handle:
            handle.write(canonical(doc) + b"\n")
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.chmod(tmp, 0o640)
        except OSError:  # pragma: no cover - platform dependent
            pass
        _chgrp(tmp)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def _read(path: Path) -> bytes:
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise PublicationError("not a regular file")
        raw = b""
        while len(raw) <= MAX_BYTES:
            chunk = os.read(fd, 65536)
            if not chunk:
                break
            raw += chunk
    finally:
        os.close(fd)
    if len(raw) > MAX_BYTES:
        raise PublicationError("publication size")
    return raw


def _previous(path: Path):
    """Best-effort read of the last publication, only to carry the dedupe ledger."""
    try:
        doc = json.loads(_read(path))
    except (OSError, ValueError, TypeError):
        return None
    return doc if isinstance(doc, dict) else None


def _validate(doc, device_id: str) -> dict:
    if not isinstance(doc, dict) or doc.get("schema") != SCHEMA:
        raise PublicationError("schema")
    if doc.get("device_id") != device_id:
        raise PublicationError("device scope")
    if doc.get("decision") not in DECISIONS:
        raise PublicationError("decision")
    if not isinstance(doc.get("reason_code"), str) or not REASON.fullmatch(doc["reason_code"]):
        raise PublicationError("reason")
    for key in ("digest", "advice_digest", "facts_digest"):
        if not isinstance(doc.get(key), str) or not DIGEST.fullmatch(doc[key]):
            raise PublicationError(key)
    settings = app_settings(doc.get("settings"))
    for key in ("at_unix", "issued_at_unix", "expires_at_unix", "ttl_s"):
        if type(doc.get(key)) is not int or doc[key] < 0:
            raise PublicationError(key)
    if not MIN_TTL_S <= doc["ttl_s"] <= MAX_TTL_S:
        raise PublicationError("ttl")
    if doc["expires_at_unix"] - doc["issued_at_unix"] != doc["ttl_s"]:
        raise PublicationError("ttl window")
    dedupe = doc.get("dedupe")
    if not isinstance(dedupe, dict) or not isinstance(dedupe.get("key"), str):
        raise PublicationError("dedupe")
    if not re.fullmatch(r"[a-f0-9]{32}", dedupe["key"]):
        raise PublicationError("dedupe key")
    if type(dedupe.get("first_seen_unix")) is not int or type(dedupe.get("seen")) is not int:
        raise PublicationError("dedupe ledger")
    if dedupe["first_seen_unix"] < 0 or not 1 <= dedupe["seen"] <= 10 ** 9:
        raise PublicationError("dedupe ledger")
    if type(dedupe.get("repeat")) is not bool:
        raise PublicationError("dedupe repeat")
    # Integrity: the device-bound digest must cover exactly these fields.
    covered = {"digest": doc["advice_digest"], "decision": doc["decision"],
               "reason_code": doc["reason_code"], "facts_digest": doc["facts_digest"],
               "settings": doc["settings"]}
    if doc["digest"] != device_advice_digest(device_id, covered):
        raise PublicationError("digest")
    if dedupe["key"] != dedupe_key(device_id, doc):
        raise PublicationError("dedupe key")
    return dict(doc, settings=settings)


def publish(directory, device_id: str, advice: dict, *, now=None,
            ttl_s: int = DEFAULT_TTL_S) -> dict:
    """Publish one device-scoped advice document. Returns the written document."""
    device_id = _device(device_id)
    now = int(time.time() if now is None else now)
    ttl = _ttl(ttl_s)
    settings = app_settings(advice.get("settings") if isinstance(advice, dict) else None)
    bound = device_advice_digest(device_id, advice)
    directory = _prepare(directory)
    path = directory / (device_id + ".json")
    previous = _previous(path)
    directive = dedupe_key(device_id, {"decision": advice.get("decision"),
                                       "reason_code": advice.get("reason_code"),
                                       "settings": settings})
    ledger = {"key": directive, "first_seen_unix": now, "seen": 1, "repeat": False}
    if isinstance(previous, dict):
        old = previous.get("dedupe")
        if isinstance(old, dict) and old.get("key") == directive:
            first, seen = old.get("first_seen_unix"), old.get("seen")
            if type(first) is int and 0 <= first <= now and type(seen) is int and 1 <= seen < 10 ** 9:
                ledger = {"key": directive, "first_seen_unix": first,
                          "seen": seen + 1, "repeat": True}
    at_unix = advice.get("at_unix") if isinstance(advice, dict) else None
    doc = {
        "schema": SCHEMA,
        "device_id": device_id,
        "decision": advice["decision"],
        "reason_code": advice["reason_code"],
        "deterministic": True,
        "token_cost": 0,
        "facts_digest": advice["facts_digest"],
        "advice_digest": advice["digest"],
        "digest": bound,
        "settings": settings,
        "at_unix": int(at_unix) if type(at_unix) is int and at_unix > 0 else now,
        "issued_at_unix": now,
        "expires_at_unix": now + ttl,
        "ttl_s": ttl,
        "dedupe": ledger,
        "effect": {"surface": SURFACE, "device_scope": True, "system_settings": False,
                   "policy_deltas": "NOT_WRITTEN", "vpp_phase": VPP_PHASE,
                   "flag": VPP_FLAG, "flag_default": VPP_FLAG_DEFAULT},
    }
    _write(path, doc)
    _prune(directory, now)
    return doc


def _prune(directory, now: int) -> None:
    """Bounded housekeeping: keep the newest KEEP_FILES, drop only old ones."""
    try:
        rows = sorted((p for p in directory.glob("*.json") if p.is_file()),
                      key=lambda p: p.stat().st_mtime, reverse=True)
    except OSError:  # pragma: no cover - deployment dependent
        return
    for path in rows[KEEP_FILES:]:
        try:
            if now - int(path.stat().st_mtime) > KEEP_S:
                path.unlink()
        except OSError:  # pragma: no cover - deployment dependent
            pass


def load(directory, device_id: str, *, now=None) -> tuple:
    """Return (FRESH|STALE|ABSENT, document). Raises PublicationError on tamper."""
    device_id = _device(device_id)
    now = int(time.time() if now is None else now)
    try:
        raw = _read(Path(directory) / (device_id + ".json"))
    except FileNotFoundError:
        return ABSENT, None
    try:
        doc = json.loads(raw)
    except (ValueError, TypeError) as exc:
        raise PublicationError("json") from exc
    doc = _validate(doc, device_id)
    if now >= doc["expires_at_unix"]:
        return STALE, None
    if doc["issued_at_unix"] > now + 5:
        raise PublicationError("future publication")
    return FRESH, doc


def receipt(doc: dict, *, now=None) -> dict:
    """Explicit projection for the device. New publication fields never leak."""
    now = int(time.time() if now is None else now)
    if not isinstance(doc, dict) or doc.get("schema") != SCHEMA:
        raise PublicationError("schema")
    ttl = max(0, int(doc["expires_at_unix"]) - now)
    ledger = doc["dedupe"]
    return {
        "schema": SCHEMA_RECEIPT,
        "state": FRESH,
        "device_id": doc["device_id"],
        "decision": doc["decision"],
        "reason_code": doc["reason_code"],
        "deterministic": True,
        "token_cost": 0,
        "facts_digest": doc["facts_digest"],
        "advice_digest": doc["advice_digest"],
        "digest": doc["digest"],
        "at_unix": doc["at_unix"],
        "issued_at_unix": doc["issued_at_unix"],
        "expires_at_unix": doc["expires_at_unix"],
        "ttl_s": ttl,
        "ttl_total_s": doc["ttl_s"],
        "dedupe": {"key": ledger["key"], "repeat": ledger["repeat"],
                   "seen": ledger["seen"], "first_seen_unix": ledger["first_seen_unix"]},
        "settings_scope": "app_level",
        "settings_namespace": NAMESPACE,
        "allowed_settings": sorted(APP_SETTINGS),
        "settings": dict(doc["settings"]),
        "effect": dict(doc["effect"]),
    }


def nodata(reason: str) -> dict:
    """The N/D answer: no directive for this device, never a partial one."""
    if reason not in (REASON_ABSENT, REASON_STALE):
        raise PublicationError("reason")
    return {"schema": SCHEMA_ND, "state": "N/D", "reason": reason,
            "device_id": None, "ttl_s": 0, "digest": None,
            "settings_scope": "app_level", "settings": {},
            "effect": {"policy_deltas": "NOT_WRITTEN", "system_settings": False,
                       "vpp_phase": VPP_PHASE, "flag": VPP_FLAG,
                       "flag_default": VPP_FLAG_DEFAULT}}


def assert_vpp_disabled(env=None) -> None:
    """Phase 2 is documented, not implemented: refuse to run with the flag on."""
    env = os.environ if env is None else env
    value = str(env.get(VPP_FLAG, VPP_FLAG_DEFAULT)).strip()
    if value not in ("", "0"):
        raise RuntimeError(f"{VPP_FLAG}={value}: VPP write is phase 2 and is not implemented")
