#!/usr/bin/env python3
"""Hechos de plataforma (solo lectura) — resolver, JIT, pulse, devstate y policy.

Todo corre sobre fixtures temporales: ningún test escribe en módulos, en
`/dev/shm` ni en la base de políticas. Se verifica además que el observador no
tiene ninguna vía de escritura y que los hechos no dependen del reloj (digest
estable) mientras la vista derivada sí puede usar `now`.
"""
import hashlib
import json
import os
import pathlib
import re
import sqlite3
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "server"))

import platform_facts as pf  # noqa: E402
import quality_brain as qb  # noqa: E402
import quality_brain_service as svc  # noqa: E402

DEVICE = "16dcd7d0d9b046149c7c0391f467f40a"
DEVICE32 = "a" * 32

POLICY_SCHEMA = """
CREATE TABLE policy_deltas (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  created_at INTEGER NOT NULL,
  expires_at INTEGER NULL,
  target_device_id TEXT NULL,
  channel_id TEXT NULL,
  delta_type TEXT NOT NULL,
  priority INTEGER NOT NULL DEFAULT 50,
  payload_json TEXT NOT NULL,
  applied_count INTEGER NOT NULL DEFAULT 0,
  source TEXT NOT NULL DEFAULT 'conviva-event')
"""


def write_bytes(path, data) -> pathlib.Path:
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))
    return path


def write_json(path, doc) -> pathlib.Path:
    return write_bytes(path, json.dumps(doc).encode("utf-8"))


def snapshot(root) -> dict:
    """Identidad de cada entrada: tipo, tamaño, mtime y sha256 (solo lectura)."""
    root = pathlib.Path(root)
    out = {}
    for path in sorted(root.rglob("*")):
        rel = str(path.relative_to(root))
        if path.is_file():
            info = path.stat()
            out[rel] = ("f", info.st_size, info.st_mtime_ns,
                        hashlib.sha256(path.read_bytes()).hexdigest())
        else:
            out[rel] = ("d", None, None, None)
    return out


class Fixture(unittest.TestCase):
    """Árbol temporal con la misma forma que el VPS, sin tocar nada real."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="ape-platform-")
        self.addCleanup(self._tmp.cleanup)
        self.base = pathlib.Path(self._tmp.name)
        self.tree = self.base / "tree"
        self.resolve = write_bytes(self.tree / "www" / "resolve.php",
                                   "<?php\ndeclare(strict_types=1);\n// resolver 2.0\n")
        self.wrap = write_bytes(self.tree / "pulse" / "ape-pulse-wrap.js",
                                "// ape-pulse-wrap\nmodule.exports = {};\n")
        self.jit = self.tree / "jit"
        self.release_id = "20261209204158-7xky"
        self.release = self.jit / "releases" / self.release_id
        self.release.mkdir(parents=True)
        write_json(self.release / "meta.json",
                   {"version": self.release_id, "channels": 26525,
                    "at": 1796848919022, "source": "APE_LISTA_TEST.m3u8"})
        # `current` como directorio con meta.json: no requiere symlink (Windows).
        self.current = self.jit / "current"
        self.current.mkdir()
        write_json(self.current / "meta.json",
                   {"version": self.release_id, "channels": 26525, "at": 1796848919022})
        self.shm = self.tree / "shm"
        self.shm.mkdir()
        self.dev_ip = self.tree / "ape_dev_ip"
        self.dev_ip.mkdir()
        self.pools = self.tree / "pool.d"
        self.pools.mkdir()
        self.db = self.tree / "netshield" / "conviva.db"

    # ── helpers de fixture ─────────────────────────────────────────────────
    def facts(self, **over):
        kwargs = dict(resolve_php=self.resolve, pulse_wrap=self.wrap,
                      jit_root=self.jit, devstate_dir=self.shm,
                      policy_db=self.db, fpm_pool_dir=self.pools,
                      dev_ip_dir=self.dev_ip, environ={})
        kwargs.update(over)
        return pf.platform_facts(**kwargs)

    def devstate(self, ip, **fields):
        doc = {"ts": fields.pop("ts", 1796849000), "channel_id": "sky-sports-1",
               "codec_hint": "hvc1", "resolution_hint": 2160,
               "content_type": "sports"}
        doc.update(fields)
        path = self.shm / (pf.DEVSTATE_PREFIX + pf.sanitize_ip(ip) + ".json")
        return write_json(path, doc)

    def pool(self, name, value, *, flag=pf.BRIDGE_FLAG):
        return write_bytes(self.pools / name, f"; pool fixture\nenv[{flag}] = {value}\n")

    def flag(self, **over):
        """Observa el flag sobre los ficheros del fixture (nunca los reales)."""
        kwargs = dict(pool_files=sorted(self.pools.glob("*.conf")), environ={})
        kwargs.update(over)
        return pf.observe_flag(**kwargs)

    def policy_db(self):
        self.db.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.db))
        conn.executescript(POLICY_SCHEMA)
        conn.execute("CREATE TABLE ara_heartbeats (device_id TEXT PRIMARY KEY,"
                     " last_seen INTEGER NOT NULL)")
        conn.commit()
        conn.close()
        return self.db

    def insert(self, *, delta_type="device-setting", device=None, channel=None,
               created=1000, ttl=900, settings=None, source="test", priority=50):
        conn = sqlite3.connect(str(self.db))
        payload = {"settings": settings or {}, "_meta": {"schema": "ape.policy_delta.v1"}}
        expires = created + ttl if ttl is not None else None
        conn.execute(
            "INSERT INTO policy_deltas (created_at, expires_at, target_device_id,"
            " channel_id, delta_type, priority, payload_json, source)"
            " VALUES (?,?,?,?,?,?,?,?)",
            (created, expires, device, channel, delta_type, priority,
             json.dumps(payload), source))
        conn.commit()
        conn.close()


class FileIdentity(Fixture):
    """(a) resolve.php y (c) ape-pulse-wrap.js: sha256 + tamaño + mtime."""

    def test_resolve_identity_matches_bytes(self):
        out = pf.observe_file(self.resolve)
        self.assertEqual(out["status"], pf.OBSERVED)
        self.assertEqual(out["sha256"], hashlib.sha256(self.resolve.read_bytes()).hexdigest())
        self.assertEqual(out["size"], self.resolve.stat().st_size)
        self.assertEqual(out["mtime_ms"], self.resolve.stat().st_mtime_ns // 1_000_000)
        self.assertIsNone(out["reason"])

    def test_pulse_wrap_identity(self):
        out = pf.platform_facts(pulse_wrap=self.wrap, environ={})["pulse_wrap"]
        self.assertEqual(out["status"], pf.OBSERVED)
        self.assertEqual(out["sha256"], hashlib.sha256(self.wrap.read_bytes()).hexdigest())
        self.assertEqual(out["size"], len(self.wrap.read_bytes()))

    def test_missing_file_is_nd_and_listed(self):
        facts = self.facts(resolve_php=self.tree / "www" / "absent.php")
        self.assertEqual(facts["resolve_php"]["status"], pf.ND)
        self.assertEqual(facts["resolve_php"]["reason"], "missing")
        self.assertIsNone(facts["resolve_php"]["sha256"])
        self.assertIn("resolve_php", facts["missing"])

    def test_zero_byte_file_is_observed_not_hidden(self):
        empty = write_bytes(self.tree / "www" / "empty.php", b"")
        out = pf.observe_file(empty)
        self.assertEqual(out["status"], pf.OBSERVED)
        self.assertEqual(out["size"], 0)
        self.assertEqual(out["sha256"], hashlib.sha256(b"").hexdigest())


class JitRelease(Fixture):
    """(b) release actual y marca `.reconciled`."""

    def test_release_from_meta_and_aligned_marker(self):
        write_json(self.jit / ".reconciled",
                   {"path": "/var/www/lists/pulse/APE_LISTA_TEST.m3u8",
                    "size": 35465788, "mtimeMs": 1796848918205.35,
                    "at": 1796848919024, "release": self.release_id})
        out = pf.observe_jit(self.jit)
        self.assertEqual(out["status"], pf.OBSERVED)
        self.assertEqual(out["release"], self.release_id)
        self.assertEqual(out["release_source"], "meta.json")
        self.assertTrue(out["aligned"])
        self.assertEqual(out["meta"]["channels"], 26525)
        # `.reconciled` publica `at` en milisegundos (medido en el VPS): se normaliza
        # a segundos y el crudo queda en `at_raw`, sin adivinar en silencio.
        self.assertEqual(out["reconciled"]["at"], 1796848919)
        self.assertEqual(out["reconciled"]["at_raw"], 1796848919024)
        self.assertEqual(out["reconciled"]["release"], self.release_id)
        self.assertIsNone(out["reconciled"]["reason"])

    def test_misaligned_reconciled_is_false_not_guessed(self):
        write_json(self.jit / ".reconciled", {"at": 1796848919024,
                                              "release": "20261209000000-zzzz"})
        out = pf.observe_jit(self.jit)
        self.assertFalse(out["aligned"])
        # El release servido sigue siendo el del `current`, no el de la marca.
        self.assertEqual(out["release"], self.release_id)

    def test_missing_reconciled_is_nd(self):
        out = pf.observe_jit(self.jit)
        self.assertEqual(out["reconciled"]["status"], pf.ND)
        self.assertEqual(out["reconciled"]["reason"], "missing")
        self.assertIsNone(out["aligned"])

    def test_missing_root_is_nd(self):
        out = pf.observe_jit(self.tree / "absent-jit")
        self.assertEqual(out["status"], pf.ND)
        self.assertEqual(out["reason"], "missing_root")
        self.assertIsNone(out["release"])

    def test_symlink_release_when_supported(self):
        target = self.jit / "releases" / "20261209120000-sym1"
        target.mkdir(parents=True)
        write_json(target / "meta.json", {"version": "20261209120000-sym1"})
        link_root = self.tree / "jit2"
        (link_root / "releases").mkdir(parents=True)
        try:
            os.symlink(str(target), str(link_root / "current"), target_is_directory=True)
        except (OSError, NotImplementedError, AttributeError):
            self.skipTest("symlinks not permitted on this host")
        out = pf.observe_jit(link_root)
        self.assertEqual(out["release"], "20261209120000-sym1")
        self.assertEqual(out["release_source"], "symlink")
        self.assertEqual(out["meta"]["version"], "20261209120000-sym1")


class DeviceState(Fixture):
    """(d) /dev/shm/ape_devstate_*.json: lo que el device juega de verdad."""

    def test_freshest_sample_is_selected(self):
        self.devstate("10.0.0.1", ts=100, channel_id="viejo", codec_hint="avc1")
        self.devstate("10.0.0.2", ts=300, channel_id="sky-sports-1", codec_hint="hvc1")
        self.devstate("10.0.0.3", ts=200, channel_id="medio", codec_hint="av01")
        out = pf.observe_devstate(self.shm)
        self.assertEqual(out["status"], pf.OBSERVED)
        self.assertEqual(out["selection"], "freshest")
        self.assertEqual(out["files_total"], 3)
        self.assertEqual(out["ts"], 300)
        self.assertEqual(out["channel_id"], "sky-sports-1")
        self.assertEqual(out["codec_hint"], "hvc1")
        self.assertEqual(out["resolution_hint"], 2160)
        self.assertEqual(out["content_type"], "sports")
        self.assertEqual(out["ip"], "10.0.0.2")

    def test_device_ip_is_sanitized_like_the_lua(self):
        # ape_mesh.php:97 — `[^0-9A-Fa-f:.]` -> `_`: el ':' se conserva (IPv6).
        self.assertEqual(pf.sanitize_ip("192.168.1.11:42555"), "192.168.1.11:42555")
        self.assertEqual(pf.sanitize_ip("fe80::1"), "fe80::1")
        # Quirk real del espejo: 'e'/'a'-'f' son dígitos hex, así que sobreviven.
        self.assertEqual(pf.sanitize_ip("10.0.0.7%tg"), "10.0.0.7___")
        self.assertEqual(pf.sanitize_ip("10.0.0.7%eth0"), "10.0.0.7_e__0")
        self.devstate("192.168.1.11:42555", ts=1796849000, channel_id="canal-ip")
        out = pf.observe_devstate(self.shm, device_ip="192.168.1.11:42555")
        self.assertEqual(out["status"], pf.OBSERVED)
        self.assertEqual(out["selection"], "device_ip")
        self.assertEqual(out["ip"], "192.168.1.11:42555")
        self.assertEqual(out["channel_id"], "canal-ip")

    def test_device_ip_without_file_is_nd(self):
        out = pf.observe_devstate(self.shm, device_ip="10.9.9.9")
        self.assertEqual(out["status"], pf.ND)
        self.assertEqual(out["reason"], "no_file_for_ip")
        self.assertEqual(out["files_total"], 0)

    def test_no_files_is_nd(self):
        out = pf.observe_devstate(self.shm)
        self.assertEqual(out["status"], pf.ND)
        self.assertEqual(out["reason"], "no_files")
        self.assertIsNone(out["channel_id"])

    def test_malformed_sample_is_nd_and_does_not_hide_a_good_one(self):
        write_bytes(self.shm / (pf.DEVSTATE_PREFIX + "10.0.0.9.json"), "{not-json")
        out = pf.observe_devstate(self.shm)
        self.assertEqual(out["status"], pf.ND)
        self.assertIn(out["reason"], ("JSONDecodeError", "ValueError"))
        self.devstate("10.0.0.2", ts=300, channel_id="bueno")
        out = pf.observe_devstate(self.shm)
        self.assertEqual(out["status"], pf.OBSERVED)
        self.assertEqual(out["channel_id"], "bueno")
        self.assertEqual(out["files_total"], 2)

    def test_oversized_sample_is_nd(self):
        path = self.shm / (pf.DEVSTATE_PREFIX + "10.0.0.8.json")
        write_bytes(path, b"{" + b" " * (pf.MAX_STATE_BYTES + 16) + b"}")
        out = pf.observe_devstate(self.shm)
        self.assertEqual(out["status"], pf.ND)
        self.assertEqual(out["reason"], "file_too_large")

    def test_missing_directory_is_nd(self):
        out = pf.observe_devstate(self.tree / "no-shm")
        self.assertEqual(out["status"], pf.ND)
        self.assertEqual(out["reason"], "missing_dir")

    def test_device_name_resolves_ip_via_ape_dev_ip(self):
        write_bytes(self.dev_ip / "firestick-cali", "181.63.176.21:1796849781")
        self.devstate("181.63.176.21", ts=1796849000, channel_id="por-nombre")
        out = pf.observe_devstate(self.shm, device_name="firestick-cali",
                                  dev_ip_dir=self.dev_ip)
        self.assertEqual(out["status"], pf.OBSERVED)
        self.assertEqual(out["selection"], "ape_dev_ip")
        self.assertEqual(out["ip_source"], "ape_dev_ip")
        self.assertEqual(out["ip"], "181.63.176.21")
        self.assertEqual(out["channel_id"], "por-nombre")

    def test_device_name_without_mapping_is_declared_and_falls_back(self):
        self.devstate("10.0.0.2", ts=300, channel_id="fresco")
        out = pf.observe_devstate(self.shm, device_name="desconocido",
                                  dev_ip_dir=self.dev_ip)
        self.assertEqual(out["status"], pf.OBSERVED)
        self.assertEqual(out["selection"], "freshest")
        self.assertIsNone(out["ip_source"])
        self.assertEqual(out["dev_ip_reason"], "missing")
        self.assertEqual(out["channel_id"], "fresco")

    def test_dev_ip_file_without_ip_is_not_invented(self):
        write_bytes(self.dev_ip / "raro", "sin-ip\n")
        self.assertEqual(pf.device_ip_from_name("raro", self.dev_ip), (None, "malformed"))
        self.assertEqual(pf.device_ip_from_name("nope", self.dev_ip), (None, "missing"))

    def test_view_computes_age_and_freshness(self):
        self.devstate("10.0.0.2", ts=1796849000)
        facts = self.facts()
        view = pf.derive_view(facts, now=1796849010)
        self.assertEqual(view["devstate"]["age_s"], 10)
        self.assertTrue(view["devstate"]["fresh"])
        stale = pf.derive_view(facts, now=1796849000 + pf.DEVSTATE_MAX_AGE_S + 1)
        self.assertFalse(stale["devstate"]["fresh"])


class PolicyDeltas(Fixture):
    """(e1) último delta `device-setting` y qué claves sobreviven al allowlist."""

    def test_last_device_setting_and_key_filter(self):
        self.policy_db()
        self.insert(created=1000, settings={"ai_pq_mode": 3, "vpp_bogus_lever": 1})
        self.insert(created=1100, settings={
            "ai_pq_mode": 3,
            "hdr_conversion_mode": 1,
            "com.amazon.tv.picture_mode": "movie",
            "vpp_bogus_lever": 9,
            "ai_sr_level": "12a",
        }, device=DEVICE)
        out = pf.observe_policy(self.db, environ={})
        self.assertEqual(out["status"], pf.OBSERVED)
        self.assertEqual(out["device_setting_rows_total"], 2)
        self.assertEqual(out["ttl_default_s"], 900)
        self.assertEqual(out["allowlist_keys"], 21)
        delta = out["last_device_setting"]
        self.assertEqual(delta["created_at"], 1100)
        self.assertEqual(delta["target_device_id"], DEVICE)
        self.assertEqual(delta["settings_total"], 5)
        self.assertEqual(delta["applicable"],
                         ["ai_pq_mode", "com.amazon.tv.picture_mode", "hdr_conversion_mode"])
        self.assertEqual(delta["dropped"], ["ai_sr_level", "vpp_bogus_lever"])
        self.assertEqual(delta["namespaces"], ["global", "system"])

    def test_no_device_setting_rows(self):
        self.policy_db()
        self.insert(delta_type="ara.wake", created=1300)
        out = pf.observe_policy(self.db, environ={})
        self.assertEqual(out["status"], pf.OBSERVED)
        self.assertEqual(out["device_setting_rows_total"], 0)
        self.assertIsNone(out["last_device_setting"])
        self.assertEqual(out["reason"], "no_device_setting")

    def test_missing_database_is_nd(self):
        out = pf.observe_policy(self.db, environ={})
        self.assertEqual(out["status"], pf.ND)
        self.assertEqual(out["reason"], "missing")

    def test_corrupt_database_is_nd_not_invented(self):
        write_bytes(self.db, b"this is not a sqlite database at all")
        out = pf.observe_policy(self.db, environ={})
        self.assertEqual(out["status"], pf.ND)
        self.assertIn(out["reason"], ("DatabaseError", "OperationalError"))
        self.assertIn("detail", out)
        self.assertIsNone(out["last_device_setting"])

    def test_env_override_path(self):
        self.assertEqual(pf.policy_db_path(environ={"CONVIVA_DB_PATH": "/x/y.db"}),
                         "/x/y.db")
        self.assertEqual(pf.policy_db_path(environ={}), pf.DEFAULT_POLICY_DB)
        self.assertEqual(pf.policy_db_path("/explicit.db", environ={"CONVIVA_DB_PATH": "/x"}),
                         "/explicit.db")

    def test_default_read_mode_is_locked_ro(self):
        self.policy_db()
        self.insert(created=1200, settings={"ai_pq_mode": 3})
        out = pf.observe_policy(self.db, environ={})
        self.assertEqual(out["read_mode"], "ro")
        self.assertEqual(out["consistency"], "locked")

    def test_immutable_snapshot_mode_reads_the_same(self):
        # Respaldo medido: con `/` en solo lectura (`ProtectSystem=strict`) SQLite no
        # puede abrir con `mode=ro` (pide O_RDWR -> EROFS); `immutable=1` sí, con guardas.
        self.policy_db()
        self.insert(created=1200, settings={"ai_pq_mode": 3})
        with pf.policy_reader(self.db, prefer_immutable=True) as (conn, info):
            rows = conn.execute("SELECT COUNT(*) FROM policy_deltas").fetchone()[0]
            self.assertEqual(info["read_mode"], "ro+immutable")
            self.assertEqual(info["consistency"], "quiescent_snapshot")
        self.assertEqual(rows, 1)

    def test_snapshot_changed_mid_read_is_refused(self):
        self.policy_db()
        self.insert(created=1200, settings={"ai_pq_mode": 3})
        with self.assertRaises(pf.PolicyUnavailable):
            with pf.policy_reader(self.db, prefer_immutable=True) as (conn, _info):
                conn.execute("SELECT COUNT(*) FROM policy_deltas").fetchone()
                with open(self.db, "ab") as handle:
                    handle.write(b"\x00" * 8)      # el fichero cambia durante la lectura

    def test_writer_journal_makes_it_nd(self):
        self.policy_db()
        self.insert(created=1200, settings={"ai_pq_mode": 3})
        write_bytes(pathlib.Path(str(self.db) + "-journal"), b"hot journal")
        facts = self.observe_policy()
        self.assertEqual(facts["status"], pf.ND)
        self.assertEqual(facts["reason"], "writer_active")
        self.assertIsNone(facts["last_device_setting"])
        live = pf.policy_live(self.db, now=1500, device_id=DEVICE, environ={})
        self.assertEqual(live["status"], pf.ND)
        self.assertEqual(live["reason"], "writer_active")

    def observe_policy(self):
        return pf.observe_policy(self.db, environ={})

    def test_allowlist_mirror_shape(self):
        self.assertEqual(len(pf.SETTINGS_NS_MAP), 21)
        self.assertEqual(set(pf.SETTINGS_NS_MAP.values()), {"global", "system"})
        self.assertTrue(pf.setting_is_applicable("ai_pq_mode", 3))
        self.assertTrue(pf.setting_is_applicable("ai_pq_mode", "3"))
        self.assertTrue(pf.setting_is_applicable("com.amazon.tv.picture_mode", "movie"))
        # ape_mesh.php:576 acepta también un entero de hasta 3 cifras en el vocabulario
        # de texto de Amazon (0-999); lo que no pasa es una palabra fuera de la lista.
        self.assertTrue(pf.setting_is_applicable("com.amazon.tv.picture_mode", "3"))
        self.assertFalse(pf.setting_is_applicable("com.amazon.tv.picture_mode", "silly"))
        self.assertFalse(pf.setting_is_applicable("hdr_conversion_mode", "on"))
        self.assertFalse(pf.setting_is_applicable("not_a_lever", 1))

    def test_mirror_matches_php_source_when_present(self):
        php = pathlib.Path("/var/www/html/prisma/lib/ape_mesh.php")
        if not php.is_file():
            self.skipTest("ape_mesh.php not present on this host")
        text = php.read_text(encoding="utf-8", errors="replace")
        start = text.index("function ape_ff_settings_ns_map")
        end = text.index("ape_ff_device_settings_from_delta", start)
        pairs = dict(re.findall(
            r"'((?:com\.amazon\.tv\.)?[a-z0-9_]+)'\s*=>\s*'(global|system)'",
            text[start:end]))
        self.assertEqual(pairs, pf.SETTINGS_NS_MAP)


class PolicyLive(Fixture):
    """Vista con reloj: vigentes y el delta que aplicaría al device."""

    def setUp(self):
        super().setUp()
        self.policy_db()
        self.insert(created=1000, ttl=900, settings={"ai_pq_mode": 3})           # id 1
        self.insert(created=1100, ttl=900, device="*",
                    settings={"hdr_conversion_mode": 1})                        # id 2
        self.insert(created=1200, ttl=900, device=DEVICE,
                    settings={"ai_pq_mode": 1, "com.amazon.tv.picture_mode": "movie"})  # id 3
        self.insert(created=1300, ttl=900, delta_type="ara.wake", device=DEVICE)  # id 4

    def test_vigentes_and_device_delta(self):
        live = pf.policy_live(self.db, now=1500, device_id=DEVICE, environ={})
        self.assertEqual(live["status"], pf.OBSERVED)
        self.assertEqual(live["rows_total"], 4)
        self.assertEqual(live["by_type"], {"device-setting": 3, "ara.wake": 1})
        self.assertEqual(live["vigentes_total"], 4)
        self.assertEqual(live["device_delta"]["id"], 3)
        self.assertEqual(live["device_delta"]["applicable"],
                         ["ai_pq_mode", "com.amazon.tv.picture_mode"])

    def test_expired_global_delta_is_excluded(self):
        live = pf.policy_live(self.db, now=1950, device_id=DEVICE, environ={})
        self.assertEqual(live["vigentes_total"], 3)
        self.assertEqual(live["device_delta"]["id"], 3)
        live = pf.policy_live(self.db, now=2150, device_id=DEVICE, environ={})
        self.assertEqual(live["device_delta"], None)
        self.assertEqual(live["reason"], "no_vigente_for_device")

    def test_other_device_delta_never_applies(self):
        live = pf.policy_live(self.db, now=1500, device_id=DEVICE32, environ={})
        # Solo casan los globales ('' / '*' / NULL); el id 3 es de otro device.
        self.assertEqual(live["device_delta"]["id"], 2)

    def test_without_device_there_is_no_delta(self):
        live = pf.policy_live(self.db, now=1500, device_id=None, environ={})
        self.assertIsNone(live["device_delta"])
        self.assertEqual(live["reason"], "no_device")

    def test_legacy_device_name_matches_the_producer_key(self):
        # Medido en el VPS: `pq-profile-sync` etiqueta con el nombre legacy, no con
        # el id AURE de 32 hex; el puente por nombre es explícito y se declara.
        self.insert(created=1400, ttl=900, device="firestick-cali",
                    settings={"ai_pq_mode": 3})   # id 5
        live = pf.policy_live(self.db, now=1500, device_id=DEVICE32,
                              device_name="firestick-cali", environ={})
        self.assertEqual(live["device_delta"]["id"], 5)
        self.assertEqual(live["matched_by"], "device_name")
        by_id = pf.policy_live(self.db, now=1500, device_id=DEVICE, environ={})
        self.assertEqual(by_id["device_delta"]["id"], 3)
        self.assertEqual(by_id["matched_by"], "device_id")


class BridgeFlag(Fixture):
    """(e2) APE_4K_BRIDGE_ENABLED en el productor (PHP-FPM), no en el cerebro."""

    def test_enabled_one_is_effective(self):
        self.pool("www.conf", "1")
        out = self.flag()
        self.assertEqual(out["status"], pf.OBSERVED)
        self.assertTrue(out["effective"])
        self.assertEqual(out["raw"], "1")
        self.assertFalse(out["conflict"])
        self.assertEqual(len(out["occurrences"]), 1)
        self.assertEqual(out["occurrences"][0]["line"], 2)
        self.assertEqual(out["producer"], pf.BRIDGE_PRODUCER)

    def test_disabled_zero_is_false(self):
        self.pool("www.conf", "0")
        out = self.flag()
        self.assertFalse(out["effective"])
        self.assertEqual(out["raw"], "0")

    def test_quoted_and_commented_values(self):
        write_bytes(self.pools / "www.conf",
                    '[www]\nenv[APE_4K_BRIDGE_ENABLED] = "1" ; encendido\n')
        out = self.flag()
        self.assertEqual(out["raw"], "1")
        self.assertTrue(out["effective"])

    def test_empty_value_is_declared_disabled(self):
        write_bytes(self.pools / "www.conf", "[www]\nenv[APE_4K_BRIDGE_ENABLED] = \n")
        out = self.flag()
        self.assertEqual(out["status"], pf.OBSERVED)
        self.assertEqual(out["raw"], "")
        self.assertFalse(out["effective"])

    def test_absent_flag_is_nd(self):
        write_bytes(self.pools / "www.conf", "[www]\n; nothing here\n")
        out = self.flag()
        self.assertEqual(out["status"], pf.ND)
        self.assertEqual(out["reason"], "flag_not_declared")
        self.assertIsNone(out["effective"])

    def test_conflicting_pools_do_not_pick_a_side(self):
        self.pool("a.conf", "1")
        self.pool("b.conf", "0")
        out = self.flag()
        self.assertEqual(out["status"], pf.OBSERVED)
        self.assertTrue(out["conflict"])
        self.assertEqual(out["reason"], "conflicting_values")
        self.assertIsNone(out["effective"])
        self.assertEqual(out["values"], ["0", "1"])

    def test_brain_process_env_is_reported_separately(self):
        self.pool("www.conf", "0")
        out = self.flag(environ={pf.BRIDGE_FLAG: "1"})
        self.assertFalse(out["effective"])          # el productor manda
        self.assertEqual(out["brain_process_env"], "1")


class Composition(Fixture):
    """facts.platform completo, N/D por sección y sin reloj dentro del digest."""

    def test_complete_observation(self):
        self.devstate("10.0.0.2", ts=1796849000)
        self.pool("www.conf", "1")
        write_json(self.jit / ".reconciled", {"at": 1796848919024,
                                              "release": self.release_id})
        self.policy_db()
        self.insert(created=1200, ttl=900, device=DEVICE,
                    settings={"ai_pq_mode": 3})
        facts = self.facts()
        self.assertEqual(facts["schema"], pf.SCHEMA_PLATFORM)
        self.assertEqual(facts["missing"], [])
        self.assertEqual(facts["resolve_php"]["status"], pf.OBSERVED)
        self.assertEqual(facts["jit"]["aligned"], True)
        self.assertEqual(facts["devstate"]["channel_id"], "sky-sports-1")
        self.assertEqual(facts["policy"]["last_device_setting"]["id"], 1)
        self.assertTrue(facts["flags"][pf.BRIDGE_FLAG]["effective"])

    def test_everything_missing_is_nd_not_zero(self):
        empty = self.base / "empty"
        empty.mkdir()
        facts = pf.platform_facts(resolve_php=empty / "r.php", pulse_wrap=empty / "p.js",
                                  jit_root=empty / "jit", devstate_dir=empty / "shm",
                                  policy_db=empty / "conviva.db",
                                  fpm_pool_dir=empty / "pools", environ={})
        self.assertEqual(sorted(facts["missing"]),
                         ["devstate", "flags.APE_4K_BRIDGE_ENABLED", "jit", "policy",
                          "pulse_wrap", "resolve_php"])
        self.assertEqual(facts["policy"]["status"], pf.ND)
        self.assertIsNone(facts["policy"]["last_device_setting"])
        self.assertIsNone(facts["flags"][pf.BRIDGE_FLAG]["effective"])

    def test_facts_never_carry_the_clock(self):
        self.devstate("10.0.0.2", ts=1796849000)
        one = self.facts()
        two = self.facts()
        self.assertNotIn("as_of_unix", json.dumps(one))
        self.assertEqual(qb.digest(one), qb.digest(two))
        view_a = pf.derive_view(one, now=1796849010, device_id=DEVICE)
        view_b = pf.derive_view(one, now=1796849900, device_id=DEVICE)
        self.assertEqual(view_a["as_of_unix"], 1796849010)
        self.assertEqual(view_b["as_of_unix"], 1796849900)
        self.assertEqual(view_a["devstate"]["age_s"], 10)
        self.assertEqual(view_b["devstate"]["age_s"], 900)

    def test_platform_survives_the_brain_sanitizer(self):
        self.pool("www.conf", "1")
        platform = self.facts()
        clean = qb.sanitize_facts({"schema": qb.SCHEMA_FACTS, "platform": platform})
        self.assertIn("platform", clean)
        self.assertEqual(clean["platform"]["resolve_php"]["sha256"],
                         platform["resolve_php"]["sha256"])
        self.assertIn("flags", clean["platform"])
        # El allowlist espejo no es una clave secreta: sobrevive intacto.
        self.assertEqual(clean["platform"]["policy"]["allowlist_keys"], 21)

    def test_advice_is_not_coupled_to_platform(self):
        base = {"schema": qb.SCHEMA_FACTS, "playback": "PLAYING",
                "publication": {"buffer_ms": 5000, "measurement_fresh": True},
                "session": {}, "player": {"path": "ott"}, "probe": {},
                "profile": {"id": "P3"}, "buffer_floor_ms": 4000}
        with_platform = dict(base, platform=self.facts())
        one = qb.advise(base, now=1000)
        two = qb.advise(with_platform, now=1000)
        self.assertEqual(one["decision"], "HOLD")
        self.assertEqual(two["decision"], one["decision"])
        self.assertEqual(two["settings"], one["settings"])
        self.assertNotEqual(two["facts_digest"], one["facts_digest"])


class ReadOnly(Fixture):
    """El observador no escribe: ni en fixtures, ni en /dev/shm, ni en módulos."""

    def test_fixture_tree_is_untouched(self):
        self.devstate("10.0.0.2", ts=1796849000)
        self.pool("www.conf", "1")
        write_json(self.jit / ".reconciled", {"at": 1796848919024,
                                              "release": self.release_id})
        self.policy_db()
        self.insert(created=1200, ttl=900, device=DEVICE, settings={"ai_pq_mode": 3})
        before = snapshot(self.tree)
        facts = self.facts()
        pf.derive_view(facts, now=1796849010, device_id=DEVICE)
        self.assertEqual(snapshot(self.tree), before)

    def test_real_defaults_create_nothing(self):
        shm = pathlib.Path(pf.DEFAULT_DEVSTATE_DIR)
        before = set(shm.glob(pf.DEVSTATE_PREFIX + "*.json")) if shm.is_dir() else set()
        facts = pf.platform_facts()
        after = set(shm.glob(pf.DEVSTATE_PREFIX + "*.json")) if shm.is_dir() else set()
        self.assertEqual(before, after)
        self.assertEqual(facts["schema"], pf.SCHEMA_PLATFORM)

    def test_source_has_no_write_path(self):
        source = (ROOT / "server" / "platform_facts.py").read_text(encoding="utf-8")
        for token in ("write_text(", "write_bytes(", '.open("w', ".open('w",
                      "mkdir(", "unlink(", "rmtree(", "chmod(", "chown(",
                      "rename(", "os.replace(", "subprocess", "shutil",
                      "os.system", "import time", "time.time(", "datetime",
                      "journal_mode", "adb "):
            self.assertNotIn(token, source, f"write/exec path in platform_facts: {token}")
        self.assertIn("?mode=ro", source)
        self.assertIn("uri=True", source)


class ServiceIntegration(Fixture):
    """El cerebro publica `facts.platform` y la vista sin romper el advice."""

    def _args(self, **over):
        from types import SimpleNamespace
        self.policy_db()
        self.insert(created=1200, ttl=900, device=DEVICE32, settings={"ai_pq_mode": 3})
        self.pool("www.conf", "1")
        state = write_json(self.base / "state.json", {
            "last_device": DEVICE32, "playback": "PLAYING",
            "publication": {"state_name": "MATCHED", "buffer_ms": 5000,
                            "measurement_fresh": True,
                            "metadata": {"title": "CANAL FHD"}}})
        args = SimpleNamespace(
            ott_state=str(state), master=str(self.base / "missing-master.json"),
            lab=str(self.base / "missing-lab.json"),
            out=str(self.base / "out" / "brain-state.json"),
            budget=str(self.base / "out" / "budget.json"),
            advice_dir=str(self.base / "out" / "advice"), advice_ttl=30,
            interval=10, platform=True, resolve_php=str(self.resolve),
            pulse_wrap=str(self.wrap), jit_root=str(self.jit),
            devstate_dir=str(self.shm), devstate_max_age=pf.DEVSTATE_MAX_AGE_S,
            policy_db=str(self.db), fpm_pool_dir=str(self.pools), device_ip=None)
        for key, value in over.items():
            setattr(args, key, value)
        pathlib.Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        return args

    def test_tick_includes_platform_facts_and_view(self):
        self.devstate("10.0.0.2", ts=1796849000)
        args = self._args()
        before = snapshot(self.tree)
        doc = svc.tick(args, 1)
        disk = json.loads(pathlib.Path(args.out).read_text(encoding="utf-8"))
        self.assertEqual(disk["facts"]["platform"]["schema"], pf.SCHEMA_PLATFORM)
        self.assertEqual(disk["facts"]["platform"]["policy"]["db_path"], str(self.db))
        self.assertEqual(disk["facts"]["platform"]["devstate"]["channel_id"],
                         "sky-sports-1")
        self.assertEqual(disk["platform"]["schema"], pf.SCHEMA_PLATFORM_VIEW)
        self.assertEqual(disk["platform"]["policy"]["status"], pf.OBSERVED)
        self.assertEqual(disk["advice"]["decision"], "HOLD")
        self.assertEqual(doc["advice"]["facts_digest"], disk["advice"]["facts_digest"])
        self.assertEqual(snapshot(self.tree), before)  # observar no tocó la plataforma

    def test_tick_can_disable_platform(self):
        args = self._args(platform=False)
        doc = svc.tick(args, 1)
        self.assertNotIn("platform", doc["facts"])
        self.assertEqual(doc["platform"]["policy"]["status"], pf.ND)

    def test_facts_from_without_platform_keeps_shape(self):
        facts = svc.facts_from({"playback": "INACTIVE"}, {})
        self.assertNotIn("platform", facts)
        facts = svc.facts_from({"playback": "INACTIVE"}, {},
                               platform=self.facts())
        self.assertEqual(facts["platform"]["schema"], pf.SCHEMA_PLATFORM)


if __name__ == "__main__":
    unittest.main(verbosity=2)
