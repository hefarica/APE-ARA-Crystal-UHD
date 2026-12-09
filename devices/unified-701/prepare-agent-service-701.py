#!/usr/bin/env python3
"""T5-B1 repair: declare AgentService / BootReceiver and build the 701 candidate.

Diagnosis (measured by reviewer t5 and reproduced here on the compiled manifest):
the 700/699/690/689 builds never executed the "medulla" because `AgentService`
—the only caller of `QualityMasterAsset.load`, `BrainClient` and
`PlaybackGuardRunner`— was not declared in `AndroidManifest.xml`; `BootReceiver`
was not declared either, and `RECEIVE_BOOT_COMPLETED` was missing. The daemon
never started, so the device never queried `GET /ape/ott/brain/advice`.

What this script changes (anchored; each anchor must appear exactly once):

  1. AndroidManifest.xml
       + <uses-permission RECEIVE_BOOT_COMPLETED/>
       + <service com.ape.crystalagent.AgentService exported=false
                   foregroundServiceType=dataSync stopWithTask=false>
       + <receiver com.ape.crystalagent.BootReceiver exported=true>
             BOOT_COMPLETED + QUICKBOOT_POWERON
  2. app/build.gradle.kts       versionCode 701 / 4.0.9-unified-701-agent-service
  3. OttCompanionMonitor.kt     second start trigger on the already-declared,
                                system-rebound NotificationListenerService
  4. AgentService.kt            a rejected start stops being silent: class + message
                                in logcat (E) and on the panel (AraStatus)
  5. AraStatus.kt               lastStartError / lastStartErrorAt for the device test

It refuses to run on anything that is not the exact 700 tree, and it never
installs, publishes or ships an APK.

Usage:
    python devices/unified-701/prepare-agent-service-701.py \
        --source "<exact 700 tree>" --destination "<absent 701 tree>"
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
SOURCE_DIR = HERE / "source"

BASE_VERSION_CODE = 700
BASE_VERSION_NAME = "4.0.8-unified-700-quality-spine"
TARGET_VERSION_CODE = 701
TARGET_VERSION_NAME = "4.0.9-unified-701-agent-service"

MANIFEST = "app/src/main/AndroidManifest.xml"
GRADLE = "app/build.gradle.kts"
MONITOR = "app/src/main/java/com/ape/crystalagent/OttCompanionMonitor.kt"
SERVICE = "app/src/main/java/com/ape/crystalagent/AgentService.kt"
STATUS = "app/src/main/java/com/ape/crystalagent/AraStatus.kt"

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


def patch_manifest(root: Path) -> None:
    path = root / MANIFEST
    replace_once(
        path,
        '    <uses-permission android:name="android.permission.FOREGROUND_SERVICE_DATA_SYNC"/>\n',
        '    <uses-permission android:name="android.permission.FOREGROUND_SERVICE_DATA_SYNC"/>\n'
        '    <!-- [T5-B1] el daemon debe revivir tras reboot sin abrir UI -->\n'
        '    <uses-permission android:name="android.permission.RECEIVE_BOOT_COMPLETED"/>\n',
        "manifest: permiso de boot",
    )
    replace_once(
        path,
        '        <service android:name="com.ape.aure.ConnectivityService" android:exported="false" android:foregroundServiceType="dataSync"/>\n',
        '        <service android:name="com.ape.aure.ConnectivityService" android:exported="false" android:foregroundServiceType="dataSync"/>\n'
        '        <!-- [T5-B1] AgentService es el UNICO llamador de QualityMasterAsset.load,\n'
        '             BrainClient y PlaybackGuardRunner (la medula). Sin esta declaracion el\n'
        '             daemon nunca arranca (689/690/699/700). dataSync + no exportado. -->\n'
        '        <service android:name="com.ape.crystalagent.AgentService"\n'
        '            android:exported="false"\n'
        '            android:foregroundServiceType="dataSync"\n'
        '            android:stopWithTask="false"/>\n'
        '        <!-- [T5-B1] arranque en segundo plano tras reboot; sin UI. -->\n'
        '        <receiver android:name="com.ape.crystalagent.BootReceiver"\n'
        '            android:exported="true"\n'
        '            android:enabled="true">\n'
        '            <intent-filter>\n'
        '                <action android:name="android.intent.action.BOOT_COMPLETED"/>\n'
        '                <action android:name="android.intent.action.QUICKBOOT_POWERON"/>\n'
        '            </intent-filter>\n'
        '        </receiver>\n',
        "manifest: AgentService + BootReceiver",
    )


def patch_gradle(root: Path) -> None:
    replace_once(
        root / GRADLE,
        f'        versionCode = {BASE_VERSION_CODE}\n'
        f'        versionName = "{BASE_VERSION_NAME}"\n',
        f'        versionCode = {TARGET_VERSION_CODE}\n'
        f'        versionName = "{TARGET_VERSION_NAME}"\n',
        "build.gradle.kts: version 701",
    )


def patch_monitor(root: Path) -> None:
    replace_once(
        root / MONITOR,
        "    override fun onListenerConnected() {\n"
        "        if (!running) { running = true; handler.post(tick) }\n"
        "    }\n",
        "    override fun onListenerConnected() {\n"
        "        if (!running) { running = true; handler.post(tick) }\n"
        "        // [T5-B1] Segundo disparador del daemon: este NotificationListenerService\n"
        "        // ya estaba declarado y el sistema lo reengancha (tambien tras reboot),\n"
        "        // asi que levanta AgentService sin abrir UI. Si el arranque se rechaza,\n"
        "        // AgentService.start lo declara (no se silencia).\n"
        "        runCatching { AgentService.ensureRunning(this, \"notification_listener\") }\n"
        "    }\n",
        "OttCompanionMonitor: disparador del daemon",
    )


def patch_service(root: Path) -> None:
    replace_once(
        root / SERVICE,
        '            } catch (e: Exception) { Log.w(TAG, "start err: ${e.message}") }\n',
        '            } catch (e: Exception) {\n'
        '                // [T5-B1] Un arranque rechazado (p. ej. foreground service no\n'
        '                // permitido en background) era un log de nivel W y nadie se\n'
        '                // enteraba: es la causa de que la medula no corra. Se registra\n'
        '                // con su clase y se declara en el panel.\n'
        '                AraStatus.lastStartError = "${e.javaClass.simpleName}: ${e.message}"\n'
        '                AraStatus.lastStartErrorAt = System.currentTimeMillis()\n'
        '                Log.e(TAG, "start err: ${e.javaClass.simpleName}: ${e.message}")\n'
        '            }\n',
        "AgentService: arranque visible",
    )


def patch_status(root: Path) -> None:
    replace_once(
        root / STATUS,
        "    @Volatile var lastSseAt: Long = 0L\n",
        "    @Volatile var lastSseAt: Long = 0L\n"
        "    /** [T5-B1] Ultimo arranque de AgentService rechazado (clase + mensaje) y su hora. */\n"
        "    @Volatile var lastStartError: String = \"\"\n"
        "    @Volatile var lastStartErrorAt: Long = 0L\n",
        "AraStatus: diagnostico de arranque",
    )


def copy_overlay_sources(root: Path) -> list:
    """T5-B5: ficheros del overlay que sustituyen a los del 700 (código propio)."""
    copied = []
    for item in SOURCE_DIR.rglob("*"):
        if not item.is_file():
            continue
        relative = item.relative_to(SOURCE_DIR)
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.is_file() and "at_unix" not in target.read_text(encoding="utf-8"):
            # El fichero base debe ser el 700 con el defecto T5-B5 presente.
            if relative.name == "PlaybackGuard.kt":
                raise SystemExit("la fuente no es la 700 con T5-B5 (no aparece at_unix)")
        shutil.copy2(item, target)
        copied.append(relative.as_posix())
    return sorted(copied)


def install_medulla(root: Path) -> dict:
    """Instala el asset/vectores del 701 (hashes de blob canónico, hallazgo t30)."""
    asset = HERE / "quality-master.json"
    vectors = HERE / "brain-vectors.json"
    if not asset.is_file() or not vectors.is_file():
        raise SystemExit("faltan quality-master.json / brain-vectors.json del 701")
    document = json.loads(asset.read_text(encoding="utf-8"))
    lab = next((s for s in document.get("sources", [])
                if s.get("path", "").endswith("LAB-Maestro-v9.4.2.json")), None)
    if not lab or lab.get("sha256") != "5adabf58137d3212b9cb0462e89dc8412b6d24f65eccb8584da1a5391baba9a6":
        raise SystemExit("el asset 701 no lleva el hash del blob canónico del LAB (t30)")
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


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, help="árbol 700 exacto")
    parser.add_argument("--destination", required=True, help="destino 701 (debe no existir)")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)

    source = Path(args.source).resolve()
    destination = Path(args.destination).resolve()
    gradle = source / GRADLE
    if not gradle.is_file():
        raise SystemExit(f"{source}: no parece un árbol android (falta {GRADLE})")
    text = gradle.read_text(encoding="utf-8")
    if f"versionCode = {BASE_VERSION_CODE}" not in text or BASE_VERSION_NAME not in text:
        raise SystemExit("la fuente no es la 700 exacta (versionCode/versionName no coinciden)")
    manifest_text = (source / MANIFEST).read_text(encoding="utf-8")
    if "com.ape.crystalagent.AgentService" in manifest_text:
        raise SystemExit("la fuente YA declara AgentService: no es la 700 sin reparar")
    if destination.exists() and any(destination.iterdir()):
        if not args.force:
            raise SystemExit(f"{destination}: el destino ya existe (usa --force)")
        shutil.rmtree(destination)

    destination.mkdir(parents=True, exist_ok=True)
    copied = copy_tree(source, destination)
    print(f"árbol 700 copiado: {copied} ficheros")

    overlay = copy_overlay_sources(destination)
    print(f"overlay T5-B5 aplicado: {len(overlay)} ficheros")

    medulla = install_medulla(destination)
    print(f"médula 701 instalada (blob canónico): {len(medulla)} ficheros")

    patch_manifest(destination)
    patch_gradle(destination)
    patch_monitor(destination)
    patch_service(destination)
    patch_status(destination)
    print("parches T5-B1 aplicados: 5")

    changed = {}
    for relative in (MANIFEST, GRADLE, MONITOR, SERVICE, STATUS):
        changed[relative] = sha256_file(destination / relative)
    for relative in overlay:
        changed[relative] = sha256_file(destination / relative)

    receipt = {
        "schema": "ape.unified.agent-service.source/1",
        "repairs": ["T5-B1", "T5-B5"],
        "findings": {
            "T5-B1": "AgentService (unico llamador de la medula) y BootReceiver sin declarar; "
                     "RECEIVE_BOOT_COMPLETED ausente; sin disparador declarado el daemon nunca arranca",
            "T5-B5": "PlaybackGuard.facts() metia at_unix en los hechos: facts_digest y digest del "
                     "advice local cambiaban cada segundo y rompian 'facts sin reloj'",
        },
        "fixes": {
            "T5-B1": ["<service com.ape.crystalagent.AgentService exported=false dataSync>",
                      "<receiver com.ape.crystalagent.BootReceiver BOOT_COMPLETED+QUICKBOOT>",
                      "<uses-permission RECEIVE_BOOT_COMPLETED>",
                      "OttCompanionMonitor.onListenerConnected -> AgentService.ensureRunning",
                      "AgentService.start registra el fallo (E) y lo declara en AraStatus"],
            "T5-B5": ["PlaybackGuard.facts() sin at_unix y sin parametro nowUnix",
                      "PlaybackGuardRunner pasa el reloj al advice, no a los hechos",
                      "PlaybackGuardTest.factsHaveNoClockSoTheDigestIsStable (regresion)"],
        },
        "base_version_code": BASE_VERSION_CODE,
        "base_version_name": BASE_VERSION_NAME,
        "candidate_version_code": TARGET_VERSION_CODE,
        "candidate_version_name": TARGET_VERSION_NAME,
        "changed_files": changed,
        "medulla": medulla,
        "medulla_asset_sha256": medulla.get("app/src/main/assets/quality-master.json"),
        "declared_components": {
            "service": "com.ape.crystalagent.AgentService (exported=false, foregroundServiceType=dataSync, stopWithTask=false)",
            "receiver": "com.ape.crystalagent.BootReceiver (exported=true, BOOT_COMPLETED + QUICKBOOT_POWERON)",
            "permissions_added": ["android.permission.RECEIVE_BOOT_COMPLETED"],
        },
        "start_triggers": [
            "BootReceiver.onReceive (BOOT_COMPLETED / QUICKBOOT_POWERON)",
            "OttCompanionMonitor.onListenerConnected (listener ya declarado, reenganchado por el sistema)",
            "AgentService.onStartCommand -> CaptureWatchdogService (no declarado; documentado)",
            "UI: MainActivity / OttCompanionActivity no abren el daemon (no se toca la UI)",
        ],
        "no_apk_committed": True,
        "installed": False,
    }
    out = HERE / "agent-service-source-receipt.json"
    out.write_text(json.dumps(receipt, indent=1, sort_keys=True, ensure_ascii=False) + "\n",
                   encoding="utf-8", newline="\n")
    print(f"recibo: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
