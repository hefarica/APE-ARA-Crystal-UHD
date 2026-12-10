#!/usr/bin/env python3
"""t32 · Proyector de plantillas: parche 0004 y dictamen (sin fixtures fragiles).

Medido en el VPS (canonico, /tmp): el proyector reconstruye el cuerpo **byte a
byte** (`lineas_distintas = 0`) y aun asi devolvia `ok:false` / exit 5 porque su
condicion de exito exigia **un #EXTHTTP por canal** (`ott.exthttp === ott.extinf`).
Con el parche 0004 (`exthttp <= extinf`) el mismo flujo da `ok:true`,
`verificado:true`, `tpl=1`, exit 0. La medicion real queda registrada en
`vps/projection/legacy/t32-dictum.json` y en `work/stability-console/t32/`.

Este test comprueba lo que si es determinista sin red ni ficheros de 20 MB:
  - el espejo del proyector coincide con el sha256 registrado;
  - el parche cambia **una sola linea** y contiene el marcador de idempotencia;
  - el parche aplicado sobre el espejo produce un JS **valido** (node --check);
  - la linea parcheada es la condicion de exito correcta;
  - el dictamen medido (canonico ok / LIGHT de pipeline 1 no verificable) es el
    que se documenta, con sus numeros exactos.
"""
import hashlib
import json
import pathlib
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
PROJECTOR = ROOT / "vps" / "projection" / "legacy" / "ape-profile-project.js"
PATCH = ROOT / "vps" / "projection" / "patches" / "0004-projector-exthttp.patch"
SUMS = ROOT / "vps" / "projection" / "legacy" / "SHA256SUMS"
DICTUM = ROOT / "vps" / "projection" / "legacy" / "t32-dictum.json"
NODE = shutil.which("node")


def apply_patch(original: str, diff: str) -> str:
    src, out, index = original.splitlines(), [], 0
    for line in diff.splitlines():
        if line.startswith(("--- ", "+++ ", "diff ")):
            continue
        if line.startswith("@@"):
            start = int(re.match(r"@@ -(\d+)", line).group(1)) - 1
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


class Patch(unittest.TestCase):
    def test_mirror_matches_recorded_hash(self):
        sums = SUMS.read_text(encoding="utf-8")
        self.assertIn(hashlib.sha256(PROJECTOR.read_bytes()).hexdigest(), sums)

    def test_patch_is_minimal_and_marked(self):
        diff = PATCH.read_text(encoding="utf-8")
        added = [line for line in diff.splitlines()
                 if line.startswith("+") and not line.startswith("+++")]
        removed = [line for line in diff.splitlines()
                   if line.startswith("-") and not line.startswith("---")]
        self.assertEqual(len(added), 1, added)
        self.assertEqual(len(removed), 1, removed)
        self.assertIn("ott.exthttp === ott.extinf", removed[0])
        self.assertIn("ott.exthttp <= ott.extinf", added[0])
        self.assertIn("t32 2026-12-09", added[0])

    @unittest.skipIf(NODE is None, "requiere node")
    def test_patched_projector_is_valid_js(self):
        with tempfile.TemporaryDirectory(prefix="ape-t32-") as tmp:
            target = pathlib.Path(tmp) / "ape-profile-project.js"
            target.write_text(apply_patch(PROJECTOR.read_text(encoding="utf-8"),
                                         PATCH.read_text(encoding="utf-8")), encoding="utf-8")
            result = subprocess.run([NODE, "--check", str(target)],
                                    capture_output=True, text=True, timeout=120)
            self.assertEqual(result.returncode, 0, result.stderr[-500:])

    def test_patch_applies_over_mirror_without_fuzz(self):
        patched = apply_patch(PROJECTOR.read_text(encoding="utf-8"),
                              PATCH.read_text(encoding="utf-8"))
        self.assertIn("ott.exthttp <= ott.extinf", patched)
        self.assertNotIn("ott.exthttp === ott.extinf", patched)
        # el resto del fichero queda intacto
        self.assertEqual(len(patched.splitlines()), len(PROJECTOR.read_text(encoding="utf-8").splitlines()))


class Dictum(unittest.TestCase):
    """El dictamen de t32: canonico verificado / LIGHT de pipeline 1 no."""

    def setUp(self):
        self.doc = json.loads(DICTUM.read_text(encoding="utf-8"))

    def test_canonical_pair_is_verified_after_the_fix(self):
        pair = self.doc["canonical_pair"]
        self.assertTrue(pair["ok"])
        self.assertTrue(pair["verificado"])
        self.assertEqual(pair["lineas_distintas"], 0)
        self.assertEqual(pair["templates"], 1)
        self.assertEqual(pair["canales"], 26525)
        # y el legacy fallaba con el mismo cuerpo exacto
        self.assertFalse(pair["legacy_ok"])
        self.assertEqual(pair["legacy_exit"], 5)

    def test_pipeline1_light_is_not_verifiable_against_its_source(self):
        pair = self.doc["pipeline1_pair"]
        self.assertFalse(pair["ok"])
        self.assertEqual(pair["canales_distintos"], pair["canales"])
        self.assertEqual(pair["lineas_distintas"], pair["canales"])   # 1 linea por canal
        self.assertEqual(pair["lineas_distintas"], 26525)

    def test_consequence_names_the_placeholder_path(self):
        self.assertIn("PLACEHOLDER", self.doc["consequence"])
        self.assertIn("streamlink.m3u8", self.doc["consequence"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
