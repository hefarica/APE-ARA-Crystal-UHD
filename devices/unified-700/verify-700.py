#!/usr/bin/env python3
"""Verify the built APE Unified 700 APK (and optionally write its build evidence).

Checks (all measured on the artifact, never declared from memory):

  1. SHA-256 and size of the APK.
  2. `versionCode` / `versionName` from the compiled manifest (aapt2 badging).
  3. Signature: scheme v2/v3 present and the signer certificate SHA-256 must be
     the pinned debug identity `1935b440…` (the same one the deployed 69x uses).
  4. The medulla asset is inside the APK and byte-identical to the asset in this
     repository; its `integrity.self_sha256` is recomputed.
  5. The APK carries no private sources (`.kt`/`.java`/`.kts`) and no second
     package identity.
  6. Unit-test results from the Gradle XML report are folded into the receipt.

**Escribir el recibo es opt-in (D-05).** Por defecto este verificador solo mide e
imprime: NO crea ni modifica `devices/unified-700/build-evidence.json`. Un runbook
que lo ejecute sin flags no puede mutar el repositorio ni falsear la evidencia
versionada (`build-evidence.json` es el recibo del APK instalado). Para persistir
el recibo hay que pedirlo explícitamente:

    --write-evidence        escribe en devices/unified-700/build-evidence.json
    --out <ruta>            escribe en la ruta indicada (gana sobre --write-evidence)
    --no-write              histórico: comportamiento por defecto, se mantiene aceptado

It never installs, publishes or promotes anything: the receipt states
`installed: false`, `published: false`, `promoted_to_stable: false`.

Usage:
    # medir sin escribir (por defecto, seguro para runbooks)
    python devices/unified-700/verify-700.py \
        --apk "<path>" --tests-report "<app/build/test-results/testReleaseUnitTest>"

    # medir y persistir el recibo versionado (decisión explícita)
    python devices/unified-700/verify-700.py \
        --apk "<path>" --tests-report "<...>" \
        --write-evidence

    # medir y escribir en otra ruta (p. ej. un recibo nuevo de otra versión)
    python devices/unified-700/verify-700.py \
        --apk "<path>" --tests-report "<...>" \
        --out devices/unified-701/build-evidence.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from xml.etree import ElementTree

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
ASSET_REPO = HERE / "quality-master.json"

PINNED_SIGNER = "1935b44070faa3a59386ebe3c83aeedf5b834d4b0bd4bed0c256439adc08faf2"
EXPECTED_PACKAGE = "com.ape.crystalagent"
EXPECTED_VERSION_CODE = 700
EXPECTED_VERSION_NAME = "4.0.8-unified-700-quality-spine"
ASSET_ENTRY = "assets/quality-master.json"


class VerifyError(RuntimeError):
    pass


def sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def canonical(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")


def find_tool(name: str) -> str:
    """Locate an Android SDK build-tool (script or binary) deterministically."""
    sdk = os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT")
    candidates = []
    if sdk:
        build_tools = Path(sdk) / "build-tools"
        if build_tools.is_dir():
            versions = sorted((p for p in build_tools.iterdir() if p.is_dir()),
                              key=lambda p: p.name, reverse=True)
            for version in versions:
                for suffix in (".bat", ".cmd", ".exe", ""):
                    candidates.append(version / (name + suffix))
    found = shutil.which(name)
    if found:
        candidates.append(Path(found))
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    raise VerifyError(f"no se encontró {name} (ANDROID_HOME={sdk})")


def run(command) -> str:
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8",
                            errors="replace")
    if result.returncode != 0:
        raise VerifyError(f"{command[0]} falló ({result.returncode}): "
                          f"{(result.stderr or result.stdout)[:400]}")
    return (result.stdout or "") + (result.stderr or "")


def badging(apk: Path) -> dict:
    output = run([find_tool("aapt2"), "dump", "badging", str(apk)])
    package = re.search(r"package: name='([^']+)' versionCode='(\d+)' versionName='([^']*)'",
                        output)
    if not package:
        raise VerifyError("aapt2 badging sin línea package")
    sdk = re.search(r"sdkVersion:'(\d+)'", output)
    target = re.search(r"targetSdkVersion:'(\d+)'", output)
    return {
        "package": package.group(1),
        "version_code": int(package.group(2)),
        "version_name": package.group(3),
        "min_sdk": int(sdk.group(1)) if sdk else None,
        "target_sdk": int(target.group(1)) if target else None,
        "debuggable": "application-debuggable" in output,
        "permissions": sorted(set(re.findall(r"uses-permission: name='([^']+)'", output))),
    }


def manifest_components(apk: Path) -> dict:
    """Cuenta componentes declarados leyendo el manifiesto COMPILADO (xmltree)."""
    output = run([find_tool("aapt2"), "dump", "xmltree", "--file", "AndroidManifest.xml",
                  str(apk)])
    return {
        kind: len(re.findall(rf"E: {kind} \(", output))
        for kind in ("activity", "activity-alias", "service", "receiver", "provider")
    }


def compare_with(reference: Path, apk: Path, info: dict) -> dict:
    """Compara permisos y componentes con el APK de referencia (699).

    La 700 no debe AMPLIAR la superficie: ni permisos nuevos ni componentes nuevos.
    """
    reference_info = badging(reference)
    reference_components = manifest_components(reference)
    components = manifest_components(apk)
    added = sorted(set(info["permissions"]) - set(reference_info["permissions"]))
    removed = sorted(set(reference_info["permissions"]) - set(info["permissions"]))
    components_delta = {
        kind: components[kind] - reference_components[kind]
        for kind in components
        if components[kind] != reference_components[kind]
    }
    if added:
        raise VerifyError(f"la 700 añade permisos que la referencia no tiene: {added}")
    if any(delta > 0 for delta in components_delta.values()):
        raise VerifyError(f"la 700 añade componentes: {components_delta}")
    return {
        "reference": {
            "path": str(reference),
            "sha256": sha256_bytes(reference.read_bytes()),
            "version_code": reference_info["version_code"],
            "version_name": reference_info["version_name"],
            "permissions": len(reference_info["permissions"]),
            "components": reference_components,
        },
        "candidate_components": components,
        "permissions_added": added,
        "permissions_removed": removed,
        "components_delta": components_delta,
        "surface_grew": False,
    }


def signature(apk: Path) -> dict:
    output = run([find_tool("apksigner"), "verify", "--verbose", "--print-certs", str(apk)])
    digests = re.findall(r"certificate SHA-256 digest: ([0-9a-f]{64})", output)
    dn = re.search(r"certificate DN: (.+)", output)
    schemes = {
        "v1": "Verified using v1 scheme (JAR signing): true" in output,
        "v2": "Verified using v2 scheme (APK Signature Scheme v2): true" in output,
        "v3": "Verified using v3 scheme (APK Signature Scheme v3): true" in output,
    }
    if not digests:
        raise VerifyError("apksigner no devolvió ningún digest de certificado")
    return {
        "signers": digests,
        "dn": dn.group(1).strip() if dn else None,
        "schemes": schemes,
        "verified": "DOES NOT VERIFY" not in output,
    }


def asset_check(apk: Path) -> dict:
    with zipfile.ZipFile(apk) as archive:
        names = archive.namelist()
        if ASSET_ENTRY not in names:
            raise VerifyError(f"el APK no contiene {ASSET_ENTRY}")
        raw = archive.read(ASSET_ENTRY)
        sources = [n for n in names if n.endswith((".kt", ".java", ".kts", ".gradle"))]
        if sources:
            raise VerifyError(f"el APK arrastra fuentes privadas: {sources[:5]}")
        dex = sorted(n for n in names if n.endswith(".dex"))
    document = json.loads(raw.decode("utf-8"))
    body = {k: v for k, v in document.items() if k != "integrity"}
    body["integrity"] = {"self_sha256": ""}
    recomputed = sha256_bytes(canonical(body))
    declared = document.get("integrity", {}).get("self_sha256")
    if recomputed != declared:
        raise VerifyError("el asset del APK no cuadra con su self_sha256")
    in_repo = sha256_bytes(ASSET_REPO.read_bytes())
    return {
        "entry": ASSET_ENTRY,
        "sha256_in_apk": sha256_bytes(raw),
        "sha256_in_repo": in_repo,
        "matches_repo": sha256_bytes(raw) == in_repo,
        "self_sha256": declared,
        "self_sha256_recomputed": recomputed,
        "bytes": len(raw),
        "schema": document.get("schema"),
        "version": document.get("version"),
        "counts": document.get("counts"),
        "delivery": document.get("delivery", {}).get("filters"),
        "dex_entries": len(dex),
        "private_sources_in_apk": 0,
    }


def tests_summary(report: Path) -> dict:
    if not report or not report.is_dir():
        return {"available": False, "tests": 0, "failures": 0, "errors": 0, "skipped": 0,
                "suites": []}
    total = failures = errors = skipped = 0
    suites = []
    for xml in sorted(report.glob("TEST-*.xml")):
        root = ElementTree.parse(xml).getroot()
        suite = {
            "name": root.get("name"),
            "tests": int(root.get("tests") or 0),
            "failures": int(root.get("failures") or 0),
            "errors": int(root.get("errors") or 0),
            "skipped": int(root.get("skipped") or 0),
        }
        total += suite["tests"]
        failures += suite["failures"]
        errors += suite["errors"]
        skipped += suite["skipped"]
        suites.append(suite)
    return {"available": True, "tests": total, "failures": failures, "errors": errors,
            "skipped": skipped, "suites": suites}


def evidence_destination(out, write_evidence, no_write, default=None):
    """Dónde escribir el recibo. `None` = no escribir (comportamiento por defecto).

    D-05 (inventario d0): escribir evidencia es **opt-in**. El recibo versionado
    `devices/unified-700/build-evidence.json` describe el APK instalado; un runbook
    que ejecutara el verificador no puede reescribirlo por accidente (t5 tuvo que
    restaurarlo con `git checkout`). Reglas, en orden:

      1. `--no-write` ⇒ nunca escribe (histórico, equivale al defecto).
      2. `--out <ruta>` ⇒ escribe ahí (decisión explícita, gana sobre --write-evidence).
      3. `--write-evidence` ⇒ escribe en [default] (el recibo versionado).
      4. sin flags ⇒ `None`: solo mide e imprime.
    """
    if no_write:
        return None
    if out:
        return Path(out).resolve()
    if write_evidence:
        return Path(default or (HERE / "build-evidence.json")).resolve()
    return None


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--apk", required=True)
    parser.add_argument("--tests-report")
    parser.add_argument("--out",
                        help="escribe el recibo en esta ruta (opt-in explícito)")
    parser.add_argument("--write-evidence", action="store_true",
                        help="escribe el recibo en devices/unified-700/build-evidence.json (opt-in)")
    parser.add_argument("--source-receipt", default=str(HERE / "quality-spine-source-receipt.json"))
    parser.add_argument("--reference-apk", help="APK de referencia (699) para comparar superficie")
    parser.add_argument("--no-write", action="store_true",
                        help="histórico: no escribe (es el comportamiento por defecto)")
    args = parser.parse_args(argv)

    apk = Path(args.apk).resolve()
    if not apk.is_file():
        raise SystemExit(f"APK no encontrado: {apk}")

    raw = apk.read_bytes()
    digest = sha256_bytes(raw)
    info = badging(apk)
    if info["package"] != EXPECTED_PACKAGE:
        raise VerifyError(f"package {info['package']} != {EXPECTED_PACKAGE}")
    if info["version_code"] != EXPECTED_VERSION_CODE:
        raise VerifyError(f"versionCode {info['version_code']} != {EXPECTED_VERSION_CODE}")
    if info["version_name"] != EXPECTED_VERSION_NAME:
        raise VerifyError(f"versionName {info['version_name']} != {EXPECTED_VERSION_NAME}")
    if info["debuggable"]:
        raise VerifyError("el APK release no debe ser debuggable")

    sig = signature(apk)
    if PINNED_SIGNER not in sig["signers"]:
        raise VerifyError(f"firma distinta de la identidad pineada: {sig['signers']}")
    if not sig["schemes"]["v2"] and not sig["schemes"]["v3"]:
        raise VerifyError("sin esquema v2/v3")

    asset = asset_check(apk)
    if not asset["matches_repo"]:
        raise VerifyError("el asset del APK difiere del asset del repositorio")

    tests = tests_summary(Path(args.tests_report).resolve() if args.tests_report else None)
    if tests.get("available") and (tests["failures"] or tests["errors"]):
        raise VerifyError(f"pruebas en rojo: {tests}")

    source_receipt = Path(args.source_receipt)
    source = json.loads(source_receipt.read_text(encoding="utf-8")) \
        if source_receipt.is_file() else None

    comparison = None
    if args.reference_apk:
        reference = Path(args.reference_apk).resolve()
        if not reference.is_file():
            raise SystemExit(f"APK de referencia no encontrado: {reference}")
        comparison = compare_with(reference, apk, info)

    receipt = {
        "schema": "ape.unified.build-evidence/1",
        "artifact": {
            "name": apk.name,
            "sha256": digest,
            "bytes": len(raw),
            "package": info["package"],
            "version_code": info["version_code"],
            "version_name": info["version_name"],
            "min_sdk": info["min_sdk"],
            "target_sdk": info["target_sdk"],
            "debuggable": info["debuggable"],
        },
        "signature": {
            "verified": sig["verified"],
            "certificate_sha256": sig["signers"],
            "certificate_dn": sig["dn"],
            "schemes": sig["schemes"],
            "pinned_sha256": PINNED_SIGNER,
            "matches_pinned": PINNED_SIGNER in sig["signers"],
        },
        "asset": asset,
        "tests": tests,
        "source": source,
        "comparison": comparison,
        "toolchain": {
            "java": os.environ.get("JAVA_HOME"),
            "android_sdk": os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT"),
            "aapt2": find_tool("aapt2"),
            "apksigner": find_tool("apksigner"),
        },
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "installed": False,
        "published": False,
        "promoted_to_stable": False,
        "notes": [
            "El APK no se instala en el dispositivo ni se publica: solo se mide.",
            "La firma es la identidad debug pineada 1935b440…, la misma que usan los 69x.",
            "El asset quality-master.json viaja dentro y su self_sha256 se recalcula.",
            "delivery.filters = not_applied: el filtro no se entrega por etiqueta de OTT.",
        ],
    }
    print(json.dumps({k: receipt[k] for k in ("artifact", "signature", "asset", "tests")},
                     indent=1, ensure_ascii=False)[:4000])
    destination = evidence_destination(args.out, args.write_evidence, args.no_write)
    if destination is None:
        # D-05: por defecto NO se escribe. Se dice explícitamente para que nadie
        # asuma que el recibo versionado se ha actualizado.
        print("sin escritura (por defecto, D-05): build-evidence.json NO se ha tocado; "
              "usa --write-evidence o --out <ruta> para persistir el recibo")
    else:
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(json.dumps(receipt, indent=1, sort_keys=True,
                                          ensure_ascii=False) + "\n",
                               encoding="utf-8", newline="\n")
        print(f"recibo: {destination}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except VerifyError as error:
        print(f"VERIFICACIÓN FALLIDA: {error}", file=sys.stderr)
        sys.exit(1)

