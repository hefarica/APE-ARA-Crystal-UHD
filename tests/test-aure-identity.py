import copy,json,os,pathlib,subprocess,sys,tempfile,time,unittest,uuid,socket,urllib.request,urllib.error
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/"server"))
from aure_identity import Identity
from aure_core import policy,plan,sha
from aure_monitor import Registry,atomic
P=policy(json.loads((ROOT/"config/APE-System-Policy.json").read_bytes()))
def inv(p,did="a"*32):
 return {"schema":"ape.aure.inventory/1","device_id":did,"sdk":34,"abis":["armeabi-v7a"],"players":["ott"],"packages":{k:{"state":"installed","version_code":t["version_code"],"sha256":t["sha256"],"signer_sha256":t["signer_sha256"],"splits":0} for k,t in p["packages"].items()},"include_preview":True}
def hb(p,did,seq=1):return {"schema":"ape.aure.heartbeat/1","device_id":did,"session":"e"*32,"seq":seq,"manufacturer":"Synthetic","model":"fixture","inventory":inv(p,did),"metrics":{"ram_mib":700,"thermal":0,"display_width":3840,"display_height":2160,"display_hz":59.94,"rtt_ms":100,"uptime_ms":10000,"network":"wifi","validated":True,"monitor_mode":"background_service"}}
class Binding(unittest.TestCase):
 def test_pair_is_single_use_and_revokes_prior(self):
  with tempfile.TemporaryDirectory() as d:
   path=pathlib.Path(d);now=[1000];i=Identity(path,lambda:now[0]);did="a"*32;ticket="x"*48
   atomic(i.tickets,{sha(ticket.encode()):{"device_id":did,"expires":1100}})
   out=i.pair(ticket);self.assertEqual(i.lookup(out["token"]),did)
   with self.assertRaises(PermissionError):i.pair(ticket)
   ticket2="y"*48;atomic(i.tickets,{sha(ticket2.encode()):{"device_id":did,"expires":1100}})
   out2=i.pair(ticket2);self.assertIsNone(i.lookup(out["token"]));self.assertEqual(i.lookup(out2["token"]),did)
 def test_admin_ticket_issue(self):
  with tempfile.TemporaryDirectory() as d:
   i=Identity(d,lambda:1000);did="a"*32
   t=i.issue(did,60);self.assertNotIn(t,i.tickets.read_text());t2=i.issue(did,60)
   with self.assertRaises(PermissionError):i.pair(t)
   self.assertEqual(i.pair(t2)["device_id"],did)
 def test_expired_ticket(self):
  with tempfile.TemporaryDirectory() as d:
   i=Identity(d,lambda:1000);atomic(i.tickets,{sha(("x"*48).encode()):{"device_id":"a"*32,"expires":999}})
   with self.assertRaises(PermissionError):i.pair("x"*48)
 def test_session_binding_persists(self):
  with tempfile.TemporaryDirectory() as d:
   i=Identity(d);sid=str(uuid.uuid4());i.claim("ara",sid,"a"*32);i.claim("ara",sid,"a"*32)
   j=Identity(d);self.assertEqual(j.bound("ara",sid),"a"*32)
   for k in (None,"b"*32):
    with self.assertRaises(PermissionError):j.claim("ara",sid,k)
 def test_legacy_not_promoted(self):
  with tempfile.TemporaryDirectory() as d:
   i=Identity(d);sid=str(uuid.uuid4());i.claim("omega",sid,None)
   with self.assertRaises(PermissionError):i.claim("omega",sid,"a"*32)
 def test_scot_parent_link(self):
  with tempfile.TemporaryDirectory() as d:
   r=Registry(d);r.beat(hb(P,"a"*32),"a"*32,[]);r.record("ara",str(uuid.uuid4()),{"action":"hold_native"},{"scot_state":2,"scot_frames":50,"scot_fps":30},"a"*32,"f"*32)
   v=r.snapshot("a"*32,{})["devices"][0]["bound_sessions"]
   self.assertEqual({x["kind"] for x in v},{"ara","scot"});self.assertEqual(next(x for x in v if x["kind"]=="scot")["ara_session_ref"],next(x for x in v if x["kind"]=="ara")["session_ref"])
   self.assertEqual(r.snapshot("b"*32,{})["devices"],[])
 def test_candidate_only_recognizes_exact_installed(self):
  p=copy.deepcopy(P);t=copy.deepcopy(p["packages"]["unified"]);t.update(version_code=t["version_code"]+1,sha256="9"*64,channel="preview");p["integration_candidate"]={"target":t,"components":["ara","scot","omega","aure"],"rollout":"recognize_exact_installed_only"}
  m={"commit":"a"*40,"content_id":"b"*64,"policy":p};q=inv(p);a={k:True for k in p["packages"]};a["unified_candidate"]=True
  self.assertFalse(plan(m,q,a)["integrated_candidate_selected"])
  q["packages"]["unified"].update(version_code=t["version_code"],sha256=t["sha256"])
  x=plan(m,q,a);self.assertTrue(x["integrated_candidate_selected"]);self.assertEqual({v["id"]:v["action"] for v in x["packages"]},{"unified":"NOOP","aure":"LEGACY_REDUNDANT","osd":"LEGACY_REDUNDANT","omega":"LEGACY_REDUNDANT"})
  a["unified_candidate"]=False;self.assertFalse(plan(m,q,a)["integrated_candidate_selected"])
 def test_integrated_plan(self):
  p=copy.deepcopy(P);t=p["packages"]["unified"];p["integration"]={"package":t["package"],"components":["ara","scot","omega","aure"],"version_code":t["version_code"],"sha256":t["sha256"]}
  m={"commit":"a"*40,"content_id":"b"*64,"policy":p};q=inv(p)
  q["packages"]["aure"]={"state":"missing"};q["packages"]["osd"]={"state":"missing"}
  rows={x["id"]:x["action"] for x in plan(m,q,{k:True for k in p["packages"]})["packages"]}
  self.assertEqual(rows,{"unified":"NOOP","aure":"EMBEDDED","osd":"EMBEDDED","omega":"LEGACY_REDUNDANT"})
  q["packages"]["unified"]["sha256"]="1"*64
  rows={x["id"]:x["action"] for x in plan(m,q,{k:True for k in p["packages"]})["packages"]}
  self.assertEqual(rows["unified"],"REPAIR");self.assertEqual(rows["aure"],"SUPERSEDED_BY_UNIFIED")
class Http(unittest.TestCase):
 def test_exact_session_association(self):
  with tempfile.TemporaryDirectory() as d:
   path=pathlib.Path(d);did="a"*32;did2="b"*32;ticket="t"*48;ticket2="s"*48
   m={"schema":"ape.aure.manifest/1","repository":"hefarica/APE-ARA-Crystal-UHD","commit":"a"*40,"content_id":"b"*64,"policy":P}
   atomic(path/"aure-manifest.json",m);atomic(path/"aure-enrollment-tickets.json",{sha(ticket.encode()):{"device_id":did,"expires":time.time()+60},sha(ticket2.encode()):{"device_id":did2,"expires":time.time()+60}})
   atomic(path/"aure-receipt.json",{"commit":m["commit"],"content_id":m["content_id"],"checked_at_unix":time.time(),"state":"CONVERGED","artifacts":{k:True for k in P["packages"]}})
   with socket.socket() as s:s.bind(("127.0.0.1",0));port=s.getsockname()[1]
   env=dict(os.environ,APE_PORT=str(port),APE_STORE=d,APE_WRITE_TOKEN="w"*48,APE_READ_TOKEN="r"*48,APE_AGENT_TOKEN="a"*48,APE_ARA_TOKEN_FILE=str(path/"ara.token"),APE_OMEGA_TOKEN_FILE=str(path/"omega.token"),APE_AURE_TOKEN="u"*48,APE_AURE_KEYS_FILE=str(path/"absent"),APE_MIN_FREE_BYTES="0")
   (path/"ara.token").write_text("l"*48);(path/"omega.token").write_text("o"*48)
   proc=subprocess.Popen([sys.executable,str(ROOT/"server/server.py")],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
   base="http://127.0.0.1:"+str(port)+"/ape/ott/"
   def call(route,data=None,token=None,device=None,scot=None):
    h={"Content-Type":"application/json"}
    if token:h["Authorization"]="Bearer "+token
    if device:h["X-APE-Device-ID"]=device
    if scot:h["X-APE-SCOT-Session"]=scot
    req=urllib.request.Request(base+route,data=None if data is None else json.dumps(data).encode(),headers=h)
    with urllib.request.urlopen(req,timeout=4) as r:return json.load(r)
   try:
    for _ in range(60):
     try:call("osd-health");break
     except OSError:
      if proc.poll() is not None:self.fail(proc.stderr.read().decode(errors="replace"))
      time.sleep(.1)
    else:self.fail("server not ready")
    k=call("aure-pair",{"ticket":ticket})["token"];k2=call("aure-pair",{"ticket":ticket2})["token"]
    call("aure-heartbeat",hb(P,did),k)
    sid=str(uuid.uuid4());scot="f"*32
    q={"session_id":sid,"seq":1,"phase":"native","profile_id":None,"observations":{"fixture":False,"playing":False,"ready":False,"sample_age_ms":0,"scot_state":2,"scot_frames":30,"scot_fps":30,"scot_age_ms":0},"ack":None}
    x=call("ara-feedback",q,k,did,scot);self.assertEqual(x["device_binding"]["device_id"],did);self.assertEqual(x["device_binding"]["scot_session"],scot);self.assertEqual(x["action"],"hold_native")
    q["seq"]=2
    with self.assertRaises(urllib.error.HTTPError) as e:call("ara-feedback",q,k2,did2)
    self.assertEqual(e.exception.code,403)
    with self.assertRaises(urllib.error.HTTPError) as e:call("ara-feedback",q,"l"*48)
    self.assertEqual(e.exception.code,403)
    obs={"width":1280,"height":720,"fps":30,"buffer_ms":8000,"ram_mib":700,"thermal":0,"rendered":50,"dropped":0,"effect_draws":0,"output_width":0,"output_height":0,"hdmi_width":3840,"hdmi_height":2160,"hdmi_hz":59.94,"epoch":1,"sample_age_ms":0,"frame_elapsed_ms":0,"playing":True,"first_frame":True,"protected":False,"hdr":False,"fixture":True,"surface_visible":True,"hw_decoder":True,"progressive_known":True,"progressive":True}
    om={"schema":"ape.omega.observe/1","session":str(uuid.uuid4()),"seq":1,"profile":"P4","observation":obs,"ack":None}
    x=call("omega-renderer",om,k,did);self.assertEqual(x["device_binding"]["device_id"],did)
    t=call("aure-topology",token=k);self.assertEqual({v["kind"] for v in t["devices"][0]["bound_sessions"]},{"ara","scot","omega"});self.assertEqual(t["unbound_sessions"],[])
    self.assertEqual(call("aure-topology",token=k2)["devices"],[])
    with self.assertRaises(urllib.error.HTTPError) as e:call("omega-renderer",dict(om,seq=2),k2,did2)
    self.assertEqual(e.exception.code,403)
   finally:proc.terminate();proc.wait(timeout=5);proc.stderr.close()
if __name__=="__main__":unittest.main(verbosity=2)
