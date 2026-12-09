#!/usr/bin/env python3
"""Catalogo APE desde cuentas Xtream Codes — insumo idempotente del JIT.

Lee un registro de cuentas Xtream (alta/baja de credenciales), consulta
`player_api.php` de cada una y construye UNA lista servida canonica. Esa lista es
la que `ape-pulse-sync` envuelve y `ape-jit-reconcile` espeja a allowlist JIT.

Propiedades exigidas por el operador:
  idempotente  -> mismo registro = mismo contenido; si no cambia, no se reescribe.
  polimorfico  -> acepta cualquier proveedor Xtream (m3u8/ts, con o sin categorias).
  anamorfico   -> conserva nombre/grupo/logo/epg sin inventar geometria ni perfil.
  isomorfo     -> la salida tiene siempre la misma forma, venga de 1 o de N cuentas.

Guardas:
  - suelo duro (--floor, 100 por defecto): no publica un catalogo absurdo;
  - escritura atomica (tmp + os.replace) con nombre nuevo por contenido;
  - nunca imprime credenciales (solo cuenta y conteos).

Uso:
  python tools/xtream/xtream_catalog.py --registry /ruta/accounts.json \
      --out /var/www/lists --floor 100 [--skip-unchanged] [--dry-run]
Salida: exit 0 publicado u omitido por no cambio; 2 error de registro; 3 suelo.
"""
import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

SCHEMA = "ape.xtream.accounts/1"
LIST_PREFIX = "APE_LISTA"
LIST_SUFFIX = "_XTREAM.m3u8"
UA = "APE-Xtream-Catalog/1"


@dataclass
class Account:
    id: str
    base_url: str
    username: str
    password: str
    enabled: bool = True
    output: str = "m3u8"
    label: str = ""


@dataclass
class Entry:
    account: str
    stream_id: int
    name: str
    group: str
    tvg_id: str
    logo: str
    url: str

    def key(self) -> str:
        return f"{self.account}:{self.stream_id}"


@dataclass
class Catalog:
    entries: list = field(default_factory=list)
    accounts_ok: list = field(default_factory=list)
    accounts_error: list = field(default_factory=list)

    def by_key(self):
        out = {}
        for e in self.entries:
            out[e.key()] = e
        return out


def load_registry(path: Path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SystemExit(f"registro ilegible: {type(exc).__name__}") from exc
    if data.get("schema") != SCHEMA:
        raise SystemExit(f"schema inesperado: {data.get('schema')!r}")
    accounts = []
    for item in data.get("accounts", []):
        if not isinstance(item, dict):
            continue
        try:
            accounts.append(Account(
                id=str(item["id"]), base_url=str(item["base_url"]).rstrip("/"),
                username=str(item["username"]), password=str(item["password"]),
                enabled=bool(item.get("enabled", True)),
                output=str(item.get("output", "m3u8")),
                label=str(item.get("label", ""))))
        except KeyError:
            continue
    return accounts


def api(base, user, pwd, action=None, timeout=20):
    q = {"username": user, "password": pwd}
    if action:
        q["action"] = action
    url = f"{base}/player_api.php?" + urllib.parse.urlencode(q)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError,
            json.JSONDecodeError):
        return None


def sanitize_id(raw: str, account: str, sid: int) -> str:
    """tvg-id valido para el JIT: ASCII, [A-Za-z0-9_.-], <=80, fallback estable."""
    s = unicodedata.normalize("NFKD", raw or "").encode("ascii", "ignore").decode("ascii")
    s = re.sub(r"[^A-Za-z0-9_.-]+", "-", s).strip("-.")
    s = s[:80]
    if not s:
        s = f"{account}-{sid}"
    return s


def stream_url(acc: Account, sid: int) -> str:
    ext = "ts" if acc.output == "ts" else "m3u8"
    return (f"{acc.base_url}/live/{urllib.parse.quote(acc.username)}/"
            f"{urllib.parse.quote(acc.password)}/{sid}.{ext}")


def fetch_account(acc: Account) -> list:
    info = api(acc.base_url, acc.username, acc.password)
    if not isinstance(info, dict) or not info.get("user_info", {}).get("auth"):
        return []
    cats = api(acc.base_url, acc.username, acc.password, "get_live_categories")
    streams = api(acc.base_url, acc.username, acc.password, "get_live_streams")
    names = {}
    if isinstance(cats, list):
        for c in cats:
            if isinstance(c, dict):
                names[str(c.get("category_id"))] = str(c.get("category_name") or "").strip()
    out = []
    used = set()
    if not isinstance(streams, list):
        return out
    for s in streams:
        if not isinstance(s, dict):
            continue
        try:
            sid = int(s.get("stream_id"))
        except (TypeError, ValueError):
            continue
        name = str(s.get("name") or f"CANAL {sid}").strip()
        cid = str(s.get("category_id") or "")
        group = names.get(cid) or acc.label or acc.id
        raw_id = str(s.get("epg_channel_id") or "").strip()
        tvg = sanitize_id(raw_id, acc.id, sid)
        while tvg in used:
            tvg = sanitize_id(f"{tvg}-{sid}", acc.id, sid)
        used.add(tvg)
        out.append(Entry(account=acc.id, stream_id=sid, name=name, group=group,
                         tvg_id=tvg, logo=str(s.get("stream_icon") or ""),
                         url=stream_url(acc, sid)))
    return out


def build(accounts) -> Catalog:
    cat = Catalog()
    for acc in accounts:
        if not acc.enabled:
            continue
        entries = fetch_account(acc)
        if entries:
            cat.accounts_ok.append(acc.id)
            cat.entries.extend(entries)
        else:
            cat.accounts_error.append(acc.id)
    # isomorfo y determinista: orden estable por cuenta y stream_id
    cat.entries.sort(key=lambda e: (e.account, e.stream_id))
    return cat


def render_m3u(cat: Catalog) -> str:
    lines = ['#EXTM3U x-tvg-url="" refresh="1800"',
             "# Generado por APE xtream_catalog: cuentas Xtream -> lista servida.",
             f"#EXT-X-APE-XTREAM-ACCOUNTS:{len(cat.accounts_ok)}",
             f"#EXT-X-APE-XTREAM-CHANNELS:{len(cat.entries)}"]
    for e in cat.entries:
        lines.append(
            f'#EXTINF:-1 tvg-id="{e.tvg_id}" tvg-name="{e.name}" tvg-logo="{e.logo}" '
            f'group-title="{e.group}",{e.name}')
        lines.append(e.url)
    return "\n".join(lines) + "\n"


def newest_existing(out_dir: Path):
    files = sorted(out_dir.glob(f"{LIST_PREFIX}_*{LIST_SUFFIX}"), key=lambda p: p.stat().st_mtime)
    return files[-1] if files else None


def publish(text: str, out_dir: Path, floor: int, skip_unchanged: bool, dry_run: bool):
    count = text.count("\n#EXTINF") + (1 if text.startswith("#EXTINF") else 0)
    if count < floor:
        return 3, f"suelo: {count} canales < {floor}; no se publica", None
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    prev = newest_existing(out_dir)
    if prev and skip_unchanged:
        prev_digest = hashlib.sha256(prev.read_bytes()).hexdigest()
        if prev_digest == digest:
            return 0, f"sin cambios ({count} canales); no se reescribe", prev
    name = f"{LIST_PREFIX}_{int(time.time() * 1000)}{LIST_SUFFIX}"
    target = out_dir / name
    if dry_run:
        return 0, f"dry-run: {count} canales, hash {digest[:12]}, destino {target}", target
    out_dir.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".ape-xcat-", dir=str(out_dir))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        os.replace(tmp, target)
        os.chmod(target, 0o644)  # nginx (www-data) debe poder leer la lista
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    return 0, f"publicado: {count} canales, hash {digest[:12]}, {target.name}", target


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--registry", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--floor", type=int, default=100)
    ap.add_argument("--skip-unchanged", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    accounts = load_registry(Path(args.registry))
    if not accounts:
        print("sin cuentas en el registro", file=sys.stderr)
        return 2
    cat = build(accounts)
    text = render_m3u(cat)
    code, msg, _ = publish(text, Path(args.out), args.floor, args.skip_unchanged, args.dry_run)
    print(f"cuentas ok={len(cat.accounts_ok)} error={len(cat.accounts_error)} "
          f"canales={len(cat.entries)}")
    print(msg)
    return code


if __name__ == "__main__":
    sys.exit(main())

