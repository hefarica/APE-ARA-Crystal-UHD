import copy,json,os,pathlib,subprocess,sys,tempfile,time,unittest,uuid,socket,urllib.request,urllib.error
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/"server"))
from aure_core import policy,plan,decide,inventory,sha
from aure_monitor import Registry,validate
from aure_api import enqueue,API
P=policy(json.loads((ROOT/"config/APE-System-Policy.json").read_bytes()))
M={"schema":"ape.aure.manifest/1","repository":"hefarica/APE-ARA-Crystal-UHD","commit":"a"*40,"content_id":"b"*64,"policy":P}
OK={k:True for k in P["packages"]}
def installed(t):return {"state":"installed","version_code":t["version_code"],"sha256":t["sha256"],"signer_sha256":t["signer_sha256"],"splits":0}
def inv(did="a"*32):return {"schema":"ape.aure.inventory/1","device_id":did,"sdk":34,"abis":["armeabi-v7a"],"players":["ott"],"packages":{k:installed(t) for k,t in P["packages"].items()},"include_preview":True}
def beat(did="a"*32,seq=1,session="c"*32):return {"schema":"ape.aure.heartbeat/1","device_id":did,"session":session,"seq":seq,"manufacturer":"Xiaomi","model":"test fixture","inventory":inv(did),"metrics":{"ram_mib":700,"thermal":0,"display_width":3840,"display_height":2160,"display_hz":59.94,"rtt_ms":123,"uptime_ms":10000,"network":"wifi","validated":True,"monitor_mode":"background_service"}}
def actions(q,a=OK):return {x["id"]:x["action"] for x in plan(M,q,a)["packages"]}
class Logic(unittest.TestCase):
 def test_exact_noop(self):self.assertEqual(set(actions(inv()).values()),{"NOOP"})
 def test_update(self):
    q=inv();q["packages"]["unified"]["version_code"]=688;q["packages"]["unified"]["sha256"]="1"*64;self.assertEqual(actions(q)["unified"],"UPDATE")
 def test_same_version_repair(self):
    q=inv();q["packages"]["osd"]["sha256"]="1"*64;self.assertEqual(actions(q)["osd"],"REPAIR")
 def test_newer_no_downgrade(self):
    q=inv();q["packages"]["unified"]["version_code"]=690;self.assertEqual(actions(q)["unified"],"BLOCKED_NEWER")
 def test_wrong_signer(self):
    q=inv();q["packages"]["osd"]["signer_sha256"]="1"*64;self.assertEqual(actions(q)["osd"],"BLOCKED_SIGNER")
 def test_missing(self):
    q=inv();q["packages"]["aure"]={"state":"missing"};self.assertEqual(actions(q)["aure"],"INSTALL")
 def test_old_sdk(self):
    q=inv();q["sdk"]=23;self.assertEqual(actions(q)["unified"],"BLOCKED_SDK")
 def test_abi(self):
    q=inv();q["abis"]=["riscv64"];self.assertEqual(actions(q)["unified"],"BLOCKED_ABI")
 def test_preview(self):
    q=inv();q["include_preview"]=False;q["packages"]["omega"]={"state":"missing"};self.assertEqual(actions(q)["omega"],"OPT_IN_PREVIEW")
 def test_splits(self):
    q=inv();q["packages"]["aure"]["splits"]=1;self.assertEqual(actions(q)["aure"],"BLOCKED_SPLITS")
 def test_unavailable(self):
    q=inv();q["packages"]["aure"]={"state":"missing"};self.assertEqual(actions(q,{})["aure"],"BLOCKED_ARTIFACT")
 def test_no_leaked_urls(self):
    q=inv();q["url"]="secret"
    with self.assertRaises(ValueError):inventory(q)
 def test_generic(self):
    q=inv();q["players"]=[];self.assertEqual(plan(M,q,OK)["adapters"][0]["id"],"generic")
 def test_queue_coalesces(self):
    with tempfile.TemporaryDirectory() as d:
        self.assertEqual(enqueue(d),"QUEUED");self.assertEqual(enqueue(d),"COALESCED")
 def test_device_expiry(self):
    with tempfile.TemporaryDirectory() as d:
        now=[1000];r=Registry(d,lambda:now[0]);q=beat();r.beat(q,"owner",plan(M,q["inventory"],OK)["packages"])
        self.assertEqual(r.snapshot("owner",{})["counts"]["online"],1);now[0]+=21;self.assertEqual(r.snapshot("owner",{})["counts"]["stale"],1);now[0]+=80;self.assertEqual(r.snapshot("owner",{})["counts"]["offline"],1)
 def test_scope_and_replay(self):
    with tempfile.TemporaryDirectory() as d:
        r=Registry(d);q=beat();r.beat(q,"a"*32,[])
        with self.assertRaises(ValueError):r.beat(q,"owner",[])
        with self.assertRaises(PermissionError):r.beat(beat("b"*32),"a"*32,[])
        self.assertEqual(r.snapshot("b"*32,{})["devices"],[])
 def test_legacy_session_unbound(self):
    with tempfile.TemporaryDirectory() as d:
        r=Registry(d);r.record("omega","session",{"previous_ack_accepted":True,"fixture":True,"profile":"P4"},{"effect_draws":7,"dropped":0})
        v=r.snapshot("owner",{})["unbound_sessions"][0];self.assertEqual(v["device_binding"],"unverified");self.assertTrue(v["applied_verified"]);self.assertEqual(r.snapshot("a"*32,{})["unbound_sessions"],[])
 def test_metrics_invalid(self):
    q=beat();q["metrics"]["rtt_ms"]=float("nan")
    with self.assertRaises(ValueError):validate(q)
class Http(unittest.TestCase):
 def test_http_integration(self):
    with tempfile.TemporaryDirectory() as d:
        path=pathlib.Path(d);(path/"aure-manifest.json").write_text(json.dumps(M));(path/"aure-receipt.json").write_text(json.dumps({"commit":M["commit"],"content_id":M["content_id"],"checked_at_unix":time.time(),"state":"CONVERGED","artifacts":OK}))
        keys=path/"keys.json";keys.write_text(json.dumps({sha(("k"*48).encode()):"a"*32}))
        with socket.socket() as s:s.bind(("127.0.0.1",0));port=s.getsockname()[1]
        env=dict(os.environ,APE_PORT=str(port),APE_STORE=d,APE_WRITE_TOKEN="w"*48,APE_READ_TOKEN="r"*48,APE_AGENT_TOKEN="a"*48,APE_ARA_TOKEN_FILE=str(path/"absent"),APE_OMEGA_TOKEN_FILE=str(path/"absent"),APE_AURE_TOKEN="u"*48,APE_AURE_KEYS_FILE=str(keys),APE_MIN_FREE_BYTES="0")
        proc=subprocess.Popen([sys.executable,str(ROOT/"server/server.py")],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
        base="http://127.0.0.1:"+str(port)+"/ape/ott/"
        def call(route,data=None,token="u"*48):
            req=urllib.request.Request(base+route,data=None if data is None else json.dumps(data).encode(),headers={"Authorization":"Bearer "+token,"Content-Type":"application/json"})
            with urllib.request.urlopen(req,timeout=4) as r:return json.load(r)
        try:
            for _ in range(50):
                try:call("osd-health");break
                except OSError:
                    if proc.poll() is not None:self.fail(proc.stderr.read().decode(errors="replace"))
                    time.sleep(.1)
            else:self.fail("server not ready")
            self.assertEqual(call("aure-reconcile",inv())["workflow_request"],"NOOP")
            self.assertFalse((path/"aure-queue/pending").exists())
            q=inv();q["packages"]["osd"]={"state":"missing"}
            self.assertEqual(call("aure-reconcile",q)["workflow_request"],"QUEUED");self.assertEqual(call("aure-reconcile",q)["workflow_request"],"COALESCED")
            self.assertEqual(call("aure-heartbeat",beat())["topology"]["counts"]["online"],1)
            self.assertEqual(call("aure-heartbeat",beat(seq=2),token="k"*48)["seq"],2)
            with self.assertRaises(urllib.error.HTTPError) as e:call("aure-heartbeat",beat("b"*32),token="k"*48)
            self.assertEqual(e.exception.code,403)
            with self.assertRaises(urllib.error.HTTPError) as e:call("aure-topology",token="a"*48)
            self.assertEqual(e.exception.code,404)
            self.assertEqual(call("aure-topology")["devices"][0]["model"],"test fixture")
            with urllib.request.urlopen(base+"config/"+"r"*48,timeout=4) as r:self.assertEqual(r.status,200)
            self.assertEqual(call("aure-topology")["legacy_requests"]["config"],1)
        finally:proc.terminate();proc.wait(timeout=5);proc.stderr.close()
if __name__=="__main__":unittest.main(verbosity=2)
