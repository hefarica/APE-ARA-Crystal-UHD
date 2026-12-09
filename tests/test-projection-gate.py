#!/usr/bin/env python3
"""Gate [11] por tipo de artefacto (r2 + correccion t31).

LIGHT: tags + 0 APE en cuerpo + gov/eng/lab; PROFILE-TEMPLATE = N/D declarado
       (el proyector ape-profile-project.js no verifica: exit 5, medido en t31).
PLACEHOLDER: ademas PROFILE-TEMPLATE >= 1 y PROFILE-INDEX == 1.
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
LIGHT_NAME = "ape_jit_latest_CABLEADA_LIGHT.m3u8"
PLACEHOLDER_NAME = "APE_LISTA_1796855218189_PLACEHOLDER_CABLEADA_LIGHT.m3u8"


def body(count=CHANNELS):
    lines = []
    for index in range(count):
        lines.append(f'#EXTINF:-1 tvg-id="canal{index}.al",AL CANAL {index}')
        lines.append(f'#EXTSHIMOTT:{{"ver":1,"id":"canal{index}.al"}}')
        lines.append(f'https://iptv-ape.duckdns.org/pulse/{index}.m3u8?u=x')
    return lines


def projection(*, headers=True, governances=1, engines=1, lab=2, templates=2,
               index=1, shimott=None, ape_body=0, channels=CHANNELS):
    lines = ["#EXTM3U"]
    if headers:
        for _ in range(governances):
            lines.append('#EXT-X-APE-GOVERNANCE:{"ver":1}')
        for _ in range(engines):
            lines.append('#EXT-X-APE-ENGINE:{"id":"ape-jit"}')
        for value in range(lab):
            lines.append(f'#EXT-X-APE-LAB-METADATA:{{"chunk":{value}}}')
        for value in range(templates):
            lines.append(f'#EXT-X-APE-PROFILE-TEMPLATE:{{"p":{value}}}')
        for _ in range(index):
            lines.append('#EXT-X-APE-PROFILE-INDEX:{"pairs":[]}')
    body_lines = body(channels)
    if shimott is not None:
        body_lines = [line for line in body_lines if not line.startswith("#EXTSHIMOTT:")]
        for value in range(shimott):
            body_lines.insert(2 * value + 1, '#EXTSHIMOTT:{"ver":1}')
    lines.extend(body_lines)
    for _ in range(ape_body):
        lines.append('#EXT-X-APE-PROFILE:{"late":1}')
    return "\n".join(lines) + "\n"


class Fixture:
    def __init__(self, text, *, name=LIGHT_NAME, stamp=True, mtime=None):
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


class Placeholder(unittest.TestCase):
    def make(self, text, **kw):
        fixture = Fixture(text, name=kw.pop("name", PLACEHOLDER_NAME), **kw)
        self.addCleanup(fixture.close)
        return fixture

    def test_complete_placeholder_passes(self):
        fixture = self.make(projection())
        result = gp.run(file=str(fixture.path))
        self.assertEqual(result["status"], "PASS", result)
        self.assertEqual(result["kind"], gp.PLACEHOLDER)
        self.assertEqual(gp.exit_code(result), 0)

    def test_each_required_header_missing_fails(self):
        for name, kwargs in {
            "governance": {"governances": 0},
            "engine": {"engines": 0},
            "lab-metadata": {"lab": 0},
            "profile-template": {"templates": 0},
        }.items():
            fixture = self.make(projection(**kwargs))
            result = gp.run(file=str(fixture.path))
            self.assertEqual(result["status"], "FAIL", name)
            failed = [c["name"] for c in result["checks"] if c["status"] == "FAIL"]
            self.assertIn(name, failed, (name, failed))

    def test_missing_index_fails(self):
        fixture = self.make(projection(index=0))
        result = gp.run(file=str(fixture.path))
        self.assertEqual(result["status"], "FAIL")
        self.assertIn("profile-index", [c["name"] for c in result["checks"] if c["status"] == "FAIL"])


class Light(unittest.TestCase):
    def make(self, text, **kw):
        fixture = Fixture(text, name=kw.pop("name", LIGHT_NAME), **kw)
        self.addCleanup(fixture.close)
        return fixture

    def test_complete_light_passes_without_templates(self):
        fixture = self.make(projection(templates=0, index=0))
        result = gp.run(file=str(fixture.path))
        self.assertEqual(result["kind"], gp.LIGHT)
        self.assertEqual(result["status"], "PASS", result)
        states = {c["name"]: c["status"] for c in result["checks"]}
        self.assertEqual(states["profile-template"], "SKIP")
        self.assertIn("N/D", result["summary"])

    def test_light_requires_the_three_governance_lines(self):
        for name, kwargs in {"governance": {"governances": 0},
                             "engine": {"engines": 0},
                             "lab-metadata": {"lab": 0}}.items():
            fixture = self.make(projection(**kwargs))
            result = gp.run(file=str(fixture.path))
            self.assertEqual(result["status"], "FAIL", name)
            self.assertIn(name, [c["name"] for c in result["checks"] if c["status"] == "FAIL"])

    def test_light_with_templates_is_still_fine(self):
        fixture = self.make(projection())
        self.assertEqual(gp.run(file=str(fixture.path))["status"], "PASS")


class Invariants(unittest.TestCase):
    def make(self, text, **kw):
        fixture = Fixture(text, **kw)
        self.addCleanup(fixture.close)
        return fixture

    def test_duplicated_governance_fails(self):
        self.assertEqual(gp.run(file=str(self.make(projection(governances=2)).path))["status"], "FAIL")

    def test_tag_mismatch_fails(self):
        result = gp.run(file=str(self.make(projection(shimott=CHANNELS - 1)).path))
        self.assertIn("tag-por-canal", [c["name"] for c in result["checks"] if c["status"] == "FAIL"])

    def test_ape_in_body_fails(self):
        result = gp.run(file=str(self.make(projection(ape_body=3)).path))
        self.assertIn("ape-cuerpo", [c["name"] for c in result["checks"] if c["status"] == "FAIL"])

    def test_empty_fails(self):
        result = gp.run(file=str(self.make("#EXTM3U\n").path))
        self.assertIn("canales", [c["name"] for c in result["checks"] if c["status"] == "FAIL"])

    def test_stale_and_stamp(self):
        fixture = self.make(projection(), mtime=1_700_000_000)
        self.assertEqual(gp.run(file=str(fixture.path), now=1_700_000_000 + 10)["status"], "PASS")
        stale = gp.run(file=str(fixture.path), now=1_700_000_000 + 7 * 3600)
        self.assertEqual(stale["status"], "FAIL")
        missing = self.make(projection(), stamp=False)
        self.assertEqual(gp.run(file=str(missing.path))["status"], "FAIL")
        self.assertEqual(gp.run(file=str(missing.path), require_stamp=False)["status"], "PASS")

    def test_nodata_when_absent(self):
        with tempfile.TemporaryDirectory(prefix="ape-empty-") as empty:
            result = gp.run(directory=empty)
        self.assertEqual(result["status"], "N/D")
        self.assertIsNone(result["file"])
        self.assertEqual(gp.exit_code(result), 2)


class Resolution(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="ape-served-")
        self.addCleanup(self.tmp.cleanup)
        self.dir = pathlib.Path(self.tmp.name)
        self.placeholder = self.dir / PLACEHOLDER_NAME
        self.placeholder.write_text(projection(), encoding="utf-8")
        (self.dir / (PLACEHOLDER_NAME + ".stamp")).write_text("1 2\n", encoding="utf-8")
        self.light = self.dir / LIGHT_NAME
        self.light.write_text(projection(templates=0, index=0), encoding="utf-8")
        (self.dir / (LIGHT_NAME + ".stamp")).write_text("1 2\n", encoding="utf-8")

    def test_streamlink_wins_and_resolves_to_placeholder(self):
        link = self.dir / "streamlink.m3u8"
        try:
            link.symlink_to(PLACEHOLDER_NAME)
        except (OSError, NotImplementedError):
            self.skipTest("sin symlinks en este host")
        result = gp.run(directory=str(self.dir))
        self.assertEqual(result["file"], str(link))
        self.assertEqual(result["kind"], gp.PLACEHOLDER)
        self.assertEqual(result["resolved"], str(self.placeholder))

    def test_served_name_before_newest(self):
        result = gp.run(directory=str(self.dir))
        self.assertEqual(pathlib.Path(result["file"]).name, LIGHT_NAME)

    def test_newest_is_last_resort(self):
        other = self.dir / "APE_LISTA_1796855218189_XTREAM_CABLEADA_LIGHT.m3u8"
        other.write_text(projection(templates=0, index=0), encoding="utf-8")
        os.utime(other, (1_800_000_000, 1_800_000_000))
        self.light.unlink()
        result = gp.run(directory=str(self.dir))
        self.assertEqual(pathlib.Path(result["file"]).name, other.name)

    def test_env_override(self):
        previous = os.environ.get("APE_SERVED_FILE")
        os.environ["APE_SERVED_FILE"] = str(self.placeholder)
        try:
            self.assertEqual(gp.resolve(), self.placeholder)
        finally:
            if previous is None:
                os.environ.pop("APE_SERVED_FILE", None)
            else:
                os.environ["APE_SERVED_FILE"] = previous


class KindAndCli(unittest.TestCase):
    def test_artifact_kind(self):
        self.assertEqual(gp.artifact_kind("/x/" + LIGHT_NAME), gp.LIGHT)
        self.assertEqual(gp.artifact_kind("/x/" + PLACEHOLDER_NAME), gp.PLACEHOLDER)
        self.assertEqual(gp.artifact_kind("/x/otra_cosa.m3u8"), gp.UNKNOWN)

    def test_cli_exit_codes(self):
        with tempfile.TemporaryDirectory(prefix="ape-cli-") as folder, \
                contextlib.redirect_stdout(io.StringIO()):
            base = pathlib.Path(folder)
            good = base / LIGHT_NAME
            good.write_text(projection(templates=0, index=0), encoding="utf-8")
            (base / (LIGHT_NAME + ".stamp")).write_text("1 2\n", encoding="utf-8")
            self.assertEqual(gp.main(["--file", str(good), "--json"]), 0)
            self.assertEqual(gp.main(["--file", str(base / "nope.m3u8"), "--json"]), 2)
            (base / LIGHT_NAME).write_text(projection(headers=False), encoding="utf-8")
            self.assertEqual(gp.main(["--file", str(good), "--json"]), 1)


class LegacyInjector(unittest.TestCase):
    def test_injector_mirror_matches_recorded_hash(self):
        import hashlib
        legacy = ROOT / "vps" / "projection" / "legacy" / "ape-light-sync-image-module.sh"
        sums = (ROOT / "vps" / "projection" / "legacy" / "SHA256SUMS").read_text(encoding="utf-8")
        self.assertIn(hashlib.sha256(legacy.read_bytes()).hexdigest(), sums)


if __name__ == "__main__":
    unittest.main(verbosity=2)
