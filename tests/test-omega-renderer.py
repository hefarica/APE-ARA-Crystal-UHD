import unittest,uuid
from omega_renderer import Controller,MANIFEST,recipe,REV
def obs(**kw):
    o=dict(width=1280,height=720,fps=30,buffer_ms=8000,ram_mib=700,thermal=0,rendered=150,dropped=0,effect_draws=0,output_width=0,output_height=0,hdmi_width=3840,hdmi_height=2160,hdmi_hz=59.94,epoch=1,sample_age_ms=0,frame_elapsed_ms=0,playing=True,first_frame=True,protected=False,hdr=False,fixture=True,surface_visible=True,hw_decoder=True,progressive_known=False,progressive=False)
    o.update(kw);return o
class Test(unittest.TestCase):
    def setUp(self):self.c=Controller();self.sid=str(uuid.uuid4())
    def q(self,seq,o=None,ack=None,p="P4"):
        return self.c.handle(dict(schema="ape.omega.observe/1",session=self.sid,seq=seq,profile=p,observation=o or obs(),ack=ack))
    def test_profiles(self):
        self.assertEqual(len(MANIFEST["profiles"]),12)
        for p,x in MANIFEST["profiles"].items():
            self.assertEqual(len(x["stages"]),7);self.assertTrue(x["raw_graph"].endswith("scd=5"))
            self.assertTrue(x["compiled_filters"][-1].endswith("scd=fdiff:scd_threshold=5"))
            self.assertEqual(recipe(p)["master_revision"],REV)
    def test_actuation_ack(self):
        for i in range(1,4):a=self.q(i)
        self.assertEqual(a["action"],"trial_spatial")
        r=self.q(4,obs(effect_draws=30,output_width=1280,output_height=720),dict(command_id=a["command_id"],result="applied",draws_delta=30,visible=True,dropped_delta=0,epoch=1))
        self.assertTrue(r["previous_ack_accepted"]);self.assertEqual(r["action"],"keep_spatial");self.assertFalse(r["ott_internal_verified"])
    def test_no_false_receipt(self):
        for i in range(1,4):a=self.q(i)
        r=self.q(4,obs(),dict(command_id=a["command_id"],result="applied",draws_delta=0,visible=True,dropped_delta=0,epoch=1))
        self.assertFalse(r["previous_ack_accepted"]);self.assertEqual(r["action"],"hold_native")
    def test_protection(self):
        for i in range(1,6):r=self.q(i,obs(hdr=True))
        self.assertEqual(r["action"],"hold_native")
    def test_live_default_off(self):
        for i in range(1,6):r=self.q(i,obs(fixture=False))
        self.assertEqual(r["action"],"hold_native")
    def test_external_startup_lease_and_steady_lease(self):
        now=[0.0]
        self.c=Controller(clock=lambda:now[0],allow_live=True)
        for i in range(1,4):a=self.q(i,obs(fixture=False))
        self.assertEqual(a["action"],"trial_spatial")
        self.assertEqual(a["ttl_ms"],8000)
        now[0]=5.0
        r=self.q(4,obs(fixture=False,effect_draws=30,output_width=1280,output_height=720),dict(command_id=a["command_id"],result="applied",draws_delta=30,visible=True,dropped_delta=0,epoch=1))
        self.assertTrue(r["previous_ack_accepted"])
        self.assertEqual(r["ttl_ms"],2500)
        now[0]=8.0
        late=self.q(5,obs(fixture=False,effect_draws=60,output_width=1280,output_height=720),dict(command_id=r["command_id"],result="applied",draws_delta=30,visible=True,dropped_delta=0,epoch=1))
        self.assertFalse(late["previous_ack_accepted"])
        self.assertEqual(late["action"],"hold_native")
    def test_stale(self):
        self.q(1)
        with self.assertRaises(ValueError):self.q(1)
    def test_profile_lock(self):
        self.q(1)
        with self.assertRaises(ValueError):self.q(2,p="P5")
    def test_secret_unknown_fields(self):
        with self.assertRaises(ValueError):self.q(1,obs(url="not_allowed"))
    def test_drop_guard(self):
        for i in range(1,4):a=self.q(i)
        r=self.q(4,obs(dropped=5,effect_draws=30),dict(command_id=a["command_id"],result="applied",draws_delta=30,visible=True,dropped_delta=5,epoch=1))
        self.assertFalse(r["previous_ack_accepted"]);self.assertEqual(r["action"],"hold_native")
class IntegratedHttpTest(unittest.TestCase):
    def test_dedicated_token_and_round_trip(self):
        import os,sys,json,socket,tempfile,subprocess,time,urllib.request,urllib.error
        from pathlib import Path
        root=Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as d:
            with socket.socket() as sock:sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
            path=Path(d)/"omega.token";path.write_text("o"*48,encoding="utf-8")
            env=dict(os.environ,APE_PORT=str(port),APE_STORE=d,APE_WRITE_TOKEN="w"*48,APE_READ_TOKEN="r"*48,APE_AGENT_TOKEN="a"*48,APE_ARA_TOKEN_FILE=str(Path(d)/"absent"),APE_OMEGA_TOKEN_FILE=str(path),APE_OMEGA_ALLOW_LIVE="0",APE_MIN_FREE_BYTES="0")
            env.pop("APE_OMEGA_TOKEN",None)
            proc=subprocess.Popen([sys.executable,str(root/"server/server.py")],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
            url="http://127.0.0.1:"+str(port)+"/ape/ott/omega-renderer"
            try:
                for _ in range(50):
                    try:
                        with urllib.request.urlopen(url.replace("omega-renderer","osd-health"),timeout=1) as r:self.assertTrue(json.load(r)["ready"])
                        break
                    except OSError:
                        if proc.poll() is not None:self.fail(proc.stderr.read().decode(errors="replace"))
                        time.sleep(.1)
                else:self.fail("HTTP readiness")
                sid=str(uuid.uuid4())
                def request(seq,token="o"*48,o=None,ack=None):
                    body=dict(schema="ape.omega.observe/1",session=sid,seq=seq,profile="P4",observation=o or obs(),ack=ack)
                    req=urllib.request.Request(url,data=json.dumps(body).encode(),headers={"Authorization":"Bearer "+token,"Content-Type":"application/json"})
                    with urllib.request.urlopen(req,timeout=3) as r:return json.load(r)
                with self.assertRaises(urllib.error.HTTPError) as e:request(1,"a"*48)
                self.assertEqual(e.exception.code,404)
                for n in range(1,4):x=request(n)
                self.assertEqual(x["action"],"trial_spatial")
                y=request(4,o=obs(effect_draws=25,output_width=1280,output_height=720),ack=dict(command_id=x["command_id"],result="applied",draws_delta=25,visible=True,dropped_delta=0,epoch=1))
                self.assertTrue(y["previous_ack_accepted"])
                self.assertEqual(y["action"],"keep_spatial")
                self.assertFalse(y["ott_internal_verified"])
            finally:
                proc.terminate();proc.wait(timeout=5);proc.stderr.close()
if __name__=="__main__":unittest.main(verbosity=2)
