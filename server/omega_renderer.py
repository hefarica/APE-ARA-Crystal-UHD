"""APE OMEGA renderer control. Commands are bounded and no stream data is accepted.
Standalone authenticated HTTP service for a dedicated owned renderer, or import its engine in the official API.
A lab token is separate from the OTT companion credential. Receipts are device-reported, not proof of OTT-internal execution.
"""
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
import hashlib,hmac,json,math,os,re,threading,time,uuid
from crystal_runtime_mandate import plan as plan_crystal_upscale
ROOT=Path(__file__).resolve().parent
MANIFEST=json.loads((ROOT/"omega-visual-manifest.json").read_bytes())
IDS=set(MANIFEST["profiles"])
REV=MANIFEST["operator_input_sha256"]
def finite(v,lo,hi):
    return type(v) in (int,float) and math.isfinite(v) and lo<=v<=hi
def valid_session(v):
    try:return isinstance(v,str) and str(uuid.UUID(v))==v
    except (ValueError,AttributeError):return False
def valid_obs(o):
    spec={"width":(0,16384),"height":(0,16384),"fps":(0,240),"buffer_ms":(0,900000),
          "ram_mib":(0,65536),"thermal":(-1,6),"rendered":(0,2**31-1),"dropped":(0,2**31-1),
          "effect_draws":(0,2**53-1),"output_width":(0,16384),"output_height":(0,16384),
          "hdmi_width":(0,16384),"hdmi_height":(0,16384),"hdmi_hz":(0,240),"epoch":(1,2**31-1),
          "sample_age_ms":(0,120000),"frame_elapsed_ms":(0,120000)}
    flags={"playing","first_frame","protected","hdr","fixture","surface_visible","hw_decoder","progressive_known","progressive"}
    if not isinstance(o,dict) or set(o)!=set(spec)|flags:raise ValueError("observation fields")
    for k,(a,b) in spec.items():
        if not finite(o[k],a,b):raise ValueError(k)
        if k not in ("fps","hdmi_hz") and type(o[k]) is not int:raise ValueError(k)
    if any(type(o[k]) is not bool for k in flags):raise ValueError("flag")
def recipe(pid):
    p=MANIFEST["profiles"][pid]
    # Explicit REA spatial approximation; never falsely report exact libavfilter equivalence.
    base=int(p["base_profile"][1:].split(".")[0])
    strength=[.25,.25,.30,.34,.40,.50][base]
    sharp=[.12,.16,.18,.21,.23,.26][base]
    return {"denoise":strength,"sharpen":sharp,"vibrance":0.0,"contrast":0.0,"quality":0,
            "engine":"rea_spatial_gles","scale_mode":"native_texture_then_display","canvas_target_px":p["target_canvas_px"],
            "operations":["edge_aware_spatial_denoise","bounded_sharpen"],
            "not_executed":["exact_nlmeans","exact_hqdn3d","atadenoise","gradfun","bwdif","lanczos_canvas","exact_cas","zscale","memc_120"],
            "master_revision":REV}
class Controller:
    def __init__(self,clock=time.monotonic,allow_live=False):
        self.clock=clock;self.allow_live=allow_live;self.sessions=OrderedDict()
    def handle(self,q):
        if not isinstance(q,dict) or set(q)!={"schema","session","seq","profile","observation","ack"} or q["schema"]!="ape.omega.observe/1":raise ValueError("schema")
        sid=q["session"];seq=q["seq"];pid=q["profile"];o=q["observation"];ack=q["ack"]
        if not valid_session(sid) or type(seq) is not int or not 1<=seq<=2**53-1 or pid not in IDS:raise ValueError("session")
        valid_obs(o)
        now=self.clock()
        for k in list(self.sessions):
            if now-self.sessions[k]["seen"]>60:del self.sessions[k]
        old=self.sessions.get(sid)
        if old and (seq<=old["seq"] or pid!=old["profile"] or o["fixture"]!=old["fixture"] or o["epoch"]<old["epoch"]):raise ValueError("stale or scope")
        epoch_changed=old and o["epoch"]!=old["epoch"]
        accepted=False; outcome=None
        if ack is not None:
            if not old or epoch_changed or not isinstance(ack,dict) or set(ack)!={"command_id","result","draws_delta","visible","dropped_delta","epoch"}:raise ValueError("ack")
            if ack["command_id"]!=old["command_id"] or ack["epoch"]!=o["epoch"] or ack["result"] not in ("observed","applied","rejected","bypassed"):raise ValueError("ack binding")
            if not finite(ack["draws_delta"],0,100000) or type(ack["draws_delta"]) is not int or not finite(ack["dropped_delta"],0,100000) or type(ack["dropped_delta"]) is not int or type(ack["visible"]) is not bool:raise ValueError("ack data")
            accepted=(ack["result"]=="applied" and old["action"] in ("trial_spatial","keep_spatial") and 0<ack["draws_delta"]<=o["effect_draws"]-old["effect_draws"] and ack["visible"] and 0<=ack["dropped_delta"]<=2 and 0<=o["dropped"]-old["dropped"]<=2 and o["surface_visible"] and o["output_width"]==o["width"] and o["output_height"]==o["height"] and now-old["seen"]<=old["ttl_ms"]/1000.0)
            outcome=ack["result"] if ack["result"]!="applied" or accepted else "unverified"
        delta=0 if not old or epoch_changed else o["dropped"]-old["dropped"]
        safe=(o["fixture"] or self.allow_live) and o["playing"] and o["first_frame"] and o["surface_visible"] and o["hw_decoder"] and not o["hdr"] and not o["protected"] and o["sample_age_ms"]<=1500 and o["frame_elapsed_ms"]<=1500 and 0<o["fps"]<=60 and 0<o["width"]<=1920 and 0<o["height"]<=1080 and o["buffer_ms"]>=3000 and o["ram_mib"]>=384 and 0<=o["thermal"]<=2 and delta>=0 and delta<=2
        stable=(0 if not old or epoch_changed else old["stable"])+1 if safe else 0
        failed=bool(old and not epoch_changed and (old["failed"] or outcome in ("rejected","unverified") or (old["action"] in ("trial_spatial","keep_spatial") and not safe)))
        if not safe or failed:action="hold_native"
        elif old and old["action"] in ("trial_spatial","keep_spatial") and accepted:action="keep_spatial"
        elif old and old["action"] in ("trial_spatial","keep_spatial"):action="hold_native";failed=True
        elif stable>=3:action="trial_spatial"
        else:action="hold_native"
        command_id=str(uuid.uuid4())
        ttl_ms=8000 if action=="trial_spatial" and not o["fixture"] else 2500
        cmd={"schema":"ape.omega.command/1","session":sid,"seq":seq,"profile":pid,"epoch":o["epoch"],"command_id":command_id,
             "ttl_ms":ttl_ms,"action":action,"controls":recipe(pid) if action!="hold_native" else None,
             "source_locked":True,"reencode":False,"fixture":o["fixture"],"previous_ack_accepted":accepted,
             "previous_ack_result":outcome,"runtime_scope":"synthetic_fixture" if o["fixture"] else "owned_external_renderer",
             "ott_internal_verified":False,
             "crystal_upscale_plan":plan_crystal_upscale(o["width"],o["height"],o["fps"],o["sample_age_ms"],pid,"synthetic_fixture" if o["fixture"] else "owned_external_renderer",o["playing"],o["hdr"])}
        self.sessions[sid]={"seq":seq,"profile":pid,"fixture":o["fixture"],"epoch":o["epoch"],"seen":now,"stable":stable,
            "failed":failed,"action":action,"command_id":command_id,"dropped":o["dropped"],"effect_draws":o["effect_draws"],"ttl_ms":ttl_ms}
        self.sessions.move_to_end(sid)
        while len(self.sessions)>64:self.sessions.popitem(last=False)
        return cmd
class Handler(BaseHTTPRequestHandler):
    server_version="APE-OMEGA/1";sys_version=""
    def setup(self):super().setup();self.connection.settimeout(5)
    def log_message(self,*args):pass
    def reply(self,n,obj):
        raw=json.dumps(obj,allow_nan=False,separators=(",",":")).encode()
        self.send_response(n);self.send_header("Content-Type","application/json");self.send_header("Cache-Control","no-store");self.send_header("Content-Length",str(len(raw)));self.end_headers();self.wfile.write(raw)
    def do_POST(self):
        if self.path!="/ape/ott/omega-renderer" or not hmac.compare_digest(self.headers.get("Authorization",""),"Bearer "+self.server.token):
            return self.reply(404,{"error":"not_found"})
        try:
            if self.headers.get("Transfer-Encoding") or self.headers.get("Content-Type","").split(";")[0]!="application/json":raise ValueError("content type")
            n=int(self.headers.get("Content-Length","0"))
            if not 0<n<=8192:raise ValueError("size")
            body=self.rfile.read(n)
            if len(body)!=n:raise ValueError("length")
            with self.server.lock:cmd=self.server.controller.handle(json.loads(body))
            # No URL, token, or provider payload is logged.
            print(json.dumps({"session":cmd["session"],"seq":cmd["seq"],"profile":cmd["profile"],"action":cmd["action"],"ack":cmd["previous_ack_result"],"accepted":cmd["previous_ack_accepted"],"fixture":cmd["fixture"]}),flush=True)
            return self.reply(200,cmd)
        except (ValueError,TypeError,KeyError,OverflowError):return self.reply(400,{"error":"invalid_observation"})
if __name__=="__main__":
    token=os.environ.get("APE_OMEGA_TOKEN","")
    if not re.fullmatch(r"[A-Za-z0-9_-]{32,128}",token):raise SystemExit("dedicated token required")
    port=int(os.environ.get("APE_OMEGA_PORT","18789"))
    s=ThreadingHTTPServer(("127.0.0.1",port),Handler);s.token=token;s.controller=Controller(allow_live=os.environ.get("APE_OMEGA_ALLOW_LIVE")=="1");s.lock=threading.Lock()
    print("APE OMEGA renderer API ready (loopback)",flush=True);s.serve_forever()
