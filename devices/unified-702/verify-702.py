#!/usr/bin/env python3
"""Verify the APE Unified 702 (t41 + T5-B1) artifact and write its build evidence.

Checks measured on the artifact, not declared from memory:

  1. sha256/size, package, versionCode 701, versionName
     `4.0.9-unified-701-agent-service`, release not debuggable, minSdk/targetSdk.
  2. Signature: pinned debug identity `1935b440…` (same as 689..700), v2/v3 present.
  3. **Manifest declarations (the T5-B1 repair, inherited from 701)**:
       · `<service com.ape.crystalagent.AgentService>` exported=false,
         foregroundServiceType != 0 (dataSync)
       · `<receiver com.ape.crystalagent.BootReceiver>` with BOOT_COMPLETED and
         QUICKBOOT_POWERON intent-filter actions
       · `<uses-permission RECEIVE_BOOT_COMPLETED>`
       · the compiled manifest string pool (UTF-16) really contains both class
         names — the same check that exposed the defect on 689..700
       · service count and receiver count, compared with the reference 700 APK
  4. Surface delta vs the reference 700 APK: the only additions allowed are
     `RECEIVE_BOOT_COMPLETED` and the two components; no removals.
  5. The medulla asset is inside and byte-identical to the repository asset.
  6. Unit tests from the Gradle XML report (65 expected, 0 failures).

It never installs or publishes: the receipt states installed/published false.

Usage:
    python devices/unified-701/verify-701.py --apk <apk> --tests-report <dir> \
        --reference-apk <700 apk> --out devices/unified-701/build-evidence.json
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
ASSET_REPO = REPO / "devices" / "unified-702" / "quality-master.json"

PINNED_SIGNER = "1935b44070faa3a59386ebe3c83aeedf5b834d4b0bd4bed0c256439adc08faf2"
EXPECTED_PACKAGE = "com.ape.crystalagent"
EXPECTED_VERSION_CODE = 702
EXPECTED_VERSION_NAME = "4.1.0-unified-702-t41"
AGENT_SERVICE = "com.ape.crystalagent.AgentService"
BOOT_RECEIVER = "com.ape.crystalagent.BootReceiver"
BOOT_PERMISSION = "android.permission.RECEIVE_BOOT_COMPLETED"
ALLOWED_PERMISSION_ADDITIONS = {BOOT_PERMISSION}
ALLOWED_COMPONENT_ADDITIONS = {"service": 1, "receiver": 1}
EXPECTED_TESTS = 66  # 65 del 700 + 1 regresion T5-B5


class VerifyError(RuntimeError):
    pass


def sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def find_tool(name: str) -> str:
    sdk = os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT")
    if sdk:
        build_tools = Path(sdk) / "build-tools"
        if build_tools.is_dir():
            for version in sorted((p for p in build_tools.iterdir() if p.is_dir()),
                                  key=lambda p: p.name, reverse=True):
                for suffix in (".bat", ".exe", ""):
                    candidate = version / (name + suffix)
                    if candidate.is_file():
                        return str(candidate)
    found = shutil.which(name)
    if not found:
        raise VerifyError(f"no se encontró {name}")
    return found


def run(command) -> str:
    result = subprocess.run(command, capture_output=True, text=True,
                            encoding="utf-8", errors="replace")
    if result.returncode != 0:
        raise VerifyError(f"{command[0]} falló ({result.returncode}): "
                          f"{(result.stderr or result.stdout)[:400]}")
    return (result.stdout or "") + (result.stderr or "")


def badging(apk: Path) -> dict:
    out = run([find_tool("aapt2"), "dump", "badging", str(apk)])
    package = re.search(r"package: name='([^']+)' versionCode='(\d+)' versionName='([^']*)'", out)
    if not package:
        raise VerifyError("badging sin línea package")
    sdk = re.search(r"sdkVersion:'(\d+)'", out)
    target = re.search(r"targetSdkVersion:'(\d+)'", out)
    return {
        "package": package.group(1),
        "version_code": int(package.group(2)),
        "version_name": package.group(3),
        "min_sdk": int(sdk.group(1)) if sdk else None,
        "target_sdk": int(target.group(1)) if target else None,
        "debuggable": "application-debuggable" in out,
        "permissions": sorted(set(re.findall(r"uses-permission: name='([^']+)'", out))),
    }


def xmltree(apk: Path) -> str:
    return run([find_tool("aapt2"), "dump", "xmltree", "--file", "AndroidManifest.xml", str(apk)])


def manifest_components(tree: str) -> dict:
    return {
        kind: len(re.findall(rf"E: {kind} \(", tree))
        for kind in ("activity", "activity-alias", "service", "receiver", "provider")
    }


def manifest_checks(apk: Path) -> dict:
    tree = xmltree(apk)
    with zipfile.ZipFile(apk) as archive:
        raw_manifest = archive.read("AndroidManifest.xml")
    utf16 = AGENT_SERVICE.encode("utf-16-le") in raw_manifest
    utf16_receiver = BOOT_RECEIVER.encode("utf-16-le") in raw_manifest
    lines = tree.splitlines()

    def block(kind: str, name: str) -> str:
        """Bloque del componente: desde su `E: <kind>` hasta la siguiente hermana.

        aapt2 xmltree indenta los hijos, así que el bloque termina en la primera
        línea `E: ` con indentación menor o igual a la del componente.
        """
        for index, line in enumerate(lines):
            stripped = line.strip()
            if not stripped.startswith(f"E: {kind} ("):
                continue
            indent = len(line) - len(line.lstrip())
            collected = [line]
            for follower in lines[index + 1:]:
                follower_stripped = follower.strip()
                follower_indent = len(follower) - len(follower.lstrip())
                if follower_stripped.startswith("E: ") and follower_indent <= indent:
                    break
                collected.append(follower)
            chunk = "\n".join(collected)
            if f'"{name}"' in chunk:
                return chunk
        return ""

    service = block("service", AGENT_SERVICE)
    receiver = block("receiver", BOOT_RECEIVER)
    foreground_raw = re.search(r"android:foregroundServiceType\([^)]*\)=(\S+)", service)
    return {
        "service_declared": bool(service),
        # aapt2 imprime los booleanos como `false`/`true`, no como (type 0x12)
        "service_exported_false": bool(re.search(r"android:exported\([^)]*\)=false", service)),
        "service_stop_with_task_false": bool(
            re.search(r"android:stopWithTask\([^)]*\)=false", service)),
        # FOREGROUND_SERVICE_TYPE_DATA_SYNC == 0x00000001
        "service_foreground_type_dataSync": bool(foreground_raw)
        and int(foreground_raw.group(1), 16) == 0x1 if foreground_raw else False,
        "service_foreground_type_raw": foreground_raw.group(1) if foreground_raw else None,
        "receiver_declared": bool(receiver),
        "receiver_exported_true": bool(re.search(r"android:exported\([^)]*\)=true", receiver)),
        "receiver_boot_completed": "android.intent.action.BOOT_COMPLETED" in receiver,
        "receiver_quickboot": "android.intent.action.QUICKBOOT_POWERON" in receiver,
        "permission_receive_boot_completed": BOOT_PERMISSION in tree,
        "string_pool_utf16_agent_service": utf16,
        "string_pool_utf16_boot_receiver": utf16_receiver,
        "components": manifest_components(tree),
    }


def signature(apk: Path) -> dict:
    out = run([find_tool("apksigner"), "verify", "--verbose", "--print-certs", str(apk)])
    certs = re.findall(r"certificate SHA-256 digest: ([0-9a-f]{64})", out)
    dn = re.search(r"certificate DN: (.+)", out)
    schemes = {
        scheme: bool(re.search(rf"Verified using {scheme} scheme[^:]*: true", out))
        for scheme in ("v1", "v2", "v3")
    }
    if not certs:
        raise VerifyError("apksigner sin digest de certificado")
    return {"certificates": certs, "dn": dn.group(1).strip() if dn else None,
            "schemes": schemes, "verified": "DOES NOT VERIFY" not in out}


def asset_check(apk: Path) -> dict:
    with zipfile.ZipFile(apk) as archive:
        names = archive.namelist()
        if "assets/quality-master.json" not in names:
            raise VerifyError("falta assets/quality-master.json")
        raw = archive.read("assets/quality-master.json")
        sources = [n for n in names if n.endswith((".kt", ".java", ".kts"))]
        dex = len([n for n in names if n.endswith(".dex")])
    document = json.loads(raw.decode("utf-8"))
    body = {k: v for k, v in document.items() if k != "integrity"}
    body["integrity"] = {"self_sha256": ""}
    canonical = json.dumps(body, sort_keys=True, separators=(",", ":"),
                           ensure_ascii=False, allow_nan=False).encode("utf-8")
    recomputed = sha256_bytes(canonical)
    return {
        "sha256_in_apk": sha256_bytes(raw),
        "sha256_in_repo": sha256_bytes(ASSET_REPO.read_bytes()),
        "self_sha256": document.get("integrity", {}).get("self_sha256"),
        "self_sha256_recomputed": recomputed,
        "counts": document.get("counts"),
        "delivery": document.get("delivery", {}).get("filters"),
        "dex_entries": dex,
        "private_sources_in_apk": len(sources),
    }


def surface_delta(reference: Path, info: dict, components: dict) -> dict:
    ref_info = badging(reference)
    ref_components = manifest_components(xmltree(reference))
    added = sorted(set(info["permissions"]) - set(ref_info["permissions"]))
    removed = sorted(set(ref_info["permissions"]) - set(info["permissions"]))
    delta = {kind: components[kind] - ref_components[kind]
             for kind in components if components[kind] != ref_components[kind]}
    extra = set(added) - ALLOWED_PERMISSION_ADDITIONS
    if extra:
        raise VerifyError(f"permisos no justificados por T5-B1: {sorted(extra)}")
    if removed:
        raise VerifyError(f"la 701 quita permisos: {removed}")
    for kind, expected in ALLOWED_COMPONENT_ADDITIONS.items():
        if delta.get(kind, 0) != expected:
            raise VerifyError(f"delta de {kind} inesperado: {delta.get(kind, 0)} (se esperaba {expected})")
    for kind, value in delta.items():
        if kind not in ALLOWED_COMPONENT_ADDITIONS and value > 0:
            raise VerifyError(f"componentes {kind} añadidos sin justificar: {value}")
    return {
        "reference": {"path": str(reference), "sha256": sha256_bytes(reference.read_bytes()),
                      "version_code": ref_info["version_code"],
                      "version_name": ref_info["version_name"],
                      "permissions": len(ref_info["permissions"]),
                      "components": ref_components},
        "candidate_components": components,
        "permissions_added": added,
        "permissions_removed": removed,
        "components_delta": delta,
        "justified": {"permissions": sorted(ALLOWED_PERMISSION_ADDITIONS),
                      "components": ALLOWED_COMPONENT_ADDITIONS},
    }


def tests_summary(report: Path | None) -> dict:
    if not report or not report.is_dir():
        return {"available": False}
    total = failures = errors = skipped = 0
    suites = []
    for xml in sorted(report.glob("TEST-*.xml")):
        root = ElementTree.parse(xml).getroot()
        suite = {"name": root.get("name"), "tests": int(root.get("tests") or 0),
                 "failures": int(root.get("failures") or 0),
                 "errors": int(root.get("errors") or 0),
                 "skipped": int(root.get("skipped") or 0)}
        total += suite["tests"]; failures += suite["failures"]
        errors += suite["errors"]; skipped += suite["skipped"]
        suites.append(suite)
    return {"available": True, "tests": total, "failures": failures, "errors": errors,
            "skipped": skipped, "suites": suites}


def evidence_destination(out, write_evidence, no_write, default=None):
    """Dónde escribir el recibo. `None` = no escribir (por defecto, D-05).

    Misma política que `devices/unified-700/verify-700.py` tras D-05: escribir
    evidencia es opt-in para que un runbook no mute el repositorio.
    """
    if no_write:
        return None
    if out:
        return Path(out).resolve()
    if write_evidence:
        return Path(default or (HERE / "build-evidence.json")).resolve()
    return None


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apk", required=True)
    parser.add_argument("--tests-report")
    parser.add_argument("--reference-apk", required=True)
    parser.add_argument("--out", help="escribe el recibo en esta ruta (opt-in, D-05)")
    parser.add_argument("--write-evidence", action="store_true",
                        help="escribe el recibo en devices/unified-702/build-evidence.json (opt-in, D-05)")
    parser.add_argument("--no-write", action="store_true",
                        help="histórico: no escribe (es el comportamiento por defecto)")
    parser.add_argument("--source-receipt", default=str(HERE / "prepare-702.receipt.json"))
    args = parser.parse_args(argv)

    apk = Path(args.apk).resolve()
    reference = Path(args.reference_apk).resolve()
    if not apk.is_file():
        raise SystemExit(f"APK no encontrado: {apk}")
    if not reference.is_file():
        raise SystemExit(f"APK de referencia no encontrado: {reference}")

    raw = apk.read_bytes()
    info = badging(apk)
    if info["package"] != EXPECTED_PACKAGE:
        raise VerifyError(f"package {info['package']} != {EXPECTED_PACKAGE}")
    if info["version_code"] != EXPECTED_VERSION_CODE:
        raise VerifyError(f"versionCode {info['version_code']} != {EXPECTED_VERSION_CODE}")
    if info["version_name"] != EXPECTED_VERSION_NAME:
        raise VerifyError(f"versionName {info['version_name']} != {EXPECTED_VERSION_NAME}")
    if info["debuggable"]:
        raise VerifyError("release no debe ser debuggable")

    sig = signature(apk)
    if PINNED_SIGNER not in sig["certificates"]:
        raise VerifyError(f"firma distinta de la pineada: {sig['certificates']}")
    if not sig["schemes"]["v2"] and not sig["schemes"]["v3"]:
        raise VerifyError("sin esquema v2/v3")

    manifest = manifest_checks(apk)
    for name in ("service_declared", "service_exported_false", "service_foreground_type_dataSync",
                 "receiver_declared", "receiver_exported_true", "receiver_boot_completed",
                 "receiver_quickboot", "permission_receive_boot_completed",
                 "string_pool_utf16_agent_service", "string_pool_utf16_boot_receiver"):
        if not manifest[name]:
            raise VerifyError(f"manifiesto: {name} == false ({manifest})")

    asset = asset_check(apk)
    if asset["sha256_in_apk"] != asset["sha256_in_repo"]:
        raise VerifyError("el asset del APK difiere del asset del repositorio")
    if asset["self_sha256"] != asset["self_sha256_recomputed"]:
        raise VerifyError("el asset no cuadra con su self_sha256")

    surface = surface_delta(reference, info, manifest["components"])
    tests = tests_summary(Path(args.tests_report).resolve() if args.tests_report else None)
    if tests.get("available"):
        if tests["failures"] or tests["errors"]:
            raise VerifyError(f"pruebas en rojo: {tests}")
        if tests["tests"] != EXPECTED_TESTS:
            raise VerifyError(f"se esperaban {EXPECTED_TESTS} pruebas, hay {tests['tests']}")

    source_receipt = Path(args.source_receipt)
    source = json.loads(source_receipt.read_text(encoding="utf-8")) if source_receipt.is_file() else None

    receipt = {
        "schema": "ape.unified.build-evidence/1",
        "repairs": ["T5-B1", "t41/brain-honest"],
        "artifact": {
            "name": apk.name,
            "sha256": sha256_bytes(raw),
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
            "certificate_sha256": sig["certificates"],
            "certificate_dn": sig["dn"],
            "schemes": sig["schemes"],
            "pinned_sha256": PINNED_SIGNER,
            "matches_pinned": PINNED_SIGNER in sig["certificates"],
        },
        "manifest": manifest,
        "asset": asset,
        "surface": surface,
        "tests": tests,
        "source": source,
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
            "702 = 701 (T5-B1: AgentService/BootReceiver) + t41/brain-honest en el cerebro ""y su espejo Kotlin (13->14 vectores: STALE_MEASUREMENT y UPSTREAM_5XX).",
            "El APK no se instala ni se publica: solo se mide; A0 autoriza la instalación.",
            "T5-B1: AgentService y BootReceiver declarados; el daemon (y con él la médula) puede arrancar.",
            "Firma = identidad debug pineada 1935b440…, la misma de 689..700 (sin downgrade, sin cambio de firma).",
            "El asset quality-master.json viaja dentro y su self_sha256 se recalcula.",
        ],
    }
    print(json.dumps({k: receipt[k] for k in ("artifact", "signature", "manifest", "surface", "tests")},
                     indent=1, ensure_ascii=False)[:3000])
    destination = evidence_destination(args.out, args.write_evidence, args.no_write)
    if destination is None:
        print("sin escritura (por defecto, D-05): build-evidence.json NO se ha tocado; "
              "usa --write-evidence o --out <ruta> para persistir el recibo")
        return 0
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(receipt, indent=1, sort_keys=True, ensure_ascii=False) + "\n",
                           encoding="utf-8", newline="\n")
    print(f"recibo: {destination}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except VerifyError as error:
        print(f"VERIFICACIÓN FALLIDA: {error}", file=sys.stderr)
        sys.exit(1)

