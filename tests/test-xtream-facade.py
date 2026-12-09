import json, pathlib, subprocess, sys, tempfile, threading, time, unittest, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

ROOT = pathlib.Path(__file__).resolve().parents[1]
PY = sys.executable
CLIP = ROOT.parent.parent / "work" / "g1" / "clip"
if not CLIP.is_dir():
    CLIP = pathlib.Path(r"work\g1\clip").resolve()

TS = b"\x47" + b"\x00" * 187


class Mock(BaseHTTPRequestHandler):
    FAIL = False
    def log_message(self, *a):
        return

    def send(self, code, body=b"", ctype="application/json"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):  # noqa: N802
        p = urlparse(self.path)
        q = parse_qs(p.query)
        if Mock.FAIL and p.path.startswith("/a/live/"):
            self.send(503, b"down", "text/plain")
            return
        if p.path == "/a/player_api.php":
            if (q.get("username") or [""])[0] != "ua" or (q.get("password") or [""])[0] != "pa":
                self.send(200, json.dumps({"user_info": {"auth": 0}}).encode())
                return
            action = (q.get("action") or [""])[0]
            if not action:
                self.send(200, json.dumps({"user_info": {"auth": 1}}).encode())
            elif action == "get_live_categories":
                self.send(200, json.dumps([{"category_id": "1", "category_name": "DEPORTES"}]).encode())
            elif action == "get_live_streams":
                self.send(200, json.dumps([{"stream_id": 101, "name": "PROV ONE", "category_id": "1",
                                            "epg_channel_id": "e1", "stream_icon": ""}]).encode())
            else:
                self.send(200, b"[]")
            return
        if p.path == "/a/live/ua/pa/101.m3u8":
            body = b"#EXTM3U\n#EXT-X-VERSION:3\n#EXTINF:2.0,\nseg000.ts\n#EXT-X-ENDLIST\n"
            self.send(200, body, "application/vnd.apple.mpegurl")
            return
        if p.path == "/a/live/ua/pa/seg000.ts":
            self.send(200, TS, "video/mp2t")
            return
        if p.path.startswith("/clip/"):
            rel = p.path[len("/clip/"):]
            f = CLIP / rel
            if f.is_file():
                self.send(200, f.read_bytes(), "application/vnd.apple.mpegurl" if rel.endswith(".m3u8") else "video/mp2t")
                return
        self.send(404)


def wait(url, tries=80):
    for _ in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=2) as r:
                if r.status == 200:
                    return True
        except Exception:  # noqa: BLE001
            time.sleep(0.1)
    return False


def get(url, timeout=20):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return r.status, r.read()


class Facade(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mock = ThreadingHTTPServer(("127.0.0.1", 0), Mock)
        threading.Thread(target=cls.mock.serve_forever, daemon=True).start()
        mport = cls.mock.server_address[1]
        cls.tmp = tempfile.TemporaryDirectory()
        cfg = {
            "bind": "127.0.0.1", "port": 0, "public_base": None,
            "facade": {"username": "ape", "password": "ape-local"},
            "default_profile": "AUTO",
            "providers": [{"name": "mock", "base_url": f"http://127.0.0.1:{mport}/a",
                           "username": "ua", "password": "pa"},
                          {"name": "dead", "base_url": "http://127.0.0.1:9/a",
                           "username": "x", "password": "y", "timeout": 1.0}],
            "lab_channels": [{"id": 900001, "name": "APE LAB", "group": "APE LAB",
                              "url": f"http://127.0.0.1:{mport}/clip/index.m3u8"}],
            "cache": {"index_ttl": 60, "source_ttl": 60},
        }
        # puerto libre fijo para el facade
        cls.fport = 8791
        cfg["port"] = cls.fport
        cfg["public_base"] = f"http://127.0.0.1:{cls.fport}"
        p = pathlib.Path(cls.tmp.name) / "cfg.json"
        p.write_text(json.dumps(cfg), encoding="utf-8")
        cls.proc = subprocess.Popen([PY, str(ROOT / "server/xtream_facade.py"), "--config", str(p)],
                                    stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        cls.base = f"http://127.0.0.1:{cls.fport}"
        assert wait(cls.base + "/ape/healthz"), "facade no arranca"

    @classmethod
    def tearDownClass(cls):
        cls.proc.terminate()
        cls.mock.shutdown()
        cls.tmp.cleanup()

    def api(self, action=""):
        u = f"{self.base}/player_api.php?username=ape&password=ape-local"
        if action:
            u += f"&action={action}"
        st, body = get(u)
        return st, json.loads(body)

    def test_streams_include_provider_and_lab(self):
        st, streams = self.api("get_live_streams")
        ids = sorted(s["stream_id"] for s in streams)
        self.assertEqual(st, 200)
        self.assertIn(101, ids)
        self.assertIn(900001, ids)
        lab = next(s for s in streams if s["stream_id"] == 900001)
        self.assertEqual(lab["name"], "APE LAB")

    def test_lab_channel_served_through_facade(self):
        st, body = get(f"{self.base}/live/ape/ape-local/900001.m3u8")
        text = body.decode()
        self.assertEqual(st, 200)
        self.assertIn("#EXT", text)
        self.assertIn("/ape/s/", text)

    def test_lab_segment_proxied(self):
        _, body = get(f"{self.base}/live/ape/ape-local/900001.m3u8")
        seg = next(l.strip() for l in body.decode().splitlines() if "/ape/s/" in l)
        st, data = get(seg)
        self.assertEqual(st, 200)
        self.assertGreater(len(data), 1000)

    def test_provider_channel_still_works(self):
        st, body = get(f"{self.base}/live/ape/ape-local/101.m3u8")
        self.assertEqual(st, 200)
        self.assertIn("/ape/s/", body.decode())

    def test_dead_provider_does_not_break_catalog(self):
        st, streams = self.api("get_live_streams")
        ids = {s["stream_id"] for s in streams}
        self.assertEqual(st, 200)
        self.assertIn(101, ids)
        self.assertIn(900001, ids)

    def test_bad_facade_password(self):
        st, body = get(f"{self.base}/player_api.php?username=ape&password=mala")
        self.assertEqual(st, 200)
        self.assertEqual(json.loads(body)["user_info"]["auth"], 0)

    def test_unknown_channel_is_404(self):
        try:
            get(f"{self.base}/live/ape/ape-local/999999.m3u8")
            self.fail("debería ser 404")
        except urllib.error.HTTPError as exc:
            self.assertEqual(exc.code, 404)



    def test_provider_outage_keeps_lab_alive(self):
        Mock.FAIL = True
        try:
            try:
                get(f"{self.base}/live/ape/ape-local/101.m3u8")
                self.fail("el canal del proveedor debería fallar")
            except urllib.error.HTTPError as exc:
                self.assertIn(exc.code, (502, 503))
            st, body = get(f"{self.base}/live/ape/ape-local/900001.m3u8")
            self.assertEqual(st, 200)
            self.assertIn("/ape/s/", body.decode())
        finally:
            Mock.FAIL = False
        st, _ = get(f"{self.base}/live/ape/ape-local/101.m3u8")
        self.assertEqual(st, 200)


if __name__ == "__main__":
    unittest.main(verbosity=2)



