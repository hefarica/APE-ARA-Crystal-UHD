#!/usr/bin/env python3
"""t31 · Post-paso con el INYECTOR REAL (no stub) y mapeo URL -> fichero servido.

Cubre el fallo de la activacion A0 (F3):
  - el objetivo es el artefacto SERVIDO (streamlink -> placeholder o la LIGHT servida),
    no "la *_CABLEADA_LIGHT.m3u8 mas reciente";
  - el inyector legacy real (ape-light-sync-image-module.sh, espejo con sha256) se
    ejecuta contra un JIT de fixture y deja gov/eng/lab;
  - `tpl` se declara N/D en LIGHT y se exige en PLACEHOLDER (el proyector no verifica:
    reconstruccion_no_coincide, exit 5 - medido en t31).
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = pathlib.Path(__file__).resolve().parents[1]
POST = ROOT / "vps" / "projection" / "ape-light-post.sh"
GATE = ROOT / "tools" / "projection" / "gate_projection.py"
INJECTOR = ROOT / "vps" / "projection" / "legacy" / "ape-light-sync-image-module.sh"
LIGHT_NAME = "ape_jit_latest_CABLEADA_LIGHT.m3u8"
PLACEHOLDER_NAME = "APE_LISTA_1796855218189_PLACEHOLDER_CABLEADA_LIGHT.m3u8"

LINEUP = "\n".join([
    "#EXTM3U",
    '#EXT-X-APE-GOVERNANCE:{"ver":1,"source":"fixture"}',
    '#EXT-X-APE-ENGINE:{"id":"fixture-jit"}',
    "#EXTINF:-1,Canal fixture",
]) + "\n"
EMIT_ALL = {"ok": True, "lines": [
    '#EXT-X-APE-LAB-METADATA:{"chunk":0}',
    '#EXT-X-APE-LAB-METADATA:{"chunk":1}',
    '#EXT-X-APE-LAB-METADATA:{"chunk":2}',
]}


class JitFixture:
    """Sirve los dos endpoints que usa el inyector real (lineup + prisma/emit-all)."""

    def __init__(self):
        fixture = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                path = self.path.split("?")[0]
                if path == "/image/lineup":
                    return self.reply(LINEUP.encode())
                if path == "/image/prisma/emit-all":
                    return self.reply(json.dumps(EMIT_ALL).encode())
                return self.reply(b"", code=404)

            def reply(self, body, code=200):
                self.send_response(code)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def light_text(templates=0, index=0, channels=3):
    lines = ["#EXTM3U"]
    if templates:
        for value in range(templates):
            lines.append(f'#EXT-X-APE-PROFILE-TEMPLATE:{{"p":{value}}}')
        for _ in range(index):
            lines.append('#EXT-X-APE-PROFILE-INDEX:{"pairs":[]}')
    for value in range(channels):
        lines += [f'#EXTINF:-1 tvg-id="c{value}",C{value}',
                  f'#EXTSHIMOTT:{{"id":"c{value}"}}',
                  f'http://iptv-ape.duckdns.org/pulse/{value}.m3u8?u=x']
    return "\n".join(lines) + "\n"


@unittest.skipIf(os.name == "nt", "requiere bash/curl de Linux")
class Served(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="ape-t31-")
        self.addCleanup(self.tmp.cleanup)
        self.base = pathlib.Path(self.tmp.name)
        self.lists = self.base / "lists"
        self.lists.mkdir()
        self.injector = self.base / "inject.sh"
        shutil.copyfile(INJECTOR, self.injector)
        self.receipt = self.base / "receipt.json"
        self.jit = JitFixture()
        self.addCleanup(self.jit.close)

    def env(self, **extra):
        env = {k: v for k, v in os.environ.items() if not k.startswith("APE_")}
        env.update(APE_LISTS_DIR=str(self.lists), APE_SYNC_SCRIPT=str(self.injector),
                   APE_JIT_BASE=self.jit.base, APE_GATE_PROJECTION=str(GATE),
                   APE_POST_RECEIPT=str(self.receipt), APE_POST_LOG=str(self.base / "post.log"),
                   APE_PROJECTION_MAX_AGE_S="21600")
        env.update(extra)
        return env

    def run_post(self, *args, **extra):
        return subprocess.run(["bash", str(POST), *args], capture_output=True, text=True,
                              env=self.env(**extra), timeout=180)

    def write_light(self):
        path = self.lists / LIGHT_NAME
        path.write_text(light_text(), encoding="utf-8")
        (self.lists / (LIGHT_NAME + ".stamp")).write_text("1 2\n", encoding="utf-8")
        return path

    def gate(self, path):
        out = subprocess.run([sys.executable, str(GATE), "--file", str(path), "--json"],
                             capture_output=True, text=True, timeout=120).stdout
        return json.loads(out)

    def test_check_does_not_write_and_fails_without_headers(self):
        path = self.write_light()
        result = self.run_post("--check", str(path))
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertFalse(self.receipt.exists())
        self.assertNotIn("#EXT-X-APE-GOVERNANCE:", path.read_text(encoding="utf-8"))

    def test_apply_with_real_injector_adds_three_lines_and_declares_tpl_nd(self):
        path = self.write_light()
        result = self.run_post(str(path))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        text = path.read_text(encoding="utf-8")
        self.assertIn("#EXT-X-APE-GOVERNANCE:", text)
        self.assertIn("#EXT-X-APE-ENGINE:", text)
        self.assertIn("#EXT-X-APE-LAB-METADATA:", text)
        self.assertNotIn("#EXT-X-APE-PROFILE-TEMPLATE:", text)
        doc = json.loads(self.receipt.read_text(encoding="utf-8"))
        self.assertEqual(doc["schema"], "ape.projection.post/1")
        self.assertEqual(doc["kind"], "LIGHT")
        self.assertEqual(doc["gate_exit"], 0)
        self.assertEqual(doc["sync_exit"], 0)
        self.assertEqual([c["status"] for c in doc["gate"]["checks"]
                          if c["name"] == "profile-template"], ["SKIP"])
        # idempotente: segunda pasada no reinventa ni duplica
        again = self.run_post(str(path))
        self.assertEqual(again.returncode, 0, again.stdout + again.stderr)
        self.assertEqual(path.read_text(encoding="utf-8").count("#EXT-X-APE-GOVERNANCE:"), 1)

    def test_served_streamlink_placeholder_requires_templates(self):
        placeholder = self.lists / PLACEHOLDER_NAME
        placeholder.write_text(light_text(templates=2, index=1), encoding="utf-8")
        (self.lists / (PLACEHOLDER_NAME + ".stamp")).write_text("1 2\n", encoding="utf-8")
        link = self.lists / "streamlink.m3u8"
        try:
            link.symlink_to(PLACEHOLDER_NAME)
        except (OSError, NotImplementedError):
            self.skipTest("sin symlinks en este host")
        result = self.run_post()            # sin objetivo: resuelve el enlace servido
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        doc = json.loads(self.receipt.read_text(encoding="utf-8"))
        self.assertEqual(doc["kind"], "PLACEHOLDER")
        # se inyecta en el DESTINO del enlace (un `mv` sobre el enlace lo romperia)
        self.assertEqual(doc["file"], str(placeholder))
        self.assertEqual(doc["served_link"], str(link))
        self.assertEqual(doc["gate"]["headers"]["profile_template"], 2)
        self.assertTrue(link.is_symlink())

    def test_placeholder_without_templates_fails(self):
        placeholder = self.lists / PLACEHOLDER_NAME
        placeholder.write_text(light_text(templates=0, index=0), encoding="utf-8")
        (self.lists / (PLACEHOLDER_NAME + ".stamp")).write_text("1 2\n", encoding="utf-8")
        result = self.run_post(str(placeholder))
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        doc = json.loads(self.receipt.read_text(encoding="utf-8"))
        failed = [c["name"] for c in doc["gate"]["checks"] if c["status"] == "FAIL"]
        self.assertIn("profile-template", failed)

    def test_served_url_maps_to_file(self):
        path = self.write_light()
        result = self.run_post("--check", APE_SERVED_URL="https://iptv-ape.duckdns.org/lists/" + LIGHT_NAME)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn(LIGHT_NAME, result.stdout + result.stderr)
        self.assertTrue(path.exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
