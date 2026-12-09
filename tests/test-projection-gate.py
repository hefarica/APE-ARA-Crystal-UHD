#!/usr/bin/env python3
"""Gate [11] de proyeccion: invariante de tags + cabeceras + frescura (r2).

Fixtures sinteticas; no toca el VPS ni la proyeccion servida.
"""
import contextlib
import io
import json
import os
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools" / "projection"))

import gate_projection as gp  # noqa: E402

CHANNELS = 4


def body(count=CHANNELS):
    lines = []
    for index in range(count):
        lines.append(f'#EXTINF:-1 tvg-id="canal{index}.al" tvg-name="AL┃ CANAL {index} FHD" '
                     f'group-title="AL",AL┃ CANAL {index} FHD')
        lines.append(f'#EXTSHIMOTT:{{"ver":1,"id":"canal{index}.al","tgt":"ott"}}')
        lines.append(f'https://iptv-ape.duckdns.org/pulse/{index}.m3u8?u=x&d=y')
    return lines


def projection(*, headers=True, governances=1, engines=1, lab=2, templates=2,
               shimott=None, ape_body=0, channels=CHANNELS):
    lines = ["#EXTM3U"]
    if headers:
        for _ in range(governances):
            lines.append('#EXT-X-APE-GOVERNANCE:{"ver":1}')
        for _ in range(engines):
            lines.append('#EXT-X-APE-ENGINE:{"id":"ape-jit"}')
        for index in range(lab):
            lines.append(f'#EXT-X-APE-LAB-METADATA:{{"chunk":{index}}}')
        for index in range(templates):
            lines.append(f'#EXT-X-APE-PROFILE-TEMPLATE:{{"p":{index}}}')
        lines.append('#EXT-X-APE-PROFILE-INDEX:{"n":2}')
    body_lines = body(channels)
    if shimott is not None:
        body_lines = [line for line in body_lines if not line.startswith("#EXTSHIMOTT:")]
        for index in range(shimott):
            body_lines.insert(2 * index + 1, '#EXTSHIMOTT:{"ver":1}')
    lines.extend(body_lines)
    for _ in range(ape_body):
        lines.append('#EXT-X-APE-PROFILE:{"late":1}')
    return "\n".join(lines) + "\n"


class Fixture:
    def __init__(self, text, *, name="ape_jit_latest_CABLEADA_LIGHT.m3u8",
                 stamp=True, mtime=None):
        self.tmp = tempfile.TemporaryDirectory(prefix="ape-projection-")
        self.dir = pathlib.Path(self.tmp.name)
        self.path = self.dir / name
        self.path.write_text(text, encoding="utf-8")
        if mtime is not None:
            os.utime(self.path, (mtime, mtime))
        if stamp:
            (self.dir / (name + ".stamp")).write_text("123 456\n", encoding="utf-8")

    def close(self):
        self.tmp.cleanup()


class Overall(unittest.TestCase):
    def make(self, text, **kw):
        fixture = Fixture(text, **kw)
        self.addCleanup(fixture.close)
        return fixture

    def test_complete_projection_passes(self):
        fixture = self.make(projection())
        result = gp.run(file=str(fixture.path))
        self.assertEqual(result["status"], "PASS", result)
        self.assertEqual(result["exit"] if "exit" in result else gp.exit_code(result), 0)
        self.assertEqual(result["channels"], CHANNELS)
        self.assertEqual(result["shimott"], CHANNELS)
        self.assertEqual(result["headers"]["governance"], 1)
        self.assertEqual(result["headers"]["engine"], 1)
        self.assertEqual(result["headers"]["lab_metadata"], 2)
        self.assertEqual(result["headers"]["profile_template"], 2)
        self.assertEqual(len(result["checks"]), 9)

    def test_each_missing_header_fails(self):
        for key, kwargs in {
            "governance": {"governances": 0},
            "engine": {"engines": 0},
            "lab_metadata": {"lab": 0},
            "profile_template": {"templates": 0},
        }.items():
            fixture = self.make(projection(**kwargs))
            result = gp.run(file=str(fixture.path))
            self.assertEqual(result["status"], "FAIL", key)
            failed = [c["name"] for c in result["checks"] if c["status"] == "FAIL"]
            self.assertIn(key.replace("_", "-"), failed, (key, failed))
            self.assertEqual(gp.exit_code(result), 1)

    def test_headers_false_fails_all_four(self):
        fixture = self.make(projection(headers=False))
        result = gp.run(file=str(fixture.path))
        failed = {c["name"] for c in result["checks"] if c["status"] == "FAIL"}
        self.assertEqual(failed, {"governance", "engine", "lab-metadata", "profile-template"})

    def test_duplicated_governance_fails(self):
        fixture = self.make(projection(governances=2))
        self.assertEqual(gp.run(file=str(fixture.path))["status"], "FAIL")

    def test_tag_mismatch_fails(self):
        fixture = self.make(projection(shimott=CHANNELS - 1))
        result = gp.run(file=str(fixture.path))
        self.assertEqual(result["status"], "FAIL")
        self.assertIn("tag-por-canal", {c["name"] for c in result["checks"] if c["status"] == "FAIL"})

    def test_ape_in_body_fails(self):
        fixture = self.make(projection(ape_body=3))
        result = gp.run(file=str(fixture.path))
        self.assertEqual(result["status"], "FAIL")
        self.assertIn("ape-cuerpo", {c["name"] for c in result["checks"] if c["status"] == "FAIL"})

    def test_empty_projection_fails(self):
        fixture = self.make("#EXTM3U\n")
        result = gp.run(file=str(fixture.path))
        self.assertEqual(result["status"], "FAIL")
        self.assertIn("canales", {c["name"] for c in result["checks"] if c["status"] == "FAIL"})

    def test_stale_projection_fails(self):
        fixture = self.make(projection(), mtime=1_700_000_000)
        result = gp.run(file=str(fixture.path), now=1_700_000_000 + 10)
        self.assertEqual(result["status"], "PASS", result)
        stale = gp.run(file=str(fixture.path), now=1_700_000_000 + 7 * 3600)
        self.assertEqual(stale["status"], "FAIL")
        self.assertIn("frescura", {c["name"] for c in stale["checks"] if c["status"] == "FAIL"})

    def test_missing_stamp_fails_unless_allowed(self):
        fixture = self.make(projection(), stamp=False)
        strict = gp.run(file=str(fixture.path))
        self.assertEqual(strict["status"], "FAIL")
        self.assertIn("stamp", {c["name"] for c in strict["checks"] if c["status"] == "FAIL"})
        relaxed = gp.run(file=str(fixture.path), require_stamp=False)
        self.assertEqual(relaxed["status"], "PASS", relaxed)

    def test_missing_file_is_nodata(self):
        with tempfile.TemporaryDirectory(prefix="ape-projection-empty-") as empty:
            result = gp.run(directory=empty)
        self.assertEqual(result["status"], "N/D")
        self.assertEqual(gp.exit_code(result), 2)
        self.assertIsNone(result["file"])

    def test_resolve_prefers_newest(self):
        with tempfile.TemporaryDirectory(prefix="ape-projection-dir-") as folder:
            base = pathlib.Path(folder)
            old = base / "APE_LISTA_1794100720046_CABLEADA_LIGHT.m3u8"
            new = base / "ape_jit_latest_CABLEADA_LIGHT.m3u8"
            old.write_text(projection(), encoding="utf-8")
            new.write_text(projection(), encoding="utf-8")
            os.utime(old, (1_700_000_000, 1_700_000_000))
            os.utime(new, (1_700_000_100, 1_700_000_100))
            self.assertEqual(gp.resolve(folder).name, new.name)
            self.assertEqual(gp.resolve(folder, explicit=str(old)).name, old.name)
            # un fichero que no es proyeccion no compite
            other = base / "ape_jit_latest_CABLEADA_LIGHT_CABLEADA.m3u8"
            other.write_text(projection(), encoding="utf-8")
            os.utime(other, (1_700_000_200, 1_700_000_200))
            self.assertEqual(gp.resolve(folder).name, new.name)

    def test_env_override(self):
        fixture = self.make(projection())
        previous = os.environ.get("APE_LIGHT_FILE")
        os.environ["APE_LIGHT_FILE"] = str(fixture.path)
        try:
            self.assertEqual(gp.resolve(), fixture.path)
        finally:
            if previous is None:
                os.environ.pop("APE_LIGHT_FILE", None)
            else:
                os.environ["APE_LIGHT_FILE"] = previous


class Cli(unittest.TestCase):
    def test_exit_codes(self):
        # el CLI imprime JSON a stdout; se captura para no ensuciar el log del test
        with tempfile.TemporaryDirectory(prefix="ape-projection-cli-") as folder, \
                contextlib.redirect_stdout(io.StringIO()):
            base = pathlib.Path(folder)
            good = base / "ape_jit_latest_CABLEADA_LIGHT.m3u8"
            good.write_text(projection(), encoding="utf-8")
            (base / (good.name + ".stamp")).write_text("1 2\n", encoding="utf-8")
            self.assertEqual(gp.main(["--file", str(good), "--json"]), 0)
            self.assertEqual(gp.main(["--dir", str(base), "--json"]), 0)
            self.assertEqual(gp.main(["--file", str(base / "nope.m3u8"), "--json"]), 2)
            (base / "ape_jit_latest_CABLEADA_LIGHT.m3u8").write_text(
                projection(headers=False), encoding="utf-8")
            self.assertEqual(gp.main(["--file", str(good), "--json"]), 1)


class Wiring(unittest.TestCase):
    """El drop-in sustituye el ExecStartPost obsoleto sin editar la unidad legacy."""

    def test_dropin_resets_before_setting(self):
        conf = (ROOT / "vps" / "projection" / "ape-list-light.service.d"
                / "10-projection-post.conf").read_text(encoding="utf-8")
        lines = [line.strip() for line in conf.splitlines()
                 if line.strip() and not line.strip().startswith("#")]
        self.assertIn("[Service]", lines)
        reset = lines.index("ExecStartPost=")
        setter = next(index for index, line in enumerate(lines)
                      if line.startswith("ExecStartPost=/bin/bash"))
        # systemd: vaciar la lista antes de declarar el comando nuevo
        self.assertLess(reset, setter)
        self.assertEqual(lines[setter], "ExecStartPost=/bin/bash /opt/ape-pulse/ape-light-post.sh")

    def test_dropin_has_no_epoch_path(self):
        conf = (ROOT / "vps" / "projection" / "ape-list-light.service.d"
                / "10-projection-post.conf").read_text(encoding="utf-8")
        effective = [line for line in conf.splitlines() if not line.strip().startswith("#")]
        self.assertNotIn("APE_LISTA_", "\n".join(effective))

    def test_wrapper_and_installer_present(self):
        for name in ("ape-light-post.sh", "install.sh", "rollback.sh"):
            path = ROOT / "vps" / "projection" / name
            self.assertTrue(path.is_file(), name)
            self.assertIn("set -uo pipefail" if name == "ape-light-post.sh" else "set -euo pipefail",
                          path.read_text(encoding="utf-8"), name)


if __name__ == "__main__":
    unittest.main(verbosity=2)
