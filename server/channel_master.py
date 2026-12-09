#!/usr/bin/env python3
"""APE Channel Master — deterministic channel x profile assembler.

Reads the LAB v9.4.2 reference (12 profiles, 84 stage variants, 60 canvas cells,
13 norms) and assembles the delivery recipe for a real Xtream channel and an APE
profile: best real source variant within the profile track and the player cap,
track veto, headers and buffer.

Invariants:
  - no network, no lists, no invented values;
  - the LAB stage chains are reference metadata (VLC-side, simulated); this
    module never claims they are applied (delivery stays native);
  - a profile never upscales: variants above its track are rejected;
  - an unmeasurable playlist is ASSEMBLED_FAIL / N/D, never a silent P3.

The bridge (`channel_bridge.py`) owns I/O and the provider credentials; the API
owns transport. This module is pure and unit-testable.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import time
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from urllib.parse import urljoin

SCHEMA = "ape.channel.master/1"
LAB_SCHEMA = "ape.lab.master/1"
LAB_DEFAULT = Path(__file__).with_name("LAB-Maestro-v9.4.2.json")

# Canonical decode track and nominal fps per profile (LAB/SSOT). The LAB canvas
# objectives (8K/6K/...) are reference; this is the track a profile must decode.
PROFILE_TABLE = {
    "P0": (7680, 4320, 30), "P0.5": (7680, 4320, 60),
    "P1": (3840, 2160, 60), "P1.5": (3840, 2160, 60),
    "P2": (3840, 2160, 30), "P2.5": (3840, 2160, 60),
    "P3": (1920, 1080, 60), "P3.5": (1920, 1080, 60),
    "P4": (1280, 720, 30), "P4.5": (1280, 720, 60),
    "P5": (854, 480, 30), "P5.5": (854, 480, 60),
}
PROFILE_IDS = tuple(PROFILE_TABLE)
# Measured player caps: OTT is Media3 ExoPlayer + HLS, max 3840x2160, never 8K.
PLAYER_CAP = {"ott": (3840, 2160), "generic": (7680, 4320)}

LADDER = ((854, 480), (1280, 720), (1920, 1080), (2560, 1440),
          (3840, 2160), (5760, 3240), (7680, 4320))
CODEC_RANK = {"hevc": 0, "h265": 0, "hvc1": 0, "hev1": 0, "dvh1": 0, "dvhe": 0,
              "av1": 1, "av01": 1,
              "h264": 2, "avc1": 2, "avc3": 2}
CANVAS_NOMINAL = (("8K", "7680x4320"), ("6K", "5760x3240"), ("4K", "3840x2160"),
                  ("1440p", "2560x1440"), ("1080p", "1920x1080"))

# Slot ladder of the real wrapper (`ape-pulse-wrap.js:72-87`): class token -> profile,
# searched in this order over "<name> <group>", \b substring, never equality.
PROFILE_RULES = (
    (r"\b(8K|4320)\b", "P0", "8K"),
    (r"\b(4K|UHD|2160)\b", "P1", "4K"),
    (r"\b(FHD|1080)\b", "P3", "FHD"),
    (r"\b(HD|720)\b", "P4", "HD"),
    (r"\b(SD|480|360|240)\b", "P5", "SD"),
)
# Premium brands get one extra rung of headroom (same wrapper lines).
PREMIUM_TOKENS = ("DAZN", "ESPN", "SKY", "HBO", "UFC", "NBA", "F1", "DISNEY", "NETFLIX")
PREMIUM = re.compile(r"\b(" + "|".join(PREMIUM_TOKENS) + r")\b", re.I)
ESCALATION = {"P5": "P4", "P4": "P3", "P3": "P2", "P2": "P1", "P1": "P0", "P0": "P0"}
HEIGHT_SLOT = ((4320, "P0", "8K"), (2160, "P1", "4K"), (1080, "P3", "FHD"),
               (720, "P4", "HD"), (1, "P5", "SD"))


class MasterError(ValueError):
    """Invalid LAB, playlist, profile or token."""


@dataclass(frozen=True)
class Variant:
    idx: int
    width: int
    height: int
    codec: str
    bandwidth: int
    fps: float | None
    hdr: str | None
    uri: str

    def as_obj(self) -> dict:
        return {"idx": self.idx, "width": self.width, "height": self.height,
                "codec": self.codec, "bandwidth": self.bandwidth,
                "fps": self.fps, "hdr": self.hdr,
                "codec_tier": codec_tier(self.codec)}


@dataclass(frozen=True)
class Channel:
    id: str
    account: str
    stream_id: int
    name: str
    group: str = ""
    logo: str = ""
    tvg_id: str = ""

    def as_obj(self) -> dict:
        return {"id": self.id, "account": self.account, "stream_id": self.stream_id,
                "name": self.name, "group": self.group, "logo": self.logo,
                "tvg_id": self.tvg_id}


@dataclass(frozen=True)
class Profile:
    id: str
    name: str
    cls: str
    width: int
    height: int
    fps: int
    threshold: float
    stages: tuple = ()
    canvas: tuple = ()

    @property
    def track(self) -> str:
        return f"{self.width}x{self.height}"

    def as_obj(self) -> dict:
        return {"id": self.id, "name": self.name, "class": self.cls,
                "track": self.track, "fps": self.fps,
                "threshold": self.threshold, "stages": len(self.stages),
                "canvas": list(self.canvas)}


@dataclass(frozen=True)
class Gate:
    id: str
    status: str          # PASS | FAIL | N/D
    reason: str

    def as_obj(self) -> dict:
        return {"id": self.id, "status": self.status, "reason": self.reason}


@dataclass(frozen=True)
class Parsed:
    variants: tuple
    media_only: bool
    segments: int

    def as_obj(self) -> dict:
        return {"variants": len(self.variants), "media_only": self.media_only,
                "segments": self.segments}


@dataclass
class Recipe:
    channel: Channel
    profile: Profile
    source: str
    variant: Variant | None
    track: str
    veto: str
    delivery_height: int | None
    player_cap: tuple
    headers: dict
    buffer: dict
    internal_url: str | None
    gates: list
    status: str

    def as_obj(self) -> dict:
        return {
            "schema": "ape.channel.recipe/1",
            "channel": self.channel.as_obj(),
            "profile": self.profile.as_obj(),
            "delivery": {
                "source": self.source,
                "variant": self.variant.as_obj() if self.variant else None,
                "track": self.track,
                "bl_video_track": self.veto,
                "delivery_height": self.delivery_height,
                "player_cap": f"{self.player_cap[0]}x{self.player_cap[1]}",
                "filters": "not_applied",
            },
            "headers": dict(self.headers),
            "buffer": dict(self.buffer),
            "internal_url": self.internal_url,
            "gates": [g.as_obj() for g in self.gates],
            "status": self.status,
        }


@lru_cache(maxsize=4)
def load_lab(path: str | Path = LAB_DEFAULT) -> dict:
    """Load and validate the LAB reference. 12 profiles / 84 stages / 60 cells."""
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise MasterError("LAB unreadable") from exc
    if doc.get("schema") != LAB_SCHEMA:
        raise MasterError("LAB schema")
    if len(doc.get("profiles", [])) != 12:
        raise MasterError("LAB profiles")
    if sum(len(p.get("stages", [])) for p in doc["profiles"]) != 84:
        raise MasterError("LAB stages")
    if len(doc.get("upscaling_matrix", [])) != 12:
        raise MasterError("LAB canvas rows")
    if len(doc.get("norms_9_5_1", [])) != 13:
        raise MasterError("LAB norms")
    return doc


@lru_cache(maxsize=4)
def profiles(path: str | Path = LAB_DEFAULT) -> dict:
    """Build the 12 Profile objects from the LAB reference."""
    lab = load_lab(path)
    validation = {row["profile"]: row for row in lab["validation_12p"]}
    ref = {p["id"]: p for p in lab["profiles"]}
    out = {}
    for pid, (w, h, fps) in PROFILE_TABLE.items():
        row = validation[pid]
        stages = tuple(ref[pid]["stages"])
        threshold = float(str(row["quality_threshold"]).split(",")[0])
        canvas = tuple(name for name, _ in CANVAS_NOMINAL)
        out[pid] = Profile(pid, str(row["name"]), str(row["class"]), w, h, fps,
                           threshold, stages, canvas)
    return out


def resolve_profile(channel: Channel, measured_height: int | None = None) -> dict:
    """Best slot for the tuned channel: measured height wins, else the wrapper ladder.

    The class and premium tokens are searched over "<name> <group>" with `\\b`
    substring semantics, exactly like `ape-pulse-wrap.js:72-87`. Premium brands
    get one rung of headroom. The `.5` profiles are explicit choices (6K emulated)
    and are never auto-selected.
    """
    text = f"{channel.name or ''} {channel.group or ''}"
    match = PREMIUM.search(text)
    premium = match.group(1).upper() if match else None
    if measured_height:
        height = int(measured_height)
        profile, clase = "P5", "SD"
        for floor, candidate, label in HEIGHT_SLOT:
            if height >= floor:
                profile, clase = candidate, label
                break
        base, rule, default = profile, f"measured:{height}p", False
    else:
        base, clase, rule, default = "P3", "sin_coincidencia", None, True
        for pattern, candidate, label in PROFILE_RULES:
            if re.search(pattern, text, re.I):
                base, clase, rule, default = candidate, label, pattern, False
                break
    final = ESCALATION[base] if premium else base
    return {"profile": final, "base": base, "class": clase, "rule": rule,
            "premium": premium, "escalated": final != base,
            "measured_height": int(measured_height) if measured_height else None,
            "default": default}


_CAPACITY = re.compile(r"(\d+)x(\d+)\s*@\s*([\d.]+)fps")


def codec_cascade(lab: dict | None = None) -> list:
    """Cascade rows of the integrated master with their capacity parsed."""
    doc = lab if lab is not None else load_lab()
    rows = ((doc.get("integrated") or {}).get("codec_cascade") or [])
    out = []
    for row in rows:
        match = _CAPACITY.search(str(row.get("capacity") or ""))
        if not match:
            continue
        out.append({"tier": int(row["tier"]), "level": float(row["level"]),
                    "capacity": str(row["capacity"]).strip(),
                    "width": int(match.group(1)), "height": int(match.group(2)),
                    "fps": float(match.group(3))})
    return out


def codec_tier(codec: str, lab: dict | None = None) -> dict | None:
    """HEVC level of a CODECS string -> cascade tier (the best capacity at that level)."""
    match = re.search(r"\.L(\d{2,3})(?:\.|$)", codec or "")
    if not match:
        return None
    level = int(match.group(1)) / 30.0
    rows = [r for r in codec_cascade(lab) if abs(r["level"] - level) < 1e-6]
    if not rows:
        return None
    best = sorted(rows, key=lambda r: (-(r["width"] * r["height"]), -r["fps"]))[0]
    return {"tier": best["tier"], "level": best["level"], "capacity": best["capacity"]}


def capacity_check(profile: Profile, lab: dict | None = None) -> dict:
    """Does a cascade tier cover the profile's declared track and fps?

    Reference check only: it compares the master's declared capacity against the
    profile target, not a measured encoder. A gap is surfaced, never hidden.
    """
    required = f"{profile.width}x{profile.height}@{profile.fps}"
    rows = [r for r in codec_cascade(lab)
            if r["width"] >= profile.width and r["height"] >= profile.height
            and r["fps"] >= profile.fps]
    if not rows:
        return {"fits": False, "tier": None, "level": None, "capacity": None,
                "required": required,
                "reason": f"no cascade tier covers {required}"}
    best = sorted(rows, key=lambda r: (r["width"] * r["height"], r["fps"]))[0]
    return {"fits": True, "tier": best["tier"], "level": best["level"],
            "capacity": best["capacity"], "required": required,
            "reason": f"tier {best['tier']} ({best['capacity']}) covers {required}"}


def _quote_split(text: str) -> list:
    out, buf, quoted = [], "", False
    for ch in text:
        if ch == '"':
            quoted = not quoted
        if ch == "," and not quoted:
            out.append(buf)
            buf = ""
        else:
            buf += ch
    out.append(buf)
    return out


def parse_attributes(text: str) -> dict:
    attrs = {}
    for part in _quote_split(text or ""):
        if "=" not in part:
            continue
        key, value = part.split("=", 1)
        attrs[key.strip().upper()] = value.strip().strip('"')
    return attrs


def codec_rank(codec: str) -> int:
    value = (codec or "").lower()
    for token, rank in CODEC_RANK.items():
        if token in value:
            return rank
    return 3


def _int(value, default=0):
    try:
        return int(float(str(value)))
    except (TypeError, ValueError):
        return default


def _float(value):
    try:
        return float(str(value))
    except (TypeError, ValueError):
        return None


def parse_master(text: str, base_url: str = "") -> Parsed:
    """Parse a master or media playlist into real variants. No guessing."""
    if not isinstance(text, str) or not text.strip():
        return Parsed((), True, 0)
    variants, segments = [], 0
    pending = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("#EXT-X-STREAM-INF:"):
            pending = parse_attributes(line[len("#EXT-X-STREAM-INF:"):])
            continue
        if line.startswith("#"):
            continue
        if pending is not None:
            width, height = 0, 0
            match = re.match(r"^(\d+)x(\d+)$", pending.get("RESOLUTION", ""))
            if match:
                width, height = int(match.group(1)), int(match.group(2))
            variants.append(Variant(
                idx=len(variants), width=width, height=height,
                codec=pending.get("CODECS", ""),
                bandwidth=_int(pending.get("BANDWIDTH")),
                fps=_float(pending.get("FRAME-RATE")),
                hdr=pending.get("VIDEO-RANGE"),
                uri=urljoin(base_url, line) if base_url else line))
            pending = None
        else:
            segments += 1
    if variants:
        return Parsed(tuple(variants), False, segments)
    return Parsed((), True, segments)


def veto(track: str) -> str:
    """Every resolution strictly above the profile track. Never the track itself."""
    match = re.match(r"^(\d+)x(\d+)$", track or "")
    if not match:
        raise MasterError("track")
    tw, th = int(match.group(1)), int(match.group(2))
    return ",".join(f"{w}x{h}" for w, h in LADDER if w > tw or h > th)


def select_variant(variants, profile: Profile, player: str = "ott") -> Variant | None:
    """Best REAL variant within min(profile track, player cap); never upscales."""
    cap = PLAYER_CAP.get(player, PLAYER_CAP["ott"])
    ceiling = min(profile.height, cap[1])
    candidates = [v for v in variants if v.height and 0 < v.height <= ceiling]
    if not candidates:
        return None
    return sorted(candidates, key=lambda v: (-v.height, codec_rank(v.codec),
                                             -v.bandwidth, v.idx))[0]


def status_ok(status) -> bool:
    return isinstance(status, int) and 200 <= status < 300


def assemble(channel: Channel, profile: Profile, parsed: Parsed, *,
             player: str = "ott", headers: dict | None = None,
             buffer: dict | None = None, internal_url: str | None = None,
             media_status: int | None = None,
             ts_status: int | None = None,
             ts_native: bool = False) -> Recipe:
    """Assemble the delivery recipe with honest gates. No invented values.

    `media_status` is the measured first-segment status of the HLS media chain and
    `ts_status` the measured status of the provider single-TS endpoint. When the
    HLS chain is not playable and the TS endpoint answers, delivery is the native
    TS stream: height is unknown and never invented, and no per-variant veto is
    claimed for a stream whose geometry was not measured.
    """
    cap = PLAYER_CAP.get(player, PLAYER_CAP["ott"])
    headers = dict(headers or {})
    buffer = dict(buffer or {})
    gates = []
    media_bad = media_status is not None and not status_ok(media_status)
    ts_ok = status_ok(ts_status)
    if ts_native or (media_bad and ts_ok):
        if parsed.variants:
            manifest = Gate("manifest", "PASS", f"{len(parsed.variants)} variants")
        elif parsed.segments:
            manifest = Gate("manifest", "PASS", f"media playlist, {parsed.segments} segments")
        else:
            manifest = Gate("manifest", "N/D", "manifest not used; source is TS")
        gates.extend([
            manifest,
            Gate("hls", "FAIL" if media_bad else "N/D",
                 f"segment HTTP {media_status}" if media_bad
                 else "not used; source is TS"),
            Gate("ts", "PASS", f"provider TS HTTP {ts_status}"),
            Gate("track", "N/D", f"declared {profile.track}; TS geometry not measured"),
            Gate("height", "N/D", "single TS stream; variant height unknown"),
            Gate("filters", "PASS", "not applied: delivery is native; LAB stages are reference only"),
            Gate("headers", "PASS" if headers else "N/D",
                 "headers attached" if headers else "no headers provided"),
            Gate("buffer", "PASS" if buffer else "N/D",
                 "buffer policy attached" if buffer else "no buffer provided"),
        ])
        return Recipe(channel, profile, "provider_ts", None, profile.track, "",
                      None, cap, headers, buffer, internal_url, gates, "ASSEMBLED")
    if media_bad:
        if parsed.variants:
            manifest = Gate("manifest", "PASS", f"{len(parsed.variants)} variants")
        elif parsed.segments:
            manifest = Gate("manifest", "PASS", f"media playlist, {parsed.segments} segments")
        else:
            manifest = Gate("manifest", "N/D", "manifest unavailable")
        gates.extend([
            manifest,
            Gate("segment", "FAIL", f"segment HTTP {media_status}"),
            Gate("ts", "N/D" if ts_status is None else "FAIL",
                 "no TS probe" if ts_status is None else f"provider TS HTTP {ts_status}"),
        ])
        return Recipe(channel, profile, "none", None, profile.track, veto(profile.track),
                      None, cap, headers, buffer, internal_url, gates, "ASSEMBLED_FAIL")
    if not parsed.variants and parsed.segments == 0:
        gates.append(Gate("manifest", "FAIL", "empty or unparsable playlist"))
        return Recipe(channel, profile, "none", None, profile.track,
                      veto(profile.track), None, cap, headers, buffer,
                      internal_url, gates, "ASSEMBLED_FAIL")
    if parsed.media_only:
        gates.append(Gate("manifest", "PASS",
                          f"media playlist, {parsed.segments} segments"))
        gates.append(Gate("variant", "N/D", "single media playlist; no variants"))
        source, variant, height = "source_single", None, None
        status = "ASSEMBLED"
    else:
        gates.append(Gate("manifest", "PASS", f"{len(parsed.variants)} variants"))
        variant = select_variant(parsed.variants, profile, player)
        if variant is None:
            gates.append(Gate("variant", "FAIL",
                              f"no real variant <= {min(profile.height, cap[1])}p"))
            source, height, status = "master", None, "ASSEMBLED_FAIL"
        else:
            gates.append(Gate("variant", "PASS",
                              f"{variant.width}x{variant.height} {variant.codec}"))
            source, height, status = "master", variant.height, "ASSEMBLED"
    gates.append(Gate("track", "PASS", profile.track))
    gates.append(Gate("filters", "PASS", "not applied: delivery is native; LAB stages are reference only"))
    gates.append(Gate("headers", "PASS" if headers else "N/D",
                      "headers attached" if headers else "no headers provided"))
    gates.append(Gate("buffer", "PASS" if buffer else "N/D",
                      "buffer policy attached" if buffer else "no buffer provided"))
    return Recipe(channel, profile, source, variant, profile.track,
                  veto(profile.track), height, cap, headers, buffer,
                  internal_url, gates, status)


def fragment(recipe: Recipe, url: str, *, header: bool = True) -> str:
    """Single-channel fragment. One #EXTINF, never a multi-channel list.

    A native TS delivery declares no track attributes: its geometry was not
    measured, so claiming a track (or a veto list) would be an invention.
    """
    lines = []
    if header:
        lines.append("#EXTM3U")
    if recipe.source == "provider_ts":
        lines.append(f"#EXTINF:-1,{recipe.channel.name}")
    else:
        attrs = f'video-track="{recipe.track}"'
        if recipe.veto:
            attrs += f' bl-video-track="{recipe.veto}"'
        lines.append(f"#EXTINF:-1 {attrs},{recipe.channel.name}")
    if recipe.headers:
        lines.append("#EXTHTTP:" + json.dumps(recipe.headers, separators=(",", ":")))
    lines.append(url)
    return "\n".join(lines) + "\n"


def _b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(text: str) -> bytes:
    pad = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + pad)


def mint_token(key: bytes, channel: Channel, profile: str, *,
               ttl: int = 300, now: float | None = None) -> str:
    """Opaque single-channel token: no credentials, no list, short TTL."""
    if profile not in PROFILE_TABLE:
        raise MasterError("profile")
    if not isinstance(key, (bytes, bytearray)) or len(key) < 16:
        raise MasterError("key")
    issued = int(now if now is not None else time.time())
    payload = {"v": 1, "a": channel.account, "s": int(channel.stream_id),
               "p": profile, "e": issued + int(ttl)}
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    body = _b64url(raw)
    sig = _b64url(hmac.new(bytes(key), body.encode("ascii"), hashlib.sha256).digest())
    return body + "." + sig


def verify_token(key: bytes, token: str, *, now: float | None = None) -> dict:
    if not isinstance(key, (bytes, bytearray)) or len(key) < 16:
        raise MasterError("key")
    body, _, sig = (token or "").partition(".")
    if not body or not sig:
        raise MasterError("token")
    expected = _b64url(hmac.new(bytes(key), body.encode("ascii"),
                                hashlib.sha256).digest())
    if not hmac.compare_digest(sig, expected):
        raise MasterError("signature")
    try:
        payload = json.loads(_b64url_decode(body))
    except (ValueError, UnicodeDecodeError) as exc:
        raise MasterError("payload") from exc
    if not isinstance(payload, dict) or set(payload) != {"v", "a", "s", "p", "e"}:
        raise MasterError("payload")
    if payload["v"] != 1 or payload["p"] not in PROFILE_TABLE:
        raise MasterError("payload")
    if not isinstance(payload["a"], str) or not isinstance(payload["s"], int):
        raise MasterError("payload")
    if payload["s"] <= 0:
        raise MasterError("payload")
    if int(payload["e"]) < int(now if now is not None else time.time()):
        raise MasterError("expired")
    return payload


def mask_url(url: str) -> str:
    """Log-safe provider URL: credentials and paths masked."""
    return re.sub(r"/live/[^/]+/[^/]+/", "/live/***/***/", url or "")
