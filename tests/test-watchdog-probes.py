#!/usr/bin/env python3
"""r3 · Probes vivos: el watchdog y el gate [4] no pueden apuntar a endpoints muertos.

Cubre:
  - estatico: los parches 0002 (watchdog) y 0003 (gate [4]) cambian el probe del
    canary a los endpoints vivos, eliminan `canary-resolve.php`, derivan la
    proyeccion (sin el nombre con epoch), delegan en gate_projection.py y los
    marcadores son distintos e idempotentes; el espejo legacy coincide con los
    sha256 registrados (incluido el gate ya parcheado por r2);
  - funcional (Linux): se aplica el parche, se sirve un fixture HTTP local y se
    ejecuta el watchdog en `--dry-run --json`: canary OK con los endpoints vivos,
    FAIL si el fixture devuelve 404; 451 del canal = sin-muestra; proyeccion
    OK/FAIL segun las 4 cabeceras (delegado y fallback).
"""
import hashlib
import json
import os
import pathlib
import re
import subprocess
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = pathlib.Path(__file__).resolve().parents[1]
WATCHDOG = "opt/ape-pulse/ape-module-watchdog.sh"
GATE = "opt/ape-pulse/gate_ape_crystal_flow.sh"
GATE_TOOL = ROOT / "tools" / "projection" / "gate_projection.py"
PATCHES = {WATCHDOG: ROOT / "vps" / "projection" / "patches" / "0002-watchdog-probes.patch",
           GATE: ROOT / "vps" / "projection" / "patches" / "0003-gate-4-canary.patch"}
PATCH_R2 = ROOT / "vps" / "projection" / "patches" / "0001-gate-11-projection.patch"
# Espejo exacto de los ficheros legacy del VPS (sha256 en legacy/SHA256SUMS):
# el parche se genera y se prueba contra estos bytes, no contra "lo que haya".
LEGACY = {WATCHDOG: ROOT / "vps" / "projection" / "legacy" / "ape-module-watchdog.sh",
          GATE: ROOT / "vps" / "projection" / "legacy" / "gate_ape_crystal_flow.sh"}


def effective(text: str) -> str:
    """Lineas que no son comentarios: lo que de verdad se ejecuta."""
    return "\n".join(line for line in text.splitlines()
                     if not line.lstrip().startswith("#"))


# ── applier de parches unified (sin git, deterministico) ─────────────────────
def apply_patch(original: str, diff: str) -> str:
    src = original.splitlines()
    out, index = [], 0
    for line in diff.splitlines():
        if line.startswith(("--- ", "+++ ", "diff ")):
            continue
        if line.startswith("@@"):
            match = re.match(r"@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@", line)
            if not match:
                raise ValueError(f"hunk invalido: {line}")
            start = int(match.group(1)) - 1
            out.extend(src[index:start])
            index = start
            continue
        if line.startswith("+"):
            out.append(line[1:])
        elif line.startswith("-"):
            index += 1
        elif line.startswith(" "):
            out.append(src[index])
            index += 1
    out.extend(src[index:])
    return "\n".join(out) + "\n"


def patch_sections(diff: str) -> dict:
    sections, current = {}, None
    for line in diff.splitlines():
        if line.startswith("--- a/"):
            current = line[len("--- a/"):]
            sections[current] = []
        elif current is not None:
            sections[current].append(line)
    return {name: "\n".join(lines) for name, lines in sections.items()}


def patched(name: str) -> str:
    sections = patch_sections(PATCHES[name].read_text(encoding="utf-8"))
    if name not in sections:
        raise KeyError(name)
    return apply_patch(LEGACY[name].read_text(encoding="utf-8"), sections[name])


# ── fixture HTTP ─────────────────────────────────────────────────────────────
class Fixture:
    """Endpoints del watchdog. mode: live | dead (canary 404) | blocked (pulse 451)."""

    def __init__(self, mode="live"):
        self.mode = mode
        fixture = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                path = self.path.split("?")[0]
                if path == "/resolve.php":
                    return self.reply(404 if fixture.mode == "dead" else 400, b"params")
                if path == "/prisma/api/ape-gate-status.php":
                    return self.reply(404 if fixture.mode == "dead" else 200,
                                      b'{"ok":true,"available":true}')
                if path == "/health":
                    return self.reply(200, b"ok")
                if path == "/prisma/api/cablear-listas.php":
                    return self.reply(200, b"{}" * 20)
                if path.startswith("/jit/playlist"):
                    return self.reply(200, b"#EXTM3U\n" * 3)
                if path.startswith("/pulse/"):
                    if fixture.mode == "blocked":
                        return self.reply(451, b'{"ok":false,"error":"upstream_not_playlist"}')
                    return self.reply(200, b"#EXTM3U\n#EXTINF:-1,x\nhttp://u/1.m3u8\n" * 4)
                return self.reply(404, b"nope")

            def reply(self, code, body):
                self.send_response(code)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def projection_text(headers=True, channels=3):
    lines = ["#EXTM3U"]
    if headers:
        lines += ['#EXT-X-APE-GOVERNANCE:{"ver":1}', '#EXT-X-APE-ENGINE:{"id":"t"}',
                  '#EXT-X-APE-LAB-METADATA:{"c":1}', '#EXT-X-APE-PROFILE-TEMPLATE:{"p":1}']
    for index in range(channels):
        lines += [f'#EXTINF:-1 tvg-id="c{index}",C{index}', f'#EXTSHIMOTT:{{"id":"c{index}"}}',
                  f'http://x/{index}.m3u8']
    return "\n".join(lines) + "\n"


class Static(unittest.TestCase):
    def setUp(self):
        self.diffs = {name: path.read_text(encoding="utf-8") for name, path in PATCHES.items()}
        self.added_code = "\n".join(effective("\n".join(
            line[1:] for line in diff.splitlines()
            if line.startswith("+") and not line.startswith("+++")))
            for diff in self.diffs.values())
        self.removed_code = "\n".join(effective("\n".join(
            line[1:] for line in diff.splitlines()
            if line.startswith("-") and not line.startswith("---")))
            for diff in self.diffs.values())

    def test_each_patch_targets_its_file(self):
        self.assertEqual(set(patch_sections(self.diffs[WATCHDOG])), {WATCHDOG})
        self.assertEqual(set(patch_sections(self.diffs[GATE])), {GATE})

    def test_dead_canary_endpoint_is_removed(self):
        self.assertIn("canary-resolve.php", self.removed_code)
        self.assertNotIn("canary-resolve.php", self.added_code)

    def test_live_canary_endpoints_are_probed(self):
        self.assertIn("ape-gate-status.php", self.added_code)
        self.assertIn("/resolve.php", self.added_code)
        self.assertIn('resolve.php=$cv_res gate-status=$cv_gate', self.added_code)

    def test_projection_path_is_derived_not_epoch(self):
        self.assertIn("APE_LISTA_1794100720046", self.removed_code)
        self.assertNotIn("APE_LISTA_1794100720046", self.added_code)
        self.assertIn("*_CABLEADA_LIGHT.m3u8", self.added_code)
        self.assertIn("gate_projection.py", self.added_code)

    def test_canary_404_is_explicit_failure(self):
        self.assertRegex(self.added_code, r'"\$cv_res_code" = "404"')
        self.assertRegex(self.added_code, r'404\) bad "canary"')

    def test_markers_are_distinct_and_idempotent(self):
        self.assertIn("r3-watchdog 2026-12-09", self.diffs[WATCHDOG])
        self.assertIn("r3-gate4 2026-12-09", self.diffs[GATE])
        self.assertNotIn("r3-gate4", self.diffs[WATCHDOG])
        self.assertNotIn("r3-watchdog", self.diffs[GATE])

    def test_patched_scripts_change_only_the_probes(self):
        for name in (WATCHDOG, GATE):
            text = patched(name)
            code = effective(text)
            self.assertNotIn("canary-resolve.php", code, name)
            self.assertIn("ape-gate-status.php", code, name)
            self.assertGreater(len(text.splitlines()), 100, name)

    def test_legacy_mirror_and_patch_chain_hashes(self):
        sums = (ROOT / "vps" / "projection" / "legacy" / "SHA256SUMS").read_text(encoding="utf-8")
        for name, path in LEGACY.items():
            self.assertIn(hashlib.sha256(path.read_bytes()).hexdigest(), sums, name)
        # el 0003 se apoya en el gate ya parcheado por 0001 (r2)
        gate_r2 = apply_patch(LEGACY[GATE].read_text(encoding="utf-8"),
                              patch_sections(PATCH_R2.read_text(encoding="utf-8"))[GATE])
        self.assertIn(hashlib.sha256(gate_r2.encode()).hexdigest(), sums)


@unittest.skipIf(os.name == "nt", "requiere bash/curl de Linux")
class Behaviour(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="ape-r3-")
        self.addCleanup(self.tmp.cleanup)
        base = pathlib.Path(self.tmp.name)
        self.watchdog = base / "ape-module-watchdog.sh"
        self.watchdog.write_text(patched(WATCHDOG), encoding="utf-8")
        self.zlog = base / "playlist_access.log"
        self.zlog.write_text(
            '1.2.3.4 - - [09/Dec/2026:22:00:00 +0000] "GET /pulse/27.m3u8 HTTP/2.0" 451 124 "-" "u" rt=0.1\n'
            '1.2.3.4 - - [09/Dec/2026:22:00:01 +0000] "GET /pulse/28.m3u8 HTTP/2.0" 200 900 "-" "u" rt=0.1\n',
            encoding="utf-8")
        self.state = base / "state"

    def run_watchdog(self, fixture, projection_path, gate_tool=str(GATE_TOOL)):
        env = {k: v for k, v in os.environ.items() if not k.startswith("APE_")}
        env.update(APE_BASE=fixture.base, APE_CH_PROBE=fixture.base + "/pulse/27.m3u8",
                   APE_PLAYLIST_LOG=str(self.zlog), APE_STATE_DIR=str(self.state),
                   APE_LIGHT_FILE=str(projection_path), APE_GATE_PROJECTION=gate_tool,
                   APE_PROJECTION_MAX_AGE_S="21600")
        result = subprocess.run(["bash", str(self.watchdog), "--dry-run", "--json"],
                                capture_output=True, text=True, env=env, timeout=120)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    @staticmethod
    def module(doc, name):
        return next(row for row in doc["modulos"] if row["module"] == name)

    def projection(self, headers=True):
        path = pathlib.Path(self.tmp.name) / "ape_jit_latest_CABLEADA_LIGHT.m3u8"
        path.write_text(projection_text(headers=headers), encoding="utf-8")
        path.with_name(path.name + ".stamp").write_text("1 2\n", encoding="utf-8")
        return path

    def test_live_canary_ok_and_verdict_ok(self):
        live = Fixture("live")
        self.addCleanup(live.close)
        doc = self.run_watchdog(live, self.projection(headers=True))
        self.assertEqual(self.module(doc, "canary")["status"], "ok", doc)
        self.assertEqual(self.module(doc, "proyeccion")["status"], "ok", doc)
        self.assertEqual(self.module(doc, "pulse-canal")["status"], "ok", doc)
        self.assertEqual(doc["verdict"], "OK", doc)
        self.assertEqual(doc["fallos"], 0)

    def test_dead_canary_is_failure_with_ausente(self):
        dead = Fixture("dead")
        self.addCleanup(dead.close)
        doc = self.run_watchdog(dead, self.projection(headers=True))
        row = self.module(doc, "canary")
        self.assertEqual(row["status"], "fail", doc)
        self.assertIn("ausente", row["detail"])
        self.assertGreaterEqual(doc["fallos"], 1)
        self.assertEqual(doc["verdict"], "DEGRADADO")

    def test_pulse_451_is_sin_muestra_not_fail(self):
        blocked = Fixture("blocked")
        self.addCleanup(blocked.close)
        doc = self.run_watchdog(blocked, self.projection(headers=True))
        self.assertEqual(self.module(doc, "pulse-canal")["status"], "sin-muestra", doc)
        self.assertNotIn("pulse-canal", [m["module"] for m in doc["modulos"] if m["status"] == "fail"])

    def test_projection_without_headers_fails_delegated_and_fallback(self):
        bare = self.projection(headers=False)
        live = Fixture("live")
        self.addCleanup(live.close)
        for gate_tool in (str(GATE_TOOL), "/nonexistent/gate_projection.py"):
            doc = self.run_watchdog(live, bare, gate_tool=gate_tool)
            row = self.module(doc, "proyeccion")
            self.assertEqual(row["status"], "fail", (gate_tool, doc))
            self.assertIn("gov=0", row["detail"], gate_tool)

    def test_projection_missing_file_fails(self):
        missing = pathlib.Path(self.tmp.name) / "no-existe_CABLEADA_LIGHT.m3u8"
        live = Fixture("live")
        self.addCleanup(live.close)
        doc = self.run_watchdog(live, missing)
        row = self.module(doc, "proyeccion")
        self.assertEqual(row["status"], "fail", doc)
        self.assertIn("N/D", row["detail"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
