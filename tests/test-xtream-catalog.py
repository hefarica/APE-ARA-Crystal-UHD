import importlib.util, json, pathlib, sys, tempfile, threading, unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("xtream_catalog", ROOT / "server/xtream_catalog.py")
xc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(xc)

ACCOUNTS = {
    "a": {"user": "ua", "pass": "pa", "streams": [
        {"stream_id": 11, "name": "A UNO", "category_id": "1", "epg_channel_id": "e11", "stream_icon": "http://i/1.png"},
        {"stream_id": 12, "name": "A DOS", "category_id": "1", "epg_channel_id": "", "stream_icon": ""},
        {"stream_id": 13, "name": "A TRES", "category_id": "2", "epg_channel_id": "e13", "stream_icon": ""},
    ]},
    "b": {"user": "ub", "pass": "pb", "streams": [
        {"stream_id": 21, "name": "B UNO", "category_id": "9", "epg_channel_id": "e21", "stream_icon": ""},
        {"stream_id": 22, "name": "B DOS", "category_id": "9", "epg_channel_id": "", "stream_icon": ""},
    ]},
}
CATS = {"a": [{"category_id": "1", "category_name": "DEPORTES"},
              {"category_id": "2", "category_name": "CINE"}],
        "b": [{"category_id": "9", "category_name": "MUSICA"}]}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        return

    def _send(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):  # noqa: N802
        p = urlparse(self.path)
        parts = p.path.strip("/").split("/")
        if len(parts) != 2 or parts[1] != "player_api.php" or parts[0] not in ACCOUNTS:
            self._send(404, {"error": "no"})
            return
        acc = ACCOUNTS[parts[0]]
        q = parse_qs(p.query)
        if (q.get("username") or [""])[0] != acc["user"] or (q.get("password") or [""])[0] != acc["pass"]:
            self._send(200, {"user_info": {"auth": 0}})
            return
        action = (q.get("action") or [""])[0]
        if not action:
            self._send(200, {"user_info": {"auth": 1, "status": "Active"}})
            return
        if action == "get_live_categories":
            self._send(200, CATS[parts[0]])
            return
        if action == "get_live_streams":
            self._send(200, acc["streams"])
            return
        self._send(200, [])


class XtreamCatalog(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        cls.port = cls.srv.server_address[1]
        cls.th = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.th.start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def acc(self, key, enabled=True, user=None, password=None):
        base = f"http://127.0.0.1:{self.port}/{key}"
        return xc.Account(id=key, base_url=base, username=user or ACCOUNTS[key]["user"],
                          password=password or ACCOUNTS[key]["pass"], enabled=enabled)

    def test_two_accounts_isomorphic_and_deterministic(self):
        cat = xc.build([self.acc("a"), self.acc("b")])
        self.assertEqual(len(cat.entries), 5)
        self.assertEqual(cat.accounts_ok, ["a", "b"])
        keys = [e.key() for e in cat.entries]
        self.assertEqual(keys, sorted(keys))
        t1 = xc.render_m3u(cat)
        t2 = xc.render_m3u(xc.build([self.acc("a"), self.acc("b")]))
        self.assertEqual(t1, t2)
        self.assertTrue(t1.startswith("#EXTM3U"))
        self.assertEqual(t1.count("#EXTINF"), 5)
        self.assertIn('group-title="DEPORTES"', t1)
        self.assertIn('group-title="MUSICA"', t1)
        self.assertIn("/live/ua/pa/11.m3u8", t1)
        self.assertIn("/live/ub/pb/21.m3u8", t1)

    def test_disable_account_removes_its_channels(self):
        cat = xc.build([self.acc("a"), self.acc("b", enabled=False)])
        self.assertEqual(len(cat.entries), 3)
        self.assertEqual(cat.accounts_ok, ["a"])
        self.assertTrue(all(e.account == "a" for e in cat.entries))

    def test_bad_credentials_reported_not_fatal(self):
        cat = xc.build([self.acc("a"), self.acc("b", password="mala")])
        self.assertEqual(len(cat.entries), 3)
        self.assertEqual(cat.accounts_error, ["b"])

    def test_floor_blocks_small_catalog(self):
        cat = xc.build([self.acc("b")])
        with tempfile.TemporaryDirectory() as d:
            code, msg, target = xc.publish(xc.render_m3u(cat), pathlib.Path(d), floor=100,
                                           skip_unchanged=False, dry_run=False)
            self.assertEqual(code, 3)
            self.assertIn("suelo", msg)
            self.assertEqual(list(pathlib.Path(d).glob("*.m3u8")), [])

    def test_publish_is_idempotent_when_unchanged(self):
        cat = xc.build([self.acc("a"), self.acc("b")])
        text = xc.render_m3u(cat)
        with tempfile.TemporaryDirectory() as d:
            out = pathlib.Path(d)
            code, msg, p1 = xc.publish(text, out, floor=1, skip_unchanged=True, dry_run=False)
            self.assertEqual(code, 0)
            self.assertIsNotNone(p1)
            files1 = sorted(out.glob("*.m3u8"))
            code, msg, p2 = xc.publish(text, out, floor=1, skip_unchanged=True, dry_run=False)
            files2 = sorted(out.glob("*.m3u8"))
            self.assertEqual(code, 0)
            self.assertIn("sin cambios", msg)
            self.assertEqual(len(files1), 1)
            self.assertEqual(files1, files2)

    def test_registry_schema_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "reg.json"
            p.write_text(json.dumps({"schema": "otro/1", "accounts": []}), encoding="utf-8")
            with self.assertRaises(SystemExit):
                xc.load_registry(p)

    def test_tvg_id_sanitized_for_jit(self):
        import re
        ok = re.compile(r"^[A-Za-z0-9_.-]{1,80}$")
        cases = ["rtshfemijë.al", "┃NL┃ L1 LIMBURG ⏺ʳᵉᶜ", "Canal Sur Andalucía",
                 "La Resistencia 24H", ""]
        for i, raw in enumerate(cases):
            got = xc.sanitize_id(raw, "principal", 100 + i)
            self.assertTrue(ok.match(got), f"{raw!r} -> {got!r}")
        self.assertEqual(xc.sanitize_id("rtshfemijë.al", "principal", 1), "rtshfemije.al")
        self.assertEqual(xc.sanitize_id("", "principal", 7), "principal-7")



if __name__ == "__main__":
    unittest.main(verbosity=2)

