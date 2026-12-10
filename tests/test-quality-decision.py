#!/usr/bin/env python3
"""Tests for the s8 deterministic VPS/API decision over the s5 policy.

Covers version/digest binding, profile/variant against the contract, receiver
capabilities (no silent downgrade), freshness, security conditions, UA API vs UA
Content separation, AURE delivery proof versus OTT application claims, HTTP
mapping compatible with s7, determinism and the CLI.

Uso:
    python tests/test-quality-decision.py
"""

from __future__ import annotations

import copy
import hashlib
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "server"))

import quality_decision as qdec  # noqa: E402
import quality_directive as qd  # noqa: E402

ENGINE = qdec.load_engine()
INPUT_SCHEMA = qd.load_schema(ROOT / "config" / "Quality-Decision-Input.v1.schema.json")
OUTPUT_SCHEMA = qd.load_schema(ROOT / "config" / "Quality-Decision-Output.v1.schema.json")
CLI = ROOT / "tools" / "policy" / "decide-quality-directive.py"

DEVICE = "0123456789abcdef0123456789abcdef"
PROFILE = "P3"
VARIANT = "9.4.2"


def base_directive(**overrides) -> dict:
    directive = {
        "schema": "ape.quality.directive/1",
        "profile": PROFILE,
        "variant": VARIANT,
        "ua_api": "APE-Lab-Catalog/1.0",
        "ua_content": "APE-Lab-Playback/1.0",
        "settings": {"buffer_target_ms": 10667, "profile_id": PROFILE},
        "config_revision": "pilot-2026-12-09",
        "lab_rev": "9.5.1",
        "issued_at_unix": 1000,
        "expires_at_unix": 1030,
    }
    directive.update(overrides)
    directive.pop("digest", None)
    directive["digest"] = qdec.digest(directive)
    return directive


def base_facts(**overrides) -> dict:
    facts = {
        "now_unix": 1010,
        "auth": {"credential_present": True, "kind": "installation",
                 "scope": "device", "device_id": DEVICE,
                 "header_device_id": DEVICE},
        "transport": {"method": "GET", "scheme": "https", "query": False},
        "capabilities": {"max_width": 3840, "max_height": 2160, "max_fps": 60,
                         "hdr": True, "codecs": ["hvc1", "av01", "avc1"]},
        "effects": {"vpp_write": False, "policy_deltas_write": False,
                    "system_settings_write": False},
    }
    facts.update(overrides)
    return facts


def delivery_for(directive: dict) -> dict:
    return {
        "status": 204,
        "schema": "ape.ott.http-config/1",
        "headers": {
            "X-APE-Config-Revision": [directive["config_revision"]],
            "X-APE-Profile": [directive["profile"]],
            "X-APE-User-Agent-API": [directive["ua_api"]],
            "X-APE-User-Agent-Content": [directive["ua_content"]],
            "X-APE-Lab-Rev": [directive["lab_rev"]],
        },
        "claimed_verified": True,
    }


def decision_input(directive: dict | None = None, facts: dict | None = None,
                   *, verified: bool = False, request: dict | None = None) -> dict:
    directive = directive or base_directive()
    facts = copy.deepcopy(facts or base_facts())
    if verified and "aure_delivery" not in facts:
        facts["aure_delivery"] = delivery_for(directive)
    return {
        "schema": "ape.quality.decision-input/1",
        "policy": {"version": ENGINE.policy["policy_version"],
                   "digest": ENGINE.policy_digest},
        "contract": {"digest": ENGINE.contract_digest},
        "request": request or {},
        "directive": directive,
        "facts": facts,
    }


def decide(document: dict) -> dict:
    return ENGINE.decide(document)


class Baseline(unittest.TestCase):
    def test_allow_verified_configuration_delivery(self):
        document = decision_input(verified=True)
        self.assertEqual(qd.check_schema(document, INPUT_SCHEMA), [])
        out = decide(document)
        self.assertEqual(qd.check_schema(out, OUTPUT_SCHEMA), [])
        self.assertEqual(out["decision"], "ALLOW")
        self.assertEqual(out["claims"]["config_delivery_to_aure"], "VERIFIED")
        self.assertEqual(out["claims"]["ott_application"], "NOT_CLAIMED")
        self.assertFalse(out["claims"]["ott_application_verified"])
        self.assertEqual(out["http"]["status"], 204)
        self.assertEqual(out["http"]["schema"], "ape.ott.http-config/1")
        self.assertEqual(set(out["http"]["headers"]),
                         set(qdec.HTTP_CONFIG_HEADERS))
        self.assertEqual(out["user_agents"]["mode"], "separate")
        self.assertTrue(out["user_agents"]["distinct"])
        self.assertEqual(out["policy"]["digest"], ENGINE.policy_digest)
        self.assertEqual(out["contract"]["digest"], ENGINE.contract_digest)
        self.assertEqual(out["contract_binding"]["entries"], 290)
        self.assertEqual(out["contract_binding"]["profiles"], 12)

    def test_allow_without_delivery_proof_keeps_delivery_unverified(self):
        out = decide(decision_input())
        self.assertEqual(out["decision"], "ALLOW")
        self.assertEqual(out["claims"]["config_delivery_to_aure"], "NOT_VERIFIED")
        self.assertIn("AURE_DELIVERY_NOT_OBSERVED", out["reason_codes"])
        self.assertEqual(out["claims"]["ott_application"], "NOT_CLAIMED")

    def test_unclaimed_delivery_stays_unverified_even_with_good_proof(self):
        facts = base_facts()
        facts["aure_delivery"] = delivery_for(base_directive())
        facts["aure_delivery"]["claimed_verified"] = False
        out = decide(decision_input(facts=facts))
        self.assertEqual(out["decision"], "ALLOW")
        self.assertEqual(out["claims"]["config_delivery_to_aure"], "NOT_VERIFIED")
        self.assertEqual(out["delivery"]["verified"], True)
        self.assertEqual(out["delivery"]["reason"], "unclaimed")

    def test_headers_match_the_s7_contract(self):
        directive = base_directive()
        out = decide(decision_input(directive, verified=True))
        headers = out["http"]["headers"]
        self.assertEqual(headers["X-APE-Config-Revision"],
                         directive["config_revision"])
        self.assertEqual(headers["X-APE-Profile"], PROFILE)
        self.assertEqual(headers["X-APE-User-Agent-API"],
                         directive["ua_api"])
        self.assertEqual(headers["X-APE-User-Agent-Content"],
                         directive["ua_content"])
        self.assertEqual(headers["X-APE-Lab-Rev"], directive["lab_rev"])
        self.assertNotEqual(headers["X-APE-User-Agent-API"],
                            headers["X-APE-User-Agent-Content"])
        self.assertRegex(directive["ua_api"], qdec.UA_PATTERN)
        self.assertRegex(directive["ua_content"], qdec.UA_PATTERN)


class Determinism(unittest.TestCase):
    def test_same_input_same_bytes_and_digest(self):
        document = decision_input(verified=True)
        first = decide(copy.deepcopy(document))
        second = decide(copy.deepcopy(document))
        self.assertEqual(qdec.canonical(first), qdec.canonical(second))
        self.assertEqual(first["digest"], second["digest"])
        self.assertEqual(len(first["digest"]), 64)

    def test_key_order_does_not_change_the_decision(self):
        document = decision_input(verified=True)
        reordered = json.loads(json.dumps(document, sort_keys=False))
        reordered = dict(reversed(list(reordered.items())))
        self.assertEqual(qdec.canonical(decide(document)),
                         qdec.canonical(decide(reordered)))

    def test_digest_covers_the_whole_decision(self):
        out = decide(decision_input(verified=True))
        body = {key: value for key, value in out.items() if key != "digest"}
        self.assertEqual(out["digest"], qdec.digest(body))

    def test_decision_does_not_mutate_the_input(self):
        document = decision_input(verified=True)
        before = qdec.canonical(document)
        decide(document)
        self.assertEqual(qdec.canonical(document), before)


class VersionBinding(unittest.TestCase):
    def test_policy_version_mismatch(self):
        document = decision_input()
        document["policy"]["version"] = "9.9.9"
        self.assert_denied(document, "POLICY_VERSION_MISMATCH", 409)

    def test_policy_digest_mismatch(self):
        document = decision_input()
        document["policy"]["digest"] = "0" * 64
        self.assert_denied(document, "POLICY_DIGEST_MISMATCH", 409)

    def test_contract_digest_mismatch(self):
        document = decision_input()
        document["contract"]["digest"] = "0" * 64
        self.assert_denied(document, "CONTRACT_DIGEST_MISMATCH", 409)

    def assert_denied(self, document, code, status):
        out = decide(document)
        self.assertEqual(out["decision"], "DENY")
        self.assertIn(code, out["reason_codes"])
        self.assertEqual(out["http"]["status"], status)
        self.assertEqual(out["http"]["schema"], None)
        self.assertEqual(out["http"]["headers"], {})
        self.assertEqual(out["claims"]["config_delivery_to_aure"], "REFUSED")


class DirectiveBinding(unittest.TestCase):
    def test_unknown_profile(self):
        self.assert_denied("P9", "DIRECTIVE_PROFILE_UNKNOWN")

    def test_unknown_variant(self):
        self.assert_denied(PROFILE, "DIRECTIVE_VARIANT_UNKNOWN", "9.9.9")

    def test_request_pinning_must_match(self):
        document = decision_input(request={"profile": "P1", "variant": VARIANT})
        self.assert_code(document, "REQUEST_DIRECTIVE_MISMATCH")

    def test_request_pinning_may_be_absent_or_equal(self):
        document = decision_input(request={"profile": PROFILE, "variant": VARIANT})
        self.assertEqual(decide(document)["decision"], "ALLOW")

    def test_directive_digest_tamper(self):
        document = decision_input()
        document["directive"]["ua_api"] = "APE-Lab-Other/1.0"
        self.assert_code(document, "DIRECTIVE_DIGEST_MISMATCH")

    def test_directive_schema(self):
        document = decision_input()
        document["directive"]["schema"] = "ape.quality.directive/2"
        self.assert_code(document, "DIRECTIVE_SCHEMA")

    def test_unknown_http_variant(self):
        directive = base_directive(http_variant="nope")
        out = decide(decision_input(directive))
        self.assertIn("DIRECTIVE_VARIANT_UNKNOWN", out["reason_codes"])

    def test_profiles_p0_and_p5_are_valid(self):
        for profile, caps in (("P0", {"max_width": 7680, "max_height": 4320,
                                      "max_fps": 60, "hdr": True,
                                      "codecs": ["hvc1", "av01"]}),
                              ("P5", {"max_width": 1280, "max_height": 720,
                                      "max_fps": 60, "hdr": True,
                                      "codecs": ["avc1"]})):
            directive = base_directive(profile=profile, settings={})
            document = decision_input(directive, facts=base_facts(
                capabilities=caps))
            self.assertEqual(decide(document)["decision"], "ALLOW", profile)

    def assert_denied(self, profile, code, variant=VARIANT):
        directive = base_directive(profile=profile, variant=variant, settings={})
        document = decision_input(directive)
        out = decide(document)
        self.assertEqual(out["decision"], "DENY")
        self.assertIn(code, out["reason_codes"])

    def assert_code(self, document, code):
        out = decide(document)
        self.assertEqual(out["decision"], "DENY")
        self.assertIn(code, out["reason_codes"])


class Capabilities(unittest.TestCase):
    def test_height_cap_is_enforced(self):
        directive = base_directive(profile="P1", settings={})
        facts = base_facts(capabilities={"max_width": 1920, "max_height": 1080,
                                         "max_fps": 60, "hdr": True,
                                         "codecs": ["hvc1", "av01"]})
        out = decide(decision_input(directive, facts=facts))
        self.assertIn("CAPABILITY_HEIGHT_EXCEEDED", out["reason_codes"])
        self.assertEqual(out["decision"], "DENY")
        # no silent downgrade: no suggested profile is emitted
        self.assertNotIn("suggest", json.dumps(out).lower())
        self.assertNotIn("downgrade", json.dumps(out).lower())

    def test_fps_cap_is_enforced(self):
        directive = base_directive(profile="P1", settings={})
        facts = base_facts(capabilities={"max_width": 3840, "max_height": 2160,
                                         "max_fps": 30, "hdr": True,
                                         "codecs": ["hvc1", "av01"]})
        out = decide(decision_input(directive, facts=facts))
        self.assertIn("CAPABILITY_FPS_EXCEEDED", out["reason_codes"])

    def test_hdr_requirement(self):
        directive = base_directive(profile="P1", settings={})
        facts = base_facts(capabilities={"max_width": 3840, "max_height": 2160,
                                         "max_fps": 60, "hdr": False,
                                         "codecs": ["hvc1", "av01"]})
        out = decide(decision_input(directive, facts=facts))
        self.assertIn("CAPABILITY_HDR_UNSUPPORTED", out["reason_codes"])

    def test_unknown_codec(self):
        facts = base_facts(capabilities={"max_width": 3840, "max_height": 2160,
                                         "max_fps": 60, "hdr": True,
                                         "codecs": ["vp9"]})
        out = decide(decision_input(facts=facts))
        self.assertIn("CAPABILITY_CODECS_UNKNOWN", out["reason_codes"])

    def test_hdr_profile_needs_hevc_or_av1(self):
        directive = base_directive(profile="P1", settings={})
        facts = base_facts(capabilities={"max_width": 3840, "max_height": 2160,
                                         "max_fps": 60, "hdr": True,
                                         "codecs": ["avc1"]})
        out = decide(decision_input(directive, facts=facts))
        self.assertIn("CAPABILITY_CODECS_UNKNOWN", out["reason_codes"])

    def test_missing_capabilities(self):
        facts = base_facts()
        facts.pop("capabilities")
        out = decide(decision_input(facts=facts))
        self.assertIn("CAPABILITIES_INVALID", out["reason_codes"])


class Freshness(unittest.TestCase):
    def test_stale_directive(self):
        facts = base_facts(now_unix=2000)
        out = decide(decision_input(facts=facts))
        self.assertIn("FRESHNESS_STALE", out["reason_codes"])
        self.assertEqual(out["http"]["status"], 409)

    def test_future_directive_beyond_skew(self):
        directive = base_directive(issued_at_unix=1100, expires_at_unix=1130)
        out = decide(decision_input(directive, facts=base_facts(now_unix=1000)))
        self.assertIn("FRESHNESS_FUTURE", out["reason_codes"])

    def test_expiry_before_issue(self):
        directive = base_directive(issued_at_unix=1100, expires_at_unix=1000)
        out = decide(decision_input(directive, facts=base_facts(now_unix=1050)))
        self.assertIn("FRESHNESS_EXPIRES_BEFORE_ISSUED", out["reason_codes"])

    def test_ttl_bound(self):
        directive = base_directive(issued_at_unix=1000, expires_at_unix=2000)
        out = decide(decision_input(directive, facts=base_facts(now_unix=1010)))
        self.assertIn("FRESHNESS_TTL_EXCEEDED", out["reason_codes"])

    def test_invalid_limits(self):
        facts = base_facts(limits={"max_skew_s": 999, "max_ttl_s": 0})
        out = decide(decision_input(facts=facts))
        self.assertIn("FRESHNESS_INVALID", out["reason_codes"])

    def test_non_integer_clock(self):
        facts = base_facts(now_unix="1010")
        out = decide(decision_input(facts=facts))
        self.assertIn("FRESHNESS_INVALID", out["reason_codes"])


class Security(unittest.TestCase):
    def test_operator_credential_rejected_with_404(self):
        facts = base_facts()
        facts["auth"]["kind"] = "operator"
        out = decide(decision_input(facts=facts))
        self.assertEqual(out["decision"], "DENY")
        self.assertIn("AUTH_REJECTED", out["reason_codes"])
        self.assertEqual(out["http"]["status"], 404)

    def test_owner_scope_rejected(self):
        facts = base_facts()
        facts["auth"]["scope"] = "owner"
        out = decide(decision_input(facts=facts))
        self.assertIn("AUTH_REJECTED", out["reason_codes"])
        self.assertEqual(out["http"]["status"], 404)

    def test_device_mismatch(self):
        facts = base_facts()
        facts["auth"]["header_device_id"] = "f" * 32
        out = decide(decision_input(facts=facts))
        self.assertIn("AUTH_DEVICE_MISMATCH", out["reason_codes"])
        self.assertEqual(out["http"]["status"], 404)

    def test_invalid_device_id(self):
        facts = base_facts()
        facts["auth"]["device_id"] = "ABCD"
        facts["auth"]["header_device_id"] = "ABCD"
        out = decide(decision_input(facts=facts))
        self.assertIn("AUTH_REJECTED", out["reason_codes"])

    def test_transport_rejections(self):
        for transport in ({"method": "POST", "scheme": "https", "query": False},
                          {"method": "GET", "scheme": "http", "query": False},
                          {"method": "GET", "scheme": "https", "query": True}):
            out = decide(decision_input(facts=base_facts(transport=transport)))
            self.assertIn("TRANSPORT_REJECTED", out["reason_codes"])
            self.assertEqual(out["http"]["status"], 404)

    def test_effect_writes_are_forbidden(self):
        for key in ("vpp_write", "policy_deltas_write", "system_settings_write"):
            facts = base_facts()
            facts["effects"][key] = True
            out = decide(decision_input(facts=facts))
            self.assertIn("EFFECTS_FORBIDDEN", out["reason_codes"])
            self.assertEqual(out["claims"]["policy_deltas"], "NOT_WRITTEN")
            self.assertEqual(out["claims"]["system_settings"], "NOT_WRITTEN")

    def test_forbidden_system_settings(self):
        for key in ("pq_hdr_enable", "ai_sr_level", "com.amazon.tv.picture_mode",
                    "hdr_conversion_mode", "match_content_frame_rate"):
            directive = base_directive(settings={key: 1})
            out = decide(decision_input(directive))
            self.assertIn("SETTINGS_FORBIDDEN_KEY", out["reason_codes"], key)

    def test_unknown_setting(self):
        directive = base_directive(settings={"arbitrary": 1})
        out = decide(decision_input(directive))
        self.assertIn("SETTINGS_INVALID", out["reason_codes"])

    def test_settings_profile_must_match(self):
        directive = base_directive(settings={"profile_id": "P1"})
        out = decide(decision_input(directive))
        self.assertIn("SETTINGS_PROFILE_MISMATCH", out["reason_codes"])

    def test_valid_settings_are_echoed_clean(self):
        directive = base_directive(settings={"buffer_target_ms": 12000,
                                             "guard_enabled": True})
        out = decide(decision_input(directive, verified=True))
        self.assertEqual(out["decision"], "ALLOW")
        self.assertEqual(out["security"]["settings"],
                         {"buffer_target_ms": 12000, "guard_enabled": True})


class UserAgents(unittest.TestCase):
    def test_missing_uas(self):
        directive = base_directive(ua_api="")
        out = decide(decision_input(directive))
        self.assertIn("UA_MISSING_API", out["reason_codes"])
        directive = base_directive(ua_content="")
        out = decide(decision_input(directive))
        self.assertIn("UA_MISSING_CONTENT", out["reason_codes"])

    def test_uas_must_be_distinct(self):
        directive = base_directive(ua_api="APE-Lab-Same/1.0",
                                   ua_content="APE-Lab-Same/1.0")
        out = decide(decision_input(directive))
        self.assertIn("UA_API_EQUALS_UA_CONTENT", out["reason_codes"])
        self.assertFalse(out["user_agents"]["distinct"])

    def test_invalid_ua_values(self):
        directive = base_directive(ua_api="NotALabAgent")
        out = decide(decision_input(directive))
        self.assertIn("UA_INVALID_API", out["reason_codes"])
        directive = base_directive(ua_content="APE-Lab-/1.0")
        out = decide(decision_input(directive))
        self.assertIn("UA_INVALID_CONTENT", out["reason_codes"])

    def test_ua_length(self):
        directive = base_directive(ua_api="APE-Lab-" + "A" * 120 + "/1.0")
        out = decide(decision_input(directive))
        self.assertIn("UA_TOO_LONG_API", out["reason_codes"])

    def test_revisions(self):
        directive = base_directive(config_revision="-bad")
        out = decide(decision_input(directive))
        self.assertIn("REVISION_INVALID", out["reason_codes"])
        directive = base_directive(lab_rev="x" * 33)
        out = decide(decision_input(directive))
        self.assertIn("LAB_REV_INVALID", out["reason_codes"])


class AureDelivery(unittest.TestCase):
    def test_wrong_status_with_claim_is_inconsistent(self):
        directive = base_directive()
        facts = base_facts()
        facts["aure_delivery"] = delivery_for(directive)
        facts["aure_delivery"]["status"] = 200
        out = decide(decision_input(directive, facts=facts))
        self.assertEqual(out["decision"], "DENY")
        self.assertIn("AURE_DELIVERY_STATUS", out["reason_codes"])
        self.assertIn("AURE_DELIVERY_INCONSISTENT", out["reason_codes"])
        self.assertEqual(out["http"]["status"], 409)

    def test_wrong_schema(self):
        directive = base_directive()
        facts = base_facts()
        facts["aure_delivery"] = delivery_for(directive)
        facts["aure_delivery"]["schema"] = "ape.ott.http-config/2"
        out = decide(decision_input(directive, facts=facts))
        self.assertIn("AURE_DELIVERY_SCHEMA", out["reason_codes"])

    def test_missing_header(self):
        directive = base_directive()
        facts = base_facts()
        facts["aure_delivery"] = delivery_for(directive)
        facts["aure_delivery"]["headers"].pop("X-APE-Lab-Rev")
        out = decide(decision_input(directive, facts=facts))
        self.assertIn("AURE_DELIVERY_HEADER_MISSING", out["reason_codes"])
        self.assertIn("AURE_DELIVERY_INCONSISTENT", out["reason_codes"])

    def test_duplicate_header(self):
        directive = base_directive()
        facts = base_facts()
        facts["aure_delivery"] = delivery_for(directive)
        facts["aure_delivery"]["headers"]["X-APE-Profile"] = [PROFILE, PROFILE]
        out = decide(decision_input(directive, facts=facts))
        self.assertIn("AURE_DELIVERY_HEADER_DUPLICATE", out["reason_codes"])

    def test_header_value_mismatch(self):
        directive = base_directive()
        facts = base_facts()
        facts["aure_delivery"] = delivery_for(directive)
        facts["aure_delivery"]["headers"]["X-APE-User-Agent-API"] = [
            "APE-Lab-Other/1.0"]
        out = decide(decision_input(directive, facts=facts))
        self.assertIn("AURE_DELIVERY_HEADER_MISMATCH", out["reason_codes"])

    def test_claimed_true_without_any_headers(self):
        directive = base_directive()
        facts = base_facts()
        facts["aure_delivery"] = {"status": 204,
                                  "schema": "ape.ott.http-config/1",
                                  "headers": {}, "claimed_verified": True}
        out = decide(decision_input(directive, facts=facts))
        self.assertEqual(out["decision"], "DENY")
        self.assertEqual(out["claims"]["config_delivery_to_aure"], "REFUSED")

    def test_claimed_verified_type(self):
        directive = base_directive()
        facts = base_facts()
        facts["aure_delivery"] = delivery_for(directive)
        facts["aure_delivery"]["claimed_verified"] = "yes"
        out = decide(decision_input(directive, facts=facts))
        self.assertIn("AURE_DELIVERY_INCONSISTENT", out["reason_codes"])


class ClaimsBoundary(unittest.TestCase):
    def test_never_claims_ott_or_player_application(self):
        for document in (decision_input(verified=True), decision_input(),
                         decision_input(facts=base_facts(now_unix=99999))):
            out = decide(document)
            claims = out["claims"]
            self.assertEqual(claims["ott_application"], "NOT_CLAIMED")
            self.assertEqual(claims["player_application"], "NOT_CLAIMED")
            self.assertEqual(claims["filter_application"], "NOT_CLAIMED")
            self.assertFalse(claims["ott_application_verified"])
            self.assertEqual(claims["policy_deltas"], "NOT_WRITTEN")
            self.assertEqual(claims["system_settings"], "NOT_WRITTEN")
            self.assertEqual(claims["evidence_scope"],
                             "configuration_delivery_to_aure")
            encoded = json.dumps(out, sort_keys=True)
            self.assertNotIn('"ott_application_verified": true', encoded)
            self.assertNotIn('"APPLIED"', encoded)

    def test_denied_decision_refuses_delivery_claim(self):
        out = decide(decision_input(facts=base_facts(now_unix=99999)))
        self.assertEqual(out["decision"], "DENY")
        self.assertEqual(out["claims"]["config_delivery_to_aure"], "REFUSED")
        self.assertEqual(out["delivery"], {"reason": "decision_denied"})


class Schemas(unittest.TestCase):
    def test_output_schema_accepts_allow_and_deny(self):
        self.assertEqual(qd.check_schema(decide(decision_input(verified=True)),
                                         OUTPUT_SCHEMA), [])
        self.assertEqual(qd.check_schema(
            decide(decision_input(facts=base_facts(now_unix=99999))),
            OUTPUT_SCHEMA), [])

    def test_input_schema_rejects_bad_enum(self):
        document = decision_input()
        document["facts"]["transport"]["method"] = 5
        self.assertTrue(qd.check_schema(document, INPUT_SCHEMA))

    def test_output_schema_rejects_claim_mutation(self):
        out = copy.deepcopy(decide(decision_input(verified=True)))
        out["claims"]["ott_application_verified"] = True
        self.assertTrue(qd.check_schema(out, OUTPUT_SCHEMA))


class Cli(unittest.TestCase):
    def run_cli(self, document, *extra):
        with tempfile.TemporaryDirectory(prefix="ape-s8-") as tmp:
            src = pathlib.Path(tmp) / "input.json"
            src.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")
            out = pathlib.Path(tmp) / "decision.json"
            proc = subprocess.run(
                [sys.executable, str(CLI), "--input", str(src), "--out", str(out),
                 *extra],
                cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8",
                timeout=120)
            file_bytes = out.read_bytes() if out.is_file() else b""
        return proc, file_bytes

    def test_cli_allow_writes_deterministic_decision(self):
        document = decision_input(verified=True)
        proc, payload = self.run_cli(document)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        receipt = json.loads(proc.stdout)
        self.assertEqual(receipt["decision"], "ALLOW")
        self.assertEqual(receipt["config_delivery_to_aure"], "VERIFIED")
        self.assertEqual(receipt["ott_application"], "NOT_CLAIMED")
        written = json.loads(payload)
        self.assertEqual(qd.check_schema(written, OUTPUT_SCHEMA), [])
        self.assertEqual(written["digest"],
                         decide(document)["digest"])

    def test_cli_deny_exits_one(self):
        document = decision_input(facts=base_facts(now_unix=99999))
        proc, payload = self.run_cli(document)
        self.assertEqual(proc.returncode, 1)
        written = json.loads(payload)
        self.assertEqual(written["decision"], "DENY")
        self.assertIn("FRESHNESS_STALE", written["reason_codes"])

    def test_cli_rejects_schema_invalid_input(self):
        document = decision_input()
        document["facts"]["auth"]["kind"] = 5
        proc, payload = self.run_cli(document)
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(payload, b"")
        self.assertIn("input_schema", proc.stdout)


class ReadOnly(unittest.TestCase):
    def test_module_has_no_network_or_write_surface(self):
        source = (ROOT / "server" / "quality_decision.py").read_text(
            encoding="utf-8")
        for token in ("socket", "urllib", "http.client", "subprocess",
                      "requests", "urlopen", "smtplib"):
            self.assertNotIn(token, source)
        self.assertNotIn("open(", source)
        self.assertNotIn("write_text", source)

    def test_engine_uses_the_s5_artefacts(self):
        self.assertEqual(ENGINE.policy["schema"], qd.POLICY_SCHEMA)
        self.assertEqual(ENGINE.contract["schema"], qd.CONTRACT_SCHEMA)
        self.assertEqual(ENGINE.contract["policy"]["sha256"],
                         ENGINE.policy_digest)
        self.assertEqual(ENGINE.contract_digest,
                         hashlib.sha256(qd.CONTRACT_PATH.read_bytes()).hexdigest())
        self.assertEqual(sorted(ENGINE.profile_meta), sorted(qd.PROFILES))
        self.assertIn("9.4.2", ENGINE.variants["P3"]["perfil"])
        self.assertEqual(ENGINE.http_variants["P3"], ["piloto-9.5.1"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
