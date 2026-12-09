import json,os,pathlib,socket,subprocess,sys,tempfile,time,unittest,uuid
from urllib.error import HTTPError,URLError
from urllib.request import ProxyHandler,Request,build_opener

ROOT=pathlib.Path(__file__).resolve().parents[1]
PACKAGE="studio.scillarium.ottnavigator"
CATALOG="""#EXTM3U x-tvg-url="" refresh="1800"
#EXTINF:-1 tvg-id="principal-1234" tvg-name="COL┃ TELE CARIBE FHD" tvg-logo="" group-title="COL┃ COLOMBIA",COL┃ TELE CARIBE FHD
http://line.mytvtvone.com/live/USER/PASS/1234.m3u8
#EXTINF:-1 tvg-id="principal-5678" tvg-name="COL┃ TELE CAFE HD" tvg-logo="" group-title="COL┃ COLOMBIA",COL┃ TELE CAFE HD
http://line.mytvtvone.com/live/USER/PASS/5678.m3u8
"""


class MediaSessionBridge(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix="ape-ott-session-")
        self.addCleanup(self.tmp.cleanup)
        p=pathlib.Path(self.tmp.name)
        (p/"lists").mkdir()
        (p/"lists/APE_LISTA_1796819504850_XTREAM.m3u8").write_text(CATALOG,encoding="utf-8")
        (p/"store").mkdir()
        (p/"store/xtream-accounts.json").write_text(json.dumps({
            "schema":"ape.xtream.accounts/1",
            "accounts":[{"id":"principal","label":"Proveedor principal",
                         "base_url":"http://line.mytvtvone.com","enabled":True}]}),encoding="utf-8")
        with socket.socket() as s:
            s.bind(("127.0.0.1",0));self.port=s.getsockname()[1]
        self.url=f"http://127.0.0.1:{self.port}/ape/ott/"
        self.open=build_opener(ProxyHandler({})).open
        self.tokens={k:uuid.uuid4().hex+uuid.uuid4().hex for k in ("read","write","agent","ara","omega","aure")}
        self.device=uuid.uuid4().hex
        self.agent=uuid.uuid4().hex
        self.device_token=uuid.uuid4().hex+uuid.uuid4().hex
        import hashlib
        (p/"keys.json").write_text(json.dumps(
            {hashlib.sha256(self.device_token.encode()).hexdigest():self.device}),encoding="utf-8")
        env={k:v for k,v in os.environ.items() if not k.startswith("APE_")}
        for kind in ("ara","omega","aure"):
            (p/(kind+".token")).write_text(self.tokens[kind],encoding="utf-8")
        env.update(APE_STORE=str(p/"store"),APE_MASTER=str(ROOT/"server/APE-Fusion-Premium-OTT-API.json"),
            APE_PORT=str(self.port),APE_WRITE_TOKEN=self.tokens["write"],APE_READ_TOKEN=self.tokens["read"],
            APE_AGENT_TOKEN=self.tokens["agent"],APE_ARA_TOKEN_FILE=str(p/"ara.token"),
            APE_OMEGA_TOKEN_FILE=str(p/"omega.token"),APE_AURE_TOKEN_FILE=str(p/"aure.token"),
            APE_AURE_KEYS_FILE=str(p/"keys.json"),APE_MIN_FREE_BYTES="0",
            APE_CATALOG_DIR=str(p/"lists"))
        self.proc=subprocess.Popen([sys.executable,str(ROOT/"server/server.py")],env=env,cwd=str(p),
            stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        self.addCleanup(self.stop)
        for _ in range(100):
            if self.proc.poll() is not None:self.fail("isolated API stopped")
            try:
                if self.call("osd-health")[0]==200:break
            except (OSError,URLError):pass
            time.sleep(.05)
        else:self.fail("isolated API did not start")
        self.seq=0

    def stop(self):
        if self.proc.poll() is None:
            self.proc.terminate()
            try:self.proc.wait(5)
            except subprocess.TimeoutExpired:self.proc.kill();self.proc.wait(5)

    def call(self,route,payload=None,auth=None,headers=None):
        h={"Accept":"application/json"}
        if headers:h.update(headers)
        if auth:h["Authorization"]="Bearer "+auth
        b=None
        if payload is not None:
            h["Content-Type"]="application/json";b=json.dumps(payload).encode()
        try:
            with self.open(Request(self.url+route,data=b,headers=h),timeout=5) as r:
                return r.status,r.read()
        except HTTPError as e:return e.code,e.read()

    def media(self,event="activated",title="COL┃ TELE CARIBE FHD",display_title=None,state=3,active=True,
              updated=1000,received=1100,sample_age=0,position=0,buffered=5024,token="a"*32,seq=None,**extra):
        self.seq=self.seq+1 if seq is None else seq
        session={"package":PACKAGE,"token_hash":token,"active":active,"state":state,
                 "state_name":"PLAYING" if state==3 else "NONE","actions":5,
                 "position_ms":position,"buffered_ms":buffered,"speed":1.0,
                 "updated_ms":updated,"received_ms":received,
                 "metadata":{"title":title,"media_id":None,"artist":None,"album":None,"display_title":display_title}}
        body={"schema":"ape.ott.media_session/1","device_id":self.device,"agent_session":self.agent,
              "seq":self.seq,"event":event,"sample_age_ms":sample_age,"session":session,"fixture":False}
        body.update(extra)
        return body

    def post(self,payload,auth=None,headers=None):
        code,body=self.call("ott-session",payload,auth or self.tokens["aure"],
                            headers or {"X-APE-Device-ID":self.device})
        return code,(json.loads(body) if body and code==200 else None)

    def state(self):
        code,body=self.call("ott-state/"+self.tokens["read"])
        self.assertEqual(code,200)
        return json.loads(body)

    def test_activation_maps_channel_and_account(self):
        code,r=self.post(self.media())
        self.assertEqual(code,200)
        v=r["state"]
        self.assertEqual(r["playback"],"ACTIVE")
        self.assertEqual(v["active_channel"]["name"],"COL┃ TELE CARIBE FHD")
        self.assertEqual(v["active_channel"]["account"],"line.mytvtvone.com")
        self.assertEqual(v["active_channel"]["stream_id"],1234)
        self.assertEqual(v["active_provider"]["id"],"line.mytvtvone.com")
        self.assertEqual(v["active_provider"]["label"],"Proveedor principal")
        self.assertEqual(v["publication"]["buffer_ms"],5024)
        self.assertTrue(v["publication"]["measurement_fresh"])
        self.assertEqual(v["providers"]["line.mytvtvone.com"]["state"],"PLAYING")

    def test_unknown_title_is_never_guessed(self):
        code,r=self.post(self.media(title="X┃ CANAL INEXISTENTE"))
        self.assertEqual(code,200)
        v=r["state"]
        self.assertIsNone(v["active_channel"])
        self.assertIsNone(v["active_provider"])
        self.assertEqual(v["unresolved_title"],"X┃ CANAL INEXISTENTE")
        self.assertEqual(r["playback"],"ACTIVE")

    def test_ordering_is_per_agent_session(self):
        self.assertEqual(self.post(self.media(seq=5))[0],200)
        self.assertEqual(self.post(self.media(seq=5))[0],409)
        self.assertEqual(self.post(self.media(seq=4))[0],409)
        self.assertEqual(self.post(self.media(seq=6))[0],200)

    def test_deactivation_clears_playback(self):
        self.post(self.media(event="activated"))
        code,r=self.post(self.media(event="deactivated",active=False,state=1,
                                    title="COL┃ TELE CARIBE FHD",updated=2000,received=2100))
        self.assertEqual(code,200)
        self.assertEqual(r["playback"],"INACTIVE")

    def test_buffer_omitted_when_publication_is_stale(self):
        code,r=self.post(self.media(updated=1000,received=6100))
        self.assertEqual(code,200)
        pub=r["state"]["publication"]
        self.assertFalse(pub["measurement_fresh"])
        self.assertIsNone(pub["buffer_ms"])
        self.assertEqual(pub["publication_age_ms"],5100)

    def test_device_scope_is_enforced(self):
        code,_=self.post(self.media(),auth=self.device_token,headers={"X-APE-Device-ID":uuid.uuid4().hex})
        self.assertEqual(code,403)
        code,_=self.post(self.media(),auth=self.device_token,headers={"X-APE-Device-ID":self.device})
        self.assertEqual(code,200)
        self.assertEqual(self.post(self.media(),auth=uuid.uuid4().hex)[0],404)

    def test_identical_observation_is_idempotent(self):
        first=self.post(self.media(seq=1,title="COL┃ TELE CAFE HD",updated=1000,received=1100))[1]["state"]
        second=self.post(self.media(seq=2,title="COL┃ TELE CAFE HD",updated=1000,received=1100))[1]["state"]
        for key in ("playback","active_channel","active_provider","unresolved_title"):
            self.assertEqual(first[key],second[key])
        self.assertEqual(second["events"],2)

    def test_state_is_readable_and_in_status(self):
        self.post(self.media())
        v=self.state()
        self.assertEqual(v["schema"],"ape.ott.media_session.state/1")
        code,body=self.call("status/"+self.tokens["read"])
        self.assertEqual(code,200)
        self.assertEqual(json.loads(body)["ott"]["active_channel"]["name"],"COL┃ TELE CARIBE FHD")

    def test_display_title_is_used_when_title_is_absent(self):
        code,r=self.post(self.media(title=None,display_title="COL┃ TELE CARIBE FHD"))
        self.assertEqual(code,200)
        self.assertEqual(r["state"]["active_channel"]["name"],"COL┃ TELE CARIBE FHD")
        self.assertEqual(r["state"]["active_provider"]["id"],"line.mytvtvone.com")

    def test_unknown_keys_are_rejected(self):
        self.assertEqual(self.post(self.media(extra="x"))[0],400)
        self.assertEqual(self.post(self.media(fixture=True))[0],400)

    def test_missing_metadata_is_not_a_channel(self):
        code,r=self.post(self.media(title=None))
        self.assertEqual(code,200)
        self.assertIsNone(r["state"]["active_channel"])

    def test_payload_699_without_error_is_still_valid(self):
        code,r=self.post(self.media())
        self.assertEqual(code,200)
        self.assertIsNone(r["state"]["publication"]["error"])
        raw=(pathlib.Path(self.tmp.name)/"store/ott-session-state.json").read_text(encoding="utf-8")
        self.assertIn('"error":null',raw)

    def test_payload_700_error_is_accepted_and_sanitized(self):
        payload=self.media(state=7,active=False,event="state_change")
        payload["session"]["state_name"]="ERROR"
        payload["session"]["error"]=("Audio por Bluetooth desconectado "
                                    "https://line.example/live/USER/PASS/1234.m3u8 token=abc123DEF")
        code,r=self.post(payload)
        self.assertEqual(code,200)
        publication=r["state"]["publication"]
        self.assertEqual(publication["state_name"],"ERROR")
        self.assertEqual(publication["error"],
                         "Audio por Bluetooth desconectado [url] token=[redacted]")
        self.assertLessEqual(len(publication["error"]),160)
        self.assertEqual(r["playback"],"INACTIVE")
        storage=(pathlib.Path(self.tmp.name)/"store")
        for name in ("ott-session-state.json","ott-session-events.jsonl"):
            raw=(storage/name).read_text(encoding="utf-8")
            self.assertNotIn("https://",raw,name)
            self.assertNotIn("abc123DEF",raw,name)
            self.assertNotIn("PASS/1234",raw,name)
        body=json.dumps(r)
        self.assertNotIn("https://",body)
        self.assertNotIn("abc123DEF",body)

    def test_error_must_be_text_and_is_bounded(self):
        payload=self.media();payload["session"]["error"]=123
        self.assertEqual(self.post(payload)[0],400)
        payload=self.media();payload["session"]["error"]="x"*500
        code,r=self.post(payload)
        self.assertEqual(code,200)
        self.assertEqual(len(r["state"]["publication"]["error"]),160)
        payload=self.media();payload["session"]["error"]=""
        code,r=self.post(payload)
        self.assertEqual(code,200)
        self.assertIsNone(r["state"]["publication"]["error"])

    def test_unknown_session_key_is_still_rejected(self):
        payload=self.media();payload["session"]["trace"]="x"
        self.assertEqual(self.post(payload)[0],400)
        payload=self.media();payload["session"]["error"]=None
        payload["session"].pop("error")
        self.assertEqual(self.post(payload)[0],200)


if __name__=="__main__":
    unittest.main(verbosity=2)
