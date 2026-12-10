#!/usr/bin/env python3
"""D-05 · `verify-700.py` no debe mutar `build-evidence.json` por defecto.

Qué se comprueba (lo que el hallazgo D-05 exige, sin cambiar la semántica de
verificación: sha256, versionCode 700, firma 1935b440…, asset):

  1. La decisión de escritura (`evidence_destination`) es opt-in: sin flags no
     escribe; `--out` escribe en la ruta; `--write-evidence` en el recibo
     versionado; `--no-write` nunca escribe (histórico).
  2. Ejecutar el verificador **en modo por defecto** (CLI real) no crea ni
     modifica `devices/unified-700/build-evidence.json`: sha256 antes == después y
     `git status --porcelain -- <ese fichero>` vacío.
  3. El modo por defecto tampoco escribe si la medición falla pronto (APK
     inexistente): el fallo no deja basura.
  4. `--out <temporal>` sí escribe (y el recibo es el mismo esquema/artefacto).
  5. `--write-evidence` escribe en una copia aislada del verificador (ruta
     por defecto relativa a su propio fichero), sin tocar el repositorio.

Los puntos 2, 4 y 5 necesitan un APK 700 real (no se versiona). Se busca en
`APE_700_APK` y en rutas conocidas de build; si no está, se declara SKIP con el
motivo — nunca se inventa una medición.

Uso:
    python tests/test-verify-700-evidence.py
    APE_700_APK=/ruta/app-release.apk python tests/test-verify-700-evidence.py
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
TOOL = REPO / "devices" / "unified-700" / "verify-700.py"
EVIDENCE = REPO / "devices" / "unified-700" / "build-evidence.json"
DEFAULT_OUTPUT = str(REPO / "devices" / "unified-700" / "build-evidence.json")


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git_status_for(path: Path) -> str:
    result = subprocess.run(["git", "-C", str(REPO), "status", "--porcelain", "--",
                             str(path.relative_to(REPO))],
                            capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode != 0:
        raise SystemExit(f"git status falló: {result.stderr[:200]}")
    return result.stdout.strip()


def load_tool():
    spec = importlib.util.spec_from_file_location("verify_700", TOOL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)  # importar no ejecuta main()
    return module


def find_apk() -> Path | None:
    candidates = []
    env = os.environ.get("APE_700_APK")
    if env:
        candidates.append(Path(env))
    candidates.extend([
        Path(r"C:\Users\HFRC\APE Unified 700 Candidate\app\build\outputs\apk\release\app-release.apk"),
        Path.home() / "APE Unified 700 Candidate/app/build/outputs/apk/release/app-release.apk",
    ])
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


class EvidenceWritePolicy(unittest.TestCase):
    """La decisión de escribir es opt-in y explícita."""

    @classmethod
    def setUpClass(cls):
        cls.tool = load_tool()

    def test_default_does_not_write(self):
        self.assertIsNone(self.tool.evidence_destination(None, False, False))

    def test_no_write_wins_over_out(self):
        self.assertIsNone(self.tool.evidence_destination("x.json", False, True))

    def test_out_writes_where_asked(self):
        resolved = self.tool.evidence_destination("tmp/recibo.json", False, False)
        self.assertEqual(resolved, Path("tmp/recibo.json").resolve())

    def test_write_evidence_uses_the_versioned_receipt(self):
        resolved = self.tool.evidence_destination(None, True, False)
        self.assertEqual(resolved, Path(DEFAULT_OUTPUT).resolve())

    def test_out_wins_over_write_evidence(self):
        resolved = self.tool.evidence_destination("tmp/otro.json", True, False)
        self.assertEqual(resolved, Path("tmp/otro.json").resolve())


class NoMutationByDefault(unittest.TestCase):
    """El CLI real en modo por defecto no toca el recibo versionado."""

    def setUp(self):
        self.assertTrue(EVIDENCE.is_file(), f"falta {EVIDENCE}")
        self.before_hash = sha256_file(EVIDENCE)
        self.before_status = git_status_for(EVIDENCE)

    def assert_untouched(self):
        self.assertEqual(self.before_hash, sha256_file(EVIDENCE),
                         "build-evidence.json cambió de contenido")
        self.assertEqual(self.before_status, git_status_for(EVIDENCE),
                         "build-evidence.json cambió su estado en git")

    def test_default_mode_with_missing_apk_does_not_write(self):
        result = subprocess.run(
            [sys.executable, str(TOOL), "--apk", str(REPO / "no-existe-700.apk")],
            capture_output=True, text=True, encoding="utf-8", errors="replace")
        self.assertNotEqual(0, result.returncode, "debía fallar por APK ausente")
        self.assertIn("APK no encontrado", result.stderr)
        self.assert_untouched()

    def test_default_mode_measures_and_does_not_write(self):
        apk = find_apk()
        if apk is None:
            self.skipTest("sin APK 700 (define APE_700_APK): no se puede medir")
        result = subprocess.run(
            [sys.executable, str(TOOL), "--apk", str(apk)],
            capture_output=True, text=True, encoding="utf-8", errors="replace")
        self.assertEqual(0, result.returncode, result.stderr[-800:])
        self.assertIn('"version_code": 700', result.stdout)
        self.assertIn("sin escritura (por defecto, D-05)", result.stdout)
        self.assert_untouched()

    def test_out_flag_writes_a_new_receipt(self):
        apk = find_apk()
        if apk is None:
            self.skipTest("sin APK 700 (define APE_700_APK): no se puede medir")
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "receipt.json"
            result = subprocess.run(
                [sys.executable, str(TOOL), "--apk", str(apk), "--out", str(target)],
                capture_output=True, text=True, encoding="utf-8", errors="replace")
            self.assertEqual(0, result.returncode, result.stderr[-800:])
            self.assertTrue(target.is_file(), "--out debía escribir el recibo")
            document = json.loads(target.read_text(encoding="utf-8"))
            self.assertEqual(700, document["artifact"]["version_code"])
            self.assertEqual(sha256_file(apk), document["artifact"]["sha256"])
            self.assertFalse(document["installed"])
            self.assertIn(f"recibo: {target}", result.stdout)
        self.assert_untouched()

    def test_write_evidence_flag_writes_in_an_isolated_copy(self):
        """--write-evidence escribe en su ruta por defecto (copia aislada, no el repo)."""
        apk = find_apk()
        if apk is None:
            self.skipTest("sin APK 700 (define APE_700_APK): no se puede medir")
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp) / "devices" / "unified-700"
            tree.mkdir(parents=True)
            shutil.copy2(TOOL, tree / "verify-700.py")
            shutil.copy2(REPO / "devices" / "unified-700" / "quality-master.json",
                         tree / "quality-master.json")
            isolated = tree / "verify-700.py"
            result = subprocess.run(
                [sys.executable, str(isolated), "--apk", str(apk), "--write-evidence"],
                capture_output=True, text=True, encoding="utf-8", errors="replace")
            self.assertEqual(0, result.returncode, result.stderr[-800:])
            written = tree / "build-evidence.json"
            self.assertTrue(written.is_file(), "--write-evidence debía escribir el recibo")
            document = json.loads(written.read_text(encoding="utf-8"))
            self.assertEqual(700, document["artifact"]["version_code"])
            self.assertIn(f"recibo: {written}", result.stdout)
        self.assert_untouched()


if __name__ == "__main__":
    unittest.main(verbosity=2)
