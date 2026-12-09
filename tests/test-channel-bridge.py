import json
import os
import pathlib
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
import uuid
from http.server import ThreadingHTTPServer

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "server"))

import channel_bridge as cb  # noqa: E402
import channel_master as cm  # noqa: E402
import xtream_catalog as xc  # noqa: E402

MASTER = """#EXTM3U
#EXT-X-STREAM-INF:BANDWIDTH=8000000,RESOLUTION=3840x2160,CODECS="hvc1.2.4.L153",FRAME-RATE=60.000
v4k.m3u8
#EXT-X-STREAM-INF:BANDWIDTH=5200000,RESOLUTION=1920x1080,CODECS="avc1.640028",FRAME-RATE=60.000
v1080avc.m3u8
#EXT-X-STREAM-INF:BANDWIDTH=4000000,RESOLUTION=1920x1080,CODECS="av01.0.08M.08",FRAME-RATE=60.000
v1080av1.m3u8
#EXT-X-STREAM-INF:BANDWIDTH=2500000,RESOLUTION=1280x720,CODECS="avc1.4d401f",FRAME-RATE=30.000
v720.m3u8
#EXT-X-STREAM-INF:BANDWIDTH=9000000,RESOLUTION=7680x4320,CODECS="hvc1",FRAME-RATE=30.000
v8k.m3u8
"""

MEDIA = """#EXTM3U
#EXT-X-VERSION:3
#EXT-X-TARGETDURATION:2
#EXTINF:2.000,
seg0.ts
#EXTINF:2.000,
seg1.ts
"""

LOCAL_TOKEN = "l" * 32


def entry(account, sid, name):
    return xc.Entry(account=account, stream_id=sid, name=name,
                    group="COL┃ COLOMBIA", tvg_id=f"{account}-{sid}", logo="",
                    url=f"http://provider.example/live/u/p/{sid}.m3u8")


class Clock:
    def __init__(self, value=1000.0):
        self.value = value

    def __call__(self):
        return self.value


class FakeSource:
    def __init__(self):
        self.entries = [entry("principal", 1001, "COL┃ TELE CARIBE FHD"),
                        entry("principal", 2002, "APE LAB MEDIA")]
        self.segment_status = 200
        self.ts_status = 0

    def fetch_account(self, account):
        return list(self.entries)

    def manifest(self, url, timeout):
        if url.endswith("/1001.m3u8"):
            return 200, MASTER
        if url.endswith("/2002.m3u8"):
            return 200, MEDIA
        if re.search(r"/v(4k|1080avc|1080av1|720|8k)\.m3u8$", url):
            return 200, MEDIA
        return 404, ""

    def segment(self, url, timeout):
        return self.segment_status if url.endswith("seg0.ts") else 403

    def ts(self, url, timeout):
        return self.ts_status


class BridgeCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="ape-bridge-")
        self.addCleanup(self.tmp.cleanup)
        self.dir = pathlib.Path(self.tmp.name)
        self.registry = self.dir / "registry.json"
        self.registry.write_text(json.dumps({
            "schema": "ape.xtream.accounts/1",
            "accounts": [{"id": "principal", "label": "Proveedor principal",
                          "base_url": "http://provider.example", "username": "u",
                          "password": "p", "enabled": True, "output": "m3u8"}],
        }), encoding="utf-8")
        self.key = self.dir / "key"
        self.key.write_bytes(b"k" * 32)
        self.local = self.dir / "local.token"
        self.local.write_text(LOCAL_TOKEN, encoding="utf-8")
        self.clock = Clock()
        self.source = FakeSource()

    def bridge(self, floor=1):
        return cb.Bridge(self.registry, key_file=self.key, local_file=self.local,
                         fetch_account=self.source.fetch_account,
                         fetch_manifest=self.source.manifest,
                         fetch_segment=self.source.segment,
                         fetch_ts=self.source.ts,
                         clock=self.clock, floor=floor)


class State(BridgeCase):
    def test_state_counts(self):
        bridge = self.bridge()
        state = bridge.state()
        self.assertEqual(state["schema"], "ape.channel.bridge.state/1")
        self.assertEqual(state["channels"], 2)
        self.assertEqual(state["profiles"], 12)
        self.assertEqual(state["lab"], {"profiles": 12, "stages": 84,
                                        "canvas_cells": 60, "norms": 13})
        self.assertEqual(state["accounts_ok"], ["principal"])
        self.assertTrue(state["token_ready"])
        self.assertTrue(state["local_token_ready"])
        self.assertFalse(state["filters_applied"])
        self.assertEqual(state["delivery"], "native_ott")
        self.assertIsNone(state["last_error"])

    def test_channels_page_has_no_credentials(self):
        bridge = self.bridge()
        page = bridge.channels_page(0, 10)
        self.assertEqual(page["total"], 2)
        self.assertEqual(len(page["channels"]), 2)
        text = json.dumps(page, ensure_ascii=False)
        self.assertNotIn("/live/", text)
        self.assertNotIn("provider.example", text)

    def test_floor_blocks_publication(self):
        bridge = self.bridge(floor=100)
        state = bridge.state()
        self.assertEqual(state["channels"], 0)
        self.assertIn("floor", state["last_error"])

    def test_floor_keeps_previous_set(self):
        bridge = self.bridge(floor=1)
        self.assertEqual(bridge.state()["channels"], 2)
        self.source.entries = []
        self.clock.value += cb.SYNC_TTL + 1
        state = bridge.state()
        self.assertEqual(state["channels"], 2)
        self.assertIn("floor", state["last_error"])


class Recipes(BridgeCase):
    def test_channel_recipe_p3(self):
        bridge = self.bridge()
        obj = bridge.channel_recipe("principal-1001", "P3")
        self.assertEqual(obj["schema"], "ape.channel.recipe/1")
        self.assertEqual(obj["status"], "ASSEMBLED")
        self.assertEqual(obj["delivery"]["variant"]["height"], 1080)
        self.assertEqual(obj["delivery"]["variant"]["codec"], "av01.0.08M.08")
        self.assertEqual(obj["delivery"]["filters"], "not_applied")
        self.assertEqual(obj["profile"]["stages"], 7)
        self.assertEqual(obj["probe"]["manifest_status"], 200)
        self.assertIsNotNone(obj["probe"]["segment_status"])
        text = json.dumps(obj, ensure_ascii=False)
        self.assertNotIn("provider.example/live", text)
        self.assertNotIn("http://provider.example", text)

    def test_channel_recipe_profile_fails_closed(self):
        bridge = self.bridge()
        obj = bridge.channel_recipe("principal-1001", "P5")
        self.assertEqual(obj["status"], "ASSEMBLED_FAIL")
        self.assertEqual(obj["delivery"]["variant"], None)
        self.assertEqual([g["status"] for g in obj["gates"] if g["id"] == "variant"], ["FAIL"])

    def test_media_only_channel(self):
        bridge = self.bridge()
        obj = bridge.channel_recipe("principal-2002", "P3")
        self.assertEqual(obj["status"], "ASSEMBLED")
        self.assertIsNone(obj["delivery"]["variant"])
        self.assertEqual(obj["delivery"]["source"], "source_single")
        self.assertEqual([g["status"] for g in obj["gates"] if g["id"] == "variant"], ["N/D"])

    def test_unknown_channel_and_profile(self):
        bridge = self.bridge()
        with self.assertRaises(cb.BridgeError) as ctx:
            bridge.channel_recipe("nope", "P3")
        self.assertEqual(ctx.exception.status, 404)
        with self.assertRaises(cb.BridgeError) as ctx:
            bridge.channel_recipe("principal-1001", "P9")
        self.assertEqual(ctx.exception.status, 400)

    def test_matrix(self):
        bridge = self.bridge()
        matrix = bridge.matrix(["principal-1001"], ["P1", "P3", "P5"])
        self.assertEqual(matrix["schema"], "ape.channel.bridge.matrix/1")
        cells = matrix["rows"][0]["cells"]
        self.assertEqual(cells["P1"]["delivery_height"], 2160)
        self.assertEqual(cells["P3"]["delivery_height"], 1080)
        self.assertEqual(cells["P5"]["status"], "ASSEMBLED_FAIL")


class TsFallback(BridgeCase):
    """HLS media chain measured as unreachable; provider TS measured as reachable."""

    def test_media_chain_unreachable_delivers_ts(self):
        self.source.segment_status = 403
        self.source.ts_status = 200
        bridge = self.bridge()
        obj = bridge.channel_recipe("principal-2002", "P3")
        self.assertEqual(obj["status"], "ASSEMBLED")
        self.assertEqual(obj["delivery"]["source"], "provider_ts")
        self.assertIsNone(obj["delivery"]["variant"])
        self.assertIsNone(obj["delivery"]["delivery_height"])
        self.assertEqual(obj["probe"]["segment_status"], 403)
        self.assertEqual(obj["probe"]["ts_status"], 200)
        gates = {g["id"]: g["status"] for g in obj["gates"]}
        self.assertEqual(gates["hls"], "FAIL")
        self.assertEqual(gates["ts"], "PASS")
        self.assertEqual(gates["height"], "N/D")
        token = bridge.token("principal-2002", "P3")["url"].rsplit("/", 1)[-1]
        fragment = bridge.fragment(token.removesuffix(".m3u8"))
        self.assertIn("http://provider.example/live/u/p/2002.ts", fragment)
        self.assertNotIn("video-track", fragment)
        self.assertNotIn("bl-video-track", fragment)
        self.assertEqual(fragment.count("#EXTINF"), 1)

    def test_master_with_dead_chain_delivers_ts(self):
        self.source.segment_status = 403
        self.source.ts_status = 200
        bridge = self.bridge()
        obj = bridge.channel_recipe("principal-1001", "P3")
        self.assertEqual(obj["status"], "ASSEMBLED")
        self.assertEqual(obj["delivery"]["source"], "provider_ts")
        self.assertIsNone(obj["delivery"]["variant"])

    def test_dead_chain_and_dead_ts_fail_closed(self):
        self.source.segment_status = 403
        self.source.ts_status = 403
        bridge = self.bridge()
        obj = bridge.channel_recipe("principal-2002", "P3")
        self.assertEqual(obj["status"], "ASSEMBLED_FAIL")
        gates = {g["id"]: g["status"] for g in obj["gates"]}
        self.assertEqual(gates["segment"], "FAIL")
        token = bridge.token("principal-2002", "P3")["url"].rsplit("/", 1)[-1]
        with self.assertRaises(cb.BridgeError) as ctx:
            bridge.fragment(token.removesuffix(".m3u8"))
        self.assertEqual(ctx.exception.status, 503)

    def test_matrix_reports_source(self):
        self.source.segment_status = 403
        self.source.ts_status = 200
        bridge = self.bridge()
        matrix = bridge.matrix(["principal-2002"], ["P1", "P5"])
        cells = matrix["rows"][0]["cells"]
        self.assertEqual(cells["P1"]["source"], "provider_ts")
        self.assertEqual(cells["P5"]["source"], "provider_ts")


class AutoSlots(BridgeCase):
    """Every tuned channel resolves its own slot; no channel is replicated."""

    def test_media_channel_uses_name_slot(self):
        bridge = self.bridge()
        obj = bridge.channel_recipe("principal-2002")
        self.assertTrue(obj["selection"]["auto"])
        self.assertEqual(obj["selection"]["profile"], "P3")
        self.assertTrue(obj["selection"]["default"])
        self.assertEqual(obj["profile"]["id"], "P3")
        self.assertEqual(obj["status"], "ASSEMBLED")

    def test_master_uses_measured_height(self):
        bridge = self.bridge()
        obj = bridge.channel_recipe("principal-1001")
        self.assertEqual(obj["selection"]["profile"], "P0")
        self.assertEqual(obj["selection"]["measured_height"], 4320)
        self.assertEqual(obj["selection"]["rule"], "measured:4320p")
        self.assertEqual(obj["delivery"]["delivery_height"], 2160)

    def test_premium_channel_gets_extra_rung(self):
        self.source.entries = [entry("principal", 2002, "DAZN 1")]
        bridge = self.bridge()
        obj = bridge.channel_recipe("principal-2002")
        self.assertEqual(obj["selection"]["profile"], "P2")
        self.assertTrue(obj["selection"]["escalated"])
        self.assertEqual(obj["selection"]["premium"], "DAZN")

    def test_matrix_auto_cells_per_channel(self):
        bridge = self.bridge()
        matrix = bridge.matrix(["principal-1001", "principal-2002"], [])
        self.assertTrue(matrix["auto"])
        self.assertEqual(matrix["rows"][0]["cells"].keys(), {"P0"})
        self.assertEqual(matrix["rows"][1]["cells"].keys(), {"P3"})
        self.assertTrue(matrix["rows"][0]["selection"]["auto"])

    def test_matrix_default_is_a_catalog_sample(self):
        bridge = self.bridge()
        matrix = bridge.matrix([], [])
        self.assertTrue(matrix["auto"])
        self.assertEqual(len(matrix["rows"]), 2)
        self.assertEqual(matrix["rows"][0]["channel"], "principal-1001")

    def test_slots_cover_every_channel_and_are_idempotent(self):
        bridge = self.bridge()
        first = bridge.slots()
        second = bridge.slots()
        self.assertEqual(first["schema"], "ape.channel.bridge.slots/1")
        self.assertEqual(first["channels"], 2)
        self.assertEqual(first["assigned"], {"P3": 2})
        self.assertEqual(first["digest"], second["digest"])
        self.assertEqual(first["settings_digest"], second["settings_digest"])
        self.assertTrue(first["idempotent"])
        self.assertEqual(len(first["settings"]), 12)
        self.assertEqual(sum(len(s["stages"]) for s in first["settings"]), 84)
        self.assertEqual(sum(len(s["canvas"]) for s in first["settings"]), 60)
        self.assertEqual(len(first["sample"]), 2)
        self.assertEqual(first["settings"][0]["id"], "P0")
        self.assertTrue(first["settings"][0]["auto_reachable"])
        self.assertFalse(first["settings"][1]["auto_reachable"])

    def test_profile_catalog_has_the_twelve_settings(self):
        bridge = self.bridge()
        doc = bridge.profile_catalog()
        self.assertEqual(doc["schema"], "ape.channel.bridge.profiles/1")
        self.assertEqual(doc["count"], 12)
        self.assertEqual(doc["variants_total"], 84)
        self.assertEqual(doc["canvas_cells"], 60)
        self.assertEqual(len(doc["ladder"]), 5)
        self.assertIn("DAZN", doc["premium_tokens"])
        self.assertTrue(doc["idempotent"])
        self.assertEqual(doc["digest"], bridge.profile_catalog()["digest"])
        self.assertEqual(doc["version"], "9.4.2-integrated")
        self.assertEqual(doc["source"]["sha256"],
                         "4892103a2cbdd26cce8c1140def48e6690472f5a11496ca38bfb987c408f2aa8")
        self.assertEqual(len(doc["integrated"]["codec_cascade"]), 13)
        self.assertEqual(len(doc["integrated"]["premium_levels"]), 9)
        self.assertEqual(len(doc["integrated"]["decisions"]), 7)
        self.assertEqual(len(doc["integrated"]["gates"]), 7)

    def test_alignment_receipt(self):
        bridge = self.bridge()
        doc = bridge.alignment()
        self.assertEqual(doc["schema"], "ape.channel.bridge.align/1")
        self.assertTrue(doc["document_aligned"])
        self.assertEqual(doc["lab"]["counts"]["profiles"], 12)
        self.assertEqual(doc["lab"]["counts"]["stage_variants"], 84)
        self.assertEqual(doc["catalog"]["channels"], 2)
        self.assertEqual(doc["codec_capacity"]["gaps"], [])
        self.assertEqual(doc["codec_capacity"]["fits"], 12)
        self.assertEqual(doc["delivery"]["filters"], "not_applied")

    def test_token_auto_resolves_the_slot(self):
        bridge = self.bridge()
        doc = bridge.token("principal-2002")
        self.assertEqual(doc["profile"], "P3")
        self.assertTrue(doc["selection"]["auto"])
        token = doc["url"].rsplit("/", 1)[-1].removesuffix(".m3u8")
        fragment = bridge.fragment(token)
        self.assertEqual(fragment.count("#EXTINF"), 1)


class TokensAndFragment(BridgeCase):
    def test_token_and_fragment(self):
        bridge = self.bridge()
        doc = bridge.token("principal-1001", "P3")
        self.assertTrue(doc["url"].startswith(cb.PUBLIC_BASE + "/ape/ch/"))
        token = doc["url"].rsplit("/", 1)[-1].removesuffix(".m3u8")
        self.assertNotIn("/live/", token)
        self.assertNotIn("provider", token)
        fragment = bridge.fragment(token)
        self.assertEqual(fragment.count("#EXTM3U"), 1)
        self.assertEqual(fragment.count("#EXTINF"), 1)
        self.assertIn('video-track="1920x1080"', fragment)
        self.assertIn("http://provider.example/live/u/p/v1080av1.m3u8", fragment)
        urls = [line for line in fragment.splitlines() if line.startswith("http")]
        self.assertEqual(len(urls), 1)

    def test_expired_token(self):
        bridge = self.bridge()
        token = bridge.token("principal-1001", "P3")["url"].rsplit("/", 1)[-1].removesuffix(".m3u8")
        self.clock.value += 301
        with self.assertRaises(cb.BridgeError) as ctx:
            bridge.fragment(token)
        self.assertEqual(ctx.exception.status, 403)

    def test_tampered_token(self):
        bridge = self.bridge()
        token = bridge.token("principal-1001", "P3")["url"].rsplit("/", 1)[-1].removesuffix(".m3u8")
        with self.assertRaises(cb.BridgeError) as ctx:
            bridge.fragment(token[:-2] + "AA")
        self.assertEqual(ctx.exception.status, 403)


class HttpSurface(BridgeCase):
    def start(self):
        bridge = self.bridge()
        bridge.ensure_sync()
        server = ThreadingHTTPServer(("127.0.0.1", 0), cb.Handler)
        server.bridge = bridge
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server.server_address[1], bridge

    def get(self, port, path, token=None):
        headers = {"X-APE-Bridge-Token": token} if token else {}
        request = urllib.request.Request(f"http://127.0.0.1:{port}{path}", headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                return response.status, response.read()
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read()

    def test_local_auth_required(self):
        port, _ = self.start()
        self.assertEqual(self.get(port, "/state")[0], 401)
        code, body = self.get(port, "/state", LOCAL_TOKEN)
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(body)["channels"], 2)

    def test_channel_and_token_routes(self):
        port, bridge = self.start()
        code, body = self.get(port, "/channel/principal-1001?p=P3", LOCAL_TOKEN)
        self.assertEqual(code, 200)
        doc = json.loads(body)
        self.assertEqual(doc["status"], "ASSEMBLED")
        self.assertNotIn("provider.example/live", body.decode())
        code, body = self.get(port, "/token/principal-1001?p=P3", LOCAL_TOKEN)
        self.assertEqual(code, 200)
        token = json.loads(body)["url"].rsplit("/", 1)[-1].removesuffix(".m3u8")
        code, fragment = self.get(port, f"/ch/{token}.m3u8")
        self.assertEqual(code, 200)
        self.assertEqual(fragment.decode().count("#EXTINF"), 1)

    def test_slots_and_profiles_routes(self):
        port, _ = self.start()
        code, body = self.get(port, "/slots", LOCAL_TOKEN)
        self.assertEqual(code, 200)
        doc = json.loads(body)
        self.assertEqual(doc["channels"], 2)
        self.assertIn("digest", doc)
        self.assertEqual(len(doc["settings"]), 12)
        code, body = self.get(port, "/align", LOCAL_TOKEN)
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(body)["schema"], "ape.channel.bridge.align/1")
        code, body = self.get(port, "/profiles", LOCAL_TOKEN)
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(body)["count"], 12)
        code, body = self.get(port, "/channel/principal-2002", LOCAL_TOKEN)
        self.assertEqual(code, 200)
        self.assertTrue(json.loads(body)["selection"]["auto"])

    def test_unknown_route(self):
        port, _ = self.start()
        self.assertEqual(self.get(port, "/nope", LOCAL_TOKEN)[0], 404)


class ApiProxy(BridgeCase):
    def setUp(self):
        super().setUp()
        self.bridge = self.bridge()
        self.bridge.ensure_sync()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), cb.Handler)
        self.server.bridge = self.bridge
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.bridge_port = self.server.server_address[1]
        p = self.dir
        self.tokens = {k: uuid.uuid4().hex * 2 for k in
                       ("read", "write", "agent", "ara", "omega", "aure")}
        for kind in ("ara", "omega", "aure"):
            (p / (kind + ".token")).write_text(self.tokens[kind], encoding="utf-8")
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.api_port = s.getsockname()[1]
        (p / "store").mkdir()
        (p / "lists").mkdir()
        env = {k: v for k, v in os.environ.items() if not k.startswith("APE_")}
        env.update(APE_STORE=str(p / "store"),
                   APE_MASTER=str(ROOT / "server/APE-Fusion-Premium-OTT-API.json"),
                   APE_PORT=str(self.api_port),
                   APE_WRITE_TOKEN=self.tokens["write"],
                   APE_READ_TOKEN=self.tokens["read"],
                   APE_AGENT_TOKEN=self.tokens["agent"],
                   APE_ARA_TOKEN_FILE=str(p / "ara.token"),
                   APE_OMEGA_TOKEN_FILE=str(p / "omega.token"),
                   APE_AURE_TOKEN_FILE=str(p / "aure.token"),
                   APE_AURE_KEYS_FILE=str(p / "keys.json"),
                   APE_MIN_FREE_BYTES="0",
                   APE_CATALOG_DIR=str(p / "lists"),
                   APE_BRIDGE_PORT=str(self.bridge_port),
                   APE_BRIDGE_LOCAL_TOKEN=str(self.local))
        self.proc = subprocess.Popen([sys.executable, str(ROOT / "server/server.py")],
                                     env=env, cwd=str(p), stdout=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL)
        self.addCleanup(self.stop)
        for _ in range(120):
            if self.proc.poll() is not None:
                self.fail("isolated API stopped")
            try:
                if self.api_get("osd-health", auth=False)[0] == 200:
                    break
            except (OSError, urllib.error.URLError):
                pass
            time.sleep(0.05)
        else:
            self.fail("isolated API did not start")

    def stop(self):
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(5)

    def api_get(self, route, auth=True):
        headers = {"Accept": "application/json"}
        if auth:
            headers["Authorization"] = "Bearer " + self.tokens["read"]
        request = urllib.request.Request(
            f"http://127.0.0.1:{self.api_port}/ape/ott/{route}", headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=8) as response:
                return response.status, response.read()
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read()

    def test_state_proxy(self):
        code, body = self.api_get("master/state")
        self.assertEqual(code, 200)
        doc = json.loads(body)
        self.assertEqual(doc["schema"], "ape.channel.bridge.state/1")
        self.assertEqual(doc["channels"], 2)

    def test_auth_is_required(self):
        self.assertEqual(self.api_get("master/state", auth=False)[0], 404)

    def test_channel_proxy_has_no_provider_url(self):
        code, body = self.api_get("master/channel/principal-1001?p=P3")
        self.assertEqual(code, 200)
        doc = json.loads(body)
        self.assertEqual(doc["status"], "ASSEMBLED")
        self.assertNotIn("provider.example/live", body.decode())
        self.assertNotIn("http://provider.example", body.decode())

    def test_token_proxy(self):
        code, body = self.api_get("master/token/principal-1001?p=P3")
        self.assertEqual(code, 200)
        doc = json.loads(body)
        self.assertTrue(doc["url"].startswith(cb.PUBLIC_BASE + "/ape/ch/"))

    def test_matrix_proxy(self):
        code, body = self.api_get("master/matrix?ids=principal-1001&profiles=P1,P3")
        self.assertEqual(code, 200)
        doc = json.loads(body)
        self.assertEqual(len(doc["rows"]), 1)
        self.assertEqual(doc["rows"][0]["cells"]["P1"]["delivery_height"], 2160)

    def test_slots_proxy(self):
        code, body = self.api_get("master/slots")
        self.assertEqual(code, 200)
        doc = json.loads(body)
        self.assertEqual(doc["channels"], 2)
        self.assertTrue(doc["idempotent"])

    def test_auto_channel_proxy(self):
        code, body = self.api_get("master/channel/principal-2002")
        self.assertEqual(code, 200)
        self.assertTrue(json.loads(body)["selection"]["auto"])

    def test_alignment_proxy(self):
        code, body = self.api_get("master/align")
        self.assertEqual(code, 200)
        doc = json.loads(body)
        self.assertTrue(doc["document_aligned"])
        self.assertEqual(doc["codec_capacity"]["fits"], 12)

if __name__ == "__main__":
    unittest.main(verbosity=2)
