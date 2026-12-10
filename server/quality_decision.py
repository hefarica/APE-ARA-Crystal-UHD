#!/usr/bin/env python3
"""APE Quality Decision — deterministic VPS/API decision over the s5 policy.

This module is the read-only decision core that a future `GET
/ape/ott/aure-http-config` route (s6) can call. It does not serve HTTP, write
settings, contact a provider or claim that OTT applied anything: it validates a
directive document against the versioned policy/contract of s5 and emits one
deterministic decision with explicit, closed claims.

What is validated
-----------------
  - policy version/digest and contract digest (the s5 artefacts);
  - directive schema, digest, profile and variant against the contract
    (`perfil_def` + `etapa` variants, and the `HTTP_12P` variant);
  - receiver capabilities: track/fps caps, HDR support and known codecs
    (a profile that exceeds them is DENIED, never silently downgraded);
  - freshness: issue/expiry/now, skew and TTL bounds;
  - security: installation/device scope, GET/https/no-query transport,
    app-level settings allowlist, forbidden system keys, no VPP write and no
    `policy_deltas` write;
  - UA API and UA Content separately, each with the s7 regex and distinct;
  - AURE delivery proof: 204 + `ape.ott.http-config/1` + the five headers once
    each with exact values. Only then is `config_delivery_to_aure = VERIFIED`.

What is never claimed
---------------------
`ott_application`, `filter_application` and `player_application` stay
`NOT_CLAIMED` in every decision. Receiving configuration is not applying it in
OTT; G5a/A7 remain pending.

The same input always produces the same canonical output and digest.
"""

from __future__ import annotations

import copy
import hashlib
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "server"))

import channel_master as cm  # noqa: E402
import quality_brain as qb  # noqa: E402
import quality_directive as qd  # noqa: E402

INPUT_SCHEMA = "ape.quality.decision-input/1"
DIRECTIVE_SCHEMA = "ape.quality.directive/1"
DECISION_SCHEMA = "ape.quality.decision/1"

DECISIONS = ("ALLOW", "DENY")
DELIVERY_STATES = ("VERIFIED", "NOT_VERIFIED", "REFUSED")

HTTP_CONFIG_SCHEMA = "ape.ott.http-config/1"
HTTP_CONFIG_HEADERS = (
    "X-APE-Config-Revision",
    "X-APE-Profile",
    "X-APE-User-Agent-API",
    "X-APE-User-Agent-Content",
    "X-APE-Lab-Rev",
)
UA_PATTERN = re.compile(r"APE-Lab-[A-Za-z0-9.-]+/[0-9][A-Za-z0-9.-]*")
REVISION_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,31}")
DEVICE_PATTERN = re.compile(r"[a-f0-9]{32}")
PROFILE_PATTERN = re.compile(r"P[0-5](?:\.5)?")
KNOWN_CODECS = ("hvc1", "hev1", "av01", "avc1", "avc3", "h265", "hevc", "av1",
                "h264")
HDR_CODECS = ("hvc1", "hev1", "h265", "hevc", "av01", "av1")
FORBIDDEN_SETTING_PREFIXES = ("pq_", "ai_", "aipq_", "aisr_", "com.amazon.tv.")
FORBIDDEN_SETTING_KEYS = ("match_content_frame_rate", "hdr_conversion_mode")
FATAL_SECURITY_CODES = {
    "AUTH_REJECTED", "AUTH_DEVICE_MISMATCH", "TRANSPORT_REJECTED",
}


class DecisionError(ValueError):
    """An input that cannot be evaluated deterministically."""


def canonical(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")


def digest(obj) -> str:
    return hashlib.sha256(canonical(obj)).hexdigest()


def _is_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_bool(value) -> bool:
    return type(value) is bool


def _sha256_file(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class Engine:
    """Validated s5 policy/contract plus the deterministic decision function."""

    def __init__(self, policy: dict | None = None, contract: dict | None = None,
                 *, policy_path: pathlib.Path = qd.POLICY_PATH,
                 contract_path: pathlib.Path = qd.CONTRACT_PATH):
        self.policy_path = pathlib.Path(policy_path)
        self.contract_path = pathlib.Path(contract_path)
        self.policy = policy if policy is not None else qd.load_policy(
            self.policy_path)
        self.contract = (contract if contract is not None
                         else qd.load_contract(self.contract_path, self.policy))
        self.policy = qd.validate_policy(self.policy)
        self.contract = qd.validate_contract(self.contract, self.policy)
        self.policy_digest = qd.policy_digest(self.policy)
        self.contract_digest = _sha256_file(self.contract_path)
        self.profile_meta = cm.profiles()
        self.variants = self._variant_index()
        self.http_variants = {
            profile: sorted(rows["http"]) for profile, rows in self.variants.items()
        }

    def _variant_index(self) -> dict:
        index = {profile: {"perfil": set(), "etapa": set(), "http": set()}
                 for profile in cm.PROFILE_IDS}
        for entry in self.contract["entries"]:
            profile = entry["profile"]
            if profile not in index:
                continue
            kind = entry["kind"]
            if kind == "perfil_def":
                index[profile]["perfil"].add(entry["variant"])
            elif kind == "etapa":
                index[profile]["etapa"].add(entry["variant"])
            elif kind == "http_perfil":
                index[profile]["http"].add(entry["variant"])
        return {profile: {key: sorted(values) for key, values in rows.items()}
                for profile, rows in index.items()}

    # -- helpers ---------------------------------------------------------
    @staticmethod
    def _directive_digest(directive: dict) -> str:
        body = {key: value for key, value in directive.items() if key != "digest"}
        return digest(body)

    def _expected_headers(self, directive: dict) -> dict:
        return {
            "X-APE-Config-Revision": directive.get("config_revision"),
            "X-APE-Profile": directive.get("profile"),
            "X-APE-User-Agent-API": directive.get("ua_api"),
            "X-APE-User-Agent-Content": directive.get("ua_content"),
            "X-APE-Lab-Rev": directive.get("lab_rev"),
        }

    @staticmethod
    def _setting_forbidden(key: str) -> bool:
        lowered = key.lower()
        return (lowered.startswith(FORBIDDEN_SETTING_PREFIXES)
                or lowered in FORBIDDEN_SETTING_KEYS)

    # -- main decision ---------------------------------------------------
    def decide(self, document: dict) -> dict:
        if not isinstance(document, dict):
            raise DecisionError("decision input must be an object")
        reasons: list[dict] = []

        def block(code: str, detail: str = "") -> None:
            reasons.append({"code": code, "severity": "block",
                            "detail": str(detail)[:240]})

        def note(code: str, detail: str = "") -> None:
            reasons.append({"code": code, "severity": "info",
                            "detail": str(detail)[:240]})

        policy_in = document.get("policy") if isinstance(document.get("policy"),
                                                          dict) else {}
        contract_in = document.get("contract") if isinstance(
            document.get("contract"), dict) else {}
        directive = document.get("directive") if isinstance(
            document.get("directive"), dict) else {}
        facts = document.get("facts") if isinstance(document.get("facts"),
                                                    dict) else {}
        request = document.get("request") if isinstance(document.get("request"),
                                                         dict) else {}

        if document.get("schema") != INPUT_SCHEMA:
            block("INPUT_SCHEMA", "ape.quality.decision-input/1 required")
        if not isinstance(document.get("directive"), dict):
            block("DIRECTIVE_MISSING", "directive object required")
        if not isinstance(document.get("facts"), dict):
            block("FACTS_MISSING", "facts object required")

        # 1. versioned policy/contract binding
        if policy_in.get("version") != self.policy["policy_version"]:
            block("POLICY_VERSION_MISMATCH",
                  f"expected {self.policy['policy_version']}")
        if policy_in.get("digest") != self.policy_digest:
            block("POLICY_DIGEST_MISMATCH", f"expected {self.policy_digest}")
        if contract_in.get("digest") != self.contract_digest:
            block("CONTRACT_DIGEST_MISMATCH", f"expected {self.contract_digest}")

        # 2. directive identity and digest
        profile = directive.get("profile")
        variant = directive.get("variant")
        if directive.get("schema") != DIRECTIVE_SCHEMA:
            block("DIRECTIVE_SCHEMA", "ape.quality.directive/1 required")
        if directive.get("digest") != self._directive_digest(directive):
            block("DIRECTIVE_DIGEST_MISMATCH", "directive digest does not match")
        meta = self.profile_meta.get(profile) if isinstance(profile, str) else None
        if meta is None:
            block("DIRECTIVE_PROFILE_UNKNOWN", repr(profile))
        if isinstance(profile, str) and profile in self.variants:
            if variant not in self.variants[profile]["perfil"] or \
                    variant not in self.variants[profile]["etapa"]:
                block("DIRECTIVE_VARIANT_UNKNOWN", repr(variant))
            http_variant = directive.get("http_variant")
            if http_variant is not None:
                if http_variant not in self.variants[profile]["http"]:
                    block("DIRECTIVE_VARIANT_UNKNOWN", repr(http_variant))
            elif len(self.http_variants.get(profile, [])) != 1:
                block("DIRECTIVE_VARIANT_UNKNOWN", "HTTP_12P variant ambiguous")
        if request:
            if request.get("profile") not in (None, profile):
                block("REQUEST_DIRECTIVE_MISMATCH", "request profile")
            if request.get("variant") not in (None, variant):
                block("REQUEST_DIRECTIVE_MISMATCH", "request variant")

        # 3. receiver capabilities (never a silent downgrade)
        caps = facts.get("capabilities") if isinstance(
            facts.get("capabilities"), dict) else {}
        capability_view = {}
        if meta is not None:
            width, height = (int(part) for part in meta.track.split("x"))
            fps = int(meta.fps)
            cls = str(meta.cls)
            capability_view = {"profile_track": meta.track, "profile_fps": fps,
                               "profile_class": cls}
            max_w, max_h = caps.get("max_width"), caps.get("max_height")
            max_fps = caps.get("max_fps")
            hdr = caps.get("hdr")
            codecs = caps.get("codecs")
            if not (_is_int(max_w) and _is_int(max_h) and _is_int(max_fps)):
                block("CAPABILITIES_INVALID", "max_width/max_height/max_fps ints")
            elif width > max_w or height > max_h:
                block("CAPABILITY_HEIGHT_EXCEEDED",
                      f"{meta.track} > {max_w}x{max_h}")
            elif fps > max_fps:
                block("CAPABILITY_FPS_EXCEEDED", f"{fps} > {max_fps}")
            if not _is_bool(hdr):
                block("CAPABILITIES_INVALID", "hdr boolean required")
            elif "HDR" in cls.upper() and not hdr:
                block("CAPABILITY_HDR_UNSUPPORTED", cls)
            if not isinstance(codecs, list) or not codecs or \
                    any(not isinstance(codec, str) or codec not in KNOWN_CODECS
                        for codec in codecs):
                block("CAPABILITY_CODECS_UNKNOWN", repr(codecs))
            else:
                if "HDR" in cls.upper() and not any(
                        codec in HDR_CODECS for codec in codecs):
                    block("CAPABILITY_CODECS_UNKNOWN",
                          "HDR profile needs hevc/av1")
            capability_view.update({
                "max_width": max_w, "max_height": max_h, "max_fps": max_fps,
                "hdr_supported": hdr, "codecs": codecs,
                "hdr_required": "HDR" in cls.upper(),
            })

        # 4. freshness
        issued = directive.get("issued_at_unix")
        expires = directive.get("expires_at_unix")
        now = facts.get("now_unix")
        limits = facts.get("limits") if isinstance(facts.get("limits"),
                                                    dict) else {}
        max_skew = limits.get("max_skew_s", 5)
        max_ttl = limits.get("max_ttl_s", 300)
        freshness = {}
        if not (_is_int(issued) and _is_int(expires) and _is_int(now)):
            block("FRESHNESS_INVALID", "issued/expires/now must be integers")
        elif not (_is_int(max_skew) and 0 <= max_skew <= 60
                  and _is_int(max_ttl) and 1 <= max_ttl <= 900):
            block("FRESHNESS_INVALID", "limits out of range")
        else:
            ttl = expires - issued
            freshness = {"now_unix": now, "issued_at_unix": issued,
                         "expires_at_unix": expires, "ttl_s": ttl,
                         "age_s": now - issued, "max_skew_s": max_skew,
                         "max_ttl_s": max_ttl}
            if expires <= issued:
                block("FRESHNESS_EXPIRES_BEFORE_ISSUED", f"{issued}..{expires}")
            if ttl > max_ttl:
                block("FRESHNESS_TTL_EXCEEDED", f"{ttl}s > {max_ttl}s")
            if now > expires:
                block("FRESHNESS_STALE", f"now={now} > expires={expires}")
            elif issued > now + max_skew:
                block("FRESHNESS_FUTURE", f"issued={issued} > now+skew")

        # 5. security
        auth = facts.get("auth") if isinstance(facts.get("auth"), dict) else {}
        transport = facts.get("transport") if isinstance(
            facts.get("transport"), dict) else {}
        effects = facts.get("effects") if isinstance(facts.get("effects"),
                                                      dict) else {}
        security_view = {"auth": "rejected", "transport": "rejected"}
        device_id = auth.get("device_id")
        header_id = auth.get("header_device_id")
        if (auth.get("credential_present") is not True
                or auth.get("kind") != "installation"
                or auth.get("scope") != "device"):
            block("AUTH_REJECTED", "installation/device credential required")
        elif not (isinstance(device_id, str) and DEVICE_PATTERN.fullmatch(device_id)
                  and isinstance(header_id, str) and DEVICE_PATTERN.fullmatch(header_id)):
            block("AUTH_REJECTED", "device ids must be 32 lowercase hex")
        elif device_id != header_id:
            block("AUTH_DEVICE_MISMATCH", "device header does not match scope")
        else:
            security_view["auth"] = "installation/device"
        if transport.get("method") != "GET" or \
                transport.get("scheme") != "https" or \
                transport.get("query") is not False:
            block("TRANSPORT_REJECTED", "GET/https/no-query required")
        else:
            security_view["transport"] = "GET/https/no-query"
        for key in ("vpp_write", "policy_deltas_write", "system_settings_write"):
            if effects.get(key) is not False:
                block("EFFECTS_FORBIDDEN",
                      f"{key} must be false (no system write)")
        security_view["effects"] = {
            "vpp_write": effects.get("vpp_write") is True,
            "policy_deltas_write": effects.get("policy_deltas_write") is True,
            "system_settings_write": effects.get("system_settings_write") is True,
        }
        settings = directive.get("settings", {})
        if not isinstance(settings, dict):
            block("SETTINGS_INVALID", "settings object required")
            settings = {}
        for key in settings:
            if not isinstance(key, str) or self._setting_forbidden(key):
                block("SETTINGS_FORBIDDEN_KEY", str(key)[:64])
        try:
            clean_settings = qb.validate_settings(settings)
        except qb.BrainError as exc:
            block("SETTINGS_INVALID", str(exc)[:120])
            clean_settings = {}
        if "profile_id" in clean_settings and clean_settings["profile_id"] != profile:
            block("SETTINGS_PROFILE_MISMATCH", clean_settings["profile_id"])
        security_view["settings"] = dict(sorted(clean_settings.items()))

        # 6. UA API and UA Content stay separate (s7 contract)
        ua_api = directive.get("ua_api")
        ua_content = directive.get("ua_content")
        ua_view = {"api": ua_api if isinstance(ua_api, str) else None,
                   "content": ua_content if isinstance(ua_content, str) else None,
                   "mode": "separate"}
        if not isinstance(ua_api, str) or not ua_api:
            block("UA_MISSING_API", "ua_api required")
        if not isinstance(ua_content, str) or not ua_content:
            block("UA_MISSING_CONTENT", "ua_content required")
        for label, value in (("API", ua_api), ("CONTENT", ua_content)):
            if isinstance(value, str):
                if len(value) > 128:
                    block(f"UA_TOO_LONG_{label}", str(len(value)))
                elif not UA_PATTERN.fullmatch(value):
                    block(f"UA_INVALID_{label}", value[:80])
        if isinstance(ua_api, str) and isinstance(ua_content, str) and \
                ua_api == ua_content:
            block("UA_API_EQUALS_UA_CONTENT", "the two UA slots must differ")
        ua_view["distinct"] = (isinstance(ua_api, str)
                               and isinstance(ua_content, str)
                               and ua_api != ua_content)

        revision = directive.get("config_revision")
        lab_rev = directive.get("lab_rev")
        if not isinstance(revision, str) or not REVISION_PATTERN.fullmatch(revision):
            block("REVISION_INVALID", repr(revision))
        if not isinstance(lab_rev, str) or not REVISION_PATTERN.fullmatch(lab_rev):
            block("LAB_REV_INVALID", repr(lab_rev))

        # 7. AURE delivery proof: only configuration delivery, never OTT use
        delivery_state = "NOT_VERIFIED"
        delivery_view = {}
        if not reasons:
            delivery_state, delivery_view = self._verify_delivery(
                directive, facts, block, note)

        decision = "DENY" if any(row["severity"] == "block" for row in reasons) \
            else "ALLOW"
        if decision == "DENY":
            delivery_state = "REFUSED"
            delivery_view = {"reason": "decision_denied"}
        reasons.sort(key=lambda row: (row["severity"], row["code"], row["detail"]))
        codes = sorted({row["code"] for row in reasons})
        claims = {
            "config_delivery_to_aure": delivery_state,
            "ott_application": "NOT_CLAIMED",
            "ott_application_verified": False,
            "player_application": "NOT_CLAIMED",
            "filter_application": "NOT_CLAIMED",
            "policy_deltas": "NOT_WRITTEN",
            "system_settings": "NOT_WRITTEN",
            "evidence_scope": "configuration_delivery_to_aure",
        }
        http = self._http_response(decision, reasons, directive)
        output = {
            "schema": DECISION_SCHEMA,
            "decision": decision,
            "deterministic": True,
            "reason_codes": codes,
            "reasons": reasons,
            "policy": {"version": self.policy["policy_version"],
                       "digest": self.policy_digest},
            "contract": {"digest": self.contract_digest},
            "directive": {"profile": profile, "variant": variant,
                          "digest": directive.get("digest")},
            "contract_binding": {
                "perfil_variant": variant if isinstance(variant, str) else None,
                "http_variant": (
                    directive.get("http_variant")
                    or (self.http_variants.get(profile) or [None])[0]),
                "profiles": len(self.profile_meta),
                "entries": self.contract["counts"]["entries"],
            },
            "capabilities": capability_view,
            "freshness": freshness,
            "security": security_view,
            "user_agents": ua_view,
            "claims": claims,
            "delivery": delivery_view,
            "http": http,
        }
        output["digest"] = digest(output)
        return output

    def _verify_delivery(self, directive, facts, block, note):
        expected = self._expected_headers(directive)
        proof = facts.get("aure_delivery")
        if proof is None:
            note("AURE_DELIVERY_NOT_OBSERVED",
                 "no delivery proof; configuration delivery stays unverified")
            return "NOT_VERIFIED", {"status": None, "schema": None,
                                    "verified": False,
                                    "reason": "not_observed"}
        if not isinstance(proof, dict):
            block("AURE_DELIVERY_INCONSISTENT", "aure_delivery must be an object")
            return "NOT_VERIFIED", {"verified": False}
        status = proof.get("status")
        schema = proof.get("schema")
        headers = proof.get("headers") if isinstance(proof.get("headers"),
                                                     dict) else {}
        claimed = proof.get("claimed_verified")
        if not _is_bool(claimed):
            block("AURE_DELIVERY_INCONSISTENT", "claimed_verified must be bool")
            return "NOT_VERIFIED", {"verified": False}
        problems = []
        if status != 204:
            problems.append(("AURE_DELIVERY_STATUS", f"status={status}"))
        if schema != HTTP_CONFIG_SCHEMA:
            problems.append(("AURE_DELIVERY_SCHEMA", repr(schema)))
        for name in HTTP_CONFIG_HEADERS:
            values = headers.get(name)
            if not isinstance(values, list) or not values:
                problems.append(("AURE_DELIVERY_HEADER_MISSING", name))
            elif len(values) > 1:
                problems.append(("AURE_DELIVERY_HEADER_DUPLICATE", name))
            elif values[0] != expected[name]:
                problems.append(("AURE_DELIVERY_HEADER_MISMATCH", name))
        verified = not problems
        if claimed and not verified:
            for code, detail in problems:
                block(code, detail)
            block("AURE_DELIVERY_INCONSISTENT",
                  "claimed_verified true does not match the observed proof")
            return "NOT_VERIFIED", {"status": status, "schema": schema,
                                    "verified": False,
                                    "reason": "inconsistent"}
        if not claimed:
            note("AURE_DELIVERY_UNCLAIMED",
                 "delivery not claimed; configuration delivery stays unverified")
            return "NOT_VERIFIED", {"status": status, "schema": schema,
                                    "verified": verified,
                                    "reason": "unclaimed"}
        note("AURE_DELIVERY_VERIFIED",
             "204 + schema + five headers once each with exact values")
        return "VERIFIED", {"status": status, "schema": schema,
                            "verified": True, "reason": "verified"}

    @staticmethod
    def _http_response(decision, reasons, directive):
        if decision == "ALLOW":
            headers = {
                "X-APE-Config-Revision": directive.get("config_revision"),
                "X-APE-Profile": directive.get("profile"),
                "X-APE-User-Agent-API": directive.get("ua_api"),
                "X-APE-User-Agent-Content": directive.get("ua_content"),
                "X-APE-Lab-Rev": directive.get("lab_rev"),
            }
            return {"status": 204, "schema": HTTP_CONFIG_SCHEMA,
                    "headers": headers}
        security = any(row["code"] in FATAL_SECURITY_CODES for row in reasons)
        return {"status": 404 if security else 409, "schema": None,
                "headers": {}}


def load_engine(policy_path: pathlib.Path = qd.POLICY_PATH,
                contract_path: pathlib.Path = qd.CONTRACT_PATH) -> Engine:
    return Engine(policy_path=pathlib.Path(policy_path),
                  contract_path=pathlib.Path(contract_path))


def decide(document: dict, engine: Engine | None = None) -> dict:
    return (engine or load_engine()).decide(copy.deepcopy(document))
