"""Deterministic OTT Navigator MediaSession state for the whole APE system.

The player publishes what it is playing (PlaybackState + MediaMetadata) on
Android MediaSession. It never publishes the provider list, the stream URL or
the playlist. This module records exactly that observation and derives the one
thing the rest of the system can act on without guessing:

    which catalogue channel (and therefore which Xtream account) is playing,
    whether that playback is active or ended, and whether the published buffer
    measurement is fresh enough to be reported.

Contracts enforced here:
  - ordered per (device, agent_session): seq must increase, stale is rejected;
  - idempotent: the same observation applied twice yields the same state;
  - fail-closed: unknown title => channel unknown, provider unknown, never a
    guessed account; buffer omitted unless the publication is fresh;
  - no credentials, no URLs with credentials and no media payload are stored.

Scope: observation and derived state only. It never starts a player, changes a
channel or touches OTT Navigator's private provider list.
"""
import hashlib
import json
import os
import re
import secrets
import threading
import time
import unicodedata
from pathlib import Path

SCHEMA_IN = "ape.ott.media_session/1"
SCHEMA_STATE = "ape.ott.media_session.state/1"
STATES = {0: "NONE", 1: "STOPPED", 2: "PAUSED", 3: "PLAYING", 4: "FAST_FORWARDING",
          5: "REWINDING", 6: "BUFFERING", 7: "ERROR", 8: "CONNECTING", 9: "SKIPPING_TO_PREVIOUS",
          10: "SKIPPING_TO_NEXT", 11: "SKIPPING_TO_QUEUE_ITEM"}
EVENTS = ("activated", "deactivated", "state_change", "metadata_change", "heartbeat")
PACKAGE = "studio.scillarium.ottnavigator"
MAX_PUBLICATION_AGE_MS = 2000
PLAYBACK_TTL_MS = 12000
HEX = re.compile(r"[a-f0-9]{16,64}\Z")
TITLE_MAX = 200
# t6: the player may publish the MediaSession error text. It is the only free
# text in this contract, so it is redacted and capped here, at ingest.
ERROR_MAX = 160
SESSION_KEYS = frozenset({
    "package", "token_hash", "active", "state", "state_name", "actions",
    "position_ms", "buffered_ms", "speed", "updated_ms", "received_ms", "metadata"})
SESSION_OPTIONAL = frozenset({"error"})
_URL = re.compile(r"https?://[^\s\"'<>]+", re.I)
_CREDENTIAL = re.compile(
    r"(token|secret|password|authorization|cookie|bearer)\s*[:=]\s*[^\s,;]+", re.I)


def _text(value, limit=TITLE_MAX):
    if value is None:
        return None
    if not isinstance(value, str) or len(value) > limit:
        raise ValueError("text")
    if any(ord(c) < 32 for c in value):
        raise ValueError("control")
    return value


def _int(value, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError("int")
    return value


def sanitize_error(value):
    """Bounded, credential-free MediaSession error text.

    The brain decides on route keywords (audio route, 4xx, freeze), never on
    provider detail, so the only free text of this contract is redacted here: URLs
    and `token=...`-style assignments never reach the state file, the event log or
    the brain. `None` means "the player published no error".
    """
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("error")
    text = _URL.sub("[url]", value)
    text = _CREDENTIAL.sub(lambda match: match.group(1) + "=[redacted]", text)
    text = "".join(c if ord(c) >= 32 and ord(c) != 127 else " " for c in text)
    text = " ".join(text.split())
    return text[:ERROR_MAX] or None


def normalize(title):
    """Stable catalogue lookup key. Never used to invent a match."""
    if not isinstance(title, str):
        return ""
    s = unicodedata.normalize("NFKC", title).casefold()
    s = "".join(c if (c.isalnum() or c in "|+#.") else " " for c in s)
    return " ".join(s.split())


def validate(payload):
    if not isinstance(payload, dict) or set(payload) != {
            "schema", "device_id", "agent_session", "seq", "event", "sample_age_ms",
            "session", "fixture"}:
        raise ValueError("schema")
    if payload["schema"] != SCHEMA_IN:
        raise ValueError("schema")
    if payload["fixture"] is not False:
        raise ValueError("fixture")
    for key in ("device_id", "agent_session"):
        if not isinstance(payload[key], str) or not re.fullmatch(r"[a-f0-9]{32}", payload[key]):
            raise ValueError("identity")
    _int(payload["seq"], 1, 2 ** 53 - 1)
    _int(payload["sample_age_ms"], 0, 120000)
    if payload["event"] not in EVENTS:
        raise ValueError("event")
    s = payload["session"]
    if (not isinstance(s, dict) or not SESSION_KEYS <= set(s)
            or set(s) - SESSION_KEYS - SESSION_OPTIONAL):
        raise ValueError("session")
    if s["package"] != PACKAGE:
        raise ValueError("package")
    if not isinstance(s["token_hash"], str) or not HEX.fullmatch(s["token_hash"]):
        raise ValueError("token")
    if type(s["active"]) is not bool:
        raise ValueError("active")
    _int(s["state"], -1, 11)
    if s["state_name"] not in set(STATES.values()) | {"UNKNOWN"}:
        raise ValueError("state_name")
    _int(s["actions"], 0, 2 ** 63 - 1)
    _int(s["position_ms"], -1, 86400000)
    _int(s["buffered_ms"], -1, 86400000)
    if type(s["speed"]) not in (int, float) or not 0 <= s["speed"] <= 64:
        raise ValueError("speed")
    _int(s["updated_ms"], 0, 2 ** 53 - 1)
    _int(s["received_ms"], 0, 2 ** 53 - 1)
    if s["received_ms"] < s["updated_ms"]:
        raise ValueError("clock")
    m = s["metadata"]
    if not isinstance(m, dict) or set(m) != {"title", "media_id", "artist", "album", "display_title"}:
        raise ValueError("metadata")
    for k in m:
        _text(m[k])
    # Optional in the 699 payload (absent => None); the 700 producer may send it.
    s["error"] = sanitize_error(s.get("error"))
    return payload


def _canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode()


class Catalog:
    """Read-only index of the served Xtream catalogue. No network, no credentials."""
    PREFIX = "APE_LISTA_"
    SUFFIX = "_XTREAM.m3u8"

    def __init__(self, directory):
        self.dir = Path(directory)
        self.lock = threading.Lock()
        self.path = None
        self.stamp = None
        self.by_title = {}
        self.by_stream = {}
        self.channels = 0
        self.accounts = {}

    def _newest(self):
        try:
            rows = [p for p in self.dir.iterdir()
                    if p.name.startswith(self.PREFIX) and p.name.endswith(self.SUFFIX)]
        except OSError:
            return None
        if not rows:
            return None
        return max(rows, key=lambda p: (p.stat().st_mtime, p.name))

    def ensure(self):
        path = self._newest()
        if path is None:
            return False
        st = path.stat()
        stamp = (str(path), st.st_mtime_ns, st.st_size)
        with self.lock:
            if stamp == self.stamp:
                return True
            by_title, by_stream, accounts, count = {}, {}, {}, 0
            for name, attrs, url in self._read(path):
                account = self._host(url)
                if account is None:
                    continue
                stream_id = self._stream_id(url)
                tvg_id = attrs.get("tvg-id") or None
                entry = {"name": name, "tvg_id": tvg_id,
                         "group": attrs.get("group-title") or None,
                         "account": account, "stream_id": stream_id}
                key = normalize(name)
                if key and key not in by_title:
                    by_title[key] = entry
                if stream_id is not None:
                    by_stream[(account, stream_id)] = entry
                accounts[account] = accounts.get(account, 0) + 1
                count += 1
            self.by_title, self.by_stream = by_title, by_stream
            self.accounts, self.channels = accounts, count
            self.path, self.stamp = str(path), stamp
        return True

    @staticmethod
    def _read(path):
        with path.open("r", encoding="utf-8", errors="replace") as f:
            attrs, pending = {}, None
            for line in f:
                line = line.rstrip("\r\n")
                if line.startswith("#EXTINF:"):
                    head, _, title = line.partition(",")
                    attrs = {}
                    for key, value in re.findall(r'([A-Za-z0-9-]+)="([^"]*)"', head):
                        attrs[key] = value
                    pending = (title.strip(), attrs)
                elif line and not line.startswith("#") and pending is not None:
                    yield pending[0], pending[1], line
                    pending = None

    @staticmethod
    def _host(url):
        m = re.match(r"https?://([^/:]+)", url or "")
        return m.group(1).lower() if m else None

    @staticmethod
    def _stream_id(url):
        m = re.search(r"/(\d+)\.(?:m3u8|ts)\Z", url or "")
        return int(m.group(1)) if m else None

    def resolve(self, title):
        self.ensure()
        if not title:
            return None
        entry = self.by_title.get(normalize(title))
        return dict(entry) if entry else None


class MediaSessionState:
    def __init__(self, root, catalog_dir="/var/www/lists", clock=time.time):
        self.root = Path(root)
        self.path = self.root / "ott-session-state.json"
        self.events = self.root / "ott-session-events.jsonl"
        self.catalog = Catalog(catalog_dir)
        self.clock = clock
        self.lock = threading.RLock()
        self.data = self._load()

    def _load(self):
        try:
            raw = self.path.read_bytes()
            if len(raw) > 262144:
                raise ValueError("state size")
            data = json.loads(raw)
            if data.get("schema") != SCHEMA_STATE:
                raise ValueError("state schema")
            return data
        except (OSError, ValueError, TypeError):
            return {"schema": SCHEMA_STATE, "updated_at_unix": 0, "playback": "UNKNOWN",
                    "active_channel": None, "active_provider": None, "publication": None,
                    "providers": {}, "last_device": None, "last_agent_session": None,
                    "last_seq": 0, "events": 0, "unresolved_title": None,
                    "catalog": {"generation": None, "channels": 0, "accounts": {}}}

    def _write(self, data):
        tmp = self.path.with_name("." + self.path.name + "-" + secrets.token_hex(6))
        try:
            with tmp.open("xb") as f:
                f.write(_canonical(data) + b"\n")
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.path)
        finally:
            tmp.unlink(missing_ok=True)

    def _event_digest(self, payload):
        s = payload["session"]
        material = {
            "device": payload["device_id"], "agent": payload["agent_session"],
            "seq": payload["seq"], "event": payload["event"], "state": s["state"],
            "active": s["active"], "title": s["metadata"]["title"],
            "updated": s["updated_ms"], "received": s["received_ms"]}
        # 699 payloads (no error) keep their digest byte for byte.
        if s.get("error"):
            material["error"] = s["error"]
        return hashlib.sha256(_canonical(material)).hexdigest()[:32]

    def _append_event(self, row):
        try:
            with self.events.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row, separators=(",", ":"), ensure_ascii=False) + "\n")
            if self.events.stat().st_size > 1048576:
                os.replace(self.events, self.events.with_name("ott-session-events.1.jsonl"))
        except OSError:
            pass

    def ingest(self, payload):
        payload = validate(payload)
        now = int(self.clock())
        s = payload["session"]
        title = s["metadata"]["title"] or s["metadata"]["display_title"]
        with self.lock:
            # Ordering is per device+agent session; a new agent session restarts seq.
            same = (payload["device_id"] == self.data.get("last_device") and
                    payload["agent_session"] == self.data.get("last_agent_session"))
            last_seq = self.data.get("last_seq", 0) if same else 0
            if same and payload["seq"] <= last_seq:
                raise RuntimeError("stale sequence")
            catalog = self.catalog
            catalog.ensure()
            entry = catalog.resolve(title)
            publication_age = s["received_ms"] - s["updated_ms"]
            fresh = (s["active"] and publication_age <= MAX_PUBLICATION_AGE_MS and
                     payload["sample_age_ms"] <= MAX_PUBLICATION_AGE_MS)
            buffer_ms = None
            if fresh and s["state"] in (3, 6) and 0 <= s["position_ms"] <= s["buffered_ms"]:
                buffer_ms = s["buffered_ms"] - s["position_ms"]
            playback = "ACTIVE" if s["active"] and s["state"] in (3, 6) else "INACTIVE"
            if payload["event"] == "deactivated":
                playback = "INACTIVE"
            account = entry["account"] if entry else None
            provider = self._provider(account)
            channel = None
            if entry:
                channel = {"name": entry["name"], "tvg_id": entry["tvg_id"], "group": entry["group"],
                           "account": entry["account"], "stream_id": entry["stream_id"]}
            previous = self.data.get("publication") or {}
            state = {
                "schema": SCHEMA_STATE,
                "updated_at_unix": now,
                "playback": playback,
                "active_channel": channel,
                "active_provider": provider,
                "unresolved_title": None if entry else (title or None),
                "publication": {
                    "package": s["package"], "token_hash": s["token_hash"],
                    "active": s["active"], "state": s["state"], "state_name": s["state_name"],
                    "error": s.get("error"),
                    "actions": s["actions"], "position_ms": s["position_ms"],
                    "buffered_ms": s["buffered_ms"], "speed": s["speed"],
                    "metadata": {"title": s["metadata"]["title"],
                                 "display_title": s["metadata"]["display_title"],
                                 "media_id": s["metadata"]["media_id"],
                                 "artist": s["metadata"]["artist"],
                                 "album": s["metadata"]["album"]},
                    "updated_ms": s["updated_ms"], "received_ms": s["received_ms"],
                    "publication_age_ms": publication_age,
                    "sample_age_ms": payload["sample_age_ms"],
                    "buffer_ms": buffer_ms, "measurement_fresh": bool(fresh)},
                "providers": dict(self.data.get("providers") or {}),
                "last_device": payload["device_id"],
                "last_agent_session": payload["agent_session"],
                "last_seq": payload["seq"],
                "events": int(self.data.get("events", 0)) + 1,
                "catalog": {"generation": Path(catalog.path).name if catalog.path else None,
                            "channels": catalog.channels, "accounts": dict(catalog.accounts)},
            }
            if account:
                row = dict(state["providers"].get(account) or {})
                row.update({"account": account, "last_title": title,
                            "last_seen_unix": now, "last_event": payload["event"],
                            "playback": playback})
                row["plays"] = int(row.get("plays", 0)) + (1 if payload["event"] == "activated" else 0)
                state["providers"][account] = row
            if (previous.get("state") != s["state"] or previous.get("token_hash") != s["token_hash"]
                    or previous.get("error") != s.get("error")):
                state["last_transition_unix"] = now
            else:
                state["last_transition_unix"] = self.data.get("last_transition_unix", now)
            digest = self._event_digest(payload)
            self.data = state
            self._write(state)
            self._append_event({"at_unix": now, "digest": digest, "device_id": payload["device_id"],
                                "seq": payload["seq"], "event": payload["event"],
                                "playback": playback, "account": account,
                                "title": title, "valid": fresh, "error": s.get("error")})
            return {
                "schema": "ape.ott.media_session.receipt/1",
                "digest": digest, "accepted": True, "duplicate": False,
                "playback": playback, "state": self.view(),
            }

    def _provider(self, account):
        if not account:
            return None
        # The account registry stores provider credentials (0600 root) and may not
        # be readable by this service. The catalogue URL host is the canonical,
        # environment-independent identity; the registry only enriches the label.
        for row in self._accounts():
            if row.get("base_url", "").find(account) >= 0:
                return {"id": account, "label": row.get("label") or account, "host": account}
        return {"id": account, "label": account, "host": account}

    def _accounts(self):
        try:
            doc = json.loads((self.root / "xtream-accounts.json").read_bytes())
            rows = doc.get("accounts") or []
            return [r for r in rows if isinstance(r, dict)]
        except (OSError, ValueError, TypeError):
            return []

    def view(self):
        """Deterministic projection. Ages are computed at read time, never stored as truth."""
        with self.lock:
            data = json.loads(_canonical(self.data))
        now = self.clock()
        updated = float(data.get("updated_at_unix", 0) or 0)
        state_age = max(0.0, now - updated) if updated else None
        data["state_age_s"] = round(state_age, 1) if state_age is not None else None
        data["stale"] = state_age is None or state_age > 30.0
        data["effective_playback"] = data.get("playback", "UNKNOWN") if not data["stale"] else "UNKNOWN"
        # Device timestamps are elapsedRealtime (since boot), never wall clock:
        # only device-reported ages are exposed, never a fabricated server age.
        for row in data.get("providers", {}).values():
            age = max(0, now - float(row.get("last_seen_unix", now)))
            row["age_s"] = round(age, 1)
            row["state"] = "PLAYING" if row.get("playback") == "ACTIVE" and age * 1000 <= PLAYBACK_TTL_MS else "IDLE"
        data["stale_after_ms"] = PLAYBACK_TTL_MS
        data["provider_count"] = len(data.get("providers", {}))
        return data
