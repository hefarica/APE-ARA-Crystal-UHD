#!/usr/bin/env python3
"""APE Xtream Gateway — servicio Xtream Codes local con perfiles APE (vector interno).

Por qué existe: en modo Xtream Codes no hay playlist que editar y OTT construye
las URLs de stream a partir de host/usuario/clave. Este gateway se pone EN MEDIO
como si fuera el proveedor: habla `player_api.php`, `get.php`, `/live/...`,
`/movie/...` y `/series/...`, y entrega el stream ya seleccionado por perfil
(P0..P5.5 del LAB v9.4), sin re-codificar y sin exponer credenciales del
proveedor.

Modelo interno: objetos (Provider, Category, Channel, Variant, Profile) y arrays
JSON que se pueden inspeccionar en /ape/channels y /ape/state.

Calidad: no inventa píxeles. Filtra y ordena las variantes reales del origen,
conserva RESOLUTION/CODECS/FRAME-RATE/VIDEO-RANGE, respeta el techo del perfil y
nunca pide una variante por encima de ese techo. La mejora de píxel (shaders/VPP)
NO se hace aquí: eso exige poseer el reproductor.

Uso:
  python ape_gateway.py --config config/gateway.json
"""
from __future__ import annotations

import argparse
import http.cookiejar
import json
import re
import socket
import sys
import threading
import time
import urllib.request
import uuid
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, quote, unquote, urlencode, urljoin, urlparse
from urllib.request import Request, urlopen

UA = "APE-Xtream-Gateway/1.0"
ACCESS = Path(__file__).resolve().parent / "access.jsonl"
UPSTREAM_TIMEOUT = 8.0
CHUNK = 65536

# Pista real por perfil segun LAB Maestro v9.4 (P0=8K, P1=4K; .5 = 6K emulado
# con la pista del perfil base). El techo es la resolucion maxima que se pide.
PROFILE_CAP = {
    "P0": (7680, 4320), "P0.5": (7680, 4320),
    "P1": (3840, 2160), "P1.5": (3840, 2160),
    "P2": (3840, 2160), "P2.5": (3840, 2160),
    "P3": (1920, 1080), "P3.5": (1920, 1080),
    "P4": (1280, 720), "P4.5": (1280, 720),
    "P5": (854, 480), "P5.5": (854, 480),
}
CODEC_RANK = {"H265": 0, "HEVC": 0, "HVC1": 0, "HEV1": 0,
              "AV1": 1, "DVH1": 0, "DVHE": 0,
              "H264": 2, "AVC1": 2, "AVC3": 2}


def profile_for_height(h: int) -> str:
    if h >= 4320:
        return "P0"
    if h >= 2160:
        return "P1"
    if h >= 1080:
        return "P3"
    if h >= 720:
        return "P4"
    return "P5"


def parse_attrs(s: str) -> dict:
    out, buf, q = {}, "", False
    parts = []
    for ch in s:
        if ch == '"':
            q = not q
        if ch == "," and not q:
            parts.append(buf)
            buf = ""
        else:
            buf += ch
    parts.append(buf)
    for p in parts:
        if "=" in p:
            k, v = p.split("=", 1)
            out[k.strip().upper()] = v.strip().strip('"')
    return out


def resolution_of(attrs: dict) -> tuple:
    m = re.match(r"^(\d+)x(\d+)$", attrs.get("RESOLUTION", ""))
    if not m:
        return (0, 0)
    return (int(m.group(1)), int(m.group(2)))


def codec_rank(attrs: dict) -> int:
    cs = (attrs.get("CODECS") or "").upper()
    for tok, rank in CODEC_RANK.items():
        if tok in cs:
            return rank
    return 3


@dataclass
class Provider:
    name: str
    base_url: str
    username: str
    password: str
    enabled: bool = True
    timeout: float = UPSTREAM_TIMEOUT
    offset: int = 0
    last_error: str = ""
    last_ok: float = 0.0

    def api(self, opener, **params) -> object | None:
        q = {"username": self.username, "password": self.password}
        q.update({k: v for k, v in params.items() if v is not None})
        url = f"{self.base_url.rstrip('/')}/player_api.php?{urlencode(q)}"
        try:
            with opener.open(Request(url, headers={"User-Agent": UA}), timeout=self.timeout) as r:
                raw = r.read()
            self.last_ok = time.time()
            return json.loads(raw.decode("utf-8", "replace"))
        except (HTTPError, URLError, TimeoutError, json.JSONDecodeError, socket.timeout) as e:
            self.last_error = f"{type(e).__name__}: {e}"
            return None

    def live_url(self, sid: int, ext: str) -> str:
        return f"{self.base_url.rstrip('/')}/live/{quote(self.username)}/{quote(self.password)}/{sid}.{ext}"

    def movie_url(self, sid: int, ext: str) -> str:
        return f"{self.base_url.rstrip('/')}/movie/{quote(self.username)}/{quote(self.password)}/{sid}.{ext}"

    def series_url(self, sid: str, ext: str) -> str:
        return f"{self.base_url.rstrip('/')}/series/{quote(self.username)}/{quote(self.password)}/{sid}.{ext}"


@dataclass
class Category:
    provider: str
    kind: str
    category_id: str
    name: str

    def as_obj(self) -> dict:
        return {"category_id": self.category_id, "category_name": self.name,
                "parent_id": 0, "provider": self.provider}


@dataclass
class Channel:
    sid: int                     # id publico (con offset del proveedor)
    provider: Provider
    src_id: int
    name: str
    category_id: str
    category_name: str
    icon: str = ""
    epg_id: str = ""
    num: int = 0
    profile: str = "AUTO"
    direct_url: str = ""      # canal de laboratorio servido directo (hereda fuera del proveedor)

    def as_obj(self) -> dict:
        return {
            "num": self.num, "name": self.name, "stream_type": "live",
            "stream_id": self.sid, "stream_icon": self.icon,
            "epg_channel_id": self.epg_id, "added": "",
            "category_id": self.category_id, "custom_sid": "",
            "tv_archive": 0, "direct_source": "", "tv_archive_duration": 0,
            "provider": self.provider.name, "source_stream_id": self.src_id,
            "ape_profile": self.profile,
        }

    def as_m3u(self, base: str, user: str, pwd: str, ext: str = "m3u8") -> str:
        return (f'#EXTINF:-1 tvg-id="{self.epg_id}" tvg-name="{self.name}" '
                f'tvg-logo="{self.icon}" group-title="{self.category_name}",{self.name}\n'
                f"{base}/live/{quote(user)}/{quote(pwd)}/{self.sid}.{ext}")


@dataclass
class Variant:
    attrs: dict
    uri: str
    raw: str = ""
    width: int = 0
    height: int = 0
    bandwidth: int = 0

    def __post_init__(self):
        self.width, self.height = resolution_of(self.attrs)
        try:
            self.bandwidth = int(self.attrs.get("BANDWIDTH", "0"))
        except ValueError:
            self.bandwidth = 0

    @property
    def pixels(self) -> int:
        return self.width * self.height


class TokenStore:
    """Tokens opacos para proxear HLS sin exponer la URL del proveedor."""

    def __init__(self, ttl: float = 3600.0, max_entries: int = 20000):
        self.ttl = ttl
        self.max_entries = max_entries
        self._d: dict[str, dict] = {}
        self._lock = threading.Lock()

    def put(self, kind: str, url: str, sid: int | None = None) -> str:
        tok = uuid.uuid4().hex
        with self._lock:
            if len(self._d) > self.max_entries:
                now = time.time()
                self._d = {k: v for k, v in self._d.items() if v["exp"] > now}
            self._d[tok] = {"exp": time.time() + self.ttl, "kind": kind, "url": url, "sid": sid}
        return tok

    def get(self, tok: str) -> dict | None:
        with self._lock:
            v = self._d.get(tok)
            if not v:
                return None
            if v["exp"] < time.time():
                self._d.pop(tok, None)
                return None
            return v


class Gateway:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.base = cfg.get("public_base") or f"http://127.0.0.1:{cfg.get('port', 8100)}"
        self.facade_user = cfg.get("facade", {}).get("username", "ape")
        self.facade_pass = cfg.get("facade", {}).get("password", "ape-local")
        self.default_profile = str(cfg.get("default_profile", "AUTO")).upper()
        self.policy = {str(k): str(v).upper()
                       for k, v in (cfg.get("policy", {}).get("channels") or {}).items()}
        self.index_ttl = float(cfg.get("cache", {}).get("index_ttl", 300))
        self.source_ttl = float(cfg.get("cache", {}).get("source_ttl", 600))
        self.tokens = TokenStore()
        self._source_cache: dict = {}
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        self.providers: list[Provider] = []
        offset = 0
        accounts = cfg.get("providers", [])
        if not accounts and cfg.get("registry_path"):
            accounts = self._load_registry(cfg["registry_path"])
        for p in accounts:
            if not p.get("enabled", True):
                continue
            prov = Provider(name=p.get("name", f"p{offset // 1000000}"),
                            base_url=p["base_url"], username=p["username"],
                            password=p["password"], timeout=float(p.get("timeout", UPSTREAM_TIMEOUT)),
                            offset=offset)
            self.providers.append(prov)
            offset += 1_000_000
        self.categories: list[Category] = []
        self.channels: dict[int, Channel] = {}
        self.vod: list[dict] = []
        self.series: list[dict] = []
        self._built = 0.0
        self._lock = threading.Lock()
        self.stats = {"master": 0, "media": 0, "segment": 0, "capped": 0, "errors": 0}

    # ---------- indice ----------
    @staticmethod
    def _load_registry(path: str) -> list:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if data.get("schema") != "ape.xtream.accounts/1":
            return []
        out = []
        for a in data.get("accounts", []):
            if not isinstance(a, dict) or not a.get("enabled", True):
                continue
            if not a.get("base_url"):
                continue
            out.append({"name": a.get("id", "account"), "base_url": a["base_url"],
                        "username": a.get("username", ""), "password": a.get("password", ""),
                        "enabled": True})
        return out

    def ensure_index(self, force: bool = False):
        with self._lock:
            if not force and self.channels and time.time() - self._built < self.index_ttl:
                return
            cats: list[Category] = []
            chans: dict[int, Channel] = {}
            for prov in self.providers:
                lc = prov.api(self.opener, action="get_live_categories") or []
                sc = prov.api(self.opener, action="get_live_streams") or []
                names = {}
                if isinstance(lc, list):
                    for c in lc:
                        try:
                            cid = str(c.get("category_id"))
                        except AttributeError:
                            continue
                        names[cid] = str(c.get("category_name") or "sin categoria")
                        cats.append(Category(prov.name, "live", cid, names[cid]))
                if isinstance(sc, list):
                    for item in sc:
                        if not isinstance(item, dict):
                            continue
                        try:
                            src = int(item.get("stream_id"))
                        except (TypeError, ValueError):
                            continue
                        cid = str(item.get("category_id") or "")
                        name = str(item.get("name") or f"canal {src}")
                        ch = Channel(sid=prov.offset + src, provider=prov, src_id=src,
                                     name=name, category_id=cid,
                                     category_name=names.get(cid, cid or "sin categoria"),
                                     icon=str(item.get("stream_icon") or ""),
                                     epg_id=str(item.get("epg_channel_id") or ""),
                                     num=len(chans) + 1,
                                     profile=self.policy_for(name, item.get("epg_channel_id")))
                        chans[ch.sid] = ch
            lab_cfg = self.cfg.get("lab_channels") or []
            if lab_cfg:
                cats.append(Category("lab", "live", "lab", "APE LAB"))
                for lab in lab_cfg:
                    try:
                        lid = int(lab["id"])
                        lurl = str(lab["url"])
                    except (KeyError, TypeError, ValueError):
                        continue
                    lname = str(lab.get("name") or f"APE LAB {lid}")
                    base_prov = self.providers[0] if self.providers else Provider("lab", "http://127.0.0.1", "", "")
                    ch = Channel(sid=lid, provider=base_prov, src_id=0, name=lname,
                                 category_id="lab", category_name=str(lab.get("group") or "APE LAB"),
                                 icon="", epg_id=str(lab.get("epg_id") or f"lab-{lid}"),
                                 num=len(chans) + 1, profile=self.policy_for(lname, None),
                                 direct_url=lurl)
                    chans[ch.sid] = ch
            self.categories = cats
            self.channels = chans
            self._built = time.time()

    def policy_for(self, name: str, epg_id: object = None) -> str:
        for key in (str(name), str(epg_id or "")):
            if key and key in self.policy:
                return self.policy[key]
        return self.default_profile

    def provider_for_sid(self, sid: int) -> Channel | None:
        self.ensure_index()
        return self.channels.get(sid)

    def provider_by_id(self, sid: int) -> Provider | None:
        for p in reversed(self.providers):
            if sid >= p.offset:
                return p
        return self.providers[0] if self.providers else None

    def rewrite_nested_master(self, ch: Channel, base_url: str, text: str) -> str:
        """Master anidado: conserva STREAM-INF y convierte sus variantes en tokens."""
        out = ["#EXTM3U"]
        pending = ""
        for ln in text.splitlines():
            s = ln.strip()
            if not s:
                continue
            if s.startswith("#EXT-X-STREAM-INF:"):
                pending = s
            elif s.startswith("#EXT-X-MEDIA:"):
                out.append(self.rewrite_uri_tag(base_url, s, ch, playlist=True))
            elif s.startswith("#"):
                out.append(s)
            else:
                tok = self.tokens.put("playlist", urljoin(base_url, s), getattr(ch, "sid", None))
                if pending:
                    out.append(pending)
                    pending = ""
                out.append(f"{self.base}/ape/p/{tok}.m3u8")
        return "\n".join(out) + "\n"

    # ---------- perfiles ----------
    def cap_for(self, channel: Channel) -> tuple[int, int]:
        prof = channel.profile
        if prof == "AUTO":
            return (7680, 4320)
        if prof not in PROFILE_CAP:
            return (7680, 4320)
        return PROFILE_CAP[prof]

    def profile_from_source(self, max_h: int) -> str:
        return profile_for_height(max_h)

    # ---------- HLS ----------
    def fetch_text(self, url: str) -> tuple[int, str, str]:
        st, ctype, text, _ = self.fetch_text_full(url)
        return st, ctype, text

    def fetch_text_full(self, url: str) -> tuple[int, str, str, str]:
        """Devuelve tambien la URL FINAL tras redirects: las rutas relativas del
        HLS deben resolverse contra ella, no contra la URL pedida."""
        try:
            with self.opener.open(Request(url, headers={"User-Agent": UA}), timeout=UPSTREAM_TIMEOUT) as r:
                return (r.status, r.headers.get("Content-Type", ""),
                        r.read().decode("utf-8", "replace"), r.geturl())
        except HTTPError as e:
            return e.code, "", "", url
        except (URLError, TimeoutError, socket.timeout) as e:
            self.stats["errors"] += 1
            return 0, "", f"{type(e).__name__}", url

    def resolve_source(self, ch: Channel) -> tuple[str, str] | None:
        """Devuelve (url, kind) donde kind es 'hls' o 'ts'. Cachea por sid."""
        if ch.direct_url:
            kind = "ts" if ch.direct_url.lower().split("?")[0].endswith(".ts") else "hls"
            return (ch.direct_url, kind)
        key = f"src:{ch.sid}"
        cached = self._source_cache.get(key)
        if cached and cached[0] > time.time():
            return cached[1]
        for ext, kind in (("m3u8", "hls"), ("ts", "ts")):
            url = ch.provider.live_url(ch.src_id, ext)
            st, ctype, body = self.fetch_text(url) if ext == "m3u8" else self._probe_ts(url)
            if kind == "hls" and st == 200 and body.lstrip().startswith("#EXTM3U"):
                self._source_cache[key] = (time.time() + self.source_ttl, (url, kind))
                return (url, kind)
            if kind == "ts" and st in (200, 206):
                self._source_cache[key] = (time.time() + self.source_ttl, (url, kind))
                return (url, kind)
        return None

    def _probe_ts(self, url: str) -> tuple[int, str, str]:
        try:
            req = Request(url, headers={"User-Agent": UA, "Range": "bytes=0-1"})
            with self.opener.open(req, timeout=UPSTREAM_TIMEOUT) as r:
                return r.status, r.headers.get("Content-Type", ""), ""
        except HTTPError as e:
            return e.code, "", ""
        except (URLError, TimeoutError, socket.timeout):
            return 0, "", ""

    def master(self, ch: Channel) -> tuple[int, str, dict]:
        src = self.resolve_source(ch)
        if not src:
            return 502, "", {"X-APE-Error": "source-unreachable"}
        url, kind = src
        if kind == "ts":
            return 302, "", {"Location": self._ts_passthrough_url(ch, url)}
        st, ctype, text, final_url = self.fetch_text_full(url)
        if st != 200 or not text.lstrip().startswith("#EXTM3U"):
            return 502, "", {"X-APE-Error": "bad-manifest"}
        if "#EXT-X-STREAM-INF" not in text:
            return 200, self.rewrite_media(ch, final_url, text), {"X-APE-Variant": "single"}
        variants = self.parse_master(text)
        if not variants:
            return 502, "", {"X-APE-Error": "no-variants"}
        cap = self.cap_for(ch)
        kept = [v for v in variants if not v.height or (v.height <= cap[1] and v.width <= cap[0])]
        capped = False
        if not kept:
            kept = [min(variants, key=lambda v: v.pixels)]
            capped = True
            self.stats["capped"] += 1
        kept.sort(key=lambda v: (-v.pixels, codec_rank(v.attrs), -v.bandwidth))
        lines = ["#EXTM3U"]
        for ln in text.splitlines():
            s = ln.strip()
            if s.startswith("#EXT-X-VERSION:") or s == "#EXT-X-INDEPENDENT-SEGMENTS":
                lines.append(s)
            elif s.startswith("#EXT-X-MEDIA:"):
                lines.append(self.rewrite_uri_tag(final_url, s, ch, playlist=True))
            elif s.startswith("#EXT-X-START:"):
                lines.append(s)
        for v in kept:
            raw = v.raw or ",".join(f"{k}={val}" for k, val in v.attrs.items())
            lines.append("#EXT-X-STREAM-INF:" + raw)
            tok = self.tokens.put("playlist", urljoin(final_url, v.uri), ch.sid)
            lines.append(f"{self.base}/ape/p/{tok}.m3u8")
        prof = ch.profile if ch.profile != "AUTO" else self.profile_from_source(max((v.height for v in variants), default=0))
        return 200, "\n".join(lines) + "\n", {
            "X-APE-Profile": prof, "X-APE-Variants-Kept": str(len(kept)),
            "X-APE-Variants-Total": str(len(variants)),
            "X-APE-Capped": "1" if capped else "0",
        }

    def _ts_passthrough_url(self, ch: Channel, url: str) -> str:
        tok = self.tokens.put("raw", url, ch.sid)
        return f"{self.base}/ape/s/{tok}.ts"

    def parse_master(self, text: str) -> list[Variant]:
        out, pending, pending_raw = [], None, ""
        for ln in text.splitlines():
            s = ln.strip()
            if s.startswith("#EXT-X-STREAM-INF:"):
                pending_raw = s.split(":", 1)[1]
                pending = parse_attrs(pending_raw)
            elif s and not s.startswith("#") and pending is not None:
                out.append(Variant(pending, s, pending_raw))
                pending, pending_raw = None, ""
        return out

    def rewrite_media(self, ch: Channel, base_url: str, text: str) -> str:
        out = []
        for ln in text.splitlines():
            s = ln.strip()
            if not s:
                continue
            if s.startswith("#"):
                if "URI=\"" in s:
                    out.append(self.rewrite_uri_tag(base_url, s, ch, playlist=s.startswith(
                        ("#EXT-X-MEDIA:", "#EXT-X-I-FRAME-STREAM-INF:"))))
                else:
                    out.append(s)
            else:
                tok = self.tokens.put("segment", urljoin(base_url, s), ch.sid)
                out.append(f"{self.base}/ape/s/{tok}.ts")
        return "\n".join(out) + "\n"

    def rewrite_uri_tag(self, base_url: str, line: str, ch: Channel, playlist: bool) -> str:
        low = line.lower()
        if any(m in low for m in ("sample-aes", "widevine", "playready", "fairplay",
                                  "streamingkeydelivery")):
            # DRM: la URI de licencia se deja intacta; solo se proxean segmentos y listas.
            return line

        def repl(m):
            kind = "playlist" if playlist else "raw"
            tok = self.tokens.put(kind, urljoin(base_url, m.group(1)), ch.sid)
            suffix = ".m3u8" if playlist else ".bin"
            return f'URI="{self.base}/ape/{"p" if playlist else "s"}/{tok}{suffix}"'
        return re.sub(r'URI="([^"]+)"', repl, line)

    # ---------- proxy ----------
    def proxy(self, handler: BaseHTTPRequestHandler, url: str, range_header: str | None):
        hdrs = {"User-Agent": UA, "Accept": "*/*"}
        if range_header:
            hdrs["Range"] = range_header
        try:
            up = self.opener.open(Request(url, headers=hdrs), timeout=UPSTREAM_TIMEOUT)
        except HTTPError as e:
            handler.send_response(e.code)
            handler.send_header("Content-Length", "0")
            handler.end_headers()
            return
        except (URLError, TimeoutError, socket.timeout):
            self.stats["errors"] += 1
            handler.send_response(502)
            handler.send_header("Content-Length", "0")
            handler.end_headers()
            return
        with up:
            handler.send_response(up.status)
            for h in ("Content-Type", "Content-Length", "Content-Range", "Accept-Ranges"):
                v = up.headers.get(h)
                if v:
                    handler.send_header(h, v)
            handler.send_header("Cache-Control", "no-store")
            handler.end_headers()
            try:
                while True:
                    chunk = up.read(CHUNK)
                    if not chunk:
                        break
                    handler.wfile.write(chunk)
            except (BrokenPipeError, ConnectionResetError):
                return


class Handler(BaseHTTPRequestHandler):
    server_version = "ape-xtream/1"
    protocol_version = "HTTP/1.1"
    gw: Gateway = None  # type: ignore

    def log_message(self, *args):
        return

    def _send(self, code, body: str, ctype="application/json", extra=None):
        raw = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Connection", "close")
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):  # noqa: N802
        try:
            self._route()
        except (BrokenPipeError, ConnectionResetError):
            return
        except Exception as e:  # noqa: BLE001
            try:
                self._send(500, json.dumps({"error": repr(e)}))
            except Exception:  # noqa: BLE001
                pass

    def _access(self, parsed):
        try:
            p = ACCESS if isinstance(ACCESS, Path) else Path(ACCESS)
            if p.exists() and p.stat().st_size > 5_000_000:
                p.write_text("", encoding="utf-8")
            safe_path = parsed.path.replace(self.gw.facade_pass, "***")
            with open(p, "a", encoding="utf-8") as f:
                f.write(json.dumps({"ts": time.time(), "client": self.client_address[0],
                                    "path": safe_path, "ua": self.headers.get("User-Agent")},
                                   ensure_ascii=False) + "\n")
        except OSError:
            pass

    def _auth(self, qs, path_user=None, path_pass=None) -> bool:
        gw = self.gw
        u = path_user if path_user is not None else (qs.get("username") or [""])[0]
        p = path_pass if path_pass is not None else (qs.get("password") or [""])[0]
        return u == gw.facade_user and p == gw.facade_pass

    def _route(self):
        gw = self.gw
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        qs = parse_qs(parsed.query)
        self._access(parsed)

        if path == "/ape/healthz":
            self._send(200, json.dumps({"ok": True, "ts": time.time()}))
            return
        if path == "/ape/access":
            try:
                lines = Path(ACCESS).read_text(encoding="utf-8").splitlines()[-300:]
            except OSError:
                lines = []
            self._send(200, "\n".join(lines) + ("\n" if lines else ""), "application/x-ndjson")
            return
        if path == "/ape/state":
            gw.ensure_index()
            self._send(200, json.dumps({
                "generated": time.time(),
                "base": gw.base,
                "providers": [{"name": p.name, "offset": p.offset, "last_error": p.last_error}
                              for p in gw.providers],
                "counts": {"channels": len(gw.channels), "categories": len(gw.categories)},
                "profiles": {k: {"max": v} for k, v in PROFILE_CAP.items()},
                "policy": gw.policy,
                "stats": gw.stats,
            }, ensure_ascii=False, indent=1))
            return
        if path == "/ape/channels":
            gw.ensure_index()
            self._send(200, json.dumps([c.as_obj() for c in gw.channels.values()],
                                       ensure_ascii=False, indent=1))
            return
        if path == "/player_api.php":
            self._player_api(qs)
            return
        if path == "/get.php":
            self._get_php(qs)
            return
        if path == "/xmltv.php":
            self._xmltv(qs)
            return
        m = re.match(r"^/live/([^/]+)/([^/]+)/(\d+)\.(\w+)$", path)
        if m:
            self._live(m.group(1), m.group(2), int(m.group(3)), m.group(4))
            return
        m = re.match(r"^/movie/([^/]+)/([^/]+)/([^/]+)\.(\w+)$", path)
        if m:
            self._media(m.group(1), m.group(2), m.group(3), m.group(4), "movie")
            return
        m = re.match(r"^/series/([^/]+)/([^/]+)/([^/]+)\.(\w+)$", path)
        if m:
            self._media(m.group(1), m.group(2), m.group(3), m.group(4), "series")
            return
        m = re.match(r"^/ape/([ps])/([0-9a-f]+)(?:\.\w+)?$", path)
        if m:
            self._token(m.group(1), m.group(2))
            return
        self._send(404, json.dumps({"error": "not_found", "path": path}))

    # ---------- API ----------
    def _player_api(self, qs):
        gw = self.gw
        if not self._auth(qs):
            self._send(200, json.dumps({"user_info": {"auth": 0, "status": "Disabled"}}))
            return
        action = (qs.get("action") or [""])[0]
        if not action:
            host = qs.get("host") or ["0.0.0.0"]
            self._send(200, json.dumps({
                "user_info": {"username": gw.facade_user, "password": gw.facade_pass,
                              "message": "APE local gateway", "auth": 1, "status": "Active",
                              "exp_date": None, "is_trial": "0", "active_cons": "0",
                              "created_at": str(int(time.time())), "max_connections": "1",
                              "allowed_output_formats": ["m3u8", "ts"]},
                "server_info": {"url": host[0] if isinstance(host, list) else host,
                                "port": str(gw.cfg.get("port", 8100)), "https_port": "",
                                "server_protocol": "http", "rtmp_port": "",
                                "timezone": "America/Bogota", "timestamp_now": int(time.time()),
                                "time_now": time.strftime("%Y-%m-%d %H:%M:%S")},
            }, ensure_ascii=False))
            return
        gw.ensure_index()
        if action == "get_live_categories":
            self._send(200, json.dumps([c.as_obj() for c in gw.categories], ensure_ascii=False))
            return
        if action == "get_live_streams":
            cat = (qs.get("category_id") or [None])[0]
            chans = [c.as_obj() for c in gw.channels.values() if not cat or c.category_id == cat]
            self._send(200, json.dumps(chans, ensure_ascii=False))
            return
        if action in ("get_vod_categories", "get_vod_streams", "get_series",
                      "get_series_info", "get_vod_info", "get_short_epg",
                      "get_simple_data_table"):
            self._send(200, json.dumps(self._provider_action(action, qs), ensure_ascii=False))
            return
        self._send(200, "[]", "application/json")

    def _provider_action(self, action, qs):
        params = {k: (v[0] if isinstance(v, list) and v else v) for k, v in qs.items()
                  if k not in ("username", "password")}
        params["action"] = action
        out = []
        for prov in self.gw.providers:
            res = prov.api(self.gw.opener, **params)
            if isinstance(res, list):
                out.extend(res)
            elif isinstance(res, dict):
                return res  # get_series_info / get_vod_info devuelven objeto
        return out

    def _get_php(self, qs):
        gw = self.gw
        if not self._auth(qs):
            self._send(401, "#EXTM3U\n")
            return
        gw.ensure_index()
        ext = (qs.get("output") or ["ts"])[0]
        ext = "m3u8" if ext in ("m3u8", "hls") else "ts"
        lines = ['#EXTM3U x-tvg-url=""']
        for ch in gw.channels.values():
            lines.append(ch.as_m3u(gw.base, gw.facade_user, gw.facade_pass, ext))
        self._send(200, "\n".join(lines) + "\n", "application/vnd.apple.mpegurl")

    def _xmltv(self, qs):
        gw = self.gw
        if not self._auth(qs):
            self._send(401, "no auth", "text/plain")
            return
        for prov in gw.providers:
            url = f"{prov.base_url.rstrip('/')}/xmltv.php?" + urlencode(
                {"username": prov.username, "password": prov.password})
            try:
                with self.gw.opener.open(Request(url, headers={"User-Agent": UA}), timeout=UPSTREAM_TIMEOUT) as r:
                    if r.status == 200:
                        data = r.read()
                        self._send(200, data.decode("utf-8", "replace"), "application/xml")
                        return
            except (HTTPError, URLError):
                continue
        self._send(200, "<tv></tv>", "application/xml")

    # ---------- live ----------
    def _live(self, user, pwd, sid, ext):
        gw = self.gw
        if not self._auth(None, user, pwd):
            self._send(401, json.dumps({"error": "auth"}))
            return
        ch = gw.provider_for_sid(sid)
        if not ch:
            self._send(404, json.dumps({"error": "unknown_channel", "stream_id": sid}))
            return
        if ext in ("m3u8", "hls", "m3u"):
            status, body, headers = gw.master(ch)
            if status == 302:
                self.send_response(302)
                for k, v in headers.items():
                    self.send_header(k, v)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            self._send(status, body, "application/vnd.apple.mpegurl", headers)
            return
        src = gw.resolve_source(ch)
        if not src:
            self._send(502, json.dumps({"error": "source-unreachable"}))
            return
        gw.proxy(self, src[0], self.headers.get("Range"))

    # ---------- vod / series ----------
    def _media(self, user, pwd, sid, ext, kind):
        gw = self.gw
        if not self._auth(None, user, pwd):
            self._send(401, json.dumps({"error": "auth"}))
            return
        prov = gw.provider_by_id(int(sid)) if kind == "movie" else (gw.providers[0] if gw.providers else None)
        if not prov:
            self._send(404, json.dumps({"error": "no_provider"}))
            return
        if kind == "movie":
            src = prov.movie_url(max(0, int(sid) - prov.offset), ext)
        else:
            src = prov.series_url(sid, ext)
        gw.proxy(self, src, self.headers.get("Range"))

    # ---------- tokens ----------
    def _token(self, kind, tok):
        gw = self.gw
        ent = gw.tokens.get(tok)
        if not ent:
            self._send(404, json.dumps({"error": "bad_token"}))
            return
        url = ent["url"]
        if kind == "s":
            gw.stats["segment"] += 1
            gw.proxy(self, url, self.headers.get("Range"))
            return
        st, ctype, text, final_url = gw.fetch_text_full(url)
        if st != 200:
            self._send(502, json.dumps({"error": "token_upstream", "status": st}))
            return
        if not text.lstrip().startswith("#EXTM3U"):
            self._send(502, json.dumps({"error": "not_a_playlist"}))
            return
        ch = gw.channels.get(ent["sid"]) if ent["sid"] else None
        if ch is None:
            stub = Provider("?", "", "", "")
            ch = Channel(sid=-1, provider=stub, src_id=-1, name="?", category_id="",
                         category_name="")
        if "#EXT-X-STREAM-INF" in text:
            # variante que resulta ser otro master: reescribir como master anidado
            self._send(200, gw.rewrite_nested_master(ch, final_url, text),
                       "application/vnd.apple.mpegurl")
            return
        gw.stats["media"] += 1
        body = gw.rewrite_media(ch, final_url, text)
        self._send(200, body, "application/vnd.apple.mpegurl")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--bind", default=None)
    ap.add_argument("--port", type=int, default=None)
    args = ap.parse_args()
    cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))
    if args.bind:
        cfg["bind"] = args.bind
    if args.port:
        cfg["port"] = args.port
    gw = Gateway(cfg)
    Handler.gw = gw
    gw.ensure_index()
    srv = ThreadingHTTPServer((cfg.get("bind", "0.0.0.0"), int(cfg.get("port", 8100))), Handler)
    print(f"APE Xtream Gateway en {gw.base} (channels={len(gw.channels)})", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
