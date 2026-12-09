#!/usr/bin/env python3
"""Real loopback HTTP tests for the device-scoped brain advice route.

Synthetic credentials and synthetic advice only: this file never touches the
production store, a real device token, the provider or the VPP.
"""
import hashlib
import json
import os
import pathlib
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import uuid
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "server"))

import brain_advice as ba  # noqa: E402
import quality_brain as qb  # noqa: E402
import quality_brain_service as svc  # noqa: E402
from types import SimpleNamespace  # noqa: E402

MASTER = ROOT / "server" / "APE-Fusion-Premium-OTT-API.json"
DEVICE = "16dcd7d0d9b046149c7c0391f467f40a"
OTHER = "8c62d2ac0bc94b4bea7eee65544a033c"

RECEIPT_KEYS = {
    "schema", "state", "device_id", "decision", "reason_code", "deterministic",
    "token_cost", "facts_digest", "advice_digest", "digest", "at_unix",
    "issued_at_unix", "expires_at_unix", "ttl_s", "ttl_total_s", "dedupe",
    "settings_scope", "settings_namespace", "allowed_settings", "settings",
    "effect",
}


def synthetic_advice(now):
    facts = {
        "schema": qb.SCHEMA_FACTS, "device_id": DEVICE, "playback": "PLAYING",
        "publication": {"state": "MATCHED", "buffer_ms": 900,
                        "measurement_fresh": True, "age_ms": 40},
        "session": {"package": "studio.scillarium.ottnavigator",
                    "state": "PLAYING", "error": None},
        "probe": {"manifest_status": 200, "segment_status": 200, "ts_status": 200},
        "player": {"path": "ott", "freeze": False},
        "profile": {"id": "P3"}, "buffer_floor_ms": 4000, "attempt": 0,
    }
    return qb.advise(facts, now=now)


class AdviceRoute(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="ape-advice-http-")
        self.addCleanup(self.tmp.cleanup)
        self.base = pathlib.Path(self.tmp.name)
        store = self.base / "store"
        (store / "brain-advice").mkdir(parents=True)
        (store / "brain-state.json").write_text(
            json.dumps({"schema": "ape.brain.state/1", "at_unix": 0}),
            encoding="utf-8")
        (self.base / "catalog").mkdir()
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            self.port = sock.getsockname()[1]
        self.url = "http://127.0.0.1:%d/ape/ott/" % self.port
        self.open = build_opener(ProxyHandler({})).open
        self.tokens = {name: uuid.uuid4().hex + uuid.uuid4().hex
                       for name in ("read", "write", "agent", "owner")}
        device_tokens = {"device": uuid.uuid4().hex + uuid.uuid4().hex,
                         "other": uuid.uuid4().hex + uuid.uuid4().hex}
        self.tokens.update(device_tokens)
        keys = {hashlib.sha256(device_tokens["device"].encode()).hexdigest(): DEVICE,
                hashlib.sha256(device_tokens["other"].encode()).hexdigest(): OTHER}
        (self.base / "aure-keys.json").write_text(json.dumps(keys), encoding="utf-8")
        (self.base / "aure-owner.token").write_text(self.tokens["owner"], encoding="utf-8")
        env = {k: v for k, v in os.environ.items() if not k.startswith("APE_")}
        env.update(
            APE_STORE=str(store), APE_MASTER=str(MASTER), APE_PORT=str(self.port),
            APE_WRITE_TOKEN=self.tokens["write"], APE_READ_TOKEN=self.tokens["read"],
            APE_AGENT_TOKEN=self.tokens["agent"],
            APE_AURE_TOKEN_FILE=str(self.base / "aure-owner.token"),
            APE_AURE_KEYS_FILE=str(self.base / "aure-keys.json"),
            APE_BRAIN_ADVICE_DIR=str(store / "brain-advice"),
            APE_CATALOG_DIR=str(self.base / "catalog"), APE_MIN_FREE_BYTES="0")
        self.proc = subprocess.Popen([sys.executable, str(ROOT / "server/server.py")],
                                     env=env, cwd=str(self.base),
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(self.stop)
        for _ in range(100):
            if self.proc.poll() is not None:
                self.fail("isolated API stopped")
            try:
                if self.call("osd-health")[0] == 200:
                    break
            except (OSError, URLError):
                pass
            time.sleep(0.05)
        else:
            self.fail("isolated API did not start")
        self.advice_dir = store / "brain-advice"
        self.now = int(time.time())
        self.advice = synthetic_advice(self.now)
        self.published = ba.publish(self.advice_dir, DEVICE, self.advice,
                                    now=self.now, ttl_s=60)

    def stop(self):
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(5)

    def call(self, route, auth=None, device=None, method="GET", body=None,
             ctype="application/json"):
        headers = {"Accept": "application/json"}
        if auth:
            headers["Authorization"] = "Bearer " + self.tokens[auth]
        if device:
            headers["X-APE-Device-ID"] = device
        if body is not None:
            headers["Content-Type"] = ctype
        request = Request(self.url + route, data=body, headers=headers, method=method)
        try:
            with self.open(request, timeout=5) as response:
                return response.status, response.read(), response.headers
        except HTTPError as error:
            return error.code, error.read(), error.headers

    def advice_json(self, **kwargs):
        code, body, headers = self.call("brain/advice", **kwargs)
        return code, (json.loads(body) if body.startswith(b"{") else body), headers

    def test_closed_without_an_installation_credential(self):
        code, body, _ = self.call("brain/advice")
        self.assertEqual(code, 404)
        self.assertEqual(body, b"Not found")
        for name in ("read", "write", "agent", "owner"):
            code, body, _ = self.call("brain/advice", auth=name, device=DEVICE)
            self.assertEqual(code, 404, name)
            self.assertEqual(body, b"Not found", name)

    def test_device_header_must_match_the_credential(self):
        self.assertEqual(self.call("brain/advice", auth="device")[0], 404)
        self.assertEqual(self.call("brain/advice", auth="device", device=OTHER)[0], 404)
        self.assertEqual(self.call("brain/advice", auth="device", device="not-hex")[0], 404)
        self.assertEqual(self.call("brain/advice", auth="device", device=DEVICE)[0], 200)
        # A second valid installation credential cannot read the first device.
        code, body, _ = self.advice_json(auth="other", device=OTHER)
        self.assertEqual(code, 404)
        self.assertEqual(body["state"], "N/D")
        self.assertEqual(body["reason"], ba.REASON_ABSENT)

    def test_serves_only_this_device_directive(self):
        code, body, headers = self.advice_json(auth="device", device=DEVICE)
        self.assertEqual(code, 200)
        self.assertEqual(set(body), RECEIPT_KEYS)
        self.assertEqual(body["schema"], ba.SCHEMA_RECEIPT)
        self.assertEqual(body["state"], ba.FRESH)
        self.assertEqual(body["device_id"], DEVICE)
        self.assertEqual(body["decision"], "RAISE_BUFFER")
        self.assertEqual(body["settings"], {"buffer_target_ms": 4000})
        self.assertEqual(body["settings_scope"], "app_level")
        self.assertTrue(0 < body["ttl_s"] <= 60)
        self.assertEqual(len(body["digest"]), 64)
        self.assertEqual(len(body["dedupe"]["key"]), 32)
        self.assertEqual(body["effect"]["policy_deltas"], "NOT_WRITTEN")
        self.assertFalse(body["effect"]["system_settings"])
        self.assertEqual(body["effect"]["vpp_phase"], 1)
        self.assertEqual(body["effect"]["flag_default"], 0)
        text = json.dumps(body)
        self.assertNotIn(self.tokens["device"], text)
        self.assertNotIn("http", text)
        self.assertNotIn("facts", body)
        self.assertEqual(headers["Content-Type"], "application/json; charset=utf-8")
        self.assertIn("no-store", headers["Cache-Control"])
        # The route is read-only and rejects query strings like every other route.
        self.assertEqual(self.call("brain/advice", auth="device", device=DEVICE,
                                   method="POST", body=b"{}")[0], 404)
        self.assertEqual(self.call("brain/advice?x=1", auth="device", device=DEVICE)[0], 404)

    def test_stale_publication_is_nodata(self):
        ba.publish(self.advice_dir, DEVICE, self.advice, now=self.now - 3600, ttl_s=60)
        code, body, _ = self.advice_json(auth="device", device=DEVICE)
        self.assertEqual(code, 404)
        self.assertEqual(body["state"], "N/D")
        self.assertEqual(body["reason"], ba.REASON_STALE)
        self.assertEqual(body["settings"], {})
        self.assertIsNone(body["digest"])
        self.assertEqual(body["effect"]["policy_deltas"], "NOT_WRITTEN")

    def test_dedupe_is_stable_and_reads_do_not_mutate(self):
        _, first, _ = self.advice_json(auth="device", device=DEVICE)
        _, second, _ = self.advice_json(auth="device", device=DEVICE)
        self.assertEqual(first["digest"], second["digest"])
        self.assertEqual(first["dedupe"]["key"], second["dedupe"]["key"])
        self.assertEqual(second["dedupe"]["seen"], 1)
        self.assertFalse(second["dedupe"]["repeat"])
        # The producer republishes the same directive: seen grows, key does not.
        ba.publish(self.advice_dir, DEVICE, synthetic_advice(int(time.time())),
                   now=int(time.time()), ttl_s=60)
        code, third, _ = self.advice_json(auth="device", device=DEVICE)
        self.assertEqual(code, 200)
        self.assertEqual(third["dedupe"]["key"], first["dedupe"]["key"])
        self.assertEqual(third["dedupe"]["seen"], 2)
        self.assertTrue(third["dedupe"]["repeat"])

    def test_tampered_publication_is_unavailable(self):
        path = self.advice_dir / (DEVICE + ".json")
        doc = json.loads(path.read_text(encoding="utf-8"))
        doc["settings"] = {"pq_sharpness_enable": 1}   # a VPP/system key
        path.write_text(json.dumps(doc), encoding="utf-8")
        code, body, _ = self.call("brain/advice", auth="device", device=DEVICE)
        self.assertEqual(code, 503)
        self.assertEqual(body, b"Advice unavailable")
        doc["settings"] = {}
        path.write_text(json.dumps(doc), encoding="utf-8")
        self.assertEqual(self.call("brain/advice", auth="device", device=DEVICE)[0], 503)

    def test_operator_view_stays_separate(self):
        code, _, _ = self.call("brain/state", auth="read")
        self.assertEqual(code, 200)
        self.assertEqual(self.call("brain/state", auth="device")[0], 404)
        self.assertEqual(self.call("brain/state", auth="device", device=DEVICE)[0], 404)

    def test_media_session_error_becomes_a_hold_audio_route_directive(self):
        # 700 payload: MediaSession error travels ott-session -> brain -> advice.
        payload = {
            "schema": "ape.ott.media_session/1", "device_id": DEVICE,
            "agent_session": uuid.uuid4().hex, "seq": 1, "event": "state_change",
            "sample_age_ms": 0, "fixture": False,
            "session": {"package": "studio.scillarium.ottnavigator",
                        "token_hash": "b" * 32, "active": False, "state": 7,
                        "state_name": "ERROR", "actions": 0, "position_ms": -1,
                        "buffered_ms": -1, "speed": 0.0, "updated_ms": 1000,
                        "received_ms": 1100,
                        "error": "Audio por Bluetooth desconectado https://host/x token=abc",
                        "metadata": {"title": "CANAL", "media_id": None, "artist": None,
                                     "album": None, "display_title": None}}}
        code, body, _ = self.call("ott-session", auth="device", device=DEVICE,
                                  method="POST", body=json.dumps(payload).encode())
        self.assertEqual(code, 200)
        publication = json.loads(body)["state"]["publication"]
        self.assertEqual(publication["state_name"], "ERROR")
        self.assertEqual(publication["error"],
                         "Audio por Bluetooth desconectado [url] token=[redacted]")
        store = self.advice_dir.parent
        args = SimpleNamespace(
            ott_state=str(store / "ott-session-state.json"), master=str(MASTER),
            lab=str(self.base / "lab.json"), out=str(store / "brain-state.json"),
            budget=str(self.base / "budget.json"), advice_dir=str(self.advice_dir),
            advice_ttl=60, interval=10, platform=False)
        doc = svc.tick(args, 1)
        self.assertEqual(doc["advice"]["decision"], "HOLD_AUDIO_ROUTE")
        self.assertEqual(doc["advice"]["reason_code"], "AUDIO_ROUTE_ERROR")
        self.assertEqual(doc["advice"]["settings"], {"osd_state": "AUDIO_ROUTE"})
        self.assertEqual(doc["publication"]["state"], "PUBLISHED")
        code, advice, _ = self.advice_json(auth="device", device=DEVICE)
        self.assertEqual(code, 200)
        self.assertEqual(advice["decision"], "HOLD_AUDIO_ROUTE")
        self.assertEqual(advice["settings"], {"osd_state": "AUDIO_ROUTE"})
        self.assertGreater(advice["ttl_s"], 0)
        text = json.dumps(advice)
        # The directive never echoes the player's error text or its URL.
        self.assertNotIn("Bluetooth", text)
        self.assertNotIn("http", text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
