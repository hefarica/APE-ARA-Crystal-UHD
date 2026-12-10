#!/usr/bin/env python3
"""Regresión de emisión — directiva v1.3 §16.2 D2: la etiqueta no se emite.

Regla de médula (docs/QUALITY-DIRECTIVE.md v1.3):

  "ningún resolver, lista o módulo emite `#EXTVLCOPT:video-filter` para OTT; es
   correo muerto. El LAB v9.5.0 guarda cadenas `vlcopt.video-filter` como
   plantilla de referencia de dialecto, no como entrega."

A5/t7 midió que OTT 1.7.6.1 descarta `#EXTVLCOPT:video-filter` en el parser
(lista blanca de 4 claves) y que `#KODIPROP` es otra lista cerrada. Por eso el
guardián falla si una salida *generada* lleva:

  V1  una directiva `#EXTVLCOPT:video-filter` (cualquier caja/separador);
  V2  el literal `video-filter` como instrucción ejecutable (opción suelta,
      clave de un payload JSON o valor de directiva);
  V3  una línea `#KODIPROP` con clave de vídeo (video*, *filter*, shader,
      deinterlace, postproc, avfilter, scale, tonemap, cadenas libavfilter);
  V4  (resolver PHP, sin runtime en este host) cualquier literal
      `#EXTVLCOPT:<clave>` fuera de la lista blanca del parser de OTT
      {http-origin, http-referrer, http-user-agent, sub-file}, o una clave
      dinámica que no se pueda demostrar.

NO cuentan como emisión (son referencia, no entrega) y por eso no se escanean:

  - lab/LAB_Maestro_APE_ARA_Crystal_UHD_v9.5.0_OMEGA_CRYSTAL_UPSCALE.json
    (plantilla histórica de dialecto, 2.2 MB de cadenas de referencia);
  - docs/ y server/APE-Fusion-Premium-OTT-API.json (documentación/referencia);
  - tools/omega/intake.py (intake OMEGA: preserva la cadena como referencia).

Superficies que el test genera y escanea de verdad:

  1. fragmento maestro: 12 perfiles x {master, media-only, provider_ts} con y
     sin cabecera (server/channel_master.py);
  2. fragmento del bridge por token HMAC (server/channel_bridge.py), incluido el
     fail-closed 503 que no emite nada;
  3. respuestas JSON del bridge: state, channels, slots, profiles, align,
     channel, matrix, token (las mismas que proxyfica server/server.py);
  4. catálogo interno M3U (server/xtream_catalog.py, render_m3u);
  5. respuestas HTTP reales del Handler del bridge (bytes servidos, no dicts);
  6. resolver PHP: guardián estático obligatorio sobre los literales de etiqueta
     emitidos y, cuando hay un intérprete (`APE_PHP_BIN` o `php` en PATH), render
     real de `ape_fragment()` para los 12 perfiles y escaneo del fragmento. En
     este host la evidencia s3 usó PHP 8.3.37 (ver work/visual-policy/evidence/s3/).

Uso:
    python tests/test-no-video-filter-emission.py
"""

from __future__ import annotations

import functools
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "server"))

import channel_bridge as cb  # noqa: E402
import channel_master as cm  # noqa: E402
import xtream_catalog as xc  # noqa: E402

# Lista blanca medida del parser de OTT 1.7.6.1 (A5/t7). Cualquier otra clave
# EXTVLCOPT es correo muerto y no debe emitirse.
EXTVLCOPT_WHITELIST = frozenset(
    {"http-origin", "http-referrer", "http-user-agent", "sub-file"})

VIDEO_FILTER = re.compile(r"video[._-]?filter", re.IGNORECASE)
TAG_LINE = re.compile(r"^\s*#(?P<tag>EXTVLCOPT|KODIPROP)\s*:(?P<body>.*)$")
OPTION_LINE = re.compile(r"^\s*:?(?P<key>[A-Za-z][\w.\-]*)\s*=(?P<value>.*)$")
DIRECTIVE_PREFIX = re.compile(r"^\s*#?(?:EXTVLCOPT|KODIPROP)\s*:", re.IGNORECASE)
BARE_VIDEO_FILTER = re.compile(r"^\s*:?\s*video[._-]?filter\s*=", re.IGNORECASE)
# Quoted tag literal in executable source (PHP/Python/JS string, not a comment).
QUOTED_TAG = re.compile(
    r"(?P<quote>['\"])#(?P<tag>EXTVLCOPT|KODIPROP):(?P<body>[^'\"]*)(?P=quote)")

VIDEO_KEY_HINTS = (
    "video", "filter", "shader", "deinterlac", "deint", "postproc", "avfilter",
    "scale", "tonemap", "nlmeans", "hqdn3d", "bwdif", "unsharp", "gradfun",
    "atadenoise", "minterpolate", "zscale",
)

# Fuentes que pueden emitir una directiva hacia un reproductor. Se excluyen
# tests/ (fixtures y aserciones), lab/ (referencia histórica), docs/ y los JSON
# de datos/referencia: no son emisores.
EMITTER_GLOBS = (
    "server/*.py",
    "vps/**/*.php",
    "tools/**/*.py",
    "reference/*.cjs",
    "grain-x/server/*.js",
    "grain-x/tools/*.js",
)

LAB_REFERENCE = ROOT / "lab" / "LAB_Maestro_APE_ARA_Crystal_UHD_v9.5.0_OMEGA_CRYSTAL_UPSCALE.json"
RESOLVER = ROOT / "vps" / "production_mirror" / "resolve.php"

MASTER = """#EXTM3U
#EXT-X-STREAM-INF:BANDWIDTH=8000000,RESOLUTION=3840x2160,CODECS="hvc1.2.4.L153",FRAME-RATE=60.000
v4k.m3u8
#EXT-X-STREAM-INF:BANDWIDTH=5200000,RESOLUTION=1920x1080,CODECS="avc1.640028",FRAME-RATE=60.000
v1080avc.m3u8
#EXT-X-STREAM-INF:BANDWIDTH=4000000,RESOLUTION=1920x1080,CODECS="av01.0.08M.08",FRAME-RATE=60.000
v1080av1.m3u8
#EXT-X-STREAM-INF:BANDWIDTH=2500000,RESOLUTION=1280x720,CODECS="avc1.4d401f",FRAME-RATE=30.000
v720.m3u8
#EXT-X-STREAM-INF:BANDWIDTH=9000000,RESOLUTION=7680x4320,CODECS="hvc1",FRAME-RATE=30.000
v8k.m3u8
"""

MEDIA = """#EXTM3U
#EXT-X-VERSION:3
#EXT-X-TARGETDURATION:2
#EXTINF:2.000,
seg0.ts
#EXTINF:2.000,
seg1.ts
"""

BASE = "https://provider.example/live/u/p/1090736.m3u8"
CHANNEL = cm.Channel("principal-1090736", "principal", 1090736,
                     "COL| TELE CARIBE FHD", "COL| COLOMBIA", "", "principal-1090736")
HEADERS = {"User-Agent": "OTT Navigator/1.7.6.1", "Referer": "https://provider.example/",
           "Origin": "https://provider.example"}
BUFFER = {"network-caching": 105000, "live-caching": 105000}
LOCAL_TOKEN = "l" * 32


# --------------------------------------------------------------------------
# Scanner
# --------------------------------------------------------------------------
def _tag_key(body: str) -> str:
    return re.split(r"[=:]", body.strip(), 1)[0].strip().lower()


def _kodiprop_video(body: str) -> bool:
    low = body.lower()
    return any(hint in low for hint in VIDEO_KEY_HINTS)


def _directive_video(value: str) -> bool:
    """True only when the string starts a player instruction naming the filter."""
    value = value.strip()
    if not value or not VIDEO_FILTER.search(value):
        return False
    return bool(DIRECTIVE_PREFIX.match(value) or BARE_VIDEO_FILTER.match(value))


def scan_text(text: str) -> list[str]:
    """Inspect an emitted M3U-ish payload line by line."""
    found: list[str] = []
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line:
            continue
        tag = TAG_LINE.match(line)
        if tag:
            name = tag.group("tag").upper()
            body = tag.group("body").strip()
            if name == "EXTVLCOPT" and VIDEO_FILTER.search(body):
                found.append(f"V1/V2 line {lineno}: {line[:160]}")
            elif name == "KODIPROP" and _kodiprop_video(body):
                found.append(f"V3 line {lineno}: {line[:160]}")
            continue
        if line.startswith("#"):
            # Reference/annotation lines (EXTINF names, EXT-X-*, ...) are not
            # executable option instructions; only the tags above are.
            continue
        option = OPTION_LINE.match(line)
        if option and VIDEO_FILTER.search(option.group("key")):
            found.append(f"V2 line {lineno}: {line[:160]}")
    return found


def scan_json(node, path: str = "$") -> list[str]:
    """Inspect an emitted JSON payload: directive keys and directive strings."""
    found: list[str] = []
    if isinstance(node, dict):
        for key, value in node.items():
            name = str(key)
            if VIDEO_FILTER.search(name):
                found.append(f"V2 key {path}.{name}")
            found.extend(scan_json(value, f"{path}.{name}"))
    elif isinstance(node, list):
        for index, value in enumerate(node):
            found.extend(scan_json(value, f"{path}[{index}]"))
    elif isinstance(node, str):
        if _directive_video(node):
            found.append(f"V2 value {path}: {node[:160]}")
    return found


def scan_payload(payload) -> list[str]:
    if isinstance(payload, (dict, list)):
        return scan_json(payload)
    return scan_text(str(payload))


def scan_quoted_tags(text: str) -> list[str]:
    """Static guard for executable source: quoted `#TAG:` literals."""
    found: list[str] = []
    for match in QUOTED_TAG.finditer(text):
        name = match.group("tag").upper()
        body = match.group("body").strip()
        if name == "EXTVLCOPT":
            key = _tag_key(body)
            if not key:
                found.append(f"V4 dynamic EXTVLCOPT key: {match.group(0)[:160]}")
            elif key not in EXTVLCOPT_WHITELIST:
                found.append(f"V4 EXTVLCOPT key outside OTT allowlist: {match.group(0)[:160]}")
            elif VIDEO_FILTER.search(body):
                found.append(f"V1/V2 video-filter in EXTVLCOPT: {match.group(0)[:160]}")
        elif _kodiprop_video(body):
            found.append(f"V3 KODIPROP video key: {match.group(0)[:160]}")
    return found


def emitter_sources() -> list[pathlib.Path]:
    paths: set[pathlib.Path] = set()
    for pattern in EMITTER_GLOBS:
        paths.update(p for p in ROOT.glob(pattern) if p.is_file())
    return sorted(paths)


# --------------------------------------------------------------------------
# Generated surfaces (real emitters, offline)
# --------------------------------------------------------------------------
@functools.lru_cache(maxsize=1)
def master_surfaces() -> dict[str, str]:
    """Exercise channel_master.fragment() across the real delivery shapes."""
    profiles = cm.profiles()
    parsed_master = cm.parse_master(MASTER, BASE)
    parsed_media = cm.parse_master(MEDIA, BASE)
    out: dict[str, str] = {}
    for pid, profile in profiles.items():
        recipe = cm.assemble(CHANNEL, profile, parsed_master,
                             headers=HEADERS, buffer=BUFFER)
        if recipe.status == "ASSEMBLED":
            out[f"master/{pid}/header"] = cm.fragment(recipe, BASE, header=True)
            out[f"master/{pid}/body"] = cm.fragment(recipe, BASE, header=False)
        recipe = cm.assemble(CHANNEL, profile, parsed_media,
                             headers=HEADERS, buffer=BUFFER)
        assert recipe.status == "ASSEMBLED", (pid, recipe.status)
        out[f"media/{pid}"] = cm.fragment(recipe, BASE)
    ts_recipe = cm.assemble(CHANNEL, profiles["P3"], parsed_master,
                            headers=HEADERS, buffer=BUFFER,
                            media_status=403, ts_status=200)
    assert ts_recipe.source == "provider_ts", ts_recipe.source
    out["provider_ts/P3"] = cm.fragment(
        ts_recipe, "https://provider.example/live/u/p/1090736.ts")
    return out


@functools.lru_cache(maxsize=1)
def catalogue_surface() -> str:
    """Exercise xtream_catalog.render_m3u() (internal catalogue playlist)."""
    entries = [
        xc.Entry(account="principal", stream_id=1001,
                 name="COL| TELE CARIBE FHD", group="COL| COLOMBIA",
                 tvg_id="principal-1001", logo="",
                 url="http://provider.example/live/u/p/1001.m3u8"),
        xc.Entry(account="principal", stream_id=2002, name="APE LAB MEDIA",
                 group="COL| COLOMBIA", tvg_id="principal-2002", logo="",
                 url="http://provider.example/live/u/p/2002.m3u8"),
    ]
    catalog = xc.Catalog(entries=entries, accounts_ok=["principal"])
    return xc.render_m3u(catalog)


class Clock:
    def __init__(self, value: float = 1000.0):
        self.value = value

    def __call__(self) -> float:
        return self.value


class FakeSource:
    """Deterministic provider fixture: no network leaves the process."""

    def __init__(self):
        self.entries = [
            xc.Entry(account="principal", stream_id=1001,
                     name="COL| TELE CARIBE FHD", group="COL| COLOMBIA",
                     tvg_id="principal-1001", logo="",
                     url="http://provider.example/live/u/p/1001.m3u8"),
            xc.Entry(account="principal", stream_id=2002, name="APE LAB MEDIA",
                     group="COL| COLOMBIA", tvg_id="principal-2002", logo="",
                     url="http://provider.example/live/u/p/2002.m3u8"),
        ]
        self.segment_status = 200
        self.ts_status = 0

    def fetch_account(self, account):
        return list(self.entries)

    def manifest(self, url, timeout):
        if url.endswith("/1001.m3u8"):
            return 200, MASTER
        if url.endswith("/2002.m3u8"):
            return 200, MEDIA
        if re.search(r"/v(4k|1080avc|1080av1|720|8k)\.m3u8$", url):
            return 200, MEDIA
        return 404, ""

    def segment(self, url, timeout):
        return self.segment_status if url.endswith("seg0.ts") else 403

    def ts(self, url, timeout):
        return self.ts_status


class BridgeHarness:
    """A real Bridge + Handler on loopback fixtures; no provider, no VPS."""

    def __init__(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="ape-emission-")
        self.dir = pathlib.Path(self.tmp.name)
        registry = self.dir / "registry.json"
        registry.write_text(json.dumps({
            "schema": "ape.xtream.accounts/1",
            "accounts": [{"id": "principal", "label": "Proveedor principal",
                          "base_url": "http://provider.example", "username": "u",
                          "password": "p", "enabled": True, "output": "m3u8"}],
        }), encoding="utf-8")
        self.key = self.dir / "key"
        self.key.write_bytes(b"k" * 32)
        local = self.dir / "local.token"
        local.write_text(LOCAL_TOKEN, encoding="utf-8")
        self.clock = Clock()
        self.source = FakeSource()
        self.bridge = cb.Bridge(
            registry, key_file=self.key, local_file=local,
            fetch_account=self.source.fetch_account,
            fetch_manifest=self.source.manifest,
            fetch_segment=self.source.segment,
            fetch_ts=self.source.ts,
            clock=self.clock, floor=1)

    def close(self):
        self.tmp.cleanup()

    def fragments(self) -> dict[str, str]:
        self.bridge.ensure_sync()
        out: dict[str, str] = {}
        for tvg_id in ("principal-1001", "principal-2002"):
            channel = self.bridge.channels[tvg_id]["channel"]
            for pid in cm.PROFILE_IDS:
                token = cm.mint_token(self.bridge.key, channel, pid,
                                      ttl=300, now=self.clock.value)
                try:
                    out[f"bridge/{tvg_id}/{pid}"] = self.bridge.fragment(token)
                except cb.BridgeError as exc:
                    # Fail-closed: an unassemblable profile emits no bytes.
                    assert exc.status == 503, (tvg_id, pid, exc.status)
        return out

    def json_documents(self) -> dict[str, dict]:
        return {
            "state": self.bridge.state(),
            "channels": self.bridge.channels_page(0, 50),
            "slots": self.bridge.slots(),
            "profiles": self.bridge.profile_catalog(),
            "align": self.bridge.alignment(),
            "channel": self.bridge.channel_recipe("principal-1001", "P3"),
            "matrix": self.bridge.matrix(["principal-1001", "principal-2002"],
                                         ["P1", "P3"]),
            "token": self.bridge.token("principal-2002", "P3"),
        }

    def http_bodies(self) -> dict[str, str]:
        server = ThreadingHTTPServer(("127.0.0.1", 0), cb.Handler)
        server.daemon_threads = True
        server.bridge = self.bridge
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        port = server.server_address[1]

        def get(path: str, auth: bool = False) -> str:
            headers = {"X-APE-Bridge-Token": LOCAL_TOKEN} if auth else {}
            request = urllib.request.Request(f"http://127.0.0.1:{port}{path}",
                                             headers=headers)
            with urllib.request.urlopen(request, timeout=10) as response:
                return response.read().decode("utf-8")

        try:
            token = self.bridge.token("principal-2002", "P3")["url"].rsplit("/", 1)[-1]
            return {
                "http/fragment": get(f"/ch/{token}"),
                "http/state": get("/state", auth=True),
                "http/channels": get("/channels?offset=0&limit=10", auth=True),
                "http/slots": get("/slots", auth=True),
                "http/profiles": get("/profiles", auth=True),
                "http/align": get("/align", auth=True),
                "http/channel": get("/channel/principal-1001?p=P3", auth=True),
                "http/matrix": get("/matrix?ids=principal-1001&profiles=P1,P3",
                                   auth=True),
                "http/token": get("/token/principal-2002?p=P3", auth=True),
            }
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)


# --------------------------------------------------------------------------
# Tests
# --------------------------------------------------------------------------
class ScannerPrecision(unittest.TestCase):
    """The scanner is falsifiable and does not flag names or reference metadata."""

    def test_synthetic_emissions_are_detected(self):
        cases = {
            "V1 EXTVLCOPT tag": "#EXTM3U\n#EXTVLCOPT:video-filter=bwdif\nhttp://p.example/a.ts\n",
            "V1 EXTVLCOPT spacing": "#EXTVLCOPT : Video-Filter=hqdn3d\n",
            "V2 bare option": "video-filter=nlmeans=s=3.0:p=7:r=15\n",
            "V2 vlc prefix": ":video-filter=unsharp\n",
            "V3 KODIPROP key": "#KODIPROP:video-filter=shader\n",
            "V3 KODIPROP nested": "#KODIPROP:inputstream.adaptive.video.deinterlace=1\n",
            "V2 JSON key": {"settings": {"video-filter": "bwdif"}},
            "V2 JSON directive": {"tag": "#EXTVLCOPT:video-filter=bwdif"},
            "V2 JSON kodiprop": {"tag": "#KODIPROP:video-filter=hqdn3d"},
            "V2 list of payloads": [{"ok": True}, {"filter": "bwdif"},
                                    {"video_filter": "on"}],
        }
        for label, payload in cases.items():
            with self.subTest(label=label):
                self.assertTrue(scan_payload(payload),
                                f"scanner is vacuous for {label}")

    def test_names_and_annotations_are_not_instructions(self):
        cases = {
            "channel name": "#EXTINF:-1,Video Filter HD\nhttp://p.example/a.ts\n",
            "channel json name": {"name": "Video Filter HD",
                                  "delivery": {"filters": "not_applied"}},
            "track attributes": ('#EXTINF:-1 video-track="3840x2160" '
                                 'bl-video-track="7680x4320",CANAL\n'
                                 "http://p.example/a.ts\n"),
            "allowed EXTVLCOPT": "#EXTVLCOPT:network-caching=105000\n",
            "allowed KODIPROP": "#KODIPROP:inputstream.adaptive.manifest_type=hls\n",
        }
        for label, payload in cases.items():
            with self.subTest(label=label):
                self.assertEqual(scan_payload(payload), [], label)


class MasterAndCatalogueEmissions(unittest.TestCase):
    """channel_master.fragment() and xtream_catalog.render_m3u() payloads."""

    def test_master_fragments_are_clean(self):
        surfaces = master_surfaces()
        self.assertGreaterEqual(len(surfaces), 30, "surface inventory too small")
        for name, text in surfaces.items():
            with self.subTest(surface=name):
                self.assertEqual(scan_payload(text), [],
                                 f"{name} emits a forbidden directive")
                self.assertEqual(text.count("#EXTINF"), 1,
                                 f"{name} is not a single-channel fragment")
        self.assertTrue(any("#EXTHTTP:" in text for text in surfaces.values()),
                        "headers path was not exercised")

    def test_provider_ts_fragment_declares_no_track(self):
        text = master_surfaces()["provider_ts/P3"]
        self.assertNotIn("video-track", text)
        self.assertEqual(scan_payload(text), [])

    def test_catalogue_playlist_is_clean(self):
        text = catalogue_surface()
        self.assertIn("#EXTM3U", text)
        self.assertEqual(text.count("#EXTINF"), 2)
        self.assertEqual(scan_payload(text), [],
                         "internal catalogue emits a forbidden directive")


class BridgeServerResponses(unittest.TestCase):
    """Bridge API surfaces: fragments, JSON documents and served HTTP bytes."""

    @classmethod
    def setUpClass(cls):
        cls.harness = BridgeHarness()
        cls.fragments = cls.harness.fragments()
        cls.documents = cls.harness.json_documents()
        cls.http = cls.harness.http_bodies()

    @classmethod
    def tearDownClass(cls):
        cls.harness.close()

    def test_bridge_fragments_are_clean(self):
        self.assertGreaterEqual(len(self.fragments), 20,
                                "token fragment path was not exercised")
        self.assertIn("video-track", "".join(self.fragments.values()))
        for name, text in self.fragments.items():
            with self.subTest(surface=name):
                self.assertEqual(scan_payload(text), [],
                                 f"{name} emits a forbidden directive")
                self.assertEqual(text.count("#EXTINF"), 1)

    def test_json_responses_are_clean(self):
        self.assertEqual(len(self.documents), 8)
        for name, document in self.documents.items():
            with self.subTest(surface=name):
                self.assertEqual(scan_payload(document), [],
                                 f"{name} emits a forbidden directive")
        self.assertEqual(self.documents["state"]["filters_applied"], False)
        self.assertIn("not_applied",
                      json.dumps(self.documents["align"], ensure_ascii=False))

    def test_http_bytes_are_clean(self):
        self.assertEqual(len(self.http), 9)
        self.assertIn("#EXTINF", self.http["http/fragment"])
        for name, body in self.http.items():
            with self.subTest(surface=name):
                self.assertEqual(scan_payload(body), [],
                                 f"{name} emits a forbidden directive")

    def test_surface_receipt(self):
        """Measurable inventory: the guard is not vacuous."""
        surfaces = {**{f"master:{k}": v for k, v in master_surfaces().items()},
                    "catalogue": catalogue_surface(),
                    **self.fragments, **self.documents, **self.http}
        violations = {name: scan_payload(text)
                      for name, text in surfaces.items() if scan_payload(text)}
        receipt = {"schema": "ape.s3.emission.scan/1",
                   "surfaces": len(surfaces),
                   "master_fragments": len(master_surfaces()),
                   "bridge_fragments": len(self.fragments),
                   "json_responses": len(self.documents),
                   "http_responses": len(self.http),
                   "violating_surfaces": len(violations)}
        print("S3-RECEIPT " + json.dumps(receipt, separators=(",", ":")))
        self.assertEqual(violations, {})
        self.assertGreaterEqual(receipt["surfaces"], 55)


def php_binary() -> str | None:
    """Optional PHP runtime for rendering; the static guard never depends on it."""
    configured = os.environ.get("APE_PHP_BIN")
    if configured:
        return configured if pathlib.Path(configured).is_file() else None
    return shutil.which("php")


class ResolverEmissionSource(unittest.TestCase):
    """PHP resolver: emitted EXTVLCOPT literals stay inside the OTT allowlist.

    The static guard is mandatory: it inspects the exact literals the emitter
    builds the tag list from, so a new key fails closed unless it is the measured
    allowlist. The runtime render lives in `ResolverRenderedFragment`.
    """

    @classmethod
    def setUpClass(cls):
        cls.source = RESOLVER.read_text(encoding="utf-8")
        # Strip comments so documentation/examples never count as emission.
        cls.code = re.sub(r"/\*.*?\*/", "", cls.source, flags=re.S)
        cls.code = re.sub(r"(?m)^\s*(?://|#(?!\[)).*$", "", cls.code)
        cls.tags = [(m.group("tag").upper(), m.group("body").strip())
                    for m in QUOTED_TAG.finditer(cls.code)]

    def test_resolver_emits_only_allowlisted_extvlcopt_keys(self):
        extvlcopt = [body for tag, body in self.tags if tag == "EXTVLCOPT"]
        self.assertEqual(len(extvlcopt), 3,
                         f"expected the 3 measured HTTP keys, found {extvlcopt}")
        for body in extvlcopt:
            with self.subTest(literal=body):
                key = _tag_key(body)
                self.assertIn(key, EXTVLCOPT_WHITELIST)
                self.assertIsNone(VIDEO_FILTER.search(body))
        self.assertEqual([body for tag, body in self.tags if tag == "KODIPROP"], [],
                         "the resolver must not emit #KODIPROP")
        self.assertEqual(scan_quoted_tags(self.code), [])

    def test_resolver_has_no_dynamic_extvlcopt_key(self):
        occurrences = len(re.findall(r"#EXTVLCOPT:", self.code))
        self.assertEqual(occurrences, len(
            [1 for tag, _ in self.tags if tag == "EXTVLCOPT"]),
            "an #EXTVLCOPT: tag is built outside a quoted literal")


class ResolverRenderedFragment(unittest.TestCase):
    """Render `ape_fragment()` with a real PHP runtime when one is available.

    The guard must also see bytes, not only literals. `APE_PHP_BIN` selects the
    interpreter explicitly; otherwise `php` on PATH is used. Without either, the
    static guard above still protects the resolver and this class reports a skip
    instead of pretending to have rendered.
    """

    PHP_DRIVER = """<?php
declare(strict_types=1);
define('APE_RESOLVE_NO_EXEC', true);
require getenv('APE_RESOLVE');
$out = [];
foreach (APE_TRACK as $profile => $track) {
    $out[$profile] = ape_fragment('https://provider.example/live/u/p/27.m3u8',
                                  $profile, 'CANAL UNO');
}
echo json_encode($out, JSON_UNESCAPED_SLASHES);
"""

    @classmethod
    def setUpClass(cls):
        cls.php = php_binary()
        cls.php_skip = ""
        if cls.php:
            try:
                probe = subprocess.run(
                    [cls.php, "-r", "echo PHP_MAJOR_VERSION,'.',PHP_MINOR_VERSION;"],
                    capture_output=True, text=True, timeout=30)
                version = (probe.stdout or "").strip()
                major = int(version.split(".", 1)[0]) if version else 0
                usable = probe.returncode == 0 and major >= 8
            except (OSError, ValueError, subprocess.SubprocessError):
                version, usable = "", False
            if not usable:
                cls.php_skip = (f"PHP {version or 'unknown'} cannot render the "
                                "resolver (requires PHP 8+); static guard still active")
                cls.php = None

    def test_rendered_fragments_are_clean_for_all_profiles(self):
        if not self.php:
            self.skipTest(self.php_skip or
                          "PHP runtime unavailable; static guard still active")
        with tempfile.TemporaryDirectory(prefix="ape-emission-php-") as tmp:
            driver = pathlib.Path(tmp) / "render.php"
            driver.write_text(self.PHP_DRIVER, encoding="utf-8")
            env = dict(os.environ, APE_RESOLVE=str(RESOLVER))
            proc = subprocess.run([self.php, str(driver)], capture_output=True,
                                  text=True, env=env, timeout=60)
            self.assertEqual(proc.returncode, 0, proc.stderr[-1200:])
            fragments = json.loads(proc.stdout)
        self.assertEqual(len(fragments), 12, "one rendered fragment per profile")
        for pid, text in fragments.items():
            with self.subTest(profile=pid):
                self.assertEqual(scan_payload(text), [],
                                 f"profile {pid} emits a forbidden directive")
                self.assertEqual(text.count("#EXTINF"), 1)
                self.assertEqual(text.count("#EXTVLCOPT:"), 3)
                self.assertNotIn("#KODIPROP", text)
                self.assertNotIn("video-filter", text.lower())
        receipt = {"schema": "ape.s3.php.render/1", "php": self.php,
                   "profiles": len(fragments), "violating_surfaces": 0}
        print("S3-PHP-RECEIPT " + json.dumps(receipt, separators=(",", ":")))


class EmitterSourceGuard(unittest.TestCase):
    """Static guard over every source that can build a player directive."""

    def test_no_emitter_source_builds_a_forbidden_tag(self):
        sources = emitter_sources()
        self.assertGreaterEqual(len(sources), 60, "emitter inventory too small")
        self.assertIn(RESOLVER, sources)
        offenders = {}
        for path in sources:
            text = path.read_text(encoding="utf-8", errors="replace")
            found = scan_quoted_tags(text)
            if found:
                offenders[str(path.relative_to(ROOT))] = found
        self.assertEqual(offenders, {}, f"forbidden emission literals: {offenders}")


class HistoricalReference(unittest.TestCase):
    """The LAB v9.5.0 reference stays intact and never becomes an emission."""

    def test_lab_reference_is_present_and_deliberately_not_scanned(self):
        self.assertTrue(LAB_REFERENCE.is_file())
        text = LAB_REFERENCE.read_text(encoding="utf-8")
        self.assertGreaterEqual(text.count("video-filter"), 20)
        # The reference would trip a naive scanner; the guard's inventory is
        # emitters only, so the historical template does not fail the test.
        self.assertTrue(scan_json(json.loads(text)))
        for path in emitter_sources():
            self.assertNotEqual(path, LAB_REFERENCE)
            self.assertFalse(LAB_REFERENCE.is_relative_to(path))
        self.assertFalse(LAB_REFERENCE.is_relative_to(ROOT / "server"))
        self.assertFalse(LAB_REFERENCE.is_relative_to(ROOT / "vps"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
