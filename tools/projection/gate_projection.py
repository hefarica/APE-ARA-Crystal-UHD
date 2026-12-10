#!/usr/bin/env python3
"""Gate [11] de la proyeccion OTT — invariante completo POR TIPO DE ARTEFACTO.

Historia medida (r1/t22, r2, t31):
  - El gate [11] historico apuntaba a un nombre con epoch que el pipeline dejo de
    producir, hacia `skip` y no miraba cabeceras (r1-C2/B4).
  - r2 lo amplio a las 4 cabeceras, pero exigio `PROFILE-TEMPLATE >= 1` a TODO
    artefacto. t31 midio que el productor de plantillas
    (`ape-profile-project.js`) **no verifica** sobre la LIGHT de ninguno de los dos
    pipelines (`reconstruccion_no_coincide`, exit 5): exigir tpl a la LIGHT es
    pedir un artefacto que hoy no existe verificado (seria metadata inventada).

Contrato por tipo:
  - LIGHT (`*_CABLEADA_LIGHT.m3u8`, la que sirve `/lists/`): 1 tag/canal, 0 APE en
    el cuerpo, GOVERNANCE==1, ENGINE==1, LAB-METADATA>=1, `.stamp` y frescura.
    `PROFILE-TEMPLATE` = **N/D declarado** (no aplica; el proyector no verifica).
    Un SKIP no hace fallar.
  - PLACEHOLDER (`*_PLACEHOLDER*.m3u8` o el destino de `streamlink.m3u8`): todo lo
    anterior **mas** `PROFILE-TEMPLATE >= 1` y `PROFILE-INDEX == 1` (es el artefacto
    que produce y verifica `list-publish.php`).

Resolucion: explicita > `APE_SERVED_FILE`/`APE_LIGHT_FILE` > `streamlink.m3u8` >
`ape_jit_latest_CABLEADA_LIGHT.m3u8` > la `*_CABLEADA_LIGHT.m3u8` mas reciente.
(El orden "mas reciente" fue el bug de t31: eligio una copia que no era la URL servida.)

Solo lee. Lo usan el gate legacy (via parche), el post-paso y el envoltorio A0.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import sys
import time

SCHEMA = "ape.projection.gate/1"
SUFFIX = "_CABLEADA_LIGHT.m3u8"
PLACEHOLDER_TOKEN = "_PLACEHOLDER"
STREAM_LINK = "streamlink.m3u8"
DEFAULT_DIRS = ("/var/www/lists", "/var/www/html/lists")  # html/lists -> lists (symlink)
SERVED_NAME = "ape_jit_latest_CABLEADA_LIGHT.m3u8"
DEFAULT_MAX_AGE_S = 6 * 3600

HEADER_TAGS = {
    "governance": "#EXT-X-APE-GOVERNANCE:",
    "engine": "#EXT-X-APE-ENGINE:",
    "lab_metadata": "#EXT-X-APE-LAB-METADATA:",
    "profile_template": "#EXT-X-APE-PROFILE-TEMPLATE:",
}
INDEX_TAG = "#EXT-X-APE-PROFILE-INDEX:"

LIGHT, PLACEHOLDER, UNKNOWN = "LIGHT", "PLACEHOLDER", "UNKNOWN"


def artifact_kind(path) -> str:
    """Tipo de artefacto por nombre (o por el destino si es el enlace servido)."""
    name = pathlib.Path(path).name
    if name == STREAM_LINK:
        try:
            name = pathlib.Path(path).resolve().name
        except OSError:
            pass
    if PLACEHOLDER_TOKEN in name:
        return PLACEHOLDER
    if name.endswith(SUFFIX):
        return LIGHT
    return UNKNOWN


def candidate_files(directory) -> list:
    try:
        rows = [p for p in pathlib.Path(directory).iterdir()
                if p.name.endswith(SUFFIX) and p.is_file()]
    except OSError:
        return []
    try:
        return sorted(rows, key=lambda p: (p.stat().st_mtime_ns, p.name), reverse=True)
    except OSError:
        return []


def served_candidates(directory=None) -> list:
    """Orden de PRODUCCION (no "el mas nuevo"), que fue el bug de t31."""
    dirs = [directory] if directory else DEFAULT_DIRS
    return [pathlib.Path(folder) / name
            for folder in dirs for name in (STREAM_LINK, SERVED_NAME)]


def resolve(directory=None, explicit=None):
    """Explicita > env > streamlink > LIGHT servida estable > mas reciente."""
    if explicit:
        return pathlib.Path(explicit)
    env = os.environ.get("APE_SERVED_FILE") or os.environ.get("APE_LIGHT_FILE", "")
    if env:
        return pathlib.Path(env)
    for candidate in served_candidates(directory):
        if candidate.exists():
            return candidate
    for folder in ([directory] if directory else DEFAULT_DIRS):
        rows = candidate_files(folder)
        if rows:
            return rows[0]
    return None


def measure(path) -> dict:
    """Un solo pase: cuenta tags, cabeceras, APE del cuerpo y hashea el fichero."""
    path = pathlib.Path(path)
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    channels = shimott = ape_body = index = 0
    headers = {name: 0 for name in HEADER_TAGS}
    seen_body = False
    for line in raw.splitlines():
        if line.startswith(b"#EXTINF"):
            channels += 1
            seen_body = True
            continue
        if line.startswith(b"#EXTSHIMOTT:"):
            shimott += 1
            continue
        if line.startswith(b"#EXT-X-APE-"):
            if seen_body:
                ape_body += 1
                continue
            for name, tag in HEADER_TAGS.items():
                if line.startswith(tag.encode()):
                    headers[name] += 1
                    break
            else:
                if line.startswith(INDEX_TAG.encode()):
                    index += 1
    stat = path.stat()
    stamp = pathlib.Path(str(path) + ".stamp")
    return {
        "file": str(path),
        "resolved": str(path.resolve()) if path.is_symlink() else str(path),
        "kind": artifact_kind(path),
        "size": len(raw),
        "mtime_unix": int(stat.st_mtime),
        "sha256": digest,
        "channels": channels,
        "shimott": shimott,
        "ape_body": ape_body,
        "headers": headers,
        "index": index,
        "stamp": {"path": str(stamp), "exists": stamp.is_file(),
                  "size": stamp.stat().st_size if stamp.is_file() else 0,
                  "mtime_unix": int(stamp.stat().st_mtime) if stamp.is_file() else None},
    }


def evaluate(m: dict, *, now=None, max_age_s: int = DEFAULT_MAX_AGE_S,
             require_stamp: bool = True) -> dict:
    now = int(time.time() if now is None else now)
    age = max(0, now - int(m["mtime_unix"]))
    kind = m["kind"]
    checks = []

    def check(name, ok, detail, status=None):
        state = status if status else ("PASS" if ok else "FAIL")
        checks.append({"name": name, "status": state, "detail": detail})
        return state != "FAIL"

    ok = True
    ok &= check("canales", m["channels"] > 0, f"{m['channels']} #EXTINF")
    ok &= check("tag-por-canal", m["shimott"] == m["channels"],
                f"{m['shimott']} #EXTSHIMOTT / {m['channels']} canales")
    ok &= check("ape-cuerpo", m["ape_body"] == 0, f"{m['ape_body']} APE tras el primer #EXTINF")
    ok &= check("governance", m["headers"]["governance"] == 1,
                f"{m['headers']['governance']} #EXT-X-APE-GOVERNANCE")
    ok &= check("engine", m["headers"]["engine"] == 1,
                f"{m['headers']['engine']} #EXT-X-APE-ENGINE")
    ok &= check("lab-metadata", m["headers"]["lab_metadata"] >= 1,
                f"{m['headers']['lab_metadata']} #EXT-X-APE-LAB-METADATA")
    if kind == PLACEHOLDER:
        ok &= check("profile-template", m["headers"]["profile_template"] >= 1,
                    f"{m['headers']['profile_template']} #EXT-X-APE-PROFILE-TEMPLATE (placeholder)")
        ok &= check("profile-index", m["index"] == 1,
                    f"{m['index']} #EXT-X-APE-PROFILE-INDEX (placeholder)")
    elif kind == LIGHT:
        check("profile-template", True,
              "N/D: no aplica a la LIGHT; el proyector verifica su flujo canonico (t32) pero "
              "la LIGHT de pipeline 1 no es proyeccion pura de su origen (1 linea/canal) "
              "- ver t32-dictum.json; el 4/4 es por PLACEHOLDER",
              status="SKIP")
        check("profile-index", True, "N/D: no aplica a la LIGHT", status="SKIP")
    else:
        check("profile-template", True, "N/D: artefacto de tipo desconocido", status="SKIP")
    if require_stamp:
        stamp = m["stamp"]
        ok &= check("stamp", bool(stamp["exists"]) and stamp["size"] > 0,
                    f"{'existe' if stamp['exists'] else 'ausente'} "
                    f"{stamp['size']}B (stamp={stamp['mtime_unix']}, fichero={m['mtime_unix']})")
    ok &= check("frescura", age <= max_age_s, f"{age}s (max {max_age_s}s)")
    status = "PASS" if ok else "FAIL"
    summary = (f"[{kind}] {m['size']}B · {m['channels']} canales · {m['shimott']} tags · "
               f"{m['ape_body']} APE · gov={m['headers']['governance']} "
               f"eng={m['headers']['engine']} lab={m['headers']['lab_metadata']} "
               f"tpl={m['headers']['profile_template']}"
               f"{'(N/D)' if kind != PLACEHOLDER else ''} · {age}s")
    return {"schema": SCHEMA, "file": m["file"], "resolved": m["resolved"], "kind": kind,
            "size": m["size"], "mtime_unix": m["mtime_unix"], "sha256": m["sha256"],
            "channels": m["channels"], "shimott": m["shimott"], "ape_body": m["ape_body"],
            "headers": m["headers"], "index": m["index"], "stamp": m["stamp"],
            "age_s": age, "max_age_s": max_age_s, "status": status,
            "summary": summary, "checks": checks}


def nodata(reason: str, *, searched=None) -> dict:
    return {"schema": SCHEMA, "file": None, "kind": UNKNOWN, "status": "N/D",
            "reason": reason, "searched": [str(p) for p in (searched or [])],
            "checks": [], "summary": f"N/D: {reason}"}


def run(*, file=None, directory=None, now=None, max_age_s=DEFAULT_MAX_AGE_S,
        require_stamp=True) -> dict:
    path = resolve(directory, file)
    if path is None:
        return nodata("no hay artefacto servido ni *_CABLEADA_LIGHT.m3u8",
                      searched=[directory] if directory else DEFAULT_DIRS)
    if not path.exists():
        return nodata(f"no existe {path}", searched=[path.parent])
    try:
        return evaluate(measure(path), now=now, max_age_s=max_age_s,
                        require_stamp=require_stamp)
    except OSError as exc:
        return nodata(f"ilegible: {type(exc).__name__}", searched=[path.parent])


def exit_code(result: dict) -> int:
    return {"PASS": 0, "FAIL": 1}.get(result["status"], 2)


def main(argv=None) -> int:
    try:  # salida determinista en cualquier host: el JSON lo consume el gate bash
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, OSError):  # pragma: no cover - platform dependent
        pass
    parser = argparse.ArgumentParser(description="Gate [11] de la proyeccion OTT")
    parser.add_argument("--file", default=None, help="artefacto explicito")
    parser.add_argument("--dir", default=None, help="directorio de proyecciones")
    parser.add_argument("--max-age-s", type=int, default=DEFAULT_MAX_AGE_S)
    parser.add_argument("--allow-missing-stamp", action="store_true")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args(argv)
    result = run(file=args.file, directory=args.dir, max_age_s=args.max_age_s,
                 require_stamp=not args.allow_missing_stamp)
    payload = dict(result, exit=exit_code(result))
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    elif not args.quiet:
        for item in result["checks"]:
            print(f"  {item['name']:<16} {item['status']:<4} {item['detail']}")
        print(f"[gate-proyeccion] {result['status']} {result['summary']}")
    return payload["exit"]


if __name__ == "__main__":
    raise SystemExit(main())
