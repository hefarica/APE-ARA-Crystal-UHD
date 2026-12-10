#!/usr/bin/env python3
"""Device-scoped brain advice: app-level only, fresh-or-nothing, deduplicated.

No network, no VPP: phase 1 must never write a system setting or a policy delta.
"""
import json
import pathlib
import re
import sys
import tempfile
import unittest
from types import SimpleNamespace

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "server"))

import brain_advice as ba  # noqa: E402
import quality_brain as qb  # noqa: E402
import quality_brain_service as svc  # noqa: E402

DEVICE = "16dcd7d0d9b046149c7c0391f467f40a"
OTHER = "8c62d2ac0bc94b4bea7eee65544a033c"
T0 = 1_800_000_000

# Verbatim keys of ape_ff_settings_ns_map() (prisma/lib/ape_mesh.php:518-541).
# They are the only settings the SSE consumer can apply, and every one of them is
# a global/system Android key: none is app-level.
MEASURED_NS_MAP = (
    "match_content_frame_rate", "hdr_conversion_mode",
    "pq_ai_sr_enable", "ai_sr_level", "aisr_enable",
    "aipq_enable", "pq_sharpness_enable",
    "pq_ai_dnr_enable", "pq_dnr_enable", "pq_nr_enable",
    "pq_ai_fbc_enable", "pq_hdr_enable", "pq_hdr_mode",
    "ai_pq_mode", "ai_pic_mode",
    "com.amazon.tv.motion_smoothness", "com.amazon.tv.picture_sharpness",
    "com.amazon.tv.dynamic_contrast", "com.amazon.tv.picture_mode",
    "com.amazon.tv.noise_reduction", "com.amazon.tv.color_temperature",
)


def facts(**over):
    base = {
        "schema": qb.SCHEMA_FACTS, "device_id": DEVICE, "playback": "PLAYING",
        "publication": {"state": "MATCHED", "buffer_ms": 5000,
                        "measurement_fresh": True, "age_ms": 40},
        "session": {"package": "studio.scillarium.ottnavigator",
                    "state": "PLAYING", "error": None},
        "probe": {"manifest_status": 200, "segment_status": 200, "ts_status": 200},
        "player": {"path": "ott", "freeze": False},
        "profile": {"id": "P3", "track": "1920x1080", "fps": 60},
        "buffer_floor_ms": 4000, "attempt": 0,
    }
    base.update(over)
    return base


def advice(**over):
    """Deterministic advice for the given facts (fixed clock)."""
    return qb.advise(facts(**over), now=T0)


class Roundtrip(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="ape-advice-")
        self.addCleanup(self.tmp.cleanup)
        self.dir = pathlib.Path(self.tmp.name) / "brain-advice"

    def test_hold_publishes_an_empty_app_level_directive(self):
        doc = ba.publish(self.dir, DEVICE, advice(), now=T0, ttl_s=30)
        self.assertEqual(doc["schema"], ba.SCHEMA)
        self.assertEqual(doc["device_id"], DEVICE)
        self.assertEqual(doc["decision"], "HOLD")
        self.assertEqual(doc["settings"], {})
        self.assertEqual(doc["expires_at_unix"], T0 + 30)
        self.assertEqual(doc["effect"]["policy_deltas"], "NOT_WRITTEN")
        self.assertFalse(doc["effect"]["system_settings"])
        self.assertEqual(doc["effect"]["vpp_phase"], 1)
        state, loaded = ba.load(self.dir, DEVICE, now=T0 + 1)
        self.assertEqual(state, ba.FRESH)
        self.assertEqual(loaded["digest"], doc["digest"])
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()),
                         [DEVICE + ".json"])

    def test_receipt_projects_only_the_device_contract(self):
        ba.publish(self.dir, DEVICE, advice(), now=T0)
        _, loaded = ba.load(self.dir, DEVICE, now=T0)
        out = ba.receipt(loaded, now=T0 + 4)
        self.assertEqual(out["schema"], ba.SCHEMA_RECEIPT)
        self.assertEqual(out["state"], ba.FRESH)
        self.assertEqual(out["device_id"], DEVICE)
        self.assertEqual(out["ttl_s"], 26)
        self.assertEqual(out["ttl_total_s"], 30)
        self.assertEqual(len(out["digest"]), 64)
        self.assertEqual(len(out["dedupe"]["key"]), 32)
        self.assertEqual(out["settings_scope"], "app_level")
        self.assertEqual(out["settings_namespace"], "ape.brain.app")
        self.assertIn("buffer_target_ms", out["allowed_settings"])
        self.assertEqual(out["effect"]["policy_deltas"], "NOT_WRITTEN")
        text = json.dumps(out)
        self.assertNotIn("facts", out)          # no fact payload leaves the API
        self.assertNotIn("http", text)          # no URL
        self.assertNotIn("Bearer", text)        # no credential
        self.assertNotIn("token_hash", text)
        self.assertNotIn("account", text)       # no provider account

    def test_raise_buffer_emits_an_app_level_setting(self):
        low = advice(publication={"buffer_ms": 900, "measurement_fresh": True})
        self.assertEqual(low["decision"], "RAISE_BUFFER")
        ba.publish(self.dir, DEVICE, low, now=T0)
        _, loaded = ba.load(self.dir, DEVICE, now=T0)
        self.assertEqual(loaded["settings"], {"buffer_target_ms": 4000})
        self.assertEqual(ba.receipt(loaded, now=T0)["settings"],
                         {"buffer_target_ms": 4000})


class Freshness(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="ape-advice-")
        self.addCleanup(self.tmp.cleanup)
        self.dir = pathlib.Path(self.tmp.name) / "brain-advice"

    def test_last_second_is_fresh_then_stale(self):
        ba.publish(self.dir, DEVICE, advice(), now=T0, ttl_s=10)
        self.assertEqual(ba.load(self.dir, DEVICE, now=T0 + 9)[0], ba.FRESH)
        self.assertEqual(ba.load(self.dir, DEVICE, now=T0 + 10)[0], ba.STALE)
        self.assertEqual(ba.load(self.dir, DEVICE, now=T0 + 11), (ba.STALE, None))

    def test_absent_device_is_nodata_not_a_guess(self):
        ba.publish(self.dir, DEVICE, advice(), now=T0)
        self.assertEqual(ba.load(self.dir, OTHER, now=T0), (ba.ABSENT, None))
        self.assertEqual(ba.load(self.dir, OTHER, now=T0), (ba.ABSENT, None))

    def test_ttl_bounds(self):
        for ttl in (ba.MIN_TTL_S, 30, ba.MAX_TTL_S):
            self.assertEqual(ba.publish(self.dir, DEVICE, advice(), now=T0, ttl_s=ttl)["ttl_s"], ttl)
        for ttl in (0, ba.MIN_TTL_S - 1, ba.MAX_TTL_S + 1):
            with self.assertRaises(ba.PublicationError):
                ba.publish(self.dir, DEVICE, advice(), now=T0, ttl_s=ttl)

    def test_nodata_body_carries_no_directive(self):
        body = ba.nodata(ba.REASON_STALE)
        self.assertEqual(body["state"], "N/D")
        self.assertEqual(body["settings"], {})
        self.assertIsNone(body["digest"])
        self.assertEqual(body["ttl_s"], 0)
        self.assertEqual(body["effect"]["policy_deltas"], "NOT_WRITTEN")
        with self.assertRaises(ba.PublicationError):
            ba.nodata("WHATEVER")

    def test_future_publication_is_refused(self):
        ba.publish(self.dir, DEVICE, advice(), now=T0 + 3600)
        with self.assertRaises(ba.PublicationError):
            ba.load(self.dir, DEVICE, now=T0)


class Dedupe(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="ape-advice-")
        self.addCleanup(self.tmp.cleanup)
        self.dir = pathlib.Path(self.tmp.name) / "brain-advice"

    def test_same_advice_keeps_first_seen_and_counts(self):
        one = ba.publish(self.dir, DEVICE, advice(), now=T0)
        two = ba.publish(self.dir, DEVICE, advice(), now=T0 + 10)
        self.assertEqual(one["digest"], two["digest"])
        self.assertEqual(one["dedupe"]["key"], two["dedupe"]["key"])
        self.assertEqual(two["dedupe"]["first_seen_unix"], T0)
        self.assertEqual(two["dedupe"]["seen"], 2)
        self.assertTrue(two["dedupe"]["repeat"])
        three = ba.publish(self.dir, DEVICE, advice(), now=T0 + 20)
        self.assertEqual(three["dedupe"]["seen"], 3)
        self.assertEqual(three["dedupe"]["first_seen_unix"], T0)

    def test_changed_advice_resets_the_ledger(self):
        one = ba.publish(self.dir, DEVICE, advice(), now=T0)
        low = advice(publication={"buffer_ms": 900, "measurement_fresh": True})
        two = ba.publish(self.dir, DEVICE, low, now=T0 + 10)
        self.assertNotEqual(one["digest"], two["digest"])
        self.assertNotEqual(one["dedupe"]["key"], two["dedupe"]["key"])
        self.assertEqual(two["dedupe"]["first_seen_unix"], T0 + 10)
        self.assertEqual(two["dedupe"]["seen"], 1)
        self.assertFalse(two["dedupe"]["repeat"])

    def test_fact_churn_keeps_the_directive_key(self):
        one = ba.publish(self.dir, DEVICE, advice(), now=T0)
        # Same decision and settings, different measured facts (a new platform
        # observation): provenance changes, the directive identity does not, so
        # the device is not asked to re-apply an identical directive.
        churn = advice(publication={"state": "MATCHED", "buffer_ms": 6000,
                                    "measurement_fresh": True, "age_ms": 120})
        two = ba.publish(self.dir, DEVICE, churn, now=T0 + 10)
        self.assertNotEqual(one["facts_digest"], two["facts_digest"])
        self.assertNotEqual(one["digest"], two["digest"])
        self.assertNotEqual(one["advice_digest"], two["advice_digest"])
        self.assertEqual(one["dedupe"]["key"], two["dedupe"]["key"])
        self.assertEqual(two["dedupe"]["first_seen_unix"], T0)
        self.assertEqual(two["dedupe"]["seen"], 2)
        self.assertTrue(two["dedupe"]["repeat"])

    def test_dedupe_key_binds_the_device(self):
        one = ba.publish(self.dir, DEVICE, advice(), now=T0)
        other = ba.publish(self.dir, OTHER, advice(), now=T0)
        self.assertEqual(one["advice_digest"], other["advice_digest"])  # same decision
        self.assertNotEqual(one["digest"], other["digest"])            # device-bound
        self.assertNotEqual(one["dedupe"]["key"], other["dedupe"]["key"])

    def test_corrupt_ledger_restarts_without_failing(self):
        ba.publish(self.dir, DEVICE, advice(), now=T0)
        path = self.dir / (DEVICE + ".json")
        broken = json.loads(path.read_text(encoding="utf-8"))
        broken["dedupe"] = {"key": "0" * 32, "first_seen_unix": -5, "seen": 0,
                            "repeat": True}
        path.write_text(json.dumps(broken), encoding="utf-8")
        doc = ba.publish(self.dir, DEVICE, advice(), now=T0 + 10)
        self.assertEqual(doc["dedupe"]["seen"], 1)
        self.assertFalse(doc["dedupe"]["repeat"])


class AppLevelOnly(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="ape-advice-")
        self.addCleanup(self.tmp.cleanup)
        self.dir = pathlib.Path(self.tmp.name) / "brain-advice"

    def test_measured_system_map_is_disjoint_and_refused(self):
        self.assertEqual(len(MEASURED_NS_MAP), 21)
        for key in MEASURED_NS_MAP:
            self.assertNotIn(key, ba.APP_SETTINGS)
            self.assertTrue(ba.SYSTEM_KEY.fullmatch(key), key)
            doc = advice()
            doc["settings"] = {key: 1}
            with self.assertRaises(ba.PublicationError, msg=key):
                ba.publish(self.dir, DEVICE, doc, now=T0)

    def test_only_allowlisted_app_keys_are_published(self):
        doc = advice()
        doc["settings"] = {"exec": "rm -rf /"}
        with self.assertRaises(ba.PublicationError):
            ba.publish(self.dir, DEVICE, doc, now=T0)
        doc = advice()
        doc["settings"] = {"buffer_target_ms": 10 ** 9}
        with self.assertRaises(ba.PublicationError):
            ba.publish(self.dir, DEVICE, doc, now=T0)
        # A refused publication leaves no file behind (fail closed).
        self.assertFalse((self.dir / (DEVICE + ".json")).exists())

    def test_device_digest_commits_to_the_whole_settings_object(self):
        # El digest se calcula sobre el objeto `settings` completo, no sobre un
        # subconjunto: dos objetos que difieren en una clave dan digests distintos.
        # Por eso un consumidor que solo conoce su catálogo no puede reproducir el
        # digest del emisor si este añadió una clave nueva: el recibo se rechaza
        # entero (fail-closed, contrato §4.4).
        full = advice()
        full["settings"] = {"guard_enabled": True, "zap_max_attempts": 2}
        subset = advice()
        subset["settings"] = {"guard_enabled": True}
        full_digest = ba.device_advice_digest(DEVICE, full)
        subset_digest = ba.device_advice_digest(DEVICE, subset)
        self.assertNotEqual(full_digest, subset_digest)
        # El digest completo es el que publica el emisor; el subconjunto es lo que
        # recalcularía un consumidor que ignorase la clave nueva.
        self.assertEqual(ba.device_advice_digest(DEVICE, full), full_digest)

    def test_tampered_file_is_refused(self):
        ba.publish(self.dir, DEVICE, advice(), now=T0)
        path = self.dir / (DEVICE + ".json")
        doc = json.loads(path.read_text(encoding="utf-8"))
        doc["settings"] = {"guard_enabled": True}
        path.write_text(json.dumps(doc), encoding="utf-8")
        with self.assertRaises(ba.PublicationError):
            ba.load(self.dir, DEVICE, now=T0)

    def test_tampered_system_key_is_refused(self):
        ba.publish(self.dir, DEVICE, advice(), now=T0)
        path = self.dir / (DEVICE + ".json")
        doc = json.loads(path.read_text(encoding="utf-8"))
        doc["settings"] = {"pq_sharpness_enable": 1}
        path.write_text(json.dumps(doc), encoding="utf-8")
        with self.assertRaises(ba.PublicationError):
            ba.load(self.dir, DEVICE, now=T0)

    def test_tampered_expiry_window_is_refused(self):
        ba.publish(self.dir, DEVICE, advice(), now=T0)
        path = self.dir / (DEVICE + ".json")
        doc = json.loads(path.read_text(encoding="utf-8"))
        doc["expires_at_unix"] += 3600
        path.write_text(json.dumps(doc), encoding="utf-8")
        with self.assertRaises(ba.PublicationError):
            ba.load(self.dir, DEVICE, now=T0)

    def test_foreign_device_file_is_refused(self):
        ba.publish(self.dir, DEVICE, advice(), now=T0)
        path = self.dir / (DEVICE + ".json")
        doc = json.loads(path.read_text(encoding="utf-8"))
        doc["device_id"] = OTHER
        path.write_text(json.dumps(doc), encoding="utf-8")
        with self.assertRaises(ba.PublicationError):
            ba.load(self.dir, DEVICE, now=T0)


class VppPhaseOne(unittest.TestCase):
    def test_flag_is_disabled_by_construction(self):
        self.assertFalse(ba.VPP_WRITE_IMPLEMENTED)
        self.assertEqual(ba.VPP_FLAG, "APE_BRAIN_VPP_WRITE")
        self.assertEqual(ba.VPP_FLAG_DEFAULT, 0)
        self.assertEqual(ba.VPP_PHASE, 1)
        ba.assert_vpp_disabled({})
        ba.assert_vpp_disabled({"APE_BRAIN_VPP_WRITE": "0"})
        for value in ("1", "true", "yes", "2"):
            with self.assertRaises(RuntimeError):
                ba.assert_vpp_disabled({"APE_BRAIN_VPP_WRITE": value})

    def test_no_upstream_write_path_exists(self):
        # Phase 1 must not reach policy_deltas, the VPP settings or the network.
        for name in ("brain_advice.py", "quality_brain_service.py"):
            text = (ROOT / "server" / name).read_text(encoding="utf-8")
            self.assertNotIn("INSERT", text, name)
            self.assertNotIn("UPDATE policy_deltas", text, name)
            for module in ("sqlite3", "subprocess", "urllib", "socket", "requests"):
                pattern = r"(?:\bimport\s+%s\b|\bfrom\s+%s\b)" % (module, module)
                self.assertIsNone(re.search(pattern, text), f"{name}: {module}")


class ServicePublication(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="ape-advice-svc-")
        self.addCleanup(self.tmp.cleanup)
        self.base = pathlib.Path(self.tmp.name)
        (self.base / "state.json").write_text(json.dumps(
            {"last_device": DEVICE, "playback": "PLAYING",
             "publication": {"buffer_ms": 5000, "measurement_fresh": True,
                             "state_name": "MATCHED",
                             "metadata": {"title": "CANAL FHD"}}}), encoding="utf-8")
        self.args = SimpleNamespace(
            ott_state=str(self.base / "state.json"),
            master=str(self.base / "missing-master.json"),
            lab=str(self.base / "missing-lab.json"),
            out=str(self.base / "brain-state.json"),
            budget=str(self.base / "budget.json"),
            advice_dir=str(self.base / "brain-advice"),
            advice_ttl=30, interval=10)

    def test_tick_publishes_a_device_scoped_file(self):
        doc = svc.tick(self.args, 1)
        self.assertEqual(doc["publication"]["state"], "PUBLISHED")
        self.assertEqual(doc["publication"]["device_id"], DEVICE)
        self.assertEqual(doc["publication"]["seen"], 1)
        state, loaded = ba.load(self.args.advice_dir, DEVICE, now=doc["at_unix"])
        self.assertEqual(state, ba.FRESH)
        self.assertEqual(loaded["decision"], "HOLD")
        self.assertEqual(doc["advice"]["digest"], loaded["advice_digest"])
        self.assertFalse(doc["service"]["vpp_write_implemented"])
        svc.tick(self.args, 2)
        disk = json.loads((self.base / "brain-state.json").read_text(encoding="utf-8"))
        self.assertEqual(disk["publication"]["seen"], 2)
        self.assertTrue(disk["publication"]["repeat"])

    def test_no_device_means_no_publication(self):
        (self.base / "state.json").write_text(json.dumps({"playback": "UNKNOWN"}),
                                              encoding="utf-8")
        doc = svc.tick(self.args, 1)
        self.assertEqual(doc["publication"]["state"], "DISABLED")
        self.assertEqual(doc["publication"]["reason"], "NO_DEVICE")
        self.assertEqual(list(pathlib.Path(self.args.advice_dir).glob("*.json")), [])

    def test_publication_can_be_disabled(self):
        self.args.advice_dir = ""
        doc = svc.tick(self.args, 1)
        self.assertEqual(doc["publication"]["state"], "DISABLED")
        self.assertEqual(doc["publication"]["reason"], "NO_ADVICE_DIR")

    def test_publish_failure_is_contained(self):
        self.args.advice_dir = str(self.base / "state.json" / "nested")
        doc = svc.tick(self.args, 1)
        self.assertEqual(doc["publication"]["state"], "ERROR")
        self.assertIn(doc["publication"]["error"], ("NotADirectoryError", "OSError",
                                                    "FileExistsError"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
