#!/usr/bin/env python3
"""Build the APE Unified 702 tree: 701 (T5-B1) + t41/brain-honest (medulla honesta).

Parte del arbol 701 EXACTO (versionCode 701, 4.0.9-unified-701-agent-service, con
AgentService/BootReceiver ya declarados) y aplica:

  1. la medula regenerada del 702 (devices/unified-702/quality-master.json), cuyos
     hashes de procedencia son los blobs canonicos (t30) y que incorpora el cerebro
     de t41/brain-honest;
  2. los vectores dorados del 702 (14 casos: +STALE_MEASUREMENT +UPSTREAM_5XX);
  3. el espejo Kotlin del cerebro actualizado a t41 (QualitySpine.kt) y su test;
  4. versionCode 702 / versionName 4.1.0-unified-702-t41.

No instala, no publica y no toca el arbol ni el APK del 701 (el destino es otro).

Usage:
    python devices/unified-702/prepare-702.py --source "<arbol 701>" --destination "<arbol 702>"
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE_DIR = HERE / "source"

BASE_VERSION_CODE = 701
BASE_VERSION_NAME = "4.0.9-unified-701-agent-service"
TARGET_VERSION_CODE = 702
TARGET_VERSION_NAME = "4.1.0-unified-702-t41"

GRADLE = "app/build.gradle.kts"
MANIFEST = "app/src/main/AndroidManifest.xml"
SKIP_DIRS = {"build", ".gradle", ".idea", ".kotlin"}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def copy_tree(source: Path, destination: Path) -> int:
    count = 0
    for item in source.rglob("*"):
        relative = item.relative_to(source)
        if any(part in SKIP_DIRS for part in relative.parts):
            continue
        target = destination / relative
        if item.is_dir():
            target.mkdir(parents=True, exist_ok=True)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(item, target)
            count += 1
    return count


def replace_once(path: Path, anchor: str, replacement: str, label: str) -> None:
    text = path.read_text(encoding="utf-8")
    occurrences = text.count(anchor)
    if occurrences != 1:
        raise SystemExit(f"{label}: el ancla aparece {occurrences} veces en {path.name}")
    path.write_text(text.replace(anchor, replacement, 1), encoding="utf-8", newline="\n")


def install_medulla(root: Path) -> dict:
    asset = HERE / "quality-master.json"
    vectors = HERE / "brain-vectors.json"
    if not asset.is_file() or not vectors.is_file():
        raise SystemExit("faltan quality-master.json / brain-vectors.json del 702")
    document = json.loads(asset.read_text(encoding="utf-8"))
    lab = next((s for s in document.get("sources", [])
                if s.get("path", "").endswith("LAB-Maestro-v9.4.2.json")), None)
    if not lab or lab.get("sha256") != "5adabf58137d3212b9cb0462e89dc8412b6d24f65eccb8584da1a5391baba9a6":
        raise SystemExit("el asset 702 no lleva el hash del blob canonico del LAB (t30)")
    if len(json.loads(vectors.read_text(encoding="utf-8"))["cases"]) != 14:
        raise SystemExit("los vectores 702 deben tener 14 casos (12 + STALE_MEASUREMENT + UPSTREAM_5XX)")
    targets = {
        "app/src/main/assets/quality-master.json": asset,
        "app/src/test/resources/quality-master.json": asset,
        "app/src/test/resources/quality-vectors.json": vectors,
    }
    out = {}
    for relative, source_file in targets.items():
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source_file, target)
        out[relative] = sha256_file(target)
    return out


def copy_overlay_sources(root: Path) -> dict:
    copied = {}
    for item in SOURCE_DIR.rglob("*"):
        if not item.is_file():
            continue
        relative = item.relative_to(SOURCE_DIR)
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(item, target)
        copied[relative.as_posix()] = sha256_file(target)
    return copied


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True)
    parser.add_argument("--destination", required=True)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)

    source = Path(args.source).resolve()
    destination = Path(args.destination).resolve()
    gradle = source / GRADLE
    if not gradle.is_file():
        raise SystemExit(f"{source}: no parece un arbol android")
    text = gradle.read_text(encoding="utf-8")
    if f"versionCode = {BASE_VERSION_CODE}" not in text or BASE_VERSION_NAME not in text:
        raise SystemExit("la fuente no es el 701 exacto (versionCode/versionName no coinciden)")
    if "com.ape.crystalagent.AgentService" not in (source / MANIFEST).read_text(encoding="utf-8"):
        raise SystemExit("la fuente 701 no declara AgentService: no es el arbol del 701")
    if destination.exists() and any(destination.iterdir()):
        if not args.force:
            raise SystemExit(f"{destination}: el destino ya existe (usa --force)")
        shutil.rmtree(destination)

    destination.mkdir(parents=True, exist_ok=True)
    copied = copy_tree(source, destination)
    print(f"arbol 701 copiado: {copied} ficheros")
    medulla = install_medulla(destination)
    print(f"medula 702 instalada: {len(medulla)} ficheros")
    overlay = copy_overlay_sources(destination)
    print(f"espejo Kotlin t41: {len(overlay)} ficheros")
    replace_once(destination / GRADLE,
                 f"        versionCode = {BASE_VERSION_CODE}\n"
                 f"        versionName = \"{BASE_VERSION_NAME}\"\n",
                 f"        versionCode = {TARGET_VERSION_CODE}\n"
                 f"        versionName = \"{TARGET_VERSION_NAME}\"\n",
                 "version 702")
    print("versionCode/versionName -> 702")

    receipt = {
        "schema": "ape.unified.702.source/1",
        "compose": ["fix/t5-b1-agent-service-701 (bd001ee)", "t41/brain-honest (1345352)"],
        "base_version_code": BASE_VERSION_CODE,
        "base_version_name": BASE_VERSION_NAME,
        "candidate_version_code": TARGET_VERSION_CODE,
        "candidate_version_name": TARGET_VERSION_NAME,
        "medulla": medulla,
        "overlay": overlay,
        "gradle_sha256": sha256_file(destination / GRADLE),
        "manifest_sha256": sha256_file(destination / MANIFEST),
        "no_apk_committed": True,
        "installed": False,
    }
    out = HERE / "prepare-702.receipt.json"
    out.write_text(json.dumps(receipt, indent=1, sort_keys=True, ensure_ascii=False) + "\n",
                   encoding="utf-8", newline="\n")
    print(f"recibo: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
