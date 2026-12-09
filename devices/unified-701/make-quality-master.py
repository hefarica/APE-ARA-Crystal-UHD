#!/usr/bin/env python3
"""Generate the compact quality master asset for APE Unified 700.

The asset is the *medulla* the APK carries: the 12 profiles / 84 stages / 60
raster cells / 13 norms of the integrated master (LAB v9.4.2), the slot ladder
of the real wrapper, the deterministic buffer floor of the APE-Fusion master,
the codec cascade and the fallback rule, and the closed lever catalog the
deterministic brain may emit (app-level only).

Nothing is invented here: every value is read from a file that already exists
in the repository (the SSOT) and the provenance of each file goes into
`sources[].sha256`. Prose objectives, approvals and raster text of the original
sheets are not carried: they describe a verification a phone cannot perform.
The compact asset is deterministic: same inputs -> same bytes -> same digest.

Usage:
    python devices/unified-700/make-quality-master.py --out <path>
    python devices/unified-700/make-quality-master.py --check <path>

`--check` regenerates in memory and fails when the file on disk differs.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
SERVER = REPO / "server"

LAB = SERVER / "LAB-Maestro-v9.4.2.json"
FUSION = SERVER / "APE-Fusion-Premium-OTT-API.json"
CHANNEL_MASTER = SERVER / "channel_master.py"
QUALITY_BRAIN = SERVER / "quality_brain.py"
BRAIN_ADVICE = SERVER / "brain_advice.py"

SCHEMA = "ape.quality.master/1"
VERSION = "9.4.2-unified-700"
ASSET_NAME = "quality-master.json"

PROFILE_ORDER = ("P0", "P1", "P2", "P3", "P4", "P5",
                 "P0.5", "P1.5", "P2.5", "P3.5", "P4.5", "P5.5")

# Deterministic rule table of the wrapper (server/channel_master.py:60-72).
# Copied literally so the compact asset is self-contained for the APK and the
# repository constant stays the single source: `--check` fails if they diverge.
SLOT_RULES = [
    [r"\b(8K|4320)\b", "P0", "8K"],
    [r"\b(4K|UHD|2160)\b", "P1", "4K"],
    [r"\b(FHD|1080)\b", "P3", "FHD"],
    [r"\b(HD|720)\b", "P4", "HD"],
    [r"\b(SD|480|360|240)\b", "P5", "SD"],
]
PREMIUM_TOKENS = ["DAZN", "ESPN", "SKY", "HBO", "UFC", "NBA", "F1", "DISNEY", "NETFLIX"]
ESCALATION = {"P5": "P4", "P4": "P3", "P3": "P2", "P2": "P1", "P1": "P0", "P0": "P0"}
HEIGHT_SLOT = [[4320, "P0", "8K"], [2160, "P1", "4K"], [1080, "P3", "FHD"],
               [720, "P4", "HD"], [1, "P5", "SD"]]
LADDER = [[854, 480], [1280, 720], [1920, 1080], [2560, 1440],
          [3840, 2160], [5760, 3240], [7680, 4320]]
CANVAS_NOMINAL = [["8K", "7680x4320"], ["6K", "5760x3240"], ["4K", "3840x2160"],
                  ["1440p", "2560x1440"], ["1080p", "1920x1080"]]
PLAYER_CAP = {"ott": [3840, 2160], "generic": [7680, 4320]}
CODEC_RANK = {"hevc": 0, "h265": 0, "hvc1": 0, "hev1": 0, "dvh1": 0, "dvhe": 0,
              "av1": 1, "av01": 1, "h264": 2, "avc1": 2, "avc3": 2}

# The 21 measured VPP keys the brain must never publish (ape_mesh.php:518-541).
SYSTEM_PATTERNS = ["pq_*", "ai_*", "aipq_*", "aisr_*", "com.amazon.tv.*",
                   "match_content_frame_rate", "hdr_conversion_mode"]

# App-level lever -> existing APK component. This is the map the 700 build
# proves in `QualityMasterTest`: every brain key has a declared consumer and no
# key reaches Settings.System/Secure/Global.
#
# `wired` distingue lo que la 700 YA mueve en el dispositivo (`live`) de lo que
# solo se declara y expone en el panel (`declared`). Declarar una entrega que no
# existe sería exactamente lo que este proyecto prohíbe.
LEVER_MAP = {
    "profile_id": {"component": "com.ape.crystalagent.PrismaProfile", "lever": "profile_slot",
                   "surface": "app", "system_settings": False, "wired": "live"},
    "buffer_target_ms": {"component": "com.ape.crystalagent.PlaybackPolicy", "lever": "buffer_min_s",
                         "surface": "app", "system_settings": False, "wired": "live"},
    "guard_enabled": {"component": "com.ape.crystalagent.quality.PlaybackGuard", "lever": "watchdog_enabled",
                      "surface": "app", "system_settings": False, "wired": "live"},
    "retry_attempts": {"component": "com.ape.fluid.core.PlaybackGuard", "lever": "Config.maxRecoveryAttempts",
                       "surface": "app", "system_settings": False, "wired": "declared"},
    "retry_backoff_ms": {"component": "com.ape.fluid.core.PlaybackGuard", "lever": "Config.baseBackoffMs",
                         "surface": "app", "system_settings": False, "wired": "declared"},
    "zap_max_attempts": {"component": "com.ape.crystalagent.quality.PlaybackGuard", "lever": "recovery_budget",
                         "surface": "app", "system_settings": False, "wired": "live"},
    "zap_window_s": {"component": "com.ape.crystalagent.quality.PlaybackGuard", "lever": "recovery_window_s",
                     "surface": "app", "system_settings": False, "wired": "live"},
    "osd_state": {"component": "com.ape.crystalagent.OttOsdStatus", "lever": "osd_state",
                  "surface": "app", "system_settings": False, "wired": "declared"},
    "player_hint": {"component": "com.ape.crystalagent.PlayerHub", "lever": "player_hint",
                    "surface": "app", "system_settings": False, "wired": "declared"},
}

STAGE_KEEP = ("stage", "role", "filter")


def sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def canonical(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")


def blob_sha256(path: Path) -> str:
    """SHA-256 del blob canónico (finales de línea normalizados a LF).

    POR QUÉ: el asset del 700 se generó con `server/LAB-Maestro-v9.4.2.json` en
    CRLF (114.209 B) mientras el blob de Git es LF (112.033 B, 5adabf58…), así que
    `--check` no era reproducible desde un checkout limpio (hallazgo t30). El hash
    de procedencia se calcula ahora sobre los bytes normalizados, que son
    exactamente el blob del repositorio, independientemente del EOL del checkout.
    """
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    return hashlib.sha256(raw).hexdigest()


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


_TYPES = {"str": str, "int": int, "bool": bool, "float": float}


def _literal(node):
    """Evaluate one literal assignment node without executing the module.

    `SETTINGS_ALLOWLIST` names the builtin types (`(str, r"...")`), so the type
    names are resolved explicitly and everything else stays inside the AST
    literal subset. Nothing else in the module is evaluated.
    """
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name):
        if node.id in _TYPES:
            return _TYPES[node.id]
        raise SystemExit(f"nombre no permitido en una tabla literal: {node.id}")
    if isinstance(node, ast.Tuple):
        return tuple(_literal(item) for item in node.elts)
    if isinstance(node, ast.List):
        return [_literal(item) for item in node.elts]
    if isinstance(node, ast.Dict):
        return {_literal(k): _literal(v) for k, v in zip(node.keys, node.values)}
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        value = _literal(node.operand)
        if isinstance(value, (int, float)):
            return -value
    raise SystemExit(f"expresión no literal en una tabla: {type(node).__name__}")


def literal_tables(path: Path, names) -> dict:
    """Read module-level literal tables without importing or executing the module.

    Importing would run module-level code (group lookups, regex compilation) and
    the generator only needs the literal tables; `_literal` on the parsed
    assignment keeps this side-effect free and runnable on Windows.
    """
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found = {}
    for node in tree.body:
        if not isinstance(node, ast.Assign) or len(node.targets) != 1:
            continue
        target = node.targets[0]
        if not isinstance(target, ast.Name) or target.id not in names:
            continue
        found[target.id] = _literal(node.value)
    missing = [name for name in names if name not in found]
    if missing:
        raise SystemExit(f"{path.name}: faltan tablas {missing}")
    return found


def slot_from_channel_master() -> dict:
    """Parse the wrapper tables from channel_master.py and compare with ours."""
    ns = literal_tables(
        CHANNEL_MASTER,
        ("PROFILE_RULES", "PREMIUM_TOKENS", "ESCALATION", "HEIGHT_SLOT",
         "LADDER", "PLAYER_CAP", "CODEC_RANK", "CANVAS_NOMINAL"))
    rules = [[pattern, profile, label] for pattern, profile, label in ns["PROFILE_RULES"]]
    if rules != SLOT_RULES:
        raise SystemExit("la tabla de slots del APK no coincide con channel_master.py")
    if list(ns["PREMIUM_TOKENS"]) != PREMIUM_TOKENS:
        raise SystemExit("los tokens premium no coinciden con channel_master.py")
    if dict(ns["ESCALATION"]) != ESCALATION:
        raise SystemExit("la escalada premium no coincide con channel_master.py")
    if [[int(a), b, c] for a, b, c in ns["HEIGHT_SLOT"]] != HEIGHT_SLOT:
        raise SystemExit("la tabla por altura no coincide con channel_master.py")
    if [[int(w), int(h)] for w, h in ns["LADDER"]] != LADDER:
        raise SystemExit("la escalera no coincide con channel_master.py")
    if {k: [int(v[0]), int(v[1])] for k, v in ns["PLAYER_CAP"].items()} != PLAYER_CAP:
        raise SystemExit("el cap del reproductor no coincide con channel_master.py")
    if dict(ns["CODEC_RANK"]) != CODEC_RANK:
        raise SystemExit("el ranking de codecs no coincide con channel_master.py")
    if [[str(a), str(b)] for a, b in ns["CANVAS_NOMINAL"]] != CANVAS_NOMINAL:
        raise SystemExit("el canvas nominal no coincide con channel_master.py")
    return ns


def levers_from_brain() -> dict:
    """Read the closed lever catalog from quality_brain.py / brain_advice.py."""
    tables = literal_tables(QUALITY_BRAIN, ("SETTINGS_ALLOWLIST", "DECISIONS"))
    allowlist = {}
    for key, spec in tables["SETTINGS_ALLOWLIST"].items():
        kind, bound = spec
        if kind is str:
            allowlist[key] = {"type": "string", "regex": bound}
        elif kind is int:
            allowlist[key] = {"type": "int", "min": int(bound[0]), "max": int(bound[1])}
        elif kind is bool:
            allowlist[key] = {"type": "bool"}
        else:
            raise SystemExit(f"quality_brain.py: especificación no reconocida para {key}")
    decisions = [str(name) for name in tables["DECISIONS"]]
    ba = BRAIN_ADVICE.read_text(encoding="utf-8")
    if not re.search(r"^SYSTEM_KEY = re\.compile\(", ba, re.M):
        raise SystemExit("brain_advice.py: SYSTEM_KEY no encontrada")
    if set(allowlist) != set(LEVER_MAP):
        raise SystemExit(
            "el mapa de perillas del APK no cubre el catálogo del cerebro: "
            f"faltan={sorted(set(allowlist) - set(LEVER_MAP))} "
            f"sobran={sorted(set(LEVER_MAP) - set(allowlist))}")
    return {"allowlist": allowlist, "decisions": decisions}


def build() -> dict:
    lab = read_json(LAB)
    fusion = read_json(FUSION)
    slot_from_channel_master()
    levers = levers_from_brain()

    if lab.get("counts", {}).get("profiles") != 12:
        raise SystemExit("LAB: se esperaban 12 perfiles")
    if lab.get("counts", {}).get("stages") != 84:
        raise SystemExit("LAB: se esperaban 84 etapas")
    if lab.get("counts", {}).get("canvas_cells") != 60:
        raise SystemExit("LAB: se esperaban 60 celdas")
    if lab.get("counts", {}).get("norms") != 13:
        raise SystemExit("LAB: se esperaban 13 normas")

    validation = {row["profile"]: row for row in lab["validation_12p"]}
    tracks = {}
    for pid in PROFILE_ORDER:
        row = fusion["profiles"].get(pid)
        if not row:
            raise SystemExit(f"APE-Fusion: falta el perfil {pid}")
        settings = row.get("settings") or {}
        res = str(settings.get("resolution") or validation[pid].get("dnr") or "")
        match = re.fullmatch(r"(\d+)x(\d+)", res)
        if not match:
            raise SystemExit(f"APE-Fusion: resolution inválida en {pid}: {res!r}")
        policy = (row.get("buffer_policy") or {}).get("effective") or {}
        tracks[pid] = {
            "width": int(match.group(1)),
            "height": int(match.group(2)),
            "fps": int(settings.get("fps") or 0),
            "floor_ms": int(settings["playerBuffer"]) if isinstance(settings.get("playerBuffer"), int) else None,
            "buffer_s": settings.get("bufferSeconds"),
            "master_floor_pct": settings.get("bufferFloorPct"),
            "target_ms": policy.get("target_ms"),
            "min_ms": policy.get("min_ms"),
            "max_ms": policy.get("max_ms"),
        }
        if tracks[pid]["floor_ms"] is None or tracks[pid]["floor_ms"] <= 0:
            raise SystemExit(f"APE-Fusion: {pid} sin playerBuffer; el piso de buffer no se inventa")
        if not re.fullmatch(r"\d+x\d+", res):
            raise SystemExit(f"APE-Fusion: track inválido en {pid}")
        if validation.get(pid, {}).get("name") is None:
            raise SystemExit(f"LAB: falta la validación de {pid}")

    profiles = []
    for entry in lab["profiles"]:
        pid = entry["id"]
        if pid not in tracks:
            raise SystemExit(f"LAB: perfil {pid} sin fila en APE-Fusion")
        profiles.append({
            "id": pid,
            "name": str(validation[pid]["name"]),
            "class": str(validation[pid]["class"]),
            "track": f"{tracks[pid]['width']}x{tracks[pid]['height']}",
            "fps": tracks[pid]["fps"],
            "threshold": float(str(validation[pid]["quality_threshold"]).split(",")[0]),
            "stages": [{k: str(stage.get(k) or "") for k in STAGE_KEEP} for stage in entry["stages"]],
        })
    profiles.sort(key=lambda p: PROFILE_ORDER.index(p["id"]))
    stages_total = sum(len(p["stages"]) for p in profiles)
    if stages_total != 84:
        raise SystemExit(f"etapas: {stages_total} != 84")

    cascade = []
    for row in (lab.get("integrated") or {}).get("codec_cascade") or []:
        match = re.search(r"(\d+)x(\d+)\s*@\s*([\d.]+)fps", str(row.get("capacity") or ""))
        if not match:
            continue
        cascade.append({
            "tier": int(row["tier"]),
            "level": float(row["level"]),
            "capacity": str(row["capacity"]).strip(),
            "width": int(match.group(1)),
            "height": int(match.group(2)),
            "fps": float(match.group(3)),
        })
    if not cascade:
        raise SystemExit("LAB: cascada de codecs vacía")

    doc = {
        "schema": SCHEMA,
        "version": VERSION,
        "hash_policy": "sha256 sobre bytes LF-normalizados (blob de Git); ver blob_sha256",
        "generated_by": "devices/unified-700/make-quality-master.py",
        "sources": [
            {"path": "server/LAB-Maestro-v9.4.2.json", "sha256": blob_sha256(LAB)},
            {"path": "server/APE-Fusion-Premium-OTT-API.json", "sha256": blob_sha256(FUSION)},
            {"path": "server/channel_master.py", "sha256": blob_sha256(CHANNEL_MASTER)},
            {"path": "server/quality_brain.py", "sha256": blob_sha256(QUALITY_BRAIN)},
            {"path": "server/brain_advice.py", "sha256": blob_sha256(BRAIN_ADVICE)},
        ],
        "counts": {
            "profiles": len(profiles),
            "stages": stages_total,
            "canvas_cells": len(lab.get("canvas_cells") or []),
            "norms": len(lab.get("norms_9_5_1") or []),
            "codec_cascade": len(cascade),
            "levers": len(levers["allowlist"]),
            "decisions": len(levers["decisions"]),
        },
        "profiles": profiles,
        "canvas_cells": [
            {"profile": str(row.get("profile") or ""), "objective": str(row.get("objective") or ""),
             "state": str(row.get("state") or "")}
            for row in (lab.get("canvas_cells") or [])
        ],
        "norms": [
            {"control": str(row.get("control") or ""), "rule": str(row.get("rule") or "")}
            for row in (lab.get("norms_9_5_1") or [])
        ],
        "player": {
            "cap": PLAYER_CAP,
            "canvas_nominal": CANVAS_NOMINAL,
            "ladder": LADDER,
            "never_upscale": True,
            "dot5": "explicit_only",
        },
        # Directiva v1.3 + hallazgo medido A5/t7 (APK OTT 1.7.6.1, estático): el
        # parser de OTT tiene lista blanca de 4 claves EXTVLCOPT y NO conoce
        # `video-filter`; `#KODIPROP` también está cerrado. Por eso las etapas del
        # LAB son PLANTILLA DE REFERENCIA y nunca entrega: el 700 no emite la
        # etiqueta, no la declara aplicada y deja `delivery.filters=not_applied`.
        "delivery": {
            "filters": "not_applied",
            "video_filter_emitted": False,
            "stages_are_reference": True,
            "ott_parser": {
                "exthttp_keys": ["http-origin", "http-referrer", "http-user-agent", "sub-file"],
                "exthttp_other_keys": "ignored",
                "exthttp_video_filter": "ignored",
                "kodiprop": "closed",
                "evidence": "A5/t7 2026-12-09: literal video-filter ausente en las 2.289 entradas del APK y en los 4 DEX",
            },
            "real_filter_path": "vpp_native_phase2 | own_player_omega",
            "vpp_phase": 1,
            "flag": "APE_BRAIN_VPP_WRITE",
            "flag_default": 0,
        },
        "slot": {
            "rules": SLOT_RULES,
            "premium_tokens": PREMIUM_TOKENS,
            "escalation": ESCALATION,
            "height_slot": HEIGHT_SLOT,
            "default": "P3",
            "measured_height_wins": True,
        },
        "buffer": {
            "rule": "floor_ms = master.profiles[slot].settings.playerBuffer; "
                    "RAISE_BUFFER(buffer_target_ms=floor_ms) solo con medicion fresca por debajo del piso",
            "app_floor_pct": 60,
            "app_floor_source": "com.ape.crystalagent.BufferPolicy (contrato I15)",
            "by_profile": {pid: tracks[pid] for pid in PROFILE_ORDER},
        },
        "fallback": {
            "codec_rank": CODEC_RANK,
            "cascade": cascade,
            "hls_chain_unplayable": {"segment_status": "4xx", "ts_status": "2xx",
                                     "decision": "FAILOVER_TS",
                                     "settings": {"retry_attempts": 1, "retry_backoff_ms": 500}},
            "source_4xx": {"attempts_below": 2, "decision": "RETRY_BACKOFF",
                           "backoff_ms_base": 1000, "backoff_formula": "base * 2^attempt",
                           "persistent_decision": "FAILOVER_SOURCE",
                           "persistent_settings": {"retry_attempts": 1, "retry_backoff_ms": 2000}},
            "freeze": {"decision": "RECOVER_ZAP", "reason_code": "FREEZE_DETECTED",
                       "settings": {"guard_enabled": True, "zap_max_attempts": 2, "zap_window_s": 30}},
            "audio_route": {"decision": "HOLD_AUDIO_ROUTE", "osd_state": "AUDIO_ROUTE"},
        },
        "levers": {
            "allowlist": levers["allowlist"],
            "decisions": levers["decisions"],
            "forbidden_system": SYSTEM_PATTERNS,
            "mapping": LEVER_MAP,
            "settings_scope": "app_level",
            "namespace": "ape.brain.app",
        },
        "integrity": {"self_sha256": ""},
    }
    doc["integrity"]["self_sha256"] = sha256_bytes(canonical(doc))
    return doc


def serialize(doc: dict) -> str:
    return json.dumps(doc, indent=1, sort_keys=True, ensure_ascii=False,
                      allow_nan=False) + "\n"


def self_digest_ok(doc: dict) -> bool:
    body = {k: v for k, v in doc.items() if k != "integrity"}
    body["integrity"] = {"self_sha256": ""}
    return doc.get("integrity", {}).get("self_sha256") == sha256_bytes(canonical(body))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", help="write the compact asset here")
    parser.add_argument("--check", help="verify an existing asset regenerates identically")
    args = parser.parse_args(argv)
    if not args.out and not args.check:
        parser.error("--out o --check")
    doc = build()
    text = serialize(doc)
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8", newline="\n")
        print(f"{out} bytes={len(text.encode('utf-8'))} "
              f"self_sha256={doc['integrity']['self_sha256']}")
    if args.check:
        existing = Path(args.check)
        if not existing.is_file():
            print(f"FALTA {existing}", file=sys.stderr)
            return 1
        on_disk = existing.read_text(encoding="utf-8")
        if on_disk != text:
            print(f"DRIFT {existing}: el asset no coincide con sus fuentes", file=sys.stderr)
            return 1
        parsed = json.loads(on_disk)
        if not self_digest_ok(parsed):
            print("DRIFT: self_sha256 no cubre el documento", file=sys.stderr)
            return 1
        print(f"OK {existing} self_sha256={parsed['integrity']['self_sha256']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())


