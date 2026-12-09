import json
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "server"))

import quality_brain as qb  # noqa: E402
import quality_brain_service as svc  # noqa: E402


def facts(**over):
    base = {
        "schema": qb.SCHEMA_FACTS, "device_id": "a" * 32, "playback": "PLAYING",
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


class Clock:
    def __init__(self, value=1_800_000_000.0):
        self.value = value

    def __call__(self):
        return self.value


class Steady(unittest.TestCase):
    def test_playing_fresh_is_hold_with_zero_tokens(self):
        doc = qb.advise(facts(), now=1000)
        self.assertEqual(doc["schema"], qb.SCHEMA_ADVICE)
        self.assertEqual(doc["decision"], "HOLD")
        self.assertEqual(doc["reason_code"], "STEADY")
        self.assertTrue(doc["deterministic"])
        self.assertEqual(doc["token_cost"], 0)
        self.assertEqual(doc["settings"], {})
        self.assertEqual(len(doc["digest"]), 64)

    def test_same_facts_same_advice(self):
        one = qb.advise(facts(), now=1000)
        two = qb.advise(facts(), now=2000)
        self.assertEqual(one["facts_digest"], two["facts_digest"])
        self.assertEqual(one["decision"], two["decision"])
        self.assertEqual(one["digest"], two["digest"])


class Buffer(unittest.TestCase):
    def test_low_buffer_raises_to_floor(self):
        doc = qb.advise(facts(publication={"buffer_ms": 900, "measurement_fresh": True}),
                        now=1000)
        self.assertEqual(doc["decision"], "RAISE_BUFFER")
        self.assertEqual(doc["settings"], {"buffer_target_ms": 4000})

    def test_no_floor_no_invention(self):
        doc = qb.advise(facts(buffer_floor_ms=None,
                              publication={"buffer_ms": 900, "measurement_fresh": True}),
                        now=1000)
        self.assertEqual(doc["decision"], "HOLD")


class Errors(unittest.TestCase):
    def test_audio_route_error_holds_without_zapping(self):
        doc = qb.advise(facts(playback="INACTIVE",
                              session={"error": "Audio por Bluetooth desconectado"}),
                        now=1000)
        self.assertEqual(doc["decision"], "HOLD_AUDIO_ROUTE")
        self.assertEqual(doc["settings"], {"osd_state": "AUDIO_ROUTE"})

    def test_hls_chain_unplayable_ts_reachable(self):
        doc = qb.advise(facts(playback="INACTIVE",
                              probe={"segment_status": 403, "ts_status": 200}),
                        now=1000)
        self.assertEqual(doc["decision"], "FAILOVER_TS")

    def test_4xx_backoff_then_failover(self):
        one = qb.advise(facts(playback="INACTIVE", attempt=0,
                              probe={"segment_status": 403, "ts_status": 403}),
                        now=1000)
        self.assertEqual(one["decision"], "RETRY_BACKOFF")
        self.assertEqual(one["settings"]["retry_backoff_ms"], 1000)
        two = qb.advise(facts(playback="INACTIVE", attempt=1,
                              probe={"segment_status": 403, "ts_status": 403}),
                        now=1000)
        self.assertEqual(two["settings"]["retry_backoff_ms"], 2000)
        three = qb.advise(facts(playback="INACTIVE", attempt=2,
                                probe={"segment_status": 403, "ts_status": 403}),
                          now=1000)
        self.assertEqual(three["decision"], "FAILOVER_SOURCE")

    def test_freeze_recovers(self):
        doc = qb.advise(facts(player={"path": "ape", "freeze": True}), now=1000)
        self.assertEqual(doc["decision"], "RECOVER_ZAP")
        self.assertEqual(doc["settings"], {"guard_enabled": True,
                                           "zap_max_attempts": 2,
                                           "zap_window_s": 30})

    def test_stale_is_observe_only(self):
        doc = qb.advise(facts(playback="INACTIVE",
                              publication={"measurement_fresh": False}), now=1000)
        self.assertEqual(doc["decision"], "OBSERVE")

    def test_unknown_error_is_triage(self):
        doc = qb.advise(facts(playback="INACTIVE", session={"error": "decoder reset"}),
                        now=1000)
        self.assertEqual(doc["decision"], "TRIAGE")


class Sanitization(unittest.TestCase):
    def test_urls_never_reach_the_brain(self):
        doc = qb.advise(facts(playback="INACTIVE",
                             session={"error": "fail https://user:pass@host/live/u/p/x"}),
                        now=1000)
        text = json.dumps(doc)
        self.assertNotIn("https://", text)
        self.assertNotIn("pass", text)

    def test_credential_keys_are_dropped(self):
        clean = qb.sanitize_facts({"schema": qb.SCHEMA_FACTS, "token": "abc",
                                   "token_hash": "x", "nested": {"password": "y",
                                                                 "ok": 1}})
        self.assertNotIn("token", clean)
        self.assertNotIn("token_hash", clean)
        self.assertEqual(clean["nested"], {"ok": 1})

    def test_settings_allowlist(self):
        with self.assertRaises(qb.BrainError):
            qb.validate_settings({"exec": "rm -rf /"})
        with self.assertRaises(qb.BrainError):
            qb.validate_settings({"buffer_target_ms": 10 ** 9})
        self.assertEqual(qb.validate_settings({"profile_id": "P3.5"}),
                         {"profile_id": "P3.5"})


class BudgetGovernor(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="ape-brain-")
        self.addCleanup(self.tmp.cleanup)
        self.path = pathlib.Path(self.tmp.name) / "budget.json"
        self.clock = Clock()

    def budget(self, **kw):
        return qb.Budget(self.path, clock=self.clock, **kw)

    def test_cooldown_and_spend(self):
        budget = self.budget(daily_calls=2, cooldown_s=300)
        doc = qb.advise(facts(playback="INACTIVE", session={"error": "rare"}),
                        now=self.clock())
        allowed, why = budget.allow(doc["facts_digest"], 100)
        self.assertTrue(allowed)
        self.assertEqual(why, "OK")
        budget.spend(doc["facts_digest"], 100)
        self.assertEqual(budget.view()["calls"], 1)
        self.assertEqual(budget.view()["tokens"], 100)
        blocked, why = budget.allow(doc["facts_digest"], 100)
        self.assertFalse(blocked)
        self.assertEqual(why, "COOLDOWN")

    def test_daily_limits(self):
        budget = self.budget(daily_calls=1, cooldown_s=0)
        self.assertTrue(budget.allow("a" * 64, 10)[0])
        budget.spend("a" * 64, 10)
        blocked, why = budget.allow("b" * 64, 10)
        self.assertFalse(blocked)
        self.assertEqual(why, "DAILY_CALLS")
        tokens = self.budget(daily_tokens=10)
        self.assertFalse(tokens.allow("c" * 64, 11)[0])

    def test_govern_downgrades_without_budget(self):
        budget = self.budget(daily_calls=0)
        doc = qb.advise(facts(playback="INACTIVE", session={"error": "rare"}))
        out = qb.govern(doc, budget, tokens=10)
        self.assertFalse(out["llm_allowed"])
        self.assertEqual(out["decision"], "SURFACE_ERROR")
        self.assertEqual(out["reason_code"], "LLM_DAILY_CALLS")

    def test_govern_passes_when_available(self):
        budget = self.budget()
        doc = qb.advise(facts(playback="INACTIVE", session={"error": "rare"}))
        out = qb.govern(doc, budget, tokens=10)
        self.assertTrue(out["llm_allowed"])
        self.assertEqual(out["decision"], "TRIAGE")
        self.assertEqual(out["llm_reason"], "OK")

    def test_prompt_is_bounded_and_clean(self):
        doc = qb.advise(facts(playback="INACTIVE",
                              session={"error": "https://host/x"}))
        prompt = qb.build_llm_prompt(facts(playback="INACTIVE",
                                           session={"error": "https://host/x"}), doc)
        self.assertNotIn("https://", prompt)
        self.assertLessEqual(len(prompt), 24000)
        self.assertIn("allowlist", prompt)


class ServiceFacts(unittest.TestCase):
    def test_live_title_resolves_slot_and_floor(self):
        state = {"last_device": "a" * 32, "playback": "INACTIVE",
                 "publication": {"state_name": "UNKNOWN", "buffer_ms": None,
                                 "measurement_fresh": False,
                                 "publication_age_ms": 5000,
                                 "package": "studio.scillarium.ottnavigator",
                                 "metadata": {"title": "UK┃ SKY SPORTS 1 4K"}}}
        master = {"profiles": {"P0": {"settings": {"playerBuffer": 6000}},
                               "P3": {"settings": {"bufferSeconds": 4}}}}
        facts = svc.facts_from(state, master)
        self.assertEqual(facts["schema"], qb.SCHEMA_FACTS)
        self.assertEqual(facts["playback"], "INACTIVE")
        self.assertEqual(facts["profile"]["id"], "P0")  # 4K + SKY premium
        self.assertEqual(facts["buffer_floor_ms"], 6000)
        self.assertFalse(facts["publication"]["measurement_fresh"])

    def test_default_profile_and_seconds_floor(self):
        facts = svc.facts_from(
            {"playback": "PLAYING",
             "publication": {"metadata": {"title": "CANAL"}}},
            {"profiles": {"P3": {"settings": {"bufferSeconds": 3}}}})
        self.assertEqual(facts["profile"]["id"], "P3")
        self.assertEqual(facts["buffer_floor_ms"], 3000)

    def test_tick_writes_a_state_with_advice_and_budget(self):
        from types import SimpleNamespace
        tmp = tempfile.TemporaryDirectory(prefix="ape-brain-svc-")
        self.addCleanup(tmp.cleanup)
        base = pathlib.Path(tmp.name)
        (base / "state.json").write_text(json.dumps(
            {"last_device": "a" * 32, "playback": "PLAYING",
             "publication": {"buffer_ms": 5000, "measurement_fresh": True,
                             "state_name": "MATCHED",
                             "metadata": {"title": "CANAL FHD"}}}), encoding="utf-8")
        args = SimpleNamespace(ott_state=str(base / "state.json"),
                               master=str(base / "missing-master.json"),
                               lab=str(base / "missing-lab.json"),
                               out=str(base / "brain-state.json"),
                               budget=str(base / "budget.json"),
                               advice_dir=str(base / "brain-advice"),
                               advice_ttl=30, interval=10)
        doc = svc.tick(args, 1)
        disk = json.loads((base / "brain-state.json").read_text(encoding="utf-8"))
        self.assertEqual(disk["schema"], "ape.brain.state/1")
        self.assertEqual(disk["advice"]["decision"], "HOLD")
        self.assertEqual(disk["budget"]["schema"], qb.SCHEMA_BUDGET)
        self.assertEqual(disk["facts"]["profile"]["id"], "P3")
        self.assertEqual(doc["advice"]["facts_digest"], disk["advice"]["facts_digest"])
        # One app-level, device-scoped advice file; nothing else is written.
        self.assertEqual(disk["publication"]["state"], "PUBLISHED")
        self.assertEqual(sorted(p.name for p in (base / "brain-advice").iterdir()),
                         [disk["publication"]["device_id"] + ".json"])


class SessionErrorFacts(unittest.TestCase):
    """t6: the MediaSession error is a fact, so HOLD_AUDIO_ROUTE can fire."""

    def state(self, error=None, state_name="ERROR"):
        publication = {"state_name": state_name, "buffer_ms": None,
                       "measurement_fresh": False, "publication_age_ms": 3000,
                       "package": "studio.scillarium.ottnavigator",
                       "state": 7, "metadata": {"title": "CANAL"}}
        if error is not None:
            publication["error"] = error
        return {"last_device": "a" * 32, "playback": "INACTIVE",
                "publication": publication}

    def test_699_state_without_error_invents_nothing(self):
        facts = svc.facts_from(self.state(state_name="UNKNOWN"), {})
        self.assertIsNone(facts["session"]["error"])
        self.assertEqual(qb.advise(facts, now=1000)["decision"], "OBSERVE")

    def test_audio_route_error_produces_hold_audio_route(self):
        facts = svc.facts_from(self.state("Audio por Bluetooth desconectado"), {})
        self.assertEqual(facts["session"]["error"], "Audio por Bluetooth desconectado")
        self.assertEqual(facts["session"]["state"], "ERROR")
        self.assertEqual(facts["publication"]["state"], "ERROR")
        doc = qb.advise(facts, now=1000)
        self.assertEqual(doc["decision"], "HOLD_AUDIO_ROUTE")
        self.assertEqual(doc["reason_code"], "AUDIO_ROUTE_ERROR")
        self.assertEqual(doc["settings"], {"osd_state": "AUDIO_ROUTE"})

    def test_unknown_error_produces_triage(self):
        facts = svc.facts_from(self.state("decoder reset 0x8"), {})
        doc = qb.advise(facts, now=1000)
        self.assertEqual(doc["decision"], "TRIAGE")
        self.assertEqual(doc["reason_code"], "UNCLASSIFIED_ERROR")

    def test_urls_and_credentials_never_become_facts(self):
        facts = svc.facts_from(
            self.state("fallo https://user:pass@host/live/u/p/1.m3u8 token=abc123"), {})
        text = json.dumps(facts) + qb.build_llm_prompt(facts, qb.advise(facts, now=1000))
        self.assertNotIn("https://", text)
        self.assertNotIn("pass@host", text)
        self.assertNotIn("abc123", text)
        self.assertIn("fallo", facts["session"]["error"])

    def test_error_text_is_capped(self):
        facts = svc.facts_from(self.state("e" * 400), {})
        self.assertLessEqual(len(facts["session"]["error"]), 240)

    def test_tick_maps_the_error_into_the_advice(self):
        from types import SimpleNamespace
        tmp = tempfile.TemporaryDirectory(prefix="ape-brain-error-")
        self.addCleanup(tmp.cleanup)
        base = pathlib.Path(tmp.name)
        (base / "state.json").write_text(json.dumps(
            {"last_device": "a" * 32, "playback": "INACTIVE",
             "publication": {"state_name": "ERROR", "state": 7,
                             "measurement_fresh": False,
                             "error": "Audio por Bluetooth desconectado",
                             "metadata": {"title": "CANAL FHD"}}}), encoding="utf-8")
        args = SimpleNamespace(ott_state=str(base / "state.json"),
                               master=str(base / "missing-master.json"),
                               lab=str(base / "missing-lab.json"),
                               out=str(base / "brain-state.json"),
                               budget=str(base / "budget.json"),
                               advice_dir=str(base / "brain-advice"),
                               advice_ttl=30, interval=10)
        doc = svc.tick(args, 1)
        self.assertEqual(doc["advice"]["decision"], "HOLD_AUDIO_ROUTE")
        self.assertEqual(doc["advice"]["settings"], {"osd_state": "AUDIO_ROUTE"})
        published = pathlib.Path(args.advice_dir) / (doc["publication"]["device_id"] + ".json")
        self.assertTrue(published.is_file())
        self.assertEqual(json.loads(published.read_text(encoding="utf-8"))["settings"],
                         {"osd_state": "AUDIO_ROUTE"})


if __name__ == "__main__":
    unittest.main(verbosity=2)
