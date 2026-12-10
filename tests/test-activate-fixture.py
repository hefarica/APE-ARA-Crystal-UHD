#!/usr/bin/env python3
"""t35 · F3/F4/F5 del envoltorio en un arbol de fixture (sin produccion).

Monta un "VPS" de mentira en un temporal (pulse/systemd/backups/lists), sirve la
proyeccion por HTTP local y ejecuta `activate-r2.sh --activate --url ...` con
APE_SANDBOX=1 y las rutas parametrizadas. Comprueba:
  - F3 instala en el sandbox (wrapper + gate + drop-in) y enciende el post;
  - F4 es idempotente (segunda pasada con los mismos hashes);
  - F5 mide el fichero servido por el gate JSON **y** prueba la URL publica
    por evidencia (head de 64 KiB identico byte a byte + lineas del contrato);
  - una URL que sirve OTRA copia hace fallar F5 (el bug de t31) y dispara F7;
  - no se escribe nada fuera del temporal (los defaults no se tocan).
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
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

ROOT = pathlib.Path(__file__).resolve().parents[1]
LIGHT = "ape_jit_latest_CABLEADA_LIGHT.m3u8"


def light_text(governance='"ver":1'):
    lines = ["#EXTM3U",
             f"#EXT-X-APE-GOVERNANCE:{{{governance}}}",
             '#EXT-X-APE-ENGINE:{"id":"fixture-jit"}',
             '#EXT-X-APE-LAB-METADATA:{"chunk":0}',
             '#EXT-X-APE-LAB-METADATA:{"chunk":1}']
    for index in range(3):
        lines += [f'#EXTINF:-1 tvg-id="c{index}",C{index}',
                  f'#EXTSHIMOTT:{{"id":"c{index}"}}',
                  f'http://iptv-ape.duckdns.org/pulse/{index}.m3u8?u=x']
    return "\n".join(lines) + "\n"


class Server:
    def __init__(self, directory):
        handler = lambda *a, **kw: SimpleHTTPRequestHandler(*a, directory=str(directory), **kw)
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.httpd.server_address[1]}"

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


@unittest.skipIf(os.name == "nt", "requiere bash/Linux")
class ActivateFixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="ape-t35-")
        self.addCleanup(self.tmp.cleanup)
        self.base = pathlib.Path(self.tmp.name)
        self.root = self.base / "repo"
        # copia el subconjunto que el manifiesto exige (todo relativo a ROOT)
        for rel in ("vps/projection", "tools/projection", "AGENTS.md",
                    "tests/test-projection-gate.py", "tests/test-projection-served.py",
                    "tests/test-projector-verified.py", "tests/test-activate-fixture.py"):
            src, dst = ROOT / rel, self.root / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            if src.is_dir():
                shutil.copytree(src, dst)
            else:
                shutil.copyfile(src, dst)
        self.pulse = self.base / "pulse"
        self.systemd = self.base / "systemd"
        self.backups = self.base / "backups"
        self.lists = self.base / "lists"
        for folder in (self.pulse, self.systemd, self.backups, self.lists):
            folder.mkdir()
        (self.lists / LIGHT).write_text(light_text(), encoding="utf-8")
        (self.lists / (LIGHT + ".stamp")).write_text("1 2\n", encoding="utf-8")
        self.server = Server(self.lists)
        self.other = self.base / "other"
        self.other.mkdir()
        (self.other / LIGHT).write_text(light_text('"ver":999'), encoding="utf-8")
        self.server_other = Server(self.other)
        self.addCleanup(self.server.close)
        self.addCleanup(self.server_other.close)

    def run_wrapper(self, url, tag="canonico"):
        env = {k: v for k, v in os.environ.items() if not k.startswith("APE_")}
        env.update(APE_PULSE_DIR=str(self.pulse), APE_SYSTEMD_DIR=str(self.systemd),
                   APE_BACKUPS_DIR=str(self.backups), APE_LISTS_DIR=str(self.lists),
                   APE_SANDBOX="1", APE_ACTIVATION_RECEIPT=str(self.base / "receipt.json"),
                   APE_ACTIVATION_LOG=str(self.base / "activate.log"))
        result = subprocess.run(["bash", str(self.root / "vps/projection/activate-r2.sh"),
                                 "--activate", "--url", url],
                                capture_output=True, text=True, env=env, timeout=300)
        evidence = os.environ.get("APE_T35_EVIDENCE")
        if evidence:
            dest = pathlib.Path(evidence)
            dest.mkdir(parents=True, exist_ok=True)
            for name in ("activate.log", "receipt.json"):
                src = self.base / name
                if src.is_file():
                    shutil.copyfile(src, dest / (tag + "-" + name))
        return result

    def test_f3_f4_f5_pass_and_public_url_proved(self):
        result = self.run_wrapper(f"{self.server.base}/{LIGHT}")
        log = (self.base / "activate.log").read_text(encoding="utf-8")
        # F1..F5 OK; F6 N/D (sin recibo optico) => exit 3 con recibo
        self.assertEqual(result.returncode, 3, log[-1500:])
        for marker in ("F1 OK", "F3 OK", "F4 OK", "F5 OK"):
            self.assertIn(marker, log)
        self.assertIn("F5 OK gate=PASS lineas=3/3", log)
        self.assertIn("same=si", log)
        self.assertIn("F6 N/D", log)
        # F3 instalo en el sandbox, no en produccion
        self.assertTrue((self.pulse / "gate_projection.py").is_file())
        self.assertTrue((self.pulse / "ape-light-post.sh").is_file())
        dropin = self.systemd / "ape-list-light.service.d/10-projection-post.conf"
        self.assertTrue(dropin.is_file())
        self.assertIn("ape-light-post.sh", dropin.read_text(encoding="utf-8"))
        receipt = json.loads((self.base / "receipt.json").read_text(encoding="utf-8"))
        self.assertEqual(receipt["playlist"], str(self.lists / LIGHT))
        self.assertEqual(receipt["gate_after"], "PASS")
        self.assertEqual(receipt["headers"], "3/3")
        self.assertEqual(receipt["optical"]["status"], "N/D")

    def test_public_url_serving_another_copy_fails_f5(self):
        result = self.run_wrapper(f"{self.server_other.base}/{LIGHT}", tag="otra-copia")
        log = (self.base / "activate.log").read_text(encoding="utf-8")
        self.assertNotEqual(result.returncode, 0, log[-1500:])
        self.assertIn("F5", log)
        self.assertIn("no sirve los bytes", log)
        self.assertIn("ROLLED_BACK", log)  # F7 revierte tras el fallo
        self.assertNotIn("F5 OK", log)

    def test_sandbox_refuses_productive_paths(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith("APE_")}
        env.update(APE_PULSE_DIR="/opt/ape-pulse", APE_SANDBOX="1",
                   APE_LISTAS_DIR=str(self.lists), APE_LISTS_DIR=str(self.lists),
                   APE_SYSTEMD_DIR=str(self.systemd), APE_BACKUPS_DIR=str(self.backups),
                   APE_ACTIVATION_RECEIPT=str(self.base / "r2.json"),
                   APE_ACTIVATION_LOG=str(self.base / "a2.log"))
        result = subprocess.run(["bash", str(self.root / "vps/projection/activate-r2.sh"),
                                 "--activate", "--url", f"{self.server.base}/lists/{LIGHT}"],
                                capture_output=True, text=True, env=env, timeout=120)
        self.assertEqual(result.returncode, 2)
        self.assertIn("rutas no productivas", (self.base / "a2.log").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
