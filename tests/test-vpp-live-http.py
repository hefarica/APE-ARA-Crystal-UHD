import os,sys,json,tempfile,pathlib,subprocess,socket,time,uuid,unittest
from urllib.request import Request,urlopen,build_opener,ProxyHandler
from urllib.error import HTTPError,URLError
ROOT=pathlib.Path(__file__).resolve().parents[1]
class RealCompanionHTTP(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix="ape-ara-http-")
        self.addCleanup(self.tmp.cleanup)
        p=pathlib.Path(self.tmp.name)
        with socket.socket() as s:
            s.bind(("127.0.0.1",0));self.port=s.getsockname()[1]
        self.url=f"http://127.0.0.1:{self.port}/ape/ott/"
        self.open=build_opener(ProxyHandler({})).open
        self.tokens={k:uuid.uuid4().hex+uuid.uuid4().hex for k in ("read","write","agent","ara","omega","aure")}
        # Exclude inherited APE variables; use test-only data and credentials.
        env={k:v for k,v in os.environ.items() if not k.startswith("APE_")}
        for kind in ("ara","omega","aure"):
            (p/(kind+".token")).write_text(self.tokens[kind],encoding="utf-8")
        env.update(APE_STORE=str(p/"store"),APE_MASTER=str(ROOT/"server/APE-Fusion-Premium-OTT-API.json"),
            APE_PORT=str(self.port),APE_WRITE_TOKEN=self.tokens["write"],APE_READ_TOKEN=self.tokens["read"],
            APE_AGENT_TOKEN=self.tokens["agent"],APE_ARA_TOKEN_FILE=str(p/"ara.token"),
            APE_OMEGA_TOKEN_FILE=str(p/"omega.token"),APE_AURE_TOKEN_FILE=str(p/"aure.token"),
            APE_AURE_KEYS_FILE=str(p/"no-live-keys.json"),APE_MIN_FREE_BYTES="0")
        self.proc=subprocess.Popen([sys.executable,str(ROOT/"server/server.py")],env=env,cwd=str(p),stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        self.addCleanup(self.stop)
        for _ in range(100):
            if self.proc.poll() is not None:self.fail("isolated API stopped")
            try:
                if self.call("osd-health")[0]==200:break
            except (OSError,URLError):pass
            time.sleep(.05)
        else:self.fail("isolated API did not start")
        self.sid=str(uuid.uuid4())
    def stop(self):
        if self.proc.poll() is None:
            self.proc.terminate()
            try:self.proc.wait(5)
            except subprocess.TimeoutExpired:self.proc.kill();self.proc.wait(5)
    def call(self,route,payload=None,auth=None):
        h={"Accept":"application/json"}
        if auth:h["Authorization"]="Bearer "+self.tokens[auth]
        b=None
        if payload is not None:
            h["Content-Type"]="application/json";b=json.dumps(payload).encode()
        try:
            with self.open(Request(self.url+route,data=b,headers=h),timeout=3) as r:
                return r.status,r.read()
        except HTTPError as e:return e.code,e.read()
    def obs(self,seq,ack=None,fixture=False,**kw):
        o=dict(fixture=fixture,playing=True,ready=True,sample_age_ms=0,buffer_ms=18000,available_ram_mib=700,thermal_status=0,source_width=1280,source_height=720,source_fps=30,display_width=3840,display_height=2160,display_hz=60,hardware_decoder_observed=True,hdr=False,protected=False,local_protection=False)
        o.update(kw)
        return dict(session_id=self.sid,seq=seq,phase="native",profile_id="P4",observations=o,ack=ack)
    def send(self,p):
        code,body=self.call("ara-feedback",p,"ara")
        return code,json.loads(body) if code==200 else None
    def summary(self):
        code,b=self.call("ara-summary/"+self.tokens["read"])
        self.assertEqual(code,200);return json.loads(b)
    def test_negotiated_vpp_observation_has_no_actuation(self):
        c,r=self.send(self.obs(1))
        self.assertEqual(c,200)
        self.assertEqual(r["effective_policy"]["vpp_probe_contract"],"ape.vpp.presence/1")
        cap={"vpp_global_mask":16,"vpp_system_mask":0,"vpp_secure_mask":0,
             "vpp_uncertain_mask":32,"vpp_secure_permission":False}
        c,r=self.send(self.obs(2,**cap))
        self.assertEqual(c,200)
        self.assertEqual(r["action"],"hold_native")
        p=r["effective_policy"]["vpp_presence"]
        self.assertEqual(p["namespaces"]["global"],["pq_sharpness_enable"])
        self.assertFalse(p["effect_verified"])
        self.assertEqual(self.summary()["counts"]["acks_applied"],0)
        self.assertEqual(self.send(self.obs(3,vpp_global_mask=16))[0],400)

    def test_live_ack_cannot_claim_application(self):
        c,r=self.send(self.obs(1));self.assertEqual(c,200);self.assertEqual(r["action"],"hold_native")
        c,_=self.send(self.obs(2,dict(seq=1,action="hold_native",result="applied")))
        self.assertEqual(c,400,"unverified live applied ACK must not be admitted")
        s=self.summary()
        self.assertEqual(s["counts"]["acks_applied"],0);self.assertEqual(s["counts"]["samples"],1)
        c,r=self.send(self.obs(2,dict(seq=1,action="hold_native",result="observed")))
        self.assertEqual(c,200);self.assertEqual(r["action"],"hold_native")
        self.assertEqual(self.summary()["counts"]["acks_observed"],1)
    def test_real_http_live_scope_is_fail_closed(self):
        for seq in range(1,6):
            c,r=self.send(self.obs(seq));self.assertEqual(c,200)
            self.assertEqual(r["action"],"hold_native");self.assertFalse(r["native_ott_control"])
            self.assertFalse(r["reencode"]);self.assertTrue(r["source_locked"])
            p=r["effective_policy"]["crystal_upscale_plan"]
            self.assertFalse(p["apply_authorized"]);self.assertIsNone(p["active_target"])
            self.assertEqual([x["target_canvas_px"] for x in p["ordered_targets"]],[[3840,2160],[2560,1440],[1920,1080]])
        self.assertEqual(self.send(self.obs(5))[0],409)
        self.assertEqual(self.send(self.obs(6,fixture=True))[0],400)
        self.assertEqual(self.summary()["counts"]["acks_applied"],0)
    def test_missing_observation_and_risk(self):
        c,r=self.send(self.obs(1,buffer_ms=0,sample_age_ms=2001))
        self.assertEqual(c,200);self.assertEqual(r["action"],"hold_native")
        self.assertTrue(r["effective_policy"]["protect"])
        self.assertFalse(r["effective_policy"]["crystal_upscale_plan"]["apply_authorized"])
        self.assertEqual(r["effective_policy"]["crystal_upscale_plan"]["state"],"STALE")
    def test_fixture_ack_separation(self):
        c,r=self.send(self.obs(1,fixture=True));self.assertEqual(c,200)
        c,r=self.send(self.obs(2,fixture=True,ack=dict(seq=1,action=r["action"],result="observed")))
        self.assertEqual(c,200);s=self.summary()["counts"]
        self.assertEqual(s["fixture_samples"],2);self.assertEqual(s["live_samples"],0)
    def test_wrong_credential_does_not_mutate(self):
        c,_=self.call("ara-feedback",self.obs(1),"omega");self.assertEqual(c,404)
        self.assertEqual(self.summary()["counts"]["samples"],0)
if __name__=="__main__":unittest.main(verbosity=2)
