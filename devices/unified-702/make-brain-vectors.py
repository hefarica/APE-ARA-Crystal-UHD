#!/usr/bin/env python3
"""Generate the golden vectors that pin the APK mirror to the Python brain.

Every vector in the output is produced by the *deployed* server code
(`server/quality_brain.py`, `server/brain_advice.py`, `server/channel_master.py`),
so the JUnit suite compares the Kotlin mirror against the same implementation the
VPS runs. The file is committed next to the overlay and copied into
`app/src/test/resources/quality-vectors.json` by `prepare-quality-spine.py`.

Covered:
  canonical   — canonical JSON bytes and SHA-256 of representative documents
  cases       — facts -> advice -> published receipt -> device digest / dedupe key
  negatives   — receipts that must be refused by the APK consumer
  slot        — <name> <group> + measured height -> profile (wrapper ladder)
  buffer      — profile -> deterministic buffer floor (master playerBuffer)

Usage:
    python devices/unified-700/make-brain-vectors.py --out <path>
    python devices/unified-700/make-brain-vectors.py --check <path>
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
SERVER = REPO / "server"
sys.path.insert(0, str(SERVER))

import brain_advice as ba  # noqa: E402
import channel_master as cm  # noqa: E402
import quality_brain as qb  # noqa: E402

DEVICE = "16dcd7d0d9b046149c7c0391f467f40a"
OTHER_DEVICE = "0123456789abcdef0123456789abcdef"
NOW = 1796849600
SCHEMA = "ape.quality.vectors/1"

MASTER = REPO / "server" / "APE-Fusion-Premium-OTT-API.json"


def sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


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


def base_facts(profile="P3", **over):
    """Facts as the service builds them (quality_brain_service.facts_from)."""
    floor = (json.loads(MASTER.read_text(encoding="utf-8"))["profiles"][profile]
             ["settings"]["playerBuffer"])
    facts = {
        "schema": qb.SCHEMA_FACTS,
        "device_id": DEVICE,
        "playback": "PLAYING",
        "publication": {"state": "PLAYING", "buffer_ms": 12000,
                        "measurement_fresh": True, "age_ms": 400},
        "session": {"package": "studio.scillarium.ottnavigator", "state": "PLAYING",
                    "error": None},
        "probe": {},
        "player": {"path": "ott"},
        "profile": {"id": profile},
        "buffer_floor_ms": floor,
    }
    for key, value in over.items():
        if value is None:
            facts.pop(key, None)
        else:
            facts[key] = value
    return facts


def case(name, facts, *, device=DEVICE):
    advice = qb.advise(facts, now=NOW)
    with tempfile.TemporaryDirectory() as tmp:
        doc = ba.publish(tmp, device, advice, now=NOW)
        receipt = ba.receipt(doc, now=NOW)
    return {
        "name": name,
        "facts": facts,
        "advice": {key: advice[key] for key in
                   ("decision", "reason_code", "settings", "facts_digest", "digest")},
        "receipt": receipt,
    }


def negatives(valid_receipt):
    """Receipts the APK must refuse. Each is derived from the valid one."""
    out = {}

    tampered = json.loads(json.dumps(valid_receipt))
    tampered["settings"] = {"buffer_target_ms": 999999}
    out["settings_tampered"] = {"receipt": tampered,
                                "why": "el digest device-bound ya no cubre settings"}

    tampered2 = json.loads(json.dumps(valid_receipt))
    tampered2["digest"] = "0" * 64
    out["digest_tampered"] = {"receipt": tampered2, "why": "digest recalculado distinto"}

    wrong = json.loads(json.dumps(valid_receipt))
    wrong["device_id"] = OTHER_DEVICE
    out["foreign_device"] = {"receipt": wrong, "why": "device_id != propio"}

    stale = json.loads(json.dumps(valid_receipt))
    stale["expires_at_unix"] = NOW - 1
    out["expired"] = {"receipt": stale, "why": "expires_at_unix en el pasado"}

    unknown = json.loads(json.dumps(valid_receipt))
    # Una versión futura del servidor podría añadir una clave nueva. El recibo sigue
    # siendo íntegro (digest sobre el subconjunto app-level conocido) y el consumidor
    # debe IGNORARLA y declararla, no mapearla a sistema ni tirar el resto (§4.4).
    app_level = {"buffer_target_ms": 12000}
    unknown["settings"] = dict(app_level, system_brightness=5)
    unknown["digest"] = ba.device_advice_digest(DEVICE, {
        "digest": unknown["advice_digest"],
        "decision": unknown["decision"],
        "reason_code": unknown["reason_code"],
        "facts_digest": unknown["facts_digest"],
        "settings": app_level,
    })
    unknown["dedupe"] = dict(unknown.get("dedupe") or {})
    unknown["dedupe"]["key"] = ba.dedupe_key(DEVICE, {
        "decision": unknown["decision"],
        "reason_code": unknown["reason_code"],
        "settings": app_level,
    })
    out["unknown_setting"] = {"receipt": unknown,
                              "why": "clave desconocida: se ignora y se declara"}

    system = json.loads(json.dumps(valid_receipt))
    system["settings"] = {"buffer_target_ms": 12000, "hdr_conversion_mode": "auto"}
    out["system_setting"] = {"receipt": system,
                             "why": "clave de sistema Android/PQ"}

    effect = json.loads(json.dumps(valid_receipt))
    effect["effect"] = dict(effect.get("effect") or {})
    effect["effect"]["system_settings"] = True
    out["effect_claims_system_write"] = {"receipt": effect,
                                         "why": "effect.system_settings debe ser false"}

    scope = json.loads(json.dumps(valid_receipt))
    scope["settings_scope"] = "system"
    out["scope_not_app_level"] = {"receipt": scope, "why": "settings_scope != app_level"}

    schema = json.loads(json.dumps(valid_receipt))
    schema["schema"] = "ape.brain.advice.receipt/2"
    out["wrong_schema"] = {"receipt": schema, "why": "schema no soportado"}

    state = json.loads(json.dumps(valid_receipt))
    state["state"] = "STALE"
    out["not_fresh"] = {"receipt": state, "why": "state != FRESH"}
    return out


def canonical_vectors():
    vectors = []

    def add(name, value):
        vectors.append({"name": name, "value": value,
                        "canonical": qb.canonical(value),
                        "sha256": qb.digest(value)})

    add("plain", {"b": 1, "a": "x"})
    add("nested", {"device_id": DEVICE, "settings": {"buffer_target_ms": 10667},
                   "decision": "RAISE_BUFFER", "reason_code": "BUFFER_BELOW_FLOOR"})
    add("types", {"bool_true": True, "bool_false": False, "int": 0, "string": "P3",
                  "empty": {}, "array": [1, 2, 3]})
    add("escapes", {"quote": 'a"b', "backslash": "a\\b", "newline": "a\nb",
                    "tab": "a\tb", "unicode": "P0 · 8K — Ñ"})
    add("sorted", {"z": 1, "a": 2, "m": 3, "A": 4, "Z": 5})
    return vectors


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out")
    parser.add_argument("--check")
    args = parser.parse_args(argv)
    if not args.out and not args.check:
        parser.error("--out o --check")

    cases = [
        case("steady", base_facts()),
        case("raise_buffer", base_facts(publication={"state": "PLAYING", "buffer_ms": 4000,
                                                     "measurement_fresh": True, "age_ms": 200})),
        case("no_fresh_measurement", base_facts(publication={"state": "PLAYING",
                                                             "buffer_ms": 4000,
                                                             "measurement_fresh": False,
                                                             "age_ms": 30000})),
        # t41/B4: la frescura se envejece con el reloj del servidor. 120 s > TTL 30 s.
        case("stale_measurement", base_facts(publication={"state": "PLAYING",
                                                          "buffer_ms": 12000,
                                                          "measurement_fresh": True,
                                                          "age_ms": 400,
                                                          "updated_at_unix": NOW - 120})),
        # t41/B2: un 5xx se clasifica (TRIAGE) y NO promete recuperación.
        case("upstream_5xx", base_facts(playback="INACTIVE",
                                        probe={"manifest_status": 503})),
        case("freeze", base_facts(player={"path": "ott", "freeze": True})),
        case("audio_route", base_facts(
            playback="ERROR",
            publication={"state": "ERROR", "buffer_ms": 0, "measurement_fresh": True,
                         "age_ms": 100},
            session={"package": "studio.scillarium.ottnavigator", "state": "ERROR",
                     "error": "audio route lost: bluetooth disconnected"})),
        case("failover_ts", base_facts(
            playback="INACTIVE",
            probe={"segment_status": 404, "ts_status": 200})),
        case("retry_backoff_attempt0", base_facts(
            playback="INACTIVE", attempt=0, probe={"segment_status": 403})),
        case("retry_backoff_attempt1", base_facts(
            playback="INACTIVE", attempt=1, probe={"segment_status": 403})),
        case("failover_source", base_facts(
            playback="INACTIVE", attempt=2, probe={"manifest_status": 410})),
        case("triage", base_facts(
            playback="INACTIVE",
            session={"package": "studio.scillarium.ottnavigator", "state": "ERROR",
                     "error": "decoder init failed"})),
        case("unknown_playback", base_facts(playback="WEIRD_STATE")),
        case("inactive_steady", base_facts(
            playback="INACTIVE",
            publication={"state": "STOPPED", "buffer_ms": 0, "measurement_fresh": True,
                         "age_ms": 50})),
    ]

    valid = next(item for item in cases if item["name"] == "raise_buffer")["receipt"]

    slot_cases = []
    for name, group, height in [
        ("UK| TNT SPORTS ULTIMATE 4K", "Sports", None),
        ("ESPN 4K", "", None),
        ("DAZN 2 HD", "", None),
        ("Canal FHD", "Peliculas", None),
        ("Canal HD", "", None),
        ("Canal SD", "", None),
        ("Sin coincidencia", "", None),
        ("Sin coincidencia", "", 2160),
        ("Canal SD", "", 1080),
        ("Canal HD", "", 480),
        ("SKY 8K", "", None),
    ]:
        resolved = cm.resolve_profile(cm.Channel("slot", "master", 0, name, group), height)
        slot_cases.append({"name": name, "group": group, "measured_height": height,
                           "profile": resolved["profile"], "base": resolved["base"],
                           "class": resolved["class"], "premium": resolved["premium"],
                           "escalated": resolved["escalated"],
                           "default": resolved["default"]})

    fusion = json.loads(MASTER.read_text(encoding="utf-8"))["profiles"]
    buffer_table = {pid: int(fusion[pid]["settings"]["playerBuffer"]) for pid in fusion}

    doc = {
        "schema": SCHEMA,
        "hash_policy": "sha256 sobre bytes LF-normalizados (blob de Git); ver blob_sha256",
        "generated_by": "devices/unified-700/make-brain-vectors.py",
        "device_id": DEVICE,
        "other_device_id": OTHER_DEVICE,
        "now_unix": NOW,
        "sources": [
            {"path": "server/quality_brain.py",
             "sha256": blob_sha256(SERVER / "quality_brain.py")},
            {"path": "server/brain_advice.py",
             "sha256": blob_sha256(SERVER / "brain_advice.py")},
            {"path": "server/channel_master.py",
             "sha256": blob_sha256(SERVER / "channel_master.py")},
        ],
        "canonical": canonical_vectors(),
        "cases": cases,
        "negatives": negatives(valid),
        "slot": slot_cases,
        "buffer": buffer_table,
        "allowlist": {key: spec[0].__name__ for key, spec in qb.SETTINGS_ALLOWLIST.items()},
        "decisions": list(qb.DECISIONS),
    }

    text = json.dumps(doc, indent=1, sort_keys=True, ensure_ascii=False) + "\n"
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8", newline="\n")
        print(f"{out} bytes={len(text.encode('utf-8'))} cases={len(cases)} "
              f"negatives={len(doc['negatives'])}")
    if args.check:
        existing = Path(args.check)
        if not existing.is_file():
            print(f"FALTA {existing}", file=sys.stderr)
            return 1
        if existing.read_text(encoding="utf-8") != text:
            print(f"DRIFT {existing}: los vectores no coinciden con el cerebro", file=sys.stderr)
            return 1
        print(f"OK {existing}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

