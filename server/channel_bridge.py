#!/usr/bin/env python3
"""APE Channel Bridge — root service that assembles channels x profiles.

Reads the Xtream account registry (0600 root), syncs the provider API
(read-only) and assembles delivery recipes with `channel_master`:

  GET /state                         accounts, channels, profiles, freshness
  GET /channels?offset=&limit=       channel objects (no credentials)
  GET /channel/<tvg_id>?p=P3         recipe + real probe (masked)
  GET /matrix?ids=&profiles=         channel x profile matrix
  GET /token/<tvg_id>?p=P3           opaque single-channel internal URL
  GET /ch/<token>.m3u8               single-channel fragment (HMAC token)

No lists, no media proxy, no re-encode, no credentials in responses or logs.
The LAB stage chains are reference metadata: delivery stays native.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import channel_master as cm
import xtream_catalog as xc

UA = "OTT Navigator/1.7.6.1 (Linux; Android 14)"
SCHEMA = "ape.channel.bridge.state/1"
DEFAULT_REGISTRY = Path(os.environ.get("APE_XTREAM_REGISTRY",
                                       "/var/lib/ape-ott-api/xtream-accounts.json"))
DEFAULT_LAB = Path(os.environ.get("APE_LAB", Path(__file__).with_name("LAB-Maestro-v9.4.2.json")))
DEFAULT_MASTER = Path(os.environ.get("APE_MASTER",
                                     Path(__file__).with_name("APE-Fusion-Premium-OTT-API.json")))
DEFAULT_KEY = Path(os.environ.get("APE_BRIDGE_KEY", "/etc/ape-channel-bridge.key"))
DEFAULT_LOCAL = Path(os.environ.get("APE_BRIDGE_LOCAL_TOKEN",
                                    "/etc/ape-channel-bridge.local.token"))
PUBLIC_BASE = os.environ.get("APE_PUBLIC_BASE", "https://iptv-ape.duckdns.org").rstrip("/")
SYNC_TTL = 300
FLOOR = 100
PROBE_TIMEOUT = 2.0
SEGMENT_TIMEOUT = 1.5
TS_TIMEOUT = 1.5
ASSEMBLY_TTL = 300
MAX_MANIFEST = 524288


class BridgeError(Exception):
    """Typed bridge failure with an HTTP status."""

    def __init__(self, status: int, reason: str):
        super().__init__(reason)
        self.status = status
        self.reason = reason


def _read_secret(path: Path, minimum: int = 16) -> bytes | None:
    try:
        raw = path.read_bytes().strip()
    except OSError:
        return None
    return raw if len(raw) >= minimum else None


def _first_segment(text: str) -> str | None:
    for raw in (text or "").splitlines():
        line = raw.strip()
        if line and not line.startswith("#"):
            return line
    return None


def _http_get(url: str, timeout: float, limit: int = MAX_MANIFEST) -> tuple:
    request = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        body = response.read(limit + 1)
        if len(body) > limit:
            raise BridgeError(502, "source body too large")
        return response.status, body.decode("utf-8", "replace")


def _http_segment(url: str, timeout: float) -> int:
    request = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*",
                                                   "Range": "bytes=0-1023"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            response.read(2048)
            return response.status
    except urllib.error.HTTPError as exc:
        return exc.code
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return 0


def _ts_url(url: str) -> str | None:
    """The provider single-TS endpoint next to a `.m3u8` URL (None otherwise)."""
    parts = urlsplit(url)
    path = parts.path.lower()
    if path.endswith(".ts"):
        return url
    if path.endswith(".m3u8"):
        return urllib.parse.urlunsplit((parts.scheme, parts.netloc,
                                        parts.path[:-5] + ".ts", parts.query, ""))
    return None


def _is_ts(url: str) -> bool:
    return urlsplit(url).path.lower().endswith(".ts")


def _http_ts(url: str, timeout: float) -> int:
    """Probe the single-TS endpoint: status only when the payload is MPEG-TS."""
    request = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*",
                                                   "Range": "bytes=0-1023"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read(2048)
            return response.status if body[:1] == b"\x47" else 0
    except urllib.error.HTTPError as exc:
        return exc.code
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return 0


class Bridge:
    def __init__(self, registry: Path = DEFAULT_REGISTRY, lab: Path = DEFAULT_LAB,
                 master: Path = DEFAULT_MASTER, key_file: Path = DEFAULT_KEY,
                 local_file: Path = DEFAULT_LOCAL, *,
                 fetch_account=None, fetch_manifest=None, fetch_segment=None,
                 fetch_ts=None, clock=time.time, floor: int = FLOOR):
        self.registry_path = Path(registry)
        self.lab_path = Path(lab)
        self.master_path = Path(master)
        self.key_file = Path(key_file)
        self.local_file = Path(local_file)
        self.fetch_account = fetch_account or xc.fetch_account
        self.fetch_manifest = fetch_manifest or _http_get
        self.fetch_segment = fetch_segment or _http_segment
        self.fetch_ts = fetch_ts or _http_ts
        self.clock = clock
        self.floor = floor
        self.profiles = cm.profiles(lab)
        self.buffers = self._load_buffers()
        self.lock = threading.RLock()
        self.accounts_ok: list = []
        self.accounts_error: list = []
        self.channels: dict = {}      # tvg_id -> {"channel": cm.Channel, "url": str}
        self.ordered: list = []
        self.by_stream: dict = {}     # (account, stream_id) -> tvg_id
        self.last_sync = 0.0
        self.last_error = ""
        self.assemblies: dict = {}    # (tvg_id, profile) -> (Recipe, source_url, expires)
        self.key = _read_secret(self.key_file, 16)
        self.local_token = _read_secret(self.local_file, 16)

    def _load_buffers(self) -> dict:
        try:
            doc = json.loads(self.master_path.read_text(encoding="utf-8"))
            table = {}
            for pid, row in (doc.get("profiles") or {}).items():
                settings = row.get("settings") or {}
                table[pid] = {"buffer_s": settings.get("bufferSeconds"),
                              "player_buffer_ms": settings.get("playerBuffer"),
                              "bitrate_mbps": settings.get("bitrate")}
            return table
        except (OSError, ValueError, TypeError):
            return {}

    # -- sync -------------------------------------------------------------
    def _sync(self) -> None:
        try:
            accounts = xc.load_registry(self.registry_path)
        except SystemExit as exc:
            self.last_error = f"registry: {exc}"
            self.accounts_ok, self.accounts_error = [], []
            return
        ok, error, channels, ordered, by_stream = [], [], {}, [], {}
        for account in accounts:
            if not account.enabled:
                continue
            try:
                entries = self.fetch_account(account) or []
            except Exception:
                entries = []
            if not entries:
                error.append(account.id)
                continue
            ok.append(account.id)
            for entry in entries:
                channel = cm.Channel(id=entry.tvg_id, account=account.id,
                                     stream_id=entry.stream_id, name=entry.name,
                                     group=entry.group, logo=entry.logo,
                                     tvg_id=entry.tvg_id)
                channels[channel.id] = {"channel": channel, "url": entry.url}
                ordered.append(channel.id)
                by_stream[(account.id, entry.stream_id)] = channel.id
        ordered.sort()
        if len(ordered) < self.floor:
            self.last_error = f"floor: {len(ordered)} < {self.floor}"
            if not self.channels:
                self.accounts_ok, self.accounts_error = ok, error
                self.ordered = []
            return
        self.channels, self.ordered, self.by_stream = channels, ordered, by_stream
        self.accounts_ok, self.accounts_error = ok, error
        self.last_error = ""
        self.assemblies.clear()

    def ensure_sync(self) -> None:
        now = self.clock()
        if self.ordered and now - self.last_sync < SYNC_TTL:
            return
        with self.lock:
            if self.ordered and now - self.last_sync < SYNC_TTL:
                return
            self._sync()
            self.last_sync = now

    # -- views ------------------------------------------------------------
    def state(self) -> dict:
        self.ensure_sync()
        lab = cm.load_lab(self.lab_path)
        now = self.clock()
        return {"schema": SCHEMA, "accounts_ok": list(self.accounts_ok),
                "accounts_error": list(self.accounts_error),
                "channels": len(self.ordered), "profiles": len(self.profiles),
                "lab": {"profiles": len(lab["profiles"]),
                        "stages": sum(len(p["stages"]) for p in lab["profiles"]),
                        "canvas_cells": lab["counts"]["canvas_cells"],
                        "norms": len(lab["norms_9_5_1"])},
                "last_sync_unix": int(self.last_sync),
                "sync_age_s": round(max(0.0, now - self.last_sync), 1) if self.last_sync else None,
                "last_error": self.last_error or None,
                "token_ready": bool(self.key),
                "local_token_ready": bool(self.local_token),
                "filters_applied": False,
                "delivery": "native_ott"}

    def channels_page(self, offset: int = 0, limit: int = 50) -> dict:
        self.ensure_sync()
        offset = max(0, int(offset))
        limit = min(200, max(1, int(limit)))
        rows = self.ordered[offset:offset + limit]
        return {"schema": "ape.channel.bridge.channels/1",
                "offset": offset, "limit": limit, "total": len(self.ordered),
                "channels": [self.channels[tvg]["channel"].as_obj() for tvg in rows]}

    def _entry(self, tvg_id: str) -> dict:
        self.ensure_sync()
        row = self.channels.get(tvg_id)
        if row is None:
            raise BridgeError(404, "channel unknown")
        return row

    def _headers(self, url: str) -> dict:
        parts = urlsplit(url)
        base = f"{parts.scheme}://{parts.netloc}" if parts.scheme else ""
        return {"User-Agent": UA, "Referer": base + "/", "Origin": base}

    def _dead_probe(self, started: float, status: int, reason: str,
                    url: str, segments: bool) -> dict:
        """Manifest unreadable: record it and probe the TS endpoint when enabled."""
        probe = {"at_unix": int(self.clock()), "manifest_status": status,
                 "ttfb_ms": round((time.perf_counter() - started) * 1000, 1),
                 "variants": 0, "media_only": False, "segments": 0,
                 "segment_status": None, "variant_manifest_status": None,
                 "ts_status": None, "error": reason}
        ts_url = _ts_url(url)
        if segments and ts_url:
            probe["ts_status"] = self.fetch_ts(ts_url, TS_TIMEOUT)
        return probe

    def _slot(self, profile, channel, measured_height=None) -> tuple:
        """Explicit profile unchanged; None resolves the channel's best slot."""
        slot = None
        if profile is None:
            if channel is None:
                raise BridgeError(400, "profile unknown")
            slot = cm.resolve_profile(channel, measured_height)
            profile = self.profiles.get(slot["profile"])
            if profile is None:
                raise BridgeError(503, "slot profile unavailable")
        return profile, slot

    def _probe(self, url: str, profile, *, segments: bool = True,
               channel=None) -> tuple:
        started = time.perf_counter()
        ts_url = _ts_url(url)
        if _is_ts(url):
            profile, slot = self._slot(profile, channel)
            probe = self._dead_probe(started, 0, "source is TS", url, segments)
            probe["error"] = None if cm.status_ok(probe["ts_status"]) else "ts unreachable"
            return cm.parse_master(""), probe, profile, slot
        status, text = 0, ""
        try:
            status, text = self.fetch_manifest(url, PROBE_TIMEOUT)
        except BridgeError as exc:
            profile, slot = self._slot(profile, channel)
            return (cm.parse_master(""),
                    self._dead_probe(started, exc.status, exc.reason, url, segments),
                    profile, slot)
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
            profile, slot = self._slot(profile, channel)
            return (cm.parse_master(""),
                    self._dead_probe(started, 0, type(exc).__name__, url, segments),
                    profile, slot)
        ttfb_ms = round((time.perf_counter() - started) * 1000, 1)
        parsed = cm.parse_master(text, url)
        measured = max((v.height for v in parsed.variants if v.height), default=None)
        profile, slot = self._slot(profile, channel, measured)
        probe = {"at_unix": int(self.clock()), "manifest_status": status,
                 "ttfb_ms": ttfb_ms, "variants": len(parsed.variants),
                 "media_only": parsed.media_only, "segments": parsed.segments,
                 "segment_status": None, "variant_manifest_status": None,
                 "ts_status": None, "error": None}
        if status != 200 or not text:
            probe["error"] = f"manifest HTTP {status}"
            if segments and ts_url:
                probe["ts_status"] = self.fetch_ts(ts_url, TS_TIMEOUT)
            return parsed, probe, profile, slot
        if not segments:
            return parsed, probe, profile, slot
        media_url, media_text = url, text
        if parsed.variants:
            variant = cm.select_variant(parsed.variants, profile)
            if variant is None:
                probe["error"] = "no variant within profile"
                return parsed, probe, profile, slot
            media_url = variant.uri
            try:
                vstatus, media_text = self.fetch_manifest(media_url, PROBE_TIMEOUT)
                probe["variant_manifest_status"] = vstatus
            except (BridgeError, urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
                probe["error"] = f"variant manifest: {type(exc).__name__}"
                if ts_url:
                    probe["ts_status"] = self.fetch_ts(ts_url, TS_TIMEOUT)
                return parsed, probe, profile, slot
        segment = _first_segment(media_text)
        if segment:
            probe["segment_status"] = self.fetch_segment(urljoin(media_url, segment),
                                                         SEGMENT_TIMEOUT)
        if ts_url and probe["segment_status"] is not None \
                and not cm.status_ok(probe["segment_status"]):
            probe["ts_status"] = self.fetch_ts(ts_url, TS_TIMEOUT)
        return parsed, probe, profile, slot

    def _recipe(self, tvg_id: str, profile_id, *, segments: bool) -> tuple:
        row = self._entry(tvg_id)
        profile = None
        if profile_id is not None:
            profile = self.profiles.get(profile_id)
            if profile is None:
                raise BridgeError(400, "profile unknown")
        parsed, probe, profile, slot = self._probe(row["url"], profile,
                                                   segments=segments,
                                                   channel=row["channel"])
        buffer = dict(self.buffers.get(profile.id) or {})
        recipe = cm.assemble(row["channel"], profile, parsed,
                             headers=self._headers(row["url"]), buffer=buffer,
                             media_status=probe.get("segment_status"),
                             ts_status=probe.get("ts_status"),
                             ts_native=_is_ts(row["url"]))
        probe_gate = cm.Gate("probe", "PASS" if cm.status_ok(probe.get("manifest_status")) else "N/D",
                             f"manifest HTTP {probe.get('manifest_status')} "
                             f"ttfb {probe.get('ttfb_ms')}ms")
        recipe.gates.append(probe_gate)
        if recipe.source == "provider_ts":
            stream_url = _ts_url(row["url"]) or row["url"]
        else:
            stream_url = recipe.variant.uri if recipe.variant else row["url"]
        return recipe, stream_url, probe, slot

    def channel_recipe(self, tvg_id: str, profile_id=None) -> dict:
        recipe, source_url, probe, slot = self._recipe(tvg_id, profile_id, segments=True)
        obj = recipe.as_obj()
        # The public recipe never carries the provider host: only the user agent.
        # The player-facing fragment (internal token URL) keeps the full headers.
        obj["headers"] = {"User-Agent": recipe.headers.get("User-Agent")}
        obj["probe"] = probe
        obj["source"] = recipe.source
        selection = dict(slot or {"profile": recipe.profile.id})
        selection["auto"] = slot is not None
        obj["selection"] = selection
        return obj

    def matrix(self, ids: list, profile_ids: list) -> dict:
        """Cells are per channel: by default each channel's own best slot."""
        self.ensure_sync()
        if not ids:
            total = len(self.ordered)
            n = min(10, total)
            ids = ([self.ordered[(i * (total - 1)) // max(1, n - 1)] for i in range(n)]
                   if n else [])
        auto = not profile_ids
        targets = [tvg_id for tvg_id in ids[:10] if tvg_id in self.channels]
        explicit = None if auto else self.profiles.get(profile_ids[0])
        probes = {}
        empty = (cm.parse_master(""), {"ttfb_ms": None, "manifest_status": None,
                                       "segment_status": None, "ts_status": None}, None, None)
        if not auto and explicit is None:
            for tvg_id in targets:
                probes[tvg_id] = empty
        else:
            # One manifest/segment/TS probe per channel, bounded and concurrent.
            with ThreadPoolExecutor(max_workers=min(4, max(1, len(targets)))) as pool:
                futures = {}
                for tvg_id in targets:
                    channel = self.channels[tvg_id]["channel"]
                    futures[pool.submit(self._probe, self.channels[tvg_id]["url"],
                                        explicit, segments=True, channel=channel)] = tvg_id
                for future, tvg_id in futures.items():
                    try:
                        probes[tvg_id] = future.result()
                    except Exception:  # noqa: BLE001 - a probe failure is N/D, never green
                        probes[tvg_id] = empty
        built = {}
        for tvg_id in targets:
            row = self.channels[tvg_id]
            parsed, probe, auto_profile, slot = probes[tvg_id]
            if auto:
                if auto_profile is None:
                    built[tvg_id] = {"channel": tvg_id, "cells": {},
                                     "error": "no slot"}
                    continue
                cell_ids = [auto_profile.id]
            else:
                cell_ids = profile_ids[:12]
            cells = {}
            for profile_id in cell_ids:
                profile = auto_profile if auto else self.profiles.get(profile_id)
                if profile is None:
                    cells[profile_id] = {"status": "N/D", "reason": "profile unknown"}
                    continue
                recipe = cm.assemble(row["channel"], profile, parsed,
                                     headers=self._headers(row["url"]),
                                     buffer=dict(self.buffers.get(profile.id) or {}),
                                     media_status=probe.get("segment_status"),
                                     ts_status=probe.get("ts_status"),
                                     ts_native=_is_ts(row["url"]))
                obj = recipe.as_obj()
                cells[profile_id] = {"status": obj["status"],
                                     "source": obj["delivery"]["source"],
                                     "delivery_height": obj["delivery"]["delivery_height"],
                                     "variant": obj["delivery"]["variant"],
                                     "ttfb_ms": probe.get("ttfb_ms"),
                                     "manifest_status": probe.get("manifest_status"),
                                     "segment_status": probe.get("segment_status"),
                                     "ts_status": probe.get("ts_status")}
            entry = {"channel": tvg_id, "cells": cells}
            if auto and slot:
                entry["selection"] = dict(slot, auto=True)
            built[tvg_id] = entry
        rows = [built.get(tvg_id) or {"channel": tvg_id, "cells": {},
                                      "error": "channel unknown"}
                for tvg_id in ids[:10]]
        return {"schema": "ape.channel.bridge.matrix/1", "auto": auto, "rows": rows}

    def token(self, tvg_id: str, profile_id=None) -> dict:
        row = self._entry(tvg_id)
        selection = None
        if profile_id is None:
            selection = cm.resolve_profile(row["channel"])
            profile_id = selection["profile"]
        elif profile_id not in self.profiles:
            raise BridgeError(400, "profile unknown")
        if not self.key:
            raise BridgeError(503, "token key unavailable")
        token = cm.mint_token(self.key, row["channel"], profile_id, ttl=300,
                              now=self.clock())
        doc = {"schema": "ape.channel.bridge.token/1",
               "channel": row["channel"].as_obj(), "profile": profile_id,
               "url": f"{PUBLIC_BASE}/ape/ch/{token}.m3u8",
               "ttl_s": 300, "expires_in_s": 300}
        if selection:
            doc["selection"] = dict(selection, auto=True)
        return doc

    def slots(self) -> dict:
        """Deterministic slot for every channel of the catalog (no network).

        Same catalog -> same digest. This is the idempotency receipt of the master:
        26.525 channels mapped to one of the 12 settings before any tuning.
        """
        self.ensure_sync()
        counts, premium, lines, sample = {}, 0, [], []
        total = len(self.ordered)
        step = max(1, total // 24)
        for idx, tvg_id in enumerate(self.ordered):
            channel = self.channels[tvg_id]["channel"]
            slot = cm.resolve_profile(channel)
            counts[slot["profile"]] = counts.get(slot["profile"], 0) + 1
            if slot["premium"]:
                premium += 1
            lines.append(f"{channel.id}|{slot['profile']}")
            if idx % step == 0 and len(sample) < 24:
                sample.append({"channel": channel.id, "name": channel.name,
                               "group": channel.group, **slot})
        digest = hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()
        settings = []
        for profile in self.profiles.values():
            settings.append({
                "id": profile.id, "name": profile.name, "class": profile.cls,
                "track": profile.track, "fps": profile.fps,
                "threshold": profile.threshold,
                "stages": list(profile.stages), "canvas": list(profile.canvas),
                "auto_reachable": profile.id in cm.ESCALATION,
                "channels": counts.get(profile.id, 0)})
        settings_digest = hashlib.sha256(
            json.dumps(settings, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        return {"schema": "ape.channel.bridge.slots/1", "channels": total,
                "profiles": len(self.profiles), "assigned": dict(sorted(counts.items())),
                "premium_channels": premium, "digest": digest,
                "settings_digest": settings_digest, "idempotent": True,
                "rules": [{"pattern": pattern, "profile": profile, "class": label}
                          for pattern, profile, label in cm.PROFILE_RULES],
                "premium_tokens": list(cm.PREMIUM_TOKENS),
                "settings": settings, "sample": sample}

    def profile_catalog(self) -> dict:
        lab = cm.load_lab(self.lab_path)
        settings = []
        for profile in self.profiles.values():
            settings.append({"id": profile.id, "name": profile.name,
                             "class": profile.cls, "track": profile.track,
                             "fps": profile.fps, "threshold": profile.threshold,
                             "stages": list(profile.stages),
                             "canvas": list(profile.canvas),
                             "auto_reachable": profile.id in cm.ESCALATION})
        digest = hashlib.sha256(
            json.dumps(settings, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        integrated = lab.get("integrated") or {}
        capacity = [{"profile": profile.id, "track": profile.track,
                     "fps": profile.fps, **cm.capacity_check(profile, lab)}
                    for profile in self.profiles.values()]
        return {"schema": "ape.channel.bridge.profiles/1",
                "count": len(settings),
                "version": lab.get("version"),
                "source": (lab.get("sources") or [{}])[-1],
                "codec_capacity": capacity,
                "variants_total": sum(len(p["stages"]) for p in settings),
                "canvas_cells": sum(len(p["canvas"]) for p in settings),
                "digest": digest, "idempotent": True,
                "ladder": [{"pattern": pattern, "profile": profile, "class": label}
                           for pattern, profile, label in cm.PROFILE_RULES],
                "premium_tokens": list(cm.PREMIUM_TOKENS),
                "premium_escalation": dict(cm.ESCALATION),
                "integrated": {
                    "codec_cascade": integrated.get("codec_cascade", []),
                    "premium_levels": integrated.get("premium_levels", []),
                    "decisions": integrated.get("decisions", []),
                    "gates": integrated.get("gates", [])},
                "profiles": settings}

    def alignment(self) -> dict:
        """Runtime receipt: the active master, the catalog map and the codec capacity.

        `document_aligned` checks the integrated master's counts; `codec_capacity`
        compares each profile target with the master's cascade tiers and names any
        gap instead of hiding it.
        """
        self.ensure_sync()
        lab = cm.load_lab(self.lab_path)
        slots = self.slots()
        catalog = self.profile_catalog()
        capacity, gaps = [], []
        for profile in self.profiles.values():
            check = cm.capacity_check(profile, lab)
            row = {"profile": profile.id, "track": profile.track,
                   "fps": profile.fps, **check}
            capacity.append(row)
            if not check["fits"]:
                gaps.append(row)
        counts = lab.get("counts") or {}
        return {"schema": "ape.channel.bridge.align/1",
                "at_unix": int(self.clock()),
                "lab": {"version": lab.get("version"),
                        "source": (lab.get("sources") or [{}])[-1],
                        "counts": counts,
                        "integrated": {k: len(v) for k, v in
                                       (lab.get("integrated") or {}).items()},
                        "profiles_digest": catalog["digest"]},
                "catalog": {"channels": slots["channels"],
                            "slots_digest": slots["digest"],
                            "settings_digest": slots["settings_digest"],
                            "assigned": slots["assigned"],
                            "premium_channels": slots["premium_channels"]},
                "codec_capacity": {"total": len(capacity),
                                   "fits": len(capacity) - len(gaps),
                                   "gaps": gaps},
                "document_aligned": (counts.get("profiles") == 12
                                     and counts.get("stage_variants") == 84
                                     and counts.get("canvas_cells") == 60
                                     and counts.get("norms") == 13),
                "delivery": {"filters": "not_applied", "source": "native_ott"}}

    def fragment(self, token: str) -> str:
        if not self.key:
            raise BridgeError(503, "token key unavailable")
        try:
            payload = cm.verify_token(self.key, token, now=self.clock())
        except cm.MasterError as exc:
            raise BridgeError(403, f"token: {exc}") from exc
        tvg_id = self.by_stream.get((payload["a"], payload["s"]))
        if tvg_id is None:
            raise BridgeError(404, "channel unknown")
        now = self.clock()
        cached = self.assemblies.get((tvg_id, payload["p"]))
        if cached and cached[2] > now:
            recipe, source_url = cached[0], cached[1]
        else:
            recipe, source_url, _, _ = self._recipe(tvg_id, payload["p"], segments=True)
            self.assemblies[(tvg_id, payload["p"])] = (recipe, source_url, now + ASSEMBLY_TTL)
        if recipe.status != "ASSEMBLED":
            raise BridgeError(503, "assembly failed")
        url = recipe.variant.uri if recipe.variant else source_url
        return cm.fragment(recipe, url, header=True)


class Handler(BaseHTTPRequestHandler):
    server_version = "APE-Channel-Bridge/1.0"
    sys_version = ""

    def log_message(self, *args):
        pass

    def setup(self):
        super().setup()
        self.connection.settimeout(10)

    def reply(self, code: int, body: bytes, ctype: str = "application/json; charset=utf-8"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store, private")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Connection", "close")
        self.end_headers()
        if body:
            self.wfile.write(body)

    def json(self, code: int, payload):
        self.reply(code, (json.dumps(payload, ensure_ascii=False,
                                     separators=(",", ":")) + "\n").encode())

    def do_GET(self):
        parts = [x for x in urlsplit(self.path).path.split("/") if x]
        query = urllib.parse.parse_qs(urlsplit(self.path).query)
        bridge = self.server.bridge
        try:
            if len(parts) == 2 and parts[0] == "ch" and parts[1].endswith(".m3u8"):
                token = parts[1][:-len(".m3u8")]
                return self.reply(200, bridge.fragment(token).encode(), "application/vnd.apple.mpegurl")
            if not self._local_auth(bridge):
                return self.reply(401, b"Unauthorized")
            if parts == ["state"]:
                return self.json(200, bridge.state())
            if parts == ["channels"]:
                return self.json(200, bridge.channels_page(
                    int(query.get("offset", ["0"])[0]), int(query.get("limit", ["50"])[0])))
            if parts == ["slots"]:
                return self.json(200, bridge.slots())
            if parts == ["profiles"]:
                return self.json(200, bridge.profile_catalog())
            if parts == ["align"]:
                return self.json(200, bridge.alignment())
            if len(parts) == 2 and parts[0] == "channel":
                profile = query.get("p", [None])[0] or None
                return self.json(200, bridge.channel_recipe(parts[1], profile))
            if parts == ["matrix"]:
                ids = [x for x in (query.get("ids", [""])[0].split(",")) if x]
                profiles = [x for x in (query.get("profiles", [""])[0].split(",")) if x]
                return self.json(200, bridge.matrix(ids, profiles))
            if len(parts) == 2 and parts[0] == "token":
                profile = query.get("p", [None])[0] or None
                return self.json(200, bridge.token(parts[1], profile))
            return self.reply(404, b"Not found")
        except BridgeError as exc:
            return self.reply(exc.status, exc.reason.encode())
        except (ValueError, KeyError, TypeError):
            return self.reply(400, b"Invalid request")
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True
        except Exception:
            return self.reply(503, b"Bridge unavailable")

    def _local_auth(self, bridge: Bridge) -> bool:
        token = bridge.local_token
        if not token:
            return False
        header = self.headers.get("X-APE-Bridge-Token", "")
        import hmac
        return hmac.compare_digest(header.encode(), token)


def serve(port: int, bridge: Bridge) -> None:
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.daemon_threads = True
    server.bridge = bridge
    server.serve_forever()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=int(os.environ.get("APE_BRIDGE_PORT", "8792")))
    parser.add_argument("--registry", default=str(DEFAULT_REGISTRY))
    parser.add_argument("--lab", default=str(DEFAULT_LAB))
    parser.add_argument("--master", default=str(DEFAULT_MASTER))
    parser.add_argument("--key", default=str(DEFAULT_KEY))
    parser.add_argument("--local-token", default=str(DEFAULT_LOCAL))
    args = parser.parse_args()
    bridge = Bridge(Path(args.registry), Path(args.lab), Path(args.master),
                    Path(args.key), Path(args.local_token))
    bridge.ensure_sync()
    print(json.dumps({"event": "start", "port": args.port,
                      "channels": len(bridge.ordered),
                      "accounts_ok": bridge.accounts_ok,
                      "accounts_error": bridge.accounts_error,
                      "error": bridge.last_error or None}, separators=(",", ":")), flush=True)
    serve(args.port, bridge)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
