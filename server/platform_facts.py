#!/usr/bin/env python3
"""APE platform facts — observación de solo lectura de la plataforma del VPS.

El cerebro decide con hechos medidos; hasta ahora solo veía el estado de la sesión
OTT. Este módulo observa, **siempre en solo lectura**, lo que la plataforma está
sirviendo de verdad:

  (a) `resolve.php`                sha256 + tamaño + mtime
  (b) `ape-jit`                    release actual + marca `.reconciled` + alineación
  (c) `ape-pulse-wrap.js`          sha256 + tamaño + mtime
  (d) `/dev/shm/ape_devstate_*`    ts, channel_id, codec_hint (lo que juega de verdad)
  (e) `policy_deltas` + flag       último delta `device-setting` y `APE_4K_BRIDGE_ENABLED`

Frontera (doctrina APE): este fichero no escribe, no reinicia y no edita módulos. No
hay apertura en modo escritura, ni creación de directorios, ni borrado, ni cambios de
permisos, ni ejecución de procesos externos, ni ADB. Solo `stat`, `readlink`, lectura
de bytes y SQLite en solo lectura: primero `mode=ro`; si el sandbox lo impide (medido
con `ProtectSystem=strict`, donde SQLite abre perezoso y el `O_RDWR` recibe `EROFS`),
se usa `ro+immutable` con guardas `writer_active` (sin journal/WAL de escritor) y
`changed_during_read` (tamaño + `mtime_ns` estables), como implementa `policy_reader`.
Los tests lo verifican leyendo este fuente.

Determinismo: **ningún valor de `facts` sale del reloj**. Todo viene de bytes, de
metadatos del fichero o de la base de datos. La frescura (edad de una muestra de
device state, de la última reconciliación, o qué deltas siguen vigentes) se deriva
después con un `now` explícito en `derive_view()`: así los mismos ficheros producen
siempre el mismo `facts_digest` y el cooldown del gobernador LLM no se cae porque un
hecho "tickee" cada 10 s.

Dato que falta = `N/D`: la sección lleva `"status": "N/D"` y un `reason` tipado;
nunca un cero, una cadena vacía ni un valor inventado.

Fuentes medidas en el VPS APE (2026-12-09), todas sustituibles por argumento:
  /var/www/html/resolve.php                resolver desplegado (8.728 B, sha 3369874f…)
  /opt/ape-pulse/ape-pulse-wrap.js         envoltorio M3U8 (1.650 B)
  /opt/ape-jit/current -> releases/<id>    release servida (symlink) o `meta.json`
  /opt/ape-jit/.reconciled                 última reconciliación (JSON)
  /dev/shm/ape_devstate_<ip>.json          log_by_lua de /omega/open (ape_mesh.php:93-99)
  /opt/netshield/data/conviva.db           tabla policy_deltas (ape_mesh.php:298-330)
  /etc/php/8.3/fpm/pool.d/*.conf           env[APE_4K_BRIDGE_ENABLED] (www.conf:509)
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import sqlite3
from pathlib import Path

SCHEMA_PLATFORM = "ape.brain.platform/1"
SCHEMA_PLATFORM_VIEW = "ape.brain.platform.view/1"

OBSERVED = "OBSERVED"
ND = "N/D"

#: Medido en el VPS; `--resolve-php` etc. lo sustituyen (los tests usan fixtures).
DEFAULT_RESOLVE_PHP = "/var/www/html/resolve.php"
DEFAULT_PULSE_WRAP = "/opt/ape-pulse/ape-pulse-wrap.js"
DEFAULT_JIT_ROOT = "/opt/ape-jit"
DEFAULT_DEVSTATE_DIR = "/dev/shm"
DEFAULT_POLICY_DB = "/opt/netshield/data/conviva.db"
DEFAULT_FPM_POOL_DIR = "/etc/php/8.3/fpm/pool.d"
#: `/dev/shm/ape_dev_ip/<nombre>` = `IP:ts` (escrito por el mismo camino de /omega/open).
DEFAULT_DEV_IP_DIR = "/dev/shm/ape_dev_ip"

BRIDGE_FLAG = "APE_4K_BRIDGE_ENABLED"
#: `ape-feedforward-stream.php:103` compara `getenv(...) === '1'`: solo la cadena "1".
BRIDGE_ENABLED_RAW = "1"
BRIDGE_PRODUCER = "php-fpm (ape-feedforward-stream.php:103)"

#: `ape_mesh.php:95` — `ape_device_state_by_ip($ip, $maxAgeSec = 300)`.
DEVSTATE_MAX_AGE_S = 300
DEVSTATE_PREFIX = "ape_devstate_"
#: `ape_insert_delta()` sin `ttl_seconds` usa 900 s (`ape_mesh.php:365-370`).
POLICY_TTL_DEFAULT_S = 900

MAX_STATE_BYTES = 65536
MAX_TEXT_BYTES = 262144
MAX_DEVSTATE_FILES = 64
MAX_POOL_FILES = 32

#: Espejo exacto de `ape_ff_settings_ns_map()` (`ape_mesh.php:519-537`).
#: Es el allowlist que el SSE aplica al delta; si el APK no lo conoce, se descarta.
SETTINGS_NS_MAP = {
    # ── global ──────────────────────────────────────────────────────────────
    "match_content_frame_rate": "global",
    "hdr_conversion_mode": "global",
    "pq_ai_sr_enable": "global",
    "ai_sr_level": "global",
    "aisr_enable": "global",
    "aipq_enable": "global",
    "pq_sharpness_enable": "global",
    "pq_ai_dnr_enable": "global",
    "pq_dnr_enable": "global",
    "pq_nr_enable": "global",
    "pq_ai_fbc_enable": "global",
    "pq_hdr_enable": "global",
    "pq_hdr_mode": "global",
    "ai_pq_mode": "global",
    "ai_pic_mode": "global",
    # ── Fire TV / Amazon (MT8696), viven en `system` ────────────────────────
    "com.amazon.tv.motion_smoothness": "system",
    "com.amazon.tv.picture_sharpness": "system",
    "com.amazon.tv.dynamic_contrast": "system",
    "com.amazon.tv.picture_mode": "system",
    "com.amazon.tv.noise_reduction": "system",
    "com.amazon.tv.color_temperature": "system",
}
NS_MAP_SOURCE = "ape_mesh.php:519-537"

_AMAZON_WORD = re.compile(
    r"^(?:off|low|medium|high|auto|cool|normal|warm|standard|movie|dynamic|vivid|game|[0-9]{1,3})$")
_NUMERIC = re.compile(r"^-?\d{1,4}$")
_ENV_PREFIX = re.compile(r"^\s*env\[\s*([A-Za-z0-9_.\-]+)\s*\]\s*=\s*(.*)$")


# ── utilidades de lectura (nunca escritura) ──────────────────────────────────
def sha256_file(path, *, chunk: int = 1 << 20) -> str:
    """SHA-256 en streaming; no carga el fichero entero en memoria."""
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(chunk), b""):
            digest.update(block)
    return digest.hexdigest()


def _mtime_ms(stat_result) -> int:
    return int(stat_result.st_mtime_ns // 1_000_000)


def _epoch_seconds(value):
    """Normaliza una marca de tiempo observada a segundos Unix.

    Medido en el VPS: `meta.json` y `.reconciled` publican `at` en **milisegundos**
    (coincide con `mtimeMs`), mientras `brain-state` y `policy_deltas` usan segundos.
    Se declara el crudo en `at_raw` y los segundos en `at`: nunca se adivina en silencio.
    """
    if type(value) is not int:
        return None
    return value // 1000 if value >= 10 ** 11 else value


def _read_text_bounded(path, limit: int = MAX_TEXT_BYTES):
    with Path(path).open("rb") as handle:
        return handle.read(limit).decode("utf-8", "replace")


def read_json_bounded(path, limit: int = MAX_STATE_BYTES):
    """Devuelve (documento, motivo). `(None, "missing")` si no existe o no es JSON."""
    try:
        if not Path(path).is_file():
            return None, "missing"
        with Path(path).open("rb") as handle:
            raw = handle.read(limit + 1)
        if len(raw) > limit:
            return None, "file_too_large"
        return json.loads(raw.decode("utf-8", "replace")), None
    except (OSError, ValueError) as exc:
        return None, type(exc).__name__


# ── (a) y (c): ficheros con identidad (sha256 + mtime) ───────────────────────
def observe_file(path) -> dict:
    """Observa identidad de un fichero. N/D si falta o no se puede leer."""
    out = {"path": str(path), "status": ND, "sha256": None, "size": None,
           "mtime_ms": None, "reason": None}
    try:
        target = Path(path)
        if not target.is_file():
            out["reason"] = "missing"
            return out
        info = target.stat()
        out.update({"sha256": sha256_file(target), "size": int(info.st_size),
                    "mtime_ms": _mtime_ms(info), "status": OBSERVED})
    except OSError as exc:
        out["reason"] = type(exc).__name__
    return out


# ── (b): release del JIT + marca de reconciliación ──────────────────────────
def observe_jit(root=DEFAULT_JIT_ROOT) -> dict:
    """Release actual (`current`) y `.reconciled`: qué se sirve y desde cuándo.

    `current` se resuelve por symlink (VPS real) o, si no hay symlink, por el
    `version` de `current/meta.json`; `release_source` dice cuál decidió.
    """
    out = {"root": str(root), "status": ND, "current_link": None, "release": None,
           "release_dir": None, "release_source": None,
           "meta": {"status": ND, "version": None, "channels": None, "at": None,
                    "at_raw": None, "source": None, "size": None, "reason": "not_read"},
           "reconciled": {"status": ND, "path": None, "at": None, "at_raw": None,
                          "release": None, "list_path": None, "list_size": None,
                          "list_mtime_ms": None, "mtime_ms": None, "reason": "not_read"},
           "aligned": None, "reason": None}
    base = Path(root)
    try:
        if not base.is_dir():
            out["reason"] = "missing_root"
            return out
        current = base / "current"
        out["current_link"] = str(current)
        if current.is_symlink():
            target = Path(os.path.realpath(current))
            if target.is_dir():
                out["release_dir"] = str(target)
                out["release"] = target.name
                out["release_source"] = "symlink"
        if out["release"] is None and current.is_dir():
            meta, why = read_json_bounded(current / "meta.json")
            if isinstance(meta, dict) and isinstance(meta.get("version"), str):
                out["release_dir"] = str(current)
                out["release"] = meta["version"]
                out["release_source"] = "meta.json"
            else:
                out["release_source"] = None
                out["reason"] = why or "meta_without_version"
        if out["release_dir"] is None:
            out["reason"] = out["reason"] or "missing_current"
            return out
        out["status"] = OBSERVED
        out["reason"] = None

        meta_path = Path(out["release_dir"]) / "meta.json"
        meta, why = read_json_bounded(meta_path)
        if isinstance(meta, dict):
            info = meta_path.stat()
            out["meta"] = {
                "status": OBSERVED, "version": meta.get("version"),
                "channels": meta.get("channels") if type(meta.get("channels")) is int else None,
                "at": _epoch_seconds(meta.get("at")), "at_raw": meta.get("at"),
                "source": meta.get("source"), "size": int(info.st_size),
                "mtime_ms": _mtime_ms(info), "reason": None}
        else:
            out["meta"]["reason"] = why

        marker = base / ".reconciled"
        doc, why = read_json_bounded(marker)
        if isinstance(doc, dict):
            info = marker.stat()
            out["reconciled"] = {
                "status": OBSERVED, "path": str(marker),
                "at": _epoch_seconds(doc.get("at")), "at_raw": doc.get("at"),
                "release": doc.get("release"),
                "list_path": doc.get("path"),
                "list_size": doc.get("size") if type(doc.get("size")) is int else None,
                "list_mtime_ms": int(doc["mtimeMs"]) if isinstance(doc.get("mtimeMs"), (int, float)) else None,
                "mtime_ms": _mtime_ms(info), "reason": None}
            mark = out["reconciled"]["release"]
            out["aligned"] = (mark == out["release"]) if isinstance(mark, str) else None
        else:
            out["reconciled"]["path"] = str(marker)
            out["reconciled"]["reason"] = why
            out["aligned"] = None
    except OSError as exc:
        out["reason"] = type(exc).__name__
    return out


# ── (d): estado por device escrito por el log_by_lua de /omega/open ─────────
def sanitize_ip(ip) -> str:
    """Misma sanitización que la lua y `ape_mesh.php:97`: `[^0-9A-Fa-f:.] -> _`."""
    return re.sub(r"[^0-9A-Fa-f:.]", "_", str(ip))


def device_ip_from_name(name, directory=DEFAULT_DEV_IP_DIR):
    """IP observada para un nombre de device: `/dev/shm/ape_dev_ip/<nombre>` = `IP:ts`.

    Es el único puente medido entre el nombre legacy (el que usan `policy_deltas` y
    `ape-feedforward-stream.php`) y la muestra IP-keyed de `/dev/shm/ape_devstate_*`.
    Devuelve `(ip|None, motivo|None)`; nunca inventa una IP.
    """
    safe = re.sub(r"[^0-9A-Za-z_.\-]", "", str(name))
    if safe == "":
        return None, "empty_name"
    path = Path(directory) / safe
    try:
        if not path.is_file():
            return None, "missing"
        raw = _read_text_bounded(path, 256).strip()
    except OSError as exc:
        return None, type(exc).__name__
    if raw == "":
        return None, "empty"
    # `IP:ts` — rpartition respeta las ':' de una IPv6.
    ip, _, _stamp = raw.rpartition(":")
    ip = ip.strip()
    return (ip, None) if ip else (None, "malformed")


def observe_devstate(directory=DEFAULT_DEVSTATE_DIR, *, device_ip=None,
                     device_name=None, dev_ip_dir=DEFAULT_DEV_IP_DIR,
                     max_age_s=DEVSTATE_MAX_AGE_S) -> dict:
    """Lo que el device está jugando de verdad, según `/dev/shm/ape_devstate_*.json`.

    Con `device_ip` se busca el fichero exacto (`<ip>` sanitizada); con `device_name`
    se resuelve la IP por `/dev/shm/ape_dev_ip/<nombre>`; sin ninguno de los dos se
    toma la muestra más fresca por `ts` y se declara `selection: freshest` (puede ser
    otro device: por eso se declara). `age_s` no se calcula aquí (reloj): sale en
    `derive_view()`.
    """
    out = {"dir": str(directory), "status": ND, "files_total": 0, "selection": None,
           "ip": None, "ip_source": None, "dev_ip_reason": None, "path": None,
           "ts": None, "channel_id": None, "codec_hint": None,
           "resolution_hint": None, "content_type": None,
           "fresh_window_s": int(max_age_s), "reason": None}
    base = Path(directory)
    try:
        if not base.is_dir():
            out["reason"] = "missing_dir"
            return out
    except OSError as exc:
        out["reason"] = type(exc).__name__
        return out

    resolved_ip = str(device_ip).strip() if device_ip not in (None, "") else ""
    if resolved_ip:
        out["ip_source"] = "device_ip"
    elif device_name not in (None, ""):
        resolved_ip, why = device_ip_from_name(device_name, dev_ip_dir)
        out["ip_source"] = "ape_dev_ip" if resolved_ip else None
        out["dev_ip_reason"] = why

    if resolved_ip:
        safe = sanitize_ip(resolved_ip)
        path = base / (DEVSTATE_PREFIX + safe + ".json")
        out["ip"] = safe
        out["path"] = str(path)
        out["files_total"] = 1 if path.is_file() else 0
        out["selection"] = out["ip_source"]
        if not path.is_file():
            out["reason"] = "no_file_for_ip"
            return out
        return _fill_devstate(out, path)

    candidates = []
    try:
        for index, path in enumerate(sorted(base.glob(DEVSTATE_PREFIX + "*.json"))):
            if index >= MAX_DEVSTATE_FILES:
                break
            candidates.append(path)
    except OSError as exc:
        out["reason"] = type(exc).__name__
        return out
    out["files_total"] = len(candidates)
    if not candidates:
        out["reason"] = "no_files"
        return out

    best = None
    best_key = None
    failures = []
    for path in candidates:
        doc, why = read_json_bounded(path)
        if not isinstance(doc, dict):
            failures.append(why or "malformed_json")
            continue
        try:
            stamp = int(path.stat().st_mtime_ns // 1_000_000)
        except OSError:
            stamp = 0
        key = (doc.get("ts") if type(doc.get("ts")) is int else -1, stamp)
        if best_key is None or key > best_key:
            best, best_key = path, key
    if best is None:
        out["selection"] = "freshest"
        out["reason"] = failures[0] if failures else "no_readable_file"
        out["failed_total"] = len(failures)
        return out
    out["selection"] = "freshest"
    return _fill_devstate(out, best)


def _fill_devstate(out: dict, path: Path) -> dict:
    doc, why = read_json_bounded(path)
    if not isinstance(doc, dict):
        out["reason"] = why or "malformed_json"
        return out
    name = path.name[len(DEVSTATE_PREFIX):-len(".json")] if path.name.endswith(".json") else path.name
    out.update({
        "status": OBSERVED, "reason": None, "path": str(path), "ip": name,
        "ts": doc.get("ts") if type(doc.get("ts")) is int else None,
        "channel_id": doc.get("channel_id") if isinstance(doc.get("channel_id"), str) else None,
        "codec_hint": doc.get("codec_hint") if isinstance(doc.get("codec_hint"), str) else None,
        "resolution_hint": doc.get("resolution_hint") if type(doc.get("resolution_hint")) is int else None,
        "content_type": doc.get("content_type") if isinstance(doc.get("content_type"), str) else None,
    })
    return out


# ── (e1): policy_deltas (último delta device-setting) ───────────────────────
def policy_db_path(db_path=None, *, environ=None) -> str:
    """Espejo de `ape_policy_db_path()` (`ape_mesh.php:298-306`): env o default."""
    if db_path:
        return str(db_path)
    env = (environ if environ is not None else os.environ).get("CONVIVA_DB_PATH")
    if isinstance(env, str) and env != "":
        return env
    return DEFAULT_POLICY_DB


def _connect_ro(path):
    """SQLite en solo lectura estricta: `mode=ro` no crea el fichero si falta."""
    return sqlite3.connect("file:" + Path(path).as_posix() + "?mode=ro",
                           uri=True, timeout=3)


class PolicyUnavailable(Exception):
    """`policy_deltas` no se puede leer sin arriesgar una lectura inconsistente."""


def _touch(path) -> tuple:
    info = Path(path).stat()
    return (int(info.st_size), int(info.st_mtime_ns))


def _open_policy_ro(base):
    """Conexión `mode=ro` **ya probada con I/O real**; `None` si no se puede abrir.

    En el servicio (`ProtectSystem=strict`, `/` en solo lectura) `connect()` no falla:
    SQLite abre perezoso y el `EROFS` aparece en la primera lectura (`O_RDWR` negado).
    Por eso se prueba con una consulta real y solo entonces se acepta la conexión.
    """
    conn = None
    try:
        conn = sqlite3.connect("file:" + Path(base).as_posix() + "?mode=ro",
                               uri=True, timeout=3)
        conn.execute("PRAGMA query_only=1")
        conn.execute("SELECT COUNT(*) FROM sqlite_master").fetchone()
        return conn
    except sqlite3.Error:
        if conn is not None:
            try:
                conn.close()
            except sqlite3.Error:
                pass
        return None


@contextlib.contextmanager
def policy_reader(path, *, prefer_immutable=False):
    """Abre `policy_deltas` en solo lectura, con guardas de consistencia.

    Medido en el VPS: el servicio corre con `ProtectSystem=strict` (`/` en solo
    lectura) y ahí `mode=ro` **falla** con `unable to open database file`. El respaldo
    es `immutable=1`, que no bloquea, así que solo se acepta cuando (a) no hay
    journal/WAL de un escritor en curso y (b) el fichero no cambia durante la lectura
    (tamaño + `mtime_ns`). Si algo de eso no se cumple se lanza `PolicyUnavailable`:
    N/D, nunca una lectura a medias.
    """
    base = Path(path)
    for suffix in ("-journal", "-wal", "-shm"):
        if Path(str(base) + suffix).exists():
            raise PolicyUnavailable("writer_active")
    if not prefer_immutable:
        conn = _open_policy_ro(base)
        if conn is not None:
            try:
                yield conn, {"read_mode": "ro", "consistency": "locked"}
            finally:
                conn.close()
            return
    before = _touch(base)
    conn = sqlite3.connect("file:" + base.as_posix() + "?mode=ro&immutable=1",
                           uri=True, timeout=3)
    try:
        yield conn, {"read_mode": "ro+immutable", "consistency": "quiescent_snapshot"}
        if _touch(base) != before:
            raise PolicyUnavailable("changed_during_read")
    finally:
        conn.close()


def setting_is_applicable(key, value) -> bool:
    """Validación espejo de `ape_ff_device_settings_from_delta()` (ape_mesh.php:570-582)."""
    if key not in SETTINGS_NS_MAP:
        return False
    if key.startswith("com.amazon.tv."):
        return bool(_AMAZON_WORD.match(str(value).strip().lower()))
    if type(value) is int or type(value) is float:
        return True
    return isinstance(value, str) and bool(_NUMERIC.match(value))


def observe_policy(db_path=None, *, environ=None, allowlist=None) -> dict:
    """Último delta `device-setting` y qué claves sobrevivirían al allowlist.

    No se filtra por reloj: solo se identifica el delta más reciente. La vigencia
    (TTL) se evalúa en `policy_live()` con un `now` explícito.
    """
    path = policy_db_path(db_path, environ=environ)
    policy = allowlist if allowlist is not None else SETTINGS_NS_MAP
    out = {"db_path": path, "status": ND, "reason": None,
           "ttl_default_s": POLICY_TTL_DEFAULT_S,
           "allowlist_keys": len(policy), "allowlist_source": NS_MAP_SOURCE,
           "read_mode": None, "consistency": None,
           "device_setting_rows_total": None, "last_device_setting": None}
    try:
        if not Path(path).is_file():
            out["reason"] = "missing"
            return out
        with policy_reader(path) as (conn, info):
            row = conn.execute(
                "SELECT COUNT(*) FROM policy_deltas WHERE delta_type='device-setting'"
            ).fetchone()
            out["device_setting_rows_total"] = int(row[0]) if row else None
            row = conn.execute(
                "SELECT id, created_at, expires_at, target_device_id, channel_id,"
                " priority, source, payload_json FROM policy_deltas"
                " WHERE delta_type='device-setting' ORDER BY id DESC LIMIT 1").fetchone()
            out["read_mode"] = info["read_mode"]
            out["consistency"] = info["consistency"]
        out["status"] = OBSERVED
        if row is None:
            out["last_device_setting"] = None
            out["reason"] = "no_device_setting"
            return out
        out["last_device_setting"] = _delta_facts(row, policy)
    except PolicyUnavailable as exc:
        out["reason"] = str(exc)
    except (sqlite3.Error, OSError, ValueError) as exc:
        out["reason"] = type(exc).__name__
        out["detail"] = str(exc)[:160]
    return out


def _delta_facts(row, policy) -> dict:
    (delta_id, created_at, expires_at, target_device_id, channel_id, priority,
     source, payload_json) = row
    settings = {}
    try:
        payload = json.loads(payload_json or "{}")
        if isinstance(payload, dict) and isinstance(payload.get("settings"), dict):
            settings = payload["settings"]
    except ValueError:
        settings = {}
    applicable, dropped = [], []
    for key, value in settings.items():
        key = str(key)
        (applicable if setting_is_applicable(key, value) else dropped).append(key)
    return {
        "id": int(delta_id) if type(delta_id) is int else None,
        "created_at": int(created_at) if type(created_at) is int else None,
        "expires_at": int(expires_at) if type(expires_at) is int else None,
        "target_device_id": target_device_id if isinstance(target_device_id, str) else None,
        "channel_id": channel_id if isinstance(channel_id, str) else None,
        "priority": int(priority) if type(priority) is int else None,
        "source": source if isinstance(source, str) else None,
        "settings_total": len(settings),
        "applicable": sorted(applicable),
        "dropped": sorted(dropped),
        "namespaces": sorted({policy[k] for k in applicable if k in policy}),
    }


def policy_live(db_path=None, *, now, device_id=None, device_name=None,
                environ=None) -> dict:
    """Vista viva de `policy_deltas`: cuántas siguen vigentes y cuál aplica al device.

    Replica la consulta que usa el SSE (`ape_mesh.php:552-558`): último delta
    `device-setting` no expirado y con `target_device_id` global ('', '*', NULL) o
    del device. `device_name` cubre el caso medido en el VPS: el productor
    (`pq-profile-sync`) etiqueta el delta con el nombre legacy (`firestick-cali`),
    no con el id AURE de 32 hex. Es una lectura con reloj: NO entra en `facts`.
    """
    path = policy_db_path(db_path, environ=environ)
    out = {"db_path": path, "status": ND, "reason": None, "rows_total": None,
           "by_type": {}, "vigentes_total": None, "device_delta": None,
           "matched_by": None, "read_mode": None, "consistency": None}
    candidates = [str(value) for value in (device_id, device_name) if value]
    try:
        if not Path(path).is_file():
            out["reason"] = "missing"
            return out
        with policy_reader(path) as (conn, info):
            out["rows_total"] = int(conn.execute(
                "SELECT COUNT(*) FROM policy_deltas").fetchone()[0])
            for delta_type, count in conn.execute(
                    "SELECT delta_type, COUNT(*) FROM policy_deltas GROUP BY delta_type"):
                out["by_type"][str(delta_type)] = int(count)
            out["vigentes_total"] = int(conn.execute(
                "SELECT COUNT(*) FROM policy_deltas"
                " WHERE expires_at IS NULL OR expires_at >= ?", (int(now),)).fetchone()[0])
            row = None
            if candidates:
                row = conn.execute(
                    "SELECT id, created_at, expires_at, target_device_id, channel_id,"
                    " priority, source, payload_json FROM policy_deltas"
                    " WHERE delta_type='device-setting'"
                    "   AND (expires_at IS NULL OR expires_at >= ?)"
                    "   AND (target_device_id IS NULL OR target_device_id=''"
                    "        OR target_device_id='*' OR target_device_id IN (?,?))"
                    " ORDER BY id DESC LIMIT 1",
                    (int(now), candidates[0], candidates[-1])).fetchone()
            out["read_mode"] = info["read_mode"]
            out["consistency"] = info["consistency"]
        out["status"] = OBSERVED
        if row is None:
            out["reason"] = "no_vigente_for_device" if candidates else "no_device"
            return out
        delta = _delta_facts(row, SETTINGS_NS_MAP)
        out["device_delta"] = delta
        target = delta.get("target_device_id")
        if target in (None, "", "*"):
            out["matched_by"] = "global"
        elif device_id and target == str(device_id):
            out["matched_by"] = "device_id"
        elif device_name and target == str(device_name):
            out["matched_by"] = "device_name"
        else:
            out["matched_by"] = "unknown"
    except PolicyUnavailable as exc:
        out["reason"] = str(exc)
    except (sqlite3.Error, OSError, ValueError) as exc:
        out["reason"] = type(exc).__name__
        out["detail"] = str(exc)[:160]
    return out


# ── (e2): flag APE_4K_BRIDGE_ENABLED del productor (PHP-FPM) ────────────────
def _default_pool_files() -> list:
    base = Path(DEFAULT_FPM_POOL_DIR)
    try:
        if base.is_dir():
            return sorted(base.glob("*.conf"))[:MAX_POOL_FILES]
        root = Path("/etc/php")
        if root.is_dir():
            found = []
            for version in sorted(root.iterdir())[:8]:
                pools = version / "fpm" / "pool.d"
                if pools.is_dir():
                    found.extend(sorted(pools.glob("*.conf")))
            return found[:MAX_POOL_FILES]
    except OSError:
        return []
    return []


def _clean_env_value(raw: str) -> str:
    value = raw.strip()
    if ";" in value:
        value = value.split(";", 1)[0].strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        value = value[1:-1].strip()
    return value


def observe_flag(pool_files=None, *, flag=BRIDGE_FLAG, environ=None) -> dict:
    """Valor efectivo del flag en el productor (pool PHP-FPM), no en el cerebro.

    `effective` es `raw == "1"` porque el SSE compara `=== '1'`; un `0`, `true` o
    `"1 "` no encienden el puente. `brain_process_env` se declara aparte: el cerebro
    no consume este flag y confundirlos sería mentir.
    """
    files = list(pool_files) if pool_files is not None else _default_pool_files()
    env = environ if environ is not None else os.environ
    out = {"name": flag, "status": ND, "reason": None, "effective": None, "raw": None,
           "conflict": None, "occurrences": [], "producer": BRIDGE_PRODUCER,
           "brain_process_env": env.get(flag)}
    pattern = re.compile(r"^\s*env\[\s*" + re.escape(flag) + r"\s*\]\s*=\s*(.*)$")
    for path in files[:MAX_POOL_FILES]:
        try:
            if not Path(path).is_file():
                continue
            text = _read_text_bounded(path)
        except OSError:
            continue
        for number, line in enumerate(text.splitlines(), 1):
            match = pattern.match(line)
            if match:
                out["occurrences"].append(
                    {"file": str(path), "line": number,
                     "raw": _clean_env_value(match.group(1))})
    raws = {item["raw"] for item in out["occurrences"]}
    if not out["occurrences"]:
        out["reason"] = "flag_not_declared"
        return out
    out["status"] = OBSERVED
    if len(raws) > 1:
        out["conflict"] = True
        out["reason"] = "conflicting_values"
        out["values"] = sorted(raws)
        return out
    out["conflict"] = False
    out["raw"] = out["occurrences"][-1]["raw"]
    out["effective"] = out["raw"] == BRIDGE_ENABLED_RAW
    return out


# ── composición ─────────────────────────────────────────────────────────────
def platform_facts(*, resolve_php=DEFAULT_RESOLVE_PHP, pulse_wrap=DEFAULT_PULSE_WRAP,
                   jit_root=DEFAULT_JIT_ROOT, devstate_dir=DEFAULT_DEVSTATE_DIR,
                   policy_db=None, fpm_pool_dir=DEFAULT_FPM_POOL_DIR,
                   fpm_pool_files=None, device_ip=None, device_name=None,
                   dev_ip_dir=DEFAULT_DEV_IP_DIR,
                   devstate_max_age_s=DEVSTATE_MAX_AGE_S, environ=None) -> dict:
    """Hechos de plataforma completos. Nunca lanza: cada sección cae a N/D."""
    if fpm_pool_files is None and fpm_pool_dir != DEFAULT_FPM_POOL_DIR:
        base = Path(fpm_pool_dir)
        try:
            fpm_pool_files = sorted(base.glob("*.conf"))[:MAX_POOL_FILES] if base.is_dir() else []
        except OSError:
            fpm_pool_files = []
    facts = {
        "schema": SCHEMA_PLATFORM,
        "resolve_php": _guard(observe_file, resolve_php),
        "pulse_wrap": _guard(observe_file, pulse_wrap),
        "jit": _guard(observe_jit, jit_root),
        "devstate": _guard(observe_devstate, devstate_dir, device_ip=device_ip,
                           device_name=device_name, dev_ip_dir=dev_ip_dir,
                           max_age_s=devstate_max_age_s),
        "policy": _guard(observe_policy, policy_db, environ=environ),
        "flags": {BRIDGE_FLAG: _guard(observe_flag, fpm_pool_files, flag=BRIDGE_FLAG,
                                      environ=environ)},
    }
    missing = [name for name in ("resolve_php", "pulse_wrap", "jit", "devstate", "policy")
               if facts[name].get("status") != OBSERVED]
    for name, flag in facts["flags"].items():
        if flag.get("status") != OBSERVED:
            missing.append(f"flags.{name}")
    facts["missing"] = missing
    return facts


def _guard(function, *args, **kwargs) -> dict:
    """Ejecuta una observación; cualquier fallo inesperado se declara N/D."""
    try:
        return function(*args, **kwargs)
    except Exception as exc:  # noqa: BLE001 - el cerebro nunca cae por observar
        return {"status": ND, "reason": type(exc).__name__}


def derive_view(platform, *, now, device_id=None, device_name=None) -> dict:
    """Vista con reloj: edades y vigencia. Se queda fuera de `facts` y del digest."""
    platform = platform if isinstance(platform, dict) else {}
    try:
        seconds = int(now)
    except (TypeError, ValueError):
        seconds = 0
    view = {"schema": SCHEMA_PLATFORM_VIEW, "as_of_unix": seconds,
            "devstate": {"age_s": None, "fresh": None},
            "jit": {"release": None, "reconciled_age_s": None, "aligned": None},
            "policy": {"status": ND, "reason": "not_read"},
            "flags": {}}

    devstate = platform.get("devstate") or {}
    if devstate.get("status") == OBSERVED and type(devstate.get("ts")) is int:
        age = seconds - int(devstate["ts"])
        view["devstate"] = {"age_s": age,
                            "fresh": age <= int(devstate.get("fresh_window_s") or DEVSTATE_MAX_AGE_S),
                            "channel_id": devstate.get("channel_id"),
                            "codec_hint": devstate.get("codec_hint")}
    elif devstate:
        view["devstate"] = {"age_s": None, "fresh": None, "reason": devstate.get("reason")}

    jit = platform.get("jit") or {}
    reconciled = jit.get("reconciled") or {}
    view["jit"] = {"release": jit.get("release"), "aligned": jit.get("aligned"),
                   "reconciled_age_s": (seconds - int(reconciled["at"])
                                        if type(reconciled.get("at")) is int else None)}

    policy = platform.get("policy") or {}
    view["policy"] = policy_live(policy.get("db_path"), now=seconds,
                                 device_id=device_id, device_name=device_name)
    for name, flag in (platform.get("flags") or {}).items():
        view["flags"][name] = {"effective": flag.get("effective"),
                               "raw": flag.get("raw"),
                               "brain_process_env": flag.get("brain_process_env"),
                               "status": flag.get("status")}
    return view


# ── CLI compartida por el servicio y el CLI del cerebro ────────────────────
def add_arguments(parser) -> None:
    """Registra las opciones de observación; el servicio y el CLI las comparten."""
    parser.add_argument("--no-platform", dest="platform", action="store_false",
                        help="no observar la plataforma (facts.platform ausente)")
    parser.set_defaults(platform=True)
    parser.add_argument("--resolve-php", default=DEFAULT_RESOLVE_PHP)
    parser.add_argument("--pulse-wrap", default=DEFAULT_PULSE_WRAP)
    parser.add_argument("--jit-root", default=DEFAULT_JIT_ROOT)
    parser.add_argument("--devstate-dir", default=DEFAULT_DEVSTATE_DIR)
    parser.add_argument("--devstate-max-age", type=int, default=DEVSTATE_MAX_AGE_S)
    parser.add_argument("--policy-db", default=None,
                        help=f"default: $CONVIVA_DB_PATH o {DEFAULT_POLICY_DB}")
    parser.add_argument("--fpm-pool-dir", default=DEFAULT_FPM_POOL_DIR)
    parser.add_argument("--device-ip", default=None,
                        help="IP del device para leer su ape_devstate_<ip>.json exacto")
    parser.add_argument("--device-name", default=None,
                        help="nombre legacy del device (policy_deltas / ape_dev_ip)")


def from_args(args, *, environ=None):
    """Construye los hechos desde los argumentos; `None` si la observación está apagada."""
    if not getattr(args, "platform", True):
        return None
    return platform_facts(
        resolve_php=getattr(args, "resolve_php", DEFAULT_RESOLVE_PHP),
        pulse_wrap=getattr(args, "pulse_wrap", DEFAULT_PULSE_WRAP),
        jit_root=getattr(args, "jit_root", DEFAULT_JIT_ROOT),
        devstate_dir=getattr(args, "devstate_dir", DEFAULT_DEVSTATE_DIR),
        policy_db=getattr(args, "policy_db", None),
        fpm_pool_dir=getattr(args, "fpm_pool_dir", DEFAULT_FPM_POOL_DIR),
        device_ip=getattr(args, "device_ip", None),
        device_name=getattr(args, "device_name", None),
        devstate_max_age_s=getattr(args, "devstate_max_age", DEVSTATE_MAX_AGE_S),
        environ=environ,
    )
