#!/usr/bin/env python3
"""APE Quality Brain — deterministic policy core (settings only).

The brain observes bounded facts and returns an Advice. It never edits,
repairs or rewrites a module: its only output is a decision plus an allow-listed
settings object. An LLM (separate adapter) may only classify one unclassified
event inside a hard token budget; the deterministic core always decides.

Facts and advice are canonical JSON and carry a digest, so the same facts always
produce the same advice (idempotent).
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path

SCHEMA_FACTS = "ape.brain.facts/1"
SCHEMA_ADVICE = "ape.brain.advice/1"
SCHEMA_BUDGET = "ape.brain.budget/1"

DECISIONS = ("HOLD", "OBSERVE", "RAISE_BUFFER", "RETRY_BACKOFF", "FAILOVER_TS",
             "FAILOVER_SOURCE", "DOWNGRADE_PROFILE", "RECOVER_ZAP",
             "HOLD_AUDIO_ROUTE", "HOLD_NATIVE", "SURFACE_ERROR", "TRIAGE")

# Only these settings may leave the brain. Anything else is rejected.
SETTINGS_ALLOWLIST = {
    "profile_id": (str, r"P[0-5](?:\.5)?"),
    "buffer_target_ms": (int, (0, 900000)),
    "guard_enabled": (bool, None),
    "retry_attempts": (int, (0, 5)),
    "retry_backoff_ms": (int, (0, 60000)),
    "zap_max_attempts": (int, (0, 3)),
    "zap_window_s": (int, (1, 120)),
    "osd_state": (str, r"[A-Z_]{1,32}"),
    "player_hint": (str, r"(?:ape|ott|native)"),
}

_AUDIO_ROUTE = re.compile(
    r"(bluetooth|a2dp|audio\s*route|audio\s*por|dispositivo\s*de\s*audio)", re.I)
_URL = re.compile(r"https?://[^\s\"']+", re.I)
_SECRET_KEYS = re.compile(r"(token|secret|password|authorization|cookie|bearer)", re.I)
_FORBIDDEN_KEY = re.compile(r"(token_hash|credential|api[_-]?key)", re.I)
# t41/B5: the device mirror adds `at_unix` to its facts. Facts are clock-free on
# the server too (the clock lives in the advice and in the service view), so the
# key is stripped before digesting: the digest must not change second to second.
CLOCK_FACT_KEYS = frozenset({"at_unix"})
# t41/B4: a measurement older than this is stale for the brain (same 30 s as the
# OTT view). Stale facts never raise/retry: they observe and declare it.
DEFAULT_MEASUREMENT_TTL_S = 30


class BrainError(ValueError):
    """Invalid facts, decision or settings."""


def _status(value) -> int | None:
    return value if isinstance(value, int) and 0 <= value <= 599 else None


def _is_4xx(status) -> bool:
    return isinstance(status, int) and 400 <= status <= 499


def _is_2xx(status) -> bool:
    return isinstance(status, int) and 200 <= status <= 299


def _is_5xx(status) -> bool:
    """t41/B2: 5xx is classified (TRIAGE) but no recovery is promised."""
    return isinstance(status, int) and 500 <= status <= 599


def sanitize(text) -> str:
    """Remove URLs from free text; the brain never needs a provider URL."""
    if not isinstance(text, str):
        return ""
    return _URL.sub("[url]", text)[:240]


def sanitize_facts(facts: dict) -> dict:
    """Recursively drop credential-looking keys and strip URLs from strings."""
    if not isinstance(facts, dict):
        raise BrainError("facts")
    out = {}
    for key, value in facts.items():
        if not isinstance(key, str) or _SECRET_KEYS.search(key) or _FORBIDDEN_KEY.search(key):
            continue
        if key in CLOCK_FACT_KEYS:  # t41/B5: facts are clock-free
            continue
        if isinstance(value, dict):
            out[key] = sanitize_facts(value)
        elif isinstance(value, list):
            out[key] = [sanitize(v) if isinstance(v, str) else v for v in value[:32]]
        elif isinstance(value, str):
            out[key] = sanitize(value)
        elif isinstance(value, (int, float, bool)) or value is None:
            out[key] = value
    return out


def canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def digest(obj) -> str:
    return hashlib.sha256(canonical(obj).encode("utf-8")).hexdigest()


def validate_settings(settings: dict) -> dict:
    if settings is None:
        return {}
    if not isinstance(settings, dict):
        raise BrainError("settings")
    out = {}
    for key, value in settings.items():
        spec = SETTINGS_ALLOWLIST.get(key)
        if spec is None:
            raise BrainError(f"setting not allowed: {key}")
        kind, bound = spec
        if kind is bool:
            if type(value) is not bool:
                raise BrainError(key)
        elif kind is int:
            if type(value) is not int or not (bound[0] <= value <= bound[1]):
                raise BrainError(key)
        else:
            if not isinstance(value, str) or (bound and not re.fullmatch(bound, value)):
                raise BrainError(key)
        out[key] = value
    return out


def _facts(facts: dict) -> dict:
    clean = sanitize_facts(facts)
    if clean.get("schema") not in (None, SCHEMA_FACTS):
        raise BrainError("schema")
    return clean


def contract_violations(facts: dict) -> list:
    """Terms of the facts contract this document breaks (empty = clean).

    t41/B5: the contract is "facts sin reloj". `at_unix` is stripped by
    `_facts`, so the digest stays stable; this helper reports the violation
    so a producer can be fixed instead of silently accepted.
    """
    found = []

    def walk(node, path=""):
        if isinstance(node, dict):
            for key, value in node.items():
                if key in CLOCK_FACT_KEYS:
                    found.append(f"{path}{key}:clock")
                walk(value, f"{path}{key}.")
        elif isinstance(node, list):
            for index, value in enumerate(node[:32]):
                walk(value, f"{path}{index}.")

    walk(facts)
    if isinstance(facts, dict) and facts.get("schema") not in (None, SCHEMA_FACTS):
        found.append("schema")
    return found


def advise(facts: dict, *, now: float | None = None) -> dict:
    """Deterministic advice. Same facts -> same decision, reason and settings."""
    source = _facts(facts)
    at_unix = int(now if now is not None else time.time())
    playback = str(source.get("playback") or "UNKNOWN").upper()
    publication = source.get("publication") or {}
    session = source.get("session") or {}
    probe = source.get("probe") or {}
    player = source.get("player") or {}
    profile = source.get("profile") or {}
    buffer_ms = publication.get("buffer_ms")
    fresh = publication.get("measurement_fresh") is True
    floor = source.get("buffer_floor_ms")
    if type(floor) is not int or floor < 0:
        floor = None
    attempt = source.get("attempt")
    if type(attempt) is not int or attempt < 0:
        attempt = 0
    error = str(session.get("error") or player.get("error") or "")
    published_at = publication.get("updated_at_unix")
    age_s = (max(0, at_unix - published_at)
             if type(published_at) is int and published_at > 0 else None)
    stale = age_s is not None and age_s > DEFAULT_MEASUREMENT_TTL_S

    decision, reason, settings = "HOLD", "STEADY", {}
    if player.get("freeze") is True:
        decision, reason = "RECOVER_ZAP", "FREEZE_DETECTED"
        settings = {"guard_enabled": True, "zap_max_attempts": 2, "zap_window_s": 30}
    elif stale:
        # t41/B4: la frescura se envejece con el reloj del servidor. Un estado
        # viejo no manda subir buffer ni reintentar: se observa y se declara.
        decision, reason = "OBSERVE", "STALE_MEASUREMENT"
    elif playback in ("PLAYING", "ACTIVE"):
        if not fresh:
            decision, reason = "OBSERVE", "NO_FRESH_MEASUREMENT"
        elif isinstance(buffer_ms, int) and floor is not None and buffer_ms < floor:
            decision, reason = "RAISE_BUFFER", "BUFFER_BELOW_FLOOR"
            settings = {"buffer_target_ms": floor}
        else:
            decision, reason = "HOLD", "STEADY"
    elif playback in ("INACTIVE", "ERROR", "UNKNOWN", "PAUSED", "BUFFERING"):
        if error and _AUDIO_ROUTE.search(error):
            decision, reason = "HOLD_AUDIO_ROUTE", "AUDIO_ROUTE_ERROR"
            settings = {"osd_state": "AUDIO_ROUTE"}
        elif (_is_5xx(probe.get("manifest_status")) or _is_5xx(probe.get("segment_status"))
                or _is_5xx(probe.get("ts_status"))):
            # t41/B2: 5xx se CLASIFICA (TRIAGE). No hay reintento ni failover
            # cableados en la 700: no se emiten settings que prometan recuperacion.
            decision, reason = "TRIAGE", "UPSTREAM_5XX"
        elif _is_4xx(probe.get("segment_status")) and _is_2xx(probe.get("ts_status")):
            decision, reason = "FAILOVER_TS", "HLS_CHAIN_UNPLAYABLE"
            settings = {"retry_attempts": 1, "retry_backoff_ms": 500}
        elif _is_4xx(probe.get("segment_status")) or _is_4xx(probe.get("manifest_status")):
            if attempt < 2:
                decision, reason = "RETRY_BACKOFF", "SOURCE_4XX"
                settings = {"retry_attempts": 2, "retry_backoff_ms": 1000 * (2 ** attempt)}
            else:
                decision, reason = "FAILOVER_SOURCE", "SOURCE_4XX_PERSISTENT"
                settings = {"retry_attempts": 1, "retry_backoff_ms": 2000}
        elif error:
            decision, reason = "TRIAGE", "UNCLASSIFIED_ERROR"
        elif not fresh:
            decision, reason = "OBSERVE", "NO_FRESH_MEASUREMENT"
        else:
            decision, reason = "HOLD", "INACTIVE_STEADY"
    else:
        decision, reason = "OBSERVE", "UNKNOWN_PLAYBACK_STATE"

    if decision not in DECISIONS:
        raise BrainError("decision")
    body = {"schema": SCHEMA_ADVICE, "at_unix": at_unix, "decision": decision,
            "reason_code": reason, "deterministic": True, "token_cost": 0,
            "facts_digest": digest(source),
            "evidence": _evidence(decision, source),
            "settings": validate_settings(settings)}
    body["digest"] = digest({k: body[k] for k in
                             ("decision", "reason_code", "facts_digest", "settings")})
    return body


def _evidence(decision: str, facts: dict) -> list:
    out = ["playback"]
    for key in ("publication", "probe", "session", "player", "profile"):
        value = facts.get(key)
        if isinstance(value, dict):
            out.extend(f"{key}.{name}" for name in value)
    return out[:16]


def reachability(facts: dict, *, now: float | None = None) -> dict:
    """t41/B3 (F-2): qué decisiones puede alcanzar el productor vivo, y cuáles N/D.

    El servicio no inventa `probe`/`player.freeze`: con el productor de hoy esas
    ramas no se alcanzan. En vez de presentarlas como operativas, se declaran
    N/D con una razón. `_measurement` viaja en el mismo bloque para que la edad
    del hecho sea explícita (t41/B4).
    """
    source = _facts(facts)
    at_unix = int(now if now is not None else time.time())
    probe = source.get("probe") or {}
    player = source.get("player") or {}
    publication = source.get("publication") or {}
    published_at = publication.get("updated_at_unix")
    age_s = (max(0, at_unix - published_at)
             if type(published_at) is int and published_at > 0 else None)
    stale = age_s is not None and age_s > DEFAULT_MEASUREMENT_TTL_S

    def measured(key: str) -> bool:
        return isinstance(probe.get(key), int)

    out = {}

    def mark(decision: str, ok: bool, reason: str | None = None) -> None:
        out[decision] = {"state": "reachable"} if ok else {"state": "N/D", "reason": reason}

    mark("HOLD", True)
    mark("OBSERVE", True)
    mark("TRIAGE", True)
    mark("HOLD_AUDIO_ROUTE", True)
    mark("RAISE_BUFFER",
         isinstance(publication.get("buffer_ms"), int)
         and type(source.get("buffer_floor_ms")) is int,
         "BUFFER_NOT_MEASURED")
    mark("RECOVER_ZAP", isinstance(player.get("freeze"), bool),
         "PLAYER_FREEZE_NOT_MEASURED")
    source_seen = measured("manifest_status") or measured("segment_status")
    mark("RETRY_BACKOFF", source_seen, "PROBE_NOT_MEASURED")
    mark("FAILOVER_TS", source_seen and measured("ts_status"), "PROBE_NOT_MEASURED")
    mark("FAILOVER_SOURCE", source_seen, "PROBE_NOT_MEASURED")
    mark("DOWNGRADE_PROFILE", False, "NOT_IMPLEMENTED")
    mark("HOLD_NATIVE", False, "LLM_TRIAGE_ONLY")
    mark("SURFACE_ERROR", False, "GATE_ONLY")
    out["_measurement"] = {"age_s": age_s, "ttl_s": DEFAULT_MEASUREMENT_TTL_S,
                           "stale": stale}
    return out


def estimate_tokens(text: str) -> int:
    return (len(text) + 3) // 4


# t41/B6: the LLM boundary. Device id, IPs, absolute paths and URLs never leave
# the host; the platform block (device state, paths, IPs) is excluded entirely.
_IPV4 = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
_ABS_PATH = re.compile(r"/(?:var|opt|etc|home|root|srv|data|usr)/[^\s\"']*")
_HEX_ID = re.compile(r"\b[a-f0-9]{16,64}\b", re.I)
LLM_PRIVACY = {"platform": "excluded", "device_id": "redacted",
               "paths": "redacted", "ips": "redacted", "urls": "redacted"}


def _redact_for_llm(value):
    if isinstance(value, dict):
        return {key: ("[device]" if key == "device_id" else _redact_for_llm(item))
                for key, item in value.items()}
    if isinstance(value, list):
        return [_redact_for_llm(item) for item in value[:32]]
    if isinstance(value, str):
        return _IPV4.sub("[ip]", _ABS_PATH.sub("[path]", _HEX_ID.sub("[id]", value)))
    return value


def build_llm_prompt(facts: dict, advice_doc: dict, master: dict | None = None,
                     *, max_chars: int = 24000) -> str:
    """Sanitized prompt. No URLs, no credentials, capped."""
    summary = {}
    if isinstance(master, dict):
        summary = {"profiles": master.get("counts", {}).get("profiles"),
                   "variants": master.get("counts", {}).get("stage_variants"),
                   "norms": master.get("counts", {}).get("norms")}
    clean = dict(_facts(facts))
    clean.pop("platform", None)  # t41/B6: platform never crosses the LLM boundary
    payload = {"task": "classify this unclassified OTT playback event and propose "
                       "only allow-listed settings; never touch modules",
               "master": summary,
               "facts": _redact_for_llm(clean),
               "privacy": LLM_PRIVACY,
               "deterministic_advice": {k: advice_doc.get(k) for k in
                                        ("decision", "reason_code", "settings")},
               "allowlist": sorted(SETTINGS_ALLOWLIST)}
    text = canonical(payload)
    return text[:max_chars]


class Budget:
    """Deterministic token governor persisted as JSON (atomic, private)."""

    def __init__(self, path=None, *, daily_tokens: int = 40000,
                 daily_calls: int = 60, cooldown_s: int = 300,
                 clock=time.time):
        self.path = Path(path) if path else None
        self.daily_tokens = int(daily_tokens)
        self.daily_calls = int(daily_calls)
        self.cooldown_s = int(cooldown_s)
        self.clock = clock
        self.doc = {"schema": SCHEMA_BUDGET, "day": "", "calls": 0,
                    "tokens": 0, "last_digest": None, "last_at": 0,
                    "digests": {}}
        self._load()

    def _today(self) -> str:
        return time.strftime("%Y-%m-%d", time.gmtime(self.clock()))

    def _roll(self) -> None:
        day = self._today()
        if self.doc.get("day") != day:
            self.doc.update({"day": day, "calls": 0, "tokens": 0, "digests": {}})

    def _load(self) -> None:
        if self.path and self.path.is_file():
            try:
                doc = json.loads(self.path.read_text(encoding="utf-8"))
                if doc.get("schema") == SCHEMA_BUDGET:
                    self.doc.update(doc)
            except (OSError, ValueError):
                pass
        self._roll()

    def save(self) -> None:
        if not self.path:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        tmp = self.path.with_name(self.path.name + ".tmp")
        tmp.write_text(json.dumps(self.doc, sort_keys=True, separators=(",", ":")),
                       encoding="utf-8")
        tmp.chmod(0o600)
        tmp.replace(self.path)

    def allow(self, facts_digest: str, tokens: int) -> tuple:
        self._roll()
        now = self.clock()
        last = self.doc.get("digests", {}).get(facts_digest)
        if isinstance(last, (int, float)) and now - last < self.cooldown_s:
            return False, "COOLDOWN"
        if self.doc["calls"] + 1 > self.daily_calls:
            return False, "DAILY_CALLS"
        if self.doc["tokens"] + max(0, tokens) > self.daily_tokens:
            return False, "DAILY_TOKENS"
        return True, "OK"

    def spend(self, facts_digest: str, tokens: int) -> None:
        self._roll()
        self.doc["calls"] = int(self.doc.get("calls", 0)) + 1
        self.doc["tokens"] = int(self.doc.get("tokens", 0)) + max(0, int(tokens))
        self.doc["last_digest"] = facts_digest
        self.doc["last_at"] = int(self.clock())
        digests = self.doc.setdefault("digests", {})
        digests[facts_digest] = self.clock()
        # Keep the digest ring small and deterministic.
        if len(digests) > 128:
            for key in sorted(digests, key=lambda k: digests[k])[:-128]:
                digests.pop(key, None)
        self.save()

    def view(self) -> dict:
        self._roll()
        return {"schema": SCHEMA_BUDGET, "day": self.doc["day"],
                "calls": self.doc["calls"], "tokens": self.doc["tokens"],
                "limits": {"daily_tokens": self.daily_tokens,
                           "daily_calls": self.daily_calls,
                           "cooldown_s": self.cooldown_s},
                "remaining_tokens": max(0, self.daily_tokens - self.doc["tokens"]),
                "remaining_calls": max(0, self.daily_calls - self.doc["calls"])}


def govern(advice_doc: dict, budget: Budget, *, tokens: int) -> dict:
    """Apply the LLM gate. Only TRIAGE may consult the model; else deterministic."""
    out = dict(advice_doc)
    allowed, why = (False, "NOT_TRIAGE")
    if advice_doc.get("decision") == "TRIAGE":
        allowed, why = budget.allow(advice_doc.get("facts_digest", ""), tokens)
    out["llm_allowed"] = bool(allowed)
    out["llm_reason"] = why
    if advice_doc.get("decision") == "TRIAGE" and not allowed:
        out["decision"] = "SURFACE_ERROR"
        out["reason_code"] = f"LLM_{why}"
    return out
