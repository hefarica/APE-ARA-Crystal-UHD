#!/usr/bin/env python3
"""Gate [11] de la proyeccion OTT — invariante completo en una sola fuente.

El gate [11] historico (`gate_ape_crystal_flow.sh:171-193`) contaba canales, tags
`#EXTSHIMOTT` y APE del cuerpo, pero (medido en r1/t22):

  - apuntaba a un nombre con epoch (`APE_LISTA_1794100720046_...`) que el pipeline
    dejo de producir (`ape-list-light.sh:83` escribe `ape_jit_latest_CABLEADA_LIGHT.m3u8`),
    asi que hacia `skip` y no protegia nada (r1-C2); y
  - no miraba las 4 cabeceras que `ape-list-light.service` inyecta via
    `ape-light-sync-image-module.sh` (GOVERNANCE, ENGINE, LAB-METADATA,
    PROFILE-TEMPLATE): la proyeccion servida hoy tiene **0** (r1-B4/C3).

Este modulo es ese chequeo unico, con tests (`tests/test-projection-gate.py`).
Lo usan el gate legacy (via `vps/projection/patches/0001-gate-11-projection.patch`)
y el post-paso `vps/projection/ape-light-post.sh`. No escribe nada: solo lee.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import re
import sys
import time

SCHEMA = "ape.projection.gate/1"
SUFFIX = "_CABLEADA_LIGHT.m3u8"
DEFAULT_DIRS = ("/var/www/lists", "/var/www/html/lists")  # html/lists -> lists (symlink)
DEFAULT_MAX_AGE_S = 6 * 3600

HEADER_TAGS = {
    "governance": "#EXT-X-APE-GOVERNANCE:",
    "engine": "#EXT-X-APE-ENGINE:",
    "lab_metadata": "#EXT-X-APE-LAB-METADATA:",
    "profile_template": "#EXT-X-APE-PROFILE-TEMPLATE:",
}
OBSERVED_TAGS = {"profile_index": "#EXT-X-APE-PROFILE-INDEX:"}


def candidate_files(directory) -> list:
    try:
        rows = [p for p in pathlib.Path(directory).iterdir()
                if p.name.endswith(SUFFIX) and p.is_file() and not p.is_symlink()]
    except OSError:
        return []
    try:
        return sorted(rows, key=lambda p: (p.stat().st_mtime_ns, p.name), reverse=True)
    except OSError:
        return []


def resolve(directory=None, explicit=None):
    """Devuelve la proyeccion actual: explicita > $APE_LIGHT_FILE > mas reciente."""
    if explicit:
        return pathlib.Path(explicit)
    env = os.environ.get("APE_LIGHT_FILE", "")
    if env:
        return pathlib.Path(env)
    for folder in ([directory] if directory else DEFAULT_DIRS):
        rows = candidate_files(folder)
        if rows:
            return rows[0]
    return None


def measure(path) -> dict:
    """Un solo pase: cuenta tags, cabeceras, APE del cuerpo y hashea el fichero."""
    raw = pathlib.Path(path).read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    channels = shimott = ape_body = 0
    headers = {name: 0 for name in HEADER_TAGS}
    observed = {name: 0 for name in OBSERVED_TAGS}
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
                for name, tag in OBSERVED_TAGS.items():
                    if line.startswith(tag.encode()):
                        observed[name] += 1
                        break
    stat = pathlib.Path(path).stat()
    stamp = pathlib.Path(str(path) + ".stamp")
    return {
        "file": str(path),
        "size": len(raw),
        "mtime_unix": int(stat.st_mtime),
        "sha256": digest,
        "channels": channels,
        "shimott": shimott,
        "ape_body": ape_body,
        "headers": headers,
        "observed": observed,
        "stamp": {"path": str(stamp), "exists": stamp.is_file(),
                  "size": stamp.stat().st_size if stamp.is_file() else 0,
                  "mtime_unix": int(stamp.stat().st_mtime) if stamp.is_file() else None},
    }


def evaluate(m: dict, *, now=None, max_age_s: int = DEFAULT_MAX_AGE_S,
             require_stamp: bool = True) -> dict:
    now = int(time.time() if now is None else now)
    age = max(0, now - int(m["mtime_unix"]))
    checks = []

    def check(name, ok, detail):
        checks.append({"name": name, "status": "PASS" if ok else "FAIL", "detail": detail})
        return ok

    ok = True
    ok &= check("canales", m["channels"] > 0, f"{m['channels']} #EXTINF")
    ok &= check("tag-por-canal", m["shimott"] == m["channels"],
                f"{m['shimott']} #EXTSHIMOTT / {m['channels']} canales")
    ok &= check("ape-cuerpo", m["ape_body"] == 0, f"{m['ape_body']} APE tras el primer #EXTINF")
    ok &= check("governance", m["headers"]["governance"] == 1,
                f"{m['headers']['governance']} #EXT-X-APE-GOVERNANCE")
    ok &= check("engine", m["headers"]["engine"] == 1, f"{m['headers']['engine']} #EXT-X-APE-ENGINE")
    ok &= check("lab-metadata", m["headers"]["lab_metadata"] >= 1,
                f"{m['headers']['lab_metadata']} #EXT-X-APE-LAB-METADATA")
    ok &= check("profile-template", m["headers"]["profile_template"] >= 1,
                f"{m['headers']['profile_template']} #EXT-X-APE-PROFILE-TEMPLATE")
    if require_stamp:
        # El .stamp lo escribe el productor (ape-list-light.sh) con el tamano+mtime del
        # ORIGEN. No hay invariante de orden: el inyector reescribe la proyeccion
        # DESPUES del sello, asi que mtime(fichero) > mtime(stamp) es normal. Lo que se
        # exige es que exista y no este vacio (prueba de que el productor corrio).
        stamp = m["stamp"]
        ok &= check("stamp", bool(stamp["exists"]) and stamp["size"] > 0,
                    f"{'existe' if stamp['exists'] else 'ausente'} "
                    f"{stamp['size']}B (stamp={stamp['mtime_unix']}, fichero={m['mtime_unix']})")
    ok &= check("frescura", age <= max_age_s, f"{age}s (max {max_age_s}s)")
    status = "PASS" if ok else "FAIL"
    summary = (f"{m['size']}B · {m['channels']} canales · {m['shimott']} tags · "
               f"{m['ape_body']} APE · gov={m['headers']['governance']} "
               f"eng={m['headers']['engine']} lab={m['headers']['lab_metadata']} "
               f"tpl={m['headers']['profile_template']} · {age}s")
    return {"schema": SCHEMA, "file": m["file"], "size": m["size"],
            "mtime_unix": m["mtime_unix"], "sha256": m["sha256"],
            "channels": m["channels"], "shimott": m["shimott"], "ape_body": m["ape_body"],
            "headers": m["headers"], "observed": m["observed"], "stamp": m["stamp"],
            "age_s": age, "max_age_s": max_age_s, "status": status,
            "summary": summary, "checks": checks}


def nodata(reason: str, *, searched=None) -> dict:
    return {"schema": SCHEMA, "file": None, "status": "N/D", "reason": reason,
            "searched": [str(p) for p in (searched or [])], "checks": [],
            "summary": f"N/D: {reason}"}


def run(*, file=None, directory=None, now=None, max_age_s=DEFAULT_MAX_AGE_S,
        require_stamp=True) -> dict:
    path = resolve(directory, file)
    if path is None:
        return nodata("no hay proyeccion *_CABLEADA_LIGHT.m3u8",
                      searched=[directory] if directory else DEFAULT_DIRS)
    if not path.is_file():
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
    parser.add_argument("--file", default=None, help="proyeccion explicita")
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

