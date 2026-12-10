import io
import json
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "server"))

import quality_brain as qb  # noqa: E402
import quality_llm as llm  # noqa: E402


def facts():
    return {"schema": qb.SCHEMA_FACTS, "device_id": "a" * 32, "playback": "INACTIVE",
            "publication": {"buffer_ms": None, "measurement_fresh": True},
            "session": {"error": "rare decoder reset"}, "probe": {},
            "profile": {"id": "P3"}, "buffer_floor_ms": 4000}


def triage_advice():
    return qb.advise(facts(), now=1000)


class Opener:
    def __init__(self, payload):
        self.payload = payload

    def __call__(self, request, timeout=None):
        self.request = request
        return io.BytesIO(json.dumps(self.payload).encode("utf-8"))


def reply(content):
    return {"choices": [{"message": {"content": json.dumps(content)}}]}


class Client(unittest.TestCase):
    def test_call_parses_json(self):
        opener = Opener(reply({"settings": {"buffer_target_ms": 5000},
                               "reason": "ok", "severity": "high"}))
        doc = llm.call("{}", key="k" * 32, opener=opener)
        self.assertEqual(doc["settings"], {"buffer_target_ms": 5000})

    def test_call_needs_a_key(self):
        with self.assertRaises(llm.LLMError):
            llm.call("{}", key=None, opener=Opener({}))

    def test_call_rejects_non_json(self):
        opener = Opener({"choices": [{"message": {"content": "sorry"}}]})
        with self.assertRaises(llm.LLMError):
            llm.call("{}", key="k" * 32, opener=opener)


class Governor(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="ape-llm-")
        self.addCleanup(self.tmp.cleanup)
        self.budget = qb.Budget(pathlib.Path(self.tmp.name) / "budget.json",
                                daily_calls=2, daily_tokens=4000, cooldown_s=0)

    def test_non_triage_never_calls(self):
        advice = qb.advise({"schema": qb.SCHEMA_FACTS, "playback": "PLAYING",
                            "publication": {"buffer_ms": 5000,
                                            "measurement_fresh": True},
                            "buffer_floor_ms": 4000})
        with mock.patch.object(llm, "call") as fake:
            out = llm.triage(facts(), advice, self.budget)
        self.assertFalse(out["used"])
        self.assertEqual(out["error"], "NOT_TRIAGE")
        fake.assert_not_called()

    def test_triage_with_budget_applies_allowlisted_settings(self):
        opener = Opener(reply({"settings": {"buffer_target_ms": 5000},
                               "reason": "raise reserve", "severity": "high"}))
        with mock.patch.object(llm, "load_key", return_value="k" * 32):
            out = llm.triage(facts(), triage_advice(), self.budget, opener=opener)
        self.assertTrue(out["used"])
        self.assertEqual(out["decision"], "HOLD_NATIVE")
        self.assertEqual(out["settings"], {"buffer_target_ms": 5000})
        self.assertEqual(self.budget.view()["calls"], 1)
        self.assertGreater(self.budget.view()["tokens"], 0)

    def test_invalid_settings_are_rejected(self):
        opener = Opener(reply({"settings": {"exec": "x"}, "reason": "bad",
                               "severity": "high"}))
        with mock.patch.object(llm, "load_key", return_value="k" * 32):
            out = llm.triage(facts(), triage_advice(), self.budget, opener=opener)
        self.assertFalse(out["used"])
        self.assertIn("setting not allowed", out["error"])
        self.assertEqual(self.budget.view()["calls"], 0)

    def test_budget_exhaustion_never_calls(self):
        self.budget = qb.Budget(pathlib.Path(self.tmp.name) / "b2.json",
                                daily_calls=0)
        with mock.patch.object(llm, "call") as fake:
            out = llm.triage(facts(), triage_advice(), self.budget)
        self.assertFalse(out["used"])
        self.assertEqual(out["error"], "DAILY_CALLS")
        fake.assert_not_called()

    def test_cooldown_after_spend(self):
        opener = Opener(reply({"settings": {}, "reason": "ok", "severity": "low"}))
        cool = qb.Budget(pathlib.Path(self.tmp.name) / "cool.json",
                         daily_calls=2, daily_tokens=4000, cooldown_s=300)
        with mock.patch.object(llm, "load_key", return_value="k" * 32):
            first = llm.triage(facts(), triage_advice(), cool, opener=opener)
            second = llm.triage(facts(), triage_advice(), cool, opener=opener)
        self.assertTrue(first["used"])
        self.assertFalse(second["used"])
        self.assertEqual(second["error"], "COOLDOWN")

    def test_enabled_flag(self):
        with mock.patch.dict("os.environ", {"APE_BRAIN_LLM": "1"}):
            self.assertTrue(llm.enabled())
        with mock.patch.dict("os.environ", {"APE_BRAIN_LLM": "0"}):
            self.assertFalse(llm.enabled())



class Privacy(unittest.TestCase):
    """t41/B6: la frontera de datos del LLM no deja pasar device_id/IP/rutas."""

    def setUp(self):
        self.facts = {
            "schema": qb.SCHEMA_FACTS, "device_id": "1" * 32, "playback": "INACTIVE",
            "publication": {"measurement_fresh": False,
                            "updated_at_unix": 1_800_000_000},
            "session": {"package": "studio.scillarium.ottnavigator",
                        "state": "ERROR",
                        "error": "fallo en /var/www/html/ape/x.php desde 10.1.2.3"},
            "probe": {}, "profile": {"id": "P3"}, "buffer_floor_ms": 4000,
            "platform": {"devstate": {"ip": "181.63.176.21",
                                      "path": "/dev/shm/ape_devstate_181.63.176.21.json"},
                         "policy": {"db_path": "/opt/netshield/data/conviva.db"}},
            "attempt": 0,
        }
        self.advice = qb.advise(self.facts, now=1_800_000_000)
        self.prompt = qb.build_llm_prompt(self.facts, self.advice)

    def test_private_values_never_reach_the_prompt(self):
        for secret in ("1" * 32, "181.63.176.21", "10.1.2.3",
                       "/dev/shm/", "/opt/netshield", "/var/www"):
            self.assertNotIn(secret, self.prompt, secret)

    def test_boundary_is_redacted_and_declared(self):
        payload = json.loads(self.prompt)
        self.assertEqual(payload["privacy"], qb.LLM_PRIVACY)
        self.assertNotIn("platform", payload["facts"])
        self.assertEqual(payload["facts"]["device_id"], "[device]")

    def test_prompt_stays_bounded(self):
        self.assertLessEqual(len(self.prompt), 24000)


if __name__ == "__main__":
    unittest.main(verbosity=2)
